# -*- coding: utf-8 -*-
"""RQ3 视频评价 v1.2.0（2026-11-28 PR #13 统筹复审整改最终版）。

整改依据：docs/RQ2_RQ3轨迹数据接口契约.md v1.2 + 统筹复审（ADJUST WITH
PARTIAL ACCEPTANCE）§一 十项限定整改，全部落地：

1. 三层数据分离保留：dets（NMS 后、ByteTrack 更新前，含未分配身份）/
   tracks（仅 track_id≥1）/ frame_status（逐帧 valid/missing/invalid）；
2. BYTETracker.update 钩子完整性与数据复制保护：每帧捕获数必须恰好
   前进 1（8.4.150 逐帧无条件调用 update）；未前进 = 钩子失效/跟踪器
   跳过 → 该帧 invalid 并计数 hook_missed_frames，交付前硬校验
   det_hook_frames + infer_fail + hook_missed == 推理尝试数。真实零检出 =
   前进且空数组（显式 0）；空数组复制保护（np .copy()）；
3. FPS 硬校验：缺失/非法（非有限、≤0、>1000）一律拒绝运行，禁止静默
   30fps；仅显式 --fps-override 可声明覆盖（summary 记 fps_source）；
4. 视频授权登记：完整 SHA-256 在可扩展来源登记库
   code/records/video_source_registry.json 中查找（历史固定视频 + 后续
   受控采集视频逐条登记；未知来源拒绝运行）；
5. camera_id 不默认虚构：来源标识 source_id（来自登记库）与真实相机绑定
   camera_id 分开；仅 --camera-id 显式提供时输出该绑定列，否则列省略、
   summary 显式 camera_id=null + camera_binding="unbound"；
6. dets 与 tracks 统一 timestamp_s 列名；旧 ts 格式仅经显式历史适配器
   --legacy-convert 支持（逐文件重写 + 留痕）；
7. 时间基：--timestamp-basis frame_index_over_fps（离线固定帧率视频，
   timestamp_s = frame_id/fps 全精度）| acquisition（实时相机/变帧率：
   逐帧读取解码时间戳 CAP_PROP_POS_MSEC，禁止套用固定帧率公式）；
8. 校验器补齐：count_curve/frame_status 帧 ID 连续性/唯一性、逐帧
   dets/tracks 行数与计数核对、有限值检查、数量比一致性重算；
9. 命名合规：n_tracked/n_dets 仅证明数量比，未经关联索引验证——
   count_curve 列名 track_det_count_ratio、summary 键
   track_obs_to_det_ratio，显式标注 quantity_ratio 语义，不宣称关联覆盖率；
10. 未标定数据禁止虚构物理指标：calibrated=false、calibration_id=null。

输出布局（模型目录为消费端 rq2_real_consumption_test.py 可直接消费的
扁平契约布局）：
    <out>/<model>/{dets,tracks,count_curve,frame_status}.csv, run_summary.json
    <out>/run_summary.json（视频级）/ frame_status.csv（合并）/
          count_points.json / count_points_worksheet.csv /
          delivery_manifest.json

用法（在 code/ 目录下）：
    .venv/Scripts/python scripts/rq3_video_eval.py \
        --video ../data/raw/baseline_video_sample04.mp4 \
        --outdir outputs/exp_rq3_video_eval_v1_2_sample \
        --session-id sess_sample04_20260913
"""
import argparse
import base64
import csv
import hashlib
import json
import math
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from rq3_preprocess import CONF_MAIN, NMS_IOU_MAIN, MAX_DET_MAIN  # noqa: E402

RUN_VERSION = "rq3_video_eval v1.2.1"
CONTRACT_VERSION = "RQ2-RQ3 轨迹数据接口契约 v1.2"
SOURCE_REGISTRY = REPO / "records" / "video_source_registry.json"

# 候选模型（指纹白名单见 records/rq3_制品登记.md）
MODELS = {
    "B0": REPO / "weights" / "yolov8n.pt",
    "E0": REPO / "outputs" / "exp_e0_formal_yolov8n_sgd_b8" / "weights" / "best.pt",
    "E4a": REPO / "outputs" / "exp_e4a_formal_yolov8n_sgd_b8_mix" / "weights" / "best.pt",
}
# 获准上板验证制品白名单（SHA-256，部署入口自动核验；INT8/960 不在列）
WEIGHT_WHITELIST = {
    "f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36": "B0",
    "1d7b94f91880af42db74cd2bab114541951fdb260aaf0ade30a2b3864ab2a6a9": "E0",
    "5340c3a92709417aee548d0d683fe054c9cd091efebe765e9e64f6813f2075af": "E4a",
}
PERSON_CLASS = 0  # COCO person 索引（B0 类别筛选）
COORD_SYS = "image_px_top_left_y_down"  # 契约 §二 当前唯一合法值
COORD_SYSTEM = COORD_SYS  # 兼容既有契约测试导入名
# 时间戳全精度输出（frame_id/fps 原值，不舍入）；常量仅为兼容 v1.0 契约
# 测试（要求 ≥6）保留，实际输出精度由 float 全精度保证。
TS_DIGITS = 17
TRACKER_NAME = "bytetrack.yaml"
UNCALIBRATED_NOTE = ("未标定：无实测标定（calibration_id=null）；物理面积/密度/"
                     "绝对速度不可用；本交付物不含任何虚构标定参数，正式标定"
                     "到位前禁止填充。")

# ---- ByteTrack 更新前检出捕获（dets 层数据源）----
_DET_RECORDER = []       # 每模型清空；元素 = update 输入 ndarray (N,6) xyxy,conf,cls
_BT_UPDATE_ORIG = None
# ---- 模型实际输入张量形状记录（P1.1：rect/letterbox 行为留证）----
_INPUT_SHAPES = []       # (N,C,H,W)，BasePredictor.preprocess 输出
_SHAPE_RECORDER_INSTALLED = [False]


def install_det_recorder():
    """钩 BYTETracker.update：输入即 NMS 后、进跟踪器前的检出（原图坐标）。

    完整性与复制保护：捕获数组立即 .copy()（防后续改写）；补丁函数带
    _det_recorder_patched 标记供启动自检。ultralytics 8.4.150 逐帧
    无条件调用 update（trackers/track.py），故每帧捕获数必须恰好 +1。
    """
    global _BT_UPDATE_ORIG
    if _BT_UPDATE_ORIG is not None:
        return
    from ultralytics.trackers.byte_tracker import BYTETracker
    _BT_UPDATE_ORIG = BYTETracker.update

    def _patched(self, results, img=None, feats=None, **kwargs):
        arr = results.data if hasattr(results, "data") else results
        _DET_RECORDER.append(np.asarray(arr, dtype=np.float32).reshape(-1, 6).copy())
        return _BT_UPDATE_ORIG(self, results, img=img, feats=feats, **kwargs)

    _patched._det_recorder_patched = True
    BYTETracker.update = _patched


def install_input_shape_recorder():
    """钩 BasePredictor.preprocess：记录 letterbox 后实际输入张量形状。

    P1.1（PR #16 二轮复审）：model.track 的 rect 行为与输入尺寸必须留证；
    本录制只观察不干预。P0 视频结果不得直接解释为固定 1280 方形板端输入的
    等价验证（板端等价性待 RK3588 集成线实测）。
    """
    if _SHAPE_RECORDER_INSTALLED[0]:
        return
    from ultralytics.engine.predictor import BasePredictor
    orig = BasePredictor.preprocess

    def _wrapped(self, im):
        out = orig(self, im)
        try:
            _INPUT_SHAPES.append(tuple(int(v) for v in out.shape))
        except Exception:  # noqa: BLE001 录制不得影响主流程
            pass
        return out

    _wrapped._shape_recorder_patched = True
    BasePredictor.preprocess = _wrapped
    _SHAPE_RECORDER_INSTALLED[0] = True


def assert_recorders_installed():
    """启动自检：dets 钩子与输入形状录制必须真实生效（防静默失效）。"""
    from ultralytics.trackers.byte_tracker import BYTETracker
    fn = BYTETracker.update
    if not getattr(fn, "_det_recorder_patched", False):
        raise SystemExit("BYTETracker.update 钩子未生效（可能被其他代码还原），"
                         "禁止运行：dets 层将无法捕获")
    if not _SHAPE_RECORDER_INSTALLED[0]:
        raise SystemExit("输入形状录制未生效，禁止运行：rect/输入尺寸无法留证")


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_source_registry() -> dict:
    """可扩展视频来源登记库：完整 SHA-256 → 来源/授权元数据。"""
    if not SOURCE_REGISTRY.exists():
        raise SystemExit(f"缺少来源登记库 {SOURCE_REGISTRY}（复审一.4：正式"
                         "数据必须逐条登记，禁止未登记来源运行）")
    reg = json.loads(SOURCE_REGISTRY.read_text(encoding="utf-8"))
    return {e["sha256"]: e for e in reg.get("sources", [])}


def verify_video_source(video: Path) -> dict:
    """完整 SHA-256 授权登记核验（禁前缀匹配：前缀可碰撞，全量不可逆）。"""
    digest = sha256_of(video)
    entry = load_source_registry().get(digest)
    if entry is None:
        raise SystemExit(
            f"视频 SHA-256 {digest} 未在来源登记库登记（{SOURCE_REGISTRY}）。"
            "授权红线：新来源（含受控采集）须先人工确认授权并登记后再运行。")
    return {"sha256": digest, **entry}


def resolve_fps(raw_fps: float, override: float | None) -> tuple:
    """FPS 硬校验（复审一.3）：缺失/非法一律拒绝，禁止静默 30fps。"""
    if override is not None:
        if not math.isfinite(override) or override <= 0 or override > 1000:
            raise SystemExit(f"--fps-override 非法: {override!r}（须为正有限值）")
        return float(override), "explicit_override"
    if raw_fps is None or not math.isfinite(raw_fps) \
            or raw_fps <= 0 or raw_fps > 1000:
        raise SystemExit(
            f"视频 FPS 缺失或非法（CAP_PROP_FPS={raw_fps!r}），禁止静默按 "
            "30fps 处理正式数据；请确认视频元数据或显式 --fps-override 声明")
    return float(raw_fps), "video_metadata"


def verify_weight(tag: str) -> str:
    """制品白名单 + SHA-256 核验（INT8 禁止自动加载）。"""
    w = MODELS[tag]
    if not w.exists():
        raise SystemExit(f"缺少权重 {w}")
    digest = sha256_of(w)
    allowed = WEIGHT_WHITELIST.get(digest)
    if allowed != tag:
        raise SystemExit(
            f"权重核验失败 {w.name}: sha256={digest[:16]}… "
            f"不在获准上板验证白名单（登记标签={allowed}），禁止加载")
    return digest


def load_model(tag: str, out_root: Path):
    from ultralytics import YOLO
    w = MODELS[tag]
    load_path = w
    if w.name == "yolov8n.pt":  # 8.4.150 名称重定向坑：改中性名
        load_path = out_root / f"_neutral_init_{tag}.pt"
        shutil.copyfile(w, load_path)
    return YOLO(str(load_path))


def fix_count_points(n_frames: int, n_points: int, fps: float) -> list:
    """人工计数时点预先固定：全片等距抽样，推理前落盘，不看模型输出。"""
    if n_points <= 0 or n_frames <= 0:
        return []
    ids = sorted({round(i * (n_frames - 1) / max(n_points - 1, 1))
                  for i in range(n_points)})
    return [{"seq": k + 1, "frame_id": fid, "timestamp_s": fid / fps,
             "human_count": None} for k, fid in enumerate(ids)]


def admit_track_row(tid: int, frame_id: int,
                    x1: float, y1: float, x2: float, y2: float,
                    seen_tf: set) -> str:
    """轨迹层行准入（契约 §二）：ok / unassigned_id(-1) / reserved_id(0)
    / degenerate_box / duplicate_track_frame。返回 ok 时调用方加入 seen_tf。"""
    if tid == -1:
        return "unassigned_id"
    if tid == 0:
        return "reserved_id"
    if not all(math.isfinite(v) for v in (x1, y1, x2, y2)) \
            or x2 <= x1 or y2 <= y1:
        return "degenerate_box"
    if (tid, frame_id) in seen_tf:
        return "duplicate_track_frame"
    return "ok"


class AcquisitionClock:
    """acquisition 时间基逐帧核验（P1.2：重复/倒序/全零禁止静默视为有效）。

    CAP_PROP_POS_MSEC 仅作为**待核验的离线来源时间轴**；真实相机采集
    时间戳的可靠性由板端集成线实际验证（RK3588 到货后）。
    """

    def __init__(self):
        self.stamps = []

    def stamp(self, cap, frame_id: int) -> float:
        ts_ms = cap.get(cv2.CAP_PROP_POS_MSEC)
        if ts_ms is None or not math.isfinite(ts_ms) or ts_ms < 0:
            raise SystemExit(f"acquisition 时间基不可用（帧 {frame_id} "
                             f"POS_MSEC={ts_ms!r}）：实时/变帧率来源必须提供"
                             "实际采集时间戳")
        ts = ts_ms / 1000.0
        if self.stamps and ts <= self.stamps[-1]:
            raise SystemExit(
                f"acquisition 时间戳非严格递增（帧 {frame_id}: "
                f"{self.stamps[-1]} -> {ts}）：重复/倒序时间戳禁止静默视为"
                "有效（P1.2）")
        self.stamps.append(ts)
        return ts

    def finalize(self, tag: str) -> None:
        if self.stamps and all(s == 0.0 for s in self.stamps):
            raise SystemExit(
                f"[{tag}] acquisition 时间戳全零（{len(self.stamps)} 帧）："
                "POS_MSEC 对本来源不可用，禁止静默视为有效（P1.2）")


def frame_timestamp(cap, frame_id: int, fps: float, basis: str,
                    clock: AcquisitionClock = None) -> float:
    """时间基（复审一.7）：离线固定帧率 = frame_id/fps；实时/变帧率 =
    逐帧实际解码时间戳（acquisition），禁止套用固定帧率公式。"""
    if basis == "frame_index_over_fps":
        return frame_id / fps
    if clock is None:
        raise SystemExit("acquisition 时间基缺少 AcquisitionClock 实例")
    return clock.stamp(cap, frame_id)


def input_evidence(model, shapes: list) -> dict:
    """rect/输入形状留证（每模型运行作用域内调用；P1.1 三轮修正）。

    必须在 model 可用作用域内取 rect（main() 中 model 为 run_model 局部
    变量，曾被 except 吞掉导致 rect 恒 None）。rect 无法确定时显式
    unknown，禁止静默 None。
    """
    ev = {"input_shapes_observed": [list(s) for s in sorted(set(shapes))],
          "input_shape_frames_recorded": len(shapes)}
    try:
        predictor = getattr(model, "predictor", None)
        args = getattr(predictor, "args", None)
        rect = getattr(args, "rect", None)
        if rect is None:
            ev["rect"] = None
            ev["rect_status"] = "unknown"   # 显式未知，禁止静默
        else:
            ev["rect"] = bool(rect)
            ev["rect_status"] = "recorded"
    except Exception:  # noqa: BLE001 留证失败不阻断主流程
        ev["rect"] = None
        ev["rect_status"] = "unknown"
    return ev


def run_model(tag: str, video: Path, out_root: Path, args,
              fps_video: float, video_info: dict) -> dict:
    out_dir = out_root / tag.lower()
    out_dir.mkdir(parents=True, exist_ok=True)
    weight_sha = verify_weight(tag)
    model = load_model(tag, out_root)
    classes = [PERSON_CLASS] if tag == "B0" else None

    cap = cv2.VideoCapture(str(video))
    fps = fps_video
    # 绑定列：camera_id 仅在显式真实绑定时输出（无实际绑定 → 列省略，
    # summary 声明 camera_id=null + camera_binding="unbound"，禁虚构）
    bind_cols = ["image_width", "image_height", "coordinate_system"]
    bind_vals = [video_info["width"], video_info["height"], COORD_SYS]
    if args.camera_id:
        bind_cols = ["camera_id"] + bind_cols
        bind_vals = [args.camera_id] + bind_vals

    _DET_RECORDER.clear()
    shapes_before = len(_INPUT_SHAPES)
    track_frames = defaultdict(list)
    t_infer = 0.0
    n_frames = 0            # 帧号（= 读取尝试序号，含失败）
    n_success = 0           # 成功解码帧数（真实值，非循环次数）
    n_missing = 0           # 视频本身缺帧（EOF 之前读取失败且重试无效）
    n_infer_fail = 0        # 推理异常（invalid）
    n_hook_not_fired = 0    # 钩子未前进（跟踪器跳过，invalid）
    n_hook_double_fire = 0  # 钩子重复前进（重复记账，invalid）
    n_track_after_hook = 0  # 钩子已触发但跟踪异常（孤儿捕获已剔除）
    n_ts_invalid = 0        # 时间戳非法（invalid）
    n_zero_det = 0          # 真实零检出（钩子前进且空数组）
    n_infer_attempts = 0    # 到达推理调用的帧数
    n_eof_tail = 0          # EOF 后读取尝试次数（正常片尾，不计缺失）
    missing_frames, infer_fail_frames = [], []
    hook_not_fired_frames, hook_double_frames = [], []
    dropped = defaultdict(int)
    frame_status = {}
    clock = AcquisitionClock() if args.timestamp_basis == "acquisition" else None
    W = H = None
    expected = video_info["meta_frames"]     # 元数据帧数
    max_attempts = max(3 * expected, expected + 300) if expected else 100000

    with open(out_dir / "dets.csv", "w", newline="", encoding="utf-8") as fd, \
         open(out_dir / "tracks.csv", "w", newline="", encoding="utf-8") as ft, \
         open(out_dir / "count_curve.csv", "w", newline="",
              encoding="utf-8") as fc:
        wd = csv.writer(fd)
        wd.writerow(["frame_id", "x1", "y1", "x2", "y2", "conf",
                     "timestamp_s"])
        wt = csv.writer(ft)
        wt.writerow(["frame_id", "timestamp_s", "track_id",
                     "x1", "y1", "x2", "y2", "conf"] + bind_cols)
        wc = csv.writer(fc)
        wc.writerow(["frame_id", "timestamp_s", "n_dets", "n_tracked",
                     "n_unassigned", "track_det_count_ratio"])
        while True:
            if args.max_frames and n_frames >= args.max_frames:
                break
            if n_frames >= max_attempts:
                raise SystemExit(f"[{tag}] 读取尝试超上限 {max_attempts}，中止")
            ok, frame = cap.read()
            if not ok:
                # EOF 判据：已成功解码数达到元数据帧数后的失败 = 正常片尾
                if expected > 0 and n_success >= expected:
                    n_eof_tail += 1
                    break
                if n_frames == 0:
                    raise SystemExit(f"视频首帧读取失败 {video}")
                recovered = False
                for _ in range(3):
                    ok, frame = cap.read()
                    if ok:
                        recovered = True
                        break
                if not recovered:
                    frame_status[n_frames] = "missing"
                    missing_frames.append(n_frames)
                    n_missing += 1
                    wc.writerow([n_frames, "", "", "", "", ""])
                    n_frames += 1
                    continue
            n_success += 1
            if W is None:
                H, W = int(frame.shape[0]), int(frame.shape[1])
            n_infer_attempts += 1
            n_rec_before = len(_DET_RECORDER)
            try:
                t0 = time.perf_counter()
                r = model.track(
                    frame, persist=True, tracker=TRACKER_NAME,
                    imgsz=args.imgsz, conf=CONF_MAIN, iou=NMS_IOU_MAIN,
                    classes=classes, verbose=False,
                    max_det=MAX_DET_MAIN)[0]
                t_infer += time.perf_counter() - t0
            except Exception:  # 推理异常帧：invalid，不产出任何框
                frame_status[n_frames] = "invalid"
                infer_fail_frames.append(n_frames)
                n_infer_fail += 1
                # 钩子已触发后跟踪异常：剔除孤儿捕获，禁止重复记账
                # （否则该帧既记推理失败又占一条捕获，下一帧对账偏移）
                if len(_DET_RECORDER) > n_rec_before:
                    n_track_after_hook += len(_DET_RECORDER) - n_rec_before
                    del _DET_RECORDER[n_rec_before:]
                wc.writerow([n_frames, "", "", "", "", ""])
                n_frames += 1
                continue
            # ---- 钩子完整性：每帧捕获必须恰好前进 1（复审一.2）----
            advanced = len(_DET_RECORDER) - n_rec_before
            if advanced != 1:
                frame_status[n_frames] = "invalid"
                if advanced == 0:
                    hook_not_fired_frames.append(n_frames)
                    n_hook_not_fired += 1
                else:
                    # 重复记账：该帧捕获全部剔除，禁止污染后续对账
                    hook_double_frames.append(n_frames)
                    n_hook_double_fire += 1
                    del _DET_RECORDER[n_rec_before:]
                wc.writerow([n_frames, "", "", "", "", ""])
                n_frames += 1
                continue
            ts = frame_timestamp(cap, n_frames, fps, args.timestamp_basis,
                                 clock)
            if not math.isfinite(ts) or ts < 0:
                frame_status[n_frames] = "invalid"
                n_ts_invalid += 1
                del _DET_RECORDER[n_rec_before:]  # 时间戳非法：捕获剔除
                wc.writerow([n_frames, "", "", "", "", ""])
                n_frames += 1
                continue
            frame_status[n_frames] = "valid"
            # ---- dets 层：钩子捕获的 NMS 后、进跟踪器前检出 ----
            det = _DET_RECORDER[n_rec_before]
            if len(det) == 0:
                n_zero_det += 1          # 真实零检出（区别于钩子失效）
            n_d = 0
            for row in det:
                x1, y1, x2, y2, cf, _cls = (float(v) for v in row)
                wd.writerow([n_frames, round(x1, 1), round(y1, 1),
                             round(x2, 1), round(y2, 1), round(cf, 4), ts])
                n_d += 1
            # ---- tracks 层：track 返回框中仅有效身份（契约 §二）----
            boxes = r.boxes
            n_t = 0
            seen_tf = set()
            if boxes is not None and len(boxes):
                xyxy = boxes.xyxy.cpu().numpy()
                confs = boxes.conf.cpu().numpy()
                ids = boxes.id.int().cpu().numpy() \
                    if boxes.id is not None else np.full(len(xyxy), -1)
                for bb, c, tid in zip(xyxy, confs, ids):
                    x1, y1, x2, y2 = (float(v) for v in bb)
                    verdict = admit_track_row(int(tid), n_frames, x1, y1,
                                              x2, y2, seen_tf)
                    if verdict != "ok":
                        dropped[verdict] += 1
                        continue
                    seen_tf.add((int(tid), n_frames))
                    wt.writerow([n_frames, ts, int(tid),
                                 round(x1, 1), round(y1, 1),
                                 round(x2, 1), round(y2, 1),
                                 round(float(c), 4)] + bind_vals)
                    track_frames[int(tid)].append(n_frames)
                    n_t += 1
            # 数量比语义（复审一.9）：未经关联索引验证，仅轨迹观测/检出
            # 数量比，不宣称实际关联覆盖率
            n_unassigned = n_d - n_t
            ratio = round(n_t / n_d, 4) if n_d > 0 else ""
            wc.writerow([n_frames, ts, n_d, n_t, n_unassigned, ratio])
            n_frames += 1
    cap.release()

    # 钩子总账硬校验（互斥计数：每帧恰好计入一个终态，禁止重复记账）：
    # 捕获帧 + 推理异常 + 钩子未触发 + 钩子重复触发 + 时间戳非法 == 尝试数；
    # 推理异常中的"钩子触发后跟踪异常"单独计数（其孤儿捕获已剔除）。
    n_hooked = len(_DET_RECORDER)
    if n_hooked + n_infer_fail + n_hook_not_fired + n_hook_double_fire \
            + n_ts_invalid != n_infer_attempts:
        raise SystemExit(
            f"[{tag}] 钩子完整性对账失败：捕获 {n_hooked} + 推理失败 "
            f"{n_infer_fail} + 未触发 {n_hook_not_fired} + 重复触发 "
            f"{n_hook_double_fire} + 时间戳非法 {n_ts_invalid} != 尝试 "
            f"{n_infer_attempts}；dets 层不完整，禁止交付")
    if clock is not None:
        clock.finalize(tag)

    # 帧后跟踪健康分析（启发式候选，非 MOT 指标）
    n_tracks = len(track_frames)
    short_lived = {t: fs for t, fs in track_frames.items() if 1 < len(fs) < 15}
    breaks = 0
    for t, fs in track_frames.items():
        fs = sorted(fs)
        breaks += sum(1 for a, b in zip(fs, fs[1:]) if b - a > 1)
    last_pos, births = {}, {}
    with open(out_dir / "tracks.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            tid = int(row["track_id"])
            fi = int(row["frame_id"])
            cx = (float(row["x1"]) + float(row["x2"])) / 2
            cy = (float(row["y1"]) + float(row["y2"])) / 2
            last_pos[tid] = (fi, cx, cy)
            births.setdefault(tid, (fi, cx, cy))
    id_switch_cands = []
    for t2, (f2, cx2, cy2) in births.items():
        if len(track_frames[t2]) >= 15:
            continue
        for t1, (f1, cx1, cy1) in last_pos.items():
            if t1 != t2 and 0 < f2 - f1 <= 3 and \
                    (cx2 - cx1) ** 2 + (cy2 - cy1) ** 2 < 80 ** 2:
                id_switch_cands.append({"old_track": t1, "old_last_frame": f1,
                                        "new_track": t2, "new_first_frame": f2})
                break

    n_dets_total = sum(len(v) for v in _DET_RECORDER)
    n_tracked_rows = sum(len(fs) for fs in track_frames.values())
    summary = {
        # ---- 消费端契约 §三.2 顶层必需/可选键（load_run_metadata 直接读取）----
        "fps": fps,                       # 视频实际帧率，全精度
        "n_frames": expected,             # 完整预期帧数（元数据）
        "video": str(video),
        "session_id": args.session_id,    # 采集会话标识
        "detected_persons": int(n_dets_total),     # 全片检出总数（dets 层）
        "tracked_persons": int(n_tracked_rows),    # 有效身份轨迹观测总数
        # ---- 来源/绑定（复审一.4/一.5）----
        "source_id": video_info["source"]["source_id"],
        "camera_id": args.camera_id,      # 无实际绑定 = null（列省略）
        "camera_binding": "bound" if args.camera_id else "unbound",
        "timestamp_basis": args.timestamp_basis,
        "fps_source": video_info["fps_source"],
        # ---- 数量比（复审一.9：非关联覆盖率）----
        "unassigned_dets": int(n_dets_total - n_tracked_rows),
        "unassigned_dets_semantics": "算术差 detected_persons - "
                                     "tracked_persons（逐帧 n_dets - "
                                     "n_tracked）；不代表逐框身份关联证明"
                                     "（PR #16 二轮复审 P1.4）",
        "track_obs_to_det_ratio": round(n_tracked_rows / n_dets_total, 6)
        if n_dets_total > 0 else None,
        "ratio_semantics": "quantity_ratio（轨迹观测/检出数量比）；未经"
                           "关联索引验证，不宣称实际关联覆盖率",
        # ---- 模型与运行 ----
        "model": tag,
        "run_version": RUN_VERSION,
        "contract": CONTRACT_VERSION,
        "image_width": video_info["width"],
        "image_height": video_info["height"],
        "coordinate_system": COORD_SYS,
        "weights": str(MODELS[tag].relative_to(REPO)),
        "weights_sha256": weight_sha,
        "video_sha256": video_info["source"]["sha256"],
        "video_expected_frames": expected,
        "decoded_frames": n_success,
        "frames_processed": n_frames,
        "missing_frames": n_missing,
        "infer_fail_frames": n_infer_fail,
        "hook_not_fired_frames": n_hook_not_fired,
        "hook_double_fire_frames": n_hook_double_fire,
        "track_exception_after_hook": n_track_after_hook,
        "timestamp_invalid_frames": n_ts_invalid,
        "zero_det_frames": n_zero_det,
        "eof_tail_read_attempts": n_eof_tail,
        "max_frames_arg": args.max_frames,
        "det_hook_frames": n_hooked,      # 钩子捕获帧数（对账通过）
        "dets_source": "BYTETracker.update input (post-NMS, pre-track)",
        "dropped_track_rows": dict(dropped),
        # rect/输入形状留证（本模型运行作用域内实际值，P1.1 三轮修正）
        **input_evidence(model, _INPUT_SHAPES[shapes_before:]),
        "n_tracks": n_tracks,
        "n_short_lived_tracks_lt15": len(short_lived),
        "track_break_gaps_gt1": breaks,
        "id_switch_candidates": id_switch_cands,
        "processing": {"tracker": TRACKER_NAME, "imgsz": args.imgsz,
                       "conf": CONF_MAIN, "nms_iou": NMS_IOU_MAIN,
                       "max_det": MAX_DET_MAIN, "classes_filter": classes},
        "infer_ms_per_frame_mean": round(t_infer / max(n_success, 1) * 1000, 2),
        "ground_truth": {"status": "UNAVAILABLE", "mae": "N/A",
                         "note": "P0 火把节视频人工计数已正式取消"
                                 "（2026-11-28 统筹复审裁定）；后续定量评价"
                                 "采用受控采集数据"},
        "calibration": {"calibrated": False, "calibration_id": None,
                        "note": UNCALIBRATED_NOTE},
        "data_source": video_info["source"].get("description", ""),
        "authorization": video_info["source"].get("authorization", ""),
        "disclaimer": "x/y 为原图像素坐标（左上原点、y 向下）；dets 层含未"
                      "分配身份检出，tracks 层仅有效身份（track_id≥1）；"
                      "帧质量以 frame_status 为准，missing/invalid 帧计数为"
                      "空值（非真实零值）；轨迹数/断裂/疑似ID切换为启发式候选，"
                      "非 MOT 指标；track_det_count_ratio 为数量比语义；"
                      "未标定，物理尺度指标不可用；GT=UNAVAILABLE，MAE=N/A。",
    }
    (out_dir / "run_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(out_dir / "frame_status.csv", "w", newline="",
              encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame_id", "status"])
        for fid in sorted(frame_status):
            w.writerow([fid, frame_status[fid]])
    print(f"[{tag}] 完成: 处理 {n_frames} 帧, 解码 {n_success}/预期 {expected}, "
          f"missing {n_missing}, 推理失败 {n_infer_fail}, 钩子未触发 "
          f"{n_hook_not_fired}, 钩子重复 {n_hook_double_fire}, 真实零检出 "
          f"{n_zero_det}, 检出 {n_dets_total}, "
          f"轨迹观测 {n_tracked_rows}, 数量比 "
          f"{summary['track_obs_to_det_ratio']}, 轨迹 {n_tracks}, "
          f"{summary['infer_ms_per_frame_mean']}ms/帧, dets捕获 {n_hooked} 帧",
          flush=True)
    return summary, frame_status


# ---------------------------------------------------------------- 历史适配器

LEGACY_DETS_HEADER = ["frame_id", "x1", "y1", "x2", "y2", "conf", "ts"]
LEGACY_CURVE_HEADER = ["frame_id", "n_dets", "n_tracked", "ts"]


def legacy_ts_adapter(src_dir: Path, dst_dir: Path) -> dict:
    """旧 ts 格式 → v1.2 显式历史适配器（复审一.6：旧格式仅经本适配器支持）。

    逐文件重写 dets/count_curve 的 ts 列为 timestamp_s；tracks.csv 旧格式
    （ts/quality_status/-1 行）不在适配范围（须重新推理或人工转换）。
    返回留痕 dict；不写原目录。
    """
    src_dir, dst_dir = Path(src_dir), Path(dst_dir)
    if not src_dir.is_dir():
        raise SystemExit(f"适配源目录不存在: {src_dir}")
    dst_dir.mkdir(parents=True, exist_ok=True)
    trace = {"src": str(src_dir), "dst": str(dst_dir), "converted": []}
    for name in sorted(src_dir.glob("*.csv")):
        with open(name, encoding="utf-8") as f:
            rd = csv.reader(f)
            rows = list(rd)
        if not rows or "ts" not in rows[0]:
            continue
        idx = rows[0].index("ts")
        rows[0][idx] = "timestamp_s"
        out = dst_dir / name.name
        with open(out, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows(rows)
        trace["converted"].append({"file": name.name, "rows": len(rows) - 1})
    if not trace["converted"]:
        raise SystemExit(f"{src_dir} 无含 ts 列的 CSV，无可适配文件")
    (dst_dir / "legacy_adapter_trace.json").write_text(
        json.dumps(trace, ensure_ascii=False, indent=1), encoding="utf-8")
    return trace


# ---------------------------------------------------------------- 输出校验

VALID_STATUSES = ("valid", "missing", "invalid")
CURVE_HEADER = ["frame_id", "timestamp_s", "n_dets", "n_tracked",
                "n_unassigned", "track_det_count_ratio"]


def _check_frame_ids(errors, label, ids, exp_frames):
    """帧 ID 连续性/唯一性/非负（复审一.8）。"""
    if len(set(ids)) != len(ids):
        dup = sorted({i for i in ids if ids.count(i) > 1})[:5]
        errors.append(f"{label}: 帧 ID 重复 {dup}")
    if any(i < 0 for i in ids):
        errors.append(f"{label}: 存在负帧 ID")
    if exp_frames:
        missing = [i for i in range(exp_frames) if i not in set(ids)]
        if missing:
            errors.append(f"{label}: 帧 ID 不完整，缺 {len(missing)} 帧"
                          f"（如 {missing[:5]}）")


def validate_model_dir(out_dir: Path, expected_frames: int = None) -> list:
    """生产端接口测试用校验器（契约 v1.2 + 统筹复审 §一.8/一.9）。

    校验单个模型目录（扁平布局：dets/tracks/count_curve/frame_status.csv +
    run_summary.json）：时间戳、身份 ID、检测保留、完整帧状态、空场/异常
    语义、帧 ID 连续性/唯一性、逐帧 dets/tracks 行数核对、有限值检查、
    数量比一致性、绑定列一致、summary 必填与未标定/未绑定声明。
    返回错误列表（空 = 通过）。
    """
    errors = []
    out_dir = Path(out_dir)
    tracks_path = out_dir / "tracks.csv"
    dets_path = out_dir / "dets.csv"
    curve_path = out_dir / "count_curve.csv"
    status_path = out_dir / "frame_status.csv"
    summary_path = out_dir / "run_summary.json"
    for p in (tracks_path, dets_path, curve_path, status_path, summary_path):
        if not p.exists():
            errors.append(f"缺少文件 {p.name}")

    summary = None
    fps = None
    exp_frames = expected_frames
    if summary_path.exists():
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        fps = summary.get("fps")
        if not (isinstance(fps, (int, float)) and math.isfinite(fps)
                and fps > 0):
            errors.append(f"summary fps 非正有限值: {fps!r}")
        n_frames = summary.get("n_frames")
        if not (isinstance(n_frames, int) and not isinstance(n_frames, bool)
                and n_frames >= 0):
            errors.append(f"summary n_frames 非负整数: {n_frames!r}")
        else:
            exp_frames = expected_frames if expected_frames is not None \
                else n_frames
        for k in ("video", "session_id", "run_version", "source_id",
                  "timestamp_basis", "fps_source"):
            if not summary.get(k):
                errors.append(f"summary 缺少 {k}")
        for k in ("detected_persons", "tracked_persons", "unassigned_dets"):
            v = summary.get(k)
            if not (isinstance(v, int) and not isinstance(v, bool) and v >= 0):
                errors.append(f"summary {k} 非负整数: {v!r}")
        calib = summary.get("calibration") or {}
        if calib.get("calibrated") is not False:
            errors.append("未标定样本必须显式 calibration.calibrated=false")
        if calib.get("calibration_id") is not None:
            errors.append("无真实标定时 calibration_id 必须为 null（禁止虚构）")
        if summary.get("camera_binding") not in ("bound", "unbound"):
            errors.append("summary 必须声明 camera_binding(bound/unbound)")
        if summary.get("camera_binding") == "unbound" \
                and summary.get("camera_id") is not None:
            errors.append("camera_binding=unbound 时 camera_id 必须为 null")
        if summary.get("camera_binding") == "bound" \
                and not summary.get("camera_id"):
            errors.append("camera_binding=bound 时 camera_id 不能为空")

    # ---- frame_status：完整覆盖 + 合法状态值 + 帧 ID 连续唯一 ----
    status = {}
    status_loaded = False
    if status_path.exists():
        status_loaded = True
        ids = []
        with open(status_path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                s = r["status"].strip()
                if s not in VALID_STATUSES:
                    errors.append(f"frame_status 非法状态 {s!r}")
                status[int(r["frame_id"])] = s
                ids.append(int(r["frame_id"]))
        _check_frame_ids(errors, "frame_status", ids, exp_frames)

    # ---- count_curve：帧级语义、有限值、数量比一致性 ----
    curve = {}
    if curve_path.exists():
        ids = []
        with open(curve_path, encoding="utf-8") as f:
            rd = csv.DictReader(f)
            if rd.fieldnames != CURVE_HEADER:
                errors.append(f"count_curve 表头 {rd.fieldnames} != {CURVE_HEADER}")
            for r in rd:
                fid = int(r["frame_id"])
                ids.append(fid)
                curve[fid] = r
                if status_loaded and fid not in status:
                    errors.append(f"帧 {fid} 无帧状态记录（禁止默认 valid）")
                    continue
                ts_raw = r["timestamp_s"]
                st = status.get(fid, "valid")
                if st in ("missing", "invalid"):
                    if r["n_dets"] != "" or r["n_tracked"] != "":
                        errors.append(f"帧 {fid} 状态 {st} 但计数非空"
                                      f"（失败帧被当作有效场）")
                    if ts_raw != "" and (not math.isfinite(float(ts_raw))
                                         or float(ts_raw) < 0):
                        errors.append(f"帧 {fid} 失败帧时间戳非法: {ts_raw}")
                else:
                    if ts_raw == "":
                        errors.append(f"有效帧 {fid} 时间戳为空")
                        continue
                    ts = float(ts_raw)
                    if not math.isfinite(ts) or ts < 0:
                        errors.append(f"帧 {fid} 时间戳非有限或负: {ts}")
                    if r["n_dets"] == "":
                        errors.append(f"有效帧 {fid} 计数为空（有效空场必须显式 0）")
                        continue
                    nd, nt, nu = int(r["n_dets"]), int(r["n_tracked"]), \
                        int(r["n_unassigned"])
                    if nt + nu != nd:
                        errors.append(f"帧 {fid} 数量比算术不成立: {nt}+{nu}!={nd}")
                    if not (0 <= nt <= nd):
                        errors.append(f"帧 {fid} n_tracked {nt} 越界")
                    if nd == 0 and (nt != 0 or nu != 0):
                        errors.append(f"帧 {fid} 空场计数非零")
                    if nd > 0:
                        ratio = float(r["track_det_count_ratio"])
                        if not (0.0 <= ratio <= 1.0):
                            errors.append(f"帧 {fid} 数量比越界 {ratio}")
                        if abs(ratio - round(nt / nd, 4)) > 1e-9:
                            errors.append(f"帧 {fid} 数量比不一致: 记录 {ratio}"
                                          f" != 重算 {round(nt / nd, 4)}")
                    elif r["track_det_count_ratio"] != "":
                        errors.append(f"帧 {fid} 无检出但数量比非空")
        _check_frame_ids(errors, "count_curve", ids, exp_frames)

    # ---- dets 层：检出保留（含未关联）+ 有限值 ----
    det_rows = 0
    per_frame_dets = defaultdict(int)
    if dets_path.exists():
        with open(dets_path, encoding="utf-8") as f:
            rd = csv.DictReader(f)
            if rd.fieldnames != ["frame_id", "x1", "y1", "x2", "y2", "conf",
                                 "timestamp_s"]:
                errors.append(f"dets 表头异常 {rd.fieldnames}（旧 ts 名须经"
                              " legacy_ts_adapter 转换）")
            else:
                for r in rd:
                    det_rows += 1
                    fid = int(r["frame_id"])
                    per_frame_dets[fid] += 1
                    if exp_frames is not None and not (0 <= fid < exp_frames):
                        errors.append(f"dets 帧 {fid} 超出范围 "
                                      f"[0,{exp_frames})")
                    if status_loaded:
                        st = status.get(fid)
                        if st is None:
                            errors.append(f"dets 帧 {fid} 无帧状态记录"
                                          f"（禁止默认 valid）")
                        elif st != "valid":
                            errors.append(f"dets 帧 {fid} 状态 {st}，"
                                          "检出行残留（失败帧必须清空）")
                    vals = [float(r[k]) for k in ("x1", "y1", "x2", "y2",
                                                  "conf", "timestamp_s")]
                    if not all(math.isfinite(v) for v in vals):
                        errors.append(f"dets 帧 {fid} 含非有限值")
                    if not (0.0 <= vals[4] <= 1.0):
                        errors.append(f"dets 帧 {fid} conf 越界 {vals[4]}")
                    if fps and summary and summary.get("timestamp_basis") \
                            == "frame_index_over_fps" \
                            and abs(vals[5] - fid / fps) > 1e-9:
                        errors.append(f"dets 帧 {fid} 时间戳 {vals[5]} != "
                                      f"frame_id/fps={fid / fps}")

    # ---- tracks 层：契约 §二 硬约束 ----
    trk_rows = 0
    per_frame_trks = defaultdict(int)
    seen_tf = set()
    bind_col_vals = {}
    if tracks_path.exists():
        with open(tracks_path, encoding="utf-8") as f:
            rd = csv.DictReader(f)
            ts_col_present = "timestamp_s" in (rd.fieldnames or [])
            if not ts_col_present:
                errors.append("tracks 缺少 timestamp_s 列（旧 ts 名已废弃）")
            for i, r in enumerate(rd):
                if not ts_col_present:
                    break
                trk_rows += 1
                fid = int(r["frame_id"])
                per_frame_trks[fid] += 1
                if exp_frames is not None and not (0 <= fid < exp_frames):
                    errors.append(f"tracks 第{i}行帧 {fid} 超出范围 "
                                  f"[0,{exp_frames})")
                if status_loaded:
                    st = status.get(fid)
                    if st is None:
                        errors.append(f"tracks 第{i}行帧 {fid} 无帧状态记录"
                                      f"（禁止默认 valid）")
                    elif st != "valid":
                        errors.append(f"tracks 第{i}行帧 {fid} 状态 {st}，"
                                      "轨迹行残留（失败帧必须清空）")
                tid = int(r["track_id"])
                if tid < 1:
                    errors.append(f"tracks 第{i}行非法 track_id {tid}（须 ≥1）")
                if fid < 0:
                    errors.append(f"tracks 第{i}行非法 frame_id {fid}")
                if (tid, fid) in seen_tf:
                    errors.append(f"tracks 重复 (track_id,frame_id)=({tid},{fid})")
                seen_tf.add((tid, fid))
                x1, y1, x2, y2 = (float(r[k]) for k in ("x1", "y1", "x2", "y2"))
                if not (math.isfinite(x1) and math.isfinite(y1)
                        and math.isfinite(x2) and math.isfinite(y2)) \
                        or x2 <= x1 or y2 <= y1:
                    errors.append(f"tracks 第{i}行退化/非有限框")
                cf = float(r["conf"])
                if not math.isfinite(cf) or not (0.0 <= cf <= 1.0):
                    errors.append(f"tracks 第{i}行 conf 越界 {cf}")
                if fps and (ts_raw_t := r.get("timestamp_s")):
                    ts = float(ts_raw_t)
                    if not math.isfinite(ts) or ts < 0:
                        errors.append(f"tracks 第{i}行时间戳非法 {ts}")
                    elif summary and summary.get("timestamp_basis") == \
                            "frame_index_over_fps" \
                            and abs(ts - fid / fps) > 1e-9:
                        errors.append(f"tracks 第{i}行时间戳 {ts} != "
                                      f"frame_id/fps={fid / fps}")
                for k in ("camera_id", "image_width", "image_height",
                          "coordinate_system"):
                    if k == "camera_id" and summary is not None \
                            and summary.get("camera_binding") == "unbound":
                        if r.get(k) not in (None, ""):
                            errors.append("unbound 样本不得输出 camera_id 列值")
                        continue
                    v = r.get(k)
                    if v in (None, ""):
                        if k != "camera_id":
                            errors.append(f"tracks 第{i}行缺绑定列 {k}")
                    elif k not in bind_col_vals:
                        bind_col_vals[k] = v
                    elif bind_col_vals[k] != v:
                        errors.append(f"tracks 绑定列 {k} 整列不一致")
        # 逐帧行数与计数核对（复审一.8）
        for fid, r in curve.items():
            if r["n_dets"] == "":
                continue
            if per_frame_dets.get(fid, 0) != int(r["n_dets"]):
                errors.append(f"帧 {fid} dets 行数 {per_frame_dets.get(fid, 0)}"
                              f" != count_curve n_dets {r['n_dets']}")
            if per_frame_trks.get(fid, 0) != int(r["n_tracked"]):
                errors.append(f"帧 {fid} tracks 行数 {per_frame_trks.get(fid, 0)}"
                              f" != count_curve n_tracked {r['n_tracked']}")
    if trk_rows > det_rows:
        errors.append("tracks 行数大于 dets 行数（检出未完整保留）")
    if summary is not None:
        if summary.get("detected_persons") != det_rows:
            errors.append(f"summary detected_persons "
                          f"{summary.get('detected_persons')} != dets 实际行数 "
                          f"{det_rows}")
        if summary.get("tracked_persons") != trk_rows:
            errors.append(f"summary tracked_persons "
                          f"{summary.get('tracked_persons')} != tracks 实际行数 "
                          f"{trk_rows}")
        if summary.get("unassigned_dets") != det_rows - trk_rows:
            errors.append("summary unassigned_dets != detected - tracked")
        if det_rows > 0:
            recomputed = round(trk_rows / det_rows, 6)
            if abs(summary.get("track_obs_to_det_ratio", -1) - recomputed) > 1e-9:
                errors.append(f"summary 数量比 {summary.get('track_obs_to_det_ratio')}"
                              f" != 重算 {recomputed}")
    return errors


def merge_frame_status(per_model_status: dict, tags: list,
                       spans: dict) -> tuple:
    """合并多模型帧状态（invalid > missing > valid；不一致计数）。

    复审 P0（帧状态与运行完整性）：**禁止对缺少记录的模型默认 valid**——
    每模型必须完整覆盖 0..spans[m]-1；缺记录帧计入 gaps 并取最重语义
    invalid，由调用方硬失败。返回 (merged, disagreements, gaps)。
    """
    span = spans[tags[0]]
    merged, disagreements, gaps = {}, 0, 0
    for fid in range(span):
        sts = []
        for m in tags:
            if fid >= spans[m] or fid not in per_model_status[m]:
                sts.append("__gap__")
            else:
                sts.append(per_model_status[m][fid])
        if "__gap__" in sts:
            gaps += 1
            merged[fid] = "invalid"      # 无法证明有效，取最重语义
        elif len(set(sts)) > 1:
            disagreements += 1
            merged[fid] = "invalid" if "invalid" in sts else "missing"
        else:
            merged[fid] = sts[0]
    return merged, disagreements, gaps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--outdir",
                    default=str(REPO / "outputs" / "exp_rq3_video_eval_v1_2_sample"))
    ap.add_argument("--models", default="B0,E0,E4a", help="逗号分隔，默认全跑")
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--count-points", type=int, default=10,
                    help="人工计数固定时点数（默认 10，等距全片）")
    ap.add_argument("--camera-id", default=None,
                    help="真实相机绑定标识；不提供 = unbound（列省略、null 声明，"
                         "禁止虚构 cam_unknown）")
    ap.add_argument("--session-id", default=None,
                    help="采集会话标识（契约 §三.2/三.3，正式交付必须显式提供）")
    ap.add_argument("--timestamp-basis",
                    choices=["frame_index_over_fps", "acquisition"],
                    default="frame_index_over_fps",
                    help="frame_index_over_fps=离线固定帧率视频；acquisition="
                         "实时相机/变帧率（逐帧解码时间戳，禁固定帧率公式）")
    ap.add_argument("--fps-override", type=float, default=None,
                    help="显式 FPS 覆盖（须声明；禁止依赖静默 30fps 回退）")
    ap.add_argument("--legacy-convert", nargs=2, metavar=("SRC", "DST"),
                    default=None, help="旧 ts 格式历史适配器（只重写 dets/"
                                       "count_curve 列名，留痕 trace）")
    ap.add_argument("--force", action="store_true",
                    help="允许覆盖输出目录已有产物（默认禁止：已冻结目录必须"
                         "另选 --outdir，P1.3 输出目录安全）")
    args = ap.parse_args()

    if args.legacy_convert:
        trace = legacy_ts_adapter(Path(args.legacy_convert[0]),
                                  Path(args.legacy_convert[1]))
        print(json.dumps(trace, ensure_ascii=False, indent=1))
        return

    video = Path(args.video).resolve()
    if not video.exists():
        raise SystemExit(f"视频不存在 {video}")
    out_root = Path(args.outdir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    if (out_root / "run_summary.json").exists() and not args.force:
        raise SystemExit(
            f"输出目录已含已冻结产物（{out_root}/run_summary.json），禁止默认"
            "覆盖（P1.3）：请另选 --outdir（冒烟/新运行使用独立目录），或显式 "
            "--force 确认废弃旧产物")
    if not args.session_id:
        raise SystemExit("正式交付必须显式提供 --session-id（采集会话标识）")

    cap = cv2.VideoCapture(str(video))
    raw_fps = cap.get(cv2.CAP_PROP_FPS)
    n_meta = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    meta_fps, fps_source = resolve_fps(raw_fps, args.fps_override)
    source = verify_video_source(video)
    print(f"视频登记核验通过 {source['source_id']}（{source['sha256'][:16]}…）"
          f" 元数据 {n_meta} 帧 @ {meta_fps}fps（{fps_source}，"
          f"时间基 {args.timestamp_basis}）", flush=True)

    video_info = {"meta_fps": meta_fps, "width": W, "height": H,
                  "meta_frames": n_meta, "source": source,
                  "fps_source": fps_source}
    points = fix_count_points(n_meta, args.count_points, meta_fps)
    (out_root / "count_points.json").write_text(
        json.dumps(points, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(out_root / "count_points_worksheet.csv", "w", newline="",
              encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["seq", "frame_id", "timestamp_s", "human_count"])
        for p in points:
            w.writerow([p["seq"], p["frame_id"], p["timestamp_s"], ""])
    print(f"人工计数时点已固定 {len(points)} 个（P0 人工计数已取消，"
          "worksheet 仅存档不等待回填）", flush=True)

    install_det_recorder()
    install_input_shape_recorder()
    assert_recorders_installed()
    tags = [t.strip() for t in args.models.split(",") if t.strip()]
    results, per_model_status = {}, {}
    for tag in tags:
        if tag not in MODELS:
            raise SystemExit(f"未知模型 {tag}，可选 {list(MODELS)}")
        results[tag], per_model_status[tag] = run_model(
            tag, video, out_root, args, meta_fps, video_info)

    spans = {m: results[m]["frames_processed"] for m in tags}
    if len(set(spans.values())) != 1:
        raise SystemExit(f"各模型处理帧数不一致 {spans}，禁止合并帧状态")
    merged, disagreements, gaps = merge_frame_status(
        per_model_status, tags, spans)
    if gaps:
        raise SystemExit(f"帧状态覆盖缺口 {gaps} 帧（禁止对缺记录模型默认 "
                         "valid），禁止交付")
    span = spans[tags[0]]
    with open(out_root / "frame_status.csv", "w", newline="",
              encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame_id", "status"])
        for fid in range(span):
            w.writerow([fid, merged[fid]])

    per_model_meta = {}
    for tag in tags:
        s = results[tag]
        per_model_meta[tag] = {
            "detected_persons": s["detected_persons"],
            "tracked_persons": s["tracked_persons"],
            "unassigned_dets": s["unassigned_dets"],
            "unassigned_dets_semantics": "算术差 detected - tracked，"
                                         "非逐框身份关联证明",
            "track_obs_to_det_ratio": s["track_obs_to_det_ratio"],
            "frames_processed": s["frames_processed"],
            "run_mode": "truncated_smoke" if args.max_frames else "full_run",
            "summary_file": f"{tag.lower()}/run_summary.json",
        }
    # 实际模型输入留证（P1.1）：逐模型在 run_model 作用域内记录并经
    # summary 返回，此处仅聚合（main 中无 model 变量，三轮修正作用域缺陷）
    shapes_union = sorted({tuple(s) for t in tags
                           for s in
                           results[t].get("input_shapes_observed", [])})
    rect_per_model = {t: {"rect": results[t].get("rect"),
                          "rect_status": results[t].get("rect_status")}
                      for t in tags}
    run_meta = {
        "fps": meta_fps,
        "n_frames": n_meta,
        "video": str(video),
        "video_sha256": source["sha256"],
        "session_id": args.session_id,
        "source_id": source["source_id"],
        "camera_id": args.camera_id,
        "camera_binding": "bound" if args.camera_id else "unbound",
        "coordinate_system": COORD_SYS,
        "image_width": W, "image_height": H,
        "timestamp_basis": args.timestamp_basis,
        "fps_source": fps_source,
        "run_version": RUN_VERSION,
        "contract": CONTRACT_VERSION,
        "models": tags,
        "processing": {"tracker": TRACKER_NAME, "imgsz": args.imgsz,
                       "rect_per_model": rect_per_model, "conf": CONF_MAIN,
                       "nms_iou": NMS_IOU_MAIN, "max_det": MAX_DET_MAIN,
                       "classes_filter": {t: results[t]["processing"]
                                          ["classes_filter"] for t in tags}},
        "input_shapes_observed": [list(s) for s in shapes_union],
        "input_shape_note": "input_shapes_observed 为各模型 letterbox 后"
                            "实际模型输入张量形状的并集（逐模型记录见 "
                            "<model>/run_summary.json input_shapes_observed "
                            "与 rect/rect_status）；本结果为 ultralytics "
                            "track 链路产物，不得直接解释为固定 1280 方形"
                            "板端输入的等价验证，板端等价性待 RK3588 集成线"
                            "实测（P1.1）",
        "frame_status_merge_rule": "invalid > missing > valid；模型不一致计"
                                   "数；禁止对缺记录模型默认 valid（覆盖缺口"
                                   "硬失败）",
        "frame_status_disagreements_between_models": disagreements,
        "count_points_kept": len(points),
        "ground_truth": {"status": "UNAVAILABLE", "mae": "N/A",
                         "note": "P0 火把节视频人工计数已正式取消"
                                 "（2026-11-28 统筹复审裁定）"},
        "calibration_status": {"calibrated": False, "calibration_id": None,
                               "note": UNCALIBRATED_NOTE},
        "data_source": source.get("description", ""),
        "authorization": source.get("authorization", ""),
        "per_model": per_model_meta,
        "consumer_note": "消费端入口 zone_metrics_v1.load_run_metadata 按模型"
                         "读取 <model>/run_summary.json；rq2_real_consumption"
                         "_test.py 可直接以 <model>/ 目录为样本目录消费"
                         "（tracks.csv/frame_status.csv 同名就绪）。",
    }
    (out_root / "run_summary.json").write_text(
        json.dumps(run_meta, ensure_ascii=False, indent=1), encoding="utf-8")

    manifest = {
        "generated_by": RUN_VERSION,
        "contract": CONTRACT_VERSION,
        "video": {"path": str(video), "sha256": source["sha256"],
                  "source_id": source["source_id"]},
        "session_id": args.session_id,
        "camera_id": args.camera_id,
        "camera_binding": run_meta["camera_binding"],
        "data_source": run_meta["data_source"],
        "authorization": run_meta["authorization"],
        "calibration_status": run_meta["calibration_status"],
        "ground_truth": run_meta["ground_truth"],
        "files": [],
    }
    for p in sorted(out_root.rglob("*")):
        if p.is_file() and p.name != "delivery_manifest.json" \
                and not p.name.startswith("_neutral_init"):
            manifest["files"].append({
                "path": str(p.relative_to(out_root)).replace("\\", "/"),
                "sha256": sha256_of(p), "bytes": p.stat().st_size})
    (out_root / "delivery_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")

    # 自检：交付前跑接口校验器（截断运行按实际处理帧数核帧状态完整性）
    all_errors = []
    for tag in tags:
        exp = results[tag]["frames_processed"] if args.max_frames else None
        errs = validate_model_dir(out_root / tag.lower(), expected_frames=exp)
        for e in errs:
            all_errors.append(f"[{tag}] {e}")
    if all_errors:
        raise SystemExit("接口校验失败，禁止交付：\n" + "\n".join(all_errors))
    print(f"模型间 frame_status 不一致 {disagreements} 处；接口校验全部通过；"
          f"全部完成 → {out_root}", flush=True)


if __name__ == "__main__":
    main()

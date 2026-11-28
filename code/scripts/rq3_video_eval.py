# -*- coding: utf-8 -*-
"""RQ3 视频评价 v3（2026-11-27 最终交付核验整改二 + 契约 v1.0 §五）。

三层数据语义独立（契约 §4.0）：
1. `dets_<model>.csv`：NMS 后、进 ByteTrack **更新前**的逐帧检出全集
   （钩子捕获 `BYTETracker.update` 的输入，非 track 返回框）；身份剥离；
2. `tracks_<model>.csv`：有效身份轨迹（契约 §二：track_id≥1，-1/0 禁入；
   timestamp_s 全精度 = frame_id/fps；绑定列 coordinate_system=
   `image_px_top_left_y_down` 为当前唯一合法值）；
3. `frame_status_<model>.csv`：逐帧 valid/missing/invalid（契约 §三.1）。
   missing=视频本身缺帧；invalid=解码失败/推理异常；未列出=valid。
   EOF 片尾重复读取尝试**不计缺失**（实测本视频解码恰 1313 帧=元数据 1313，
   EOF 后读取失败属正常片尾，v2 曾误记 11 帧 missing，本版修复）。

每模型独立推理质量状态（decoded/expected/missing/infer_fail/eof_tail），
禁止跨模型 setdefault 吞状态；count_curve 对 missing/invalid 帧输出空值
（明确无效语义，MAE 不得当真实零值）；人工计数 10 时点推理前固定不变；
视频 SHA-256 核验（变更即拒绝运行）。

用法（在 code/ 目录下）：
    .venv/Scripts/python scripts/rq3_video_eval.py \
        --video ../data/raw/baseline_video_sample04.mp4 \
        --camera-id cam_sample04_p0 --outdir outputs/exp_rq3_video_eval_v3
"""
import argparse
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
# 授权视频指纹（火把节授权红线：仅本地推理；指纹变更必须人工确认）
KNOWN_VIDEO_SHA256_PREFIX = "08ce59bd6eadded4"

# ---- ByteTrack 更新前检出捕获（dets 层数据源）----
_DET_RECORDER = []       # 每模型清空；元素 = update 输入 ndarray (N,6) xyxy,conf,cls
_BT_UPDATE_ORIG = None


def install_det_recorder():
    """钩 BYTETracker.update：输入即 NMS 后、进跟踪器前的检出（原图坐标）。"""
    global _BT_UPDATE_ORIG
    if _BT_UPDATE_ORIG is not None:
        return
    from ultralytics.trackers.byte_tracker import BYTETracker
    _BT_UPDATE_ORIG = BYTETracker.update

    def _patched(self, results, img=None, feats=None, **kwargs):
        arr = results.data if hasattr(results, "data") else results
        _DET_RECORDER.append(np.asarray(arr, dtype=np.float32).reshape(-1, 6))
        return _BT_UPDATE_ORIG(self, results, img=img, feats=feats, **kwargs)

    BYTETracker.update = _patched


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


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


def run_model(tag: str, video: Path, out_root: Path, args,
              fps_video: float, video_info: dict) -> dict:
    out_dir = out_root / tag.lower()
    out_dir.mkdir(parents=True, exist_ok=True)
    weight_sha = verify_weight(tag)
    model = load_model(tag, out_root)
    classes = [PERSON_CLASS] if tag == "B0" else None

    cap = cv2.VideoCapture(str(video))
    fps = fps_video or 30.0
    dets_path = out_dir / f"dets_{tag.lower()}.csv"
    tracks_path = out_dir / f"tracks_{tag.lower()}.csv"
    curve_path = out_dir / f"count_curve_{tag.lower()}.csv"
    status_path = out_dir / f"frame_status_{tag.lower()}.csv"

    bind_vals = [args.camera_id, video_info["width"], video_info["height"],
                 COORD_SYS] if args.camera_id else \
                [None, video_info["width"], video_info["height"], COORD_SYS]
    bind_cols = ["camera_id", "image_width", "image_height",
                 "coordinate_system"] if args.camera_id else \
                ["image_width", "image_height", "coordinate_system"]

    _DET_RECORDER.clear()
    track_frames = defaultdict(list)
    t_infer = 0.0
    n_frames = 0            # 帧号（= 读取尝试序号，含失败）
    n_success = 0           # 成功解码帧数（真实值，非循环次数）
    n_missing = 0           # 视频本身缺帧（EOF 之前读取失败且重试无效）
    n_infer_fail = 0
    n_eof_tail = 0          # EOF 后读取尝试次数（正常片尾，不计缺失）
    missing_frames, infer_fail_frames = [], []
    dropped = defaultdict(int)
    frame_status = {}
    W = H = None
    expected = video_info["meta_frames"]     # 元数据帧数（本视频 1313）
    max_attempts = max(3 * expected, expected + 300) if expected else 100000

    with open(dets_path, "w", newline="", encoding="utf-8") as fd, \
         open(tracks_path, "w", newline="", encoding="utf-8") as ft, \
         open(curve_path, "w", newline="", encoding="utf-8") as fc:
        wd = csv.writer(fd)
        wd.writerow(["frame_id", "x1", "y1", "x2", "y2", "conf", "ts"])
        wt = csv.writer(ft)
        wt.writerow(["frame_id", "timestamp_s", "track_id",
                     "x1", "y1", "x2", "y2", "conf"] + bind_cols)
        wc = csv.writer(fc)
        wc.writerow(["frame_id", "n_dets", "n_tracked", "ts"])
        while True:
            if args.max_frames and n_frames >= args.max_frames:
                break
            if n_frames >= max_attempts:
                raise SystemExit(f"[{tag}] 读取尝试超上限 {max_attempts}，中止")
            ok, frame = cap.read()
            if not ok:
                # EOF 判据：已成功解码数达到元数据帧数后的失败 = 正常片尾，
                # 显式停止且不记缺失（v2 曾把 11 次片尾读取失败误记 missing）
                if expected > 0 and n_success >= expected:
                    break
                if n_frames == 0:
                    raise SystemExit(f"视频首帧读取失败 {video}")
                # 中段失败：重试 3 次后仍失败才记 missing（视频本身缺帧）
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
                    wc.writerow([n_frames, "", "", n_frames / fps])
                    n_frames += 1
                    continue
            n_success += 1
            if W is None:
                H, W = int(frame.shape[0]), int(frame.shape[1])
            ts = n_frames / fps          # 契约 §4.3：frame_id/fps，全精度
            n_rec_before = len(_DET_RECORDER)
            try:
                t0 = time.perf_counter()
                r = model.track(
                    frame, persist=True, tracker="bytetrack.yaml",
                    imgsz=args.imgsz, conf=CONF_MAIN, iou=NMS_IOU_MAIN,
                    classes=classes, verbose=False,
                    max_det=MAX_DET_MAIN)[0]
                t_infer += time.perf_counter() - t0
            except Exception:  # 推理异常帧：invalid，不产出任何框
                frame_status[n_frames] = "invalid"
                infer_fail_frames.append(n_frames)
                n_infer_fail += 1
                wc.writerow([n_frames, "", "", ts])
                n_frames += 1
                continue
            frame_status[n_frames] = "valid"
            # ---- dets 层：钩子捕获的 NMS 后、进跟踪器前检出 ----
            det = _DET_RECORDER[n_rec_before] \
                if len(_DET_RECORDER) > n_rec_before else np.zeros((0, 6))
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
            wc.writerow([n_frames, n_d, n_t, ts])
            n_frames += 1
    cap.release()

    # 帧后跟踪健康分析（同 v2 口径：breaks=轨迹内部断档；ID 切换候选=
    # 短命新身份在 80px/3 帧内接续某轨迹末位置）
    n_tracks = len(track_frames)
    short_lived = {t: fs for t, fs in track_frames.items() if 1 < len(fs) < 15}
    breaks = 0
    for t, fs in track_frames.items():
        fs = sorted(fs)
        breaks += sum(1 for a, b in zip(fs, fs[1:]) if b - a > 1)
    last_pos, births = {}, {}
    with open(tracks_path, encoding="utf-8") as f:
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

    det_frames = len(_DET_RECORDER)
    summary = {
        "model": tag,
        "weights": str(MODELS[tag].relative_to(REPO)),
        "weights_sha256": weight_sha,
        "video": str(video),
        "video_sha256": video_info["sha256"],
        "video_meta_fps": fps_video,            # 全精度（契约 §三.2）
        "fps_used": fps,
        "video_expected_frames": expected,      # 元数据预期帧数
        "decoded_frames": n_success,            # 实际成功解码（非循环次数）
        "missing_frames": n_missing,            # 视频本身缺帧（EOF 前）
        "infer_fail_frames": n_infer_fail,      # 推理异常（invalid）
        "eof_tail_read_attempts": n_eof_tail,   # 正常片尾读取尝试（不计缺失）
        "max_frames_arg": args.max_frames,
        "frames_processed": n_frames,
        "det_hook_frames": det_frames,          # 钩子捕获帧数（应 == 成功推理帧）
        "dets_source": "BYTETracker.update input (post-NMS, pre-track)",
        "dropped_track_rows": dict(dropped),
        "n_dets_total": None,   # main 汇总时回填
        "n_tracks": n_tracks,
        "n_short_lived_tracks_lt15": len(short_lived),
        "track_break_gaps_gt1": breaks,
        "id_switch_candidates": id_switch_cands,
        "infer_ms_per_frame_mean": round(t_infer / max(n_success, 1) * 1000, 2),
        "disclaimer": "x/y 为原图像素坐标（左上原点、y 向下）；检测与跟踪"
                      " MAE 分列（dets/tracks 拆分口径）；帧质量以"
                      " frame_status 为准，missing/invalid 帧计数为空值"
                      "（非真实零值）；标准 MOT 指标评价",
    }
    (out_dir / f"summary_{tag.lower()}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(status_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame_id", "status"])
        for fid in sorted(frame_status):
            w.writerow([fid, frame_status[fid]])
    print(f"[{tag}] 完成: 处理 {n_frames} 帧, 成功解码 {n_success}/预期 {expected}, "
          f"missing {n_missing}, 推理失败 {n_infer_fail}, 轨迹 {n_tracks}, "
          f"疑似ID切换 {len(id_switch_cands)}, "
          f"{summary['infer_ms_per_frame_mean']}ms/帧, dets捕获 {det_frames} 帧",
          flush=True)
    return summary, frame_status


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--outdir", default=str(REPO / "outputs" / "exp_rq3_video_eval_v3"))
    ap.add_argument("--models", default="B0,E0,E4a", help="逗号分隔，默认全跑")
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--count-points", type=int, default=10,
                    help="人工计数固定时点数（默认 10，等距全片）")
    ap.add_argument("--camera-id", default="cam_unknown",
                    help="绑定元数据 camera_id（非伪造标定，仅标识来源）")
    args = ap.parse_args()

    video = Path(args.video).resolve()
    if not video.exists():
        raise SystemExit(f"视频不存在 {video}")
    out_root = Path(args.outdir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(video))
    meta_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n_meta = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    vsha = sha256_of(video)
    if not vsha.startswith(KNOWN_VIDEO_SHA256_PREFIX):
        raise SystemExit(f"视频 SHA-256 与登记不符（{vsha[:16]}…），"
                         f"授权红线：变更须人工确认后更新 KNOWN_VIDEO_SHA256_PREFIX")
    video_info = {"meta_fps": meta_fps, "width": W, "height": H,
                  "sha256": vsha, "meta_frames": n_meta}
    print(f"视频指纹核验通过 {vsha[:16]}… 元数据 {n_meta} 帧 @ {meta_fps}fps",
          flush=True)

    points = fix_count_points(n_meta, args.count_points, meta_fps)
    (out_root / "count_points.json").write_text(
        json.dumps(points, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(out_root / "count_points_worksheet.csv", "w", newline="",
              encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["seq", "frame_id", "timestamp_s", "human_count"])
        for p in points:
            w.writerow([p["seq"], p["frame_id"], p["timestamp_s"], ""])
    print(f"人工计数时点已固定 {len(points)} 个（基于元数据 {n_meta} 帧）",
          flush=True)

    install_det_recorder()
    tags = [t.strip() for t in args.models.split(",") if t.strip()]
    results, per_model_status = {}, {}
    for tag in tags:
        if tag not in MODELS:
            raise SystemExit(f"未知模型 {tag}，可选 {list(MODELS)}")
        results[tag], per_model_status[tag] = run_model(
            tag, video, out_root, args, meta_fps, video_info)

    # 每模型独立质量状态；合并取最重语义（invalid > missing > valid），
    # 并记录模型间状态不一致（禁止 setdefault 吞掉任一模型失败）
    all_fids = sorted({f for st in per_model_status.values() for f in st})
    merged, disagreements = {}, 0
    for fid in all_fids:
        sts = [per_model_status[m].get(fid, "valid") for m in tags]
        if len(set(sts)) > 1:
            disagreements += 1
        if "invalid" in sts:
            merged[fid] = "invalid"
        elif "missing" in sts:
            merged[fid] = "missing"
        else:
            merged[fid] = "valid"
    with open(out_root / "frame_status.csv", "w", newline="",
              encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame_id", "status"])
        for fid in all_fids:
            w.writerow([fid, merged[fid]])

    for tag in tags:
        curve = out_root / tag.lower() / f"count_curve_{tag.lower()}.csv"
        det = trk = val = 0
        with open(curve, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["n_dets"] == "":
                    continue     # missing/invalid 帧：空值非零值
                val += 1
                det += int(row["n_dets"])
                trk += int(row["n_tracked"])
        results[tag]["n_valid_frames_counted"] = val
        results[tag]["total_dets"] = det
        results[tag]["total_tracked_rows"] = trk
    run_meta = {
        "video": str(video), "video_sha256": vsha,
        "video_meta_fps_full_precision": meta_fps,
        "video_expected_frames": n_meta,
        "models": tags, "imgsz": args.imgsz,
        "contract": "RQ2-RQ3 轨迹数据接口契约 v1.0",
        "coordinate_system": COORD_SYS,
        "frame_status_merge_rule": "invalid > missing > valid；模型不一致计数",
        "frame_status_disagreements_between_models": disagreements,
        "count_points_kept": len(points),
    }
    (out_root / "run_summary.json").write_text(
        json.dumps({"meta": run_meta, "results": results},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"模型间 frame_status 不一致 {disagreements} 处；全部完成 → {out_root}",
          flush=True)


if __name__ == "__main__":
    main()

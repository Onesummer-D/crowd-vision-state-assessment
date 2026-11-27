# -*- coding: utf-8 -*-
"""RQ3 真实视频对照评价 v3：契约 v1.0 对齐版
（docs/RQ2_RQ3轨迹数据接口契约.md §五 生产端整改，2026-11-27）。

相对 v2 的整改（逐项对应契约 §五 与 §一 差异表）：
1. **timestamp_s**：轨迹层列名 `ts` → `timestamp_s`（契约 §五 P0-1）；
   取值 = frame_id / fps（视频实际帧率全精度，来源 cv2.CAP_PROP_FPS），
   保留 6 位小数，禁用推理墙钟（契约 §4.3）。
2. **三层数据分离**（契约 §4.0）：dets_<model>.csv 逐帧检出全集（身份剥离，
   不消费层）；tracks_<model>.csv 仅有效身份轨迹（唯一消费面）；
   frame_status.csv 逐帧质量状态。缺失帧/推理失败/有效空场/跟踪未确认
   四态独立表达。
3. **track_id=-1 禁入轨迹**（契约 §五 P0-2）：ByteTrack 未分配哨兵 -1 与
   保留值 0 均不写入轨迹 CSV（计数留痕 dropped_unassigned_id_rows /
   dropped_reserved_id_rows）；同帧 (track_id, frame_id) 唯一性守卫
   （dropped_same_frame_id_duplicates）；退化框剔除计数
   （dropped_degenerate_box_rows）。
4. **frame_status.csv**（契约 §五 P0-3）：逐帧 valid/missing/invalid；
   OpenCV 无法区分"视频缺帧"与"解码失败"，中途中断统一记 missing 并在
   summary 记录原始读取失败帧号；EOF 判据 = 成功读取帧数 ≥ 元数据帧数后
   首次读取失败（显式结束，不静默 break）；达到尝试上限仍未到元数据帧数
   记 possible_truncation（视频截断显式留痕）。
5. **绑定列**（契约 §五 P1）：image_width/image_height（首帧实际形状核验，
   元数据不可信时以实际帧为准）+ coordinate_system 固定
   `image_px_top_left_y_down`（契约唯一合法值）。camera_id 仅在命令行
   显式提供时输出；本视频无真实相机绑定，默认不虚构 camera_id，
   summary 如实记录 camera_id=null / camera_binding=unbound。
6. **summary 全精度 fps**：fps/video_meta_fps 全精度浮点，禁止取整
   （契约 §五 P1；消费端 compute 入参）。
7. **quality_status 删除**（契约 §五 P2 选项二）：帧质量以 frame_status 为准，
   不再输出恒为常量的占位列。
8. 坐标系声明：x1..y2 为**原图**像素（左上角原点、y 向下）；推理由
   ultralytics predict 内部完成 letterbox 逆变换（scale_boxes），
   本脚本不做二次变换，输出非模型输入尺度。
9. 制品白名单：加载权重前 SHA-256 核验（records/rq3_制品登记.md）。

人工计数时点保持原 10 点（等距抽样基于元数据帧数，同一输入视频输出不变）。
不修改黄负责的区域指标与 CSI 模块。

用法（在 code/ 目录下）：
    .venv/Scripts/python scripts/rq3_video_eval.py \
        --video ../data/raw/baseline_video_sample04.mp4 \
        --outdir outputs/exp_rq3_video_eval_contract

输出（<outdir>/<model>/）：
    dets_<model>.csv        逐帧检出全集（frame_id, x1,y1,x2,y2, conf, ts）
                            ——不消费层，仅供计数曲线与人工计数对照
    tracks_<model>.csv      有效身份轨迹（契约 §二 必需列 + 绑定列；
                            无 camera_id 列 = 无真实相机绑定，如实缺失）
    count_curve_<model>.csv frame_id, n_dets, n_tracked, ts
    summary_<model>.json    含 fps 全精度/视频指纹/帧状态语义/剔除计数
    全局：frame_status.csv + count_points.json + run_summary.json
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
COORD_SYSTEM = "image_px_top_left_y_down"  # 契约 §二 唯一合法坐标系值
TS_DIGITS = 6     # timestamp_s 保留精度（名义帧间隔 ~33ms >> 1e-6）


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
        load_path = out_root / "_neutral_init.pt"
        shutil.copyfile(w, load_path)
    return YOLO(str(load_path))


def fix_count_points(n_frames: int, n_points: int, fps: float) -> list:
    """人工计数时点预先固定：全片等距抽样，推理前落盘，不看模型输出。"""
    if n_points <= 0 or n_frames <= 0:
        return []
    ids = sorted({round(i * (n_frames - 1) / max(n_points - 1, 1))
                  for i in range(n_points)})
    return [{"seq": k + 1, "frame_id": fid,
             "timestamp_s": round(fid / fps, 3), "human_count": None}
            for k, fid in enumerate(ids)]


def admit_track_row(tid: int, frame_id: int,
                    x1: float, y1: float, x2: float, y2: float,
                    seen_tf: set) -> str:
    """轨迹层行准入判定（纯函数，供合成格式测试直接校验契约 §二）。
    返回 "ok" 或剔除原因：unassigned_id（-1 哨兵）/ reserved_id（0 保留值）
    / degenerate_box（非有限或 x2<=x1/y2<=y1）/ duplicate_track_frame
    （同帧同 track_id 守卫）。返回 "ok" 时调用方负责加入 seen_tf。"""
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

    # 绑定列：camera_id 仅显式提供时输出（无真实相机绑定不虚构）
    bind_cols = []
    if args.camera_id:
        bind_cols.append("camera_id")
    bind_cols += ["image_width", "image_height", "coordinate_system"]

    track_frames = defaultdict(list)
    t_infer = 0.0
    n_frames = 0          # 已尝试帧号（含读取失败）
    n_success = 0         # 成功读取帧数（EOF 判据用）
    n_read_fail = 0
    n_infer_fail = 0
    read_fail_frames = []
    infer_fail_frames = []
    dropped_unassigned = 0    # track_id=-1（ByteTrack 未分配哨兵，禁入轨迹）
    dropped_reserved = 0      # track_id=0（契约保留值，禁入轨迹）
    dropped_dup_tf = 0        # 同帧同 track_id 守卫（ByteTrack 正常不会触发）
    dropped_degenerate = 0    # 退化/非有限框（x2<=x1 或 y2<=y1）
    frame_status = {}
    W = H = None          # 以首帧实际形状为准
    meta_frames = video_info["meta_frames"]
    # 尝试上限：元数据帧数可能不可靠（偏低/偏高/为 0），防止截断视频死循环
    max_attempts = max(2 * meta_frames, meta_frames + 200)
    # EOF 判据阈值：元数据帧数有效则用它；为 0/未知则只能靠尝试上限兜底
    eof_threshold = meta_frames if meta_frames > 0 else max_attempts
    eof_by = "attempt_cap"   # 正常应为 metadata_eof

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
                eof_by = "max_frames"
                break
            if n_frames >= max_attempts:
                break
            ok, frame = cap.read()
            if not ok:
                # EOF 判据：成功读取已达元数据帧数后的失败 = 正常片尾；
                # 之前失败 = 画面不可得，显式记 missing（不静默跳过）。
                if n_success >= eof_threshold and n_frames > 0:
                    eof_by = "metadata_eof"
                    break
                if n_frames == 0:
                    raise SystemExit(f"视频首帧读取失败 {video}")
                frame_status[n_frames] = "missing"
                read_fail_frames.append(n_frames)
                n_read_fail += 1
                n_frames += 1
                continue
            n_success += 1
            # 首帧核验实际分辨率（元数据 CAP_PROP 可能不可信，以实际帧为准）
            if W is None:
                H, W = int(frame.shape[0]), int(frame.shape[1])
            ts = round(n_frames / fps, TS_DIGITS)
            try:
                t0 = time.perf_counter()
                r = model.track(
                    frame, persist=True, tracker="bytetrack.yaml",
                    imgsz=args.imgsz, conf=CONF_MAIN, iou=NMS_IOU_MAIN,
                    classes=classes, verbose=False,
                    max_det=MAX_DET_MAIN)[0]
                t_infer += time.perf_counter() - t0
            except Exception:  # 推理异常：显式记 invalid，帧不产出任何框
                frame_status[n_frames] = "invalid"
                infer_fail_frames.append(n_frames)
                n_infer_fail += 1
                wc.writerow([n_frames, 0, 0, ts])
                n_frames += 1
                continue
            frame_status[n_frames] = "valid"
            boxes = r.boxes
            n_d = n_t = 0
            seen_tf = set()
            if boxes is not None and len(boxes):
                xyxy = boxes.xyxy.cpu().numpy()
                confs = boxes.conf.cpu().numpy()
                ids = boxes.id.int().cpu().numpy() \
                    if boxes.id is not None else np.full(len(xyxy), -1)
                for bb, c, tid in zip(xyxy, confs, ids):
                    x1, y1, x2, y2 = (round(float(v), 1) for v in bb)
                    cf = round(float(c), 4)
                    # 检出层：NMS 后逐帧检出全集（含未获身份者，身份列剥离）
                    wd.writerow([n_frames, x1, y1, x2, y2, cf, ts])
                    n_d += 1
                    # 轨迹层：仅有效身份（>=1）；-1 哨兵与保留值 0 禁入
                    verdict = admit_track_row(int(tid), n_frames,
                                              x1, y1, x2, y2, seen_tf)
                    if verdict == "unassigned_id":
                        dropped_unassigned += 1
                        continue
                    if verdict == "reserved_id":
                        dropped_reserved += 1
                        continue
                    if verdict == "degenerate_box":
                        dropped_degenerate += 1
                        continue
                    if verdict == "duplicate_track_frame":
                        dropped_dup_tf += 1
                        continue
                    seen_tf.add((int(tid), n_frames))
                    wt.writerow([n_frames, ts, int(tid),
                                 x1, y1, x2, y2, cf] +
                                ([args.camera_id] if args.camera_id else [])
                                + [W, H, COORD_SYSTEM])
                    track_frames[int(tid)].append(n_frames)
                    n_t += 1
            wc.writerow([n_frames, n_d, n_t, ts])
            n_frames += 1
            if n_frames % 200 == 0:
                print(f"[{tag}] 进度 {n_frames} 帧", flush=True)
    cap.release()

    if W is None:
        raise SystemExit(f"视频未读出任何帧 {video}")

    # ---- 轨迹质量启发式（仅候选，非 MOT 指标；只对有效身份统计）----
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

    summary = {
        "model": tag,
        "weights": str(MODELS[tag]),
        "weights_sha256": weight_sha,
        "video": str(video),
        "video_sha256": video_info["sha256"],
        "video_meta_fps": video_info["meta_fps"],
        "video_meta_frames": video_info["meta_frames"],
        "video_actual_read_frames": n_success,
        "video_width": W, "video_height": H,
        "fps": fps,
        "fps_source": "cv2.CAP_PROP_FPS（视频实际帧率，全精度未取整）",
        "n_frames": n_frames,
        "eof_by": eof_by,
        "possible_truncation": bool(eof_by == "attempt_cap"),
        "frame_status_semantics": {
            "valid": "读取+推理成功",
            "missing": "cap.read() 失败且成功帧数未达元数据帧数；"
                       "OpenCV 无法区分视频缺帧与解码失败，统一记 missing，"
                       "原始失败帧号见 read_fail_frames",
            "invalid": "推理异常帧（帧存在但处理失败），原始帧号见 "
                       "infer_fail_frames",
            "eof": "成功读取帧数 >= 元数据帧数后首次读取失败视为片尾；"
                   "元数据帧数不可靠时尾部不纳入统计（显式留痕 eof_by）",
        },
        "n_read_fail_frames": n_read_fail,
        "read_fail_frames": read_fail_frames,
        "n_infer_fail_frames": n_infer_fail,
        "infer_fail_frames": infer_fail_frames,
        "imgsz": args.imgsz, "conf": CONF_MAIN, "nms_iou": NMS_IOU_MAIN,
        "max_det": MAX_DET_MAIN,
        "classes_filter": classes,
        "camera_id": args.camera_id or None,
        "camera_binding": "bound" if args.camera_id else "unbound",
        "binding_columns": bind_cols,
        "coordinate_system": COORD_SYSTEM,
        "coordinate_declaration": "x1..y2 为原图像素（左上角原点、y 向下）；"
                                  "letterbox 逆变换由 ultralytics 后处理完成，"
                                  "输出非模型输入尺度",
        "timestamp_policy": f"timestamp_s = frame_id / fps，fps={fps}"
                            f"（全精度）；保留 {TS_DIGITS} 位小数；"
                            "来源为视频时间轴，非推理墙钟",
        "track_id_policy": "轨迹层仅写入 track_id>=1 的有效身份；"
                           "-1（ByteTrack 未分配哨兵）与 0（契约保留值）"
                           "剔除并计数",
        "quality_status": "已删除（契约 §五 P2 选项二）；帧质量以 "
                          "frame_status.csv 为准",
        "dropped_unassigned_id_rows": dropped_unassigned,
        "dropped_reserved_id_rows": dropped_reserved,
        "dropped_same_frame_id_duplicates": dropped_dup_tf,
        "dropped_degenerate_box_rows": dropped_degenerate,
        "total_dets": None,  # 由 count_curve 汇总（见 main 计算）
        "n_tracks": n_tracks,
        "n_short_lived_tracks_lt15": len(short_lived),
        "track_break_gaps_gt1": breaks,
        "id_switch_candidates": id_switch_cands[:50],
        "infer_ms_per_frame_mean": round(t_infer / max(n_success, 1) * 1000, 2),
        "disclaimer": "无轨迹真值：轨迹数/断裂/疑似ID切换均为启发式候选，不构成"
                      "标准 MOT 指标评价；dets 与 tracks 分阶段记录，检测 MAE 与"
                      "跟踪 MAE 待人工 GT 后分别计算。",
    }
    (out_dir / f"summary_{tag.lower()}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{tag}] 完成: 尝试{n_frames}/成功{n_success} 帧"
          f"(missing {n_read_fail}/invalid {n_infer_fail}), "
          f"轨迹 {n_tracks}, 未分配身份剔除 {dropped_unassigned}, "
          f"{summary['infer_ms_per_frame_mean']}ms/帧", flush=True)
    return summary, frame_status


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--outdir",
                    default=str(REPO / "outputs" / "exp_rq3_video_eval_contract"))
    ap.add_argument("--models", default="B0,E0,E4a", help="逗号分隔，默认全跑")
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--count-points", type=int, default=10,
                    help="人工计数固定时点数（默认 10，等距全片）")
    ap.add_argument("--camera-id", default=None,
                    help="可选：真实相机/采集节点标识（须与实测标定 camera_id "
                         "一致）。未绑定真实相机时不要提供——本脚本不虚构 "
                         "camera_id，缺失即如实缺失")
    args = ap.parse_args()

    video = Path(args.video).resolve()
    if not video.exists():
        raise SystemExit(f"视频不存在 {video}")
    out_root = Path(args.outdir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(video))
    meta_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n_meta = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    video_info = {"meta_fps": meta_fps, "meta_frames": n_meta,
                  "sha256": sha256_of(video)}

    # 人工计数时点：推理前固定并落盘（同一输入视频输出不变，时点不回看模型）
    points = fix_count_points(n_meta, args.count_points, meta_fps)
    (out_root / "count_points.json").write_text(
        json.dumps(points, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(out_root / "count_points_worksheet.csv", "w", newline="",
              encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["seq", "frame_id", "timestamp_s", "human_count"])
        for p in points:
            w.writerow([p["seq"], p["frame_id"], p["timestamp_s"], ""])
    print(f"人工计数时点已固定 {len(points)} 个（基于元数据 {n_meta} 帧，"
          f"实际读取以 frame_status 为准）", flush=True)

    tags = [t.strip() for t in args.models.split(",") if t.strip()]
    results, merged_status = {}, {}
    for tag in tags:
        if tag not in MODELS:
            raise SystemExit(f"未知模型 {tag}，可选 {list(MODELS)}")
        results[tag], st = run_model(tag, video, out_root, args,
                                     meta_fps, video_info)
        for k, v in st.items():
            merged_status.setdefault(k, v)
    # 汇总 count_curve 计数
    for tag in tags:
        curve = out_root / tag.lower() / f"count_curve_{tag.lower()}.csv"
        tot = det = trk = 0
        with open(curve, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                tot += 1
                det += int(row["n_dets"])
                trk += int(row["n_tracked"])
        results[tag]["total_dets"] = det
        results[tag]["total_tracked_rows"] = trk
        results[tag]["n_curve_frames"] = tot
    with open(out_root / "frame_status.csv", "w", newline="",
              encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame_id", "status"])
        for fid in sorted(merged_status):
            w.writerow([fid, merged_status[fid]])
    (out_root / "run_summary.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"全部完成 → {out_root}", flush=True)


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""RQ3 真实视频对照评价：B0 / E0 / E4-a 检测 + ByteTrack 轨迹输出
（2026-11-26 复审指令五：真实视频评价脚本补齐）。

用途与边界（复审指令）：
- 已获授权视频先行推理，无需等待人工计数完成；火把节视频继续遵守授权
  要求（仅本地推理，不得提交任何外部 AI 服务）。
- 人工计数时点**预先固定**（默认全片等距 10 点，推理前写入
  count_points.json，不看模型输出，避免事后选点）。
- 无轨迹真值，**不得声称标准 MOT 指标**；只记录检测数、轨迹数、断裂与
  可核验的疑似身份切换候选（启发式，仅候选）。
- 轨迹 CSV 接口与黄统一（frame_id, track_id, x1,y1,x2,y2,conf,ts,
  quality_status）；不修改黄负责的区域指标与 CSI 模块。
- 三模型同一帧序列、同一预处理、同一后处理，仅权重不同；
  口径 conf=0.25 / NMS IoU=0.7（RQ1 正式主口径，复用 rq3_preprocess 常量）。

ultralytics 8.4.150 坑：名为 yolov8n.pt 的权重会被重定向到 yolo26n.pt 并
强制联网下载（本机不通会卡死）。B0 权重先拷贝为中性名再加载。

用法（在 code/ 目录下）：
    .venv/Scripts/python scripts/rq3_video_eval.py \
        --video ../data/raw/baseline_video_sample04.mp4 \
        --outdir outputs/exp_rq3_video_eval

输出（<outdir>/<model>/）：
    dets_<model>.csv      逐帧检出（frame_id, x1,y1,x2,y2,conf,ts）
    tracks_<model>.csv    ByteTrack 轨迹（与黄统一字段，含 quality_status）
    count_curve_<model>.csv  逐帧检出数（计数曲线，对人工时点用）
    summary_<model>.json  轨迹数/断裂候选/疑似ID切换候选/耗时（非 MOT 指标）
    全局：count_points.json + count_points_worksheet.csv（人工计数用表）
"""
import argparse
import csv
import json
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path

import cv2

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from rq3_preprocess import CONF_MAIN, NMS_IOU_MAIN, MAX_DET_MAIN  # noqa: E402

# 候选模型（指纹见 records/候选模型登记.md）；B0 为 80 类，需 person 筛选
MODELS = {
    "B0": REPO / "weights" / "yolov8n.pt",
    "E0": REPO / "outputs" / "exp_e0_formal_yolov8n_sgd_b8" / "weights" / "best.pt",
    "E4a": REPO / "outputs" / "exp_e4a_formal_yolov8n_sgd_b8_mix" / "weights" / "best.pt",
}
PERSON_CLASS = 0  # COCO person 索引（B0 类别筛选）


def fix_count_points(n_frames: int, n_points: int, fps: float) -> list:
    """人工计数时点预先固定：全片等距抽样，推理前落盘，不看模型输出。"""
    if n_points <= 0 or n_frames <= 0:
        return []
    ids = sorted({round(i * (n_frames - 1) / max(n_points - 1, 1))
                  for i in range(n_points)})
    return [{"seq": k + 1, "frame_id": fid,
             "timestamp_s": round(fid / fps, 3), "human_count": None}
            for k, fid in enumerate(ids)]


def load_model(tag: str, out_root: Path):
    from ultralytics import YOLO
    w = MODELS[tag]
    if not w.exists():
        raise SystemExit(f"缺少权重 {w}")
    load_path = w
    if w.name == "yolov8n.pt":  # 8.4.150 名称重定向坑：改中性名
        load_path = out_root / "_neutral_init.pt"
        shutil.copyfile(w, load_path)
    return YOLO(str(load_path))


def run_model(tag: str, video: Path, out_root: Path, args,
              fps_video: float, n_frames_meta: int) -> dict:
    out_dir = out_root / tag.lower()
    out_dir.mkdir(parents=True, exist_ok=True)
    model = load_model(tag, out_root)
    classes = [PERSON_CLASS] if tag == "B0" else None

    cap = cv2.VideoCapture(str(video))
    fps = fps_video or 30.0
    dets_path = out_dir / f"dets_{tag.lower()}.csv"
    tracks_path = out_dir / f"tracks_{tag.lower()}.csv"
    curve_path = out_dir / f"count_curve_{tag.lower()}.csv"

    det_counts = []
    track_frames = defaultdict(list)
    t_infer = 0.0
    n_frames = 0
    with open(dets_path, "w", newline="", encoding="utf-8") as fd, \
         open(tracks_path, "w", newline="", encoding="utf-8") as ft, \
         open(curve_path, "w", newline="", encoding="utf-8") as fc:
        wd = csv.writer(fd)
        wd.writerow(["frame_id", "x1", "y1", "x2", "y2", "conf", "ts"])
        wt = csv.writer(ft)
        wt.writerow(["frame_id", "track_id", "x1", "y1", "x2", "y2",
                     "conf", "ts", "quality_status"])
        wc = csv.writer(fc)
        wc.writerow(["frame_id", "n_dets", "ts"])
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if args.max_frames and n_frames >= args.max_frames:
                break
            t0 = time.perf_counter()
            r = model.track(
                frame, persist=True, tracker="bytetrack.yaml",
                imgsz=args.imgsz, conf=CONF_MAIN, iou=NMS_IOU_MAIN,
                classes=classes, verbose=False,
                max_det=MAX_DET_MAIN)[0]
            t_infer += time.perf_counter() - t0
            ts = round(n_frames / fps, 3)
            boxes = r.boxes
            n_d = 0
            if boxes is not None and len(boxes):
                xyxy = boxes.xyxy.cpu().numpy()
                confs = boxes.conf.cpu().numpy()
                ids = boxes.id.int().cpu().numpy() \
                    if boxes.id is not None else [-1] * len(xyxy)
                for bb, c, tid in zip(xyxy, confs, ids):
                    x1, y1, x2, y2 = (round(float(v), 1) for v in bb)
                    wd.writerow([n_frames, x1, y1, x2, y2,
                                 round(float(c), 4), ts])
                    wt.writerow([n_frames, int(tid), x1, y1, x2, y2,
                                 round(float(c), 4), ts, "ok"])
                    track_frames[int(tid)].append(n_frames)
                    n_d += 1
            det_counts.append(n_d)
            wc.writerow([n_frames, n_d, ts])
            n_frames += 1
            if n_frames % 200 == 0:
                print(f"[{tag}] 进度 {n_frames} 帧")
    cap.release()

    # ---- 轨迹质量启发式（仅候选，非 MOT 指标）----
    n_tracks = len(track_frames)
    short_lived = {t: fs for t, fs in track_frames.items() if 1 < len(fs) < 15}
    breaks = 0
    for t, fs in track_frames.items():
        fs = sorted(fs)
        breaks += sum(1 for a, b in zip(fs, fs[1:]) if b - a > 1)
    # 疑似 ID 切换候选：轨迹 t1 结束后 3 帧内、中心距 <80px 处出现新轨迹
    last_pos = {}
    births = {}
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
        "video": str(video),
        "n_frames": n_frames,
        "fps": fps,
        "imgsz": args.imgsz, "conf": CONF_MAIN, "nms_iou": NMS_IOU_MAIN,
        "max_det": MAX_DET_MAIN,
        "classes_filter": classes,
        "total_dets": int(sum(det_counts)),
        "mean_dets_per_frame": round(float(sum(det_counts)) / max(n_frames, 1), 3),
        "n_tracks": n_tracks,
        "n_short_lived_tracks_lt15": len(short_lived),
        "track_break_gaps_gt1": breaks,
        "id_switch_candidates": id_switch_cands[:50],
        "infer_ms_per_frame_mean": round(t_infer / max(n_frames, 1) * 1000, 2),
        "disclaimer": "无轨迹真值：上述轨迹数/断裂/疑似ID切换均为启发式候选，"
                      "不构成标准 MOT 指标评价；计数曲线对人工时点比较用。",
    }
    (out_dir / f"summary_{tag.lower()}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{tag}] 完成: {n_frames} 帧, 检出 {summary['total_dets']}, "
          f"轨迹 {n_tracks}, 疑似ID切换候选 {len(id_switch_cands)}, "
          f"{summary['infer_ms_per_frame_mean']}ms/帧")
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--outdir", default=str(REPO / "outputs" / "exp_rq3_video_eval"))
    ap.add_argument("--models", default="B0,E0,E4a", help="逗号分隔，默认全跑")
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--count-points", type=int, default=10,
                    help="人工计数固定时点数（默认 10，等距全片）")
    args = ap.parse_args()

    video = Path(args.video).resolve()
    if not video.exists():
        raise SystemExit(f"视频不存在 {video}")
    out_root = Path(args.outdir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n_meta = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()

    # 人工计数时点：推理前固定并落盘
    points = fix_count_points(n_meta, args.count_points, fps)
    (out_root / "count_points.json").write_text(
        json.dumps(points, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(out_root / "count_points_worksheet.csv", "w", newline="",
              encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["seq", "frame_id", "timestamp_s", "human_count"])
        for p in points:
            w.writerow([p["seq"], p["frame_id"], p["timestamp_s"], ""])
    print(f"人工计数时点已固定 {len(points)} 个 → count_points.json"
          f"（工作表 count_points_worksheet.csv，供黄填写）")

    tags = [t.strip() for t in args.models.split(",") if t.strip()]
    results = {}
    for tag in tags:
        if tag not in MODELS:
            raise SystemExit(f"未知模型 {tag}，可选 {list(MODELS)}")
        results[tag] = run_model(tag, video, out_root, args, fps, n_meta)
    (out_root / "run_summary.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"全部完成 → {out_root}")


if __name__ == "__main__":
    main()

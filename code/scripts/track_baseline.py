# -*- coding: utf-8 -*-
"""9月25日任务卡: ByteTrack 跟踪基线 + 失败片段候选提取。

用法(在 code/ 目录下):
    .venv/Scripts/python scripts/track_baseline.py configs/config_track.yaml

输出(outputs/exp_20260925_track_baseline/):
    tracks_mot17.csv / tracks_selfvideo.csv   逐帧轨迹(track_id)
    track_mot17.mp4 / track_selfvideo.mp4     带轨迹ID的短片
    failure_candidates.csv                    失败片段候选清单(帧段+原因)
    clips/cand_*.mp4                          失败候选片段视频(需人工确认后定稿)
    run_log.txt

失败候选的判定(启发式, 只产生候选, 人工确认后才算"失败片段"):
  A 漏检: 某帧检出数 < 该源中位数的50%
  B 疑似ID切换: 一条轨迹结束后, 3帧内、中心距离<80px 处出现新轨迹
  C 短命轨迹: 存续 <15 帧的轨迹(跟踪脆弱)
"""
import csv
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import yaml
from ultralytics import YOLO

REPO = Path(__file__).resolve().parent.parent


def iou_pair(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def run_source(model, name, src_path, max_frames, fps_out, out_dir, cfg, log):
    is_seq = Path(src_path).is_dir()
    if is_seq:
        frames = sorted(Path(src_path).glob("*.jpg"))
        if max_frames:
            frames = frames[:max_frames]
        cap = None
        first = cv2.imread(str(frames[0]))
        h, w = first.shape[:2]
        n_total = len(frames)
        reader = ((i, cv2.imread(str(p))) for i, p in enumerate(frames))
    else:
        cap = cv2.VideoCapture(str(src_path))
        fps_in = cap.get(cv2.CAP_PROP_FPS)
        n_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if max_frames:
            n_total = min(n_total, max_frames)
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        reader = ((i, cap.read()[1]) for i in range(n_total))
    fps = fps_out or 30.0
    log(f"[{name}] 开始: {n_total} 帧, {w}x{h}, {fps:.1f}fps, 来源={src_path}")

    out_video = out_dir / f"track_{name}.mp4"
    vw = cv2.VideoWriter(str(out_video), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    tracks_csv = out_dir / f"tracks_{name}.csv"

    per_frame_boxes = []
    track_frames = defaultdict(list)
    with open(tracks_csv, "w", newline="", encoding="utf-8") as f:
        wcsv = csv.writer(f)
        wcsv.writerow(["frame_id", "timestamp_s", "track_id", "x1", "y1", "x2", "y2", "conf"])
        for i, frame in reader:
            if frame is None:
                break
            results = model.track(
                frame, persist=True,
                imgsz=cfg["model"]["imgsz"], conf=cfg["model"]["conf"],
                iou=cfg["model"]["iou"], classes=cfg["model"]["classes"],
                tracker="bytetrack.yaml", verbose=False, device=0,
            )
            r = results[0]
            boxes = r.boxes
            frame_rows = []
            if boxes is not None and boxes.id is not None:
                ids = boxes.id.int().cpu().numpy()
                xyxy = boxes.xyxy.cpu().numpy()
                confs = boxes.conf.cpu().numpy()
                for tid, bb, c in zip(ids, xyxy, confs):
                    x1, y1, x2, y2 = (float(v) for v in bb)
                    wcsv.writerow([i, round(i / fps, 3), int(tid),
                                   round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1),
                                   round(float(c), 4)])
                    track_frames[int(tid)].append(i)
                    frame_rows.append((int(tid), (x1, y1, x2, y2)))
            per_frame_boxes.append(len(frame_rows))
            vw.write(r.plot())
            if (i + 1) % 150 == 0:
                log(f"[{name}] 进度 {i + 1}/{n_total}")
    if cap is not None:
        cap.release()
    vw.release()
    log(f"[{name}] 完成: {tracks_csv.name}, {out_video.name}")

    # ---- 失败候选 ----
    candidates = []
    med = np.median(per_frame_boxes)
    for i, n in enumerate(per_frame_boxes):
        if n < 0.5 * med:
            candidates.append({"start": i, "end": i, "reason": "A漏检",
                               "detail": f"检出{n} < 中位数{med:.0f}的50%"})
    # 合并相邻同原因帧段
    merged = []
    for c in sorted(candidates, key=lambda x: x["start"]):
        if merged and c["reason"] == merged[-1]["reason"] and c["start"] - merged[-1]["end"] <= 3:
            merged[-1]["end"] = c["start"]
        else:
            merged.append(dict(c))
    candidates = merged

    tracks_meta = {tid: (min(fs), max(fs)) for tid, fs in track_frames.items() if len(fs) >= 2}
    last_seen = {}
    with open(tracks_csv, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            last_seen[int(row["track_id"])] = (int(row["frame_id"]),
                                               (float(row["x1"]) + float(row["x2"])) / 2,
                                               (float(row["y1"]) + float(row["y2"])) / 2)
    # B: 疑似ID切换
    births = {}
    with open(tracks_csv, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            tid = int(row["track_id"])
            fi = int(row["frame_id"])
            if tid not in births:
                births[tid] = (fi, (float(row["x1"]) + float(row["x2"])) / 2,
                               (float(row["y1"]) + float(row["y2"])) / 2)
    ends2 = {tid: v for tid, v in last_seen.items()}
    for tid2, (f2, cx2, cy2) in births.items():
        best = None
        for tid1, (f1, cx1, cy1) in ends2.items():
            if tid1 == tid2:
                continue
            end_f1 = tracks_meta.get(tid1, (None, None))[1]
            if end_f1 is None:
                continue
            if 0 < f2 - end_f1 <= 3 and (cx2 - cx1) ** 2 + (cy2 - cy1) ** 2 < 80 ** 2:
                d2 = (cx2 - cx1) ** 2 + (cy2 - cy1) ** 2
                if best is None or d2 < best[0]:
                    best = (d2, tid1, end_f1)
        if best:
            candidates.append({"start": best[2], "end": f2, "reason": "B疑似ID切换",
                               "detail": f"轨迹{best[1]}结束于帧{best[2]}, 轨迹{tid2}于帧{f2}在近处出现"})
    # C: 短命轨迹
    short_lives = [(min(fs), max(fs), tid) for tid, fs in track_frames.items()
                   if 1 < len(fs) < 15]
    for s, e, tid in short_lives[:40]:
        candidates.append({"start": s, "end": e, "reason": "C短命轨迹",
                           "detail": f"轨迹{tid}仅检出{len(track_frames[tid])}帧(帧跨度{e - s + 1}), 跟踪脆弱"})

    # 按帧段去重合并, 保留最多12个候选
    candidates.sort(key=lambda c: (c["start"], c["reason"]))
    final = []
    for c in candidates:
        if final and abs(c["start"] - final[-1]["start"]) <= 5:
            continue
        final.append(c)
        if len(final) >= 12:
            break

    fails_csv = out_dir / "failure_candidates.csv"
    with open(fails_csv, "a", newline="", encoding="utf-8") as f:
        wcsv = csv.writer(f)
        if f.tell() == 0:
            wcsv.writerow(["source", "start_frame", "end_frame", "reason", "detail", "clip_file"])
        for k, c in enumerate(final, 1):
            clip_name = f"cand_{name}_{k:02d}_{c['reason'][0]}.mp4"
            clip_path = out_dir / "clips" / clip_name
            clip_path.parent.mkdir(exist_ok=True)
            extract_clip(src_path, is_seq, c["start"], c["end"], clip_path, fps, w, h)
            wcsv.writerow([name, c["start"], c["end"], c["reason"], c["detail"], f"clips/{clip_name}"])
            log(f"[{name}] 失败候选: 帧{c['start']}-{c['end']} {c['reason']} {c['detail']}")
    return len(final)


def extract_clip(src_path, is_seq, f0, f1, out_path, fps, w, h):
    pad = 30  # 前后各留1秒上下文
    vw = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    if is_seq:
        frames = sorted(Path(src_path).glob("*.jpg"))
        for i in range(max(0, f0 - pad), min(len(frames), f1 + pad + 1)):
            img = cv2.imread(str(frames[i]))
            if img is not None:
                vw.write(img)
    else:
        cap = cv2.VideoCapture(str(src_path))
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, f0 - pad))
        for i in range(max(0, f0 - pad), min(f1 + pad + 1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))):
            ok, img = cap.read()
            if not ok:
                break
            vw.write(img)
        cap.release()
    vw.release()


def main() -> None:
    cfg_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("configs/config_track.yaml")
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    out_dir = (REPO / cfg["output_root"]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "clips").mkdir(exist_ok=True)
    log_path = out_dir / "run_log.txt"
    fails_csv = out_dir / "failure_candidates.csv"
    if fails_csv.exists():
        fails_csv.unlink()  # 每次运行重写清单

    def log(msg: str) -> None:
        line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
        print(line)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    weights = REPO / cfg["model"]["weights"]
    model = YOLO(str(weights))
    log(f"模型: {weights.name}, tracker=bytetrack.yaml(ultralytics内置ByteTrack)")

    total = 0
    for name, s in cfg["sources"].items():
        src = (REPO / s["path"]).resolve()
        if not src.exists():
            log(f"[{name}] 跳过: 来源不存在 {src}")
            continue
        total += run_source(model, name, src, s.get("max_frames") or 0,
                            s.get("fps"), out_dir, cfg, log)
    log(f"全部完成, 失败候选共 {total} 个(待人工确认后定稿为失败片段)")


if __name__ == "__main__":
    main()

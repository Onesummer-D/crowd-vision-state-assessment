# -*- coding: utf-8 -*-
"""RQ3 真实视频对照评价 v2：B0 / E0 / E4-a 检测与跟踪分阶段记录
（2026-11-27 最终收尾复审 整改二 + RQ2 接口联调 整改三）。

相对 v1 的整改：
1. **检测与跟踪拆分**：dets.csv 记录 NMS 后、进入跟踪器前的检测结果；
   tracks.csv 仅记录有效跟踪身份（track_id >= 0，禁止 -1 进入）。
2. count_curve 分别记录原始检测数 n_dets 与有效跟踪人数 n_tracked。
3. frame_status.csv 逐帧状态：valid（读取+推理成功）/ missing（读取失败）/
   invalid（推理失败），区分有效空场与处理失败。
4. 视频实际读取帧数、帧率、分辨率、源文件 SHA-256 指纹全部记录并核验。
5. 人工计数时点保持原 10 点（不根据模型结果重新抽样）。
6. 检测 MAE 与跟踪 MAE 分别计算（本脚本输出两条计数曲线，待人工 GT）。
7. 轨迹 CSV 与黄 zone_metrics_v1 实际接口对齐（源码核验 2026-11-27）：
   必需列 frame_id, timestamp_s, track_id, x1,y1,x2,y2, conf；
   绑定元数据列 camera_id, image_width, image_height, coordinate_system
   （整列一致；coordinate_system="pixel_xy" 为像素坐标系声明，非伪造标定）。
8. 制品白名单：加载权重前执行 SHA-256 核验（白名单见 records/rq3_制品登记.md）。

用法（在 code/ 目录下）：
    .venv/Scripts/python scripts/rq3_video_eval.py \
        --video ../data/raw/baseline_video_sample04.mp4 \
        --camera-id cam_sample04_p0 \
        --outdir outputs/exp_rq3_video_eval

输出（<outdir>/<model>/）：
    dets_<model>.csv       NMS 后、进跟踪器前（frame_id, x1,y1,x2,y2,conf,ts）
    tracks_<model>.csv     有效轨迹（RQ2 v1 接口字段，timestamp_s+绑定元数据）
    count_curve_<model>.csv  frame_id, n_dets, n_tracked, ts
    frame_status.csv       全模型共用（frame_id, status）
    summary_<model>.json   含视频指纹/实际帧数/轨迹质量候选（非 MOT 指标）
"""
import argparse
import csv
import hashlib
import json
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


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_weight(tag: str) -> str:
    """制品白名单 + SHA-256 核验（整改四.4：INT8 禁止自动加载）。"""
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
    return [{"seq": k + 1, "frame_id": fid, "timestamp_s": round(fid / fps, 3),
             "human_count": None} for k, fid in enumerate(ids)]


def run_model(tag: str, video: Path, out_root: Path, args,
              fps_video: float, video_info: dict) -> dict:
    out_dir = out_root / tag.lower()
    out_dir.mkdir(parents=True, exist_ok=True)
    weight_sha = verify_weight(tag)
    model = load_model(tag, out_root)
    classes = [PERSON_CLASS] if tag == "B0" else None

    cap = cv2.VideoCapture(str(video))
    fps = fps_video or 30.0
    W, H = video_info["width"], video_info["height"]
    dets_path = out_dir / f"dets_{tag.lower()}.csv"
    tracks_path = out_dir / f"tracks_{tag.lower()}.csv"
    curve_path = out_dir / f"count_curve_{tag.lower()}.csv"

    track_frames = defaultdict(list)
    t_infer = 0.0
    n_frames = 0
    n_read_fail = 0
    n_infer_fail = 0
    frame_status = {}
    with open(dets_path, "w", newline="", encoding="utf-8") as fd, \
         open(tracks_path, "w", newline="", encoding="utf-8") as ft, \
         open(curve_path, "w", newline="", encoding="utf-8") as fc:
        wd = csv.writer(fd)
        wd.writerow(["frame_id", "x1", "y1", "x2", "y2", "conf", "ts"])
        wt = csv.writer(ft)
        wt.writerow(["frame_id", "timestamp_s", "track_id",
                     "x1", "y1", "x2", "y2", "conf",
                     "camera_id", "image_width", "image_height",
                     "coordinate_system"])
        wc = csv.writer(fc)
        wc.writerow(["frame_id", "n_dets", "n_tracked", "ts"])
        while True:
            if args.max_frames and n_frames >= args.max_frames:
                break
            ok, frame = cap.read()
            if not ok:
                frame_status[n_frames] = "missing"
                n_read_fail += 1
                # 连续读取失败即视为片尾结束
                if n_read_fail > 10 or n_frames == 0:
                    if n_frames == 0:
                        raise SystemExit(f"视频首帧读取失败 {video}")
                    break
                n_frames += 1
                continue
            n_read_fail = 0
            ts = round(n_frames / fps, 3)
            try:
                t0 = time.perf_counter()
                r = model.track(
                    frame, persist=True, tracker="bytetrack.yaml",
                    imgsz=args.imgsz, conf=CONF_MAIN, iou=NMS_IOU_MAIN,
                    classes=classes, verbose=False,
                    max_det=MAX_DET_MAIN)[0]
                t_infer += time.perf_counter() - t0
            except Exception as e:  # 推理失败：记录状态，帧不产出任何框
                frame_status[n_frames] = "invalid"
                n_infer_fail += 1
                wc.writerow([n_frames, 0, 0, ts])
                n_frames += 1
                continue
            frame_status[n_frames] = "valid"
            boxes = r.boxes
            n_d = n_t = 0
            if boxes is not None and len(boxes):
                xyxy = boxes.xyxy.cpu().numpy()
                confs = boxes.conf.cpu().numpy()
                ids = boxes.id.int().cpu().numpy() \
                    if boxes.id is not None else np.full(len(xyxy), -1)
                for bb, c, tid in zip(xyxy, confs, ids):
                    x1, y1, x2, y2 = (round(float(v), 1) for v in bb)
                    cf = round(float(c), 4)
                    # 检测阶段记录：NMS 后全部检出（含未获身份者）
                    wd.writerow([n_frames, x1, y1, x2, y2, cf, ts])
                    n_d += 1
                    if tid >= 0:  # 仅有效身份进入轨迹（禁止 -1）
                        wt.writerow([n_frames, ts, int(tid),
                                     x1, y1, x2, y2, cf,
                                     args.camera_id, W, H, "pixel_xy"])
                        track_frames[int(tid)].append(n_frames)
                        n_t += 1
            wc.writerow([n_frames, n_d, n_t, ts])
            n_frames += 1
            if n_frames % 200 == 0:
                print(f"[{tag}] 进度 {n_frames} 帧", flush=True)
    cap.release()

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
        "video_actual_read_frames": n_frames,
        "video_width": W, "video_height": H,
        "fps_used": fps,
        "n_read_fail_frames": n_read_fail,
        "n_infer_fail_frames": n_infer_fail,
        "imgsz": args.imgsz, "conf": CONF_MAIN, "nms_iou": NMS_IOU_MAIN,
        "max_det": MAX_DET_MAIN,
        "classes_filter": classes,
        "camera_id": args.camera_id,
        "coordinate_system": "pixel_xy",
        "total_dets": None,  # 由 count_curve 汇总（见 run_summary 计算）
        "n_tracks": n_tracks,
        "n_short_lived_tracks_lt15": len(short_lived),
        "track_break_gaps_gt1": breaks,
        "id_switch_candidates": id_switch_cands[:50],
        "infer_ms_per_frame_mean": round(t_infer / max(n_frames, 1) * 1000, 2),
        "disclaimer": "无轨迹真值：轨迹数/断裂/疑似ID切换均为启发式候选，不构成"
                      "标准 MOT 指标评价；dets 与 tracks 分阶段记录，检测 MAE 与"
                      "跟踪 MAE 待人工 GT 后分别计算。",
    }
    (out_dir / f"summary_{tag.lower()}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{tag}] 完成: {n_frames} 帧(读取失败{n_read_fail}/推理失败{n_infer_fail}), "
          f"轨迹 {n_tracks}, 疑似ID切换候选 {len(id_switch_cands)}, "
          f"{summary['infer_ms_per_frame_mean']}ms/帧", flush=True)
    return summary, frame_status


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--outdir", default=str(REPO / "outputs" / "exp_rq3_video_eval"))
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
    video_info = {"meta_fps": meta_fps, "width": W, "height": H,
                  "sha256": sha256_of(video)}

    # 人工计数时点：推理前固定并落盘（保留原 10 点，不重新抽样）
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
    # 汇总 dets 计数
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

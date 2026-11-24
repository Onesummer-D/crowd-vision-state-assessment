# -*- coding: utf-8 -*-
"""9月12日任务卡: 固定配置下的人员检测基线。

用法(在 code/ 目录下):
    .venv/Scripts/python scripts/detect_baseline.py configs/config.yaml

输出:
    outputs/<experiment_id>/detections.csv   每帧人员检测框
    outputs/<experiment_id>/annotated.mp4    带框视频
    outputs/<experiment_id>/run_log.txt      完整运行日志
"""
import csv
import hashlib
import shutil
import sys
import time
from pathlib import Path

import cv2
import yaml
from ultralytics import YOLO

REPO = Path(__file__).resolve().parent.parent


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    cfg_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("configs/config.yaml")
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    exp_id = cfg["run"]["experiment_id"]
    out_dir = REPO / "outputs" / exp_id
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "run_log.txt"

    def log(msg: str) -> None:
        line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
        print(line)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    video_path = (REPO / cfg["video"]["path"]).resolve()
    video_sha = sha256_of(video_path)
    if video_sha != cfg["video"]["sha256"]:
        log(f"错误: 视频校验值不一致 期望={cfg['video']['sha256']} 实际={video_sha}")
        sys.exit(1)
    log(f"视频校验通过: {video_path.name} sha256={video_sha[:16]}...")

    weights_path = REPO / "weights" / "yolov8n.pt"
    weights_path.parent.mkdir(parents=True, exist_ok=True)
    if not weights_path.exists():
        log("首次运行: 下载 ultralytics 官方 yolov8n.pt ...")
        model = YOLO("yolov8n.pt")
        shutil.copy("yolov8n.pt", weights_path) if Path("yolov8n.pt").exists() else None
        # ultralytics 下载到当前目录, 统一收进 weights/
        downloaded = Path("yolov8n.pt")
        if downloaded.exists():
            shutil.move(str(downloaded), weights_path)
    weights_sha = sha256_of(weights_path)
    records_dir = REPO / "records"
    records_dir.mkdir(exist_ok=True)
    (records_dir / "yolov8n.pt.sha256").write_text(weights_sha, encoding="utf-8")
    log(f"权重: yolov8n.pt sha256={weights_sha}")

    model = YOLO(str(weights_path))

    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    log(f"视频参数: {fps:.2f} fps, {width}x{height}")

    out_csv = out_dir / "detections.csv"
    out_video = out_dir / "annotated.mp4"
    writer = cv2.VideoWriter(
        str(out_video), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )

    fields = [
        "frame_id", "timestamp_s", "track_id", "x1", "y1", "x2", "y2",
        "conf", "class_id", "class_name",
    ]
    n_frames = 0
    n_boxes = 0
    t_start = time.time()
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        csv_writer = csv.writer(f)
        csv_writer.writerow(fields)
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            results = model.predict(
                frame,
                imgsz=cfg["model"]["imgsz"],
                conf=cfg["model"]["conf"],
                iou=cfg["model"]["iou"],
                classes=cfg["model"]["classes"],
                verbose=False,
                device=0,
            )
            r = results[0]
            for box in r.boxes:
                x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].tolist())
                csv_writer.writerow([
                    n_frames, round(n_frames / fps, 3), -1,
                    round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1),
                    round(float(box.conf), 4), int(box.cls),
                    model.names[int(box.cls)],
                ])
                n_boxes += 1
            annotated = r.plot()
            writer.write(annotated)
            n_frames += 1
            if n_frames % 100 == 0:
                log(f"进度: {n_frames} 帧, 累计 {n_boxes} 个框")
    cap.release()
    writer.release()

    elapsed = time.time() - t_start
    log(f"完成: {n_frames} 帧 / {n_boxes} 个person框 / {elapsed:.1f}s "
        f"({n_frames / elapsed:.1f} fps)")
    log(f"输出: {out_csv}")
    log(f"输出: {out_video}")


if __name__ == "__main__":
    main()

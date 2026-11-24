# -*- coding: utf-8 -*-
"""区域指标模块：轨迹 -> 区域占用/进出事件/停留时长（黄玥 9月任务卡主线，邓冻结接口的实现侧）。

输入（冻结接口，与 track_baseline.py 输出一致）:
    tracks CSV: frame_id, timestamp_s, track_id, x1, y1, x2, y2, conf
    zones JSON: [{"name": "A", "x1":0, "y1":0, "x2":100, "y2":100}, ...]

口径（全部可用纸笔手算复核，区域归属为唯一判定，无浮点随机性）:
- 框归属区域: 框中心点 (cx, cy) = ((x1+x2)/2, (y1+y2)/2)；
  区域含边界左/上、不含右/下（半开区间 [x1,x2) x [y1,y2)），保证边界情形唯一。
  不属于任何区域记为 "__outside__"。
- 逐帧区域占用数: 该帧所有框中归属该区域的数量（只在有检出帧计数，漏检帧自然为 0）。
- 进入事件: 同一轨迹相邻两帧，t 不属于该区域、t+1 属于该区域（每轨迹每区域至多一个连续驻留段）。
- 离开事件: t 属于、t+1 不属于（含轨迹结束即离开）。
- 停留时长: 轨迹在该区域内出现的帧数 / fps（秒），连续与否不影响口径。
- 密度: 占用数 / 区域面积(px^2) * 10000，单位 人/万px^2（标定落地后换成 人/m^2）。

用法:
    .venv/Scripts/python scripts/zone_metrics.py <tracks.csv> <zones.json> <out_dir> [fps]
输出 out_dir/:
    zone_frame_occupancy.csv   每帧每区域占用数
    zone_track_summary.csv     每轨迹每区域: 帧数/停留秒/是否进入/是否离开
    zone_summary.csv           每区域: 总进入/离开事件数/最大占用/平均占用/峰值密度

确定性: 同一输入输出完全一致（纯整数计数 + 一次除法），供手算用例逐位比对。
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

OUTSIDE = "__outside__"


def load_tracks(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append({
                "frame_id": int(r["frame_id"]),
                "timestamp_s": float(r.get("timestamp_s", 0)),
                "track_id": int(r["track_id"]),
                "x1": float(r["x1"]), "y1": float(r["y1"]),
                "x2": float(r["x2"]), "y2": float(r["y2"]),
                "conf": float(r.get("conf", 0)),
            })
    return rows


def load_zones(path):
    with open(path, encoding="utf-8") as f:
        zones = json.load(f)
    return [(z["name"], float(z["x1"]), float(z["y1"]), float(z["x2"]), float(z["y2"])) for z in zones]


def assign_zone(cx, cy, zones):
    """半开区间归属，保证边界唯一。"""
    for name, x1, y1, x2, y2 in zones:
        if x1 <= cx < x2 and y1 <= cy < y2:
            return name
    return OUTSIDE


def compute(tracks, zones, fps, n_frames=None):
    zone_names = [z[0] for z in zones]
    if n_frames is None:
        n_frames = max((r["frame_id"] for r in tracks), default=-1) + 1
    occ = defaultdict(lambda: defaultdict(int))          # frame -> zone -> count
    frames_of = defaultdict(list)                        # track -> [(frame, zone)]
    for r in tracks:
        cx = (r["x1"] + r["x2"]) / 2.0
        cy = (r["y1"] + r["y2"]) / 2.0
        z = assign_zone(cx, cy, zones)
        occ[r["frame_id"]][z] += 1
        frames_of[r["track_id"]].append((r["frame_id"], z))

    # 轨迹-区域汇总 + 进出事件
    track_rows = []       # (track_id, zone, frames_in_zone, dwell_s, entered, exited)
    enter_cnt = defaultdict(int)
    exit_cnt = defaultdict(int)
    for tid, seq in sorted(frames_of.items()):
        seq.sort()
        per_zone = defaultdict(list)
        for fi, z in seq:
            per_zone[z].append(fi)
        for z, fis in per_zone.items():
            entered = exited = False
            prev = None
            for fi, zz in seq:
                if zz != z:
                    if prev == z:
                        exited = True  # 离开（中间跳到别的区域或消失后再他处出现）
                    prev = zz
                    continue
                if prev is not None and prev != z:
                    entered = True     # 从其他区域进入
                prev = z
            if seq[0][1] == z:
                entered = True         # 首帧即在该区域，记为进入
            if seq[-1][1] == z:
                exited = True          # 末帧仍在该区域，记为离开（轨迹终止）
            dwell = len(fis) / fps
            track_rows.append([tid, z, len(fis), round(dwell, 6), int(entered), int(exited)])
            if z in zone_names:
                enter_cnt[z] += int(entered)
                exit_cnt[z] += int(exited)

    # 逐帧占用与区域汇总（0..n_frames-1 全帧，无检出帧占用记 0 —— 缺失状态语义）
    all_frames = list(range(n_frames))
    frame_rows = []
    max_occ = defaultdict(int)
    sum_occ = defaultdict(int)
    for fi in all_frames:
        row = [fi]
        for z in zone_names:
            c = occ[fi].get(z, 0)
            row.append(c)
            max_occ[z] = max(max_occ[z], c)
            sum_occ[z] += c
        frame_rows.append(row)

    summary_rows = []
    n_frames = max(len(all_frames), 1)
    for name, x1, y1, x2, y2 in zones:
        area = (x2 - x1) * (y2 - y1)
        mean_occ = sum_occ[name] / n_frames
        peak_density = max_occ[name] / area * 10000
        summary_rows.append([name, enter_cnt[name], exit_cnt[name],
                             max_occ[name], round(mean_occ, 6), round(peak_density, 6),
                             int(area)])
    return frame_rows, track_rows, summary_rows, zone_names


def main():
    tracks_path, zones_path, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
    fps = float(sys.argv[4]) if len(sys.argv) > 4 else 30.0
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tracks = load_tracks(tracks_path)
    zones = load_zones(zones_path)
    frame_rows, track_rows, summary_rows, zone_names = compute(tracks, zones, fps)

    with open(out / "zone_frame_occupancy.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame_id"] + [f"occ_{z}" for z in zone_names])
        w.writerows(frame_rows)
    with open(out / "zone_track_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["track_id", "zone", "frames_in_zone", "dwell_s", "entered", "exited"])
        w.writerows(track_rows)
    with open(out / "zone_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["zone", "enter_events", "exit_events", "max_occupancy",
                    "mean_occupancy", "peak_density_per_10k_px2", "area_px2"])
        w.writerows(summary_rows)
    print(f"输出: {out}/zone_frame_occupancy.csv, zone_track_summary.csv, zone_summary.csv")


if __name__ == "__main__":
    main()

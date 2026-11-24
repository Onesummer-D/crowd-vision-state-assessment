# -*- coding: utf-8 -*-
"""区域指标模块 v0.1（2026-11-24 语义整改版，审查意见 2.2 整改）。

v0.1 相对 v0 的变化（v0 的 6 个手算用例在新口径下结果不变，全部继续通过）：
1. 事件按"连续驻留段"计数：同一轨迹同一区域反复进出时，每次进出各计一次
   （v0 每轨迹每区域最多各计一次，丢失多次进出信息）。
2. 轨迹中断拆分：同一轨迹同一区域，缺席帧数 >= interruption_frames（默认 3）
   后再出现，记为新驻留段（新进入/离开）。缺席 1–2 帧视为漏检抖动不拆分
   （case6 语义保留：漏检帧不制造新事件）。
3. 有效零值 vs 缺失/无效：可选 frame_status（每帧 valid/missing/invalid）。
   missing/invalid 帧的占用输出为空（不是 0），区域均值只在 valid 帧上计算，
   **禁止把已知无效帧当作真实人数 0 参与状态评估**（审查核心意见）。
4. 停留时长优先用时间戳：dwell = (段末时刻 − 段首时刻) + 名义帧间隔
   （名义帧间隔 = 该轨迹时间戳差分中位数），不规则抽帧下仍成立；
   时间戳无效时回退 帧数/fps。

仍属 v0/v0.1 的已知边界（接入 CSI 前必须在 v1 解决，见 docs/CSI规则草案框架.md）：
- ROI 仅支持矩形；多边形 ROI、地面落脚点归属、物理尺度标定（人/m²、Fruin 阈值）未实现
- 密度仍是 人/万px²，不能直接用于物理密度判断
- 轨迹终止即记离开（遮挡导致的终止会被误判为离开）
- 首帧在区域内记进入（漏检后重新识别会被误判为进入）
- 无 ReID 去重：同一物理人的重复轨迹会重复计数
- 整帧漏检（valid 帧但检测失效）在指标层无法与"真实无人"区分，
  必须靠 frame_status 由上游（采集状态/推理状态/质量检查）标记

输入（冻结接口，与 track_baseline.py 输出一致）:
    tracks CSV: frame_id, timestamp_s, track_id, x1, y1, x2, y2, conf
    zones JSON: [{"name": "A", "x1":0, "y1":0, "x2":100, "y2":100}, ...]
    frame_status CSV（可选）: frame_id,status  (status ∈ valid/missing/invalid)

口径（全部可用纸笔手算复核，区域归属为唯一判定，无浮点随机性）:
- 框归属区域: 框中心点 (cx, cy) = ((x1+x2)/2, (y1+y2)/2)；
  区域含边界左/上、不含右/下（半开区间 [x1,x2) x [y1,y2)），保证边界情形唯一。
  不属于任何区域记为 "__outside__"。
- 逐帧区域占用数: 该帧所有框中归属该区域的数量；missing/invalid 帧输出为空。
- 进入/离开事件: 按连续驻留段计数（见上 1、2）。
- 停留时长: 见上 4。
- 密度: 占用数 / 区域面积(px^2) * 10000，单位 人/万px²（v1 标定落地后换 人/m^2）。

用法:
    .venv/Scripts/python scripts/zone_metrics.py <tracks.csv> <zones.json> <out_dir> [fps] [frame_status.csv]
输出 out_dir/:
    zone_frame_occupancy.csv   每帧每区域占用数（missing/invalid 帧为空）
    zone_track_summary.csv     每轨迹每驻留段: 帧数/停留秒/段起止帧
    zone_summary.csv           每区域: 进出事件/最大占用/valid帧均值/峰值密度/帧状态计数
    frame_status 计数使"缺失占比"可追溯，供 CSI 侧做质量降级判断。

确定性: 同一输入输出完全一致，供手算用例逐位比对。
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
import statistics

OUTSIDE = "__outside__"
VALID, MISSING, INVALID = "valid", "missing", "invalid"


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


def load_frame_status(path):
    """可选：每帧状态。未提供的帧默认 valid。"""
    status = {}
    if not path:
        return status
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            s = r["status"].strip()
            assert s in (VALID, MISSING, INVALID), f"未知帧状态: {s}"
            status[int(r["frame_id"])] = s
    return status


def assign_zone(cx, cy, zones):
    """半开区间归属，保证边界唯一。"""
    for name, x1, y1, x2, y2 in zones:
        if x1 <= cx < x2 and y1 <= cy < y2:
            return name
    return OUTSIDE


def nominal_dt(timestamps):
    """轨迹的名义帧间隔 = 时间戳差分中位数；回退 None 表示时间戳不可用。"""
    ts = sorted(timestamps)
    if len(ts) < 2:
        return None
    dts = [b - a for a, b in zip(ts, ts[1:]) if b > a]
    if not dts:
        return None
    return statistics.median(dts)


def split_segments(frames, interruption_frames):
    """把该轨迹在某区域的帧序列按缺席长度拆成连续驻留段。
    缺席帧数 = 相邻帧号差 − 1；>= interruption_frames 时拆分。"""
    segments = []
    cur = [frames[0]]
    for prev, nxt in zip(frames, frames[1:]):
        if nxt - prev - 1 >= interruption_frames:
            segments.append(cur)
            cur = [nxt]
        else:
            cur.append(nxt)
    segments.append(cur)
    return segments


def compute(tracks, zones, fps, n_frames=None, frame_status=None, interruption_frames=3):
    frame_status = frame_status or {}
    zone_names = [z[0] for z in zones]
    if n_frames is None:
        hi = max((r["frame_id"] for r in tracks), default=-1)
        hi = max(hi, max(frame_status.keys(), default=-1))
        n_frames = hi + 1
    occ = defaultdict(lambda: defaultdict(int))          # frame -> zone -> count
    frames_of = defaultdict(lambda: defaultdict(list))   # track -> zone -> [frame]
    ts_of = defaultdict(list)                            # track -> [timestamp]
    for r in tracks:
        cx = (r["x1"] + r["x2"]) / 2.0
        cy = (r["y1"] + r["y2"]) / 2.0
        z = assign_zone(cx, cy, zones)
        occ[r["frame_id"]][z] += 1
        frames_of[r["track_id"]][z].append(r["frame_id"])
        ts_of[r["track_id"]].append((r["frame_id"], r["timestamp_s"]))

    # 每轨迹名义帧间隔（不规则时间间隔支持）
    dt_of = {}
    for tid, pairs in ts_of.items():
        dt_of[tid] = nominal_dt([t for _, t in pairs])

    def dwell_s(tid, seg_frames):
        dt = dt_of.get(tid)
        if dt:
            ts = dict(ts_of[tid])
            t0, t1 = ts[seg_frames[0]], ts[seg_frames[-1]]
            return (t1 - t0) + dt
        return len(seg_frames) / fps

    # 驻留段 -> 进出事件 + 停留
    track_rows = []   # (track_id, zone, frames_in_zone, dwell_s, entered, exited, seg_start, seg_end)
    enter_cnt = defaultdict(int)
    exit_cnt = defaultdict(int)
    for tid in sorted(frames_of):
        for z, frames in sorted(frames_of[tid].items()):
            frames = sorted(frames)
            for seg in split_segments(frames, interruption_frames):
                d = dwell_s(tid, seg)
                track_rows.append([tid, z, len(seg), round(d, 6), 1, 1, seg[0], seg[-1]])
                if z in zone_names:
                    enter_cnt[z] += 1
                    exit_cnt[z] += 1

    # 逐帧占用（missing/invalid 帧输出 None）
    all_frames = list(range(n_frames))
    frame_rows = []
    max_occ = defaultdict(int)
    sum_occ = defaultdict(int)
    n_valid = n_missing = n_invalid = 0
    for fi in all_frames:
        st = frame_status.get(fi, VALID)
        row = [fi]
        for z in zone_names:
            if st == VALID:
                c = occ[fi].get(z, 0)
                row.append(c)
                max_occ[z] = max(max_occ[z], c)
                sum_occ[z] += c
            else:
                row.append(None)
        frame_rows.append(row)
        if st == VALID:
            n_valid += 1
        elif st == MISSING:
            n_missing += 1
        else:
            n_invalid += 1

    summary_rows = []
    denom = max(n_valid, 1)
    for name, x1, y1, x2, y2 in zones:
        area = (x2 - x1) * (y2 - y1)
        mean_occ = sum_occ[name] / denom
        peak_density = max_occ[name] / area * 10000
        summary_rows.append([name, enter_cnt[name], exit_cnt[name],
                             max_occ[name], round(mean_occ, 6), round(peak_density, 6),
                             int(area), n_valid, n_missing, n_invalid])
    return frame_rows, track_rows, summary_rows, zone_names


def main():
    tracks_path, zones_path, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
    fps = float(sys.argv[4]) if len(sys.argv) > 4 else 30.0
    status_path = sys.argv[5] if len(sys.argv) > 5 else None
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tracks = load_tracks(tracks_path)
    zones = load_zones(zones_path)
    frame_status = load_frame_status(status_path)
    frame_rows, track_rows, summary_rows, zone_names = compute(
        tracks, zones, fps, frame_status=frame_status)

    with open(out / "zone_frame_occupancy.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame_id"] + [f"occ_{z}" for z in zone_names])
        w.writerows(frame_rows)
    with open(out / "zone_track_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["track_id", "zone", "frames_in_zone", "dwell_s",
                    "entered", "exited", "seg_start_frame", "seg_end_frame"])
        w.writerows(track_rows)
    with open(out / "zone_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["zone", "enter_events", "exit_events", "max_occupancy",
                    "mean_occupancy_valid_frames", "peak_density_per_10k_px2", "area_px2",
                    "frames_valid", "frames_missing", "frames_invalid"])
        w.writerows(summary_rows)
    print(f"输出: {out}/zone_frame_occupancy.csv, zone_track_summary.csv, zone_summary.csv")


if __name__ == "__main__":
    main()

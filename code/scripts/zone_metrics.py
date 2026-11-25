# -*- coding: utf-8 -*-
"""区域指标模块 v0.2（2026-11-25，RQ2 第一批：三个边界缺陷修复）。

v0.2 相对 v0.1 的变化（11 个 v0/v0.1 手算用例预期全部不变，继续通过；
新增 case12/13/14 三个回归用例）：
1. 明确跨区必拆驻留段：v0.1 按"区域"独立拆段，只看缺席帧数，可能把
   A→B→A 的短时跨区运动（如 A 帧0–1 → B 帧2–3 → A 帧4–5）错误合并成
   一次驻留。v0.2 改为按轨迹的观测序列拆段：相邻观测区域不同 = 明确观测
   到的区域切换，无条件拆分；同区域缺席 >= interruption_frames（默认 3）
   = 暂时漏检，按中断策略拆分；同区域缺席 1–2 帧 = 漏检抖动，不拆分
   （case6 语义保留）。
2. 统一帧质量处理：missing/invalid 帧上的轨迹观测（上游断流/推理中断时
   残留的过期轨迹行）不再只是占用输出 None，而是整体剔除——不参与逐帧
   占用、驻留段拆分、进出事件与停留时长，杜绝无效轨迹污染后续指标
   （case13）。
3. 有效零值 vs 不可评估：窗口内 valid 帧数为 0 时（整段 missing/invalid，
   case14），平均占用、最大占用、峰值密度输出空值（None，CSV 中为空单元格），
   与"真实零人数"区分；frames_valid/frames_missing/frames_invalid 计数保留，
   供 CSI 侧据此判"状态不可评估"。**注意（2026-11-25 复审纠正）**：此时进出事件
   计数 0 仅表示"没有记录到有效事件"，**不能证明现场真实进出次数为 0**；
   事件计数的这种兼容口径在 v1 中通过事件分类契约完善（区分确认事件与
   出现/消失/中断等不确定事件）。

保留 v0.1 口径（详见 git 历史与 docs/CSI规则草案框架.md）：
- 事件按"连续驻留段"计数：同一轨迹同一区域反复进出时，每次进出各计一次。
- 停留时长优先用时间戳：dwell = (段末时刻 − 段首时刻) + 名义帧间隔
  （名义帧间隔 = 该轨迹有效观测时间戳差分中位数），不规则抽帧下仍成立；
  时间戳无效时回退 帧数/fps。
- missing/invalid 帧占用输出为空；区域均值只在 valid 帧上计算，
  **禁止把已知无效帧当作真实人数 0 参与状态评估**。

仍属 v0.2 的已知边界（接入 CSI 前必须在 v1 解决，见 docs/CSI规则草案框架.md）：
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
- 帧质量: missing/invalid 帧上的轨迹观测一律剔除（占用、事件、停留都不计）。
- 逐帧区域占用数: 该帧所有有效观测框中归属该区域的数量；missing/invalid 帧输出为空。
- 驻留段拆分: 按轨迹观测序列，明确跨区必拆；同区缺席 >= interruption_frames 拆；
  同区缺席 1–2 帧视为漏检抖动不拆。
- 进入/离开事件: 每个驻留段各计一次进入与离开。
- 停留时长: 见上（时间戳驱动，覆盖时长口径）。
- 密度: 占用数 / 区域面积(px^2) * 10000，单位 人/万px²（v1 标定落地后换 人/m^2）。
- 全窗口无有效帧: 均值/最大占用/峰值密度输出空值（不可评估）；事件计数为 0
  仅表示未记录到有效事件（见头注 v0.2 变化第 3 条的复审纠正）。

用法:
    .venv/Scripts/python scripts/zone_metrics.py <tracks.csv> <zones.json> <out_dir> [fps] [frame_status.csv]
输出 out_dir/:
    zone_frame_occupancy.csv   每帧每区域占用数（missing/invalid 帧及不可评估结果为空）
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


def split_stay_segments(obs, interruption_frames):
    """把单条轨迹的观测序列拆成连续驻留段。

    obs: 按帧号排序的 [(frame, zone), ...]（仅含 valid 帧观测）。
    拆分规则：
    - 相邻观测区域不同 = 明确观测到的区域切换，**无条件拆分**
      （修复 A→B→A 短时跨区被合并的问题）；
    - 同区域但缺席帧数 = 帧号差 − 1 >= interruption_frames，按中断策略拆分；
    - 同区域缺席 1–2 帧 = 暂时漏检抖动，不拆分（case6 语义保留）。
    返回 [(zone, [frames...]), ...]，段内帧号严格递增。
    """
    segments = []
    cur_zone, cur_frames = obs[0][1], [obs[0][0]]
    for (prev_f, prev_z), (next_f, next_z) in zip(obs, obs[1:]):
        gap = next_f - prev_f - 1
        if next_z != prev_z or gap >= interruption_frames:
            segments.append((cur_zone, cur_frames))
            cur_zone, cur_frames = next_z, [next_f]
        else:
            cur_frames.append(next_f)
    segments.append((cur_zone, cur_frames))
    return segments


def compute(tracks, zones, fps, n_frames=None, frame_status=None, interruption_frames=3):
    frame_status = frame_status or {}
    zone_names = [z[0] for z in zones]
    if n_frames is None:
        hi = max((r["frame_id"] for r in tracks), default=-1)
        hi = max(hi, max(frame_status.keys(), default=-1))
        n_frames = hi + 1
    occ = defaultdict(lambda: defaultdict(int))          # frame -> zone -> count
    obs_of = defaultdict(list)                           # track -> [(frame, zone, ts)]（仅 valid 帧观测）
    n_dropped = 0                                        # 被剔除的 missing/invalid 帧观测数（可追溯）
    for r in tracks:
        if frame_status.get(r["frame_id"], VALID) != VALID:
            n_dropped += 1
            continue
        cx = (r["x1"] + r["x2"]) / 2.0
        cy = (r["y1"] + r["y2"]) / 2.0
        z = assign_zone(cx, cy, zones)
        occ[r["frame_id"]][z] += 1
        obs_of[r["track_id"]].append((r["frame_id"], z, r["timestamp_s"]))

    # 每轨迹名义帧间隔（基于有效观测的时间戳；不规则时间间隔支持）
    dt_of = {}
    for tid, obs in obs_of.items():
        dt_of[tid] = nominal_dt([t for _, _, t in obs])

    def dwell_s(tid, seg_frames):
        dt = dt_of.get(tid)
        if dt:
            ts = {f: t for f, _, t in obs_of[tid]}
            t0, t1 = ts[seg_frames[0]], ts[seg_frames[-1]]
            return (t1 - t0) + dt
        return len(seg_frames) / fps

    # 驻留段 -> 进出事件 + 停留
    track_rows = []   # (track_id, zone, frames_in_zone, dwell_s, entered, exited, seg_start, seg_end)
    enter_cnt = defaultdict(int)
    exit_cnt = defaultdict(int)
    for tid in sorted(obs_of):
        obs = sorted(obs_of[tid])
        seq = [(f, z) for f, z, _ in obs]
        for z, seg_frames in split_stay_segments(seq, interruption_frames):
            d = dwell_s(tid, seg_frames)
            track_rows.append([tid, z, len(seg_frames), round(d, 6), 1, 1, seg_frames[0], seg_frames[-1]])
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
    for name, x1, y1, x2, y2 in zones:
        area = (x2 - x1) * (y2 - y1)
        if n_valid == 0:
            # 全窗口无有效帧：不可评估，禁止输出 0 冒充"真实零值"
            mx = mean_occ = peak_density = None
        else:
            mx = max_occ[name]
            mean_occ = round(sum_occ[name] / n_valid, 6)
            peak_density = round(mx / area * 10000, 6)
        summary_rows.append([name, enter_cnt[name], exit_cnt[name],
                             mx, mean_occ, peak_density,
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

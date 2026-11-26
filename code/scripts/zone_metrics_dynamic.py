# -*- coding: utf-8 -*-
"""RQ2 第二批B 动态指标模块 v1.0（2026-11-27，终审 ACCEPT WITH SCOPE 后实施）。

输入：zone_metrics_v1.compute 的输出（obs_rows 观测级 + track_rows 驻留段 +
frame_rows 帧级占用 + summary_rows 区域汇总 + quality），不绕过 v1 质量门控。
指标分组（按终审 §二 实施顺序）：
第一组 事件时间轴 / 流量 / 时间窗口统计；
第二组 物理速度（仅连续有效观测对）/ 方向集中度 / 通道逆向比例；
第三组 动态停留（在线口径，禁未来数据）/ 滞留增长 / 状态变化趋势。

通用语义（终审 §二/§四）：
- 统计窗口 W 与步长 S（帧为单位，fps 换算秒）；CSI 更新周期与 M-out-of-N
  确认策略由消费侧（Web/CSI）决定，本模块只产出窗口级指标，不做确认裁决；
- 窗口覆盖率 = 窗口内 valid 帧 / 窗口帧数 < coverage_min → 该窗口聚合指标
  一律 None（coverage 本身照常输出）；全窗口无效 → None，真实空场 → 0.0；
- 物理速度首版仅消费**连续（gap==0）有效观测对**（两侧 ts_status=ok、地面
  坐标可用、ts1>ts0）；异常时间戳与跨缺口观测对不计入可靠速度输入，只计数
  留痕（n_excluded_pairs）；
- 人员级聚合 = 该人在窗口区域内的可靠对速度中位数；观测对级聚合 = 全部
  可靠对池化的中位数 / p90。两者都输出，不混用；
- 方向集中度为速度加权口径（对级向量等权 = 按观测对加权）；通道主方向由
  配置声明（main_directions），静止对（速度 < v_stationary）单独计数，
  不参与 R 与逆向比的分母；
- 滞留为在线口径：只使用 ≤ 窗口末的观测，当前在区 = 末次观测所在驻留段
  尚未结束；累计停留 = 窗口末时刻 − 段进入时刻；禁止未来轨迹数据；
- 趋势斜率统一单位"每分钟"（per minute）。

确定性：纯标准库；同一输入输出完全一致。
"""
import math
from collections import defaultdict

_OUTSIDE = "__outside__"


class DynamicConfig:
    """动态指标窗口与阈值配置（θ 与 v_stationary 为候选值，暂不冻结）。"""

    def __init__(self, fps, window_frames=10, step_frames=10,
                 v_stationary=0.1, theta_stag_s=2.0, min_samples=3,
                 coverage_min=0.8, main_directions=None,
                 trend_eps=1e-9, min_trend_points=5):
        if fps <= 0 or not math.isfinite(fps):
            raise ValueError(f"fps 必须为正有限值: {fps}")
        self.fps = float(fps)
        self.window_frames = int(window_frames)
        self.step_frames = int(step_frames)
        if self.window_frames <= 0 or self.step_frames <= 0:
            raise ValueError("window_frames/step_frames 必须为正整数")
        self.v_stationary = float(v_stationary)
        self.theta_stag_s = float(theta_stag_s)
        self.min_samples = int(min_samples)
        self.coverage_min = float(coverage_min)
        # {zone: (dx, dy)}，通道主流方向（单位向量，内部归一化）
        self.main_directions = {}
        for z, d in (main_directions or {}).items():
            n = math.hypot(d[0], d[1])
            if not math.isfinite(n) or n <= 0:
                raise ValueError(f"区域 {z}: 主流方向须为非零有限向量: {d!r}")
            self.main_directions[z] = (d[0] / n, d[1] / n)
        self.trend_eps = float(trend_eps)
        self.min_trend_points = int(min_trend_points)


def _median(vals):
    vals = sorted(vals)
    n = len(vals)
    if n == 0:
        return None
    mid = n // 2
    return vals[mid] if n % 2 else (vals[mid - 1] + vals[mid]) / 2.0


def _p90(vals):
    vals = sorted(vals)
    n = len(vals)
    if n == 0:
        return None
    idx = max(0, math.ceil(0.9 * n) - 1)
    return vals[idx]


def _window_spans(n_frames, cfg):
    spans = []
    fs = 0
    idx = 0
    while fs < n_frames:
        fe = min(fs + cfg.window_frames, n_frames) - 1
        if fe >= fs:
            spans.append((idx, fs, fe))
        idx += 1
        fs += cfg.step_frames
    return spans


def _build_zone_info(zone_names, summary_rows):
    info = {}
    for row in summary_rows:
        # SUMMARY_HEADER 同 zone_metrics_v1
        info[row[0]] = {
            "zone_type": row[1],
            "bottleneck": bool(row[2]),
            "area_m2": row[17],
            "physical_ok": row[17] is not None,
        }
    return info


def _obs_index(obs_rows):
    """obs_rows -> {tid: [obs...]}（按帧排序）。obs 列序见 OBSERVATION_HEADER。"""
    by_track = defaultdict(list)
    for r in obs_rows:
        by_track[r[2]].append(r)
    for tid in by_track:
        by_track[tid].sort(key=lambda r: r[0])
    return by_track


def _reliable_pairs(by_track, frame_start, frame_end, zone_filter=None):
    """窗口 [frame_start, frame_end] 内的连续有效观测对（可靠速度输入）。

    条件：同区、帧号差 == 1、**末端帧落在窗口内**、两侧 ts_status == "ok"、
    地面坐标非 None、t2 > t1、zone_filter(z) 为真。
    返回 (zone, vx, vy, speed, tid) 列表。"""
    pairs = []
    for tid, obs in by_track.items():
        for a, b in zip(obs, obs[1:]):
            if b[0] > frame_end:
                break
            if b[0] < frame_start:
                continue
            if a[0] < b[0] - 1:        # 跨缺口观测对：不作为可靠速度输入
                continue
            if a[3] != b[3] or a[3] == _OUTSIDE:
                continue
            if zone_filter is not None and not zone_filter(a[3]):
                continue
            if a[10] != "ok" or b[10] != "ok":     # 异常时间戳不参与
                continue
            if a[6] is None or a[7] is None or b[6] is None or b[7] is None:
                continue
            dt = b[1] - a[1]
            if dt <= 0:
                continue
            vx = (b[6] - a[6]) / dt
            vy = (b[7] - a[7]) / dt
            if not (math.isfinite(vx) and math.isfinite(vy)):
                continue
            pairs.append((a[3], vx, vy, math.hypot(vx, vy), tid))
    return pairs


def _excluded_pair_count(by_track, frame_start, frame_end, zone_names):
    """窗口内被排除的对数（连续但 ts 异常/无地面坐标），仅留痕不消费。"""
    n = 0
    for tid, obs in by_track.items():
        for a, b in zip(obs, obs[1:]):
            if b[0] > frame_end:
                break
            if b[0] < frame_start:
                continue
            if a[0] == b[0] - 1 and a[3] == b[3] and a[3] in zone_names:
                if a[10] != "ok" or b[10] != "ok" \
                        or a[6] is None or b[6] is None:
                    n += 1
    return n


def _flow_for_window(track_rows, fs, fe):
    """驻留段事件在窗口 [fs, fe] 内的分类计数（按区域分列）。

    进入取段首帧、离开取段末帧；键为 (zone, "in_/out_<分类>")，
    消费侧按区域取子集，避免甲区退出被记到乙区。"""
    cnt = defaultdict(int)
    for r in track_rows:
        tid, zone, _frames, _dwell, _en, _ex, start, end, ecls, xcls, _st = r
        if zone == _OUTSIDE:
            continue
        if fs <= start <= fe:
            cnt[(zone, f"in_{ecls}")] += 1
        if fs <= end <= fe:
            cnt[(zone, f"out_{xcls}")] += 1
    return cnt


def _active_segments(track_rows, frame_end, ts_of_frame, by_track):
    """≤ frame_end 时刻仍在区域内的驻留段（在线口径，禁未来数据）。

    当前在区 = 该轨迹 ≤ frame_end 的末次观测所在驻留段（段首 ≤ 末次观测 ≤ 段末，
    即退出事件尚未发生）。段进入时刻取段首帧可用时间戳，缺失时回退 frame/fps。
    返回 {tid: (zone, enter_time_s, dwell_status_basis)}。"""
    last_obs_of = {}
    for tid, obs in by_track.items():
        frames = [r[0] for r in obs if r[0] <= frame_end]
        if frames:
            last_obs_of[tid] = max(frames)
    active = {}
    for r in track_rows:
        tid, zone, _f, _d, _e, _x, start, end, _ec, _xc, status = r
        last_obs = last_obs_of.get(tid)
        if last_obs is None or not (start <= last_obs <= end):
            continue
        if zone == _OUTSIDE:
            continue
        enter_t = ts_of_frame.get((tid, start))
        if enter_t is None:
            enter_t = start / _fps_holder[0]
        active[tid] = (zone, enter_t, status)
    return active


_fps_holder = [30.0]   # compute_dynamic 内设置，模块级仅内部使用


def stagnation_for_window(track_rows, frame_end, ts_of_frame, cfg, zone,
                          by_track):
    """在线滞留：当前在 zone 且累计停留 ≥ θ 的人数（obs 全部 ≤ frame_end）。"""
    n = 0
    basis = {"observed": 0, "estimated": 0, "lower_bound": 0}
    t_end = (frame_end + 1) / _fps_holder[0]   # 窗口末时刻（帧覆盖 [f, f+1)）
    for tid, (z, enter_t, status) in \
            _active_segments(track_rows, frame_end, ts_of_frame, by_track).items():
        if z != zone:
            continue
        basis[status] = basis.get(status, 0) + 1
        if t_end - enter_t >= cfg.theta_stag_s:
            n += 1
    return n, basis


def least_squares_slope_per_min(points, eps, min_points=5):
    """points = [(t_min, value)]（value 非 None）。斜率单位：值/分钟。
    有效点 < min_points 返回 None；|slope| <= eps → stable。"""
    pts = [(t, v) for t, v in points if v is not None]
    if len(pts) < min_points:
        return None
    n = len(pts)
    sx = sum(t for t, _ in pts)
    sy = sum(v for _, v in pts)
    sxx = sum(t * t for t, _ in pts)
    sxy = sum(t * v for t, v in pts)
    den = n * sxx - sx * sx
    if abs(den) < 1e-18:
        return None
    slope = (n * sxy - sx * sy) / den
    if not math.isfinite(slope):
        return None
    return slope


def compute_dynamic(obs_rows, track_rows, frame_rows, zone_names,
                    summary_rows, quality, cfg):
    """返回可 JSON 序列化的窗口级动态指标字典（结构见模块 docstring）。"""
    _fps_holder[0] = cfg.fps
    zone_info = _build_zone_info(zone_names, summary_rows)
    by_track = _obs_index(obs_rows)
    ts_of_frame = {(r[2], r[0]): r[1] for r in obs_rows}
    n_frames = len(frame_rows)
    spans = _window_spans(n_frames, cfg)

    # 帧 valid 掩码与占用索引
    occ_of = {}          # (frame, zone) -> count（valid 帧）
    valid_frames = set()
    for row in frame_rows:
        fi = row[0]
        if row[1] is None:
            continue
        valid_frames.add(fi)
        for j, z in enumerate(zone_names):
            occ_of[(fi, z)] = row[1 + j]

    prev_stag = {z: None for z in zone_names}
    mean_occ_series = {z: [] for z in zone_names}
    windows = []
    for idx, fs, fe in spans:
        w_len = fe - fs + 1
        w_frames = [f for f in range(fs, fe + 1)]
        n_valid = sum(1 for f in w_frames if f in valid_frames)
        coverage = n_valid / w_len
        window_duration_s = w_len / cfg.fps
        valid_obs_duration_s = n_valid / cfg.fps
        usable = coverage >= cfg.coverage_min

        pairs = _reliable_pairs(by_track, fs, fe,
                                zone_filter=lambda z: z in zone_info)
        excluded = _excluded_pair_count(by_track, fs, fe, set(zone_info))

        w_zones = {}
        for z in zone_names:
            z_pairs = [p for p in pairs if p[0] == z]
            # —— 时间窗口统计（第一组）——
            occs = [occ_of.get((f, z)) for f in w_frames]
            if usable:
                vals = [c for c in occs if c is not None]
                mean_occ = sum(vals) / len(vals) if vals else 0.0
                max_occ = max(vals) if vals else 0
            else:
                mean_occ = max_occ = None
            # —— 流量（第一组）：确认/跨缺口/不确定分列 + 时长与覆盖率 ——
            cnt_all = _flow_for_window(track_rows, fs, fe) if usable else {}
            cnt = {k[1]: v for k, v in cnt_all.items() if k[0] == z}
            flow = None
            if usable:
                in_c = cnt.get("in_confirmed", 0)
                out_c = cnt.get("out_confirmed", 0)
                in_g = cnt.get("in_cross_gap", 0)
                out_g = cnt.get("out_cross_gap", 0)
                uncertain_in = sum(v for k, v in cnt.items()
                                   if k.startswith("in_")
                                   and k not in ("in_confirmed", "in_cross_gap"))
                uncertain_out = sum(v for k, v in cnt.items()
                                    if k.startswith("out_")
                                    and k not in ("out_confirmed", "out_cross_gap"))
                flow = {
                    "in_confirmed": in_c, "out_confirmed": out_c,
                    "in_cross_gap": in_g, "out_cross_gap": out_g,
                    "in_appearance": cnt.get("in_appearance", 0),
                    "out_disappearance": cnt.get("out_disappearance", 0),
                    "in_gap": cnt.get("in_gap", 0),
                    "out_gap": cnt.get("out_gap", 0),
                    "uncertain_in": uncertain_in, "uncertain_out": uncertain_out,
                    "q_in_confirmed_per_s": round(in_c / window_duration_s, 6),
                    "q_out_confirmed_per_s": round(out_c / window_duration_s, 6),
                    "q_in_cross_gap_per_s": round(in_g / window_duration_s, 6),
                    "q_out_cross_gap_per_s": round(out_g / window_duration_s, 6),
                    "window_duration_s": round(window_duration_s, 6),
                    "valid_obs_duration_s": round(valid_obs_duration_s, 6),
                    "coverage": round(coverage, 6),
                }
            # —— 物理速度（第二组，可靠对）——
            speeds = [p[3] for p in z_pairs]
            per_person = defaultdict(list)
            for _z, _vx, _vy, sp, tid in z_pairs:
                per_person[tid].append(sp)
            person_med = {tid: _median(v) for tid, v in per_person.items()}
            moving = [p for p in z_pairs if p[3] >= cfg.v_stationary]
            stationary = [p for p in z_pairs if p[3] < cfg.v_stationary]
            if usable and zone_info[z]["physical_ok"]:
                if speeds:
                    speed = {
                        "pair_median_mps": round(_median(speeds), 6),
                        "pair_p90_mps": round(_p90(speeds), 6),
                        "person_median_mps":
                            round(_median(list(person_med.values())), 6)
                            if person_med else None,
                        "n_pairs": len(speeds),
                        "n_persons": len(person_med),
                        "n_stationary_pairs": len(stationary),
                    }
                else:
                    speed = None    # 无可靠速度输入：不可评估
            else:
                speed = None        # 物理不可用的区域：禁止像素口径冒充
            # —— 方向集中度 / 逆向比例（第二组）——
            direction = None
            if usable and zone_info[z]["physical_ok"]:
                d_hat = cfg.main_directions.get(z)
                mv = [(p[1], p[2], p[3]) for p in moving]
                if d_hat and len(mv) >= 1:
                    sx = sum(vx for vx, _vy, _s in mv)
                    sy = sum(vy for _vx, vy, _s in mv)
                    ssum = sum(s for _vx, _vy, s in mv)
                    r_res = math.hypot(sx, sy) / ssum if ssum > 0 else None
                    n_rev = sum(1 for vx, vy, _s in mv
                                if vx * d_hat[0] + vy * d_hat[1] < 0)
                    direction = {
                        "resultant_R": round(r_res, 6) if r_res is not None else None,
                        "reverse_ratio":
                            round(n_rev / len(mv), 6) if mv else None,
                        "n_moving_pairs": len(mv),
                        "n_reverse_pairs": n_rev,
                        "n_stationary_pairs": len(stationary),
                        "main_direction": list(d_hat),
                    }
            # —— 滞留与增长（第三组，在线口径）——
            if usable:
                n_stag, basis = stagnation_for_window(
                    track_rows, fe, ts_of_frame, cfg, z, by_track)
                growth = None
                if prev_stag[z] is not None:
                    growth = round((n_stag - prev_stag[z]) / window_duration_s, 6)
                prev_stag[z] = n_stag
                stagnation = {
                    "N_stag": n_stag,
                    "growth_per_s": growth,
                    "dwell_threshold_s": cfg.theta_stag_s,
                    "basis": basis,   # observed/estimated/lower_bound 分列
                }
            else:
                stagnation = None
            w_zones[z] = {
                "mean_occupancy": mean_occ,
                "max_occupancy": max_occ,
                "occupancy_coverage": round(coverage, 6),
                "flow": flow,
                "speed": speed,
                "direction": direction,
                "stagnation": stagnation,
            }
            mean_occ_series[z].append(((fe + 1) / cfg.fps / 60.0, mean_occ))
        windows.append({
            "index": idx, "frame_start": fs, "frame_end": fe,
            "coverage": round(coverage, 6),
            "usable": usable,
            "n_excluded_pairs": excluded,
            "zones": w_zones,
        })

    # —— 状态变化趋势（第三组）：斜率统一 per minute ——
    trends = {}
    for z in zone_names:
        slope = least_squares_slope_per_min(mean_occ_series[z], cfg.trend_eps,
                                            cfg.min_trend_points)
        trends[z] = {
            "metric": "mean_occupancy",
            "slope_per_min": round(slope, 6) if slope is not None else None,
            "trend": (None if slope is None else
                      ("stable" if abs(slope) <= cfg.trend_eps else
                       ("rising" if slope > 0 else "falling"))),
        }
    return {"windows": windows, "trends": trends,
            "config": {
                "fps": cfg.fps, "window_frames": cfg.window_frames,
                "step_frames": cfg.step_frames,
                "v_stationary_mps": cfg.v_stationary,
                "theta_stag_s": cfg.theta_stag_s,
                "min_samples": cfg.min_samples,
                "coverage_min": cfg.coverage_min,
                "trend_eps": cfg.trend_eps,
                "min_trend_points": cfg.min_trend_points,
                "main_directions": {z: list(d) for z, d in
                                    cfg.main_directions.items()},
            }}

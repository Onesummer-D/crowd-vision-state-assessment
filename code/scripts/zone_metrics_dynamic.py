# -*- coding: utf-8 -*-
"""RQ2 第二批B 动态指标模块 v1.1（2026-11-27，第二批B复审 ADJUST 整改版）。

输入：zone_metrics_v1.compute 的输出（obs_rows 观测级 + track_rows 驻留段 +
frame_rows 帧级占用 + summary_rows 区域汇总 + quality），不绕过 v1 质量门控。
指标分组（按终审 §二 实施顺序）：
第一组 事件时间轴 / 流量 / 时间窗口统计；
第二组 物理速度（仅连续有效观测对）/ 方向集中度 / 通道逆向比例 / 窗口物理密度；
第三组 动态停留（在线口径，禁未来数据）/ 滞留增长 / 状态变化趋势（离线+实时）。

复审 ADJUST 整改要点：
- P0.1 在线状态机：观测 observed / 短时丢失 lost（≤ lost_frames，保留在区，
  按 estimated 计）/ 超时失活 inactive（≥ timeout_frames，移出在区集合，
  **超时失活不等价确认离开**）/ 已跨界 exited（由流量事件表达）。
- P0.1 收尾（2026-11-28 复审）：lost 历史身份暂存统一按 estimated 推断质量，
  未观测时间不计入可靠停留下界；段内小缺口、跨缺口进入（gap/cross_gap）、
  异常/重复时间戳、时间基回退一并纳入 basis 降级；超时失活按实际发生时刻
  （末次观测 + timeout_frames）在流量时间轴以 disappearance（非 confirmed）
  表达——状态机仍不移回 confirmed，输入先于失活终止则不表达（不虚构离场）。
- P0.2 无未来信息泄漏：在线停留质量只由 ≤ 窗口末的观测推导（不依赖完整驻留段
  最终状态）；退出事件可用时刻 = 后继段首帧（跨界确认观测）；无后继的消失
  不用"轨迹终止"未来知识在缺席首帧表达，只在超时失活可知时刻表达。
- P0.3 一致时间轴：增长率分母 = 相邻可评估统计时点的实际时间差（窗口末时刻），
  前一窗口不可评估 → 增长降级 None（growth_basis 标注）。
- P0.4 basis 分列：observed / estimated / lower_bound 分列统计；N_stag 为可靠口径
  （observed + lower_bound），estimated 不计入可靠滞留人数；区分在区人员质量分布
  与达阈人员质量分布。
- 二.1 min_samples 真实门控速度与方向（人员级 n_persons / 对级 n_pairs /
  运动对 n_moving_pairs 分列计数，样本数随输出可见）。
- 二.2 方向集中度 R 独立于主方向配置；逆向比例仅在声明 main_directions 的
  通道输出，开放区域 reverse_ratio 为 None。
- 二.3 窗口级物理密度（mean/peak per m²），物理不可用为 None。
- 二.4/二.5 趋势：离线总体趋势 + 每窗口实时趋势（只消费当前及历史窗口）；
  元数据含有效点覆盖率、时间轴（窗口末时刻，per minute）、零值与 None 语义
  （0.0 是有效点，None 窗口不参与回归但计入覆盖率分母）。
- 二.6 输出携带标定来源/版本、绑定状态、区域物理可用性与有效样本信息。
- 二.7 配置参数有效范围硬校验；coverage_min ∈ (0,1] 保证全无效窗口输出
  None 而非真实零值。

通用语义（终审 §二/§四，继续有效）：
- 统计窗口 W 与步长 S（帧为单位，fps 换算秒）；CSI 更新周期与 M-out-of-N
  确认策略由消费侧决定，本模块只产出窗口级指标，不做确认裁决；
- 无有效数据输出 None 与真实零值 0.0 严格区分；像素口径禁止冒充物理量；
- 滞留/增长为在线口径：只使用 ≤ 窗口末的观测；趋势斜率统一 per minute。

确定性：纯标准库；同一输入输出完全一致。
"""
import math
from collections import defaultdict

_OUTSIDE = "__outside__"


class DynamicConfig:
    """动态指标窗口与阈值配置（θ / v_stationary / lost / timeout 等为候选值）。

    有效范围硬校验（复审二.7 + 三.4）：fps>0 有限；window/step 正整数；
    v_stationary ≥ 0 有限；theta_stag_s > 0；min_samples ≥ 1；
    coverage_min ∈ (0,1]；trend_eps ≥ 0；min_trend_points ≥ 2；
    0 ≤ lost_frames < timeout_frames。**整数参数禁止静默截断**：传入非整数
    （如 3.5、"3.5"、True）一律 ValueError，不得 int() 取整后继续使用。
    """

    @staticmethod
    def _strict_int(name, v):
        if isinstance(v, bool):
            raise ValueError(f"{name} 必须为整数: {v!r}")
        if isinstance(v, int):
            return v
        if isinstance(v, float):
            if math.isfinite(v) and v.is_integer():
                return int(v)
            raise ValueError(f"{name} 必须为整数，禁止静默截断: {v!r}")
        raise ValueError(f"{name} 必须为整数: {v!r}")

    def __init__(self, fps, window_frames=10, step_frames=10,
                 v_stationary=0.1, theta_stag_s=2.0, min_samples=3,
                 coverage_min=0.8, main_directions=None,
                 trend_eps=1e-9, min_trend_points=5,
                 lost_frames=5, timeout_frames=10):
        if isinstance(fps, bool) or not isinstance(fps, (int, float)) \
                or fps <= 0 or not math.isfinite(fps):
            raise ValueError(f"fps 必须为正有限值: {fps}")
        self.fps = float(fps)
        self.window_frames = self._strict_int("window_frames", window_frames)
        self.step_frames = self._strict_int("step_frames", step_frames)
        if self.window_frames <= 0 or self.step_frames <= 0:
            raise ValueError("window_frames/step_frames 必须为正整数")
        self.v_stationary = float(v_stationary)
        if not math.isfinite(self.v_stationary) or self.v_stationary < 0:
            raise ValueError(f"v_stationary 必须为非负有限值: {v_stationary}")
        self.theta_stag_s = float(theta_stag_s)
        if not math.isfinite(self.theta_stag_s) or self.theta_stag_s <= 0:
            raise ValueError(f"theta_stag_s 必须为正有限值: {theta_stag_s}")
        self.min_samples = self._strict_int("min_samples", min_samples)
        if self.min_samples < 1:
            raise ValueError(f"min_samples 必须 ≥ 1: {min_samples}")
        self.coverage_min = float(coverage_min)
        if not math.isfinite(self.coverage_min) \
                or not (0.0 < self.coverage_min <= 1.0):
            raise ValueError(f"coverage_min 必须在 (0, 1]: {coverage_min}")
        self.lost_frames = self._strict_int("lost_frames", lost_frames)
        self.timeout_frames = self._strict_int("timeout_frames", timeout_frames)
        if self.lost_frames < 0 or self.timeout_frames <= self.lost_frames:
            raise ValueError(
                f"需 0 ≤ lost_frames({lost_frames}) < timeout_frames({timeout_frames})")
        # {zone: (dx, dy)}，通道主流方向（单位向量，内部归一化）
        self.main_directions = {}
        for z, d in (main_directions or {}).items():
            n = math.hypot(d[0], d[1])
            if not math.isfinite(n) or n <= 0:
                raise ValueError(f"区域 {z}: 主流方向须为非零有限向量: {d!r}")
            self.main_directions[z] = (d[0] / n, d[1] / n)
        self.trend_eps = float(trend_eps)
        if not math.isfinite(self.trend_eps) or self.trend_eps < 0:
            raise ValueError(f"trend_eps 必须为非负有限值: {trend_eps}")
        self.min_trend_points = self._strict_int("min_trend_points",
                                                 min_trend_points)
        if self.min_trend_points < 2:
            raise ValueError(f"min_trend_points 必须 ≥ 2: {min_trend_points}")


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
    """统一的区域物理可用状态（复审三.3）。

    physical_ok = 标定有效 ∧ 绑定校验通过 ∧ ROI 投影非奇异 ∧ 非重叠调试
    区域——由 v1 summary 的 area_m2 是否为 None 承载（v1 在以上任一失败时
    一律不产出物理面积，重叠调试 ROI 同理）。动态模块的全部物理指标
    （density / speed / direction）只消费这一状态，禁止以像素口径或
    逐对地面坐标可用性绕过门控。
    """
    info = {}
    for row in summary_rows:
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


# ---------------------------------------------------------------- 在线状态机
# 驻留段视图：tid -> 按 start 排序的段列表（复审 P0.1/P0.2）
def _segments_by_track(track_rows):
    """保留 __outside__ 驻留段（复审 P0.1）：区外观测是确认区域退出的
    观测依据（A→outside 的 out_confirmed 由后继 outside 段首帧确认），
    不得在段视图丢弃。区域聚合时排除区外人员：
    - _online_in_zone 的 cur 段为 outside → zone=__outside__，各区域
      stagnation 循环按 zone 过滤，自然不计入任何区域；
    - _flow_for_window 的 outside 段事件计入 ("__outside__", ...) 键，
      按区域分列时被 zone_names 过滤。
    """
    segs = defaultdict(list)
    for r in track_rows:
        tid, zone = r[0], r[1]
        segs[tid].append({
            "tid": tid, "zone": zone, "start": r[6], "end": r[7],
            "ecls": r[8], "xcls": r[9],
        })
    for tid in segs:
        segs[tid].sort(key=lambda s: s["start"])
    return segs


def _flow_for_window(segs_by_track, fs, fe, cfg, n_frames):
    """驻留段事件在窗口 [fs, fe] 内的分类计数（按区域分列，在线可用时刻）。

    可用时刻（复审 P0.2，不得早于确认该事件的观测，禁未来数据）：
    - 进入事件（所有类型）：段首帧（首帧观测即确认进入）；
    - 退出事件（有后继段，后继首帧 ≤ 失活可知时刻 end+timeout）：后继段首帧
      （跨界/再入的确认观测）；
    - 退出事件（无后继，或后继段首帧 > 失活可知时刻）：不得用"轨迹终止"
      或"未来后继段"的知识推迟/改写失活表达（验收边界 2：未来窗口才重新
      出现的人员，其失活事件已在 end+timeout 可知，必须按该时刻以
      disappearance 表达，后继段仅作为新的进入事件）。消失仅在可知时刻
      表达：超时失活时刻（末次观测 + timeout_frames）；若输入在失活前
      终止（截断/视频结束），则永远无法区分"消失"与"输入截断"，不得表达
      （不虚构离场）。超时失活不等价确认离开，故以 disappearance
      （非 confirmed）分类表达。
    超时失活的在线状态处理（移出在区集合）见 _online_in_zone；
    本函数负责事件时间轴：失活按实际发生时刻进入流量统计。
    键为 (zone, "in_/out_<分类>")。"""
    cnt = defaultdict(int)
    for tid, segs in segs_by_track.items():
        for i, s in enumerate(segs):
            if fs <= s["start"] <= fe:
                cnt[(s["zone"], f"in_{s['ecls']}")] += 1
            deact = s["end"] + cfg.timeout_frames    # 失活可知时刻
            if i + 1 < len(segs) and segs[i + 1]["start"] <= deact:
                # 后继段在失活前/失活时刻出现：退出由后继段首帧确认
                avail = segs[i + 1]["start"]
                xcls = s["xcls"]
            else:
                # 无后继或后继段晚于失活可知时刻：失活不得被未来知识推迟，
                # 按 deact 以 disappearance 表达（输入先终止则不表达）。
                avail = deact
                xcls = "disappearance"
            if fs <= avail <= fe:
                cnt[(s["zone"], f"out_{xcls}")] += 1
    return cnt


def _online_in_zone(segs_by_track, by_track, ts_of_frame, frame_end, cfg):
    """≤ frame_end 时刻各轨迹的在区在线状态（在线口径，禁未来数据）。

    状态机（复审 P0.1）：观测 observed（末次观测距窗口末 ≤ lost_frames）/
    短时丢失 lost（< timeout_frames，保留在区，质量降级 estimated）/
    超时失活 inactive（移出在区，不等价真实离开）。
    已跨界（后继段首 ≤ frame_end）不在区。
    返回 {tid: {"zone","state","dwell_s","basis"}}；在线停留质量只由
    ≤ frame_end 的观测推导，不依赖完整驻留段最终状态（复审 P0.2）。"""
    t_end = (frame_end + 1) / cfg.fps
    in_zone = {}
    for tid, segs in segs_by_track.items():
        obs = by_track.get(tid, [])
        last_obs = None
        for r in obs:
            if r[0] <= frame_end:
                last_obs = r[0]
            else:
                break
        if last_obs is None:
            continue
        cur = None
        for s in segs:
            if s["start"] <= last_obs:
                cur = s
            else:
                break
        if cur is None:
            continue
        # 已跨界？后继段首帧 ≤ frame_end（其首帧观测已在 obs 中，≤ frame_end）
        nxt = next((s for s in segs if s["start"] > cur["start"]
                    and s["start"] <= frame_end), None)
        if nxt is not None:
            continue    # 已跨界：不在区（退出由流量事件表达）
        lost = frame_end - last_obs
        if lost >= cfg.timeout_frames:
            state = "inactive"
            continue    # 超时失活：移出，不生成退出事件
        state = "observed" if lost <= cfg.lost_frames else "lost"
        # 在线停留质量（复审 P0.1 收尾）：只由 ≤ frame_end 的实际观测推导。
        # 历史身份暂存一律按 estimated 推断质量——包括 state 仍为 observed
        # 但末次观测早于窗口末（丢失 1..lost_frames 帧）的情形：未经实际
        # 观测的时间不得计作可靠停留下界（验收边界 1）；estimated 不得进入
        # 可靠 N_stag；超时失活在上面已移出，不等价确认离开。降级条件：
        # 末次观测早于窗口末（含 lost）、段内小缺口、跨缺口进入（gap/
        # cross_gap）、异常时间戳、重复时间戳、时间基回退。
        seg_hi = min(cur["end"], frame_end)
        seg_obs = [r for r in obs if cur["start"] <= r[0] <= seg_hi]
        frames_in = sorted(r[0] for r in seg_obs)
        anomalous = any(r[10] != "ok" for r in seg_obs)
        internal_gap = any(b - a > 1 for a, b in zip(frames_in, frames_in[1:]))
        dup_ts = any(r[10] == "duplicate" for r in seg_obs)
        cross_gap_enter = cur["ecls"] in ("gap", "cross_gap")
        enter_t = ts_of_frame.get((tid, cur["start"]))
        fallback = enter_t is None
        if fallback:
            enter_t = cur["start"] / cfg.fps
        if lost > 0 or anomalous or fallback or internal_gap \
                or dup_ts or cross_gap_enter:
            basis = "estimated"
        else:
            basis = "lower_bound"     # 连续有效观测到窗口末、时间基可靠
        # 累计停留口径：实际观测到窗口末（lost==0）才算到窗口末；任何身份
        # 暂存（丢失 ≥1 帧）只算到最后实际观测，未观测时间不计入。
        t_exit = t_end if lost == 0 else (last_obs + 1) / cfg.fps
        dwell = max(0.0, t_exit - enter_t)
        in_zone[tid] = {"zone": cur["zone"], "state": state,
                        "dwell_s": dwell, "basis": basis}
    return in_zone


def stagnation_for_window(in_zone, prev_point, t_now, cfg, zone):
    """在线滞留：当前在 zone 且累计停留 ≥ θ 的人数（basis 分列，复审 P0.4）。

    N_stag = 可靠口径（observed + lower_bound）；estimated 单列不计入。
    增长分母 = 相邻可评估统计时点的实际时间差（复审 P0.3）；前一窗口不可评估
    → 增长 None 并标注 growth_basis="prev_unusable"。"""
    in_basis = {"observed": 0, "estimated": 0, "lower_bound": 0}
    stag_basis = {"observed": 0, "estimated": 0, "lower_bound": 0}
    for tid, st in in_zone.items():
        if st["zone"] != zone:
            continue
        in_basis[st["basis"]] += 1
        if st["dwell_s"] >= cfg.theta_stag_s:
            stag_basis[st["basis"]] += 1
    n_stag = stag_basis["observed"] + stag_basis["lower_bound"]
    growth = None
    growth_dt = None
    growth_basis = None
    if prev_point is None:
        growth_basis = "first_window"
    else:
        prev_t, prev_n, prev_ok = prev_point
        if not prev_ok:
            growth_basis = "prev_unusable"
        else:
            dt = t_now - prev_t
            if dt <= 0:
                growth_basis = "degenerate_dt"
            else:
                growth_dt = dt
                growth = round((n_stag - prev_n) / dt, 6)
                growth_basis = "ok"
    return {
        "N_stag": n_stag,
        "N_stag_by_basis": stag_basis,
        "in_zone_by_basis": in_basis,
        "in_zone_total": sum(in_basis.values()),
        "growth_per_s": growth,
        "growth_dt_s": growth_dt,
        "growth_basis": growth_basis,
        "dwell_threshold_s": cfg.theta_stag_s,
    }, (t_now, n_stag, True)


def least_squares_slope_per_min(points, eps, min_points=5):
    """points = [(t_min, value)]。斜率单位：值/分钟。0.0 是有效点，None 窗口
    由调用方剔除（不计入回归点但计入覆盖率分母）。有效点 < min_points → None。"""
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


def _trend_dict(series, cfg):
    """由窗口序列生成趋势字典（含覆盖率等元数据，复审二.5）。

    覆盖率质量门控（复审三.2）：有效点比例 < coverage_min 时趋势判读
    不可用——slope/trend 一律 None（点仍计数并报告 coverage），防止
    大片缺失窗口上的趋势被误读。"""
    n_total = len(series)
    n_valid = sum(1 for _, v in series if v is not None)
    coverage = round(n_valid / n_total, 6) if n_total else None
    gated = coverage is not None and coverage < cfg.coverage_min
    if gated:
        slope = None
    else:
        slope = least_squares_slope_per_min(series, cfg.trend_eps,
                                            cfg.min_trend_points)
    return {
        "metric": "mean_occupancy",
        "slope_per_min": round(slope, 6) if slope is not None else None,
        "trend": (None if slope is None else
                  ("stable" if abs(slope) <= cfg.trend_eps else
                   ("rising" if slope > 0 else "falling"))),
        "n_points": n_total,
        "n_valid_points": n_valid,
        "coverage": coverage,
        "coverage_gated": gated,
        "coverage_min": cfg.coverage_min,
        "time_axis": "window_end_min",
        "zero_vs_none": "0.0 是有效采样点；None 窗口不参与回归但计入 n_points",
    }


def compute_dynamic(obs_rows, track_rows, frame_rows, zone_names,
                    summary_rows, quality, cfg):
    """返回可 JSON 序列化的窗口级动态指标字典（结构见模块 docstring）。"""
    zone_info = _build_zone_info(zone_names, summary_rows)
    by_track = _obs_index(obs_rows)
    segs_by_track = _segments_by_track(track_rows)
    ts_of_frame = {(r[2], r[0]): r[1] for r in obs_rows}
    n_frames = len(frame_rows)
    spans = _window_spans(n_frames, cfg)

    calib_info = {
        "source": quality.get("calibration_source"),
        "version": quality.get("calibration_version"),
        "valid": quality.get("calibration_valid"),
        "binding_mismatch": bool(quality.get("calibration_binding_mismatch")),
    }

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

    prev_stag = {z: None for z in zone_names}   # (t_now, N_stag, usable)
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
        t_now = (fe + 1) / cfg.fps

        pairs = _reliable_pairs(by_track, fs, fe,
                                zone_filter=lambda z: z in zone_info)
        excluded = _excluded_pair_count(by_track, fs, fe, set(zone_info))
        in_zone = _online_in_zone(segs_by_track, by_track, ts_of_frame,
                                  fe, cfg)

        w_zones = {}
        for z in zone_names:
            z_pairs = [p for p in pairs if p[0] == z]
            physical_ok = zone_info[z]["physical_ok"]
            # —— 时间窗口统计（第一组）——
            occs = [occ_of.get((f, z)) for f in w_frames]
            if usable:
                vals = [c for c in occs if c is not None]
                mean_occ = sum(vals) / len(vals) if vals else 0.0
                max_occ = max(vals) if vals else 0
            else:
                mean_occ = max_occ = None
            # —— 窗口级物理密度（复审二.3）——
            if usable and physical_ok and mean_occ is not None:
                area = zone_info[z]["area_m2"]
                density = {
                    "mean_per_m2": round(mean_occ / area, 6),
                    "peak_per_m2": round(max_occ / area, 6),
                }
            else:
                density = None
            # —— 流量（第一组）：确认/跨缺口/不确定分列 + 时长与覆盖率 ——
            cnt_all = _flow_for_window(segs_by_track, fs, fe, cfg,
                                       n_frames) if usable else {}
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
            # —— 物理速度（第二组，可靠对；min_samples 门控，复审二.1）——
            speeds = [p[3] for p in z_pairs]
            per_person = defaultdict(list)
            for _z, _vx, _vy, sp, tid in z_pairs:
                per_person[tid].append(sp)
            person_med = {tid: _median(v) for tid, v in per_person.items()}
            moving = [p for p in z_pairs if p[3] >= cfg.v_stationary]
            stationary = [p for p in z_pairs if p[3] < cfg.v_stationary]
            if usable and physical_ok:
                if speeds:
                    pair_ok = len(speeds) >= cfg.min_samples
                    person_ok = len(person_med) >= cfg.min_samples
                    speed = {
                        "pair_median_mps":
                            round(_median(speeds), 6) if pair_ok else None,
                        "pair_p90_mps":
                            round(_p90(speeds), 6) if pair_ok else None,
                        "person_median_mps":
                            round(_median(list(person_med.values())), 6)
                            if person_med and person_ok else None,
                        "n_pairs": len(speeds),
                        "n_persons": len(person_med),
                        "n_stationary_pairs": len(stationary),
                        "min_samples": cfg.min_samples,
                    }
                else:
                    speed = None    # 无可靠速度输入：不可评估
            else:
                speed = None        # 物理不可用的区域：禁止像素口径冒充
            # —— 方向集中度 / 逆向比例（第二组；R 独立于主方向，复审二.2；
            #     逆向比例仅通道适用：实际判断 zone_type，复审三.1）——
            direction = None
            if usable and physical_ok:
                # 主方向与逆向比例只在通道（zone_type == "corridor"）生效；
                # 开放区域即使配置了 main_directions 也不输出逆向语义。
                channel = zone_info[z]["zone_type"] == "corridor"
                d_hat = cfg.main_directions.get(z) if channel else None
                mv = [(p[1], p[2], p[3]) for p in moving]
                if mv:
                    sx = sum(vx for vx, _vy, _s in mv)
                    sy = sum(vy for _vx, vy, _s in mv)
                    ssum = sum(s for _vx, _vy, s in mv)
                    r_res = math.hypot(sx, sy) / ssum if ssum > 0 else None
                    n_rev = sum(1 for vx, vy, _s in mv
                                if vx * d_hat[0] + vy * d_hat[1] < 0) \
                        if d_hat else None
                    moving_ok = len(mv) >= cfg.min_samples
                    direction = {
                        # 集中度独立于主方向配置；样本不足 → None（计数保留）
                        "resultant_R": round(r_res, 6)
                        if (r_res is not None and moving_ok) else None,
                        # 逆向比例仅适用于声明主方向的通道（开放区域 None）
                        "reverse_ratio":
                            round(n_rev / len(mv), 6)
                            if (d_hat and n_rev is not None and moving_ok)
                            else None,
                        "n_moving_pairs": len(mv),
                        "n_reverse_pairs": n_rev if d_hat else 0,
                        "n_stationary_pairs": len(stationary),
                        "main_direction": list(d_hat) if d_hat else None,
                        "zone_type": zone_info[z]["zone_type"],
                        "min_samples": cfg.min_samples,
                    }
            # —— 滞留与增长（第三组，在线口径）——
            if usable:
                stagnation, prev_stag[z] = stagnation_for_window(
                    in_zone, prev_stag[z], t_now, cfg, z)
            else:
                stagnation = None
                prev_stag[z] = (t_now, None, False)   # 降级点（P0.3）
            w_zones[z] = {
                "mean_occupancy": mean_occ,
                "max_occupancy": max_occ,
                "occupancy_coverage": round(coverage, 6),
                "density": density,
                "flow": flow,
                "speed": speed,
                "direction": direction,
                "stagnation": stagnation,
                "physical_ok": physical_ok,
            }
            mean_occ_series[z].append((t_now / 60.0, mean_occ))
        # —— 实时趋势（只消费当前及历史窗口，复审二.4）——
        trend_rt = {}
        for z in zone_names:
            trend_rt[z] = _trend_dict(mean_occ_series[z], cfg)
        windows.append({
            "index": idx, "frame_start": fs, "frame_end": fe,
            "coverage": round(coverage, 6),
            "usable": usable,
            "n_excluded_pairs": excluded,
            "zones": w_zones,
            "calibration": calib_info,
            "trend_realtime": trend_rt,
        })

    # —— 离线总体趋势（第三组）：斜率统一 per minute ——
    trends = {}
    for z in zone_names:
        trends[z] = _trend_dict(mean_occ_series[z], cfg)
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
                "lost_frames": cfg.lost_frames,
                "timeout_frames": cfg.timeout_frames,
                "main_directions": {z: list(d) for z, d in
                                    cfg.main_directions.items()},
            }}

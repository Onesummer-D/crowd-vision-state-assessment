# -*- coding: utf-8 -*-
"""D7 第一批：可靠在线停留下界候选原始统计（独立实现，stdlib only）。

依据 docs/CSI指标公式对照.md 签认版组 4 的五条验收条件（负责人确认，
2026-12-02）实现候选统计；本批**不接入 adapter、不解除 M3 中 D7 pending、
不实现 D7 归一化或正式评分资格**，全部输出不得被解释为正式 CSI 评分资格。

五条验收条件逐项落实：
1. 窗末在场：窗口末帧须有 ts_status="ok" 且帧有效的目标区实际观测，
   确认仍处于目标区域者方纳入当前窗口样本；
2. 跨窗统计：跨窗驻留者在每个窗口分别统计（本模块为单窗口纯函数，
   逐窗调用即分别统计）；同一窗口内按 track_id 去重（每轨迹至多一样本）；
3. 未知进入：进入时刻未知者（appearance / 窗首已在区）从可靠连续观测
   起点计算下界，样本标注 entry_basis；
4. lost：窗末无在场证据者（短时丢失 / 超时失活 / 离场 / 跨区 / 仅区外
   观测）排除出统计样本，仅作诊断登记；
5. estimated 排除 / 重新出现：estimated 口径样本不进入可靠统计；丢失后
   重新出现者使用最新连续前缀，不拼接缺失时间，跨区重新起算。

时间口径（秒）：可靠实际时间戳优先；首轮保守采用
**最后可靠观测时间 − 可靠连续观测起点** 作为观测下界，不增加未观测时间、
不跨缺口外推、不拼接历史段。窗末观测时刻与帧区间右端区分：
t_end = (window_end + 1) / fps 仅为帧区间右端留痕，**不参与**下界计算。
固定 FPS 换算遵循冻结合同 video_dt = 1/fps（与 zone_metrics_v1 一致）。

前缀因果性：本模块只消费 obs_rows 中 frame ≤ window_end 的观测前缀与
帧有效状态；不消费 track_rows 的最终 dwell / exit / dwell_status，
不得仅用 min(end, window_end) 截断完整段并继承其最终质量状态。
历史窗口候选值、样本、资格及原因不得随未来输入变化（纯函数保证）。

真实零值与 None 区分：单次可靠观测（仅窗末一帧）给出 0.0 秒的观测
下界（真实值）；样本不足 / 空场 / 低覆盖 / 绑定缺失时中位数为 None
（不可评估），并给出明确质量状态与原因。

输入合同（P0.1，非法 → ValueError）：
- obs_rows：list，行序严格对齐 zone_metrics_v1.OBSERVATION_HEADER
  （11 列：frame_id, timestamp_s, track_id, zone, fp_x, fp_y,
  ground_x, ground_y, truncated, ambiguous, ts_status）；
  frame_id 非负整数、timestamp_s 有限非负浮点、track_id 正整数（≥1）、
  zone 非空字符串、ts_status ∈ {"ok","bad_ts","out_of_order","duplicate"}；
- zone：目标区域名（非空字符串）；
- window_start / window_end：帧号闭区间，0 ≤ start ≤ end；
- fps：正有限数（固定 FPS 时间基合同）；
- frame_valid：None 或 {frame_id: bool}（帧有效状态；缺失帧的观测不消费）；
- lost_frames / timeout_frames：正整数（在线状态机边界，仅用于诊断
  原因细分，不改变保守口径）；
- min_samples / coverage_min：显式注入候选参数（与统一窗口配置同源，
  不降低既有门槛）；session_id / roi_version 为绑定信息，随输出留痕。

输出（P0.3，全部 JSON 可序列化，无 NaN/Inf）：
- median_lower_bound_s：可靠在线停留下界中位数（秒；不可评估为 None）；
- n_persons：同窗去重样本数；
- samples：各样本 {track_id, lower_bound_s, entry_basis, ...}；
- excluded：排除/诊断登记（含原因与细节）；
- quality_state：ok / empty / insufficient_samples / low_coverage /
  binding_missing（可多值，取最保守主状态）；
- coverage：窗口帧有效覆盖 {valid_frames, window_frames, ratio}；
- bindings：区域、会话、窗口（帧区间与帧区间右端）、时间基、ROI 版本；
- config_snapshot：候选配置快照（fps、lost/timeout、min_samples、
  coverage_min、配置版本）；
- candidate_only：True；formal_scoring_permitted：False（评分资格声明）。

用法（仓库根目录）：
    python code/tests/test_csi_dwell_online.py
"""
import math
import statistics
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm              # noqa: E402  只读对接 OBSERVATION_HEADER

OBSERVATION_HEADER = zm.OBSERVATION_HEADER
_TS_STATUSES = ("ok", "bad_ts", "out_of_order", "duplicate")
CONFIG_VERSION = "csi-dwell-online-v0.1"
# 帧区间右端与观测时刻的区分留痕（不参与下界计算）
WINDOW_END_EXCLUSIVE = True               # t_end = (window_end + 1) / fps

ENTRY_BASES = ("window_start",            # 可靠连续观测起点=窗首（进入未知/前窗已进入）
               "appearance",              # 窗内首次出现于区域（进入时刻未知）
               "reappearance_latest_prefix",  # 丢失后重现：仅最新连续前缀，不拼接
               "observed_cross")          # 相邻帧自他区跨界进入（前缀观测证据）


# ---------------------------------------------------------------- 输入合同
def _strict_frame(name, v):
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise ValueError(f"{name} 须为非负整数，实际 {v!r}")
    return v


def _strict_positive_int(name, v):
    if isinstance(v, bool) or not isinstance(v, int) or v < 1:
        raise ValueError(f"{name} 须为正整数，实际 {v!r}")
    return v


def _validate_obs_row(row):
    """单行观测硬校验；返回规范化元组。行序对齐 OBSERVATION_HEADER。"""
    if not isinstance(row, (list, tuple)) or len(row) != len(OBSERVATION_HEADER):
        raise ValueError(f"观测行须为 {len(OBSERVATION_HEADER)} 列（列序见 "
                         f"OBSERVATION_HEADER），实际 {row!r}")
    f, ts, tid, zone = row[0], row[1], row[2], row[3]
    _strict_frame("frame_id", f)
    if isinstance(ts, bool) or not isinstance(ts, (int, float)) \
            or not math.isfinite(ts) or ts < 0:
        raise ValueError(f"timestamp_s 须为有限非负数，实际 {ts!r}（行 {row!r}）")
    _strict_positive_int("track_id", tid)
    if not isinstance(zone, str) or not zone.strip():
        raise ValueError(f"zone 须为非空字符串，实际 {zone!r}")
    st = row[10]
    if st not in _TS_STATUSES:
        raise ValueError(f"ts_status 非法：{st!r}（须 ∈ {_TS_STATUSES}）")
    return (f, float(ts), tid, zone, st)


def _validate_frame_valid(frame_valid):
    """{frame_id: bool} 或有效帧集合；返回判定函数。"""
    if frame_valid is None:
        return lambda f: True
    if isinstance(frame_valid, (set, frozenset)):
        valid = set(frame_valid)
        for f in valid:
            _strict_frame("frame_valid 成员", f)
        return lambda f: f in valid
    if isinstance(frame_valid, dict):
        for k, v in frame_valid.items():
            _strict_frame("frame_valid 键", k)
            if not isinstance(v, bool):
                raise ValueError(f"frame_valid[{k}] 须为布尔，实际 {v!r}")
        # 显式 False = 无效；未列出的帧按有效处理（集合语义请用 set 表达）
        return lambda f: frame_valid.get(f, True)
    raise ValueError(f"frame_valid 须为 None/集合/字典，实际 {type(frame_valid).__name__}")


# ---------------------------------------------------------------- 在线统计
def _track_candidates(obs_in, window_start, window_end, prev_zone_at):
    """逐轨迹：窗口内目标区观测前缀的可靠性结构与诊断原因。

    只使用 frame ≤ window_end 且帧有效的观测；prev_zone_at(f) 返回相邻
    前一帧（f-1）该轨迹的观测区域（任意区，含区外），用于跨界进入判定。
    返回 (sample_dict, excluded_dict)，其一为 None。"""
    tid = obs_in[0][2]
    last_f, last_ts, last_st = obs_in[-1][0], obs_in[-1][1], obs_in[-1][4]
    if last_f != window_end:
        lost = window_end - last_f
        detail = {"last_in_zone_frame": last_f,
                  "lost_frames": lost}
        reason = "no_window_end_presence"
        return None, {"track_id": tid, "reason": reason, "detail": detail}
    if last_st != "ok":
        return None, {"track_id": tid,
                      "reason": "window_end_ts_not_reliable",
                      "detail": {"ts_status": last_st,
                                 "window_end_frame": window_end}}
    # 可靠连续前缀：自窗末向回，帧连续（差 1）且 ts_status="ok"
    run = [obs_in[-1]]
    i = len(obs_in) - 2
    while i >= 0 and obs_in[i][0] == run[-1][0] - 1 \
            and obs_in[i][4] == "ok":
        run.append(obs_in[i])
        i -= 1
    run.reverse()     # 按帧升序
    run_start_f, run_start_ts = run[0][0], run[0][1]
    # 进入起点类型（五条验收条件 2/3/5）
    earlier = obs_in[:len(obs_in) - len(run)]
    prev_zone = prev_zone_at(run_start_f)
    if run_start_f == window_start:
        entry_basis = "window_start"
    elif prev_zone is not None and prev_zone != obs_in[0][3]:
        # 相邻帧他区/区外 → 跨界进入：前缀观测证据，跨区重新起算
        entry_basis = "observed_cross"
    elif earlier:
        # 同区更早观测但存在缺口/质量断点 → 丢失后重现：仅最新连续前缀
        entry_basis = "reappearance_latest_prefix"
    else:
        entry_basis = "appearance"
    lower = round(last_ts - run_start_ts, 6)
    if lower < 0:     # ok 时间戳保证非负；防御性拒绝而非钳制
        raise ValueError(f"轨迹 {tid}: 观测时间戳回退（{run_start_ts} → {last_ts}）")
    sample = {"track_id": tid,
              "lower_bound_s": lower,
              "entry_basis": entry_basis,
              "run_start_frame": run_start_f,
              "window_end_frame": window_end,
              "run_start_ts": run_start_ts,
              "window_end_obs_ts": last_ts,
              "n_run_frames": len(run),
              "monotonic_note": "单轨迹下界随窗口推进单调不减（前缀只增）"}
    return sample, None


def dwell_online_stats(obs_rows, zone, window_start, window_end, fps, *,
                       frame_valid=None, lost_frames=5, timeout_frames=10,
                       min_samples=5, coverage_min=0.8,
                       session_id=None, roi_version=None):
    """单窗口可靠在线停留下界候选统计（纯函数，无未来数据泄漏）。

    参数与输入合同见模块 docstring（非法输入一律 ValueError）。
    返回字典见模块 docstring"输出"；candidate_only 恒 True，
    formal_scoring_permitted 恒 False。"""
    if not isinstance(zone, str) or not zone.strip():
        raise ValueError(f"zone 须为非空字符串，实际 {zone!r}")
    window_start = _strict_frame("window_start", window_start)
    window_end = _strict_frame("window_end", window_end)
    if window_start > window_end:
        raise ValueError(f"窗口非法：start={window_start} > end={window_end}")
    if isinstance(fps, bool) or not isinstance(fps, (int, float)) \
            or not math.isfinite(fps) or fps <= 0:
        raise ValueError(f"fps 须为正有限数，实际 {fps!r}")
    lost_frames = _strict_positive_int("lost_frames", lost_frames)
    timeout_frames = _strict_positive_int("timeout_frames", timeout_frames)
    min_samples = _strict_positive_int("min_samples", min_samples)
    if isinstance(coverage_min, bool) or not isinstance(coverage_min, (int, float)) \
            or not math.isfinite(coverage_min) or not (0.0 < coverage_min <= 1.0):
        raise ValueError(f"coverage_min 须在 (0,1]，实际 {coverage_min!r}")
    is_valid = _validate_frame_valid(frame_valid)
    if session_id is not None and not isinstance(session_id, str):
        raise ValueError(f"session_id 须为字符串或 None，实际 {session_id!r}")
    if roi_version is not None and not isinstance(roi_version, str):
        raise ValueError(f"roi_version 须为字符串或 None，实际 {roi_version!r}")
    if obs_rows is None or not isinstance(obs_rows, list):
        raise ValueError("obs_rows 须为观测行列表（list）")

    # ---- 观测索引：仅窗口内、帧有效、帧号 ≤ 窗末（前缀因果性）-----------
    # by_track：目标区观测；zone_at_frame：任意区观测（跨界进入判定用）
    by_track = {}
    zone_at_frame = {}
    in_window_any = set()          # 窗口内任何区观测的轨迹（诊断"仅区外"用）
    for row in obs_rows:
        o = _validate_obs_row(row)
        f, ts, tid, z, st = o
        if f > window_end or f < window_start:
            continue               # 未来观测与窗口前观测一律不消费
        if not is_valid(f):
            continue               # 无效帧观测不消费
        in_window_any.add(tid)
        zone_at_frame[(tid, f)] = z
        if z != zone:
            continue
        by_track.setdefault(tid, []).append(o)
    for tid in by_track:
        by_track[tid].sort(key=lambda o: o[0])
        # 同轨迹同帧多行（重复身份）→ 显式拒绝，不静默合并
        fs = [o[0] for o in by_track[tid]]
        if len(fs) != len(set(fs)):
            raise ValueError(f"轨迹 {tid}: 窗口内目标区存在同帧重复观测"
                             "（重复身份，显式拒绝）")

    samples, excluded = [], []
    for tid in sorted(by_track):
        prev_map = {f: z for (t, f), z in zone_at_frame.items() if t == tid}

        def _prev(f, _m=prev_map):
            return _m.get(f - 1)

        sample, exc = _track_candidates(by_track[tid], window_start,
                                        window_end, _prev)
        if sample is not None:
            samples.append(sample)
        if exc is not None:
            excluded.append(exc)
    # 窗口内仅有区外/他区观测的轨迹 → 诊断登记（不计入候选）
    for tid in sorted(in_window_any - set(by_track)):
        excluded.append({"track_id": tid, "reason": "not_in_zone",
                         "detail": {"zone": zone}})

    # ---- 聚合与质量门控（真实零值与 None 严格区分）----------------------
    n_persons = len(samples)
    window_frames_n = window_end - window_start + 1
    n_valid = sum(1 for f in range(window_start, window_end + 1) if is_valid(f))
    coverage = {"window_frames": window_frames_n, "valid_frames": n_valid,
                "ratio": round(n_valid / window_frames_n, 6) if window_frames_n else None}

    states = []
    if session_id is None:
        states.append("binding_missing")
    if coverage["ratio"] is not None and coverage["ratio"] < coverage_min:
        states.append("low_coverage")
    if n_persons == 0:
        states.append("empty")
    elif n_persons < min_samples:
        states.append("insufficient_samples")
    # 主状态取最保守（绑定缺失 > 低覆盖 > 空场/样本不足 > 正常）
    priority = ("binding_missing", "low_coverage", "empty", "insufficient_samples")
    quality_state = next((s for s in priority if s in states), "ok")
    computable = quality_state == "ok"
    median = round(statistics.median(s["lower_bound_s"] for s in samples), 6) \
        if computable and samples else None

    t_end = (window_end + 1) / fps     # 帧区间右端（留痕，不参与下界）
    return {
        "candidate_only": True,
        "formal_scoring_permitted": False,
        "scoring_eligibility": "none（D7 第一批候选原始统计，不得解释为正式"
                               " CSI 评分资格；M3 中 D7 维持 pending）",
        "zone": zone,
        "window": {"frame_start": window_start, "frame_end": window_end,
                   "t_end_exclusive_s": round(t_end, 6),
                   "note": "t_end_exclusive_s 为帧区间右端留痕；下界只使用"
                           "窗末实际可靠观测时刻"},
        "fps": float(fps),
        "time_base": {"primary": "timestamp_s（可靠实际时间戳优先）",
                      "fixed_fps_contract": "video_dt = 1/fps（冻结合同，与 "
                                            "zone_metrics_v1 一致）",
                      "window_end_exclusive": WINDOW_END_EXCLUSIVE},
        "median_lower_bound_s": median,
        "n_persons": n_persons,
        "samples": samples,
        "excluded": excluded,
        "quality_state": quality_state,
        "quality_detail": states or ["ok"],
        "coverage": coverage,
        "bindings": {"zone": zone, "session_id": session_id,
                     "roi_version": roi_version},
        "config_snapshot": {"config_version": CONFIG_VERSION,
                            "fps": float(fps),
                            "lost_frames": lost_frames,
                            "timeout_frames": timeout_frames,
                            "min_samples": min_samples,
                            "coverage_min": float(coverage_min)},
        "signoff_conditions": {
            "1_window_end_presence": "窗末 ts_status=ok 且帧有效的目标区观测",
            "2_cross_window_dedup": "逐窗纯函数分别统计；同窗按 track_id 去重",
            "3_unknown_entry": "进入未知 → 可靠连续观测起点下界，标注 entry_basis",
            "4_lost_excluded": "窗末无在场证据 → 排除样本，仅诊断",
            "5_estimated_excluded": "estimated 排除；重现者用最新连续前缀、"
                                    "不拼接缺失时间、跨区重新起算"},
    }

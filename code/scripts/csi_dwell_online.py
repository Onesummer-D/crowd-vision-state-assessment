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
3. 未知进入：进入时刻未知者（appearance / 窗首已在区 / 历史截断）从可靠
   连续观测起点计算下界，样本标注 entry_basis；
4. lost：窗末无在场证据者（短时丢失 / 超时失活 / 离场 / 跨区 / 仅区外
   观测）排除出统计样本，仅作诊断登记（diagnostic_class 细分仅诊断用途，
   不改变排除语义）；
5. estimated 排除 / 重新出现：estimated 口径样本不进入可靠统计；丢失后
   重新出现者使用最新连续前缀，不拼接缺失时间，跨区重新起算。

跨窗连续前缀（P0.1）：单轨迹下界消费**截至窗末的全部可靠连续前缀**，
允许回溯 window_start 之前的可靠连续观测；仍禁止使用 window_end 之后
的任何信息。须区分两个角色：
- 当前窗口：只决定窗末在场样本、当前窗口覆盖率与统计身份（样本数
  门控）；覆盖只统计 [window_start, window_end] 帧；
- 可靠连续前缀：只决定该窗末样本的已观测驻留下界。前缀各帧均须满足
  可靠性条件（帧有效、ts_status="ok"、区域归属可靠、相邻时间戳
  严格递增）；跨缺口、跨区、坏时间戳或无效帧即重新起算。
长期驻留者与新进入者在同一窗末的下界因此不同：前者前缀可延伸至窗首之前。
缺少更早历史时（可靠前缀自第 0 帧起）明确标注 history_truncated，真实
进入时刻未知，不假定已知进入时刻。单轨迹单调性仅针对同一连续可靠驻留段。

时间口径（秒）：可靠实际时间戳优先（外部已验证的时间基前提，与 M1
一致）；固定 FPS 换算复用既有冻结合同 video_dt = 1/fps（与
zone_metrics_v1 一致），不新冻结时间误差容差。首轮保守采用
**最后可靠观测时间 − 可靠连续观测起点** 作为观测下界，不增加名义帧时长、
不跨缺口外推、不拼接历史段。窗末观测时刻与帧区间右端区分：
t_end = (window_end + 1) / fps 仅为帧区间右端留痕，**不参与**下界计算。

前缀因果性（P0.2）：本模块只消费 obs_rows 中 frame ≤ window_end 的观测
前缀与帧有效状态；不消费 track_rows 的最终 dwell / exit / dwell_status，
不得仅用 min(end, window_end) 截断完整段并继承其最终质量状态。
历史窗口候选值、样本、资格及原因不得随未来输入变化（纯函数保证）：
- 未来行（frame_id 可识别且 > window_end）整体跳过，**不做其余校验**
  （其非法时间戳、缺列、重复观测或异常帧状态不得改变历史结果）；
- frame_id 不可识别的畸形记录（非非负整数）及空观测行违反输入合同：
  一律显式 ValueError（空行无法安全读取帧号），不宣称可定位其属于未来；
- 观测身份唯一性检查**先于质量过滤**：同一 (track_id, frame_id) 在全部
  区域范围内必须唯一，正常行与 ambiguous/无效帧行的同帧冲突同样显式
  ValueError，禁止覆盖、禁止因过滤而掩盖重复身份；
- 跨界进入证据（相邻帧他区观测）仅消费帧有效、区域归属可靠、
  ts_status="ok" 且时间顺序可信的观测：坏时间戳不得标记 observed_cross；
- 连续可靠观测逐对核对相邻时间戳严格递增，不依赖最终端点差。

质量标志（P0.2/P0.3，按实际 M1 OBSERVATION_HEADER 处理）：
- truncated ∈ {0,1}：目标框越界截断。截断造成位置不可靠，与 M1 停留段
  lower_bound 属不同语义；首轮保守排除/断段（不消费该行），计数留痕
  ignored.truncated_obs_rows。本批不扩展上游位置验证协议；
- ambiguous ∈ {0,1}：区域归属不可靠（多区命中）。该行不作任何区域证据，
  等效断段（窗口末 ambiguous → 无在场证据 → 排除），计数留痕
  ignored.ambiguous_zone_rows。

真实零值与 None 区分：单次可靠观测（仅窗末一帧）给出 0.0 秒的观测
下界（真实值）；样本不足 / 无可靠窗末样本 / 低覆盖 / 绑定缺失时中位数
为 None（当前无法获得可靠停留统计）。**无可靠窗末样本不代表真实物理
空场**：quality_state=no_reliable_sample 仅表示当前窗口无法获得可靠
停留统计，quality_detail 区分无区内可靠前缀观测（疑似空场但不断言
物理空场）、窗末不可用与无可靠轨迹等原因。

输入合同（非法 → ValueError）：
- obs_rows：list，行序严格对齐 zone_metrics_v1.OBSERVATION_HEADER
  （11 列：frame_id, timestamp_s, track_id, zone, fp_x, fp_y,
  ground_x, ground_y, truncated, ambiguous, ts_status）；非空行；
  frame_id 非负整数（可识别未来行的前提下未来行整体跳过）、
  timestamp_s 有限非负（int/float，超大整数须可转为有限 float）、
  track_id 正整数（≥1）、zone 非空字符串、truncated/ambiguous ∈ {0,1}、
  ts_status ∈ {"ok","bad_ts","out_of_order","duplicate"}；
- zone：目标区域名（非空字符串）；
- window_start / window_end：帧号闭区间，0 ≤ start ≤ end；
- fps：正有限数（固定 FPS 时间基合同），且 (window_end+1)/fps 有限；
- frame_valid：**必填关键字参数**（独立缺参哨兵，遗漏不等同全有效）。
  显式 None = 调用方"已验证全部帧有效"的候选断言（当前窗与历史前缀
  同源）；set/frozenset = 有效帧集合，其余帧无效；
  dict = 显式 {frame_id: bool}，未列出的帧 = 未知 = 不消费；
  仅校验消费域内成员（0 ≤ f ≤ window_end），未来帧异常条目不校验、
  不改变历史结果；
- lost_frames / timeout_frames：正整数（在线状态机边界，仅用于
  no_window_end_presence 的 diagnostic_class 原因细分诊断，不改变
  保守排除语义）；
- min_samples / coverage_min：显式注入候选参数（与统一窗口配置同源，
  不降低既有门槛）；session_id / roi_version 为绑定信息，均须非空
  有效字符串，缺失时 binding_missing、不输出候选中位数。

输出（P0.3，全部 JSON 可序列化，无 NaN/Inf）：
- 统计值**保留未舍入原始值**，小数位数控制留给展示层：正时长不会
  因展示精度变成真实零值，也不会因舍入增大保守下界；偶数中位数
  采用稳定计算（lo + (hi-lo)/2，避免大数相加溢出），不对不可信极值
  静默拒绝或产生 inf；
- median_lower_bound_s：可靠在线停留下界中位数（秒；不可评估为 None）；
  覆盖门控使用未舍入比例；
- n_persons：同窗去重样本数；
- samples：各样本 {track_id, lower_bound_s, entry_basis,
  true_entry_known, run_start_frame, n_history_frames, ...}；
- excluded：排除/诊断登记（含 reason、diagnostic_class 与细节）；
- quality_state：ok / no_reliable_sample / insufficient_samples /
  low_coverage / binding_missing（可多值，取最保守主状态）；
  quality_detail 附 no_in_zone_prefix / no_reliable_window_end_presence
  等原因区分（不宣称真实物理空场）；
- coverage：窗口帧有效覆盖 {valid_frames, window_frames, ratio}
  （未舍入原始比例）；
- bindings：区域、会话、窗口（帧区间与帧区间右端）、时间基、ROI 版本；
- config_snapshot：候选配置快照（fps、lost/timeout、min_samples、
  coverage_min、配置版本）；
- ignored：不消费行计数（ambiguous_zone_rows / truncated_obs_rows）；
- candidate_only：True；formal_scoring_permitted：False（评分资格声明）。

用法（仓库根目录）：
    python code/tests/test_csi_dwell_online.py
"""
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm              # noqa: E402  只读对接 OBSERVATION_HEADER

OBSERVATION_HEADER = zm.OBSERVATION_HEADER
_TS_STATUSES = ("ok", "bad_ts", "out_of_order", "duplicate")
CONFIG_VERSION = "csi-dwell-online-v0.3"
# 帧区间右端与观测时刻的区分留痕（不参与下界计算）
WINDOW_END_EXCLUSIVE = True               # t_end = (window_end + 1) / fps
# frame_valid 独立缺参哨兵：遗漏参数不得自动等同"全部帧有效"
_FRAME_VALID_UNSET = object()

ENTRY_BASES = ("window_start",            # 可靠连续观测起点=窗首（进入未知/前窗已进入）
               "appearance",              # 首次出现于区域（进入时刻未知）
               "reappearance_latest_prefix",  # 丢失后重现：仅最新连续前缀，不拼接
               "observed_cross",          # 相邻帧自他区跨界进入（前缀观测证据）
               "history_truncated")       # 可靠前缀自第 0 帧起：记录起点截断，进入未知


# ---------------------------------------------------------------- 输入合同
def _safe_frame_id(v):
    """阶段一：仅安全识别帧号。不可识别 → 输入合同违约（无法定位其
    属于未来，不得静默跳过）。"""
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise ValueError(f"frame_id 须为非负整数，实际 {v!r}；帧号不可识别的"
                         "畸形记录违反输入合同，无法定位其属于未来")
    return v


def _strict_positive_int(name, v):
    if isinstance(v, bool) or not isinstance(v, int) or v < 1:
        raise ValueError(f"{name} 须为正整数，实际 {v!r}")
    return v


def _strict_flag(name, v):
    """truncated/ambiguous 质量标志：须为 0/1（bool 或 int）。"""
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, int) and v in (0, 1):
        return v
    raise ValueError(f"{name} 须为 0/1（OBSERVATION_HEADER 质量标志），"
                     f"实际 {v!r}")


def _finite_number(name, v):
    """int/float → 有限 float；超大整数与非有限值结构化拒绝。"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError(f"{name} 须为有限数，实际 {v!r}")
    try:
        v = float(v)
    except OverflowError:
        raise ValueError(f"{name} 超出浮点表示范围，实际 {v!r}") from None
    if not math.isfinite(v):
        raise ValueError(f"{name} 须为有限数，实际 {v!r}")
    return v


def _validate_obs_row(row):
    """阶段二：消费行（frame ≤ window_end，任意区域）的完整硬校验。

    返回规范化元组 (frame, ts, track_id, zone, truncated, ambiguous,
    ts_status)。行序对齐 OBSERVATION_HEADER；空行在调用处先行拒绝。"""
    if not isinstance(row, (list, tuple)) or len(row) != len(OBSERVATION_HEADER):
        raise ValueError(f"观测行须为 {len(OBSERVATION_HEADER)} 列（列序见 "
                         f"OBSERVATION_HEADER），实际 {row!r}")
    f = _safe_frame_id(row[0])
    ts = _finite_number("timestamp_s", row[1])
    if ts < 0:
        raise ValueError(f"timestamp_s 须为非负数，实际 {row[1]!r}（行 {row!r}）")
    tid = _strict_positive_int("track_id", row[2])
    zone = row[3]
    if not isinstance(zone, str) or not zone.strip():
        raise ValueError(f"zone 须为非空字符串，实际 {zone!r}")
    tr = _strict_flag("truncated", row[8])
    amb = _strict_flag("ambiguous", row[9])
    st = row[10]
    if st not in _TS_STATUSES:
        raise ValueError(f"ts_status 非法：{st!r}（须 ∈ {_TS_STATUSES}）")
    return (f, ts, tid, zone, tr, amb, st)


def _validate_frame_valid(frame_valid, window_end):
    """帧有效状态（P0.3.1：未知帧不得默认视为有效；frame_valid 必填）。

    返回 (is_valid, count_valid)：
    - None：显式"已验证全部帧有效"候选断言（当前窗与历史前缀同源）；
    - set/frozenset：有效帧集合，其余帧无效；
    - dict：显式 {frame_id: bool}；未列出的帧 = 未知 = 不消费。
    仅校验消费域内成员（0 ≤ f ≤ window_end），未来帧的异常状态
    不得改变历史结果。"""
    if frame_valid is None:
        return (lambda f: True), lambda s, e: e - s + 1
    if isinstance(frame_valid, (set, frozenset)):
        valid = set()
        for f in frame_valid:
            if isinstance(f, bool) or not isinstance(f, int) or f < 0:
                raise ValueError(f"frame_valid 集合成员须为非负整数，实际 {f!r}")
            if f <= window_end:
                valid.add(f)
        return (lambda f: f in valid), \
               lambda s, e: sum(1 for f in valid if s <= f <= e)
    if isinstance(frame_valid, dict):
        state = {}
        for k, v in frame_valid.items():
            if isinstance(k, bool) or not isinstance(k, int) or k < 0:
                raise ValueError(f"frame_valid 键须为非负整数，实际 {k!r}")
            if k <= window_end:
                if not isinstance(v, bool):
                    raise ValueError(f"frame_valid[{k}] 须为布尔，实际 {v!r}")
                state[k] = v
        return (lambda f: state.get(f, False)), \
               lambda s, e: sum(1 for k, v in state.items() if v and s <= k <= e)
    raise ValueError(f"frame_valid 须为 None/集合/字典，实际 {type(frame_valid).__name__}")


def _median_stable(values):
    """中位数稳定计算：偶数样本用 lo + (hi-lo)/2，避免大数相加溢出
    （如 [1e308, 1e308] 直均值得 inf）；奇数取中位元素。输入须非空。"""
    s = sorted(values)
    n = len(s)
    m = n // 2
    if n % 2:
        return s[m]
    return s[m - 1] + (s[m] - s[m - 1]) / 2.0


# ---------------------------------------------------------------- 在线统计
def _track_candidates(obs_in, zone, window_start, window_end,
                      prev_zone_at, later_elsewhere,
                      lost_frames, timeout_frames):
    """逐轨迹：截至窗末的目标区可靠前缀的结构、下界与诊断。

    obs_in：该轨迹在目标区的前缀观测（frame ≤ window_end，帧有效、
    区域归属可靠、未截断、已按帧升序、同帧唯一）；其中非 ok 时间戳行
    仅用于窗末在场诊断（window_end_ts_not_reliable），连续前缀逐对
    校验只消费 ok 行。prev_zone_at(f) 返回
    相邻前一帧（f-1）该轨迹的可靠观测区域（任意区，含区外；仅消费
    ts_status="ok" 且帧有效的观测），用于跨界进入判定；later_elsewhere(lf)
    返回该轨迹在 (lf, window_end] 内是否有他区可靠观测（跨区/离场诊断用）。
    返回 (sample_dict, excluded_dict)，其一为 None。"""
    tid = obs_in[-1][2]
    last_f, last_ts, last_st = obs_in[-1][0], obs_in[-1][1], obs_in[-1][6]
    if last_f != window_end:
        lost = window_end - last_f
        if later_elsewhere(last_f):
            cls = "crossed_or_outside"
        elif lost <= lost_frames:
            cls = "short_lost"
        elif lost <= timeout_frames:
            cls = "timeout"
        else:
            cls = "inactive"
        detail = {"last_in_zone_frame": last_f,
                  "lost_frames": lost,
                  "diagnostic_class": cls,
                  "note": "诊断细分仅说明原因，不改变排除语义（统一 "
                          "no_window_end_presence）"}
        return None, {"track_id": tid, "reason": "no_window_end_presence",
                      "detail": detail}
    if last_st != "ok":
        return None, {"track_id": tid,
                      "reason": "window_end_ts_not_reliable",
                      "detail": {"ts_status": last_st,
                                 "window_end_frame": window_end}}
    # 可靠连续前缀：自窗末向回，帧连续（差 1）、ts_status="ok"、
    # 相邻时间戳严格递增（逐对核对，不依赖最终端点差）
    run = [obs_in[-1]]
    i = len(obs_in) - 2
    while i >= 0:
        cur, nxt = obs_in[i], run[-1]
        if nxt[0] - cur[0] != 1 or cur[6] != "ok" or not cur[1] < nxt[1]:
            break               # 缺口/跨区（列表只含本区行）/质量或时间断点
        run.append(cur)
        i -= 1
    run.reverse()               # 按帧升序
    run_start_f, run_start_ts = run[0][0], run[0][1]
    # 进入起点类型（五条验收条件 2/3/5；P0.1 历史前缀与截断标注）
    earlier_in_zone = obs_in[0][0] < run_start_f   # 更早本区观测（有断点才未并入）
    prev_zone = prev_zone_at(run_start_f)
    if prev_zone is not None and prev_zone != zone:
        # 相邻帧他区/区外 → 跨界进入：前缀观测证据，跨区重新起算
        entry_basis = "observed_cross"
    elif earlier_in_zone:
        # 同区更早观测但存在缺口/质量断点 → 丢失后重现：仅最新连续前缀
        entry_basis = "reappearance_latest_prefix"
    elif run_start_f == window_start:
        entry_basis = "window_start"
    elif run_start_f == 0:
        # 可靠前缀自第 0 帧起：记录起点截断，真实进入时刻未知
        entry_basis = "history_truncated"
    else:
        entry_basis = "appearance"
    lower = last_ts - run_start_ts     # 未舍入原始值；展示精度归展示层
    if lower < 0:     # 相邻严格递增已保证；防御性拒绝而非钳制
        raise ValueError(f"轨迹 {tid}: 观测时间戳回退（{run_start_ts} → {last_ts}）")
    sample = {"track_id": tid,
              "lower_bound_s": lower,
              "entry_basis": entry_basis,
              "true_entry_known": False,   # 下界只基于已观测连续前缀
              "run_start_frame": run_start_f,
              "window_start_frame": window_start,
              "window_end_frame": window_end,
              "n_history_frames": sum(1 for o in run if o[0] < window_start),
              "run_start_ts": run_start_ts,
              "window_end_obs_ts": last_ts,
              "n_run_frames": len(run),
              "monotonic_note": "同一连续可靠驻留段内，单轨迹下界随窗末"
                                "推进单调不减；群体中位数不要求单调"}
    return sample, None


def dwell_online_stats(obs_rows, zone, window_start, window_end, fps, *,
                       frame_valid=_FRAME_VALID_UNSET, lost_frames=5,
                       timeout_frames=10, min_samples=5, coverage_min=0.8,
                       session_id=None, roi_version=None):
    """单窗口可靠在线停留下界候选统计（纯函数，无未来数据泄漏）。

    参数与输入合同见模块 docstring（非法输入一律 ValueError）；
    frame_valid 为必填关键字参数。返回字典见模块 docstring"输出"；
    candidate_only 恒 True，formal_scoring_permitted 恒 False。"""
    if not isinstance(zone, str) or not zone.strip():
        raise ValueError(f"zone 须为非空字符串，实际 {zone!r}")
    window_start = _safe_frame_id(window_start)
    window_end = _safe_frame_id(window_end)
    if window_start > window_end:
        raise ValueError(f"窗口非法：start={window_start} > end={window_end}")
    fps = _finite_number("fps", fps)
    if fps <= 0:
        raise ValueError(f"fps 须为正有限数，实际 {fps!r}")
    try:
        t_end = (window_end + 1) / fps
    except OverflowError:
        raise ValueError(f"窗口端点超出浮点表示范围（window_end={window_end!r}, "
                         f"fps={fps!r}），违反数值闭包") from None
    if not math.isfinite(t_end):
        raise ValueError(f"fps 过小：帧区间右端 (window_end+1)/fps 非有限"
                         f"（fps={fps!r}），违反数值闭包")
    lost_frames = _strict_positive_int("lost_frames", lost_frames)
    timeout_frames = _strict_positive_int("timeout_frames", timeout_frames)
    min_samples = _strict_positive_int("min_samples", min_samples)
    coverage_min = _finite_number("coverage_min", coverage_min)
    if not (0.0 < coverage_min <= 1.0):
        raise ValueError(f"coverage_min 须在 (0,1]，实际 {coverage_min!r}")
    if frame_valid is _FRAME_VALID_UNSET:
        raise ValueError("frame_valid 为必填关键字参数：请显式传入 None"
                         "（调用方已验证全部帧有效的候选断言）、有效帧集合"
                         "或显式帧状态字典；遗漏参数不等同全有效")
    is_valid, count_valid = _validate_frame_valid(frame_valid, window_end)
    if session_id is not None and not isinstance(session_id, str):
        raise ValueError(f"session_id 须为字符串或 None，实际 {session_id!r}")
    if roi_version is not None and not isinstance(roi_version, str):
        raise ValueError(f"roi_version 须为字符串或 None，实际 {roi_version!r}")
    binding_ok = bool(session_id and session_id.strip()) \
        and bool(roi_version and roi_version.strip())
    if obs_rows is None or not isinstance(obs_rows, list):
        raise ValueError("obs_rows 须为观测行列表（list）")

    # ---- 观测索引：两阶段校验，仅消费 frame ≤ window_end 的可靠前缀 ----
    # 第一遍：安全识别帧号 → 未来行整体跳过；消费行完整校验后**先于质量
    # 过滤**登记 (track_id, frame_id) 唯一性（ambiguous/无效帧冲突不掩盖）。
    prefix = {}                    # (tid, f) -> 规范化观测
    for row in obs_rows:
        if not isinstance(row, (list, tuple)) or len(row) == 0:
            raise ValueError(f"观测行须为非空 list/tuple（{len(OBSERVATION_HEADER)}"
                             f" 列，列序见 OBSERVATION_HEADER），实际 {row!r}")
        # 阶段一：仅安全识别帧号；帧号不可识别 → 合同违约（显式拒绝）
        f = _safe_frame_id(row[0])
        if f > window_end:
            continue               # 未来行整体跳过：不做其余校验（前缀因果性）
        # 阶段二：消费前缀行完整校验（任意区域，含历史帧）
        o = _validate_obs_row(row)
        key = (o[2], o[0])
        if key in prefix:
            raise ValueError(f"观测身份不唯一：轨迹 {o[2]} 帧 {o[0]} 存在多条"
                             "观测（同一 (track_id, frame_id) 在全部区域范围内"
                             "必须唯一，禁止跨区冲突覆盖或因质量过滤而掩盖"
                             "重复身份）")
        prefix[key] = o

    # 第二遍：质量过滤与索引。by_track：目标区前缀观测（含非 ok 时间戳行，
    # 仅供窗末在场诊断；可靠连续段内部仍逐对校验 ok）；zone_at_frame：任意
    # 区**可靠**观测（帧有效、区域归属可靠、ts_status="ok"；跨界证据与
    # 离场诊断用，坏时间戳不得标记 observed_cross）；in_window_any：当前窗
    # 内有观测的轨迹（not_in_zone 诊断用）。
    by_track = {}
    zone_at_frame = {}
    in_window_any = set()
    n_ambiguous = 0
    n_truncated = 0
    for (tid, f), o in sorted(prefix.items()):
        _f, ts, _tid, z, tr, amb, st = o
        if amb:
            n_ambiguous += 1       # 区域归属不可靠：不作任何区域证据（等效断段）
            continue
        if tr:
            n_truncated += 1       # 截断位置不可靠：保守排除/断段（首轮不
            continue               # 扩展上游位置验证协议）
        if not is_valid(f):
            continue               # 无效/未知帧观测不消费（当前窗与历史前缀同源）
        if f >= window_start:
            in_window_any.add(tid)
        if z == zone:
            # 保留非 ok 时间戳行用于窗末在场诊断（window_end_ts_not_reliable）；
            # 连续前缀仍逐对校验 ts_status="ok"（见 _track_candidates），
            # 坏行不会进入可靠段、不作跨界证据。
            by_track.setdefault(tid, []).append(o)
        if st != "ok":
            continue               # 坏时间戳不作任何跨界/离场证据（含 observed_cross）
        zone_at_frame[(tid, f)] = z

    samples, excluded = [], []
    for tid in sorted(by_track):
        rows = by_track[tid]       # prefix 按 (tid, f) 升序插入 → 已按帧升序

        def _prev(f, _tid=tid):
            return zone_at_frame.get((_tid, f - 1))

        def _later(lf, _tid=tid):
            return any(f > lf and z != zone
                       for (t, f), z in zone_at_frame.items() if t == _tid)

        sample, exc = _track_candidates(rows, zone, window_start, window_end,
                                        _prev, _later, lost_frames, timeout_frames)
        if sample is not None:
            samples.append(sample)
        if exc is not None:
            excluded.append(exc)
    # 当前窗口内仅有区外/他区观测的轨迹 → 诊断登记（不计入候选）
    for tid in sorted(in_window_any - set(by_track)):
        excluded.append({"track_id": tid, "reason": "not_in_zone",
                         "detail": {"zone": zone}})

    # ---- 聚合与质量门控（真实零值与 None 严格区分）----------------------
    n_persons = len(samples)
    window_frames_n = window_end - window_start + 1
    n_valid = count_valid(window_start, window_end)
    raw_ratio = n_valid / window_frames_n          # 门控与输出均使用未舍入比例
    coverage = {"window_frames": window_frames_n, "valid_frames": n_valid,
                "ratio": raw_ratio}

    states = []
    if not binding_ok:
        states.append("binding_missing")
    if raw_ratio < coverage_min:
        states.append("low_coverage")
    if n_persons == 0:
        states.append("no_reliable_sample")
    elif n_persons < min_samples:
        states.append("insufficient_samples")
    # 主状态取最保守（绑定缺失 > 低覆盖 > 无可靠样本/样本不足 > 正常）；
    # 无可靠窗末样本不代表真实物理空场，仅表示当前无法获得可靠停留统计
    priority = ("binding_missing", "low_coverage", "no_reliable_sample",
                "insufficient_samples")
    quality_state = next((s for s in priority if s in states), "ok")
    computable = quality_state == "ok"
    median = _median_stable(s["lower_bound_s"] for s in samples) \
        if computable and samples else None

    quality_detail = list(states) if states else ["ok"]
    if n_persons == 0:
        # 区分疑似空场（无任何区内可靠前缀观测）与窗末不可用/无可靠轨迹
        quality_detail.append("no_in_zone_prefix" if not by_track
                              else "no_reliable_window_end_presence")
    return {
        "candidate_only": True,
        "formal_scoring_permitted": False,
        "scoring_eligibility": "none（D7 第一批候选原始统计，不得解释为正式"
                               " CSI 评分资格；M3 中 D7 维持 pending）",
        "zone": zone,
        "window": {"frame_start": window_start, "frame_end": window_end,
                   "t_end_exclusive_s": t_end,
                   "note": "t_end_exclusive_s 为帧区间右端未舍入留痕（小数位"
                           "控制归展示层）；下界只使用窗末实际可靠观测时刻"},
        "fps": float(fps),
        "time_base": {"primary": "timestamp_s（可靠实际时间戳优先，外部已验证"
                                  "时间基前提，与 M1 一致）",
                      "fixed_fps_contract": "video_dt = 1/fps（复用既有冻结合同，"
                                            "与 zone_metrics_v1 一致，未新增时间"
                                            "误差容差）",
                      "window_end_exclusive": WINDOW_END_EXCLUSIVE},
        "median_lower_bound_s": median,
        "n_persons": n_persons,
        "samples": samples,
        "excluded": excluded,
        "quality_state": quality_state,
        "quality_detail": quality_detail,
        "coverage": coverage,
        "ignored": {"ambiguous_zone_rows": n_ambiguous,
                    "truncated_obs_rows": n_truncated},
        "bindings": {"zone": zone, "session_id": session_id,
                     "roi_version": roi_version,
                     "binding_ok": binding_ok},
        "config_snapshot": {"config_version": CONFIG_VERSION,
                            "fps": float(fps),
                            "lost_frames": lost_frames,
                            "timeout_frames": timeout_frames,
                            "min_samples": min_samples,
                            "coverage_min": float(coverage_min)},
        "signoff_conditions": {
            "1_window_end_presence": "窗末 ts_status=ok 且帧有效的目标区观测",
            "2_cross_window_dedup": "逐窗纯函数分别统计；同窗按 track_id 去重",
            "3_unknown_entry": "进入未知 → 可靠连续观测起点下界，标注 entry_basis"
                               "（含 history_truncated）",
            "4_lost_excluded": "窗末无在场证据 → 排除样本，仅诊断（diagnostic_class"
                               " 细分仅诊断用途）",
            "5_estimated_excluded": "estimated 排除；重现者用最新连续前缀、"
                                    "不拼接缺失时间、跨区重新起算"},
    }

# -*- coding: utf-8 -*-
"""CSI 候选等级映射与持续确认模块（M6，handoff v3.26 限定授权实施）。

只读消费已验收 M5（csi_aggregate.aggregate_candidate）的实际候选结果与
同一实际 integrate_window 输出**成对**输入（P0.1），不重新实现聚合算法、
不消费独立自报的 gate/资格/分值：

P0.1 同源结果消费与进入映射前复核
  - aggregate_state 必须为 aggregated；final_qualification 最终候选资格
    必须成立（candidate_scoring_eligible 严格 True）；
  - M5 输出与同一 integrate_window 输出成对核验：identity_echo 深一致、
    窗口 index/帧边界一致，且真实门控 raw_gate_state ∈ {computable,
    partial}（禁止消费独立自报或手拼 gate）；
  - csi_base_candidate / csi_adjusted_candidate 为有限 0–100 实数（严格
    拒绝布尔/NaN/Inf/超大整数/越界），adjusted ≥ base（等级映射只使用
    未舍入 adjusted，禁止以 base 替代）；
  - 正式字段保持 csi/level=None、formal_scoring_permitted=False、
    candidate_only=True；其他情况结构化拒绝，不产生当前候选分值与等级。

P0.2 候选等级映射（参数可配置、显式注入、不冻结正式阈值）
  - normal：0 ≤ CSI < caution_min；caution：caution_min ≤ CSI <
    high_min；high：high_min ≤ CSI ≤ 100；等号归入较高等级（本轮候选
    测试约定）；阈值须 0 < caution_min < high_min ≤ 100；
  - 瞬时候选等级 level_candidate 与已确认候选等级 confirmed_level_
    candidate 分列；配置须独立版本化并显式标注 candidate_test_labeled
    严格 True（合成候选测试入口）。

P0.3 持续确认状态机（连续 N 个同级合格窗口，N=3 候选测试基线）
  - 升降级同一规则；候选等级改变时重新计数；新等级尚未确认时
    confirmed_level_candidate=None；最后已知等级独立保留，不冒充当前
    确认等级；第 N 个满足条件的窗口结束观测时刻作为确认时间；同级
    持续有效不反复刷新原确认时间；
  - partial 且 M5 聚合成功的窗口允许参与确认，保留降级标记（degraded
    域不得借 M6 重新参与评分——M6 只读消费，不恢复任何资格）。

P0.4 时序及状态隔离
  - 从实际身份快照绑定 session/zone、固定 FPS 时间基（仅接受
    fixed_fps_offline_contract）、窗口 index/frame_start/frame_end、
    W/S 窗口配置（0 < S ≤ W）、ROI/标定/参考版本与内容摘要、M5/M6
    参数与规则版本、机制 2 配置及预期有效域门槛、输入指纹；
  - 同版本不同配置内容不得继承确认计数（作用域指纹整体一致才续计）；
    固定离线批次输入指纹变化显式拒绝消费（视为新作用域，不静默续计）；
  - 连续窗口按 index+1、起止帧各步进 S 判定；允许 S<W 重叠窗口；确认
    时间 = 实际末帧/FPS（视频相对时间），禁止使用 generated_at/系统墙
    钟，禁止将 N×W 解释为连续确认时长；
  - 重复同一身份且内容一致的窗口幂等重放（不重复计数/刷新确认时间）；
    同窗内容冲突显式拒绝并保守打断；旧窗口/乱序结果不覆盖当前状态、
    不补计数；跳窗先打断，合法新窗从 1 重新累计。

P0.5 打断及恢复
  - 缺失/无效/超时/关键域缺失/系统故障/M5 不可聚合均打断连续证据：
    当前候选 CSI 与等级为 null、确认计数清零、历史等级及原确认时间
    单独保留并标注 expired=true；恢复有效后从 1 重新累计，不回溯历史
    窗口；
  - 明确缺失/超时事件由受信任调用方经 report_event 显式提供观测时钟
    （视频相对秒），过期事件（观测时刻早于已消费窗口末帧）拒绝倒写
    状态；本轮只做显式状态确定性转换，不实现后台计时器/数据库/服务；
  - 冻结恢复策略、滞回及非对称升降级留待独立候选实验：本轮默认关闭，
    配置中携带相关键即显式 ValueError（拒绝未授权启用）。

P0.6 三机制边界
  - 机制 1 最高优先级：不可评估时禁止当前分值与普通等级；机制 2：M6
    只消费 M5 已计算的 adjusted，不重新应用下限；机制 3：独立于普通等
    级映射及持续确认——既有证据只读深拷贝透传，不因等待 N-out-of-N
    丢弃、不重新计算机制 3、不生成新管理提示；#31 C2 拼接矛盾场景仅
    为拒绝路径调试留痕，不得提升为可信同源提示；全局质量不达标（打断/
    拒绝）时输出不得携带可信提示证据。

输出边界：候选综合分值、瞬时候选等级、当前已确认候选等级、确认状态/
时间/计数器、最后已知等级与过期标记、当前窗口及配置快照、降级状态、
拒绝原因、候选规则版本、建议人工确认说明；所有入口 csi=None、
level=None、formal_scoring_permitted=False、candidate_only=True；不输出
正式等级、正式评分或人流管理建议。
"""
import copy
import json
import math

from csi_window_integration import FIXED_FPS_TIME_BASE

# ---- 等级规则模块版本（留痕，随实现变更升级）----------------------------
LEVEL_RULE_MODULE_VERSION = "csi-level-v1"

# 候选测试基线（未冻结正式参数）
DEFAULT_CAUTION_MIN = 40.0
DEFAULT_HIGH_MIN = 70.0
DEFAULT_CONFIRM_WINDOWS = 3

# 身份绑定必需键（与 #28 集成同源口径一致）
_IDENTITY_KEYS = ("session_id", "zone_id", "window", "fps", "time_base",
                  "roi_version", "calibration_version",
                  "input_fingerprints", "window_config",
                  "reference_config_version", "reference_config_digest")

_SCORABLE_STATES = ("computable", "partial")

# 显式打断事件类型（受信任调用方 report_event 显式注入）
_EVENT_TYPES = ("missing", "invalid", "timeout", "critical_missing",
                "system_fault", "m5_not_aggregated")

# 本轮默认关闭、拒绝未授权启用的实验性配置键（独立候选实验，另行授权）
_EXPERIMENTAL_KEYS = ("freeze_recovery", "hysteresis",
                      "asymmetric_escalation")


def _strict_num(name, v, lo=None, hi=None):
    """严格实数：拒绝布尔、非数值、NaN/Inf、不可表示超大整数与越界。"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError(f"{name}={v!r} 非法（须为实数，拒绝布尔/非数值）")
    try:
        f = float(v)
    except OverflowError:
        raise ValueError(f"{name}={v!r} 超出浮点表示范围，结构化拒绝")
    if not math.isfinite(f):
        raise ValueError(f"{name}={v!r} 非有限值（拒绝 NaN/Inf）")
    if lo is not None and f < lo:
        raise ValueError(f"{name}={v!r} 越界（须 ≥ {lo}）")
    if hi is not None and f > hi:
        raise ValueError(f"{name}={v!r} 越界（须 ≤ {hi}）")
    return f


def _strict_positive_int(name, v, floor=1):
    """合法正整数：拒绝布尔、非整数、NaN/inf 与 <floor（不静默截断）。"""
    if isinstance(v, bool):
        raise ValueError(f"{name}={v!r} 非法（须为正整数，拒绝布尔）")
    if isinstance(v, int):
        n = v
    elif isinstance(v, float):
        if not (math.isfinite(v) and v.is_integer()):
            raise ValueError(f"{name}={v!r} 非法（须为正整数，拒绝截断）")
        n = int(v)
    else:
        raise ValueError(f"{name}={v!r} 非法（须为正整数）")
    if n < floor:
        raise ValueError(f"{name}={v!r} 非法（须 ≥ {floor}）")
    return n


def _canonical(obj):
    """作用域/内容指纹的规范序列化（sort_keys，便于跨进程一致）。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def validate_level_config(level_config):
    """P0.2 版本化候选等级配置校验（显式注入，非法一律 ValueError）。

    结构：{"config_version": 非空串, "candidate_test_labeled": 严格 True,
           "caution_min": 40, "high_min": 70, "confirm_windows": 3}
    阈值须 0 < caution_min < high_min ≤ 100（有限实数，拒绝布尔）；
    confirm_windows 为连续同级合格窗口数 N（正整数）；携带冻结恢复/
    滞回/非对称升降级等实验键即拒绝（本轮默认关闭，未授权启用禁止）。
    """
    if not isinstance(level_config, dict):
        raise ValueError("level_config 须为字典（显式注入版本化候选配置）")
    version = level_config.get("config_version")
    if not isinstance(version, str) or not version.strip():
        raise ValueError("level_config.config_version 必须为非空字符串"
                         "（独立版本化留痕）")
    if level_config.get("candidate_test_labeled") is not True:
        raise ValueError("等级候选配置仅在 candidate_test_labeled 严格 "
                         "True 的明确标注合成候选测试入口可注入（默认"
                         "拒绝，不冻结正式阈值）")
    for k in _EXPERIMENTAL_KEYS:
        if k in level_config:
            raise ValueError(f"level_config 含未授权实验键 {k!r}（冻结恢"
                             "复策略/滞回/非对称升降级本轮默认关闭，留"
                             "待独立候选实验，禁止未授权启用）")
    caution_min = _strict_num("level_config.caution_min",
                              level_config.get("caution_min",
                                               DEFAULT_CAUTION_MIN),
                              0.0, 100.0)
    high_min = _strict_num("level_config.high_min",
                           level_config.get("high_min", DEFAULT_HIGH_MIN),
                           0.0, 100.0)
    if not caution_min < high_min:
        raise ValueError(f"阈值须 0 < caution_min < high_min ≤ 100，实际 "
                         f"{caution_min}/{high_min}")
    n = _strict_positive_int("level_config.confirm_windows",
                             level_config.get("confirm_windows",
                                              DEFAULT_CONFIRM_WINDOWS))
    return {"config_version": version.strip(),
            "candidate_test_labeled": True,
            "caution_min": caution_min, "high_min": high_min,
            "confirm_windows": n}


def map_level(adjusted, level_config):
    """P0.2 瞬时候选等级映射：使用未舍入 adjusted（禁止 base 替代）。

    normal：0 ≤ x < caution_min；caution：caution_min ≤ x < high_min；
    high：high_min ≤ x ≤ 100；等号归入较高等级（本轮候选测试约定）。
    """
    cfg = validate_level_config(level_config)
    x = _strict_num("csi_adjusted_candidate", adjusted, 0.0, 100.0)
    if x < cfg["caution_min"]:
        return "normal"
    if x < cfg["high_min"]:
        return "caution"
    return "high"


class LevelTracker:
    """M6 候选等级持续确认跟踪器（同作用域单实例；不同 session/zone/
    配置作用域须各自实例化，不得共享计数）。

    状态全部内存驻留、显式确定性转换（无后台计时器/数据库/服务）；
    所有输出深拷贝隔离，调用方修改返回值或上游输入不会倒写跟踪器。
    """

    def __init__(self, level_config):
        self._cfg = validate_level_config(level_config)
        self._scope = None          # 作用域指纹（首窗建立）
        self._last_index = None     # 时序游标
        self._last_frame_start = None
        self._last_frame_end = None
        self._last_content_key = None
        self._last_window_end_s = None
        self._last_eval = None      # 最近一次 evaluated 的 (csi,level,degraded)
        self._counter = 0
        self._pending_level = None
        self._confirmed_level = None
        self._confirmed_at_s = None
        self._last_known = None

    # ---- 内部：打断 ------------------------------------------------------
    def _break_locked(self, at_s):
        """P0.5 打断：计数清零、当前等级清空、历史等级过期保留。"""
        if self._confirmed_level is not None:
            self._last_known = {
                "level": self._confirmed_level,
                "confirmed_at_s": self._confirmed_at_s,
                "expired": True}
        self._counter = 0
        self._pending_level = None
        self._confirmed_level = None
        self._confirmed_at_s = None
        self._last_eval = None
        if at_s is not None:
            self._last_window_end_s = max(self._last_window_end_s or 0.0,
                                          at_s)

    # ---- 内部：P0.1 同源核验 ----------------------------------------------
    def _extract(self, integration_out, m5_result):
        """返回 (ok, reasons, info)。"""
        reasons = []
        if not isinstance(m5_result, dict):
            return False, ["m5_result_invalid: M5 结果须为字典（实际 "
                           "aggregate_candidate 输出）"], {}
        m5 = m5_result
        if m5.get("aggregate_state") != "aggregated":
            reasons.append(f"m5_not_aggregated: aggregate_state="
                           f"{m5.get('aggregate_state')!r}（M5 不可聚合，"
                           "机制 1 优先，禁止当前分值与等级）")
        if m5.get("candidate_only") is not True:
            reasons.append("candidate_only_contract: M5 candidate_only 须"
                           "为严格 True")
        if m5.get("formal_scoring_permitted") is not False:
            reasons.append("formal_contract: M5 formal_scoring_permitted "
                           "须为严格 False")
        if m5.get("csi") is not None or m5.get("level") is not None:
            reasons.append("formal_output_leak: M5 csi/level 须为 None")
        fq = m5.get("final_qualification")
        if not isinstance(fq, dict) \
                or fq.get("candidate_scoring_eligible") is not True:
            reasons.append("final_qualification_invalid: 最终候选资格不成立"
                           "（candidate_scoring_eligible 须为严格 True）")
        base = adjusted = None
        try:
            base = _strict_num("csi_base_candidate",
                               m5.get("csi_base_candidate"), 0.0, 100.0)
            adjusted = _strict_num("csi_adjusted_candidate",
                                   m5.get("csi_adjusted_candidate"),
                                   0.0, 100.0)
            if adjusted < base:
                reasons.append(f"adjusted_below_base: adjusted={adjusted} "
                               f"< base={base}（结构矛盾，拒绝消费）")
        except ValueError as e:
            reasons.append(f"candidate_score_invalid: {e}")
        # ---- 成对同源核验（与同一 integrate_window 输出）--------------
        if not isinstance(integration_out, dict):
            reasons.append("integration_pair_invalid: 须与同一实际 "
                           "integrate_window 输出成对消费（禁止独立自报"
                           "gate/资格/分值）")
            integration_out = None
        echo = m5.get("identity_echo")
        iecho = integration_out.get("identity_echo") \
            if integration_out else None
        if not isinstance(echo, dict) or not isinstance(iecho, dict):
            reasons.append("identity_echo_invalid: 身份回声缺失/非法")
        elif copy.deepcopy(iecho) != copy.deepcopy(echo):
            reasons.append("identity_pair_mismatch: M5 与集成输出身份回声"
                           "不一致（非同一实际窗口结果，禁止消费）")
        win = m5.get("window")
        iwin = integration_out.get("window") if integration_out else None
        if not isinstance(win, dict) or not isinstance(iwin, dict):
            reasons.append("window_invalid: 窗口快照缺失/非法")
            win = None
        elif copy.deepcopy(iwin) != copy.deepcopy(win):
            reasons.append("window_pair_mismatch: M5 与集成输出窗口不一致"
                           "（错配窗口不得消费）")
        raw_state = integration_out.get("raw_gate_state") \
            if integration_out else None
        if raw_state not in _SCORABLE_STATES:
            reasons.append(f"raw_gate_not_scorable: {raw_state!r}（真实门控"
                           "须 ∈ computable/partial；fault/unavailable "
                           "机制 1 优先，禁止消费自报 gate）")
        ident = echo.get("identity") if isinstance(echo, dict) else None
        if not isinstance(ident, dict):
            reasons.append("identity_invalid: identity_echo.identity 缺失/"
                           "非法")
            ident = None
        else:
            missing = [k for k in _IDENTITY_KEYS if k not in ident]
            if missing:
                reasons.append(f"identity_incomplete: 缺失绑定项 {missing}")
        info = {"base": base, "adjusted": adjusted,
                "raw_state": raw_state, "window": win, "ident": ident,
                "m5": m5}
        return (not reasons), reasons, info

    # ---- 内部：作用域指纹 -------------------------------------------------
    def _scope_of(self, info):
        """P0.4 作用域指纹：任一项变化即不得继承确认计数。"""
        ident = info["ident"]
        m5 = info["m5"]
        m2 = m5.get("mechanism2") \
            if isinstance(m5.get("mechanism2"), dict) else {}
        fq = m5.get("final_qualification") or {}
        return {
            "session_id": ident["session_id"],
            "zone_id": ident["zone_id"],
            "time_base": ident["time_base"],
            "fps": ident["fps"],
            "roi_version": ident["roi_version"],
            "calibration_version": ident["calibration_version"],
            "window_config": ident["window_config"],
            "reference_config_version": ident["reference_config_version"],
            "reference_config_digest": ident["reference_config_digest"],
            "input_fingerprints": ident["input_fingerprints"],
            "integration_version": m5.get("integration_version"),
            "aggregation_rule_version": m5.get("aggregation_rule_version"),
            "rules_config_version": m5.get("rules_config_version"),
            "mechanism2_enabled": bool(m2.get("enabled")),
            "mechanism2_config_version": m2.get("config_version"),
            "expected_min_valid_domains": fq.get("min_valid_domains"),
            "level_config_version": self._cfg["config_version"],
            "level_thresholds": (self._cfg["caution_min"],
                                 self._cfg["high_min"]),
            "confirm_windows": self._cfg["confirm_windows"],
        }

    # ---- 内部：窗口时序严格校验 ------------------------------------------
    @staticmethod
    def _frame_math(ident, win):
        """0<S≤W、span==W、index*S==frame_start；fps 有限正数；时间基
        必须为 fixed_fps_offline_contract。返回 (ok, reasons, W, S, fps)。"""
        reasons = []
        wc = ident.get("window_config")
        W = S = fps = None
        if not isinstance(wc, dict):
            return False, ["window_config_invalid: 身份缺窗口配置"], \
                None, None, None
        try:
            W = _strict_positive_int("window_config.window_frames",
                                     wc.get("window_frames"))
            S = _strict_positive_int("window_config.step_frames",
                                     wc.get("step_frames"))
        except ValueError as e:
            reasons.append(str(e))
        if W is not None and S is not None and S > W:
            reasons.append(f"step_exceeds_window: S={S} > W={W}（须 "
                           "0 < S ≤ W，允许 S<W 重叠窗口）")
        try:
            fps = _strict_num("identity.fps", ident.get("fps"), 1e-9)
        except ValueError as e:
            reasons.append(str(e))
            fps = None
        if ident.get("time_base") != FIXED_FPS_TIME_BASE:
            reasons.append(f"time_base_invalid: {ident.get('time_base')!r}"
                           f"（仅接受 {FIXED_FPS_TIME_BASE!r}，禁止其他"
                           "时间基冒充视频相对时间）")
        idx, fs, fe = win.get("index"), win.get("frame_start"), \
            win.get("frame_end")
        for name, v in (("index", idx), ("frame_start", fs),
                        ("frame_end", fe)):
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                reasons.append(f"window_{name}_invalid: {v!r}（须为非负"
                               "整数）")
        if not reasons and fs > fe:
            reasons.append(f"window_span_invalid: [{fs},{fe}] 起止颠倒")
        if not reasons and W is not None and fe - fs + 1 != W:
            reasons.append(f"window_length_mismatch: 帧数 {fe - fs + 1} "
                           f"≠ W={W}")
        if not reasons and S is not None and idx * S != fs:
            reasons.append(f"window_origin_mismatch: index*S={idx * S} "
                           f"≠ frame_start={fs}")
        return (not reasons), reasons, W, S, fps

    def _content_key(self, info):
        """同窗幂等/冲突判定的内容键（分值与参与域证据的规范摘要）。"""
        parts = [{"domain": p.get("domain"), "score": p.get("score")}
                 for p in (info["m5"].get("participants") or [])
                 if isinstance(p, dict)]
        return _canonical({"adjusted": info["adjusted"],
                           "participants": parts,
                           "existing_evidence":
                               info["m5"].get("existing_evidence")})

    # ---- 公开入口 ---------------------------------------------------------
    def consume(self, integration_out, m5_result):
        """消费同一实际窗口的 (integrate_window 输出, M5 聚合结果)。

        时序：首窗建立作用域并计 1；重复同窗同内容幂等重放（不重复计数、
        不刷新确认时间）；同窗冲突/P0.1 核验失败保守打断；旧窗/乱序/
        作用域变化显式拒绝且不改动状态；跳窗先打断，本窗从 1 重新累计。
        返回深拷贝输出字典（JSON allow_nan=False 可序列化）。
        """
        ok, reasons, info = self._extract(integration_out, m5_result)
        ident, win = info.get("ident"), info.get("window")
        if not ok or not isinstance(ident, dict) \
                or not isinstance(win, dict):
            # P0.5：无效/M5 不可聚合/结构缺项均打断连续证据
            at_s = None
            if isinstance(ident, dict) and isinstance(win, dict) \
                    and isinstance(win.get("frame_end"), (int, float)) \
                    and isinstance(ident.get("fps"), (int, float)):
                at_s = win["frame_end"] / ident["fps"]
            self._break_locked(at_s)
            return self._output("interrupted",
                                ["interrupted: " + r for r in reasons],
                                at_s)
        frame_ok, frame_reasons, W, S, fps = self._frame_math(ident, win)
        end_s = win["frame_end"] / fps if fps else None
        if not frame_ok:
            self._break_locked(end_s)
            return self._output("interrupted",
                                ["interrupted: " + r
                                 for r in frame_reasons], end_s)
        content_key = self._content_key(info)
        idx, fs, fe = win["index"], win["frame_start"], win["frame_end"]

        # ---- 作用域一致（同版本不同配置内容不得继承确认计数）----------
        scope = self._scope_of(info)
        if self._scope is None:
            self._scope = scope
        elif _canonical(self._scope) != _canonical(scope):
            return self._output(
                "rejected",
                ["scope_mismatch: 作用域指纹变化（session/zone/时间基/"
                 "窗口配置/ROI/标定/参考版本或内容摘要/输入指纹/规则或"
                 "参数版本/机制 2 配置/预期门槛/等级配置之一变化），不"
                 "得继承确认计数；请按新作用域实例化新跟踪器"],
                end_s)

        # ---- 时序判定 ------------------------------------------------
        gap_break = False
        if self._last_index is not None:
            if idx == self._last_index and fs == self._last_frame_start \
                    and fe == self._last_frame_end:
                if content_key == self._last_content_key:
                    # 幂等重放：返回原评估结果，不重复计数/刷新确认时间
                    csi, lvl, deg = self._last_eval or (None, None, False)
                    return self._output("idempotent_replay", [], end_s,
                                        candidate_csi=csi, level=lvl,
                                        degraded=deg,
                                        evidence=info["m5"]
                                        .get("existing_evidence"))
                # 同窗内容冲突：显式拒绝并保守打断
                self._break_locked(end_s)
                return self._output(
                    "interrupted",
                    ["interrupted: window_content_conflict: 同一身份同"
                     "一窗口帧区间但内容不一致，显式拒绝并保守打断"],
                    end_s)
            if idx < self._last_index or fs < self._last_frame_start:
                # 旧窗口/乱序：不覆盖当前状态、不补计数、不打断
                return self._output(
                    "rejected",
                    [f"out_of_order_window: 窗口 index={idx} 早于已消费"
                     f"窗口 index={self._last_index}（旧窗口/乱序结果不"
                     "得覆盖当前状态或补计数）"],
                    end_s)
            if not (idx == self._last_index + 1
                    and fs == self._last_frame_start + S
                    and fe == self._last_frame_end + S):
                # 跳窗：先打断，本窗从 1 重新累计
                self._break_locked(end_s)
                gap_break = True
        elif idx != 0:
            self._break_locked(end_s)   # 首窗非 0 号：此前状态未知，打断
            gap_break = True

        # ---- P0.2/P0.3 映射与确认 -------------------------------------
        adjusted = info["adjusted"]
        level = map_level(adjusted, self._cfg)
        if self._pending_level == level:
            self._counter += 1
        else:
            # 候选等级改变：重新计数；新等级未确认前 confirmed=None，
            # 原确认等级降级为最后已知等级独立保留（不冒充当前确认）
            if self._confirmed_level is not None:
                self._last_known = {
                    "level": self._confirmed_level,
                    "confirmed_at_s": self._confirmed_at_s,
                    "expired": False}
            self._pending_level = level
            self._counter = 1
            self._confirmed_level = None
            self._confirmed_at_s = None
        if self._counter >= self._cfg["confirm_windows"] \
                and self._confirmed_level != level:
            # 第 N 个同级窗口确认；同级持续有效不反复刷新原确认时间
            self._confirmed_level = level
            self._confirmed_at_s = end_s
            self._last_known = {"level": level, "confirmed_at_s": end_s,
                                "expired": False}
        self._last_index = idx
        self._last_frame_start = fs
        self._last_frame_end = fe
        self._last_content_key = content_key
        self._last_window_end_s = end_s
        degraded = info["raw_state"] == "partial"
        self._last_eval = (adjusted, level, degraded)
        return self._output("evaluated", [], end_s,
                            candidate_csi=adjusted, level=level,
                            degraded=degraded,
                            evidence=info["m5"].get("existing_evidence"),
                            gap_break=gap_break)

    def report_event(self, event_type, observed_at_s, note=None):
        """P0.5 显式打断事件（missing/invalid/timeout/critical_missing/
        system_fault/m5_not_aggregated）。观测时刻由受信任调用方显式提供
        （视频相对秒）；早于已消费窗口末帧的过期事件拒绝倒写状态。"""
        if event_type not in _EVENT_TYPES:
            raise ValueError(f"event_type={event_type!r} 非法（须 ∈ "
                             f"{_EVENT_TYPES}）")
        at_s = _strict_num("observed_at_s", observed_at_s, 0.0)
        if self._last_window_end_s is not None \
                and at_s < self._last_window_end_s:
            return self._output(
                "rejected",
                [f"stale_event: 事件观测时刻 {at_s}s 早于已消费窗口末帧 "
                 f"{self._last_window_end_s}s（过期事件不得倒写状态，不"
                 "根据系统当前时间推断历史回放是否超时）"],
                self._last_window_end_s)
        reason = f"event:{event_type}" + (f"（{note}）" if note else "")
        self._break_locked(at_s)
        self._last_index = None       # 恢复后合法新窗从 1 重新累计
        self._last_frame_start = None
        self._last_frame_end = None
        self._last_content_key = None
        return self._output("interrupted", ["interrupted: " + reason],
                            at_s)

    # ---- 输出 -------------------------------------------------------------
    def _output(self, state, reasons, at_s, candidate_csi=None, level=None,
                degraded=False, evidence=None, gap_break=False):
        confirmed = self._confirmed_level
        evidence_allowed = state in ("evaluated", "idempotent_replay")
        out = {
            "evaluation_state": state,
            "candidate_csi": candidate_csi,
            "level_candidate": level,
            "confirmed_level_candidate": confirmed,
            "confirmation": {
                "state": ("confirmed" if confirmed
                          else ("pending" if self._counter
                                else "not_evaluable")),
                "counter": self._counter,
                "required": self._cfg["confirm_windows"],
                "pending_level": self._pending_level,
                "confirmed_at_s": self._confirmed_at_s,
            },
            "last_known_level": copy.deepcopy(self._last_known),
            "degraded": degraded,
            "interrupted": state == "interrupted",
            "gap_break": gap_break,
            "window_end_s": at_s,
            "scope_identity": copy.deepcopy(self._scope),
            "config_snapshot": {
                "level_rule_module_version": LEVEL_RULE_MODULE_VERSION,
                "level_config_version": self._cfg["config_version"],
                "candidate_test_labeled": True,
                "caution_min": self._cfg["caution_min"],
                "high_min": self._cfg["high_min"],
                "confirm_windows": self._cfg["confirm_windows"],
                "equality": "等号归入较高等级（本轮候选测试约定）",
                "freeze_recovery_enabled": False,
                "freeze_recovery_note": "冻结恢复策略/滞回/非对称升降级留"
                                        "待独立候选实验，本轮默认关闭，禁"
                                        "止未授权启用",
            },
            "rejection_reasons": list(reasons),
            # P0.6：既有机制证据只读深拷贝透传（机制 3 独立于等级映射，
            # 不重新计算、不生成新管理提示；全局质量不达标时为空）
            "existing_evidence": copy.deepcopy(evidence)
            if evidence_allowed and evidence is not None else None,
            "evidence_note": ("既有机制证据只读透传（不因等待 N-out-of-N"
                              "丢弃；机制 3 不据候选综合分值生成新管理提"
                              "示）" if evidence_allowed else
                              "全局质量不达标/状态非 evaluated：不产生可"
                              "信提示（#31 C2 拼接矛盾场景仅为拒绝路径"
                              "调试留痕，不得提升为可信同源提示）"),
            "human_review_recommended": confirmed is not None,
            "human_review_note": "候选等级仅供辅助评估，任何已确认候选等"
                                 "级须建议人工确认后方可采信；本轮不输出"
                                 "正式等级/正式评分/人流管理建议",
            "candidate_only": True,
            "formal_scoring_permitted": False,
            "csi": None,
            "level": None,
        }
        try:
            json.dumps(out, allow_nan=False)
        except (ValueError, TypeError) as e:
            out["evaluation_state"] = "not_evaluable"
            out["candidate_csi"] = None
            out["level_candidate"] = None
            out["confirmed_level_candidate"] = None
            out["existing_evidence"] = None
            out["rejection_reasons"] = [
                f"output_not_serializable: M6 输出含非法内容（{e}），结"
                "构化拒绝，不转发污染内容"]
        return copy.deepcopy(out)

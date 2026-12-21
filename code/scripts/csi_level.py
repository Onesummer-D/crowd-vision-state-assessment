# -*- coding: utf-8 -*-
"""CSI 候选等级映射与持续确认模块（M6 首轮限定整改 A/B/C，handoff v3.27）。

只读消费已验收 M5（csi_aggregate.aggregate_candidate）的实际候选结果与
同一实际 integrate_window 输出**成对**输入（P0.1），不重新实现聚合算法、
不消费独立自报的 gate/资格/分值：

P0.1 同源结果消费、进入映射前复核与实质对账（限定 B1/最小 B）
  - 公开实际消费入口为薄包装 consume_integration：从同一实际
    integrate_window 输出以调用方可信显式配置调用已验收 M5
    aggregate_candidate 后成对消费；
  - 成对入口 consume 保留，但同样须以**调用方可信显式配置**（
    mech2_floors / expected_min_valid_domains 显式注入；默认机制 2
    关闭、预期最少有效域门槛沿用已验收候选口径），禁止从待核验 M5
    自报配置反向授权——调用已验收 M5 对同一集成输出重算并实质对账：
    aggregate_state、csi_base_candidate / csi_adjusted_candidate、
    participants（参与域及快照）、denominator、weights_snapshot、
    critical、final_qualification、existing_evidence、reference_config
    快照、integration/aggregation/rules 规则版本、identity_echo、
    window 及 mechanism2 两态（含关闭态）逐一深比对——替换 adjusted 为
    另一范围内合法值、集成最终资格改为 false 而 M5 结果不变、实际 gating
    状态变化而顶层身份未变、伪造有限合法 JSON 的 existing_evidence/
    density_hint、篡改参与域或快照、篡改规则版本或机制 2 关闭态、无可信
    显式配置却经自报机制 2 配置启用下限等单条件反例均在对账下结构化拒绝
    （禁止重写 M5 聚合算法；手拼状态机夹具仅用于内部纯状态转换测试，
    不作为公开实际消费入口）；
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
    测试约定）；阈值须 0 < caution_min < high_min ≤ 100（caution_min=0
    显式拒绝，限定 C1）；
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

P0.4 时序及状态隔离（限定 A1/A2/最小 A：时间水位与确认计数分离）
  - 保留独立、单调的已消费时间水位（已消费窗口末帧视频相对秒，只增
    不减，迟到输入不得使其倒退）及已消费窗口身份；确认计数清零与时间
    游标/水位清零严格分离——report_event 打断只清确认计数与当前评估，
    不清时间水位与窗口身份；
  - consume 以 _last_window_end_s 实际拒绝落在打断水位以内的未消费
    窗口（含首窗前显式打断事件建立的水位）：结束时刻 < 水位一律拒绝；
    结束时刻 == 水位且已打断一律拒绝（同窗为打断后重放、不同窗为等号
    边界冒认）；已发生不可聚合打断的窗口不得随后作为正常窗口复活；
    等号边界语义明确——仅未打断且同窗同内容允许幂等重放；
  - 打断后历史窗口不得复活：水位之内（含同窗）的任何重放一律显式拒绝
    （同窗身份且未打断时内容一致才幂等重放；打断后同窗重放同样拒绝，
    不重新计数、不恢复旧证据）；新合法窗口（水位之后、时序连续或跳窗
    先打断）到达后从 1 累计；
  - 同一身份同窗内容冲突显式拒绝并保守打断；同一时间边界语义明确：
    末帧 == 水位且身份一致未打断 → 幂等重放；末帧 == 水位但已打断 →
    拒绝；末帧 == 水位但身份不一致 → 拒绝（watermark_collision）；
  - 从实际身份快照绑定 session/zone、固定 FPS 时间基（仅接受
    fixed_fps_offline_contract）、窗口 index/frame_start/frame_end、
    W/S 窗口配置（0 < S ≤ W）、ROI/标定/参考版本与内容摘要、M5/M6
    参数与规则版本、机制 2 完整静态配置（触发线与下限，深拷贝存储，
    排除每窗触发结果）、输入指纹；
  - 同版本不同配置内容不得继承确认计数（作用域指纹整体一致才续计，
    同版本不同候选线下显式拒绝，限定 B2）；固定离线批次输入指纹变化
    显式拒绝消费（视为新作用域，不静默续计）；
  - 连续窗口按 index+1、起止帧各步进 S 判定；允许 S<W 重叠窗口；确认
    时间 = 实际末帧/FPS（视频相对时间），禁止使用 generated_at/系统墙
    钟，禁止将 N×W 解释为连续确认时长。

P0.5 打断及恢复（限定 A2：无效输入处理顺序）
  - consume 先核验可识别的作用域与合法时间身份（帧号/索引非负整数、
    作用域指纹、水位/乱序定位），再决定是否打断：外区、旧窗及乱序的
    无效结果一律显式拒绝，不得改变当前区域已建立的状态、不得更新可信
    时间水位；不可识别或污染身份同样显式拒绝；
  - 仅当输入定位为当前作用域的当前/后续窗口时，缺失/无效/超时/关键域
    缺失/系统故障/M5 不可聚合/对账不一致/同窗冲突/跳窗方保守打断：当前
    候选 CSI 与等级为 null、确认计数清零、历史等级及原确认时间单独保
    留并标注 expired=true（含候选等级改变后已保留的 last_known，限定
    A3）；恢复有效后从 1 重新累计，不回溯历史窗口；
  - 明确缺失/超时事件由受信任调用方经 report_event 显式提供观测时钟
    （视频相对秒），过期事件（观测时刻早于已消费窗口末帧）拒绝倒写
    状态；打断不清时间水位与窗口身份（与确认计数分离）；本轮只做显式
    状态确定性转换，不实现后台计时器/数据库/服务；
  - 冻结恢复策略、滞回及非对称升降级留待独立候选实验：本轮默认关闭，
    配置中携带相关键即显式 ValueError（拒绝未授权启用）。

P0.6 三机制边界与输出留痕（限定 A3/C2/C3）
  - 机制 1 最高优先级：不可评估时禁止当前分值与普通等级；机制 2：M6
    只消费 M5 已计算的 adjusted，不重新应用下限；机制 3：独立于普通等
    级映射及持续确认——既有证据只读深拷贝透传，不因等待 N-out-of-N
    丢弃、不重新计算机制 3、不生成新管理提示；#31 C2 拼接矛盾场景仅
    为拒绝路径调试留痕，不得提升为可信同源提示；全局质量不达标（打断/
    拒绝）时输出不得携带可信提示证据，但保留安全的 debug_evidence
    调试留痕（与可信证据分列表达）；
  - 拒绝响应的当前候选分值、瞬时候选等级、confirmed_level_candidate
    均为 null；跟踪器未被改变的既有状态经 tracker_state_unchanged
    独立标注，不得冒充被拒绝窗口的当前结果；
  - 输出明确窗口 index/frame_start/frame_end/FPS/时间基与确认时间、
    历史过期状态、参数快照和拒绝原因（限定 C2）；
  - 先验证 FPS、帧号、非有限数值及配置再计算时间与提交状态（限定 C1/
    最小 C）：非法 FPS=0、超大整数帧号（须验证实际观测时间有限、可表示）
    等输入结构化拒绝/保守打断，不得异常退出；缺少 identity 必需键时结
    构化拒绝（不得触发 KeyError）；未通过完整身份及时间核验的首个输入
    不得建立 scope 或推进可信时间水位（随后合法首窗正常建立作用域）；
    规范序列化失败不得污染计数器或时间水位，JSON 出口守卫统一实施提交
    前安全校验或完整回滚（含 report_event 与正常 evaluated 出口），
    形成完整安全输出（不保留污染结构）；拒绝结果不得使用旧确认等级
    生成当前人工核查推荐（human_review_recommended 恒 false）。

输出边界：候选综合分值、瞬时候选等级、当前已确认候选等级、确认状态/
时间/计数器、最后已知等级与过期标记、当前窗口及配置快照、降级状态、
拒绝原因、候选规则版本、建议人工确认说明；所有入口 csi=None、
level=None、formal_scoring_permitted=False、candidate_only=True；不输出
正式等级、正式评分或人流管理建议。
"""
import copy
import json
import math

import csi_aggregate as m5mod
from csi_window_integration import FIXED_FPS_TIME_BASE

# ---- 等级规则模块版本（留痕，随实现变更升级）----------------------------
LEVEL_RULE_MODULE_VERSION = "csi-level-v2"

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


def _window_trace(ident, win):
    """限定 C2 完整窗口留痕的 JSON 安全构造：帧号/索引仅接受非负整数，
    FPS 仅接受有限实数，其余置 None（保证拒绝路径输出可序列化，C1）。"""
    def _int_or_none(v):
        return v if (not isinstance(v, bool) and isinstance(v, int)
                     and v >= 0) else None
    fps_v = ident.get("fps")
    fps_ok = False
    if isinstance(fps_v, (int, float)) and not isinstance(fps_v, bool):
        try:
            fps_ok = math.isfinite(float(fps_v))
        except OverflowError:
            fps_ok = False
    tb = ident.get("time_base")
    return {"index": _int_or_none(win.get("index")),
            "frame_start": _int_or_none(win.get("frame_start")),
            "frame_end": _int_or_none(win.get("frame_end")),
            "fps": float(fps_v) if fps_ok else None,
            "time_base": tb if isinstance(tb, str) else None}


def _finite_or_none(v):
    """终审 C 单点：安全输出出口守卫——时间字段仅保留有限可表示值，
    非有限/不可表示一律置 None（fallback 输出不得携带非有限 at_s）。"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        return v if math.isfinite(float(v)) else None
    except OverflowError:
        return None


def _canonical(obj):
    """作用域/内容指纹的规范序列化（sort_keys，便于跨进程一致）。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def validate_level_config(level_config):
    """P0.2 版本化候选等级配置校验（显式注入，非法一律 ValueError）。

    结构：{"config_version": 非空串, "candidate_test_labeled": 严格 True,
           "caution_min": 40, "high_min": 70, "confirm_windows": 3}
    阈值须 0 < caution_min < high_min ≤ 100（有限实数，拒绝布尔；
    caution_min=0 显式拒绝，不冻结正式阈值）；confirm_windows 为连续同级
    合格窗口数 N（正整数）；携带冻结恢复/滞回/非对称升降级等实验键即拒
    绝（本轮默认关闭，未授权启用禁止）。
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
    if not 0.0 < caution_min < high_min <= 100.0:
        raise ValueError(f"阈值须 0 < caution_min < high_min ≤ 100，实际 "
                         f"{caution_min}/{high_min}（caution_min=0 无效："
                         "normal 区间为空，显式拒绝）")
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
    时间水位（_last_window_end_s）独立单调、与确认计数分离：任何打断
    均不清零水位与已消费窗口身份（限定 A1）。
    """

    def __init__(self, level_config):
        self._cfg = validate_level_config(level_config)
        self._scope = None          # 作用域指纹（首窗建立，深拷贝存储）
        self._last_index = None     # 已消费窗口身份（打断后保留，A1）
        self._last_frame_start = None
        self._last_frame_end = None
        self._last_content_key = None
        self._last_window_end_s = None   # 已消费时间水位（单调不减）
        self._last_eval = None      # 最近一次 evaluated 的 (csi,level,degraded)
        self._broken = False        # 打断标记：下一合法窗 gap_break 并从 1 累计
        self._counter = 0
        self._pending_level = None
        self._confirmed_level = None
        self._confirmed_at_s = None
        self._last_known = None

    # ---- 内部：打断 ------------------------------------------------------
    def _break_locked(self, at_s):
        """P0.5 打断：确认计数清零、当前等级清空、历史等级过期保留。

        限定 A1/A3：时间水位与已消费窗口身份不清零（计数清零与时间游标
        清零分离）；既存 last_known（含候选等级改变后保留的历史确认等级）
        同样标注 expired=true。
        """
        if self._confirmed_level is not None:
            self._last_known = {
                "level": self._confirmed_level,
                "confirmed_at_s": self._confirmed_at_s,
                "expired": True}
        elif self._last_known is not None:
            self._last_known = {**self._last_known, "expired": True}
        self._counter = 0
        self._pending_level = None
        self._confirmed_level = None
        self._confirmed_at_s = None
        self._last_eval = None
        self._broken = True
        if at_s is not None:
            self._last_window_end_s = max(self._last_window_end_s or 0.0,
                                          at_s)

    def _snapshot(self):
        """consume 提交前状态快照（出口守卫序列化失败时回滚，限定 C1）。"""
        return (self._scope, self._last_index, self._last_frame_start,
                self._last_frame_end, self._last_content_key,
                self._last_window_end_s, self._last_eval, self._broken,
                self._counter, self._pending_level, self._confirmed_level,
                self._confirmed_at_s, self._last_known)

    def _restore(self, snap):
        (self._scope, self._last_index, self._last_frame_start,
         self._last_frame_end, self._last_content_key, self._last_window_end_s,
         self._last_eval, self._broken, self._counter, self._pending_level,
         self._confirmed_level, self._confirmed_at_s,
         self._last_known) = snap

    # ---- 内部：P0.1 同源核验 ----------------------------------------------
    def _extract(self, integration_out, m5_result, trusted_floors,
                 trusted_mvd):
        """返回 (ok, reasons, info)。trusted_floors / trusted_mvd 为调用方
        可信显式配置（最小 B：禁止从待核验 M5 自报配置反向授权）。"""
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
        if not isinstance(win, dict):
            reasons.append("window_invalid: M5 窗口快照缺失/非法")
            win = None
        elif not isinstance(iwin, dict):
            reasons.append("window_pair_invalid: 集成成对输入窗口快照缺失/"
                           "非法（无法定位同一实际窗口）")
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
        # ---- 限定 B1/最小 B：实质对账（可信显式配置调用已验收 M5 重算）
        if isinstance(integration_out, dict):
            reasons.extend(self._reconcile(integration_out, m5,
                                           trusted_floors, trusted_mvd))
        info = {"base": base, "adjusted": adjusted,
                "raw_state": raw_state, "window": win, "ident": ident,
                "m5": m5}
        return (not reasons), reasons, info

    def _reconcile(self, integration_out, m5, trusted_floors, trusted_mvd):
        """限定 B1/最小 B 实质对账：以**调用方可信显式配置**（机制 2
        下限配置与预期有效域门槛；默认机制 2 关闭、门槛沿用已验收候选
        口径）对同一 integrate_window 输出调用已验收 M5
        aggregate_candidate 重算，并逐字段深比对：候选结果、参与域及
        快照、权重、分母、关键域、资格、既有证据、规则版本及机制 2 两态
        （含关闭态）。任何不一致（含 adjusted 被替换为另一范围内合法值、
        集成资格篡改、实际 gating 状态变化、伪造有限合法 JSON 的
        existing_evidence/density_hint、篡改参与域或快照、篡改规则版本
        或机制 2 关闭态、无可信显式配置却经自报机制 2 配置启用下限等）
        均结构化拒绝。不重写 M5 聚合算法。"""
        reasons = []
        try:
            recomputed = m5mod.aggregate_candidate(
                copy.deepcopy(integration_out), mech2_floors=trusted_floors,
                expected_min_valid_domains=trusted_mvd)
        except ValueError as e:
            return [f"m5_reconciliation_error: 可信显式配置非法（{e}）"
                    "（结构化拒绝，不从待核验 M5 自报配置反向授权）"]

        def _diff(field, a, b):
            if copy.deepcopy(a) != copy.deepcopy(b):
                reasons.append(f"m5_reconciliation_mismatch: {field} 与自同"
                               f"一 integrate_window 输出重算的已验收 M5 "
                               f"结果不一致（提供 {a!r} vs 重算 {b!r}，"
                               "禁止消费篡改/错配结果）")
        _diff("aggregate_state", m5.get("aggregate_state"),
              recomputed.get("aggregate_state"))
        if recomputed.get("aggregate_state") == "aggregated":
            _diff("csi_base_candidate", m5.get("csi_base_candidate"),
                  recomputed.get("csi_base_candidate"))
            _diff("csi_adjusted_candidate", m5.get("csi_adjusted_candidate"),
                  recomputed.get("csi_adjusted_candidate"))
        _diff("participants", m5.get("participants"),
              recomputed.get("participants"))
        _diff("denominator", m5.get("denominator"),
              recomputed.get("denominator"))
        _diff("weights_snapshot", m5.get("weights_snapshot"),
              recomputed.get("weights_snapshot"))
        _diff("critical", m5.get("critical"), recomputed.get("critical"))
        _diff("existing_evidence", m5.get("existing_evidence"),
              recomputed.get("existing_evidence"))
        _diff("final_qualification", m5.get("final_qualification"),
              recomputed.get("final_qualification"))
        _diff("reference_config", m5.get("reference_config"),
              recomputed.get("reference_config"))
        _diff("integration_version", m5.get("integration_version"),
              recomputed.get("integration_version"))
        _diff("aggregation_rule_version", m5.get("aggregation_rule_version"),
              recomputed.get("aggregation_rule_version"))
        _diff("rules_config_version", m5.get("rules_config_version"),
              recomputed.get("rules_config_version"))
        _diff("identity_echo", m5.get("identity_echo"),
              recomputed.get("identity_echo"))
        _diff("window", m5.get("window"), recomputed.get("window"))
        _diff("mechanism2", m5.get("mechanism2"),
              recomputed.get("mechanism2"))
        return reasons

    # ---- 内部：作用域指纹 -------------------------------------------------
    def _scope_of(self, info):
        """P0.4/限定 B2 作用域指纹：任一项变化即不得继承确认计数。

        机制 2 须含完整静态配置内容（触发线与下限），排除每窗触发结果
        （triggers/applied_floor 等）。"""

        def _m2_static():
            m2 = info["m5"].get("mechanism2")
            if not isinstance(m2, dict) or m2.get("enabled") is not True:
                return {"enabled": False}
            snap = m2.get("config_snapshot")
            if not isinstance(snap, dict) \
                    or not isinstance(snap.get("lines"), dict):
                return {"enabled": True,
                        "config_version": m2.get("config_version"),
                        "static_lines": None}
            return {"enabled": True,
                    "config_version": m2.get("config_version"),
                    "static_lines": {d: {"trigger_normalized_min":
                                         l.get("trigger_normalized_min"),
                                         "floor": l.get("floor")}
                                     for d, l in snap["lines"].items()
                                     if isinstance(l, dict)}}

        ident = info["ident"]
        m5 = info["m5"]
        fq = m5.get("final_qualification") or {}
        return {
            "session_id": ident["session_id"],
            "zone_id": ident["zone_id"],
            "time_base": ident["time_base"],
            "fps": ident["fps"],
            "roi_version": ident["roi_version"],
            "calibration_version": ident["calibration_version"],
            "window_config": copy.deepcopy(ident["window_config"]),
            "reference_config_version": ident["reference_config_version"],
            "reference_config_digest": ident["reference_config_digest"],
            "input_fingerprints": copy.deepcopy(ident["input_fingerprints"]),
            "integration_version": m5.get("integration_version"),
            "aggregation_rule_version": m5.get("aggregation_rule_version"),
            "rules_config_version": m5.get("rules_config_version"),
            "mechanism2_static": _m2_static(),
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
        """限定 B2 同窗幂等/冲突判定的内容键：实质内容（真实门控、
        base、adjusted、实际参与域快照及原始证据、既有机制 3 证据）。"""
        return _canonical({
            "raw_gate_state": info["raw_state"],
            "base": info["base"],
            "adjusted": info["adjusted"],
            "participants": copy.deepcopy(info["m5"].get("participants")),
            "existing_evidence": info["m5"].get("existing_evidence")})

    # ---- 公开入口 ---------------------------------------------------------
    def consume_integration(self, integration_out, mech2_floors=None,
                            expected_min_valid_domains=None):
        """限定 B1/最小 B 公开实际消费入口（薄包装）：从同一实际
        integrate_window 输出以调用方可信显式配置调用已验收 M5
        aggregate_candidate，再成对消费（同一可信配置透传对账）。M6
        不重写 M5 聚合算法。"""
        agg = m5mod.aggregate_candidate(
            copy.deepcopy(integration_out), mech2_floors=mech2_floors,
            expected_min_valid_domains=expected_min_valid_domains)
        return self.consume(integration_out, agg,
                            mech2_floors=mech2_floors,
                            expected_min_valid_domains=
                            expected_min_valid_domains)

    def consume(self, integration_out, m5_result, mech2_floors=None,
                expected_min_valid_domains=None):
        """消费同一实际窗口的 (integrate_window 输出, M5 聚合结果)。

        限定 A2 处理顺序：先核验可识别的作用域与合法时间身份（帧号/
        索引整数、作用域指纹、水位/乱序定位），显式拒绝外区/旧窗/乱序/
        不可识别的无效结果（不改变当前状态、不更新可信时间水位）；仅
        当前位置窗口的内容/配置/对账失败方保守打断。
        时序（限定 A1/最小 A）：首窗通过完整身份及时间核验后在提交点建
        立作用域并计 1；consume 以 _last_window_end_s 实际拒绝落在打断
        水位以内的未消费窗口（结束 < 水位拒绝；结束 == 水位且已打断拒绝，
        仅未打断且同窗同内容允许幂等重放）；同窗冲突保守打断；跳窗先打
        断，本窗从 1 重新累计；打断不清时间水位与窗口身份，恢复后新合法
        窗从 1 累计。mech2_floors / expected_min_valid_domains 为调用方
        可信显式配置（最小 B：默认机制 2 关闭、门槛沿用已验收候选口径，
        禁止从待核验 M5 自报配置反向授权）。
        返回深拷贝输出字典（JSON allow_nan=False 可序列化）。
        """
        snap = self._snapshot()
        trusted_mvd = expected_min_valid_domains \
            if expected_min_valid_domains is not None \
            else m5mod.CANDIDATE_MIN_VALID_DOMAINS
        ok, reasons, info = self._extract(integration_out, m5_result,
                                          mech2_floors, trusted_mvd)
        ident, win = info.get("ident"), info.get("window")
        evidence = info.get("m5", {}).get("existing_evidence") \
            if isinstance(info.get("m5"), dict) else None
        # ---- A2-1：不可识别身份 → 显式拒绝（不打断、不更新水位）------
        if not isinstance(ident, dict) or not isinstance(win, dict):
            return self._output(
                "rejected",
                ["unidentifiable_input: 身份/窗口不可识别（" +
                 "; ".join(reasons) + "），显式拒绝，不改变当前状态、"
                 "不更新可信时间水位"], None, window=None,
                debug_evidence=evidence, rollback=snap)
        window_trace = _window_trace(ident, win)
        idx, fs, fe = win.get("index"), win.get("frame_start"), \
            win.get("frame_end")
        # ---- 最小 C1：identity 必需键完整性（结构化拒绝，不得 KeyError）
        missing_keys = [k for k in _IDENTITY_KEYS if k not in ident]
        if missing_keys:
            return self._output(
                "rejected",
                [f"identity_incomplete: identity 缺失必需绑定项 "
                 f"{missing_keys}，显式拒绝，不改变当前状态、不建立作用"
                 "域、不更新可信时间水位"], None, window=window_trace,
                debug_evidence=evidence, rollback=snap)
        # ---- A2-2/C3：帧号/索引合法性（先验证有限可表示，再定位/计算）
        int_ok = True
        for v in (idx, fs, fe):
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                int_ok = False
                break
            try:
                if not math.isfinite(float(v)):   # 超大整数须有限可表示
                    int_ok = False
                    break
            except OverflowError:
                int_ok = False
                break
        if not int_ok or fs > fe:
            return self._output(
                "rejected",
                ["window_time_identity_invalid: 帧号/索引非法（须为非负有"
                 "限可表示整数且起止有序），无法定位合法时间身份，显式"
                 "拒绝，不改变当前状态"], None, window=window_trace,
                debug_evidence=evidence, rollback=snap)
        # ---- A2-3：作用域核验（外区/配置变化 → 拒绝，不改变状态）----
        # 最小 C2：scope 仅在完整核验后的提交点建立，首个未通过输入不得
        # 建立作用域。
        try:
            scope = self._scope_of(info)
            scope_key = _canonical(scope)
        except (ValueError, TypeError) as e:
            return self._output(
                "rejected",
                [f"scope_unserializable: 作用域指纹含非法内容（{e}），显"
                 "式拒绝，不改变当前状态"], None, window=window_trace,
                debug_evidence=evidence, rollback=snap)
        if self._scope is not None \
                and _canonical(self._scope) != scope_key:
            return self._output(
                "rejected",
                ["scope_mismatch: 作用域指纹变化（session/zone/时间基/"
                 "窗口配置/ROI/标定/参考版本或内容摘要/输入指纹/规则或"
                 "参数版本/机制 2 静态配置（触发线与下限）/预期门槛/等级"
                 "配置之一变化），不得继承确认计数；请按新作用域实例化新"
                 "跟踪器"], None, window=window_trace,
                debug_evidence=evidence, rollback=snap)
        # ---- A2-4：水位/乱序定位（旧窗/乱序 → 拒绝，不打断）----------
        if self._last_index is not None:
            if fe < self._last_frame_end or idx < self._last_index:
                return self._output(
                    "rejected",
                    [f"out_of_order_window: 窗口 index={idx} 早于已消费"
                     f"窗口 index={self._last_index}（时间水位 "
                     f"{self._last_window_end_s}s 之内，旧窗口/乱序结果"
                     "不得覆盖当前状态、不得复活历史窗口或补计数）"],
                    self._last_window_end_s, window=window_trace,
                    debug_evidence=evidence, rollback=snap)
            if fe == self._last_frame_end and not (
                    idx == self._last_index and fs == self._last_frame_start):
                return self._output(
                    "rejected",
                    [f"watermark_collision: 末帧 {fe} 等于已消费水位但窗"
                     "口身份不一致，显式拒绝（同一时间边界不得冒认已消费"
                     "窗口）"],
                    self._last_window_end_s, window=window_trace,
                    debug_evidence=evidence, rollback=snap)
        # ---- A2-5/C1：帧数学（FPS/S≤W/跨度/原点；非法 → 保守打断）----
        frame_ok, frame_reasons, W, S, fps = self._frame_math(ident, win)
        if not frame_ok:
            self._break_locked(None)
            return self._output(
                "interrupted",
                ["interrupted: " + r for r in frame_reasons], None,
                window=window_trace, debug_evidence=evidence,
                rollback=snap)
        # ---- 终审 C 单点：时间换算安全闭环（提交前验证观测时间有限）----
        # 帧号与 FPS 各自有限不代表换算结果有限：frame_end=10**308、
        # fps=1e-9 时除法结果溢出（inf/OverflowError）。任何计数、作用域、
        # 水位提交之前必须验证实际观测时间有限且可表示。
        try:
            end_s = fe / fps
        except OverflowError:
            end_s = float("inf")
        if not math.isfinite(end_s):
            return self._output(
                "rejected",
                ["observation_time_not_finite: 实际观测时间（frame_end/"
                 "FPS 换算）非有限或不可表示（帧号与 FPS 虽各自有限，除法"
                 "结果溢出），显式拒绝，不提交计数/作用域/时间水位"],
                None, window=window_trace, debug_evidence=evidence,
                rollback=snap)
        # ---- 最小 A：consume 实际以水位拒绝打断水位以内的未消费窗口 ----
        # 结束 < 水位一律拒绝；结束 == 水位且已打断一律拒绝（同窗=打断后
        # 重放，不同窗=等号边界冒认）；仅未打断且同窗同内容允许幂等重放。
        wm = self._last_window_end_s
        if wm is not None:
            if end_s < wm:
                return self._output(
                    "rejected",
                    [f"within_break_watermark: 窗口结束 {end_s}s 在已消费"
                     f"时间水位 {wm}s 之内（打断水位以内不得恢复，迟到"
                     "输入全部拒绝）"],
                    wm, window=window_trace, debug_evidence=evidence,
                    rollback=snap)
            if end_s == wm and self._broken:
                same = (fe == self._last_frame_end
                        and idx == self._last_index
                        and fs == self._last_frame_start)
                reason = ("stale_window_replay: 打断后重放已消费窗口（等"
                          "号边界不得恢复，不重新计数、不恢复旧证据）"
                          if same else
                          "watermark_collision: 窗口结束等于打断水位但身"
                          "份不一致（等号边界不得恢复）")
                return self._output("rejected", [reason], wm,
                                    window=window_trace,
                                    debug_evidence=evidence, rollback=snap)
        # ---- A2-6：内容/对账核验（当前位置无效 → 保守打断）------------
        # 最小 C2：首个未通过输入不得推进可信水位（已建作用域的后续窗口
        # 打断仍保守推进）。
        if not ok:
            self._break_locked(end_s if self._scope is not None else None)
            return self._output("interrupted",
                                ["interrupted: " + r for r in reasons],
                                end_s, window=window_trace,
                                debug_evidence=evidence, rollback=snap)
        try:
            content_key = self._content_key(info)
        except (ValueError, TypeError) as e:
            self._break_locked(end_s if self._scope is not None else None)
            return self._output(
                "interrupted",
                [f"interrupted: content_key_invalid: 同窗内容键含非法内容"
                 f"（{e}），保守打断"], end_s, window=window_trace,
                debug_evidence=evidence, rollback=snap)

        # ---- A1 时序判定：同窗（幂等/冲突）与连续性 ---------------------
        gap_break = self._broken
        if self._last_index is not None:
            if fe == self._last_frame_end:
                # 同窗（帧边界与身份一致）
                if self._broken:
                    # 打断后重放原窗口：拒绝，不重新计数、不恢复旧证据
                    return self._output(
                        "rejected",
                        ["stale_window_replay: 打断后重放已消费窗口（时间"
                         "水位之内），不得重新计数或恢复旧证据"],
                        end_s, window=window_trace,
                        debug_evidence=evidence, rollback=snap)
                if content_key == self._last_content_key:
                    # 幂等重放：返回原评估结果，不重复计数/刷新确认时间
                    csi, lvl, deg = self._last_eval or (None, None, False)
                    return self._output("idempotent_replay", [], end_s,
                                        candidate_csi=csi, level=lvl,
                                        degraded=deg,
                                        evidence=evidence,
                                        window=window_trace,
                                        rollback=snap)
                # 同窗内容冲突：显式拒绝并保守打断
                self._break_locked(end_s)
                return self._output(
                    "interrupted",
                    ["interrupted: window_content_conflict: 同一身份同"
                     "一窗口帧区间但内容不一致，显式拒绝并保守打断"],
                    end_s, window=window_trace, debug_evidence=evidence,
                    rollback=snap)
            if not (idx == self._last_index + 1
                    and fs == self._last_frame_start + S
                    and fe == self._last_frame_end + S):
                # 跳窗：先打断，本窗从 1 重新累计
                self._break_locked(end_s)
                gap_break = True
        elif idx != 0:
            # 首窗非 0 号：此前状态未知，打断；首窗（作用域未建立）不打断
            # 可信水位（最小 C2），提交点统一建立作用域并推进水位。
            self._break_locked(end_s if self._scope is not None else None)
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
        self._last_window_end_s = max(self._last_window_end_s or 0.0, end_s)
        self._broken = False
        if self._scope is None:
            # 最小 C2：作用域仅在完整身份及时间核验后的提交点建立
            self._scope = copy.deepcopy(scope)
        degraded = info["raw_state"] == "partial"
        self._last_eval = (adjusted, level, degraded)
        return self._output("evaluated", [], end_s,
                            candidate_csi=adjusted, level=level,
                            degraded=degraded, evidence=evidence,
                            gap_break=gap_break, window=window_trace,
                            rollback=snap)

    def report_event(self, event_type, observed_at_s, note=None):
        """P0.5 显式打断事件（missing/invalid/timeout/critical_missing/
        system_fault/m5_not_aggregated）。观测时刻由受信任调用方显式提供
        （视频相对秒）；早于已消费窗口末帧的过期事件拒绝倒写状态。

        限定 A1：打断只清零确认计数与当前评估，时间水位与已消费窗口身
        份保留（确认计数清零与时间游标清零分离）。"""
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
        snap = self._snapshot()   # 最小 C4：出口守卫统一完整回滚
        reason = f"event:{event_type}" + (f"（{note}）" if note else "")
        self._break_locked(at_s)
        return self._output("interrupted", ["interrupted: " + reason], at_s,
                            rollback=snap)

    # ---- 输出 -------------------------------------------------------------
    def _output(self, state, reasons, at_s, candidate_csi=None, level=None,
                degraded=False, evidence=None, gap_break=False, window=None,
                debug_evidence=None, rollback=None):
        """组装输出（深拷贝隔离）。拒绝响应的当前候选分值、瞬时候选等
        级与 confirmed_level_candidate 均为 null（限定 A3），跟踪器既有
        状态经 tracker_state_unchanged 独立标注；拒绝/打断路径保留安全
        debug_evidence 调试留痕（限定 C3），与可信证据分列。"""
        rejected = state == "rejected"
        confirmed = self._confirmed_level
        evidence_allowed = state in ("evaluated", "idempotent_replay")
        debug = copy.deepcopy(debug_evidence) \
            if debug_evidence is not None else None
        out = {
            "evaluation_state": state,
            "candidate_csi": None if rejected else candidate_csi,
            "level_candidate": None if rejected else level,
            "confirmed_level_candidate": None if rejected else confirmed,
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
            "degraded": False if rejected else degraded,
            "interrupted": state == "interrupted",
            "gap_break": gap_break,
            "window_end_s": at_s,
            # 限定 C2：完整窗口留痕（index/frame_start/frame_end/FPS/时间基）
            "window": copy.deepcopy(window) if window is not None else None,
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
            # 限定 A3：跟踪器未被改变的既有状态独立标注，不冒充被拒绝
            # 窗口的当前结果
            "tracker_state_unchanged": rejected,
            # P0.6：既有机制证据只读深拷贝透传（机制 3 独立于等级映射，
            # 不重新计算、不生成新管理提示；全局质量不达标时为空）
            "existing_evidence": copy.deepcopy(evidence)
            if evidence_allowed and evidence is not None else None,
            # 限定 C3：拒绝/打断路径的安全调试证据（与可信证据分列，
            # 不得提升为可信同源提示）
            "debug_evidence": debug
            if not evidence_allowed and debug is not None else None,
            "evidence_note": ("既有机制证据只读透传（不因等待 N-out-of-N"
                              "丢弃；机制 3 不据候选综合分值生成新管理提"
                              "示）" if evidence_allowed else
                              "全局质量不达标/状态非 evaluated：不产生可"
                              "信提示（#31 C2 拼接矛盾场景仅为拒绝路径"
                              "调试留痕，不得提升为可信同源提示；拒绝/打"
                              "断路径仅保留 debug_evidence 安全调试证据）"),
            # 最小 A/C：拒绝结果不得使用旧确认等级生成当前人工核查推荐
            "human_review_recommended": confirmed is not None and not rejected,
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
            # 限定 C1：出口守卫形成完整安全输出并回滚本次状态提交，
            # 不得保留污染结构、不得污染计数器或时间水位
            if rollback is not None:
                self._restore(rollback)
            safe = {
                "evaluation_state": "not_evaluable",
                "candidate_csi": None,
                "level_candidate": None,
                "confirmed_level_candidate": None,
                "confirmation": {
                    "state": "not_evaluable",
                    "counter": self._counter,
                    "required": self._cfg["confirm_windows"],
                    "pending_level": self._pending_level,
                    "confirmed_at_s": self._confirmed_at_s,
                },
                "last_known_level": copy.deepcopy(self._last_known),
                "degraded": False,
                "interrupted": False,
                "gap_break": False,
                # 终审 C 单点：安全 fallback 不得携带非有限 at_s
                "window_end_s": _finite_or_none(at_s),
                "window": None,
                "scope_identity": None,
                "config_snapshot": {
                    "level_rule_module_version": LEVEL_RULE_MODULE_VERSION,
                    "level_config_version": self._cfg["config_version"],
                    "candidate_test_labeled": True,
                },
                "rejection_reasons": [
                    f"output_not_serializable: M6 输出含非法内容（{e}），"
                    "已回滚本次状态提交并形成完整安全输出，不转发污染内"
                    "容"],
                "tracker_state_unchanged": True,
                "existing_evidence": None,
                "debug_evidence": None,
                "evidence_note": "输出序列化失败：不产生可信提示证据",
                "human_review_recommended": False,
                "human_review_note": "输出安全守卫触发，本轮不输出正式等"
                                     "级/正式评分/人流管理建议",
                "candidate_only": True,
                "formal_scoring_permitted": False,
                "csi": None,
                "level": None,
            }
            return copy.deepcopy(safe)
        return copy.deepcopy(out)

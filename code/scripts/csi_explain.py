# -*- coding: utf-8 -*-
"""CSI M7 可解释候选结果输出模块（handoff v3.36 授权 M7-P1 正式实施；
handoff v3.38 独立复审限定收尾：可信发布边界 / 统一静态配置身份 /
候选 Schema 合同；handoff v3.43 最后定点合同收口：唯一可信生产入口 /
实际静态准入身份 / 配套解释留痕）。

**唯一可信生产发布入口（v3.43 定点 A）**：`ExplainContext.consume`。
封存快照（seal_payload）与解释组装（_assemble_explanation）为内部受
控实现，仅供模块内部编排与负例诊断测试使用——SHA-256 内容一致性不
能独立证明真实执行来源，外部任意中间字典不得经自封存成为可发布结
果；无需防御任意同进程恶意代码，不引入复杂认证体系。

职责（PR #33 M7-P1 授权书 §三–§七，2026-12-24；v3.38 限定 A/B/C，
2026-12-24；v3.43 定点 A/B 与配套留痕，2026-12-25）：

- **只读组装** M1–M6 同一次真实窗口链路的既有产物，输出单窗口候选解释
  JSON（schema `csi-result-candidate/0.2`）；**禁止新增评分算法、重新计算
  权重或修改候选等级确认逻辑**——全部数值来自 trusted_consume →
  integrate_window → aggregate_candidate → LevelTracker.consume 的
  实际返回，M7 仅做一致性核验、保守派生（如局部展示资格）与结构化表达；
- **可信薄编排入口** `ExplainContext.consume`：trusted_consume 实际构造
  joint/loaded → integrate_window →（预核验）→（静态配置身份绑定核验）→
  aggregate_candidate（可信显式配置）→ **受控临时跟踪器试消费 + M7
  组装 → 原子提交**（组装失败丢弃试消费，正式跟踪器确认状态不被推进；
  每窗口仅一次正式状态消费）→ 同一次可信上下文封存快照（seal：
  五元组 SHA-256 指纹绑定，替换/拼接任一中间结果即 seal_mismatch）；
  不凭裸 identity_echo 相同认定任意外部字典可信——joint/loaded 须带
  可信印记且摘要核验通过（integrate_window 前置核验 + 本模块
  assemble 前复核 + seal 指纹绑定）；fault/gating=None 等提前出口同样
  执行 M5/M6 成对语义核验（fault/unavailable ⇒ M5 必须未聚合、M6 必须
  非当前有效，禁止提前出口拼接正常聚合结果）；revision 严格 int 正整数
  （拒绝 float 1.0/bool/字符串）；组装失败不固化 Context 身份、不推进
  确认计数与可信水位，随后合法窗口可正常消费；
- **统一静态配置身份（限定 B）**：上下文绑定与输出 config_identity
  使用同一个 `_static_identity` 规范化来源（会话/区域/ROI 与标定实际
  内容身份/参考配置版本与内容摘要/实际共享窗口配置/M4 有效门控参数及
  候选标签/M5 静态下限与预期最少有效域门槛/M6 实际等级参数/D6 实际
  方向内容与准入 digest/D7 候选开关/相关模块与规则版本），生成稳定
  SHA-256 内容摘要（static_identity_digest）；排除动态触发结果、每窗
  状态、d6_note 动态描述、确认计数、生成时间及窗口序号；早期 fault 或
  合法中断出口同一真实静态配置身份不变（身份字段全部取自
  joint.meta 与早退出口亦存在的输出键/调用侧静态配置）；同 Context
  配置变更先验拒绝且不污染已绑定身份；
- **静态配置与跟踪器隔离**：ExplainContext 绑定完整静态配置身份
  （ROI/标定/参考配置版本与内容摘要/实际门控参数/机制 2 静态下限/
  M6 等级配置/D6 方向与准入/D7 候选开关/窗口配置与规则版本，
  排除每窗动态触发结果、确认计数、生成时间及窗口序号）；首次消费后
  身份固化，后续消费身份不符即显式拒绝（要求建立新上下文/独立跟踪器），
  **禁止跨配置继承确认计数**；不为此修改已验收 M6（M6 自身作用域对账
  保持生效）；
- **revision / generated_at 由可信调用侧显式提供**，先完成严格校验
  （revision 正整数、generated_at 有限 Unix 时间），再进入有状态消费；
  同窗修订不自动计为新的确认窗口（同窗同内容经 M6 幂等重放，不重复
  计数；同窗不同内容 M6 保守打断）；
- **机制 3 三层分列（限定 A2 补强）**：M4 实际 mechanism3.fired（触发
  证据）、M4 实际 density_hint（未产生保持 null）、M7 经核验的
  human_review 表达；M7 不重新生成密度触发证据，只核验既有真实证据——
  显式已启用可信候选线（gating_params.high_density_threshold 有限且
  candidate_test_labeled）与实际触发证据 threshold 对账相等、实际
  density 严格大于候选线、fired/density_valid 严格 True 且单位一致、
  D1∈V 且观测可靠非 degraded、实际 M1 窗口峰值与 adapter D1 一致（缺少
  实际 M1 峰值不得自动视为核验通过）、usable 严格 true、覆盖有限且达到
  真实共享门槛、标定有效、同源身份与跨层证据一致、M6 非 rejected
  （结构化状态判定，不依靠 rejection_reasons 字符串匹配）；
  A1/A2（critical_domain_not_valid）与 B 型（computable/partial 仅
  fired）允许即时表达；B2（insufficient_valid_domains 仅 fired）保守
  暂不发布；empty_valid_set / unmatched_computable_conditions 无实测
  映射，保守不发布；禁止直接提升 debug_evidence、禁止从候选综合分值或
  high 等级反向生成异常提示、禁止生成管理处置建议；
- **当前/历史发布规则**：仅可信 M5 聚合（aggregated）且 M6 当前有效
  （evaluated/idempotent_replay）同时成立才发布当前候选分值与等级；
  M6 rejected/interrupted/not_evaluable 或旧窗结果不得将 M5 数值发布
  为当前候选分值；历史等级单列（last_known_level）；机制 2 完整透传
  实际触发域/候选线/下限/多触发及最大适用下限，未评估或未聚合时不
  声称已施加约束；正式 csi/level 恒 null；
- **局部展示资格（local_eligible）保守派生**：实际 adapter `_state`
  不生产 local_eligible（M7-P0.5 已登记），M7 依据真实局部观测与
  已会签展示语义派生——原始值真实有效（valid）→ 可展示；可靠 degraded
  下界 → 可展示但不入 V/V_score；无真实原始证据（missing/不适用/
  配置未就绪）→ 保守关闭并明确原因；禁止将 V 或 scoring_eligible
  直接等同 local_eligible；
- **结果四态**：ok（实际候选评估完成，含合法 partial 与等级 pending）/
  not_evaluable（质量、关键域或最终资格不足）/ fault（实际系统或结果
  异常）/ no_data（服务侧识别，M7 不伪造窗口身份、不生成 no_data）；
  集成拒绝（身份错配等）不生成伪造窗口载荷，显式 ExplainError；
- 输出与输入隔离（全部深拷贝），经严格 JSON allow_nan=False 出口守卫。

域级解释（合同 §五.D）：每域保留原始指标及单位、局部展示资格、原始
门控资格（∈V）、最终评分资格（∈V_score）、INMV、归一化参考与实际
解释快照、适用性/质量/归一化三层原因；D1 peak_per_m2 为主标量
（mean 仅实际存在时辅助展示）；D3 两成分原始值/参考界/0–1 成分分值/
域内权重/0–100 域级分值完整保留且只占一个聚合分母席位；D4 速度、
阶段参考速度、偏离率与域级分值分列；D6 无量纲口径；D7 默认 pending
与显式候选接线严格区分；D2/D5 保持 pending；D8 diagnostic_only；
n_excluded_pairs 等未生产字段保持 PENDING，不填造数据。

PENDING（如实登记，不自行扩大范围）：D1 mean 辅助展示口径之外的
生产接线、D2/D5 生产实现、D7 正式接线、B2 型提示发布策略（待会签）、
empty_valid_set / unmatched_computable_conditions 分支实测映射、
n_excluded_pairs / det_coverage（N/A 语义）生产值、scope 生成
（仍归 Web 服务端）。

用法（仓库根目录，测试驱动）：
    python code/tests/test_csi_explain.py
"""
import copy
import hashlib
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import csi_rules as cr                     # noqa: E402
import csi_window_integration as wi        # noqa: E402
import csi_aggregate as m5                 # noqa: E402
import csi_level as m6                     # noqa: E402

# ---- 候选解释输出版本（随合同复审递增）----------------------------------
EXPLAIN_SCHEMA_VERSION = "csi-result-candidate/0.2"
EXPLAIN_CONTRACT_VERSION = "csi-candidate-contract-0.2"
EXPLAIN_MODULE_VERSION = "csi-explain-v1"

_GATE_STATES = ("computable", "partial", "unavailable", "fault")
_M6_CURRENT_STATES = ("evaluated", "idempotent_replay")


class ExplainError(ValueError):
    """M7 解释组装的显式结构化拒绝（身份/配置/证据不一致、非法参数、
    集成拒绝等）——不生成伪造窗口载荷，不静默放行。"""


def _strict_positive_int(name, v):
    """正整数：拒绝布尔/非整数/NaN/Inf（不静默截断）。"""
    if isinstance(v, bool):
        raise ExplainError(f"{name}={v!r} 非法（须为正整数，拒绝布尔）")
    if isinstance(v, int):
        n = v
    elif isinstance(v, float):
        if not (math.isfinite(v) and v.is_integer()):
            raise ExplainError(f"{name}={v!r} 非法（须为正整数，拒绝截断）")
        n = int(v)
    else:
        raise ExplainError(f"{name}={v!r} 非法（须为正整数）")
    if n < 1:
        raise ExplainError(f"{name}={v!r} 非法（须 ≥ 1）")
    return n


def _strict_unix_time(name, v):
    """Unix 时间（秒）：有限数且 ≥ 0，拒绝布尔/NaN/Inf。"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ExplainError(f"{name}={v!r} 非法（须为有限 Unix 时间，拒绝"
                           "布尔/非数值）")
    try:
        f = float(v)
    except OverflowError:
        raise ExplainError(f"{name}={v!r} 超出浮点表示范围，拒绝")
    if not math.isfinite(f) or f < 0:
        raise ExplainError(f"{name}={v!r} 非法（须为有限且 ≥ 0 的 Unix"
                           "时间，拒绝 NaN/Inf/负值）")
    return f


def _strict_finite(name, v, lo=None, hi=None):
    """有限实数（拒绝布尔/NaN/Inf），可选范围。"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ExplainError(f"{name}={v!r} 非法（须为有限实数）")
    try:
        f = float(v)
    except OverflowError:
        raise ExplainError(f"{name}={v!r} 超出浮点表示范围，拒绝")
    if not math.isfinite(f):
        raise ExplainError(f"{name}={v!r} 非有限值（拒绝 NaN/Inf）")
    if lo is not None and f < lo:
        raise ExplainError(f"{name}={v!r} 越界（须 ≥ {lo}）")
    if hi is not None and f > hi:
        raise ExplainError(f"{name}={v!r} 越界（须 ≤ {hi}）")
    return f


def _canonical(obj):
    """规范序列化（sort_keys + allow_nan=False，用于身份/指纹比对）。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def _freeze(obj):
    """递归冻结为纯 JSON 值（封存指纹用）：namedtuple/类实例等以
    带值的 repr 兜底（其 repr 含实际内容，值篡改即指纹变化）。"""
    if isinstance(obj, dict):
        return {str(k): _freeze(v)
                for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))}
    if isinstance(obj, (list, tuple)):
        return [_freeze(v) for v in obj]
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    return {"__type__": type(obj).__name__, "__repr__": repr(obj)}


def _sha256_canonical(obj):
    """规范化内容的稳定 SHA-256 摘要（静态配置身份 / 封存指纹）。"""
    return hashlib.sha256(
        _canonical(_freeze(obj)).encode("utf-8")).hexdigest()


def _is_finite_num(v):
    return (not isinstance(v, bool)) and isinstance(v, (int, float)) \
        and math.isfinite(float(v))


# =========================================================================
# 统一静态配置身份（限定 B：上下文绑定与输出 config_identity 同一规范化
# 来源 + SHA-256 内容摘要；排除每窗动态触发结果/确认计数/生成时间/窗口
# 序号/d6_note 动态描述）
# =========================================================================
def _normalize_d6_admission(domain_context):
    """实际 D6 单向准入静态内容规范化（定点 B）。

    准入存在与缺失分列；存在时绑定会话/区域/ROI/方向版本与主方向配置
    内容摘要、实际模式（zone_type/main_direction/direction_admission）
    与证据留痕。动态观测、每窗 d6_note、触发结果与确认状态不入身份。
    """
    ctx = (domain_context or {}).get("D6")
    if not isinstance(ctx, dict):
        return {"present": False}
    adm = ctx.get("admission")
    if not isinstance(adm, dict):
        return {"present": False, "mode": {
            "zone_type": ctx.get("zone_type"),
            "main_direction": ctx.get("main_direction"),
            "direction_admission": ctx.get("direction_admission")}}
    return {
        "present": True,
        "session_id": adm.get("session_id"),
        "zone_id": adm.get("zone_id"),
        "roi_version": adm.get("roi_version"),
        "direction_version": adm.get("direction_version"),
        "direction_digest": adm.get("direction_digest"),
        "mode": {"zone_type": ctx.get("zone_type"),
                 "main_direction": ctx.get("main_direction"),
                 "direction_admission": ctx.get("direction_admission")},
        "evidence": adm.get("evidence"),
    }


def _static_identity(*, joint, zone, out, gating_params, mech2_floors,
                     expected_min_valid_domains, level_config, allow_d7,
                     d6_admission=None):
    """规范化静态配置身份（v3.38 限定 B + v3.43 定点 B）。

    全部字段取自 joint.meta / 可信构造印记（trusted_consume 恒定产出）
    与集成输出中早退出口同样存在的键（reference_config/window_config）
    及调用侧静态显式配置——早期 fault / 合法中断出口同一真实静态配置
    身份不变。定点 B 增补：实际 D6 单向准入规范化内容（存在/缺失分
    列）、可信构造印记 zone_cfgs 快照与摘要、合并共享 window_config
    后实际生效的 M4 门控参数（保留候选标签）。
    """
    meta = joint.get("meta") or {}
    ref = out.get("reference_config") or {}
    cal = meta.get("calibration") or {}
    cfg = m6.validate_level_config(level_config)
    stamp = joint.get(wi.TRUSTED_STAMP_KEY) or {}
    ameta_eff = ((out.get("adapter_meta") or {}).get("gating_params"))
    return {
        # 1) 会话与区域
        "session_id": meta.get("session_id"),
        "zone": zone,
        # 2) ROI 与标定实际内容身份（roi_version 为 ROI 文件内容指纹；
        #    标定以 version + 实际内容 sha256 双重身份）
        "roi_version": meta.get("roi_version"),
        "calibration": {"version": cal.get("version"),
                        "sha256": cal.get("sha256")},
        # 3) 参考配置版本及内容摘要
        "reference_config": {"config_version": ref.get("config_version"),
                             "digest": ref.get("digest")},
        # 4) 实际共享窗口配置（规范化后实际生效值）
        "window_config": copy.deepcopy(out.get("window_config")),
        # 5) M4 门控参数：declared 与实际生效（合并共享 window_config
        #    后）双记录，保留候选标签（定点 B）
        "gating_params": {"declared": copy.deepcopy(gating_params),
                          "effective": copy.deepcopy(ameta_eff),
                          "candidate_test_labeled": (gating_params or {})
                          .get("candidate_test_labeled")},
        # 6) M5 静态下限配置与预期最少有效域门槛
        "mech2_floors": copy.deepcopy(mech2_floors),
        "expected_min_valid_domains": expected_min_valid_domains,
        # 7) M6 实际等级参数
        "level_config": {k: cfg[k] for k in
                         ("config_version", "caution_min", "high_min",
                          "confirm_windows")},
        # 8) D6 实际方向内容与准入上下文（joint 派生 digest）+ 实际单向
        #    准入规范化内容（定点 B：digest 仅绑定向量+版本，不等同准入
        #    证据；存在/缺失分列）
        "d6_direction_digest": wi.direction_config_digest(joint, zone),
        "d6_admission": copy.deepcopy(d6_admission)
        if d6_admission is not None else {"present": False},
        # 8b) 可信构造印记中的实际静态区域配置快照与摘要（定点 B）
        "zone_cfgs": {"digest": stamp.get("zone_cfgs_digest"),
                      "snapshot": copy.deepcopy(
                          stamp.get("zone_cfgs_snapshot"))},
        # 9) D7 候选开关
        "allow_d7_candidate": allow_d7 is True,
        # 10) 相关模块、规则版本
        "rules_config_version": cr.RULES_CONFIG_VERSION,
        "module_versions": {"explain": EXPLAIN_MODULE_VERSION,
                              "integration": wi.INTEGRATION_VERSION,
                              "aggregation": m5.AGGREGATE_VERSION,
                              "level": m6.LEVEL_RULE_MODULE_VERSION},
    }


def static_identity_digest(identity):
    """静态配置身份的稳定 SHA-256 内容摘要（同一真实配置多窗恒定）。"""
    return _sha256_canonical(identity)


# =========================================================================
# 同一次可信上下文封存快照（seal，限定 A1：来源绑定方案）
# =========================================================================
_SEAL_KEYS = ("joint", "loaded", "out", "m5_result", "m6_result")


def seal_payload(*, joint, loaded, out, m5_result, m6_result):
    """对同一次真实链路的五元组生成封存指纹（调用侧不得选择性提交：
    组装入口对每一键重新计算 SHA-256 并与 seal 严格比对）。

    本函数为模块内部可信入口（ExplainContext 使用）；测试/诊断在同进程
    内可经此生成 seal 后故意污染输入，验证组装入口的指纹绑定拒绝。
    防的是普通错误调用、跨窗拼接与外部字典污染（同进程恶意伪造不属
    本授权范围）。
    """
    parts = {"joint": joint, "loaded": loaded, "out": out,
             "m5_result": m5_result, "m6_result": m6_result}
    return {k: _sha256_canonical(v) for k, v in parts.items()}


def _check_seal(*, seal, joint, loaded, out, m5_result, m6_result):
    """五元组逐键指纹与 seal 比对（任一不符即结构化拒绝）。"""
    if not isinstance(seal, dict):
        raise ExplainError("seal_missing: 组装入口须携带同一次可信上下文"
                           "封存快照（seal），禁止无封存的任意外部字典"
                           "组装（来源绑定方案，限定 A1）")
    parts = {"joint": joint, "loaded": loaded, "out": out,
             "m5_result": m5_result, "m6_result": m6_result}
    mismatched = []
    for k in _SEAL_KEYS:
        try:
            cur = _sha256_canonical(parts[k])
        except (TypeError, ValueError):
            # 非规范可序列化内容（NaN/Inf/不可冻结对象）不可能与可信
            # 封存快照一致：结构化拒绝，不透出原生序列化异常
            cur = None
        if cur is None or seal.get(k) != cur:
            mismatched.append(k)
    mismatched = sorted(mismatched)
    if mismatched:
        raise ExplainError(
            "seal_mismatch: 组装输入与同一次可信上下文封存快照不符（"
            + ",".join(mismatched) + "）——外部字典替换/跨窗拼接/污染"
            "载荷不得成为可发布结果（限定 A1）")


# =========================================================================
# 一致性核验（独立组装入口的必需核验；ExplainContext 在有状态消费前
# 预先执行，避免消费后才发现矛盾）
# =========================================================================
def _verify_inputs(*, joint, loaded, out, m5_result, m6_result,
                   level_config=None):
    """返回结构化不一致原因列表（空 = 核验通过）。"""
    reasons = []

    def _bad(msg):
        reasons.append(msg)

    # ---- 集成输出本体 ----------------------------------------------------
    if not isinstance(out, dict):
        return ["integration_out_invalid: 集成输出须为字典"]
    if out.get("integration_state") != "integrated":
        _bad(f"integration_rejected: integration_state="
             f"{out.get('integration_state')!r}（集成拒绝/错配结果不得生成"
             "解释载荷，禁止伪造窗口身份）")
        return reasons
    if out.get("raw_gate_state") not in _GATE_STATES \
            or out.get("output_state") not in _GATE_STATES:
        _bad(f"gate_state_invalid: raw={out.get('raw_gate_state')!r}/"
             f"state={out.get('output_state')!r}")
    if out.get("candidate_only") is not True:
        _bad("candidate_only_contract: candidate_only 须为严格 True")
    if out.get("formal_scoring_permitted") is not False:
        _bad("formal_contract: formal_scoring_permitted 须为严格 False")
    if out.get("csi") is not None or out.get("level") is not None:
        _bad("formal_output_leak: 集成输出 csi/level 须为 None")

    # ---- joint/loaded 可信来源复核（独立组装入口不凭裸 echo 可信）------
    if not isinstance(joint, dict) or not isinstance(loaded, dict):
        _bad("joint_loaded_invalid: joint/loaded 须为 trusted_consume 实际"
             "构造输出（字典）")
        return reasons
    for tag, fn in (("trusted_stamp", wi._verify_trusted_stamp),
                    ("loaded_joint_binding",
                     lambda j: wi.verify_loaded_joint_binding(loaded, j)),
                    ("loaded_payload", lambda j: wi._verify_loaded_payload(
                        loaded, j))):
        try:
            errs = fn(joint)
        except (TypeError, ValueError) as e:
            errs = [f"{tag}_error: {e}"]
        for e in errs:
            _bad(f"{tag}: {e}")

    # ---- 身份回声 ↔ 实际产物 --------------------------------------------
    meta = joint.get("meta") or {}
    echo = out.get("identity_echo") or {}
    win = out.get("window") or {}
    ident = echo.get("identity") or {}
    if not _is_finite_num(ident.get("fps")) or ident.get("fps") <= 0:
        _bad("identity_fps_invalid: 身份 fps 非法")
    elif meta.get("fps") is not None and ident["fps"] != meta.get("fps"):
        _bad("identity_fps_mismatch: 身份 fps 与 joint.meta 实际消费 fps"
             " 不符")
    if ident.get("session_id") != meta.get("session_id"):
        _bad("identity_session_mismatch: 身份会话与 joint.meta 实际消费"
             "会话不符（禁止跨会话消费）")
    dyn = (joint.get("dynamic_digest") or {}).get("windows") or []
    # M2 提前出口无顶层窗口快照：以身份绑定的完整窗口核验实际动态窗口
    win_ref = win if isinstance(win.get("index"), int) else ident.get(
        "window")
    idx = win_ref.get("index") if isinstance(win_ref, dict) else None
    if not isinstance(idx, int) or isinstance(idx, bool) \
            or not (0 <= idx < len(dyn)):
        _bad(f"window_index_invalid: {idx!r}（超出实际窗口范围）")
    else:
        dw = dyn[idx]
        if not isinstance(win_ref, dict) or (win_ref.get("frame_start"),
                                              win_ref.get("frame_end")) != (
                dw.get("frame_start"), dw.get("frame_end")):
            _bad("window_boundary_mismatch: 输出/身份窗口边界与实际动态"
                 "窗口不符（旧窗/错配窗口不得组装）")
        if echo.get("window_index") != idx:
            _bad("echo_window_mismatch: 身份回声窗口索引与输出窗口不一致")

    # ---- 两键快照与真实窗口产物及可信显式配置严格绑定 -------------------
    # fault / gating=None 等提前出口不得绕过 M5/M6 成对核验（限定 A1）：
    # adapter 未执行的出口跳过快照核验段，但继续执行下方成对语义核验。
    gating = out.get("gating")
    snap = out.get("indicator_states_snapshot")
    ameta = out.get("adapter_meta")
    if gating is None:
        if snap is not None or ameta is not None:
            _bad("snapshot_without_gating: adapter 未执行的出口（M2 提前"
                 "返回）不得携带指标快照（禁止伪造空指标快照）")
    else:
        # gating 与顶层集成结果同源一致（真实 gating 替换反例防线）：
        # 外部字典替换 gating（不同窗口/不同分支）必然与 out 顶层矛盾
        if gating.get("output_state") != out.get("output_state"):
            _bad("gating_state_mismatch: gating.output_state 与集成输出"
                 "顶层门控态不一致（真实 gating 替换/拼接载荷）")
        if copy.deepcopy(gating.get("applicable")) != copy.deepcopy(
                out.get("applicable")):
            _bad("gating_applicable_mismatch: gating.applicable 与集成"
                 "输出适用集不一致（拼接载荷）")
        if copy.deepcopy(gating.get("critical")) != copy.deepcopy(
                out.get("critical")):
            _bad("gating_critical_mismatch: gating.critical 与集成输出"
                 "关键集不一致（拼接载荷）")
    if gating is not None and (
            not isinstance(snap, dict) or not all(
                d in snap for d in cr.SCORING_DOMAINS)):
        _bad("indicator_states_invalid: 指标状态快照缺失/非完整"
             f"（须含 {cr.SCORING_DOMAINS}）")
    if gating is not None and not isinstance(ameta, dict):
        _bad("adapter_meta_invalid: adapter 元数据快照缺失/非法")
    if gating is not None and isinstance(ameta, dict):
        aw = ameta.get("window") or {}
        if (aw.get("frame_start"), aw.get("frame_end")) != (
                win.get("frame_start"), win.get("frame_end")):
            _bad("adapter_window_mismatch: adapter_meta 窗口帧区间与输出"
                 "窗口不一致（两键快照须与真实窗口产物严格绑定）")
        if ameta.get("zone") != ident.get("zone_id"):
            _bad("adapter_zone_mismatch: adapter_meta 区域与身份绑定区域"
                 "不一致")
        if ameta.get("session_id") != ident.get("session_id"):
            _bad("adapter_session_mismatch: adapter_meta 会话与身份绑定"
                 "会话不一致")

    # ---- 集合结构一致性（V_score ⊆ V ⊆ A；关键有效域不得缺席 V_score）------
    ap_s = set(out.get("applicable") or [])
    v_s = set(out.get("raw_valid_set") or [])
    vs_s = set(out.get("V_score") or [])
    cr_s = set(out.get("critical") or [])
    if not (vs_s <= v_s <= ap_s):
        _bad("domain_sets_inconsistent: V_score ⊆ V ⊆ A 结构矛盾"
             "（拼接/剥离载荷，禁止组装）")
    if not cr_s <= ap_s:
        _bad("critical_not_in_applicable: critical ⊆ A 结构矛盾"
             "（拼接载荷，禁止组装）")
    fq_eligible = (out.get("final_qualification") or {}).get(
        "candidate_scoring_eligible") is True
    if fq_eligible and not cr_s <= vs_s:
        _bad("critical_missing_in_vscore: 自报候选资格成立但关键域缺席"
             " V_score（结构矛盾拼接，禁止组装；usable=false 等资格"
             "剥夺场景不触发本核验）")

    # ---- M5/M6 与同一集成输出的成对关系（None = 消费前预核验，跳过）------
    if m5_result is None and m6_result is None:
        return reasons
    gate_early = out.get("raw_gate_state") in ("fault", "unavailable")
    if not isinstance(m5_result, dict):
        _bad("m5_invalid: M5 结果须为字典（实际 aggregate_candidate"
             " 输出）")
    else:
        # M5 对 fault/unavailable 出口合法地产出全 None 载荷（已验收
        # M5 行为）：回声存在才比对；提前出口回声缺失属合法
        m5e = m5_result.get("identity_echo")
        if m5e is not None and copy.deepcopy(m5e) != copy.deepcopy(
                out.get("identity_echo")):
            _bad("m5_identity_mismatch: M5 身份回声与集成输出不一致"
                 "（非同一实际窗口结果）")
        m5w = m5_result.get("window")
        if m5w and win_ref and copy.deepcopy(m5w) != copy.deepcopy(
                win_ref):
            _bad("m5_window_mismatch: M5 窗口快照与身份绑定窗口不一致"
                 "（错配窗口不得组装）")
        ge = ((gating or {}).get("trigger_evidence") or {}).get(
            "mechanism3")
        ex = (m5_result.get("existing_evidence") or {}).get("mechanism3")
        if ex is not None and copy.deepcopy(ex) != copy.deepcopy(ge):
            _bad("m5_evidence_pollution: M5 既有机制 3 证据与 M4 实际"
                 "触发证据不一致（拼接/污染证据，禁止成为可信提示依据）")
        if (m5_result.get("existing_evidence") or {}).get(
                "density_hint") is not None and copy.deepcopy(
                m5_result["existing_evidence"].get("density_hint")) != \
                copy.deepcopy((gating or {}).get("density_hint")):
            _bad("m5_hint_pollution: M5 透传 density_hint 与 M4 实际字段"
                 "不一致（拼接证据，拒绝组装）")
        # 提前 fault/unavailable 出口 ⇒ 合法 M5 必须未聚合（机制 1 优先）：
        # 提前出口拼接正常聚合结果即结构矛盾（限定 A1/A4-7）
        if gate_early and m5_result.get("aggregate_state") == "aggregated":
            _bad("early_exit_aggregated_pollution: fault/unavailable 提前"
                 "出口不得拼接聚合成功的 M5 结果（结构矛盾，禁止组装）")
    if not isinstance(m6_result, dict):
        _bad("m6_invalid: M6 结果须为字典（实际 LevelTracker.consume"
             " 输出）")
    else:
        wt = m6_result.get("window") or {}
        if wt and win_ref and (wt.get("index"), wt.get("frame_start"),
                               wt.get("frame_end")) != (
                win_ref.get("index"), win_ref.get("frame_start"),
                win_ref.get("frame_end")):
            _bad("m6_window_mismatch: M6 窗口留痕与身份绑定窗口不一致"
                 "（错配窗口不得组装）")
        if gate_early and m6_result.get("evaluation_state") in \
                _M6_CURRENT_STATES:
            _bad("early_exit_current_pollution: fault/unavailable 提前"
                 "出口不得拼接 M6 当前有效结果（结构矛盾，禁止组装）")
    # ---- 当前发布成对核验（v3.43 定点 A：正常当前发布的必要核验）------
    if isinstance(m5_result, dict) \
            and m5_result.get("aggregate_state") == "aggregated" \
            and isinstance(m6_result, dict):
        # 1) M5/M6 具备完整实际身份与窗口留痕
        if not gate_early and m5_result.get("identity_echo") is None:
            _bad("m5_identity_missing: 正常发布路径 M5 必须具备完整实际"
                 "身份回声（无回声不得进入当前发布）")
        if not m6_result.get("window"):
            _bad("m6_window_trace_missing: M6 必须具备实际窗口留痕")
        # 2) M6 candidate_csi 等于实际 M5 adjusted
        cur = m6_result.get("evaluation_state") in _M6_CURRENT_STATES
        adj = m5_result.get("csi_adjusted_candidate")
        cc = m6_result.get("candidate_csi")
        if cur and cc != adj:
            _bad(f"m6_candidate_mismatch: M6 candidate_csi={cc!r} 与 M5 "
                 f"adjusted={adj!r} 不符（等级只能来源于实际成对消费）")
        # 3) base/adjusted 合法有限且 base ≤ adjusted
        base = m5_result.get("csi_base_candidate")
        if not _is_finite_num(base) or not _is_finite_num(adj) \
                or float(base) > float(adj) + 1e-9:
            _bad(f"m5_score_invalid: base={base!r}/adjusted={adj!r} 须为"
                 "合法有限数且 base ≤ adjusted（重算/拼接分值不得发布）")
        # 4) 等级与确认状态仅来源于实际跟踪器
        lc = m6_result.get("level_candidate")
        if cur:
            if level_config is not None and _is_finite_num(adj) \
                    and lc != m6.map_level(adj, level_config):
                _bad(f"m6_level_mismatch: level_candidate={lc!r} 与实际 "
                     "adjusted 映射不符（不得伪造等级）")
            conf = m6_result.get("confirmation") or {}
            if conf.get("state") == "confirmed" \
                    and m6_result.get("confirmed_level_candidate") != lc:
                _bad("m6_confirmation_mismatch: 已确认等级与瞬时候选等级"
                     "不一致（确认状态不得脱离实际跟踪器）")
        else:
            if cc is not None:
                _bad("m6_current_leak: 非当前有效状态（rejected/"
                     "interrupted）不得携带 candidate_csi 当前分值")
            if lc is not None:
                _bad("m6_level_leak: 非当前有效状态不得携带 level_candidate"
                     "（旧窗/中断不得伪装当前等级）")
    return reasons


def _verify_mechanism3(out, joint, m5_result, m6_result, win, ident, *,
                       gating_params=None):
    """机制 3 既有真实证据的同源核验（M7 不重新生成密度触发证据）。

    限定 A2 补强：显式已启用可信候选线（gating_params 有限阈值且
    candidate_test_labeled）与触发证据 threshold 对账、实际 density
    严格大于候选线、fired/density_valid/单位严格一致、缺少实际 M1
    峰值不得自动视为核验通过、M6 rejected 结构化状态判定（不依靠
    rejection_reasons 字符串匹配）。

    返回 (evidence_checked, recommended, checks, note)：recommended 三
    层映射（§2.2）：A1/A2 分支（critical_domain_not_valid，允许 M6
    interrupted 时独立可靠提示）与 B 型（computable/partial 仅 fired
    且 M6 当前有效）核验全部通过 → True；B2 分支保守暂不发布；无实测
    映射分支保守不发布；任何核验未通过 → False。
    """
    gating = out.get("gating") or {}
    m3ev = (gating.get("trigger_evidence") or {}).get("mechanism3")
    fired = isinstance(m3ev, dict) and m3ev.get("fired") is True
    if not fired:
        return False, False, {}, ("无机制 3 实际触发证据：人工核查提示"
                                  "关闭（不从候选综合分值或 high 等级"
                                  "反向生成异常提示）")
    ameta = out.get("adapter_meta") or {}
    aw = ameta.get("window") or {}
    snap = out.get("indicator_states_snapshot") or {}
    d1s = snap.get("D1") or {}
    scores = (out.get("scores") or {}).get("scores") or {}
    d1_score = scores.get("D1") or {}
    wc = out.get("window_config") or {}
    cal = ameta.get("calibration") or {}
    raw_state = out.get("raw_gate_state")
    idx = win.get("index")
    wd = None
    try:
        wd = ((joint.get("windows") or [])[idx].get("window_density")
              or {}).get(ident.get("zone_id"))
    except (IndexError, TypeError, AttributeError):
        wd = None
    cov = aw.get("valid_frame_coverage")
    density = m3ev.get("density")
    d1_adapter = d1s.get("value")
    # ---- 显式已启用的可信候选线（限定 A2：实际候选配置对账）----------
    gp = gating_params or {}
    trusted_line = gp.get("high_density_threshold")
    line_enabled = _is_finite_num(trusted_line) and \
        gp.get("candidate_test_labeled") is True
    threshold = m3ev.get("threshold")
    wd_peak = (wd or {}).get("peak_per_m2")
    checks = {
        "usable_strict_true": aw.get("usable") is True,
        "coverage_finite_meets_shared_threshold": _is_finite_num(cov)
        and cov >= wc.get("coverage_min"),
        "calibration_valid": cal.get("valid") is True,
        "d1_in_raw_valid_set": "D1" in (out.get("raw_valid_set") or []),
        "d1_observation_reliable_not_degraded":
            d1s.get("status") == "valid",
        "candidate_line_explicitly_enabled": line_enabled is True,
        "threshold_matches_trusted_line": line_enabled is True
        and _is_finite_num(threshold)
        and float(threshold) == float(trusted_line),
        "density_strictly_above_line": line_enabled is True
        and _is_finite_num(density)
        and float(density) > float(trusted_line),
        "fired_and_density_valid_strict":
            m3ev.get("fired") is True
            and m3ev.get("density_valid") is True,
        "unit_matches_domain_unit":
            m3ev.get("unit") == cr.DOMAIN_UNITS.get("D1"),
        "density_matches_adapter_d1":
            _is_finite_num(density) and _is_finite_num(d1_adapter)
            and float(density) == float(d1_adapter),
        "density_matches_m1_window_density":
            _is_finite_num(density) and wd is not None
            and _is_finite_num(wd_peak)
            and float(density) == float(wd_peak),
        "density_matches_scored_raw":
            d1_score.get("missing") is not False
            or not _is_finite_num(d1_score.get("raw"))
            or (_is_finite_num(density)
                and float(density) == float(d1_score["raw"])),
        "cross_layer_evidence_consistent":
            ((m5_result.get("existing_evidence") or {}).get("mechanism3")
             is None or copy.deepcopy(
                 (m5_result.get("existing_evidence") or {})
                 .get("mechanism3")) == copy.deepcopy(m3ev)),
        "m6_not_rejected_structured":
            m6_result.get("evaluation_state") != "rejected",
    }
    failed = sorted(k for k, v in checks.items() if v is not True)
    reason = gating.get("reason")
    m6_state = m6_result.get("evaluation_state")
    if failed:
        return True, False, checks, ("机制 3 实际触发证据存在，但 M7 独立"
                                     "核验未通过（" + ",".join(failed)
                                     + "）：保守不发布人工核查提示")
    if reason == "critical_domain_not_valid":
        # A1/A2：允许真实当窗关键域缺失、M5 合法不聚合、M6 对应中断
        # （interrupted）时的独立可靠提示；rejected 已被结构化核验拦截
        return True, True, checks, ("机制 3 即时人工核查提示（A1/A2 分支："
                                    "可靠 D1 异常证据 ∧ 全局质量合格 ∧ "
                                    "可信候选线对账通过，其他关键域缺失"
                                    "导致不能聚合；不等普通等级确认，"
                                    "M3 分值未产生时不虚构分值对账，"
                                    "不提升 debug_evidence）")
    if raw_state in ("computable", "partial"):
        if m6_state not in _M6_CURRENT_STATES:
            return True, False, checks, ("B 型要求 M6 当前有效（evaluation_"
                                         "state ∈ evaluated/"
                                         "idempotent_replay）：当前状态为 "
                                         f"{m6_state!r}，不发布可信提示")
        return True, True, checks, ("机制 3 即时人工核查提示（B 型：仅"
                                    "fired 证据、经全部核验且 M6 当前有效；"
                                    "density_hint 未产生保持 null 不吞"
                                    "证据；不等普通等级确认）")
    if reason == "insufficient_valid_domains":
        return True, False, checks, ("B2 保守策略：M4 原始有效域不足"
                                     "（insufficient_valid_domains），仅"
                                     "fired、无 density_hint，保守暂不"
                                     "发布，待会签策略")
    return True, False, checks, ("该 M4 分支（empty_valid_set / "
                                 "unmatched_computable_conditions）无实测"
                                 "映射（静态源码分析范围），保守不发布")


# =========================================================================
# 逐域解释（§五.D）
# =========================================================================
_PENDING_SCORE_DOMAINS = ("D2", "D5")   # 合同：生产未接入，恒 pending


def _local_eligibility(state, adapter_status, adapter_reason):
    """局部展示资格保守派生（adapter 不生产 local_eligible，M7 依据
    真实局部观测与已会签展示语义派生；禁止等同 V/scoring_eligible）。"""
    if state == "pending":
        return False, ("生产未接入（合同 pending 语义），保守关闭展示"
                       "资格")
    if state == "not_applicable":
        return False, "结构不适用（M2），无可展示局部观测"
    if state == "config_not_ready":
        return False, ("配置未就绪（M2），无真实原始证据，保守关闭展示"
                       "资格")
    if adapter_status == "valid":
        return True, "原始值真实有效（adapter valid），可局部展示"
    if adapter_status == "degraded":
        return True, ("可靠下界口径（degraded）可展示，但不进入 "
                      "V/V_score")
    return False, (adapter_reason or "无真实原始证据（missing/未知），"
                   "保守关闭展示资格并明确缺失原因")


def _domain_record(d, *, out, joint, gating, applicable, not_ready,
                   snap, ameta, m5_result):
    """单域解释记录：原始指标及单位、三层资格、INMV、归一化快照、
    三层原因（数值全部直读实际产物，不重新计算）。"""
    st = (snap or {}).get(d) or {}
    scores_map = (out.get("scores") or {}).get("scores") or {}
    sc = scores_map.get(d)              # M3 实际评分记录（可能缺失）
    g_missing = {m.get("domain"): m.get("reason")
                 for m in (gating or {}).get("missing") or []}
    g_degraded = {m.get("domain"): m for m in (gating or {}).get(
        "degraded") or []}
    adapter_status = st.get("status")
    in_a = d in applicable

    # ---- state（已会签措辞；raw computable ≠ 最终可评估）-----------------
    # D2/D5 生产未接入：仅在 adapter 实际执行（存在真实原始观测状态）时
    # 标 pending；M2/fault 提前出口（adapter 未执行）随结构走 not_applicable
    if not in_a:
        state = "not_applicable"
    elif d in _PENDING_SCORE_DOMAINS and adapter_status is not None:
        state = "pending"          # D2/D5 恒 pending，不产出分值
    elif d in not_ready:
        state = "config_not_ready"
    elif adapter_status == "degraded" or d in g_degraded:
        state = "degraded"
    elif adapter_status == "valid":
        state = "valid"
    else:
        state = "missing"

    local_ok, local_reason = _local_eligibility(state, adapter_status,
                                                st.get("reason"))
    unit = st.get("unit") or cr.DOMAIN_UNITS.get(d)

    # ---- 三层原因 ---------------------------------------------------------
    app_reason = None
    if not in_a:
        app_reason = "not_applicable（M2 结构不适用）"
    elif d in not_ready:
        app_reason = not_ready[d]
    qual_reason = st.get("reason")
    if state == "pending" and qual_reason is None:
        qual_reason = "D2/D5 生产未接入（合同 pending 语义），不产出分值"
    if d in g_degraded and qual_reason is None:
        qual_reason = (g_degraded[d].get("reason")
                       or "partial_exclusion_lower_bound")
    if (ameta or {}).get("window", {}).get("usable") is False \
            and state != "not_applicable":
        qual_reason = (qual_reason + "；" if qual_reason else "") + \
            "窗口不可用（usable=false），全部域评分资格被剥夺"
    norm_reason = (sc or {}).get("reason") if (sc or {}).get(
        "missing") else None

    # ---- 原始指标块（按域分列，峰值/成分/参考速度等口径完整保留）----------
    raw = {"unit": unit, "samples": st.get("samples")}
    idx = (out.get("window") or {}).get("index")
    zone = ((out.get("identity_echo") or {}).get("identity") or {}).get(
        "zone_id")
    wd = None
    try:
        wd = ((joint.get("windows") or [])[idx].get("window_density")
              or {}).get(zone)
    except (IndexError, TypeError, AttributeError):
        wd = None
    if d == "D1":
        # peak_per_m2 为评分主标量；mean 仅实际存在时辅助展示
        raw.update({"peak_per_m2": st.get("value"),
                    "mean_per_m2": (wd or {}).get("mean_per_m2"),
                    "mean_note": ("mean 仅在实际存在时辅助展示，不参与"
                                  "归一化")})
    elif d == "D3":
        comps = {}
        if sc and not sc.get("missing"):
            scomps = ((sc.get("snapshot") or {}).get("components") or {})
            for c in ("N_stag", "growth_per_s"):
                cc = scomps.get(c) or {}
                comps[c] = {"raw": cc.get("raw"), "unit": cc.get("unit"),
                            "normalized_0_1": cc.get("normalized"),
                            "weight": cc.get("weight"),
                            "reference_bounds": cc.get("reference_bounds")}
        else:
            comps = {c: {"raw": (st.get("components") or {}).get(c),
                         "unit": cr.DOMAIN_UNITS.get(c),
                         "normalized_0_1": None, "weight": None,
                         "reference_bounds": None}
                     for c in ("N_stag", "growth_per_s")}
            for c in ("N_stag", "growth_per_s"):
                if (sc or {}).get("snapshot") and c in (
                        (sc.get("snapshot") or {}).get("components") or {}):
                    cc = sc["snapshot"]["components"][c]
                    comps[c] = {"raw": cc.get("raw"),
                                "unit": cc.get("unit"),
                                "normalized_0_1": cc.get("normalized"),
                                "weight": cc.get("weight"),
                                "reference_bounds": cc.get(
                                    "reference_bounds")}
        raw.update({"components": comps,
                    "domain_score_0_100": (sc or {}).get("score"),
                    "single_denominator_seat": True,
                    "note": ("D3 两成分只占一个聚合分母席位；缺成分走 M3 "
                             "保守 missing 规则（整体 missing，不按 0 "
                             "计）")})
    elif d == "D4":
        mu = ((sc or {}).get("snapshot") or {}).get("mu")
        dev = None
        if sc and not sc.get("missing") and _is_finite_num(
                sc.get("normalized")):
            dev = sc["normalized"] / 100.0   # 由实际归一化值换算，非重算
        raw.update({"person_median_mps": st.get("value"),
                    "phase_reference_mps": mu,
                    "deviation_ratio_0_1": dev,
                    "note": ("速度、阶段参考速度与偏离率分列；偏离率由"
                             "实际 M3 归一化值换算（未重新计算）")})
    elif d == "D6":
        raw.update({"reverse_ratio": st.get("value"),
                    "dimensionless": True,
                    "note": "逆向比例为无量纲口径（界 [0,1]）"})
    elif d == "D7":
        d7o = (ameta or {}).get("d7_online")
        raw.update({"median_lower_bound_s": st.get("value"),
                    "wiring": ("explicit_candidate" if d7o else
                               "default_pending"),
                    "online_stats": copy.deepcopy(d7o),
                    "note": ("默认入口保守 pending（dwell_online_basis_"
                             "pending）；显式候选接线时在线统计为实际"
                             "留痕")})
    elif d == "D2":
        raw.update({"q_in_out_confirmed_per_s": st.get("value"),
                    "note": "D2 保持 pending（未接入生产），不产出分值"})
    elif d == "D5":
        raw.update({"resultant_R": st.get("value"),
                    "note": "D5 保持 pending（未接入生产），不产出分值"})

    inmv = (sc or {}).get("score") if (sc and sc.get("missing") is False) \
        else None
    # 限定 C2：scoring_eligible 恒为严格布尔（未评估/未知 → False），
    # 禁止以 null 冒充已会签合法布尔；未知语义经候选扩展字段
    # scoring_eligible_known 独立表达（adapter 原始层是否实际生产）
    raw_se = st.get("scoring_eligible")
    se_known = raw_se is True or raw_se is False
    return {"dim": d,
            "state": state,
            "raw": raw,
            "local_eligible": local_ok,
            "local_eligible_reason": local_reason,
            "scoring_eligible": raw_se is True,
            "scoring_eligible_known": se_known,
            "scoring_eligible_note": ("adapter 原始层资格留痕（严格布尔；"
                                      "false/未知不等同最终评分资格 "
                                      "V_score；未知经 scoring_eligible_"
                                      "known 独立表达，候选扩展）"),
            "raw_gate_eligible": d in (out.get("raw_valid_set") or []),
            "final_scoring_eligible": d in (out.get("V_score") or []),
            "is_critical": d in (out.get("critical") or []),
            "inmv": inmv,
            "normalization": copy.deepcopy((sc or {}).get("snapshot")),
            "reasons": {"applicability": app_reason,
                        "quality": qual_reason,
                        "normalization": norm_reason}}


# =========================================================================
# 只读组装（独立组装入口：限可信执行上下文，含完整一致性核验）
# =========================================================================
def _assemble_explanation(*, joint, loaded, integration_out, m5_result,
                          m6_result, revision, generated_at,
                          gating_params=None, allow_d7_candidate=False,
                          window_index=None, seal=None, mech2_floors=None,
                          expected_min_valid_domains=None,
                          level_config=None, d6_admission=None):
    """M7 候选解释结果只读组装（schema `csi-result-candidate/0.2`）。

    **内部受控实现（v3.43 定点 A）：唯一可信生产发布入口为
    `ExplainContext.consume`**；本函数与 `seal_payload` 仅供模块内部
    及负例诊断测试使用——SHA-256 内容一致性不能独立证明真实执行来
    源，外部任意中间字典不得经自封存成为可发布结果。生产发布必须经
    Context 实际执行完整链路（trusted_consume → integrate_window →
    预核验 → 静态身份比对 → aggregate_candidate → 临时跟踪器试消费 →
    本组装 → 原子提交）。

    入参为同一次真实窗口链路的产物；本入口对中间结果做一致性核验
    （同源身份、配置绑定、两键快照绑定、跨层证据一致、成对发布核验、
    有限数值），任何不符显式 ExplainError，不生成伪造窗口载荷。数值
    一律透传实际产物精度，不二次舍入、不重算权重、不重跑等级确认。

    限定 A1 来源绑定：必须携带同一次可信上下文封存快照 `seal`
    （`seal_payload` 对五元组生成的 SHA-256 指纹），任一中间结果被
    替换/拼接即 seal_mismatch 显式拒绝。`level_config` 为静态配置
    身份必填项（M6 实际等级参数）；`mech2_floors` /
    `expected_min_valid_domains` 为 M5 静态身份组成。
    """
    # v3.43 定点 A：公共组装路径统一严格正整数 revision（拒绝
    # float 1.0 / 布尔 / 字符串，不静默截断）
    if isinstance(revision, bool) or not isinstance(revision, int):
        raise ExplainError(f"revision={revision!r} 非法（须为严格 int "
                           "正整数，拒绝 float 1.0/布尔/字符串）")
    rev = _strict_positive_int("revision", revision)
    gen = _strict_unix_time("generated_at", generated_at)
    if not isinstance(allow_d7_candidate, bool):
        raise ExplainError("allow_d7_candidate 须为严格布尔（普通入口"
                           "False 保守 pending / 显式候选接线 True）")
    if level_config is None:
        raise ExplainError("level_config_missing: 组装入口须提供 M6 实际"
                           "等级配置（统一静态配置身份组成，限定 B）")
    # 来源绑定先行：五元组指纹与封存快照严格比对（限定 A1）
    _check_seal(seal=seal, joint=joint, loaded=loaded,
                out=integration_out, m5_result=m5_result,
                m6_result=m6_result)
    reasons = _verify_inputs(joint=joint, loaded=loaded,
                             out=integration_out, m5_result=m5_result,
                             m6_result=m6_result, level_config=level_config)
    if reasons:
        raise ExplainError("；".join(reasons))

    out = integration_out
    joint = copy.deepcopy(joint)      # 输出与输入隔离
    meta = joint.get("meta") or {}
    echo = out.get("identity_echo") or {}
    ident = echo.get("identity") or {}
    zone = ident.get("zone_id")
    win = copy.deepcopy(out.get("window"))
    if not isinstance(win, dict):
        # M2 提前出口（region_config_missing/config_invalid）不携带窗口
        # 快照：窗口身份取自实际动态窗口产物（请求索引须显式提供）
        if isinstance(window_index, bool) \
                or not isinstance(window_index, int):
            raise ExplainError("window_index_invalid: M2 提前出口缺失窗口"
                               "快照，须显式提供请求窗口索引（严格整数）")
        dyn = (joint.get("dynamic_digest") or {}).get("windows") or []
        if not (0 <= window_index < len(dyn)):
            raise ExplainError(f"window_index_out_of_range: {window_index}"
                               f"（实际窗口范围 0..{len(dyn) - 1}）")
        dw0 = dyn[window_index]
        win = {"index": window_index,
               "frame_start": dw0.get("frame_start"),
               "frame_end": dw0.get("frame_end")}
    idx, fs, fe = win["index"], win["frame_start"], win["frame_end"]
    fps = _strict_finite("fps", meta.get("fps"), lo=1e-9)
    gating = copy.deepcopy(out.get("gating"))
    snap = copy.deepcopy(out.get("indicator_states_snapshot"))
    ameta = copy.deepcopy(out.get("adapter_meta"))
    fq = copy.deepcopy(out.get("final_qualification") or {})
    scores = copy.deepcopy(out.get("scores"))
    agg = copy.deepcopy(m5_result)
    lv = copy.deepcopy(m6_result)

    # ---- 身份与时间（时间身份沿用已会签口径：视频相对 + Unix 生成）------
    frame_status = loaded.get("frame_status") or {}
    last_valid = max((f for f, st in frame_status.items()
                      if st == "valid" and fs <= f <= fe), default=None)
    # last_valid 仅来自本窗口实际有效观测；缺失为 null，禁止复制末帧
    window_id = {"index": idx, "revision": rev,
                 "frame_start": fs, "frame_end": fe,
                 "start_ts": fs / fps, "end_ts": fe / fps,
                 "last_valid_frame": last_valid,
                 "last_valid_ts": None if last_valid is None
                 else last_valid / fps}
    wc = copy.deepcopy(out.get("window_config"))

    # ---- 窗口质量（adapter 未执行出口回退实际动态窗口产物）---------------
    if ameta is not None:
        qwin = ameta.get("window") or {}
        qcal = copy.deepcopy(ameta.get("calibration"))
    else:
        dw = ((joint.get("dynamic_digest") or {}).get("windows")
              or [])[idx]
        qwin = {"usable": dw.get("usable"),
                "valid_frame_coverage": dw.get("coverage")}
        qcal = copy.deepcopy(dw.get("calibration"))
    usable = qwin.get("usable")
    cal_valid = (qcal or {}).get("valid")

    # ---- 五态分列 ---------------------------------------------------------
    raw_gate = out.get("raw_gate_state")
    eligible = fq.get("candidate_scoring_eligible")
    if eligible is True:
        final_qual = "candidate_met"
    elif raw_gate == "fault":
        final_qual = "not_evaluable"
    elif ameta is None or usable is not True or cal_valid is not True:
        # 质量不可证/标定无效/窗口不可用：质量层不可评估
        final_qual = "not_evaluable"
    else:
        final_qual = "candidate_not_met"
    aggregate_state = agg.get("aggregate_state")
    evaluation_state = lv.get("evaluation_state")
    if raw_gate == "fault":
        status = "fault"
    elif aggregate_state == "aggregated" \
            and evaluation_state in _M6_CURRENT_STATES:
        status = "ok"
    else:
        status = "not_evaluable"

    # ---- 当前候选分值/等级发布规则（§B3；限定 C3 补强）-------------------
    # 当前发布同时要求：最终资格真实成立（candidate_scoring_eligible
    # 严格 True）∧ raw_gate 合法（computable/partial）∧ M5 真实聚合 ∧
    # M6 当前有效同源 ∧ 分值有限且实际一致（下方 _strict_finite）；
    # fault/rejected/失效时禁止发布当前评分、等级与当前确认建议
    current_ok = aggregate_state == "aggregated" \
        and evaluation_state in _M6_CURRENT_STATES \
        and eligible is True \
        and raw_gate in ("computable", "partial")
    base_pub = agg.get("csi_base_candidate") if current_ok else None
    adj_pub = agg.get("csi_adjusted_candidate") if current_ok else None
    for tag, v in (("csi_base_candidate", base_pub),
                   ("csi_adjusted_candidate", adj_pub)):
        if v is not None:
            _strict_finite(tag, v, 0.0, 100.0)
    level_pub = lv.get("level_candidate") if current_ok else None
    confirmed_pub = lv.get("confirmed_level_candidate") if current_ok \
        else None

    # ---- 域集合（仅 D1–D7；D8 独立诊断）----------------------------------
    domain_sets = {"A": copy.deepcopy(out.get("applicable") or []),
                   "V": copy.deepcopy(out.get("raw_valid_set") or []),
                   "V_score": copy.deepcopy(out.get("V_score") or []),
                   "critical": copy.deepcopy(out.get("critical") or [])}
    for tag, s in domain_sets.items():
        if any(d not in cr.SCORING_DOMAINS for d in s):
            raise ExplainError(f"domain_sets.{tag} 含 D1–D7 以外成员"
                               "（D8 不得进入评分集合）")

    # ---- 逐域解释 ---------------------------------------------------------
    app_map = ((meta.get("csi_applicability") or {}).get(zone)) or {}
    not_ready = {e.get("domain"): e.get("reason")
                 for e in app_map.get("config_not_ready") or []}
    applicable = domain_sets["A"]
    metrics = [_domain_record(d, out=out, joint=joint, gating=gating,
                              applicable=applicable, not_ready=not_ready,
                              snap=snap, ameta=ameta, m5_result=agg)
               for d in cr.SCORING_DOMAINS]
    diagnostics = []
    if ameta is not None:
        d8 = copy.deepcopy(ameta.get("d8"))
        if isinstance(d8, dict):
            d8["dim"] = "D8"
            d8["note"] = ("D8 恒 diagnostic_only：不入 A/V/V_score，不参与"
                          " denominator 与任何聚合")
            diagnostics.append(d8)

    # ---- 机制 3 三层分列与经核验 human_review -----------------------------
    evidence_checked, hr_recommended, checks, hr_note = _verify_mechanism3(
        out, joint, agg, lv, win, ident, gating_params=gating_params)

    # ---- 机制 2 完整透传（未评估/未聚合不声称已施加约束）-------------------
    mechanism2 = copy.deepcopy(agg.get("mechanism2"))

    # ---- 统一静态配置身份（限定 B：与上下文绑定同一 `_static_identity`
    # 规范化来源 + 稳定 SHA-256 内容摘要；scope 仍由 Web 服务端生成）------
    sid = _static_identity(
        joint=joint, zone=zone, out=out, gating_params=gating_params,
        mech2_floors=mech2_floors,
        expected_min_valid_domains=expected_min_valid_domains,
        level_config=level_config, allow_d7=allow_d7_candidate,
        d6_admission=d6_admission)
    sid_digest = static_identity_digest(sid)
    m2s = mechanism2.get("config_snapshot") or {}
    md_cfg = meta.get("main_direction_config") or {}
    d7o = (ameta or {}).get("d7_online")
    config_identity = {
        # 同一规范化静态身份对象（完整十项）与其稳定内容摘要
        "static_identity": copy.deepcopy(sid),
        "static_identity_digest": sid_digest,
        # 便捷扁平视图（值全部取自同一 static_identity 来源）
        "roi_version": sid["roi_version"],
        "calibration": {**sid["calibration"],
                        "raw_version": (meta.get("calibration") or {}).get(
                            "raw_version")},
        "reference_config": copy.deepcopy(sid["reference_config"]),
        "gating_params": {"declared": copy.deepcopy(gating_params),
                          "effective": copy.deepcopy(
                              (ameta or {}).get("gating_params")),
                          "candidate_test_labeled": (gating_params or {})
                          .get("candidate_test_labeled")},
        "mechanism2": {"enabled": mechanism2.get("enabled") is True,
                       "config_version": mechanism2.get("config_version"),
                       "static_lines": {d: {"trigger_normalized_min":
                                            l.get("trigger_normalized_min"),
                                            "floor": l.get("floor")}
                                        for d, l in (m2s.get("lines")
                                                     or {}).items()
                                        if isinstance(l, dict)}
                       if mechanism2.get("enabled") is True else None},
        "level_config": copy.deepcopy(sid["level_config"]),
        "d6_direction": {"direction_config_digest":
                         sid["d6_direction_digest"],
                         "main_direction_version": (md_cfg.get("versions")
                                                    or {}).get(zone),
                         "note": copy.deepcopy(out.get("d6_note"))},
        "d7_candidate": {"allow_d7_candidate": allow_d7_candidate,
                         "stats_config_version": (d7o or {}).get(
                             "config_version") if isinstance(d7o, dict)
                         else None},
        "window_config": copy.deepcopy(sid["window_config"]),
        "rules_config_version": sid["rules_config_version"],
        "module_versions": copy.deepcopy(sid["module_versions"]),
        "integration_version": out.get("integration_version"),
        "scope_note": ("scope 仍由 Web 服务端生成；本摘要为候选扩展载荷"
                       "附加静态身份，不改变已会签 scope 三项配置身份"
                       "（config_version/rules_config_version/"
                       "window_config）定义"),
    }

    # ---- 组装结果（数据身份固定块严格沿用已会签 Web v0.3 字段）-----------
    result = {
        "schema_version": EXPLAIN_SCHEMA_VERSION,
        "contract_version": EXPLAIN_CONTRACT_VERSION,
        "explain_module_version": EXPLAIN_MODULE_VERSION,
        "status": status,
        # v3.43 定点 A：旧窗 rejected / fault / 不可评估载荷明确不可发布给
        # 后续结果 writer（不得覆盖已有结果文件）
        "publishable": status == "ok",
        "data_origin": "synthetic",
        "run_mode": "replay",
        "purpose": "candidate",
        "formal_scoring_permitted": False,
        "candidate_only": True,
        "csi": None,
        "level": None,
        "csi_null_reason": "formal_scoring_pending_signoff",
        "session_id": meta.get("session_id"),
        "zone_id": zone,
        "window_id": window_id,
        "time_basis": "video_relative",
        "generated_at": gen,
        "fps": fps,
        "window_length": fe - fs + 1,
        "step_frames": wc.get("step_frames"),
        "window_config": wc,
        "rules_config_version": out.get("rules_config_version"),
        "integration_version": out.get("integration_version"),
        "aggregation_rule_version": agg.get("aggregation_rule_version"),
        "level_rule_module_version": sid["module_versions"]["level"],
        "raw_gate_state": raw_gate,
        "final_qualification": final_qual,
        "aggregate_state": aggregate_state,
        "evaluation_state": evaluation_state,
        "status_note": ("ok=实际候选评估完成（含合法 partial 与等级 "
                        "pending）；not_evaluable=质量/关键域/最终资格不足；"
                        "fault=实际系统或结果异常；no_data 由服务侧识别"
                        "（M7 不伪造窗口身份）"),
        "candidate_qualification": {
            "candidate_scoring_eligible": fq.get(
                "candidate_scoring_eligible"),
            "min_valid_domains": fq.get("min_valid_domains"),
            "reasons": copy.deepcopy(fq.get("reasons") or []),
            "note": fq.get("note")},
        "domain_sets": domain_sets,
        "domain_sets_note": ("真实空集合（[]，确无成员）≠ null（未评估/"
                             "不可得）≠ debug 留痕；D8 独立诊断不进入"
                             "评分集合"),
        "metrics": metrics,
        "diagnostics": diagnostics,
        "aggregation": {
            "aggregate_state": aggregate_state,
            "csi_base_candidate": base_pub,
            "base_unrounded": agg.get("base_unrounded") if current_ok
            else None,
            "csi_adjusted_candidate": adj_pub,
            "participants": copy.deepcopy(agg.get("participants")),
            "weights": copy.deepcopy(
                (agg.get("weights_snapshot") or {}).get("weights")),
            "normalized_weights": copy.deepcopy(
                (agg.get("weights_snapshot") or {}).get(
                    "normalized_weights")),
            "denominator": agg.get("denominator"),
            # 配套留痕（v3.43 §五）：M5 不聚合原因只读深拷贝透传
            "not_aggregated_reasons": copy.deepcopy(
                agg.get("not_aggregated_reasons")),
            "publish_rule": ("当前发布同时要求：最终资格真实成立（candidate_"
                           "scoring_eligible 严格 True）∧ raw_gate 合法"
                           "（computable/partial）∧ M5 真实聚合（aggregated）"
                           "∧ M6 当前有效（evaluated/idempotent_replay）且"
                           "分值有限；fault/rejected/失效时当前评分、等级与"
                           "当前确认建议一律不发布（历史单列）；未舍入值"
                           "直传，不二次舍入")},
        "level_block": {
            "level_candidate": level_pub,
            "confirmed_level_candidate": confirmed_pub,
            "confirmation": copy.deepcopy(lv.get("confirmation")),
            "last_known_level": copy.deepcopy(lv.get("last_known_level")),
            "degraded": lv.get("degraded"),
            "window_end_s": lv.get("window_end_s"),
            "rejection_reasons": copy.deepcopy(lv.get("rejection_reasons")
                                               or []),
            "tracker_state_unchanged": lv.get("tracker_state_unchanged"),
            "human_review_note": copy.deepcopy(lv.get("human_review_note")),
            # 配套留痕（v3.43 §五）：M6 debug_evidence 与可信证据及历史确认
            # 状态独立（M6 已分列，此处只读深拷贝；未生产为 null）
            "debug_evidence": copy.deepcopy(lv.get("debug_evidence")),
            "mechanism2": mechanism2},
        # 配套留痕（v3.43 §五）：M4 原始机制 2 触发证据（gating.trigger_
        # evidence.mechanism2，仅首个证据）与 M5 候选下限机制
        # （level_block.mechanism2 完整多触发证据）分列
        "mechanism2_raw_evidence": copy.deepcopy(
            ((gating or {}).get("trigger_evidence") or {}).get(
                "mechanism2")),
        "mechanism3": {
            "fired": copy.deepcopy(((gating or {}).get("trigger_evidence")
                                    or {}).get("mechanism3")),
            "density_hint": copy.deepcopy((gating or {}).get(
                "density_hint")),
            "note": ("三层分列：M4 fired（触发证据）/ M4 density_hint"
                     "（未产生保持 null）/ M7 human_review（经核验表达）；"
                     "M7 不重新生成密度触发证据")} ,
        "human_review": {
            "evidence_checked": evidence_checked,
            "recommended": hr_recommended,
            "note": hr_note,
            "verification": checks,
            "level_confirmation_recommended":
                lv.get("human_review_recommended") is True
                and current_ok is True,
            "level_confirmation_note": ("普通 M6 候选等级人工确认建议单独"
                                        "表达（来源 M6 human_review_"
                                        "recommended 严格布尔，语义=已确认且"
                                        "非拒绝），与机制 3 即时提示分列"),
            "policy_note": ("禁止直接提升 debug_evidence；禁止从候选综合"
                            "分值或 high 等级反向生成异常提示；不生成"
                            "人流管理处置建议")},
        "quality": {
            "usable": usable,
            "valid_frame_coverage": qwin.get("valid_frame_coverage"),
            "calibration": qcal,
            "det_coverage": "N/A",
            "det_coverage_semantics": ("无人工 GT，口径不可用（非 null 非"
                                       "数）；n_excluded_pairs 等排除留痕"
                                       "计数未生产，保持 PENDING 不伪造"),
            "track_obs_to_det_ratio": (joint.get("ratio") or {}).get(
                "track_obs_to_det_ratio"),
            "track_obs_to_det_ratio_semantics": "observation_ratio_not_"
                                                "recall"},
        "config_identity": config_identity,
        "pending_fields": ["n_excluded_pairs（未生产，禁止填造）",
                           "det_coverage 生产值（当前 N/A 语义）",
                           "D2/D5 生产分值（保持 pending）",
                           "D7 正式接线（候选 debug 入口以外）",
                           "D8 评分（恒 diagnostic_only）",
                           "B2 型机制 3 提示发布策略（待会签）",
                           "scope 生成（Web 服务端职责）"],
    }
    try:
        json.dumps(result, sort_keys=True, ensure_ascii=False,
                   allow_nan=False)
    except (TypeError, ValueError) as e:
        raise ExplainError(f"output_not_serializable: M7 输出含非法/非有限"
                           f"内容（{e}），拒绝发布（不转发污染内容）")
    return result


# =========================================================================
# 可信薄编排入口（封闭执行上下文：静态配置身份 + 单跟踪器绑定）
# =========================================================================
class ExplainContext:
    """M7 可信调用上下文（handoff v3.36 授权 §四；v3.38 限定 A/B）。

    绑定统一规范化静态配置身份（`_static_identity`，含稳定 SHA-256
    内容摘要）与**一个** M6 LevelTracker：
    - 每次 consume 实际执行 trusted_consume → integrate_window →
      （预核验）→（静态身份比对）→ aggregate_candidate → **受控临时
      跟踪器试消费** → M7 组装 + seal 封存 → **原子提交**（组装失败
      丢弃试消费：确认计数与可信水位不被推进，Context 身份不固化），
      保留同一次真实集成、聚合、确认执行结果；M6 每个窗口仅一次正式
      状态消费（同窗修订经 M6 幂等重放不重复计数；不重新驱动 M6）；
    - 非法元数据/配置/身份拒绝发生在身份固化与状态提交之前，失败
      调用不污染 Context；随后合法窗口可正常消费（限定 A3）；
    - 后续消费静态身份不符**先验拒绝**（在任何有状态消费之前），
      要求调用方按新配置实例化独立上下文/跟踪器——禁止跨配置继承
      确认计数（不为此修改已验收 M6，M6 自身作用域对账保持生效）；
    - revision 严格 int 正整数（拒绝 float 1.0/bool/字符串），
      generated_at 有限 Unix 时间，先严格校验再进入有状态消费；
      集成拒绝（身份错配等）显式 ExplainError，不生成伪造窗口载荷；
    - tracker 诊断/事件入口（report_event）不绕过正常可信消费纪律：
      事件只经暴露的跟踪器生效，窗口消费仍必须经本入口单次完成。

    线程/进程安全：同实例串行使用（M6 跟踪器为有状态模块）。
    """

    def __init__(self, level_config, *, mech2_floors=None,
                 expected_min_valid_domains=None, gating_params=None,
                 allow_d7_candidate=False):
        if not isinstance(allow_d7_candidate, bool):
            raise ExplainError("allow_d7_candidate 候选开关仅严格布尔"
                               " True/False 有效（拒绝字符串/整数等非法"
                               "类型）")
        self._cfg_norm = m6.validate_level_config(level_config)
        self._floors = copy.deepcopy(mech2_floors)
        self._mvd = expected_min_valid_domains
        self._gating_params = copy.deepcopy(gating_params)
        self._allow_d7 = allow_d7_candidate
        self._tracker = m6.LevelTracker(dict(self._cfg_norm))
        self._identity = None        # 首次成功消费后固化的静态身份
        self._identity_digest = None   # 稳定 SHA-256 内容摘要

    @property
    def tracker(self):
        """底层 M6 跟踪器诊断快照（深拷贝只读视图）。

        v3.43 定点 A：不再返回可变跟踪器本体——普通调用方改动快照不
        影响正式状态，推进状态须经 consume（窗口）或受控 report_event
        （显式打断事件）入口，不得绕过消费纪律直接推进。
        """
        return copy.deepcopy(self._tracker)

    def report_event(self, event_type, observed_at_s, note=None):
        """受控显式打断事件入口（等同 M6 LevelTracker.report_event，
        经 Context 单一受控通道暴露；早于已消费窗口末帧的过期事件仍
        由 M6 拒绝倒写）。"""
        self._tracker.report_event(event_type, observed_at_s, note=note)

    @property
    def static_identity_digest(self):
        """当前上下文绑定的静态配置身份摘要（未消费为 None）。"""
        return self._identity_digest

    def consume(self, *, model_dir, zone, window_index, identity,
                references, revision, generated_at,
                current_scopes=None, domain_context=None, zones_path=None,
                calib_path=None, coverage_min=0.8, window_frames=300,
                step_frames=300, zone_cfgs=None, min_samples=None):
        """消费单窗口（可信编排：见类文档）。返回 M7 候选解释结果
        （JSON allow_nan=False 可序列化；正式字段恒 null）。"""
        # ---- 0) revision / generated_at 先验校验（有状态消费之前）------
        # 限定 A3：revision 严格 int（拒绝 float 1.0/bool/字符串截断）
        if isinstance(revision, bool) or not isinstance(revision, int):
            raise ExplainError(f"revision={revision!r} 非法（须为严格 int "
                               "正整数，拒绝 float 1.0/布尔/字符串）")
        rev = _strict_positive_int("revision", revision)
        gen = _strict_unix_time("generated_at", generated_at)

        # ---- 1) 可信构造（trusted_consume 实际构造 joint/loaded）-------
        loaded, joint = wi.trusted_consume(
            model_dir, zones_path=zones_path, calib_path=calib_path,
            coverage_min=coverage_min, window_frames=window_frames,
            step_frames=step_frames, zone_cfgs=zone_cfgs,
            min_samples=min_samples)

        # ---- 2) 真实窗口集成（身份核验 → adapter → M4 → M3 → 资格复核）--
        out = wi.integrate_window(
            joint=joint, loaded=loaded, zone=zone,
            window_index=window_index, identity=identity,
            references=references, current_scopes=current_scopes,
            domain_context=domain_context,
            allow_d7_candidate=self._allow_d7,
            gating_params=self._gating_params)
        if out.get("integration_state") == "rejected":
            raise ExplainError("integration_rejected: " + "；".join(
                out.get("rejection_reasons") or ["未知原因"])
                + "（保守拒绝，不生成伪造窗口载荷）")

        # ---- 3) 消费前一致性预核验（限定 A3：先于身份固化，失败调用
        # 不污染 Context 身份）--------------------------------------------
        pre = _verify_inputs(joint=joint, loaded=loaded, out=out,
                             m5_result=None, m6_result=None)
        if pre:
            raise ExplainError("；".join(pre))

        # ---- 4) 静态配置身份绑定核验（任何有状态消费之前；同一规范化
        # 来源，与输出 config_identity 严格一致）------------------------
        sid = _static_identity(
            joint=joint, zone=zone, out=out,
            gating_params=self._gating_params,
            mech2_floors=self._floors,
            expected_min_valid_domains=self._mvd,
            level_config=self._cfg_norm, allow_d7=self._allow_d7,
            d6_admission=_normalize_d6_admission(domain_context))
        digest = static_identity_digest(sid)
        if self._identity is not None:
            if digest != self._identity_digest \
                    or _canonical(sid) != _canonical(self._identity):
                raise ExplainError("static_config_changed: 本次调用静态"
                                   "配置身份与上下文绑定不符（会话/区域/"
                                   "ROI/标定/参考配置/窗口配置/门控参数/"
                                   "机制 2 下限/最少有效域门槛/M6 等级/"
                                   "D6 方向/D7 开关/规则版本之一变化）"
                                   "——禁止跨配置继承确认计数；请按新配置"
                                   "实例化独立 ExplainContext/跟踪器（M6 "
                                   "跟踪器状态未被改变）")
        # 通过全部先验核验后才允许固化身份（原子提交的一部分）

        # ---- 5) 实际聚合（可信显式配置透传，不重算）----------------------
        agg = m5.aggregate_candidate(
            copy.deepcopy(out), mech2_floors=copy.deepcopy(self._floors),
            expected_min_valid_domains=self._mvd)

        # ---- 6) 受控临时跟踪器试消费（限定 A3：组装失败不推进确认状态；
        # 不重新驱动 M6、不重复消费——正式提交仅在成功路径发生一次）------
        trial = copy.deepcopy(self._tracker)
        lv_trial = trial.consume(
            copy.deepcopy(out), copy.deepcopy(agg),
            mech2_floors=copy.deepcopy(self._floors),
            expected_min_valid_domains=self._mvd)

        # ---- 7) M7 只读组装（seal 来源绑定 + 跨层核验 + 出口守卫）--------
        seal = seal_payload(joint=joint, loaded=loaded, out=out,
                            m5_result=agg, m6_result=lv_trial)
        d6_adm = _normalize_d6_admission(domain_context)
        result = _assemble_explanation(
            joint=joint, loaded=loaded, integration_out=out,
            m5_result=agg, m6_result=lv_trial, revision=rev,
            generated_at=gen, gating_params=self._gating_params,
            allow_d7_candidate=self._allow_d7, window_index=window_index,
            seal=seal, mech2_floors=copy.deepcopy(self._floors),
            expected_min_valid_domains=self._mvd,
            level_config=dict(self._cfg_norm), d6_admission=d6_adm)

        # ---- 7b) 组装产物静态身份与上下文绑定同一来源（定点 B 一致性）----
        got_digest = (result.get("config_identity") or {}).get(
            "static_identity_digest")
        if got_digest != digest:
            raise ExplainError("config_identity_digest_mismatch: 组装产物"
                               "静态配置身份与上下文绑定不符（配置在组装"
                               "链路中被替换），拒绝提交（状态未推进）")

        # ---- 8) 原子提交：组装成功才固化身份并替换正式跟踪器 -----------
        if self._identity is None:
            self._identity = sid
            self._identity_digest = digest
        self._tracker = trial
        return result

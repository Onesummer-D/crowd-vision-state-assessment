# CSI M2/M4 决策用例 fixture 规格（v1，2026-11-30 终审要求）

状态：**fixture 规格**（终审裁定：将决策表整理为明确输入与预期输出）。
本规格是 `code/tests/fixtures/csi_m2_cases/` 与
`code/tests/fixtures/csi_m4_cases/` 的实现依据，覆盖 M2 v3 §八 与
M4 v3 §八 全部用例。实现分支 rq2/csi-m2-m4-v1 按本规格落地。

## 一、通用输入结构（fixture 输入部分）

```jsonc
{
  "case_id": "m4-02",
  "zone": {                      // M2 输入
    "zone_type": "open|corridor",
    "bottleneck": "true|false|unconfirmed",
    "activity_phase": "entry|live|exit|null",   // null = 缺失
    "mode": "debug|formal",
    "region_purpose": "waiting|circulation|null",
    "main_directions": null      // 或 {"vector": [dx, dy], "version": "md-v1"}
  },
  "indicator_states": {          // M1/M4 输入：各域质量状态（测试直接注入，
                                 // 不重复计算动态指标本身）
    "D1": {"status": "valid|degraded|missing", "reason": null,
           "value": 0.0, "scoring_eligible": true},
    // D2..D7 同构；D8 仅 {"diagnostic_available": true|false}
  },
  "calibration": {"applicable": true, "blockers": []},
  "gating_params": {             // 全部候选值，参数化
    "coverage_min": 0.8,
    "min_valid_domains": 4,
    "min_samples": 5,
    "extreme_low": null, "extreme_high": null,   // 机制 2 候选极端线
    "high_density_threshold": null                // 机制 3 候选阈值
  }
}
```

## 二、M2 用例（csi_m2_cases/，8 例）

| case_id | 输入要点 | 预期输出（适用集合/关键集合/原因） |
|---|---|---|
| m2-01 | open/live，齐全 | A={D1,D2,D3,D4,D5,D7}；D6 not_applicable(结构)；D8 diagnostic_only 不入 A；关键={D1}（D3 视 bottleneck，默认非瓶颈→一般） |
| m2-02 | corridor/live，无 main_directions | D6 保留适用、记 config_not_ready(main_direction_unconfigured)；关键集合含 D6（单向 corridor）；配置未就绪原因输出 |
| m2-03 | open/exit，D2 重标未会签 | D2 保留适用、记 config_not_ready(direction_pending_signoff)；D1/D3/D7 仍适用 |
| m2-04 | activity_phase=null | D2/D4/D5 保留适用、记 config_not_ready(phase_missing)；A 其余不变 |
| m2-05 | activity_phase="rushing"（非法） | config_invalid → 该区域 fault（M4 A 级），不产出分值 |
| m2-06 | entry 阶段：waiting vs circulation vs null | waiting → D3/D7 适用；circulation → D3/D7 诊断口径（不入正式评分）；null → D3/D7 保留适用并记 config_not_ready(region_purpose_unconfigured)（P0.2：配置缺失不借剔除缩小 A） |
| m2-07 | bottleneck="unconfirmed" | D3 保持关键；标注 bottleneck_unconfirmed；不默认 false |
| m2-08 | corridor/live，主方向 version=md-v1 | D6 适用且关键；**联调断言：主方向实际传入 DynamicConfig 并产生真实逆向比例**（test_csi_m2_applicability.py + test_csi_m1_m2_m4_wiring.py） |

M2 输出结构：
```jsonc
{"applicable": ["D1", ...], "critical": ["D1", ...],
 "not_applicable": [{"domain": "D6", "reason": "structure"}],
 "config_not_ready": [{"domain": "D2", "reason": "direction_pending_signoff"}],
 "config_invalid": ["activity_phase: rushing"]}
```

## 三、M4 用例（csi_m4_cases/，16 例）

| case_id | 输入要点 | 预期输出态 | 预期关键断言 |
|---|---|---|---|
| m4-01 | open/live，D1–D5/D7 全 valid | D computable | \|A\|=6，\|V\|=6，无触发 |
| m4-02 | corridor，七适用六 valid（D5 missing 非关键），关键域全 valid，\|V\| 达标 | C partial | 分母 \|A\|=7；D5 标注 missing 原因；**非 computable** |
| m4-03 | 真实空场：D1 valid=0.0；D4/D5 missing（无样本，不补 0） | C 或 D 视 \|V\| | D1.value=0.0 且 valid；D4/D5 reason=insufficient_samples |
| m4-04 | 低覆盖 → D1 scoring_eligible=false | B unavailable | CSI=null；reason=low_window_coverage |
| m4-05 | 标定失配 → D1/D4 missing | B unavailable | 人数/趋势可用；D1 reason=calibration_blocked 系 |
| m4-06 | 单向 corridor 无主方向 → D6 missing | B unavailable | 原因 main_direction_unconfigured；不得静默剔除 D6 |
| m4-07 | 四轴非法 | A fault | 无任何指标/分值输出；config_invalid 登记 |
| m4-08 | 适用集合为空 | B unavailable | reason=empty_applicable_set；与指标缺失原因区分 |
| m4-09 | D1 degraded_lower_bound（部分排除） | B unavailable | D1 不入 V；触发依据记排除明细 |
| m4-10 | 关键全 valid，\|V\| < min_valid_domains | B unavailable | reason=insufficient_valid_domains |
| m4-11 | D1 valid 且 > high_density_threshold，关键域全 valid | D + 机制 3 证据 | trigger_evidence 含密度值/阈值/valid 状态；**等级赋值为 null（M4 不做）** |
| m4-12 | D1 valid 越阈值 ∧ D3（瓶颈关键）missing | B + 独立密度提示 | CSI=null；density_hint 另列；标注"最终映射待 M5/M6" |
| m4-13 | D1 degraded 越阈值 | B unavailable | degraded 不参与机制 2/3；机制 3 不触发；关键密度降级 → unavailable |
| m4-14 | exit 阶段 D2 未会签（config_not_ready），关键域全 valid | C partial | D2 非关键；不升级 unavailable |
| m4-15 | D1 valid 但 scoring_eligible=false（资格隔离反例） | B unavailable | valid ∧ 资格 false → 不入 V；关键域资格 false → unavailable；机制 2/3 不触发 |
| m4-16 | D1 valid 但必要配置未就绪（配置未就绪隔离反例） | B unavailable | valid ∧ config_not_ready → 不入 V；关键域未就绪 → unavailable；不虚构异常分值 |

M4 输出结构：
```jsonc
{"output_state": "fault|unavailable|partial|computable",
 "valid_set": ["D1", ...], "applicable": [...], "critical": [...],
 "missing": [{"domain": "D5", "reason": "insufficient_samples"}],
 "degraded": [{"domain": "D1", "reason": "partial_exclusion_lower_bound"}],
 "trigger_evidence": {"mechanism2": null,
                      "mechanism3": {"fired": true, "density": 5.0,
                                     "threshold": 4.0, "density_valid": true}},
 "density_hint": null,          // m4-12 时另列
 "csi": null, "level": null}    // M4 恒不产出实际分值/等级
```

## 四、验收标准

1. 14 + 8 用例全部转为自动化回归，断言**实际错误输出**（输出态、
   原因码、null 分值），不得仅检查质量标记存在；
2. fault/unavailable 用例断言不产生任何分值字段；
3. m2-08 断言主方向向量与版本实际传入动态计算（保留第二批 B 算法
   语义，不重构）；
4. 新增 csi-rules 专项 CI job 运行本规格全部用例。

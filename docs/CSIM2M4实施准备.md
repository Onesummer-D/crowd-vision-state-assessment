# CSI M2/M4 实施准备（2026-11-30 已按放行实施）

状态：**已实施**（2026-11-30 终审裁定放行 M2/M4 实际代码实现，分支
`rq2/csi-m2-m4-v1`）。本准备文档保留作为实施对照；实际文件以
实现 PR 为准（csi_applicability.py / csi_quality_gate.py / csi_rules.py + csi_window_adapter.py +
`code/tests/fixtures/csi_m2_cases|csi_m4_cases/` 26 个 fixture（10 M2 + 16 M4） +
`test_csi_m2_applicability.py` / `test_csi_m4_quality_gate.py` +
csi-rules CI job）。规则表版本以 v3 为准。

依据：`docs/CSIM2四轴与适用性规则表.md`（v3）、
`docs/CSIM4质量门控规则表.md`（v3）、
`docs/CSIM2M4决策用例fixture规格.md`（v1）、
`docs/RQ2第三批CSI工程拆分.md`。

## 一、模块拆分（文件范围草案）

| 模块 | 草案文件 | 职责 | 明确不做 |
|---|---|---|---|
| M2 适用性 | `code/scripts/csi_applicability.py` | 四轴（区域类型/瓶颈属性/运行阶段/系统模式）判定；适用集合 A 计算；not_applicable 仅限真实结构不适用；配置缺失保留适用性并记 config_not_ready；D8 显式 diagnostic_only + topology_pending_signoff | 不做归一化、不做聚合、不改动态指标实现 |
| M2 决策用例数据 | `code/tests/fixtures/csi_m2_cases/` | 10 条 v2 决策用例（m2-01..08，m2-06 三子例）的合成输入与期望适用集合 | — |
| M4 门控 | `code/scripts/csi_quality_gate.py` | 指标状态四值判定；门控优先级 A/B/C/D；三机制（输入门控/异常约束/高密度升级） | 不做 INMV 归一化（M3）、不做聚合（M5） |
| M4 决策用例数据 | `code/tests/fixtures/csi_m4_cases/` | 16 条 v2 决策用例（m4-01..16）的合成输入与期望输出态 | — |
| 窗口指标适配 | `code/scripts/csi_window_adapter.py` | M1 真实窗口输出 → M4 indicator_states 逐域适配（不重算密度/不补 0/D3 成分分列） | 不做归一化（M3）、不合成 D3 |
| 规则表数据 | `code/scripts/csi_rules_data.py`（或 JSON） | 四轴词表、阈值参数（全部参数化，正式值未冻结） | 不硬编码正式阈值 |

命名均为草案，实施时可在审查中调整；拆分原则：M2/M4 纯判定逻辑与
数据分离，便于独立回归。

## 二、依赖关系

```
M1 输出（质量语义：physical_ok/geometric_ok/numerator_ok/
      scoring_eligible/degraded_lower_bound，PR #19 已交付）
  │
  ▼
M2 适用性（适用集合 A、not_applicable 边界）
  │
  ▼
M4 门控（指标状态四值 → 优先级 A/B/C/D → 输出态 + 三机制）
  │
  ├──→ M3 INMV 归一化（valid 指标归一化，后续裁定放行）
  └──→ M5 聚合（等权候选 + 非补偿约束）
            │
            ▼
       M6 等级映射 + 持续确认 / M7 可解释输出 / M8 Web
```

- M2 只依赖 M1 质量语义与规则表，不依赖动态指标实现细节；
- M4 依赖 M2 的适用集合与 M1 的指标质量状态；
- M4 的门控结果（fault/unavailable/partial/computable）是 M3–M7 的
  入口条件：fault/unavailable 时下游一律不计算分值。

## 三、测试入口

| 测试文件 | 覆盖 |
|---|---|
| `code/tests/test_csi_m2_applicability.py` | M2 决策用例 10 fixture 转回归；not_applicable 仅限结构不适用；方向未会签/阶段缺失记 config_not_ready；非法四轴 → config_invalid；m2-08 真实接线联调（主方向实际传入 DynamicConfig 并产生真实逆向比例） |
| `code/tests/test_csi_m4_quality_gate.py` | M4 决策用例 16 fixture 转回归；门控优先级顺序（A 短路、B 阻断 C/D）；统一可靠资格（valid ∧ 严格资格 ∧ 成分完整）；低覆盖关键密度 → unavailable；标定失配 → unavailable；机制 2/3 语义（3 非加权、不被确认抵消、degraded 不参与机制 2/3）；m4-15/16 资格 false/配置未就绪隔离反例 |
| `code/tests/test_csi_m1_m2_m4_wiring.py` | M1→M2→M4 真实接线联调 8 场景（实测标定移动轨迹/主方向翻转/主方向缺失/低覆盖有密度值/会话失配/无标定/样本不足/真实空场），实际调用 M1/M2/M4，不预写 missing 注入 |
| CI job | 新增 `csi-rules` job 运行上述三个入口；保留现有全部 13 个 job |

回归要求：每个用例必须覆盖实际错误输出（输出态、原因码、CSI null），
不得仅检查质量标记存在。

## 四、逐模块实施计划

### M2 适用性模块

- **输入**：区域配置（类型/瓶颈属性/阶段/系统模式）、方向会签状态、规则表参数；
- **输出**：适用集合 A（域列表 + 各域适用性状态及原因码）；
- **算法规则**：按 M2 v2 规则表逐域判定；not_applicable 仅限真实结构
  不适用（corridor 缺主方向、方向未会签、阶段缺失 → missing/config
  门控）；bottleneck 未确认保持关键性；
- **依赖**：仅规则表数据与输入配置校验；
- **测试用例**：10 条 v2 决策用例（m2-01..08，m2-06 三子例）；
- **验收标准**：用例全过；非法配置显式 config_invalid 不静默回退；
- **停工检查点**：用例无法与规则表逐条对应时停工复审。

### M4 门控模块

- **输入**：M1 指标质量状态 + M2 适用集合 + 帧覆盖/样本数/契约校验
  结果；
- **输出**：输出态（fault/unavailable/partial/computable）、参与指标
  列表、原因码、三机制触发依据、质量面板数据；
- **算法规则**：优先级 A→B→C→D 顺序判定；三机制按 M4 v2 第七节；
  低覆盖致关键密度不可评分 → B；标定失配致关键域缺失 → B；
- **依赖**：M2 完成；
- **测试用例**：16 条 v2 决策用例（m4-01..16）+ 契约硬失败注入 + 资格 false/配置未就绪隔离反例；
- **验收标准**：用例全过；fault/unavailable 时不产生任何分值；
  partial 分值带完整缺失标注；
- **停工检查点**：任一门控分支无法归因到具体优先级时停工复审。

### 参数与数据

- 所有阈值（覆盖门槛、最少域数、样本数、极端线、高密度阈值）集中
  参数化，标注"候选，未冻结"；
- 正式值待 P1–P6 受控采集验证，不使用 P0 视频虚构参考值。

## 五、与其他工作的边界

- 不修改已合并的第二批 A/B 核心计算代码；M2/M4 仅消费其输出；
- 不依赖第二批 B 动态指标内部实现，只消费动态窗口输出结构；
- 接口语义以 PR #16 最终合并后的冻结契约为准，M2/M4 草案词表在冻结
  后对齐；
- Web 接口（M8）与夏的协作继续并行，CSI 未就绪时返回明确不可用态。

## 六、待确认事项

1. D8 母域修正成分方案：待会签确定母域数量与成分映射；
2. 方向集中度会签口径（散场方向等）：影响 M2 方向轴词表；
3. 正式阈值参数：待 P1–P6 受控采集；
4. M2/M4 文件命名与 CI job 命名：实施 PR 中最终确定。

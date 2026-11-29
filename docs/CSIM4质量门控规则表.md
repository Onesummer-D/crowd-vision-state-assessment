# CSI M4 有效指标集合与质量门控规则表（设计稿 v2，2026-11-29 复审修订）

状态：**规则表设计，仅批准设计**（2026-11-29 复审裁定）。M4 实际模块实现
等待 M1 验收及规则表复审。候选阈值参数化，正式值未冻结。

v2 变更对照（相对 v1）：

1. 新增门控优先级 A/B/C/D 四级，决策顺序显式化；
2. 决策用例 3（低覆盖）与用例 4（标定失配）按优先级修正，**标定失配导致
   关键密度不可评分时不得输出 partial**；
3. 机制 2/机制 3 重定义：机制 2 = 可靠关键指标异常触发"限制最低等级或
   独立升级"；机制 3 = **有效高密度达阈值 = 独立立即升级**，禁止定义
   为独立加权，禁止被持续确认机制抵消；
4. 决策用例扩至 12 条，覆盖关键主方向缺失 / 配置非法 / 适用集空 /
   关键密度下界 / 非关键缺失达标与不达标 / 标定失配 / 低覆盖 /
   真实空场 / 高密度有效 / 高密度无效。

依据：`docs/RQ2第三批CSI工程拆分.md` 〇.4/〇.5、PR #19 M1 质量输出语义
（physical_ok / geometric_ok / numerator_ok / scoring_eligible /
degraded_lower_bound）、M2 v2 适用性状态语义。

## 一、指标状态四值

| 状态 | 定义 | 聚合行为 |
|---|---|---|
| `valid` | 输入齐全且通过质量门控 | 正常参与归一化与聚合 |
| `degraded` | 可用但可靠性降级（下界/降级口径/低覆盖） | 按该指标降级规则参与并标注；**关键指标 degraded（如密度 degraded_lower_bound）不参与 CSI 评分**，作为约束评估输入 |
| `missing` | 数据缺失/质量不足/不可评估 | 不参与分值；按关键性触发约束评估；**禁止补 0** |
| `not_applicable` | 该区域/阶段/配置不适用（仅限真实结构不适用，见 M2 v2） | 不参与适用集合，分母不含；不算缺失 |

## 二、门控优先级（A→B→C→D，先命中先生效）

| 优先级 | 名称 | 触发条件 | 输出 |
|---|---|---|---|
| **A** | 非法输入 | v1.3 契约硬校验失败（frame_status 覆盖/重复/越界、失败帧残留、conf 越界、时间基非法、同帧 track_id 重复、summary 绑定非法、类型/范围非法） | `fault`：拒绝输入，不产出任何指标与 CSI；登记原因码，不静默消费 |
| **B** | 关键缺失/失配 | 关键输入缺失、关键指标 missing、标定失配致物理关键域（D1/D4）不可评分、适用集合为空 | `unavailable`：CSI/level 为 null，输出质量面板 + 原因码 + 可用人数/趋势，**不产生分值** |
| **C** | 非关键缺失 | 关键域全部 valid ∧ 存在非关键域 degraded/missing ∧ \|V\| ≥ 候选最少域数 | `partial`：产出分值并逐维标注质量状态与缺失项 |
| **D** | 完全可算 | 关键域全部 valid ∧ \|V\| ≥ 候选最少域数 ∧ 无硬失败 | `computable`：完整 CSI + 参与维度、质量状态、触发依据 |

判定顺序：先 A（任一硬失败即 fault，不再向下评估）；再 B（关键条件）；
再 C；默认 D。**低覆盖导致关键密度（D1）不可评分时落入 B，不得输出
partial**（修正 v1 用例 3）。

## 三、每指标数据源与质量条件

| 指标 | 数据源 | 必需条件 | 降级条件 | missing 原因码 |
|---|---|---|---|---|
| D1 密度 | dets + 物理标定 | 标定 applicable ∧ 完整 ROI 在标定域内 ∧ 分子可靠（无非排除观测） ∧ scoring_eligible | 部分截断排除 → degraded_lower_bound（**不入评分**，作机制 2 输入）；低覆盖窗口标注 | calibration_invalid / roi_extends_beyond_calibration_domain / numerator_insufficient / no_calibration_domain / roi_projection_singular / binding_mismatch / debug_overlapped_roi / not_measured_calibration / low_window_coverage |
| D2 流量 | tracks（身份轨迹） | 有效轨迹观测 ∧ 帧状态完整 ∧ 时间基合法；**正式默认仅 confirmed，cross_gap 仅诊断** | cross_gap 推断分列诊断，不混入正式分值 | tracks_insufficient / timebase_invalid / frame_status_incomplete |
| D3 滞留 | tracks + 在线状态机 | 同 D2 ∧ 在线语义（无未来数据泄漏）∧ 人数与增长率分别归一化后域内合成 | 短时丢失/缺口 → 停留质量降级（estimated 不作可靠下界） | 同 D2 |
| D4 速度 | tracks + 物理标定 | 同 D2 ∧ 标定 applicable ∧ 速度向量/标定/坐标/样本条件满足 | 物理不可用 → missing（不降级为像素速度冒充） | calibration_invalid / tracks_insufficient / insufficient_samples |
| D5 方向集中度 | tracks | 同 D2 ∧ 速度向量有效样本数 ≥ 候选最少样本 | 样本不足 → missing | insufficient_samples / tracks_insufficient |
| D6 逆向比例 | tracks | corridor ∧ 主方向已配置（单主方向边界，双向为候选）∧ 同 D2；主方向与规则版本随 M2 判定实际传入动态计算 | — | main_direction_unconfigured / insufficient_samples / not_applicable(非 corridor) |
| D7 停留 | tracks + 帧状态 | 同 D2 ∧ dwell_status 综合判定（事件边界/缺口/时间戳有效性/FPS 回退） | 含插值估计时长标注 estimated 属性，**不宣称为严格下界** | dwell_quality_insufficient |
| D8 趋势 | 动态窗口序列 | 趋势覆盖率 ≥ 候选门槛（coverage 参与门控，见全局条件 4） | 母指标 degraded → 趋势成分同态降级；D8 优先采用母域修正成分方案（待会签，不擅自改域数量） | coverage_gated / insufficient_windows |

## 四、全局质量条件

1. **物理标定**：正式评分仅接受实测标定（source=measured ∧
   valid ∧ 会话绑定）；synthetic 仅 debug 模式；raw_calib 与
   effective_calib 严格区分（PR #19 P0.1），标定被阻断时计算模块实际
   禁用物理标定，人数消费不受影响；
2. **会话绑定**：标定 session 与 run session_id 必须一致；实测标定
   缺 session 或 run 缺 session_id → 标定不适用（D1/D4 按 B 级
   unavailable 处理）；绑定字段部分行缺失 → 显式拒绝或降级，不静默
   截断；
3. **可靠物理分子**：密度分子排除计数 >0 → degraded_lower_bound，
   该区域本窗口密度不入评分；全部被排除 → missing
   （numerator_insufficient），**不得误判真实空场**；
4. **有效帧覆盖**：valid_frame_coverage < 候选门槛（参数化）→
   窗口 degraded_low_coverage；若因此导致关键密度 scoring_eligible
   false → 落入优先级 B（unavailable），不得按 partial 放行；
5. **样本数**：每指标最少有效样本数候选参数，不足 → missing
   （insufficient_samples）；
6. **正式输入契约**：v1.3 完整校验——任一失败即优先级 A（fault），
   不静默消费；
7. **配置整数参数**（n_frames 等）：禁止静默截断，非法即 A 级拒绝。

## 五、关键指标必需条件

- 关键指标（D1；D3/D6 在其适用配置下；主方向为 corridor 阶段关键
  配置）missing → 落入优先级 B（unavailable），并触发非补偿约束评估：
  禁止以其他维度低分平均"补偿"出正常分；
- **bottleneck 属性未确认不解除指标关键性**（M2 v2）：瓶颈候选区域
  的密度/滞留关键性保持，直至受控采集确认；
- 关键指标 valid 但值严重异常越过候选极端线 → 机制 2（见第七节）；
- 关键指标 valid 且物理密度达候选高阈值 → 机制 3（见第七节）。

## 六、有效指标集合与适用集合分母

- **适用集合** A：该窗口该区域按 M2 v2 适用性矩阵判定的适用域
  （不含 not_applicable；not_applicable 仅限真实结构不适用，方向未
  会签/阶段缺失/配置缺失记 missing/config 门控，不得借
  not_applicable 规避关键门控）；
- **有效集合** V：A 中状态为 valid 的域；
- 有效比例 = |V| / |A|；候选最少域数参数化，**不冻结**；
- 聚合等权在 V 上重新归一化（missing 维度不分摊权重）；
- |V| = 0 或 A 为空 → 优先级 B（unavailable）；
- 非关键缺失使 |V| < 候选最少域数 → 不得进入 C/D，落入 B。

## 七、三机制（重定义，禁止混用）

1. **关键输入缺失门控**（数据层，优先级 A/B）：输入非法 → fault；
   关键输入缺失/标定失配致关键域不可评分 → unavailable；
2. **可靠关键指标异常约束**（聚合资格层）：关键指标 **valid** 但值
   越过候选极端线（如密度 valid 且异常高/异常低）→ 触发约束：
   **限制最低等级或独立升级**（候选策略，二选一参数化，正式默认
   保守取值），输出触发依据，**不改变指标数值**；
3. **有效物理高密度立即升级**（聚合层开关，候选）：密度 **valid**
   （非 degraded、非下界、非低覆盖规避）且独立越过候选高密度阈值
   → 等级**独立立即升级**。**机制 3 不得定义为独立加权**（不与
   等权聚合混算），**不得被持续确认机制抵消**（升级判定独立于
   3-out-of-3 确认计数，两者只取更严格结果）。

三机制互不替代：机制 1 处理"没有可信输入"，机制 2 处理"输入可信但
异常"，机制 3 处理"输入可信且越高危阈值"。

## 八、决策用例（v2，设计自测，实现后转为回归用例）

1. **正常**：八域中六域 valid（D6 非 corridor 不适用、D8 母域有效）
   → D，computable，分母 |A|=7；
2. **真实空场**：真实有效空场 → D1=0.0（真实零值，valid），其余按口径
   → D；密度 0 是**有效观测**不是缺失；
3. **低覆盖致关键密度不可评分**：窗口 coverage 0.5 < 候选门槛 → D1
   scoring_eligible false（关键密度不可评分）→ **优先级 B，
   unavailable**（修正 v1 的 partial 判定；v1 用例 3 作废）；
4. **标定失配**：标定 session 不匹配 → 标定不适用，D1/D4 missing →
   关键域不可评分 → **优先级 B，unavailable**（修正 v1 的 partial
   判定；人数消费保留，质量面板给出原因码）；
5. **关键主方向缺失**：corridor 阶段主方向未配置 → D6 missing
   （main_direction_unconfigured），该阶段 D6 为关键 → **优先级 B，
   unavailable**，不借 not_applicable 规避；
6. **配置非法**：规则表配置四轴非法（方向词表外取值/负数阈值）→
   **优先级 A，fault**，拒绝并登记 config_invalid；不得静默回退；
7. **适用集合为空**：非 corridor 区域且无标定且方向未会签 → 经 M2
   判定适用集合为空 → **优先级 B，unavailable**，输出质量面板；
8. **关键密度下界**：密度分子部分被截断排除 → D1 degraded_lower_bound
   → 不入评分；若 D1 在该配置为关键 → **优先级 B，unavailable**，
   触发依据记 numerator 排除明细；D1 非关键时 → 按 C/D 正常评估其余
   域， degraded 维度作机制 2 输入；
9. **非关键缺失达标**：关键域（D1、D2）valid，D5 样本不足 missing，
   |V| ≥ 候选最少域数 → **优先级 C，partial**，分值给出且标注 D5
   missing 原因；
10. **非关键缺失不达标**：同上但 |V| < 候选最少域数 → **优先级 B，
    unavailable**（有效集合不足，不产生分值）；
11. **高密度有效升级**：密度 valid 且越过候选高密度阈值 → 机制 3
    触发独立立即升级；输出标注触发依据（密度值、阈值、valid 状态）；
    持续确认计数只可能进一步收紧，不得抵消升级；
12. **高密度无效不升级**：密度 degraded_lower_bound（下界）越过高
    阈值 → **机制 3 不触发**（ degraded 密度不得作为升级依据），
    按机制 2 评估异常约束或正常聚合，输出标注"升级未触发：密度非
    valid"。

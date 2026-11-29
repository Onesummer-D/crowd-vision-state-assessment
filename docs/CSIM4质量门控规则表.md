# CSI M4 有效指标集合与质量门控规则表（设计稿 v1，2026-11-29）

状态：**规则表设计，仅批准设计**（本轮复审 §三）。M4 实际模块实现等待
M1 验收及规则表复审。候选阈值参数化，正式值未冻结。

依据：`docs/RQ2第三批CSI工程拆分.md` 〇.4/〇.5、PR #19 M1 质量输出语义
（physical_ok / geometric_ok / numerator_ok / scoring_eligible /
degraded_lower_bound）。

## 一、指标状态四值

| 状态 | 定义 | 聚合行为 |
|---|---|---|
| `valid` | 输入齐全且通过质量门控 | 正常参与归一化与聚合 |
| `degraded` | 可用但可靠性降级（下界/降级口径/低覆盖） | 按该指标降级规则参与并标注；**正式完整密度可靠性不足（degraded_lower_bound）不得进入 CSI 评分** |
| `missing` | 数据缺失/质量不足/不可评估 | 不参与分值；按关键性触发约束评估；**禁止补 0** |
| `not_applicable` | 该区域/阶段/配置不适用 | 不参与适用集合，分母不含；不算缺失 |

## 二、每指标数据源与质量条件

| 指标 | 数据源 | 必需条件 | 降级条件 | missing 原因码 |
|---|---|---|---|---|
| D1 密度 | dets + 物理标定 | 标定 applicable ∧ 完整 ROI 在标定域内 ∧ 分子可靠（无非排除观测） ∧ scoring_eligible | 部分截断排除 → degraded（下界，不入评分）；低覆盖窗口标注 | calibration_invalid / roi_extends_beyond_calibration_domain / numerator_insufficient / no_calibration_domain / roi_projection_singular / binding_mismatch / debug_overlapped_roi / not_measured_calibration |
| D2 流量 | tracks（身份轨迹） | 有效轨迹观测 ∧ 帧状态完整 ∧ 时间基合法 | cross_gap 推断流量降级口径（分列标注） | tracks_insufficient / timebase_invalid / frame_status_incomplete |
| D3 滞留 | tracks + 在线状态机 | 同 D2 ∧ 在线语义（无未来数据泄漏） | 短时丢失/缺口 → 停留质量降级 | 同 D2 |
| D4 速度 | tracks + 物理标定 | 同 D2 ∧ 标定 applicable | 物理不可用 → missing（不降级为像素速度冒充） | calibration_invalid / tracks_insufficient |
| D5 方向集中度 | tracks | 同 D2 ∧ 速度向量有效样本数 ≥ 候选最少样本 | 样本不足 → missing | insufficient_samples / tracks_insufficient |
| D6 逆向比例 | tracks | corridor ∧ 主方向已配置 ∧ 同 D2 | — | main_direction_unconfigured / not_applicable(非 corridor) |
| D7 停留 | tracks + 帧状态 | 同 D2 ∧ dwell_status 综合判定（事件边界/缺口/时间戳有效性/FPS 回退） | 含插值估计时长标注下界属性 | dwell_quality_insufficient |
| D8 趋势 | 动态窗口序列 | 趋势覆盖率 ≥ 候选门槛（coverage 参与门控） | 母指标 degraded → 趋势成分同态降级 | coverage_gated / insufficient_windows |

## 三、全局质量条件

1. **物理标定**：正式评分仅接受实测标定（source=measured ∧
   valid ∧ 会话绑定）；synthetic 仅 debug 模式；
2. **会话绑定**：标定 session 与 run session_id 必须一致；实测标定
   缺 session 或 run 缺 session_id → 标定不适用（人数消费不受影响）；
3. **可靠物理分子**：密度分子排除计数 >0 → degraded_lower_bound，
   该区域本窗口密度不入评分；全部被排除 → missing
   （numerator_insufficient），**不得误判真实空场**；
4. **有效帧覆盖**：valid_frame_coverage < 候选门槛（参数化）→ 窗口
   degraded_low_coverage，触发该窗评分降级或不可评估（参数化策略）；
5. **样本数**：每指标最少有效样本数候选参数（如速度 ≥ N 个观测），
   不足 → missing（insufficient_samples）；
6. **正式输入契约**：v1.3 完整校验（frame_status 覆盖/无重复/越界、
   失败帧无残留、conf∈[0,1]、固定帧率时间基、count_curve 逐帧对账、
   同帧 track_id 唯一、summary 绑定）——**任一失败硬失败，不静默消费**。

## 四、关键指标必需条件

- 关键指标（D1；D3/D6 在其适用配置下）missing → 该维度记缺失并
  **触发非补偿约束评估**：禁止以其他维度低分平均"补偿"出正常分；
- 关键输入（frame_status、dets/tracks 必需字段、标定绑定）缺失或
  非法 → **整体不可评估**（unavailable），保留可用人数与趋势展示，
  不产生虚假 CSI；
- 关键指标有效但值严重异常越过候选极端线 → 机制 2 非补偿约束
  （作用于聚合资格判定，不改变指标数值）。

## 五、有效指标集合与适用集合分母

- **适用集合** A：该窗口该区域按 M2 适用性矩阵判定的适用域
  （不含 not_applicable）；
- **有效集合** V：A 中状态为 valid 的域；
- 有效比例 = |V| / |A|；4/8（|V|/8）仅为待验证候选口径，**不冻结**；
- 聚合等权在 V 上重新归一化（missing 维度不分摊权重）；
- |V| = 0 → 整体 not_evaluable（不产生分值）。

## 六、输出三态（computable / partial / unavailable）

| 输出态 | 条件 | 内容 |
|---|---|---|
| `computable` | 关键输入齐全 ∧ |V| ≥ 候选最少域数 ∧ 无硬失败 | 完整 CSI 分值 + 参与维度和质量状态 |
| `partial` | 非关键维度 degraded/missing 但关键域有效 | 分值（降级标注）或仅质量面板（按参数化策略） |
| `unavailable` | 关键输入缺失 / 标定无效且物理域适用 / 硬校验失败 / |V|=0 | 无分值；质量面板 + 原因码 + 可用人数/趋势 |

## 七、三机制区分（禁止混用）

1. **关键输入缺失门控**（数据层）：输入缺失/非法 → unavailable，
   不产生分值；
2. **可靠关键指标异常非补偿约束**（聚合资格）：关键指标 valid 但
   异常 → 约束生效，输出触发依据，不改变指标值；
3. **有效物理高密度独立约束**（聚合层开关，默认关闭）：密度 valid
   且独立越候选界 → 等级独立加权；候选阈值，正式默认不用。

## 八、决策用例（设计自测，实现后转为回归用例）

1. **正常**：八域中六域 valid（D6 非 corridor 不适用、D8 母域有效）
   → computable，分母 |A|=7；
2. **空场**：真实有效空场 → D1=0.0（真实零值，valid），其余按口径；
   密度 0 是**有效观测**不是缺失；
3. **低覆盖**：窗口 coverage 0.5 < 候选 0.8 → 全窗 degraded_low_coverage，
   密度不入评分（按参数化策略 partial 或 unavailable）；
4. **标定失配**：标定 session 不匹配 → 标定不适用，D1/D4 missing
   （原因登记），人数消费保留 → partial；
5. **方向未定**：D6 主方向未配置 → not_applicable（不入分母）；
   D2 散场方向未会签 → not_applicable(direction_pending_signoff)；
6. **全部指标不适用**：非 corridor 区域 entry 阶段且标定缺失 →
   适用集合内全 missing/not_applicable → |V|=0 → unavailable，
   输出质量面板与原因码，无分值；
7. **分子全排除**：窗口内观测全被截断排除 → D1 missing
   （numerator_insufficient），**不得输出 0 冒充空场**。

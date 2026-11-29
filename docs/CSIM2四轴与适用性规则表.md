# CSI M2 四轴配置与指标适用性规则表（设计稿 v3，2026-11-30 终审统一）

状态：**规则表设计 v3**（按 2026-11-30 终审裁定 §三统一）。M2 实际模块
实现等待两 PR 合并后按放行建立 rq2/csi-m2-m4-v1 分支实施。候选阈值与
参考界全部参数化，正式值未冻结。申报书公式与逐指标方向会签在 M3 编码
前完成；方向未会签确认的指标暂不评分；D8 拓扑会签前 diagnostic_only。

依据：`docs/RQ2第三批CSI工程拆分.md` 〇.2/〇.2a/〇.3。

## 一、四轴配置（分别建模，禁止混用）

| 轴 | 取值 | 来源 | 校验规则 |
|---|---|---|---|
| 空间类型 `zone_type` | `open` / `corridor` | 区域定义文件（zones）随 ROI 版本绑定 | 每区域必填；未知值 → config_invalid |
| 瓶颈属性 `bottleneck` | `true` / `false` / `unconfirmed` | 区域定义文件 + 人工确认 | **未确认不得默认 false 解除关键性**：bottleneck=unconfirmed 时 D3 保持关键（按瓶颈对待），仅标注未确认；确认后修正 |
| 活动阶段 `activity_phase` | `entry` / `live` / `exit` | **外部排期或人工标注**输入 | 禁止由待判断的拥挤程度循环定义；缺失 → 按阶段定方向的指标 missing（direction 未就绪），不静默采用默认方向 |
| 系统模式 `mode` | `debug` / `formal` | 运行配置 | debug 允许 synthetic 标定与重叠调试 ROI；formal 禁止 |

**主方向 `main_directions` 属于额外配置，不是第五轴**；仅 corridor 的
D6 消费，随配置版本管理（见 §四）。

**区域用途 `region_purpose`**（entry 阶段 D3/D7 判断依据）：外部配置，
取值候选 `waiting`（等候/集结）/ `circulation`（通行）；缺失时 entry
阶段 D3/D7 记 missing（`region_purpose_unconfigured`），不静默默认；
live/exit 阶段不消费该配置。

**非法四轴配置（含区域用途/主方向取值越出词表）→ `config_invalid`，
该区域本窗口整体 fault→unavailable**（非法输入按 M4 优先级 A 拒绝，
不输出任何分值；不得以单指标 not_applicable 规避整体门控）。

## 二、八个候选评分域：唯一标量与单位

| 域 | 数据源指标（模块） | 唯一标量 | 单位 | 窗口 |
|---|---|---|---|---|
| D1 密度 | density（M1 occupancy） | peak_per_m2（mean_per_m2 随附） | 人/m² | CSI 更新窗 |
| D2 流量强度 | flow.q_in/out_*_per_s（dynamic） | **confirmed 事件合计**（cross_gap 分列，正式默认仅 confirmed；cross_gap 推断流量为诊断/候选策略口径） | 人/s | 动态窗口 |
| D3 滞留水平 | stagnation.N_stag、growth_per_s（dynamic） | 滞留人数与增长率**分别归一化后**按候选权重域内合成（唯一标量；合成权重候选未冻结） | 合成标量 | 动态窗口 |
| D4 运动状态 | speed.person_median_mps（dynamic） | 中位速度 | m/s | 动态窗口 |
| D5 方向有序性 | direction.resultant_R（dynamic） | 合向量 R | [0,1] | 动态窗口 |
| D6 通道秩序 | direction.reverse_ratio（dynamic） | 逆向比例 | [0,1] | 动态窗口 |
| D7 停留水平 | dwell 可靠停留（v1/dynamic） | 停留时长中位（**estimated 口径不得作为可靠停留下界**，须标注估计成分） | s | 动态窗口 |
| D8 变化趋势 | trends.slope_per_min（dynamic） | 母指标趋势的域内合成成分（见 §六） | 继承母单位/min | 动态窗口序列 |

D3 域内合成规则（候选）：N_stag 与 growth_per_s 各自 INMV 归一化
（方向均为正向），按候选权重（默认等权 1/2，未冻结）合成为唯一标量；
两成分任一 missing → 域内降级策略参数化（默认合成缺失→D3 missing）。

## 三、指标适用性矩阵（空间类型 × 活动阶段）

| 指标 | open | corridor | 阶段敏感性 | 阶段规则 |
|---|---|---|---|---|
| D1 密度 | 适用 | 适用 | 无 | 参考界按阶段分档（候选） |
| D2 流量 | 适用 | 适用 | **有** | 常态/live：流量正向；exit：通行量为正常行为，方向按阶段重标——**重标规则未会签前 D2 missing（direction_pending_signoff），不用 not_applicable 规避** |
| D3 滞留 | 适用 | 适用（bottleneck 关键） | 部分 | entry 阶段等候行为**依据实际区域用途判断**：等候区/集结区 entry 滞留适用；通行性区域 entry 滞留按诊断口径。**不一律排除** |
| D4 速度 | 适用 | 适用 | 有 | corridor 按阶段定义速度下限（候选）；未定义下限 → D4 missing（direction_pending_signoff），暂不评分 |
| D5 方向集中度 | 适用 | 适用 | 有 | 瓶颈处高集中可能为有序排队（非风险），开放区对冲流为风险——与场景联动不单维度判读；阶段未定 → D5 missing |
| D6 逆向比例 | **结构不适用**（唯一 not_applicable 情形） | 适用（关键） | 无 | corridor 缺主方向 → **missing（main_direction_unconfigured，触发配置门控），不算结构不适用** |
| D7 停留 | 适用 | 适用 | 部分 | 同 D3 区域用途判断规则，不一律排除 |
| D8 趋势 | 适用（diagnostic_only） | 适用（diagnostic_only） | 无 | 继承母指标适用性；母指标 missing → D8 诊断同态不可用；**拓扑会签前不入评分分母** |

**not_applicable 仅限真实结构不适用**（如非 corridor 的 D6）。
配置未就绪（缺主方向、方向未会签、阶段缺失）与指标缺失一律按
missing / config_invalid 处理，进入关键指标门控，不得用
not_applicable 规避。

## 四、主方向配置规则（D6 前提）

- corridor 区域必须配置 `main_directions` 方可计算 D6；
- **本轮按单一主方向向量实现边界设计**（与现有动态模块一致）；双向
  主方向集合列为待验证候选，不在本轮实现范围；
- 主方向来源：外部标注（场景调查/人工确认），禁止从当前观测数据
  循环估计；
- **M2 接入时必须将主方向及其配置版本实际传入动态计算**
  （DynamicConfig.main_directions），不得仅登记配置而不生效；
- 配置变更须变更配置版本号并留痕；
- 未配置 → D6 missing（`main_direction_unconfigured`），并视为
  配置未就绪门控项；方向未会签指标（D2 散场重标、D4 阶段下限、
  D5 阶段判读）输出 missing（`direction_pending_signoff`）。

## 五、关键性与未定方向处理

| 域 | 关键性 | missing 处理（候选规则） |
|---|---|---|
| D1 | 关键 | 触发非补偿约束评估（M4 §七 机制 2） |
| D2 | 一般 | 降级参与（confirmed 口径；cross_gap 仅诊断） |
| D3 | 关键（bottleneck；unconfirmed 时保持关键） | 可靠口径缺失 → missing |
| D4 | 一般 | 物理不可用 → missing |
| D5 | 一般 | 样本不足 → missing |
| D6 | 关键（corridor） | 非 corridor → not_applicable（结构）；corridor 缺主方向 → missing（门控） |
| D7 | 一般 | 可靠口径缺失 → missing |
| D8 | **diagnostic_only**（拓扑会签前不入评分分母） | coverage_gated → 诊断不可用 |

## 六、D8 定位（终审：拓扑会签前 diagnostic_only）

D8 变化趋势拓扑**待负责人依据申报书会签**。会签完成前：

1. D8 仅作为**解释/诊断成分**输出，**不同时参与独立计权与母域合成**；
2. 正式候选评分集合为 **D1–D7**；合成测试允许使用 D1–D7 候选集合及
   D8 `diagnostic_only` 配置，须明确标注"非正式方法决定"；
3. **未完成拓扑会签前不得输出正式 CSI**；
4. D3 的分别归一化与域内合成属 M3 范围，在 M3 实施；M2/M4 只检查
   D3 成分输入及质量；
5. 防重复计权原则（会签后仍适用）：D3 用人数与增长率、D7 用时长中位，
   不得双重计权；同一数据源原始量（如 tracks 速度）不得在多个域重复
   作为独立标量（速度只入 D4）。

会签后的 D8 最终形态（独立第九域 / 母域修正成分 / 其他）由负责人在
会签中确定，规则表不作预设。

## 七、D5/D6 输入条件补充

- 速度向量：仅消费物理口径（标定 applicable ∧ 地面坐标有限）；样本
  数 ≥ min_samples（候选），不足 → missing（insufficient_samples）；
- 标定与坐标：D5/D6 依赖与 D4 相同的标定绑定与坐标系条件，标定
  阻断时同时 missing（原因继承标定阻断码）；
- D6 逆向判定要求窗口内主方向向量与观测速度向量同坐标系（均为
  地面系），坐标系不一致显式拒绝（硬校验）。

## 八、决策用例（v2，实现后转为回归用例）

1. **正常**：open 区 live 阶段，输入齐全 → 适用评分集 D1–D5/D7
   （D6 非 corridor 结构不适用 not_applicable，不入分母；D8
   diagnostic_only 不入分母）→ 交 M4 按优先级判定输出态；
2. **关键主方向缺失**：corridor 未配置主方向 → D6 missing +
   配置门控记录（main_direction_unconfigured）；D6 在单向 corridor
   场景为关键域 → 按 M4 优先级 B 判 unavailable，不得静默剔除 D6
   后出分；
3. **方向未会签**：exit 阶段 D2 重标未会签 → D2 missing
   （direction_pending_signoff）；
4. **阶段缺失**：activity_phase 缺失 → D2/D4/D5 missing（方向未就绪），
   D1/D3/D7 不受影响；
5. **四轴非法**：activity_phase 取值非法 → 该区域整体 unavailable
   （config_invalid）；
6. **entry 区域用途区分**：集结区（region_purpose=waiting）entry 滞留
   适用；通行区（region_purpose=circulation）entry 滞留按诊断口径
   （不参与正式评分，登记原因）；region_purpose 缺失 → D3/D7 missing
   （region_purpose_unconfigured）；
7. **bottleneck 未确认**：D3 保持关键性，输出标注 bottleneck_unconfirmed；
8. **corridor 完整**：corridor + 主方向已配置（版本传入动态计算）+
   live 阶段 → D6 适用且关键。

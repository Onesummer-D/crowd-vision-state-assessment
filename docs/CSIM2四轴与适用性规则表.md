# CSI M2 四轴配置与指标适用性规则表（设计稿 v1，2026-11-29）

状态：**规则表设计，仅批准设计**（本轮复审 §三）。M2 实际模块实现等待
M1 验收及规则表复审。候选阈值与参考界全部参数化，正式值未冻结。

依据：`docs/RQ2第三批CSI工程拆分.md` 〇.2/〇.2a/〇.3；方向未会签确认的
指标暂不评分（会签在 M3 编码前完成）。

## 一、四轴配置（分别建模，禁止混用）

| 轴 | 取值 | 来源 | 校验规则 |
|---|---|---|---|
| 空间类型 `zone_type` | `open` / `corridor` | 区域定义文件（zones）随 ROI 版本绑定 | 每区域必填；未知值硬拒绝 |
| 瓶颈属性 `bottleneck` | `true` / `false` | 区域定义文件 + 人工确认 | 启用排队/滞留附加判读；缺失按 false 处理但标注未确认 |
| 活动阶段 `activity_phase` | `entry`（入场）/ `live`（活动进行）/ `exit`（散场） | **外部排期或人工标注**输入 | 禁止由待判断的拥挤程度循环定义；阶段缺失 → 按阶段相关的方向标定不可用（指标降级 not 评分方向未定） |
| 系统模式 `mode` | `debug` / `formal` | 运行配置 | debug 允许 synthetic 标定与重叠调试 ROI；formal 禁止 |

四轴任一轴取值非法 → 该区域本窗口所有指标 not_applicable 并登记原因
`config_invalid`（不输出虚假评分）。

## 二、八个候选评分域：唯一标量与单位

| 域 | 数据源指标（模块） | 唯一标量 | 单位 | 窗口 |
|---|---|---|---|---|
| D1 密度 | density（M1 occupancy） | peak_per_m2（mean_per_m2 随附） | 人/m² | CSI 更新窗 |
| D2 流量强度 | flow.q_in/out_*_per_s（dynamic） | 进出合计（confirmed 与 cross_gap 分列标注后求和） | 人/s | 动态窗口 |
| D3 滞留水平 | stagnation.N_stag、growth_per_s（dynamic） | 滞留人数与增长率按候选权重域内合成 | 人、人/s | 动态窗口 |
| D4 运动状态 | speed.person_median_mps（dynamic） | 中位速度 | m/s | 动态窗口 |
| D5 方向有序性 | direction.resultant_R（dynamic） | 合向量 R | [0,1] | 动态窗口 |
| D6 通道秩序 | direction.reverse_ratio（dynamic） | 逆向比例 | [0,1] | 动态窗口 |
| D7 停留水平 | dwell 可靠停留下界（v1/dynamic） | 停留时长中位（可靠口径） | s | 动态窗口 |
| D8 变化趋势 | trends.slope_per_min（dynamic） | 母指标趋势的域内合成成分 | 继承母指标单位/min | 动态窗口序列 |

D8 只作为其母指标域的修正成分，**不作为独立第九域**；D3/D7/D8 三者
分属不同域，禁止重复计权；每域在聚合层只贡献一个归一化分值。

## 三、指标适用性矩阵（空间类型 × 活动阶段）

| 指标 | open | corridor | 阶段敏感性 | 阶段规则 |
|---|---|---|---|---|
| D1 密度 | 适用 | 适用 | 无 | 参考界按阶段分档（候选） |
| D2 流量 | 适用 | 适用 | **有** | 常态/live：流量正向；exit：通行量为正常行为，方向按阶段重标（候选重标规则），评分方向暂缓直至会签 |
| D3 滞留 | 适用 | 适用（bottleneck 时关键） | 有（live/exit 适用，entry 降级） | entry 阶段滞留口径不评分（not_applicable） |
| D4 速度 | 适用 | 适用 | 有 | corridor 按阶段定义速度下限（候选）；未定义下限 → 方向未定暂不评分 |
| D5 方向集中度 | 适用 | 适用 | 有 | 瓶颈处高集中可能为有序排队（非风险），开放区对冲流为风险——**与场景联动，不单维度判读**；阶段未定 → 暂不评分 |
| D6 逆向比例 | **不适用** | 适用（关键） | 无 | 以主方向已配置为前提；未配置 → not_applicable |
| D7 停留 | 适用 | 适用 | 有（live/exit 适用，entry 降级） | 同 D3 阶段规则 |
| D8 趋势 | 适用 | 适用 | 无 | 继承母指标适用性；母指标 not_applicable → D8 同态 |

**速度与停留的适用性由空间类型与活动阶段共同决定**（上表）；任一
适用性输入缺失时该指标输出 not_applicable 并登记原因，不补 0。

## 四、主方向配置规则（D6 前提）

- corridor 区域必须配置 `main_directions`（主方向集合，可含 1–2 个
  主方向）方可计算 D6；
- 主方向来源：外部标注（场景调查/人工确认），禁止从当前观测数据
  循环估计；
- 配置变更须变更 ROI/配置版本号并留痕；
- 未配置 → D6 not_applicable（原因 `main_direction_unconfigured`）；
- 方向未会签确认的指标（D2 散场重标、D4 阶段下限、D5 阶段判读）
  输出 not_applicable（原因 `direction_pending_signoff`），M3 不得
  编码其评分方向。

## 五、关键性与未定方向处理

| 域 | 关键性 | missing 处理（候选规则） |
|---|---|---|
| D1 | 关键 | missing → 触发非补偿约束评估（拆分文档 〇.4 机制 2） |
| D2 | 一般 | 降级参与（gap 类事件降级口径标注） |
| D3 | 关键（bottleneck） | 可靠口径缺失 → missing |
| D4 | 一般 | 物理不可用 → missing |
| D5 | 一般 | 降级参与 |
| D6 | 关键（corridor） | 非 corridor → not_applicable（不算缺失） |
| D7 | 一般 | 降级参与 |
| D8 | 一般 | coverage_gated → missing |

## 六、避免重复计权规则

1. D3（滞留增长/超时未动）与 D7（停留时长分布）不得同时以原始计数
   与时长双重计权：D3 用人数与增长率，D7 用时长中位；
2. D8 仅修正其母域，母域已计入的原始量不得在 D8 再次计权；
3. 同一数据源原始量（如 tracks 速度）不得在多个域重复作为独立标量
   （速度只入 D4）。

## 七、决策用例（设计自测，实现后转为回归用例）

1. **正常**：open 区 live 阶段，八域输入齐全 → 适用集 {D1..D8}（D6
   not_applicable，非 corridor）；
2. **方向未定**：corridor 未配置 main_directions → D6 not_applicable
   （不算缺失）；D2 散场方向未会签 → not_applicable(direction_pending_signoff)；
3. **阶段降级**：entry 阶段 → D3/D7 not_applicable；
4. **corridor 完整**：corridor + 主方向已配置 + live 阶段 → D6 适用
   且关键；
5. **四轴非法**：activity_phase 取值非法 → 该区域全指标
   not_applicable(config_invalid)，不输出评分。

# RQ2 第三批 CSI 方法设计（2026-11-28，复审 §五 并行授权起草）

状态：**设计稿，未实现**。本批只做申报书公式对照、指标映射、归一化方案、
质量门控与合成测试设计；**不实现正式 CSI 评分、不冻结阈值**（复审 §五）。

## 一、CSI 维度与指标映射（对照第二批B v1.1 输出）

| CSI 维度（申报书） | 数据源指标（zone_metrics_dynamic v1.1） | 口径要点 |
|---|---|---|
| 拥挤度（密度） | `zones[z].density.mean_per_m2 / peak_per_m2` | 仅 physical_ok 且 usable；当前为轨迹对照口径（§4.7 建议改检测口径，待确认） |
| 流动强度（流量） | `flow.q_in/out_confirmed_per_s`、`q_*_cross_gap_per_s` | confirmed 为观测口径；cross_gap 单列 |
| 滞留水平 | `stagnation.N_stag`、`growth_per_s` | 可靠口径 = observed+lower_bound；estimated 单列 |
| 运动状态（速度） | `speed.person_median_mps / pair_p90_mps` | min_samples 门控；物理不可用为 None |
| 方向有序性 | `direction.resultant_R` | 开放与通道区域均输出 |
| 通道秩序 | `direction.reverse_ratio` | 仅 corridor（zone_type 判定，复审三.1） |
| 变化趋势 | `trends[z].slope_per_min / trend` | 覆盖率门控（coverage_gated）后才有判读 |
| 数据质量 | `usable / coverage / n_excluded_pairs / calibration.*` | 各维度的置信输入 |

申报书具体公式系数与维度权重待黄完成公式对照后回填"CSI 维度"列精确表述；
上表为映射基线。

## 二、归一化方案（设计，未冻结）

1. **零值与不可用的区分是归一化前提**：None（不可评估）不得参与归一化，
   也不按 0 处理；真实零值（空场）按 0 归一。
2. 每维度的归一化函数 `f(x) ∈ [0,1]` 采用**分段线性 + 饱和**：
   `f(x) = clamp((x - x_lo) / (x_hi - x_lo), 0, 1)`，x_lo/x_hi 为候选分位点
   （初稿取历史合成分布的 P10/P90，正式阈值第三批末另行冻结）。
3. 逆向指标（如逆向比例、滞留增长）取 `1 - f(x)`。
4. 多窗口聚合：时间窗口统计按 CSI 更新周期抽取（职责边界见设计文档 §8.3），
   聚合方式默认为最近可用窗口 + 趋势斜率修正（具体公式随评分实现确定）。

## 三、质量门控（设计）

1. **窗口级**：usable=False 的窗口不产出任何归一化输入；coverage_gated 的
   趋势判读视为不可用。
2. **指标级**：None 指标 → 该维度置信度 0 并显式标注缺失原因
   （physical_ok / min_samples / 无可靠对）。
3. **数据级**：契约硬校验（load_tracks / load_run_metadata）失败即拒绝，
   不进入评分；部分行绑定缺失、非整数参数等显式拒绝（复审三.4/三.5）。
4. **口径级**：轨迹对照人数不得作为完整区域人数参与拥挤度评分
   （§4.7，待检测口径落地）。

## 四、合成测试设计（第三批测试用例规划）

在 `code/tests/hand_cases_csi/`（新建，专用校验器复用深比较模式）规划
c 系列用例，全部手算可复核：

- c01 单窗口全维度基准（各指标已知值 → 归一化特征向量）；
- c02 密度越限序列（P90 以上 → 饱和 1）；
- c03 滞留增长 + 逆向叠加（多维度同时极端）；
- c04 质量缺失场景（usable=False 窗口 → 该维度置信 0，其余维度不受影响）；
- c05 None 与真实零值混合（空场窗口 + 正常窗口交替）。

预期结果与数学依据随实现逐例提交；评分逻辑本身第三批末另行评审，
不在本 PR 范围。

## 五、与现有模块的边界

- 输入仍一律走 v1 + 动态模块输出，不绕过质量门控；
- 本批不修改 zone_metrics_v1.py / zone_metrics_dynamic.py 的计算语义
  （第三批只做只读消费与新测试目录）；
- CSI 更新周期与 M-out-of-N 确认属消费侧职责（设计文档 §8.3）。

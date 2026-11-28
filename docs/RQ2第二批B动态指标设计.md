# RQ2 第二批B：动态指标设计与实现（2026-11-27）

状态：**已实现并测试通过**（`code/scripts/zone_metrics_dynamic.py` +
`code/tests/run_hand_cases_dynamic.py`，12 个手算用例全绿，CI job
`hand-cases-dynamic` 已追加）。本文档前半部分（§〇–§七）为设计口径存档，
公式/单位/质量门控与实现一致；§九记录实现状态、输出 schema 与已知局限。
正式 CSI 阈值**仍未冻结，未实现正式评分**。所有指标消费 v1 静态基础（区域
归属、标定、事件分类、停留质量标记 + 观测级导出 `zone_observations.csv`），
不绕过 v1 质量门控。

**与申报书 CSI 指标的对应关系为初步映射，黄在做 CSI 公式对照时需与申报书
原文逐条核对后方可引用**；下表"CSI 维度"列仅为占位说明。

## 〇、通用约定（适用于全部动态指标）

1. **时间基**：采样间隔以视频时间轴（1/fps）为准；时间戳异常（重复/倒序/
   非有限）的观测对不参与速度/dt 计算，只作估计并透传 v1 质量标记
   （`observations_duplicate_ts` 等）。名义间隔诊断值 `estimated_frame_dt_s`
   仅供 CSI 侧质量门控参考。
2. **空间基**：物理量（速度、物理密度相关）要求标定 `valid` 且**绑定校验通过**
   （相机/分辨率/坐标系一致或已声明换算）；否则该指标输出 None（不可评估），
   不得用像素口径冒充。像素口径仅可作调试对照指标。
3. **事件输入**：流量类指标区分五类事件（confirmed/cross_gap/appearance/
   disappearance/gap）；`confirmed` 仅为观测口径的跨界，**流量结果必须标注
   "非无误差的实际跨界次数"**。
4. **零值与不可用**：无有效数据（全窗口无效帧、标定不可用、样本不足）→ None；
   有有效数据但真实为零（无人、无人逆向、全静止）→ 真实 0.0。两者严格区分。
5. **时间窗口**：默认滑动窗口 W（候选 30 s/60 s，暂不冻结），窗口对齐规则
   左闭右开；窗口内有效帧比例 < 候选阈值 80% 时，该窗口聚合指标输出 None。
6. **单位**：速度 m/s；流量 人/s（或 人/min，交付时统一）；密度 人/m²；
   比例/集中度无量纲；时长 s。

## 一、物理速度（个体与区域统计）

- **公式**：个体对速度 `v = ||P₂ − P₁|| / Δt`，P 为地面落脚点坐标（m），
  Δt 取视频名义帧间隔（连续帧）或端点 ts 差（≥2 帧间隔时按帧号差加权）；
  区域速度 = 窗口内该区域有效个体速度的中位数（另给 p90 作对照）。
- **单位/空间条件**：m/s；要求标定有效 + 绑定通过 + 区域内投影非奇异；
  截断框参与计算但透传质量标记。
- **输入/窗口/门控**：v1 帧级归属 + 地面坐标；连续观测对（gap==0）；ts 有效
  非重复；有效样本 < 候选 N_min=3 时中位数输出 None（p90 同）。
- **零 vs 不可用**：区域内无人 → None；人静止 → 0.0。
- **手算合成用例（预期）**：合成标定 0.05 m/px 仿射，fps=10。个体落脚点
  帧 0 于像素 (100, 50) → 地面 (0.0, 2.5)；帧 10 于 (101, 50) → (0.05, 2.5)。
  `v = 0.05 m / 1.0 s = 0.05 m/s`。预期：个体速度 0.05；区域中位数 0.05。
  缺口跨界对（帧 10→15 合并）不参与，只列估计。
- **CSI 维度（占位）**：流动/疏散速度。

## 二、流量（进出率）

- **公式**：窗口内 `Q_in = N_enter_confirmed / W`，`Q_out = N_exit_confirmed / W`
  （人/s）；cross_gap 事件单列 `Q_est` 并标注估计口径；appearance/disappearance/
  gap 不计入确认流量，只列参考计数。
- **单位/空间条件**：人/s（或 人/min）；open/corridor 均适用；物理量不要求
  标定（计数口径），但物理密度联动输出需标定。
- **输入/窗口/门控**：v1 事件分类分列统计 + 窗口 W；窗口有效帧比例 ≥ 80%；
  轨迹质量（遮挡/截断）通过质量标记透传。
- **零 vs 不可用**：窗口无有效帧 → None；有帧无 confirmed 事件 → 0.0。
- **手算合成用例（预期）**：fps=10，W=10 s（100 帧）。1 条轨迹 confirmed
  进入 A 区、1 条 confirmed 离开 → `Q_in = Q_out = 1/10 = 0.1` 人/s；
  另有 1 次 cross_gap 进入 → `Q_est_in = 0.1` 单列。
- **CSI 维度（占位）**：进出通量/集散强度。

## 三、方向集中度（resultant length）

- **公式**：窗口内区域速度向量集合 {vᵢ}，合成向量 `V = Σvᵢ`，集中度
  `R = ||V|| / Σ||vᵢ|| ∈ [0, 1]`；R→1 高度同向，R→0 各向混乱。
- **单位/空间条件**：无量纲；open/corridor；需速度指标可用（标定门控）。
- **输入/窗口/门控**：有效速度向量（同速度门控）；有效样本 < N_min=3 → None；
  Σ||vᵢ|| ≈ 0（全静止）→ 不可定义，输出 None（不输出 0 或 1）。
- **零 vs 不可用**：样本不足/全静止 → None；完全同向 → 1.0（真实值）。
- **手算合成用例（预期）**：4 人：3 人 +x 方向 0.5 m/s，1 人 −x 方向 0.5 m/s。
  `||V|| = |1.5 − 0.5| = 1.0`，`Σ||vᵢ|| = 2.0` → `R = 0.5`。
- **CSI 维度（占位）**：有序度/方向一致性。

## 四、通道逆向比例

- **公式**：corridor 区域主流方向 d̂（由区域定义或合成向量方向判定）下，
  `逆行比例 = N(vᵢ·d̂ < 0) / N_valid`。
- **单位/空间条件**：无量纲（或 %）；仅 corridor 类型；主流方向必须在区域
  定义或配置中显式给出（人工定义，不自动推断——避免把混乱场景的错误方向
  固化）。
- **输入/窗口/门控**：有效速度向量 + 主流方向声明；N_valid < N_min=3 → None。
- **零 vs 不可用**：非 corridor → 不适用（None）；全顺向 → 0.0。
- **手算合成用例（预期）**：同上 4 人场景，d̂=+x → `逆行比例 = 1/4 = 0.25`。
- **CSI 维度（占位）**：秩序/逆行风险。

## 五、停留与滞留增长

- **公式**：滞留人数 `N_stag(t) = #{i: dwell_i ≥ θ_s}`（θ_s 候选 30 s，
  暂不冻结）；滞留增长 `G = ΔN_stag / Δt`（人/s）或窗口前后半窗差分。
  dwell_i 取 v1 停留段时长，**observed 与 estimated 分列统计**（estimated
  含插值/回退，不单独支撑结论）；lower_bound 段按"≥ 当前值"口径参与并标注。
- **单位/空间条件**：人、人/s；open/corridor；不要求标定（计数口径）。
- **输入/窗口/门控**：v1 zone_track_summary + dwell_status；窗口有效帧比例；
  截断段（窗口边界）标注为截断口径，不与全程停留混算。
- **零 vs 不可用**：无停留段数据 → None；无人达 θ_s → 0。
- **手算合成用例（预期）**：fps=10，W=50 s。轨迹 1 停留段 dwell=4.0 s
  （observed），轨迹 2 dwell=1.0 s（observed），θ_s=2 → `N_stag = 1`；
  轨迹 3 段 dwell 走 FPS 回退（estimated）dwell=3.0 s → estimated 列 `N_stag_est=1`，
  与 observed 分列，不合并进正式值。
- **CSI 维度（占位）**：滞留风险/拥堵累积。

## 六、状态变化趋势

- **公式**：对窗口内时间序列指标 x(t)（物理密度/流量/滞留）做趋势判定：
  最小二乘斜率 `k`（单位/分钟），输出 `{trend: rising|falling|stable, slope: k}`；
  stable 判定 |k| < ε（ε 按指标量纲分别给候选值，暂不冻结）。
- **单位/空间条件**：斜率单位随指标；跟随底层指标的空间门控。
- **输入/窗口/门控**：窗口内 ≥ 候选 5 个有效采样点且有效比例 ≥ 80%，否则 None。
- **零 vs 不可用**：数据不足 → None；水平序列 → slope=0.0 + stable（真实值）。
- **手算合成用例（预期）**：密度序列（每秒 1 点）[0.1,0.12,0.14,0.16,0.18]
  → 最小二乘 slope = 0.02/人/m²/s → rising。
- **CSI 维度（占位）**：状态恶化/缓解趋势。

## 七、时间窗口统计（聚合口径）

- **公式**：对占用/密度/流量/滞留/速度在窗口 W 上输出
  `{mean, max, p95, n_valid_samples}`；滚动窗口步长 S（候选 = W/2，暂不冻结）。
- **单位/空间条件**：随底层指标；窗口对齐左闭右开 `[t, t+W)`。
- **输入/窗口/门控**：底层指标 + 质量标记；窗口有效帧比例 < 80% → 全组 None。
- **零 vs 不可用**：窗口无有效数据 → None；全窗口真实为零 → 0 组真实值。
- **手算合成用例（预期）**：占用序列 [0,1,2,1]（4 个有效帧）→
  mean=1.0, max=2, p95=1.85（线性插值百分位口径，交付时固定并文档化）。
- **CSI 维度（占位）**：全部 CSI 指标的时间聚合层。

## 八、实现状态（2026-11-28 复审 ADJUST WITH PARTIAL ACCEPTANCE 后更新至 v1.2）

### 8.1 模块与入口

- 模块：`code/scripts/zone_metrics_dynamic.py`（纯标准库，确定性）。
- 入口：`compute_dynamic(obs_rows, track_rows, frame_rows, zone_names,
  summary_rows, quality, cfg)`，`cfg` 为 `DynamicConfig`（fps、window_frames、
  step_frames、v_stationary、theta_stag_s、min_samples、coverage_min、
  main_directions、trend_eps、min_trend_points、lost_frames、timeout_frames；
  阈值均为候选值，未冻结；**全部参数在构造时做范围硬校验**，非法值显式
  ValueError，不静默回退）。
- 输入全部来自 `zone_metrics_v1.compute` 输出，其中 `obs_rows` 为观测级导出
  （列序见 `OBSERVATION_HEADER`）。

### 8.2 在线状态机与无未来数据保证（复审 P0 整改核心）

- 在区快照 `_online_in_zone` 按**窗口末帧**逐轨迹推导，只用 ≤ 窗口末的观测：
  - `observed`：末次观测距窗口末 ≤ lost_frames（候选 5 帧@10fps）；
  - `lost`（短时丢失）：> lost_frames 且 < timeout_frames（候选 10 帧），
    **保留在区**、质量降级 estimated；
  - `inactive`（超时失活）：≥ timeout_frames，**移出在区集合，不等价真实离开，
    不生成任何退出事件**（复审明确要求）；
  - 已跨界（后继同轨段首 ≤ 窗口末）不在区，退出由流量事件表达。
- 段语义：轨迹在观测缺口/无效帧处切分为段；停留时长按**当前连续有效段**
  累计（段内异常时间戳或 FPS 回退 → estimated）；退出未发生 → lower_bound。
- **outside 段保留（P0.1，v1.2）**：`__outside__` 观测与驻留段不丢弃——
  区外观测是确认区域退出的依据（A→outside 的 out_confirmed 由后继
  outside 段首帧确认）；区域聚合（人数/滞留/流量）时排除区外人员。
- **因果性回归（复审 §二）**：除 d13 截断一致性外，校验器内置三组
  **真正不同未来轨迹**对照——S1 前缀在 A、未来分化（消失/返回 A/进入 B/
  出区滞留）；S2 前缀内 A→outside、未来分化（持续区外/outside→A/
  A→outside→B），并验证 outside 段确认退出（w1 A.out_confirmed==1）；
  S3 前缀含短时丢失（缺口恰为 lost_frames 边界）与无效帧间隔。共同前缀
  已完成窗口的输出在所有未来变体（含截断）间逐键一致。
- **无未来信息泄漏**：退出事件可用时刻不得早于其确认观测——跨界事件取后继
  段首帧，消失事件取段末帧+1，缺口事件取恢复帧；同一输入前缀截断重跑，
  前缀窗口输出逐键相等（校验器内置 prefix_consistency 场景，d13 输入截断
  到前 20 帧验证）。

### 8.3 输出 schema（每窗口 × 每区域，v1.1）

- **统一物理可用状态（复审三.3）**：`physical_ok` 由 v1 summary 的
  area_m2 承载（标定有效 ∧ 绑定通过 ∧ 投影非奇异 ∧ 非重叠调试区域），
  density/speed/direction 全部只消费该状态，禁止像素口径或重叠调试 ROI
  绕过门控。配置整数参数（window/step/min_samples/lost/timeout/
  min_trend_points 及 v1 侧 n_frames）**禁止静默截断**，非整数/布尔显式
  ValueError（复审三.4）。
- 窗口级：`index / frame_start / frame_end / coverage / usable /
  n_excluded_pairs / trend_realtime（截至本窗口的实时趋势）/ calibration
  {source, version, valid, binding_mismatch} / zones`；usable = 窗口内 valid
  帧比例 ≥ coverage_min（候选 0.8），不可用时该区域聚合指标一律 None。
- 时间窗口统计：`mean_occupancy / max_occupancy`（occupancy 覆盖信息在
  coverage 字段）；**窗口级物理密度** `density {mean_per_m2, peak_per_m2}`
  （usable 且物理可用时，否则 None）。
- 流量 `flow`：`in_confirmed / out_confirmed / in_cross_gap / out_cross_gap /
  in_appearance / out_disappearance / in_gap / out_gap / uncertain_in /
  uncertain_out / q_*_per_s / window_duration_s / valid_obs_duration_s /
  coverage`；**按区域分列**。confirmed 为观测口径，非无误差的实际跨界次数。
- 物理速度 `speed`：连续有效观测对（同区、帧差==1、两侧 ts_status=ok、
  t2>t1、地面坐标可用）；**min_samples 真实门控**（对数/人数 < min_samples
  时相应中位数/p90 为 None，n_pairs/n_persons 照常输出）；物理不可用时 None。
- 方向集中度/逆向比例 `direction`：**合成向量 R 独立于主方向配置**
  （开放区域无 main_directions 时仍输出 R 与移动对计数）；**逆向比例实际
  判断 zone_type，仅 corridor 适用**（复审三.1：开放区域即使配置
  main_directions，reverse_ratio=None、main_direction=None、n_reverse_pairs=0，
  R 与移动对计数保留）；静止对单独计数不进分母。
- 滞留 `stagnation`：`N_stag`（可靠口径 = observed+lower_bound，estimated
  单列不计入）、`N_stag_by_basis / in_zone_by_basis / in_zone_total`、
  `growth_per_s / growth_dt_s / growth_basis`；**增长分母 = 相邻可评估统计
  时点的实际时间差**（t_now=窗口末时刻），前一窗口不可评估 → growth=None、
  growth_basis="prev_unusable"，时点重合 → "degenerate_dt"。
- 趋势 `trends`：最小二乘斜率 per minute + 元数据 `n_points /
  n_valid_points / coverage / coverage_gated / coverage_min / time_axis /
  zero_vs_none`（None 窗口不计入回归但计入分母）；有效点 <
  min_trend_points → None；**覆盖率参与质量门控（复审三.2）**：有效点比例
  < coverage_min 时 slope/trend 一律 None（coverage_gated=True），防止大片
  缺失窗口上的趋势被误读。

### 8.4 合成用例（21 例，全部手算可复核 + 前缀一致性场景）

`code/tests/hand_cases_dynamic/`（fps=10、合成标定 0.05 m/px 仿射）：
d01–d12（静止/通行/双向/逆向/中断/异常 ts/无标定/绑定失败/全无效/真实空场/
跨窗口滞留/趋势）；d13 轨迹消失后连续空场窗口（超时失活移出、消失事件
可用时刻=末帧+1）；d14 短时丢失恢复+超时失活（双轨迹缺口/失活/恢复组合）；
d15 跨窗口边界确认退出（q_out_per_s=1.0）；d16 窗口长≠步长的增长时间轴
（dt=实际时点差，末窗 degenerate_dt）；d17 min_samples 门控（中位数/R/逆向比
全 None，密度不受影响）；d18 开放区域 R 独立于主方向；d19 无标定窗口级密度
None；d20 中间无效窗口（prev_unusable 降级 + 趋势覆盖率 0.8）；d21 有效空场
+ 完整帧状态（真实零值）。校验器另含 **prefix_consistency**（相同前缀不同
未来轨迹的在线输出一致性，无未来数据泄漏验证）。深比较、未知期望键报错、
None 只等于 None、数值容差 1e-9。

### 8.5 已知局限（交付声明）

1. θ_stag_s（2 s）、v_stationary（0.1 m/s）、coverage_min（0.8）、
   min_samples（3）、lost_frames（5 帧）、timeout_frames（10 帧）、
   min_trend_points（5）均为候选值，**未冻结**。
2. confirmed 流量为**观测口径**的跨界计数，不宣称为无误差的实际跨界次数；
   超时失活不等于真实离开；含插值/降级的时长未经说明不得称为严格下界
   （estimated 单列即为此设）。
3. 物理速度首版只用连续有效对，丢帧/缺口区间的速度不估计。
4. 逆向比例仅在声明主方向的通道区域定义；开放区域只有 R 与计数。
5. 合成标定仅用于开发/测试/展示，窗口级输出标注来源与版本，禁止与实测混用
   （正式标定接口仍待陈确认，`docs/标定接口确认材料.md` 为讨论基础）。

## 九、落地顺序与验收口径（存档：实际已按此完成）

1. 实现顺序：流量（二）→ 时间窗口统计（七）→ 速度（一）→ 方向集中度（三）/
   逆向比例（四）→ 滞留（五）→ 趋势（六）；速度及其下游需要标定，先用合成
   标定 + 绑定通过 fixture 闭环。
2. 每个指标按本文档"手算合成用例"先落 fixture（第二批B用例目录
   `code/tests/hand_cases_dynamic/`，专用校验器 `run_hand_cases_dynamic.py`
   复用 v1 严格比较模式），再实现。
3. 与第二批A的衔接：输入一律走 v1 输出（帧级占用 + track summary + 观测级
   导出 + 质量报告），不绕过 v1 质量门控；物理指标 None 语义原样透传。
4. CSI 对应关系：待黄完成申报书公式对照后回填"CSI 维度"列；**不冻结阈值、
   不实现评分**，评分逻辑属阶段三系统集成时另立契约。

# CSI M4 有效指标集合与质量门控规则表（设计稿 v3，2026-11-30 终审统一）

状态：**规则表设计 v3**（按 2026-11-30 终审裁定 §三统一）。M4 实际模块
实现等待两 PR 合并后按放行建立 rq2/csi-m2-m4-v1 分支实施。候选阈值
参数化，正式值未冻结。

v3 变更对照（相对 v2）：

1. 门控决策表按终审口径重写：A/B/C/D 判定条件显式列举，**未匹配
   可计算条件时默认 unavailable，不得默认 D**；
2. 关键性显式化：D1 始终关键；D3 在瓶颈或瓶颈属性未确认时关键；
   D6 在单向 corridor 场景关键；D2/D4 默认一般指标（特殊配置另行
   版本管理）；修正决策用例中的关键性冲突（六项有效、七项适用且
   存在非关键缺失 → partial，非 computable）；
3. **degraded 默认不进入正式有效集合 V**；
4. 真实空场密度 0 有效，但没有速度或方向样本时**不得补 0**；
5. 三机制收敛：机制 1 = 关键缺失禁止评分；机制 2 = 仅可靠 valid
   关键指标严重异常触发（degraded 下界不触发）；机制 3 = 有效高
   密度独立立即升级（不被普通平均或持续确认抵消）；当前仅实现候选
   触发条件与证据输出，**不实现实际等级赋值**；
6. M4 职责边界：只负责评分资格、有效集合、质量原因及候选触发证据，
   **不计算 CSI 或实际人群等级**；有效高密度与其他关键域缺失同时
   发生时 CSI 及普通等级保持 null，独立密度提示另列，最终映射在
   M5/M6 确认；
7. D5/D6 输入条件与 M2 v3 §七保持一致。

依据：`docs/RQ2第三批CSI工程拆分.md` 〇.4/〇.5、PR #19 M1 质量输出语义
（physical_ok / geometric_ok / numerator_ok / scoring_eligible /
degraded_lower_bound）、`docs/CSIM2四轴与适用性规则表.md`（v3）。

## 一、指标状态四值

| 状态 | 定义 | 聚合行为 |
|---|---|---|
| `valid` | 输入齐全且通过质量门控 | 正常参与归一化与聚合 |
| `degraded` | 可用但可靠性降级（下界/降级口径/低覆盖） | **不进入正式有效集合 V，也不参与机制 2/3 候选触发**；仅作质量面板标注 |
| `missing` | 数据缺失/质量不足/不可评估 | 不参与分值；按关键性触发约束评估；**禁止补 0** |
| `not_applicable` | 真实结构不适用（M2 v3 边界） | 不参与适用集合，分母不含；不算缺失 |

## 二、门控决策表（A→B→C→D，先命中先生效）

| 优先级 | 名称 | 触发条件 | 输出 |
|---|---|---|---|
| **A** | 非法输入 | 输入或配置非法：v1.3 契约硬校验失败、四轴/区域用途/主方向取值越出词表、整数参数静默截断等 | `fault`：拒绝输入，不产出任何指标与 CSI；登记原因码 |
| **B** | 关键缺失/不可评分 | 任一适用**关键域**非 valid 或不可评分；必要配置未就绪；适用/有效集合为空；或非关键缺失导致有效集合未达候选最低条件 | `unavailable`：CSI/level 为 null，输出质量面板 + 原因码 + 可用人数/趋势，**不产生分值** |
| **C** | 非关键缺失 | 全部适用关键域 valid ∧ 部分非关键域 missing/degraded ∧ 有效集合满足候选最低条件 | `partial`：分值（降级标注）或仅质量面板（按参数化策略） |
| **D** | 完全可算 | 全部适用评分域 valid 且满足候选最低条件 ∧ 无硬失败 | `computable`：完整 CSI + 参与维度、质量状态、触发依据 |

**未匹配任何可计算条件时默认 unavailable，不得默认 D。**

口径说明：正常开放区域无标定或方向未会签属于**适用指标缺失**
（D1/D4 等 missing → 落入 B），**不等于适用集合为空**；适用集合为
空仅指 M2 判定无任何适用域（极罕见，同为 B）。

## 三、每指标数据源与质量条件

| 指标 | 数据源 | 必需条件 | 降级条件 | missing 原因码 |
|---|---|---|---|---|
| D1 密度（**始终关键**） | dets + 物理标定 | 标定 applicable ∧ 完整 ROI 在标定域内 ∧ 分子可靠 ∧ scoring_eligible | 部分截断排除 → degraded_lower_bound（不入 V）；低覆盖窗口标注 | calibration_invalid / roi_extends_beyond_calibration_domain / numerator_insufficient / no_calibration_domain / roi_projection_singular / binding_mismatch / debug_overlapped_roi / not_measured_calibration / low_window_coverage |
| D2 流量（一般） | tracks | 有效轨迹观测 ∧ 帧状态完整 ∧ 时间基合法；正式默认仅 confirmed，cross_gap 仅诊断 | cross_gap 推断分列诊断 | tracks_insufficient / timebase_invalid / frame_status_incomplete / direction_pending_signoff |
| D3 滞留（**瓶颈或瓶颈属性未确认时关键**） | tracks + 在线状态机 | 同 D2 ∧ 在线语义（无未来数据泄漏）∧ 人数与增长率成分输入质量合格（分别归一化与合成属 M3，M4 只查成分输入及质量） | 短时丢失/缺口 → 停留质量降级（estimated 不作可靠下界） | 同 D2 / region_purpose_unconfigured |
| D4 速度（一般） | tracks + 物理标定 | 同 D2 ∧ 标定 applicable ∧ 速度向量/标定/坐标/样本条件满足 | 物理不可用 → missing（不降级为像素速度冒充） | calibration_invalid / tracks_insufficient / insufficient_samples |
| D5 方向集中度（一般） | tracks | 同 D2 ∧ 物理口径速度向量有效样本数 ≥ min_samples（候选）；输入条件与 M2 v3 §七一致 | 样本不足 → missing | insufficient_samples / tracks_insufficient |
| D6 逆向比例（**单向 corridor 场景关键**） | tracks | corridor ∧ 主方向已配置（单主方向边界，双向为候选）∧ 同 D2；主方向与配置版本实际传入动态计算 | — | main_direction_unconfigured / insufficient_samples / not_applicable(非 corridor) |
| D7 停留（一般） | tracks + 帧状态 | 同 D2 ∧ dwell_status 综合判定 | 含插值估计时长标注 estimated 属性，不宣称为严格下界 | dwell_quality_insufficient / region_purpose_unconfigured |
| D8 趋势 | 动态窗口序列 | **diagnostic_only**（拓扑会签前）：仅输出诊断成分，不入评分分母；coverage 参与其诊断可用性判定 | 母指标 degraded → 趋势诊断同态标注 | coverage_gated / insufficient_windows |

## 四、全局质量条件

1. **物理标定**：正式评分仅接受实测标定（source=measured ∧
   valid ∧ 会话绑定）；synthetic 仅 debug 模式；raw_calib 与
   effective_calib 严格区分（PR #19 P0.1）；
2. **会话绑定**：标定 session 与 run session_id 必须一致；实测标定
   缺 session 或 run 缺 session_id → 标定不适用（D1/D4 missing →
   按 B 级处理）；绑定字段部分行缺失 → 显式拒绝或降级；
3. **可靠物理分子**：密度分子排除计数 >0 → degraded_lower_bound
   （不入 V）；全部被排除 → missing（numerator_insufficient），
   **不得误判真实空场**；
4. **有效帧覆盖**：valid_frame_coverage < 候选门槛 → 窗口
   degraded_low_coverage；若因此关键密度 scoring_eligible false →
   落入优先级 B（unavailable），不得按 partial 放行；
5. **样本数**：每指标最少有效样本数候选参数，不足 → missing
   （insufficient_samples）；**真实空场密度 0 是有效观测，但没有
   速度或方向样本时不得补 0**（样本缺失记 missing）；
6. **正式输入契约**：v1.3 完整校验——任一失败即优先级 A（fault）；
7. **配置整数参数**（n_frames 等）：禁止静默截断，非法即 A 级拒绝。

## 五、关键指标必需条件

- D1 始终关键：D1 missing/degraded/不可评分 → 优先级 B
  （unavailable），并触发非补偿约束评估（禁止以其他维度低分平均
  "补偿"出正常分）；
- D3 在瓶颈或瓶颈属性未确认时关键；bottleneck 未确认不解除关键性；
- D6 在单向 corridor 场景关键；非 corridor → not_applicable（结构）；
- D2/D4 默认一般指标，特殊配置另行版本管理；
- 关键指标 valid 但值严重异常越过候选极端线 → 机制 2；
- 关键指标 valid 且物理密度达候选高阈值 → 机制 3。

## 六、有效指标集合与适用集合分母

- **适用集合** A：按 M2 v3 判定的适用评分域（D1–D7 候选集；D8
  diagnostic_only 不入 A；not_applicable 仅限真实结构不适用）；
- **有效集合** V：A 中通过**统一可靠资格**（指标 ∈ A ∧ 必要配置就绪 ∧
  status = valid ∧ scoring_eligible 为严格布尔 true ∧ 原始值有限合法且
  必需成分完整）的域；**degraded 默认不入 V**；禁止 bool("false") 等
  宽松转换；valid 但 value=None / 资格 false / 配置未就绪一律不入 V；
- 有效比例 = |V| / |A|；候选最少域数参数化，**不冻结**；
- 聚合等权在 V 上重新归一化（missing 维度不分摊权重）；
- |V| = 0 或 A 为空，或未达候选最少域数 → 优先级 B（unavailable）。

## 七、三机制（终审收敛，禁止混用）

1. **机制 1 —— 关键缺失禁止评分**（数据层，优先级 A/B）：输入非法
   → fault；关键输入缺失/关键域不可评分 → unavailable，不产生分值；
2. **机制 2 —— 可靠关键指标异常约束**（聚合资格层）：仅 **valid**
   关键指标出现严重异常（越过候选极端线）时触发约束（限制最低等级
   或独立升级，候选策略，不改变指标数值）；**degraded 不参与机制 2**
   （下界/降级口径既不是 V 成员也不构成异常证据）；
3. **机制 3 —— 有效高密度独立立即升级**（聚合层开关，候选）：密度
   **valid** 且独立越过候选高密度阈值 → 独立立即升级；**不被普通
   平均或持续确认机制抵消**；不得定义为独立加权。

**当前仅实现候选触发条件与证据输出，不实现实际等级赋值。**

并发语义：有效高密度与其他关键域缺失同时发生时，**CSI 及普通等级
保持 null**（机制 1 优先），独立密度提示另列（密度 valid 值 + 阈值
+ 触发依据），最终等级映射在 M5/M6 确认。

**M4 职责边界**：M4 只负责评分资格、有效集合、质量原因及候选触发
证据；**不计算 CSI 或实际人群等级**（M3 归一化 / M5 聚合 / M6 等级
映射继续 HOLD）。

## 八、决策用例（v3，实现后转为回归用例）

1. **正常**：open 区 live，D1–D5/D7 全 valid（D6 非 corridor 不适用、
   D8 diagnostic_only 不入分母）→ D（computable），分母 |A|=6；
2. **非关键缺失→partial**：七项适用（含 D6 corridor），六项 valid、
   一项非关键 missing（如 D5 样本不足），关键域（D1/D3/D6）全 valid
   且 |V| 达候选最低 → **C（partial）**，非 computable；
3. **真实空场**：真实有效空场 → D1=0.0（valid，真实零值）；无速度/
   方向样本 → D4/D5 missing（**不得补 0**）；D1 关键但 valid → 按
   非关键缺失路径评估（C 或 D 视 |V|）；
4. **低覆盖致关键密度不可评分**：coverage < 候选门槛 → D1
   scoring_eligible false → 关键域不可评分 → **B（unavailable）**；
5. **标定失配**：标定 session 不匹配 → D1/D4 missing → 关键域 D1
   不可评分 → **B（unavailable）**（人数消费保留，质量面板给原因码）；
6. **关键主方向缺失**：单向 corridor 未配置主方向 → D6 missing
   （关键域）→ **B（unavailable）**，不借 not_applicable 规避；
7. **配置非法**：四轴/区域用途取值越出词表 → **A（fault）**，
   config_invalid 登记；
8. **适用集合为空**：M2 判定无任何适用域 → **B（unavailable）**；
   （注：正常开放区无标定属指标缺失而非集合为空，落 B 但原因码
   不同：missing vs empty_set）；
9. **关键密度下界**：密度分子部分被排除 → D1 degraded_lower_bound
   → 不入 V；D1 始终关键 → **B（unavailable）**，触发依据记 numerator
   排除明细；
10. **非关键缺失不达标**：关键域全 valid 但 |V| < 候选最少域数 →
    **B（unavailable）**（有效集合不足，不产生分值）；
11. **高密度有效升级**：密度 valid 且越候选高阈值，其余关键域 valid
    → 机制 3 触发证据输出（升级提示）；实际等级赋值不在 M4；
12. **高密度并发关键缺失**：密度 valid 越阈值 ∧ D3（瓶颈关键）missing
    → CSI/普通等级保持 null（机制 1），独立密度提示另列，标注"最终
    映射待 M5/M6"；
13. **高密度无效不触发**：密度 degraded_lower_bound 越阈值 → 机制 3
    不触发（degraded 不得作为升级依据）；**关键密度降级（degraded）
    时整体 unavailable，机制 2/3 均不触发**，输出标注"升级未触发：
    密度非 valid"；
14. **方向未会签**：exit 阶段 D2 重标未会签 → D2 missing（一般指标）
    → 关键域全 valid 时按 C（partial）评估，不升级为 unavailable；
15. **valid 但资格 false 反例**（隔离）：状态 valid 而 scoring_eligible
    = false（如低覆盖剥夺资格）→ 不入 V；关键域资格 false →
    **B（unavailable）**，机制 2/3 不得触发（m4-15）；
16. **配置未就绪反例**（隔离）：指标 valid 但必要配置未就绪
    （config_not_ready 登记）→ 不入 V；关键域配置未就绪 →
    **B（unavailable）**，不虚构异常分值（m4-16）。

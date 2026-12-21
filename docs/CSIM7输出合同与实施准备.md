# CSI M7 输出合同与实施准备（M7-P0 交付）

> 授权：handoff v3.32《RQ2 M7-P0｜同源证据检查点与可解释输出合同设计》。
> 阶段定位：M7（可解释输出）实施**之前**的检查点阶段。一次性确定 M7 的
> 可信输入边界、字段来源、机制 3 证据语义、输出结构及验收标准。
> **本阶段不编写 `csi_explain.py` 生产实现，不冻结正式 schema，不修改
> Web 接口合同与实现；M7-P1 保持 HOLD，待本阶段独立复审通过后另行授权。**

## 0. 精确基线与范围

| 项 | 值 |
| --- | --- |
| Base main | `6da51d2b21017cbc13abc0acf6c5aa80fcdf8b04` |
| Base Tree | `c01fb6fe2fd00b6624a4ecb09ab05f41fb0e628a` |
| 分支 | `rq2/csi-explain-v1`（自 origin/main 创建） |
| 新增文件（白名单，仅此两个） | `docs/CSIM7输出合同与实施准备.md`、`code/tests/test_csi_explain_checkpoint.py` |
| 未触碰 | M1–M6 生产模块、#28/#31/#32 已验收产物、既有测试、CI、Web、handoff、根合同 |
| 执行环境 | 仓库根目录，`python code/tests/test_csi_explain_checkpoint.py`（托管 Python，全绿） |

合成证据隔离声明：全部区域配置、参考界、候选阈值线（high_density_threshold /
mech2_candidate_lines / M5 floors / M6 等级配置）均为合成测试夹具
（`candidate_test_labeled` 显式标注，证据留痕 `synthetic_fixture_not_real_cosign`），
仅驱动候选链路证据检查，**不冒充真实会签或实际采集结果**。40/70、N=3、最少
有效域 4 及测试密度候选线（0.05）均未冻结。

---

## 一、P0.1 可信输入设计：调用链与字段来源矩阵

### 1.1 调用链与消费纪律

```
trusted_consume（rq2_joint_consume.py，M1 双源 + M2 接线，构造带可信印记
  的 joint 与同次 loaded）
  → integrate_window（csi_window_integration.py:783，身份核验 → adapter
    （csi_window_adapter.py build_indicator_states）→ M4 质量门控
    （csi_quality_gate.py）→ M3 归一化（csi_inmv.py）→ 最终资格复核）
  → aggregate_candidate（csi_aggregate.py:543，M5 同源复核 + 候选聚合
    + 机制 2 候选下限）
  → LevelTracker.consume（csi_level.py，M6 有状态持续确认）
  → M7（csi_explain.py，M7-P1 待授权；只读组装，不新增评分算法、
    不重算权重、不重新执行等级确认）
```

M7 必须遵守的消费纪律（授权书 §三）：

1. **单次消费**：M6 为有状态模块，每个窗口结果仅消费一次；禁止为组装
   解释结果再次调用 M6 累计确认。M7 的解释输出与 M5/M6 消费处于同一次
   受信任调用中（解释数据来自该次调用的输入与返回，不二次驱动状态机）。
2. **不得仅凭 identity_echo 相同宣称可信同源**：身份绑定须经
   trusted_consume 实际构造 + integrate_window 同源核验；M5/M6 另有
   独立对账（M5 `_qualification_recheck` 重算集合结构，M6 拒绝状态
   `tracker_state_unchanged`）。
3. **可解释性来源路径**：M1 原始值 → adapter 指标状态/质量快照 →
   M4 门控证据 → M3 归一化 → M5 聚合 → M6 确认，每层原因链在对应模块
   输出中已有留痕（见 1.2 矩阵），M7 只读组装。

### 1.2 字段来源矩阵（READY = 现有产物直读；PENDING = 需上游最小补丁）

**表 1：integrate_window 实际输出直读（csi_window_integration.py:987–1021）**

| M7 目标字段 | 来源键 | 说明 |
| --- | --- | --- |
| 门控态（raw_gate_state / output_state） | `output_state` / `raw_gate_state` | M4 原始门控态；computable/partial/unavailable/fault |
| 适用性集合 A | `applicable` | M2 适用域 |
| 有效集合 V | `raw_valid_set` | M4 原始有效观测域 |
| 评分集合 V_score | `V_score` | M3 归一化后有效域（V_score ⊆ V ⊆ A 经 M5 复核） |
| 关键集合 Critical | `critical` | Critical ⊆ A |
| 逐域归一化分值/快照 | `scores.scores[D].score/raw/snapshot/...` | D3 快照含 `components`（N_stag/growth_per_s 原始值+单位+0–1 值）与 `weights`（域内等权 0.5/0.5） |
| M4 门控证据（机制 3） | `gating.trigger_evidence.mechanism3`、`gating.density_hint`、`gating.reason` | 见 §二分支覆盖表 |
| D7 在线状态 | `d7_online` / `d7_note` | 普通入口恒保守 pending |
| D6 备注 | `d6_note` | |
| 参考配置版本与摘要 | `reference_config.config_version` / `reference_config.digest` | 内容摘要指纹 |
| 最终候选资格 | `final_qualification.candidate_scoring_eligible/reasons/min_valid_domains` | 布尔仅对账，M5 独立重算 |
| 身份回声 | `identity_echo` | 仅展示，不作可信依据 |
| 窗口边界/索引 | `window.frame_start/frame_end/index` | |
| 时间基 | `time_base` | FIXED_FPS_TIME_BASE，视频相对时间 |
| 窗口配置 | `window_config` | normalize 后快照 |
| 版本 | `integration_version` / `rules_config_version` | |
| 正式合同字段 | `csi=None, level=None, formal_scoring_permitted=False, candidate_only=True` | 恒值，直接透传 |

**表 2：可信 joint / loaded 产物直读（rq2_joint_consume.py:482–544）**

| M7 目标字段 | 来源键 | 说明 |
| --- | --- | --- |
| session / fps / n_frames | `joint.meta.session/fps/n_frames` | 身份绑定 |
| roi_version | `joint.meta.roi_version` | 区域文件 SHA-256 |
| 输入文件摘要 | `joint.meta.input_files`（SHA-256）/ `loaded.input_files` | |
| 主方向配置版本 | `joint.meta.main_direction_config` | D6 依据 |
| 窗口配置（实际口径） | `joint.meta.window_config` | window_frames/step_frames 等 |
| 标定摘要 | `joint.meta.calibration`（版本/会话） | 标定有效性证据 |
| 窗口全局质量 | `joint.dynamic_digest.windows[i]`（`usable`/`coverage`/`calibration`/`trend_realtime`，zone_metrics_dynamic.py:650–654） | usable 严格 true 判定依据 |
| 区域窗口密度产物 | `joint.windows[i].window_density[zone]`（peak_per_m2、scoring_eligible 等） | D1 原始峰值密度 |
| 轨迹段 | `joint.v1_track_segments` | D3/D4/D6 原始轨迹证据 |
| 逐帧明细 | `joint.per_frame` | |
| **末次有效帧/时刻** | `loaded.frame_status` → 取状态有效末帧 | **禁止复制 end_ts**；A1 实测末次有效帧 19（30 帧窗）→ last_valid_ts = 19/fps（视频相对） |

**表 3：现有模块**未保留**、M7 解释输出**必需**的字段（PENDING，需上游只读留痕扩展）**

| 缺失字段 | 现位置 | 必要性 |
| --- | --- | --- |
| adapter `indicator_states` 逐域原始值/单位/样本数/`scoring_eligible` | `csi_window_adapter.py:437` `build_indicator_states` 返回 `{"indicator_states","meta"}`，integrate_window（csi_window_integration.py:943）消费后**未保留**到输出 | D1 peak_per_m2 原始值与评分主标量、D3 成分原始值、D4 原始速度、D6 逆向比例的"原始指标解释"层（合同 §五.C）必须有来源；C5 标定无效时 raw=null 的展示依据 |
| adapter `meta`（窗口 usable、覆盖率、trend_realtime 快照等） | 同上 | 质量快照与全局质量判定的同源留痕 |

**最小补丁提案（本阶段不实施，供 M7-P1 授权时审查）**：

- **字段**：integrate_window 返回字典新增 `indicator_states_snapshot`
  （`copy.deepcopy(built["indicator_states"])`）与 `adapter_meta`
  （`copy.deepcopy(built["meta"])`）两个键。
- **文件**：`code/scripts/csi_window_integration.py`（仅返回处，约 :1001 附近）。
- **必要性**：见表 3；无此留痕 M7 只能输出归一化分值，无法满足"参与指标
  原始值可回溯"的合同目标，也无法区分原始指标层与归一化层。
- **反例**：若 M7 自行从 joint 产物重算 adapter 逻辑则违反"只读组装不做新
  计算"；若从 `scores` 快照反推原始值则 D1 在标定无效（raw=null）等场景
  无据可依。
- **影响**：纯只读深拷贝附带，不改任何计算语义、不改变既有键；既有测试
  均按键名断言，新增键不破坏回归（本阶段已实际验证既有测试全绿，见 §四）。

---

## 二、P0.2 机制 3 专项证据检查点结论

专项测试：`code/tests/test_csi_explain_checkpoint.py`（844 行，48 项断言
全部 `[PASS]`，0 FAIL / 0 BLOCKED，退出码 0）。运行命令：
`python code/tests/test_csi_explain_checkpoint.py`（仓库根目录，2026-12-21）。
全部链路为实际模块调用（trusted_consume 真实构造 → integrate_window →
aggregate_candidate → LevelTracker.consume），禁止手拼最终输出。

### 2.1 逐场景证据与原始关键字段值

**A1 可靠高密度 ∧ D3 关键缺失并发（瓶颈区，M2 配置层正常缺失）**

| 断言（实测） | 原始关键字段值 |
| --- | --- |
| 窗口全局质量满足 | usable 严格 true，覆盖 ≥ 共享 coverage_min（80%） |
| 实际标定有效 | valid=true，版本留痕 |
| D1 可靠有效且 ∈ 原始 V | 峰值密度 6/49 = 0.122449 人/m²（49px×100px × (0.1 m/px)² = 49 m²，每帧 6 框，手算） |
| M4 实际产生 mechanism3.fired | 密度 6/49 > 候选线 0.05（M4 严格 >，手算） |
| M4 unavailable + density_hint 另列 | `gating.reason = critical_domain_not_valid`；density_hint 独立字段 |
| D3 缺失原因 | `region_purpose_unconfigured`（M2 配置层原因）——**非首窗增长基线 fault 冒充** |
| D1 单域候选分值在 unavailable 下保留 | 可解释输出证据（不随门控丢失） |
| M5 实际不聚合 | 机制 1 优先，csi_base_candidate / csi_adjusted_candidate 均 null；density_hint 只读深拷贝透传 |
| M6 打断 | evaluation_state=interrupted；候选评分/瞬时等级/已确认等级均 null |
| 无可信提示 | existing_evidence=null（中断路径证据仅 debug_evidence 留痕，human_review_recommended=false，**不得升级为可信提示**） |
| 独立可证明性 | 机制 3 可靠证据（触发 + hint + D1∈V + 全局质量 + 标定 + 末次有效帧 19）不经 M6 确认即可从 integrate_window 实际输出与可信 joint 产物直接读取 |
| M6 输出合同 | csi/level 恒 null、formal_scoring_permitted=false、candidate_only=true |

**A1b 边界实证：前窗不可用 → growth None → M4 fault（invalid_input）**

首窗/前窗不可用使 D3 增长基线为 None 时，M4 `_norm_states` 对成分含 None
直接判 **fault**（非 unavailable 正常缺失）：无 density_hint、无触发证据、
无候选分值。该路径如实登记为系统异常边界，M7 按结果四态 `fault` 处理，
**禁止冒充正常关键缺失、禁止生成提示**。

**核心发现**：可用窗口内 D3 数据型缺失只有两条路——stagnation None（仅窗口
unusable，连带剥夺 D1 资格，机制 3 无法触发）或 growth None（首窗/前窗不可
用 → fault）。因此"首窗增长基线缺失"在可用窗口内**不构成**正常关键缺失，
A1 改用 M2 配置层缺失（entry 阶段 + region_purpose=None）构造正常关键缺失。

**A2 corridor D6 缺可靠方向证据并发**

D6 关键缺失原因 `insufficient_samples`（真实方向证据不足）；M4 unavailable
（critical_domain_not_valid）+ mechanism3.fired + density_hint；M5 不聚合；
M6 打断、当前分值/等级 null、无可信提示；M6 输出合同恒 null。

**B 即时提示与持续确认独立（corridor，首窗即触发）**

| 断言（实测） | 原始关键字段值（手算对照） |
| --- | --- |
| D1 INMV = 50 | (6/49)/(12/49)×100，界 [0, 12/49] |
| D4 偏离率 = 60 | (2.5−1.0)/2.5×100（阶段参考速度 μ=2.5，中位速度 1.0 m/s） |
| D6 逆向比例有效 | raw=1/3（界 [0,1]，9 逆向对/27 移动对，手算）×100 = 33.33 |
| D3 双成分合成 | (N_stag/10 + saturate(growth,0,1))/2×100 = 20.0（原始值取自实际 M3 快照，公式独立重算） |
| M5 实际聚合 | base = 四域等权均值 = (50+20+60+33.33)/4 = **40.8333**（手算，误差 <1e-6）；机制 2 关闭态 adjusted==base、constraint_applied=false |
| 机制 3 即时可得 | 首窗即 existing_evidence.mechanism3.fired=true，**不等第三个同级窗口** |
| 普通确认不受影响 | 首窗 counter=1 pending、confirmed=null、human_review_recommended=false |
| 不反向推导 | 证据来自 M4 独立判定；level_candidate 仅由 adjusted 映射 |

**B2 M4 分支差异（有效域不足 |V_score|=3 < 4）**：M4 仅产生
mechanism3.fired，density_hint 为 null——如实记录分支差异，不伪造未产生
字段。

**C 负向证据（均不得生成可信人工核查提示，全部实测通过）**

| 用例 | 实测结论 |
| --- | --- |
| C1 D1 等于候选密度线 | M4 原始候选线严格 `>`，等于线不触发、无 hint |
| C2 D1 低于候选线 | 不触发、无 hint |
| C 正控 | D1 越过候选线同链路即触发（对照有效） |
| C3 机制 3 未启用（阈值 None） | 无触发证据、无 hint |
| C4 全局低覆盖 usable=false | D1 被剥夺资格、机制 3 不触发、无 hint |
| C5 标定无效 | D1 raw=null（无物理密度）、机制 3 不触发 |
| C6 D1 degraded（贴边截断部分排除） | 下界口径降级，degraded 不入 V、不触发、无 hint |
| C7 M2 config_invalid | 输出 fault，不产生任何提示证据 |
| C8 会话身份不一致 | integration_state=rejected，无评分无提示证据 |
| C9 #31 C2 矛盾拼接证据 | 同一干净输出重算 M5 实际聚合（对账基准）；拼接证据 M6 实质对账拒绝（interrupted、existing_evidence=null、human_review=false、当前分值/等级 null），篡改证据仅 debug_evidence 留痕，**不得成为可信提示** |

**D 多触发与 D3 解释完整性**

| 用例 | 实测结论 |
| --- | --- |
| D1 D1/D6 多关键触发 | 全部记录；≥ 等号边界即触发（M5 归一化口径）；取最大适用下限 65 |
| D1 非关键域（D4） | 候选线明确标注不适用、不得触发 |
| D2 严格 > 与 ≥ 分离 | M4 原始候选线严格不等号（等于线不触发、低于线触发，方向 high）；M5 归一化候选线 ≥（线上 0.01 即不触发）——两语义如实分列，不混同 |
| D3 成分完整留痕 | N_stag 原始值/单位/0–1 值、growth_per_s 原始值/单位/0–1 值、域内等权 0.5/0.5、域级 INMV 0–100、归一化参考界，全部可读 |
| D3 单分母席位 | denominator=4、参与域 4 个——两成分不得作为两个独立评分域计入分母 |
| D3 缺失/配置原因链 | 本窗 valid 时无缺失记录（missing 原因 None）；缺成分时遵循已验收 M3 保守 missing 规则 |
| D4 不可聚合 + 下限开启 | 不评估触发、不声称已施加数值约束：triggers 空、adjusted null、配置快照标注 not_evaluated_not_aggregated |

### 2.2 M4 分支 mechanism3.fired 与 density_hint 覆盖表

| M4 分支 | mechanism3.fired | density_hint | M7 保守输出映射 |
| --- | --- | --- | --- |
| critical_domain_not_valid（A1/A2 实测） | ✔ | ✔ | 可发布经核验的即时核查提示（连同全局质量证据摘要） |
| unmatched_computable_conditions | ✔ | ✔ | 同上 |
| insufficient_valid_domains（B2 实测） | ✔ | **无此字段** | **不单独发布提示**；仅随 unavailable 状态留痕并标注"分支无 hint" |
| empty_valid_set 等其余分支 | ✔/按实际 | 无 | 同上保守处理 |

### 2.3 可信提示的全局质量要求（负向用例实测支撑）

可信即时人工核查提示要求同时满足：usable **严格** true；coverage 有限且
达到共享 coverage_min；可靠标定；密度资格（D1 ∈ V 且 scoring_eligible）。
未知质量信息不得自动认定合格。C4（低覆盖）、C5（标定无效）、C6（degraded）、
A1（中断路径 debug_evidence）均已实测不得生成可信提示。


---

## 三、P0.3 输出合同设计（§五 A–G）

合同总原则：M7 只读组装 M1–M6 已有中间结果；数值保留原始计算精度；缺失值
一律 `null`，真实零值一律 `0`；任何字段可追溯到模块实际输出（验收标准）；
本阶段不冻结正式 schema、不修改 Web 接口合同。

### A. 身份与时间

| 合同字段 | 类型/单位 | 来源与规则 | READY/PENDING |
| --- | --- | --- | --- |
| schema_version / contract_version | string | 由 M7 写入方提供，候选阶段独立版本化 | READY（设计） |
| session_id / zone_id | string | integrate_window `identity_echo` + joint.meta 同源核验 | READY |
| window_id.index / frame_start / frame_end | int | integrate_window `window`；同一次调用绑定 | READY |
| revision / generated_at | int（Unix） | **由可信调用或结果写入方提供**，M7 不维护持久化修订计数 | READY（职责边界已划清） |
| FPS / 窗口长度 / 更新步长 | number / int / int | joint.meta.fps、joint.meta.window_config（window_frames/step_frames） | READY |
| start_ts / end_ts | 秒，视频相对 | window.frame_start/frame_end ÷ fps（时间基 FIXED_FPS_TIME_BASE） | READY |
| **last_valid_frame / last_valid_ts** | int / 秒，视频相对 | `loaded.frame_status` 实际末次有效观测；**禁止直接复制 end_ts**（A1 实测帧 19） | READY |
| reference_config 版本与内容摘要 | string | integrate_window `reference_config.config_version/digest` | READY |
| 门控/M5/M6 完整候选参数快照 | object | gating_params、mech2 floors 配置、LV_CFG（含 candidate_test_labeled 与未冻结标注） | READY |
| rules_config_version | string | integrate_window `rules_config_version` | READY |
| config_version 兼容设计 | — | 同版本不同静态配置必须可隔离：输出保留 `config_version` + 配置内容摘要（digest/快照）双字段；**scope 仍由 Web 服务生成**，M7 不生成 scope | READY（设计） |
| 数据身份四字段 | string/bool | 独立表达：`data_origin ∈ {synthetic, replay}`、`evidence_class = candidate`、`candidate_only = true`、`formal_scoring_permitted = false`；本轮仅授权 synthetic/replay/candidate | READY |

时间口径：`generated_at` 为 Unix 时间；窗口观测及确认时间为视频相对时间。

### B. 适用性与资格

四集合分列保留：`applicable`（A）、`raw_valid_set`（V）、`V_score`、
`critical`，并核验 V_score ⊆ V ⊆ A、Critical ⊆ A（M5 已独立重算保证）。
域级 `local_eligible`（原始门控资格）与 `scoring_eligible`（最终评分资格）
分列：前者来自 adapter indicator_states（**PENDING，见 §一表 3**），后者
在 M1 window_density 产物与 M3/M4 结果中可直读。

顶层五态分列，**禁止将 raw_gate=computable 直接等同最终可评估**：

| 顶层字段 | 取值 | 来源 |
| --- | --- | --- |
| raw_gate_state | computable / partial / unavailable / fault | integrate_window `raw_gate_state`（M4 原始门控态） |
| final_qualification | candidate_scoring_eligible + reasons | integrate_window `final_qualification`（布尔仅对账） |
| aggregate_state | aggregated / not_aggregated | M5 输出 |
| evaluation_state | evaluated / idempotent_replay / interrupted / rejected / not_evaluable | M6 输出 |
| status（结果四态） | ok / not_evaluable / fault / no_data | M7 按 §F 规则映射，no_data 由服务侧识别无结果文件 |

### C. 原始指标与解释（逐域）

| 域 | 评分主标量与原始值 | 解释留痕 | 状态 |
| --- | --- | --- | --- |
| D1 | peak_per_m2 为评分主标量（人/m²），mean 仅辅助展示 | 原始峰值密度（joint `window_density`，C 场景手算 6/49）；归一化界 [L,U]、INMV；适用性/质量/归一化三层原因 | READY（mean 辅助展示 PENDING——M1 产物含 mean 字段时可直读，待 M7-P1 确认键名） |
| D3 | 域级 INMV（0–100）为评分标量；两成分 N_stag（原始值/单位）、growth_per_s（原始值/单位）完整留痕 | 各自归一化参考界（N_stag [0,10]、growth [0,1]）、0–1 成分值、域内权重 0.5/0.5（M3 快照 `components/weights`，D 场景实测可读）；只占一个聚合分母席位；缺成分走 M3 保守 missing 规则 | READY |
| D4 | 原始速度、阶段参考速度 μ、偏离率 (μ−v)/μ×100、域分值分列 | B 场景手算：μ=2.5、中位速度 1.0 → 60 | READY |
| D6 | 无量纲逆向比例（0–1，界 [0,1]） | B 场景手算 1/3；需 domain_context（joint 主方向配置）否则 M3 D6 missing | READY |
| D7 | 显式开启（allow_d7_candidate=True 的已验收候选接线）与默认 pending **严格区分** | integrate_window `d7_online/d7_note`；普通入口恒保守 pending/missing | READY |
| D2/D5 | 保持 pending | 未接入生产，不产出分值 | READY（pending 语义） |
| D8 | 仅 diagnostic_only，不进入评分集合或权重 | 不聚合、不参与 denominator | READY |

null vs 0：缺失值（标定无效、样本不足、未接入）一律 `null`；真实零值
（如某域合法 0 分）一律 `0`。`n_excluded_pairs` 等未生产字段保持 PENDING、
禁止填造数值；无人工 GT 的 det_coverage 使用已会签 N/A 语义（非 null 非数）。

### D. 综合评分与等级（候选字段，独立映射）

| 合同字段 | 来源 | null 条件 |
| --- | --- | --- |
| csi_base_candidate / csi_adjusted_candidate | M5 `csi_base_candidate/csi_adjusted_candidate`（另保留 `base_unrounded` 原始精度） | M5 not_aggregated 时为 null |
| participating_dims / weights / normalized_weights / denominator | M5 `participants`（domain 列表）、`weights_snapshot`、`denominator`（D3 实测 denominator=4） | 同上 |
| 瞬时候选等级 | M6 `level_candidate`（由 adjusted 映射） | rejected/interrupted 时 null |
| 当前已确认候选等级 | M6 `confirmed_level_candidate` | 同上 |
| 确认计数 / 所需窗口数 / 确认时间 | M6 `confirmation.counter/required/confirmed_at_s`（视频相对秒） | — |
| 历史等级及 expired | M6 `last_known_level`（level/confirmed_at_s/expired） | 无历史为 null（历史明细未知与真实空集合严格区分） |
| degraded | M6 `degraded` / D1 降级标记 | — |
| 拒绝及失效原因 | M5 `not_aggregated_reasons`、M6 `rejection_reasons` | 空列表表示无 |
| 机制 2 触发依据 | M5 `mechanism2.triggers`（哪一域越过哪条候选线、适用下限、≥ 边界）；关闭态 constraint_applied=false 如实标注 | 关闭态 triggers 为空 |
| 机制 3 既有可靠证据 | M4 `gating.trigger_evidence.mechanism3` + `density_hint`（经 M5 只读透传至 `existing_evidence`）；分支差异按 §2.2 保守映射 | fired 未成立或分支无 hint 时为 null |

正式字段恒 `csi=null`、`level=null`、`formal_scoring_permitted=false`、
`candidate_only=true`。当前资格不成立时当前候选评分与等级必须为 null，历史
状态单列（M6 已保证）。40/70、N=3、最少有效域 4 及测试密度候选线未冻结，
参数快照随输出留痕。

### E. 人工核查提示（两类严格区分）

1. **普通人工确认建议**（M6 已确认候选等级）：来源
   `human_review_recommended`（严格布尔，语义 = 已确认且非拒绝）。
2. **经核验的独立可靠异常证据 / 即时人工核查提示**（机制 3）：来源 M4
   同源触发证据 + density_hint + 全局质量证据摘要；须 M7 独立回溯
   integrate_window 输出与可信 joint 产物核验，**不得直接复制 M6
   human_review_recommended，不得将 debug_evidence 升级为可信提示**
   （A1/C9 实测边界）。

Web `human_review` 的 `evidence_checked/recommended` 使用严格布尔值，并附
实际来源证据摘要。禁止生成具体人流管理建议或正式等级。

### F. 结果四态

| status | 语义 | 判据（实测支撑） |
| --- | --- | --- |
| ok | 本窗口实际完成候选评估（含合法 partial 及等级 pending） | B 场景：aggregated + evaluated + counter=1 pending |
| not_evaluable | 质量、关键域或最终资格不足 | A1/A2：unavailable / not_aggregated / interrupted |
| fault | 实际系统或结果异常 | A1b（invalid_input）、C7（M2 config_invalid） |
| no_data | 服务侧识别无结果文件 | M7 不伪造窗口结果（M8 职责边界） |

旧窗、身份错配和被拒绝结果不得发布为当前正常结果（C8 rejected 实测）；
历史明细未知与真实空集合严格区分。

### G. JSON Schema 结构与 Web v0.3 映射

**校验分工**：JSON Schema（`csi_result.schema.json`，M7-P1 产出）负责结构
校验（类型、必填、枚举、基本范围）；跨字段关系（V_score ⊆ V ⊆ A）、集合
关系、有限数值（allow_nan=False）、同源身份一致性由**程序语义校验**负责
（M5 `_qualification_recheck` 模式延续到 M7）。本阶段不冻结正式 schema。

**对照 Web v0.3（docs/CSI本地Web接口.md）映射清单**：

| 类别 | 字段 |
| --- | --- |
| 可直接映射 | session/zone/window 身份、frame_start/end、fps、四集合、raw_gate/final_qualification/aggregate/evaluation 状态、候选分值与等级、confirmation 计数、last_known_level、degraded、human_review、csi=null/level=null/formal=false |
| 新增候选输出字段 | reference_config 摘要、门控/M5/M6 参数快照、机制 2 triggers 明细、机制 3 density_hint、D3 成分级解释、data_origin/evidence_class 四字段、status 四态、last_valid_frame/ts |
| 历史描述待更新 | Web 文档中结果态描述需与四态对齐（M8 阶段处理，本阶段不改 Web 文档） |
| 兼容性问题 | 无破坏性变更：全部为新增候选字段；正式字段恒 null 不变 |
| 未生产字段与 PENDING | n_excluded_pairs（禁止填造）、det_coverage（N/A 语义）、D2/D5 分值、D8 评分、D7 正式接线、adapter indicator_states 原始层（待 §一最小补丁） |

---

## 四、交付清单（授权书 §七逐项）

1. **完整 M7 输出合同设计文档及字段来源矩阵**：即本文 §一–§三。
2. **真实同源专项测试代码、执行命令、实际运行日志**：`code/tests/
   test_csi_explain_checkpoint.py`（844 行）；命令 `python code/tests/
   test_csi_explain_checkpoint.py`；实际运行日志 48×`[PASS]`、0 `[FAIL]`、
   退出码 0，结尾行"M7-P0 同源证据检查点全部通过：A1/A2 并发正例、B 即时
   提示独立 + M4 分支覆盖、C 负向证据、D 多触发与 D3 解释完整性"。
3. **逐场景 PASS/FAIL/BLOCKED 结果**：A1（13 PASS）、A1b（1）、A2（4+1
   null 合同）、B（7+手算 3）、B2（1）、C1–C9（9+正控+前提）、D1–D4（9）
   共 **48 PASS / 0 FAIL / 0 BLOCKED**（明细见 §2.1）。
4. **原始输出关键字段证据及最小手算对照**：§2.1 各表（峰值密度 6/49、
   base 手算 40.8333、D4=60、D6=1/3、D3=20.0、最大适用下限 65 等）。
5. **无法从现有模块取得的字段清单及最小补丁提案**：§一表 3 +
   `indicator_states_snapshot`/`adapter_meta` 最小补丁（字段/文件/必要性/
   反例/影响）。
6. **e01–e04 与异常边界验收矩阵**（e01 全维基准输出与手算一致；e02 缺失
   维原因链完整；e03 schema 校验通过；e04 触发依据定位正确——定义见
   docs/RQ2第三批CSI工程拆分.md M7 节）：

| 验收项 | 本阶段铺垫结论（M7-P1 正式执行） |
| --- | --- |
| e01 全维基准与手算一致 | B 场景已实测四域手算（50/20/60/33.33 → base 40.8333），字段来源全部可追溯；PENDING：补丁后 adapter 原始层纳入对照 |
| e02 缺失维原因链完整 | A1（region_purpose_unconfigured 三层原因）、A2（insufficient_samples）、D3 成分级留痕均已实测可读 |
| e03 schema 校验通过 | 本阶段不冻结 schema；结构校验/语义校验分工已定（§G） |
| e04 触发依据定位正确 | D1 多触发记录 + 最大适用下限 65、严格 > / ≥ 语义分离、非关键域 not_applicable 均已实测 |

7. **M6 原回归与 csi-rules 回归证据**（本分支未改任何既有文件，全部实测）：
   `test_csi_level.py` **164 PASS / 0 FAIL**；`test_csi_m4_quality_gate.py`
   **138 PASS / 0 FAIL**；`test_csi_m2_applicability.py`（csi-rules 回归）
   **106 PASS / 0 FAIL**；`test_csi_window_integration.py` **136 PASS /
   0 FAIL**；`test_csi_aggregate.py` **82 PASS / 0 FAIL**；检查点专项
   **48 PASS / 0 FAIL**（2026-12-21，仓库根目录运行）。
8. **精确 HEAD/Tree/Base/diff 与双 CI**：Base = `6da51d2b21017cbc13abc0acf
   6c5aa80fcdf8b04`（Tree `c01fb6fe2fd00b6624a4ecb09ab05f41fb0e628a`）；
   本分支 HEAD 以 PR 页面为准；diff = 两个新增文件（+844 行测试、本文档），
   **零修改既有文件**。本阶段未将 P0 专项测试接入 CI：**双 CI 13/13 绿灯
   仅证明既有回归通过**，P0 验收依据为本节独立实际运行证据。

---

## 五、停工声明

本阶段已完成授权范围内全部工作，**停工等待独立复审**：不自行合并、不进入
M7-P1、不启动 M8/M9 新专项、不修改 Web。M7-P1 启动前置条件：本阶段 Draft PR
通过复审 + `indicator_states_snapshot`/`adapter_meta` 最小补丁获单独授权。
旧 stash 保留，正式评分关闭，候选参数未冻结。

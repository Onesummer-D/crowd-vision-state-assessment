# CSI M7 输出合同与实施准备（M7-P1 已实施）

> 授权：handoff v3.32《RQ2 M7-P0｜同源证据检查点与可解释输出合同设计》（P0）→
> handoff v3.36《PR #33｜M7-P1 可解释结果输出正式实施授权》（P1）。
> 阶段定位：M7（可解释输出）候选模块已按 P1 授权正式落地。
> **正式 schema 仍未冻结；Web 接口合同与实现未修改；正式 csi/level 输出恒
> null（candidate_only）。**

**本轮更新（2026-12-24，M7-P1 正式实施）**：按 handoff v3.36 授权在
`rq2/csi-explain-v1` 分支完成 M7 候选可解释输出正式实施——新增生产模块
`code/scripts/csi_explain.py`（ExplainContext 编排真实链路 trusted_consume →
integrate_window → aggregate_candidate → LevelTracker.consume → M7 只读组装；
assemble_explanation 独立组装入口含完整一致性核验）、候选 JSON Schema
`code/schemas/csi_result.schema.json`（draft-07，csi-result-candidate/0.2）、
专项验收 `code/tests/test_csi_explain.py` **79 项断言全部 [PASS]**（e01 全维
手算一致／e02 缺失域三层原因链／e03 实际 jsonschema 正反 13 载荷／e04 机制
2/3 触发证据定位，覆盖授权书 §八 12 项重点边界）；csi-rules 既有八步骤
933 PASS 与 M7-P0/P0.5 checkpoint 90 断言回归全绿不改；`.github/workflows/
ci.yml` csi-rules job 仅按授权追加三步（jsonschema 4.23.0 安装＋checkpoint
回归＋M7-P1 验收）。实测口径留痕：B 场景 raw_gate_state=partial（M4 非关键
域 issue 分支，如实非 computable）、D2/D5 显式 pending 态（adapter 未执行
的 fault/M2 出口随结构 not_applicable）、D6 INMV 按 M3 四位小数透传
（33.3333）、首窗恒 M4 fault（D3 增长无前窗基线，连续确认链自窗口 1 起）。
PENDING 清单（§未生产字段）与 Web 会签事项不变；正式 schema 冻结仍待后续
授权。

**本轮更新（2026-12-25，M7-P1 最后定点合同收口 v3.43）**：按 handoff
v3.43 授权完成两个生产阻塞项定点整改，白名单内仅改
`code/scripts/csi_explain.py`、`code/schemas/csi_result.schema.json`、
`code/tests/test_csi_explain.py` 与本文件（本轮不改 CI）：
- **定点 A 唯一可信生产入口**：`ExplainContext.consume` 为唯一可信生产
  发布入口；`assemble_explanation` 内部化为 `_assemble_explanation`，
  `seal_payload` 标记为诊断/负例测试用途——SHA-256 内容一致性不能独立
  证明真实执行来源，外部任意中间字典不得经自封存成为可发布结果（不防
  御任意同进程恶意代码，不引入复杂认证体系）。补齐正常当前发布成对核
  验：M5/M6 完整实际身份与窗口留痕（M5 身份回声缺失/M6 窗口留痕缺失拒
  绝）、M6 candidate_csi 等于实际 M5 adjusted、base/adjusted 合法有限且
  base ≤ adjusted、等级与确认状态仅来源于实际跟踪器（level_candidate 与
  adjusted 映射对账、已确认等级一致性；非当前有效状态携带 candidate_csi
  /level_candidate 即 current_leak/level_leak 拒绝）；revision 统一严格
  int（诊断组装路径同样拒绝 float 1.0）；`tracker` 属性改为深拷贝诊断快
  照并提供受控 `report_event` 入口，防止普通调用绕过 consume 直接推进状
  态；新增 `publishable` 布尔（仅 status=ok 可发布给后续结果 writer，旧窗
  rejected/fault/不可评估载荷不可发布、不得覆盖已有结果文件）。
- **定点 B 实际静态准入身份**：统一静态身份补三项——实际 D6 单向准入
  规范化内容（present 缺失/存在分列；存在时绑定会话/区域/ROI/方向版本与
  主方向配置内容摘要、实际模式与证据留痕；direction_config_digest 仅绑
  定向量+版本，不等同准入证据）、可信构造印记 zone_cfgs_snapshot/digest、
  合并共享 window_config 后实际生效的 M4 门控参数（declared/effective 双
  记录 + 候选标签）。Context 组装后校验产物静态身份摘要与绑定一致
  （config_identity_digest_mismatch 拒绝提交）。实测反例：仅准入证据内容
  变化、有准入变无准入、同版本不同静态区域配置均 static_config_changed
  消费前拒绝（M7 先验隔离，不以 M6 拒绝替代），拒绝后 Context 摘要/计数
  不变，合法修订窗正常消费。
- **配套解释留痕（§五）**：aggregation.not_aggregated_reasons（M5 不聚合
  原因只读深拷贝）、level_block.debug_evidence（M6 调试证据，与可信证据及
  历史确认状态独立；未生产 null）、mechanism2_raw_evidence（M4 原始机制 2
  触发证据，仅首个证据，与 M5 候选下限机制完整证据分列）——三字段同步候选
  Schema；保留 scoring_eligible 布尔 + known 结构，实测 D3 归一化缺失时
  final_scoring_eligible 严格 False 不误报。
- **实测留痕**：M7-P1 专项扩至 126 项断言全部 [PASS]（原 106 项语义保留，
  新增定点 A 七项——内部化断言、revision float 拒绝、candidate_csi/base≤
  adjusted/等级伪造/非当前泄漏四组成对拒绝、试消费后组装失败原子性、
  tracker 快照隔离、M4 原始机制 2 分列；定点 B 五项——三反例拒绝 + 拒绝
  后状态不变 + 合法恢复；配套留痕与 publishable 断言）；checkpoint 90 断言
  与 csi-rules 八步骤 933 PASS 回归全绿不改。与 Web v0.3 会签差异仍
  PENDING（同 v3.38 记录：D2/D5 pending 路径、D3/D4 正式接线、完整静态
  配置身份 scope 归属）；正式 schema 冻结待后续授权。保持 Draft 停工。

**本轮更新（2026-12-24，M7-P1 独立复审限定收尾 v3.38）**：按 handoff
v3.38 授权完成 PR #33 复审裁定 ADJUST WITH PARTIAL ACCEPTANCE 的三组剩余
阻塞项整改，白名单内仅改 `code/scripts/csi_explain.py`、`code/schemas/
csi_result.schema.json`、`code/tests/test_csi_explain.py` 与本文件，CI 仅纠正
checkpoint 步骤名 PR 误标（#32→#33）：
- **限定 A 可信发布边界**：组装入口收紧为来源绑定方案——`seal_payload`
  对同一次可信链路五元组（joint/loaded/out/m5/m6）生成逐键 SHA-256 封存
  快照，`_check_seal` 不符即结构化拒绝（含非规范可序列化内容不透出原生
  异常）；`_verify_inputs` 删 fault/M2 早退跳过（成对核验全覆盖）、新增
  gating 顶层一致性（output_state/applicable/critical）、M5 回声"存在才
  比对"、窗口比对改身份绑定窗口、提前出口污染核验（fault/unavailable ⇒
  M5 不得 aggregated、M6 不得当前有效）；`_verify_mechanism3` 重写为候
  选配置对账（显式已启用可信线 ∧ threshold 相等 ∧ density 严格 > ∧
  fired/density_valid/单位一致 ∧ 缺 M1 实测峰值不自动通过 ∧ M6 rejected
  结构化判定）；`ExplainContext` 改为预核验 → 静态身份比对 → 试消费临时
  跟踪器 → seal 组装 → **原子提交**（组装失败不推进确认计数/身份不固化）。
- **限定 B 统一静态配置身份**：`_static_identity` 十项规范化来源（会话/
  区域/ROI/标定版本+内容 SHA-256/参考配置版本+摘要/共享窗口配置/门控参
  数/机制 2 下限/最少有效域/M6 等级四项/D6 方向摘要/D7 开关/规则与模块
  版本）+ `static_identity_digest` 稳定 SHA-256；输出 `config_identity` 与
  上下文绑定同一来源；Context 后续消费静态身份不符先验拒绝
  （static_config_changed，消费前、状态提交前）。
- **限定 C Schema 与解释合同**：status 枚举去 no_data（限 ok/not_evaluable/
  fault）；data_origin/run_mode/purpose 收紧 const；window_config 嵌套四键
  必填；metrics 增加 scoring_eligible_known 且 scoring_eligible 纯布尔；
  domain_sets 四集合 uniqueItems+元素枚举；weights 键限 D1–D7（normalized
  加 maximum 1）；level_block.confirmation 嵌套（state 限 pending/confirmed/
  not_evaluable）；mechanism3.fired 嵌套五键必填（fired/density_valid const
  true）；config_identity 增列 static_identity/static_identity_digest/
  module_versions 必填；`scoring_eligible` 恒严格布尔（raw is True 语义）。
- **实测留痕**：M7-P1 专项验收扩至 **106 项断言全部 [PASS]**（新增 A4
  八反例：M5/M6/adapter 快照篡改封存拒绝、伪造机制 3 候选线核验关闭、
  M1 峰值抹除可信印记拒绝、fault 出口拼接正常聚合拒绝、rejected 窗结构
  化不发布；B 六反例：不同主方向配置/同版本异内容 references 先验拒绝、
  拒绝后 Context 状态不变、多窗/report_event 摘要恒等、异配置摘要相异；
  C10b 真实 gating 替换拒绝；C4 Schema 负例 9 项）；checkpoint 90 断言与
  csi-rules 八步骤 **933 PASS** 回归全绿不改（79 项原有断言语义保留，
  原 90 未动）。
- **与 Web v0.3 会签差异（仍 PENDING，未改 Web）**：① D2/D5 显式 pending
  态 vs Web 合同表述（Web 未列 pending 态路径）；② D3/D4 正式接线生产路
  径；③ 完整统一静态配置身份（十项 + SHA-256 摘要）待 Web 端认可其 scope
  归属（本实现 scope_note 声明 scope 仍归 Web 服务端生成）。正式 schema 冻结
  待后续授权；CI 已含 M7-P0.5 checkpoint（90）+ M7-P1（106）+ 933 回归。

**本轮更新（2026-12-22）**：按 PR #33 独立复审裁定 ADJUST WITH PARTIAL
ACCEPTANCE 完成限定整改——限定 A（机制 3 证据映射三层区分、A1 场景描述
纠正、正反例补充）、限定 B（Web 合同对齐 B1–B5：数据身份四字段、资格三层、
当前/历史发布规则、静态配置身份方案、候选 schema 草案）、限定 C（测试与
字段来源收尾七项）。仅修改本文档与专项测试文件，不新增文件、不改 CI/旧
测试、不修改 Web 合同。手算对照值修正：D3=60.0、base=50.833325（旧文档
20.0/40.8333 为误记）。

**本轮更新（2026-12-24，M7-P0.5）**：按 handoff v3.34《PR #33｜M7-P0.5
上游最小留痕补丁实施授权》完成两键只读留痕补丁实施与配套验收，并同步关闭
P0 剩余小项（§五.1 B 无触发对照补齐 D6 上下文、§五.2 C10 gating 拼接
反例、§五.3 合同文字收口）——不单独开启整改轮次。生产文件
`code/scripts/csi_window_integration.py` 仅新增两返回键（白名单第一项，
仅限新增两键及相关返回出口）；专项测试扩至 **90 项断言全部 [PASS]**
（原 63 条语义保留）；表 3 最小补丁由 PENDING 转为已实施；§一表 1 新增两
键来源行（READY）。M7-P1 生产实现继续 HOLD。

## 0. 精确基线与范围

| 项 | 值 |
| --- | --- |
| Base main | `6da51d2b21017cbc13abc0acf6c5aa80fcdf8b04` |
| Base Tree | `c01fb6fe2fd00b6624a4ecb09ab05f41fb0e628a` |
| 分支 | `rq2/csi-explain-v1`（自 origin/main 创建） |
| 新增文件（白名单，仅此两个） | `docs/CSIM7输出合同与实施准备.md`、`code/tests/test_csi_explain_checkpoint.py` |
| 未触碰 | M1–M6 生产模块、#28/#31/#32 已验收产物、既有测试、CI、Web、handoff、根合同 |
| 执行环境 | 仓库根目录，`python code/tests/test_csi_explain_checkpoint.py`（托管 Python，全绿） |
| M7-P0.5 基线业务 HEAD | `06c078ba902cfc46b2881876f91dbcc3ddbbb255`（Tree `6e2ea7c7cd161748897ddf861eaf98cef79472cd`，授权 main `d1317763afcd673c3a1b500dec1e50f602fa779f`） |
| M7-P0.5 修改文件（白名单三项） | `code/scripts/csi_window_integration.py`（唯一授权修改的既有生产文件，仅限新增两键及相关返回出口）、`code/tests/test_csi_explain_checkpoint.py`、本文档 |

合成证据隔离声明：全部区域配置、参考界、候选阈值线（high_density_threshold /
mech2_candidate_lines / M5 floors / M6 等级配置）均为合成测试夹具
（`candidate_test_labeled` 显式标注，证据留痕 `synthetic_fixture_not_real_cosign`），
仅驱动候选链路证据检查，**不冒充真实会签或实际采集结果**。40/70、N=3、最少
有效域 4 及测试密度候选线（0.05）均未冻结。

---

## 一、P0.1 可信输入设计：调用链与字段来源矩阵

### 1.1 调用链与消费纪律

```
trusted_consume（csi_window_integration.py，M1 双源 + M2 接线，内部组合
  rq2_joint_consume 联合消费，构造带可信印记的 joint 与同次 loaded；
  限定 C6 修正：入口属 csi_window_integration，非 rq2_joint_consume）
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
| 窗口配置 | `window_config` | normalize 后快照；按 Web v0.3 既有 `window_config` 路径发布 |
| 版本 | `integration_version` / `rules_config_version` | |
| adapter 指标状态快照 | `indicator_states_snapshot` | **READY（M7-P0.5 已实施）**：同一次实际 adapter 执行的逐域原始指标状态（status/reason/value/scoring_eligible/可选 components、unit、samples）独立深拷贝；**目前没有 local_eligible**（实际 adapter `_state` 不生产该字段，局部展示资格映射留待 M7-P1，禁止虚构） |
| adapter 元数据快照 | `adapter_meta` | **READY（M7-P0.5 已实施）**：同次执行的窗口 usable/覆盖留痕、标定摘要、生效 gating_params、D7 在线状态、d8 诊断标记等独立深拷贝；其中实际 gating_params 不含完整 candidate_test_labeled 留痕，完整可信显式配置仍须由同次受信任调用侧提供 |
| 正式合同字段 | `csi=None, level=None, formal_scoring_permitted=False, candidate_only=True` | 恒值，直接透传 |

**表 2：可信 joint / loaded 产物直读（rq2_joint_consume.py:482–544）**

| M7 目标字段 | 来源键 | 说明 |
| --- | --- | --- |
| session_id / fps / n_frames | `joint.meta.session_id/fps/n_frames`（rq2_joint_consume.py:522–523，限定 C6 修正） | 身份绑定 |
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

**表 3：现有模块**未保留**、M7 解释输出**必需**的字段（原 PENDING；M7-P0.5 最小留痕补丁已实施，见下文）**

| 缺失字段 | 现位置 | 必要性 |
| --- | --- | --- |
| adapter `indicator_states` 逐域原始值/单位/样本数/`scoring_eligible` | `csi_window_adapter.py:437` `build_indicator_states` 返回 `{"indicator_states","meta"}`，integrate_window（csi_window_integration.py:943）消费后**未保留**到输出 | D1 peak_per_m2 原始值与评分主标量、D3 成分原始值、D4 原始速度、D6 逆向比例的"原始指标解释"层（合同 §五.C）必须有来源；C5 标定无效时 raw=null 的展示依据 |
| adapter `meta`（窗口 usable、覆盖率、trend_realtime 快照等） | 同上 | 质量快照与全局质量判定的同源留痕 |

**最小补丁实施（M7-P0.5，handoff v3.34 授权，2026-12-24 已完成）**：

- **字段**：integrate_window 返回字典新增两键（唯一授权生产变更，仅限
  新增两键及相关返回出口）：
  - `indicator_states_snapshot`：`copy.deepcopy(built["indicator_states"])`
    —— **同一次实际 adapter 执行**的逐域指标状态快照（原始值/单位/样本数/
    scoring_eligible 及可选 components），非重算、非另起一次 adapter 调用；
    **adapter `_state` 目前不生产 local_eligible，本补丁禁止虚构该字段**
    （局部展示资格的映射留待 M7-P1 独立解决）；
  - `adapter_meta`：`copy.deepcopy(built["meta"])` —— 同次执行的 adapter
    元数据（窗口 usable/覆盖率/trend_realtime 快照、生效 gating_params、
    D7 在线状态、d8 诊断标记等）。其中实际 gating_params 不含完整
    candidate_test_labeled 留痕，完整可信显式配置仍须由同次受信任调用侧
    提供。
- **隔离**：两键均为只读深拷贝，与输入 joint/loaded 及输出其余字段隔离
  （专项 F2 实测：双向修改不互染、下一窗口消费不受影响、嵌套对象独立）。
- **出口覆盖（实测，专项 F1）**：

| 出口 | 两新增字段 |
| --- | --- |
| 正常完成 adapter（B 可聚合窗，实测） | 实际快照 |
| adapter 已执行，M4 unavailable（A1/A2 关键域缺失，实测） | 实际快照 |
| adapter 已执行，M4 fault（A1b 增长基线缺失，实测） | 实际快照 |
| 身份核验提前拒绝（C8 会话错配等，实测） | 均为 null |
| M2 区域配置缺失（两区 ROI 仅配置 A 消费 B，实测） | 均为 null |
| M2 配置非法提前 fault（C7，实测） | 均为 null |
| D7 绑定提前拒绝（源码覆盖：三处均经 `_reject`，adapter 未执行） | 均为 null |

  D7 提前拒绝出口真实构造不可行（D7 统计由同次受信任调用内部生成、绑定
  恒一致，不伪造内部状态触发），按授权书 §四.A 以源码覆盖登记：
  adapter 执行前全部 6 处返回出口均为 `_reject`（两键 null，C8 实测）
  或两键显式 null 的 M2 提前返回（C7 与区域配置缺失实测）。未执行
  adapter 时不得构造空指标快照。
- **文件**：`code/scripts/csi_window_integration.py`
  （`_reject`、M2 两处提前返回、正常集成最终返回）。
- **语义保持**：不再次运行 adapter、M4、M3 或任何指标计算；保持已验收的
  计算、门控、归一化、资格、身份及配置语义与既有字段/版本/异常处理
  （含 ValueError）行为（专项 F3 与跨版本基线对照实测）。
- **反例**：若 M7 自行从 joint 产物重算 adapter 逻辑则违反"只读组装不做新
  计算"；若从 `scores` 快照反推原始值则 D1 在标定无效（raw=null）等场景
  无据可依。
- **影响**：纯只读深拷贝附带，不改任何计算语义、不改变既有键；既有测试
  均按键名断言，新增键不破坏回归（csi-rules 八步骤与双 CI 各 13/13 全绿，
  本分支实测）。
- **继续 PENDING 的字段**：D1 mean 辅助展示口径确认、n_excluded_pairs、
  det_coverage（N/A 语义）、D7 正式接线、D2/D5 生产实现、adapter
  local_eligible 生产——均保持 PENDING，本补丁不解决。两个快照为独立
  可变副本，不属于不可篡改身份凭证，不得仅凭两个字典就宣称任意外部输入
  可信。

---

## 二、P0.2 机制 3 专项证据检查点结论

专项测试：`code/tests/test_csi_explain_checkpoint.py`（限定整改后 63 项断言
全部 `[PASS]`，0 FAIL / 0 BLOCKED，退出码 0）。运行命令：
`python code/tests/test_csi_explain_checkpoint.py`（仓库根目录）。
全部链路为实际模块调用（trusted_consume 真实构造 → integrate_window →
aggregate_candidate → LevelTracker.consume），禁止手拼最终输出。
本轮（PR #33 复审限定整改，2026-12-22）新增/修正项见各表标注。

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
| 无可信提示（限定 A2 纠正） | **全局质量实际合格**（usable=true、覆盖达标、标定有效）；M6 因关键缺失打断、按 M6 纪律将机制 3 证据置入 debug_evidence——**与"全局质量不达标"是不同场景**，两者均不得升级为可信提示：existing_evidence=null、human_review_recommended=false |
| last_valid_frame（限定 C1） | 取自本窗口闭区间 [frame_start, frame_end] 的实际末次有效帧 19，≠ end_ts 复制 |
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

严格全局质量 + 有效标定 + 同源 D1 可靠证据断言（限定 A3 新增，实测
usable=true、覆盖 ≥ coverage_min、calibration valid=true、D1∈V 且
density_valid=true）；D6 关键缺失原因 `insufficient_samples`（真实方向证
据不足）；M4 unavailable（critical_domain_not_valid）+ mechanism3.fired +
density_hint；M5 不聚合；M6 打断、当前分值/等级 null、无可信提示；M6
输出合同恒 null。

**B 即时提示与持续确认独立（corridor，首窗即触发）**

| 断言（实测） | 原始关键字段值（手算对照） |
| --- | --- |
| D1 INMV = 50 | (6/49)/(12/49)×100，界 [0, 12/49] |
| D4 偏离率 = 60 | (2.5−1.0)/2.5×100（阶段参考速度 μ=2.5，中位速度 1.0 m/s） |
| D6 逆向比例有效 | raw=1/3（界 [0,1]，9 逆向对/27 移动对，手算）×100 = 33.33 |
| D3 双成分合成 | 实测 N_stag=2→0.2、growth=2.0→饱和 1.0：(0.2+1.0)/2×100 = **60.0**（原始值取自实际 M3 快照，公式独立重算；修正旧文档 20.0 误记） |
| M5 实际聚合 | base = 四域等权均值 = (50+60+60+33.33)/4 = **50.833325**（未舍入实际值；手算对照容差 1e-6；修正旧文档 40.8333 误记）；机制 2 关闭态 adjusted==base、constraint_applied=false |
| 机制 3 即时可得 | 首窗即 existing_evidence.mechanism3.fired=true，**不等第三个同级窗口** |
| 普通确认不受影响 | 首窗 counter=1 pending、confirmed=null、human_review_recommended=false |
| 拟可信即时提示证据成立（限定 A1） | 普通等级仍 pending，但 fired + usable 严格 true + 覆盖达标 + 标定有效 + D1∈V + 同源身份核验全部通过——允许依据已产生的 fired 证据即时表达人工核查提示（不等待普通等级确认） |
| 无触发对照（限定 A3 + P0.5 §五.1 修正） | 同一可信场景、相同实际身份/references/D6 准入上下文/共享门槛及 M5 配置（仅抬高候选线、各自独立 LevelTracker）→ 两组均 aggregated/evaluated 且 base/adjusted/counter/level 一致，唯有机制 3 触发证据变化；机制 3 无触发、density_hint 明确断言为 None；existing_evidence 检查具体机制项为空（允许含空机制项及 note 的字典，不强制整个字典为 null） |
| 不反向推导 | 证据来自 M4 独立判定；level_candidate 仅由 adjusted 映射 |

**B2 M4 分支差异（限定 C2 修正）**：该分支判据为 **M4 原始有效集合
|V|=3 < 4**（实测 raw_valid_set 恰为 3 个域并已断言，非 V_score）；M4 仅
产生 mechanism3.fired，density_hint 为 null——如实记录分支差异，不伪造未
产生字段。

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
| C8 身份错配（限定 A3 扩充） | 会话 / 区域（zone_id）/ 窗口索引 / 参考配置内容摘要 / 窗口配置快照五类错配均实测 integration_state=rejected，无评分无提示证据 |
| C9 #31 C2 矛盾拼接证据（M5 侧） | 同一干净输出重算 M5 实际聚合（对账基准）；拼接证据 M6 实质对账拒绝（interrupted、existing_evidence=null、human_review=false、当前分值/等级 null），篡改证据仅 debug_evidence 留痕，**不得成为可信提示** |
| C9b #31 C2 同构结构矛盾（限定 A3 新增） | M4 实际 gating/scores 与顶层集成结构矛盾（顶层 V_score 被剥离 D1）→ M5 交叉对账拒绝（not_aggregated，原因含 mismatch/insufficient_valid_domains）；M6 interrupted、existing_evidence=null、human_review_recommended=false、当前分值/等级 null——拼接结构不得成为可信提示 |
| C10 #31 C2 同构 gating 拼接反例（P0.5 §五.2 新增） | 仅在负例中以 A1 实际产生的 gating 替换 B 的 gating（gate 与顶层集成结构矛盾）→ M5 对账拒绝（not_aggregated）；M6 interrupted、existing_evidence=null、human_review_recommended=false、当前分值/等级 null——不得将任何调试证据升级为可信提示 |

**D 多触发与 D3 解释完整性**

| 用例 | 实测结论 |
| --- | --- |
| D1 D1/D6 多关键触发 | 全部记录；≥ 等号边界即触发（M5 归一化口径）；取最大适用下限 65 |
| D1 非关键域（D4） | 候选线明确标注不适用、不得触发 |
| D2 严格 > 与 ≥ 分离 | M4 原始候选线严格不等号（等于线不触发、低于线触发，方向 high）；M5 归一化候选线 ≥（线上 0.01 即不触发）——两语义如实分列，不混同 |
| D3 成分完整留痕 | N_stag 原始值/单位/0–1 值、growth_per_s 原始值/单位/0–1 值、域内等权 0.5/0.5、域级 INMV 0–100、**两成分归一化参考界完整对照 [0,10]/[0,1]**（限定 C5），全部可读 |
| D3 单分母席位 | denominator=4、参与域 4 个——两成分不得作为两个独立评分域计入分母 |
| D3 缺失/配置原因链 | 本窗 valid 时无缺失记录（missing 原因 None）；缺成分时遵循已验收 M3 保守 missing 规则 |
| D3 缺一成分负例（限定 C5） | 复用已验收 M3 纯函数 `score_d3`（证据范围：M3 成分级归一化合同，非端到端窗口链路）：growth_per_s=None → D3 整体 missing、score=null、不按 0 计、原因含 component_missing |

**E. last_valid_frame 本窗口闭区间纪律（限定 C1 新增）**

| 用例 | 实测结论 |
| --- | --- |
| E1 末帧缺失但窗口仍可用 | 帧 19 missing、覆盖 0.9 ≥ coverage_min → usable=true；last_valid_frame=18（窗内闭区间实际末次有效帧，**禁止复制 end_ts、禁止回取前窗**） |
| E2 本窗口有效观测为空 | 帧 10–19 全 missing → usable=false；last_valid_frame=**null**（无有效观测为 null，不回取前窗有效帧 9） |
| D4 不可聚合 + 下限开启 | 不评估触发、不声称已施加数值约束：triggers 空、adjusted null、配置快照标注 not_evaluated_not_aggregated |

### 2.2 M4 分支 mechanism3.fired 与 density_hint 覆盖表（限定 A1 修正）

三层必须区分：① M4 实际 mechanism3 **触发证据**（trigger_evidence.mechanism3，
含 fired/density/threshold/unit/density_valid）；② M4 实际 **density_hint
字段**（未产生时保持 null，禁止伪造）；③ M7 **经核验的 human_review 表达**
（须 M7 回溯 integrate_window 输出与可信 joint 产物独立核验后生成）。

| M4 分支 | fired（触发证据） | density_hint | M7 human_review 映射（保守策略） |
| --- | --- | --- | --- |
| critical_domain_not_valid（A1/A2 实测） | ✔ | ✔ | 触发证据 + 全局质量 + 标定 + D1∈V + 同源身份核验通过 → 可即时表达人工核查提示 |
| B 型首窗高密度（B 实测：unavailable 以外、质量全通过） | ✔ | 有/无按实际 | **允许仅依据已产生的 fired 证据即时表达**（B 场景实测：hint 存在；hint 缺失时 fired 仍成立也不吞掉证据），不等待普通等级确认 |
| insufficient_valid_domains（B2 实测，M4 原始 |V|<4） | ✔ | **无此字段** | **保守暂不发布**，标注"待会签策略"；**提示发布策略仍 PENDING**（M7-P1 及后续会签前不得发布 B2 型提示）；**不得扩大为"所有无 hint 场景均禁止发布"** |
| empty_valid_set | 必无可靠 D1 触发（静态源码分析：空有效集合无 D1 ∈ V 资格） | 无 | 不发布；**证据范围为静态源码分析，无实际测试证据**，标注待补 |
| unmatched_computable_conditions | 源码显示同 critical_domain_not_valid 机制（静态分析） | 同左（静态分析） | 暂不单独制定映射；**区分静态源码分析与实际测试证据**，该分支无实测，列 PENDING 待补实测 |
| fault（A1b/C7 实测） | 无 | 无 | 不发布（结果四态 fault） |

### 2.3 可信提示的全局质量要求（负向用例实测支撑）

可信即时人工核查提示要求同时满足：usable **严格** true；coverage 有限且
达到共享 coverage_min；可靠标定；密度资格（D1 ∈ V 且 scoring_eligible）。
未知质量信息不得自动认定合格。C4（低覆盖）、C5（标定无效）、C6（degraded）、
A1（中断路径 debug_evidence，全局质量合格但 M6 打断）均已实测不得生成可信
提示；A1 场景与"全局质量不达标"严格区分（限定 A2）。

### 2.4 M7-P0.5 两键留痕专项验收结果（2026-12-24，授权书 §四 A/B/C）

专项测试 `code/tests/test_csi_explain_checkpoint.py` §F（90 项断言中的
F1–F3 共 14 项，全部实测 `[PASS]`）：

| 验收项 | 实测结论 |
| --- | --- |
| A. 实际出口覆盖 | B 正常可聚合窗两键为实际快照（D1–D7 全键、D1=6/49 手算一致、usable/覆盖留痕）；A1/A2（adapter 已执行、M4 unavailable）与 A1b（adapter 已执行、M4 fault）两键仍为实际快照；C7（M2 config_invalid）、C8（身份拒绝）、实际区域配置缺失（两区 ROI 仅配置 A 消费 B）两键均为 null；D7 默认入口 adapter_meta.d7_online 保守 pending、显式候选接线 integrated/computable 且 d7_online 实际留痕；D7 提前拒绝经源码覆盖登记（三处 `_reject`，adapter 未执行）；C6 D1 degraded（status=degraded、scoring_eligible=false）、C4 低覆盖（usable=false、覆盖 0.7）、E2 空有效观测（覆盖 0.0）均如实留痕；真实零值（D7 n_excluded=0）与 D3 成分状态（N_stag=2、growth=2.0 与 M3 快照一致）正确区分 0 与 null |
| B. 深拷贝隔离 | 对真实 adapter 调用观察计数：同次 integrate_window 仅执行一次（非 mock）；两快照与同次实际产物值相等但对象独立（嵌套对象亦不同一，非浅拷贝）；修改快照嵌套字段不污染 joint/loaded（可信印记与载荷摘要不变）、gating/scores/d7_online 与实际 adapter 产物；污染后同 joint 下一窗口真实消费不受影响；反向修改既有返回与实际 adapter 产物来源不污染已返回快照 |
| C. 原计算行为不变 | 同一实际合成输入/配置/窗口在补丁 HEAD 与独立旧版 worktree（基线 `06c078ba902cfc46b2881876f91dbcc3ddbbb255` 实际执行，非手写预期）对照：剔除新增两键后 B/A1/A1b/C7/C8/D7 的 integrate_window 输出、M5 聚合、M6 确认结果**全部深度相等**；同输入重跑剔除两键深度相等、M5/M6 一致；合法输出及两新增快照通过严格 JSON `allow_nan=False` 序列化（未出现新的非有限数值或不可序列化对象） |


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
| window_id.index / frame_start / frame_end | int | integrate_window `window`；同一次调用绑定；**按 Web v0.3 既有 `window_id` / `window_config` 路径设计**，不新造路径 | READY |
| revision / generated_at | 正整数 / int | **revision 为正整数修订号；generated_at 独立为 Unix 时间**——均由可信调用或结果写入方提供，M7 不维护持久化修订计数 | READY（职责边界已划清） |
| FPS / 窗口长度 / 更新步长 | number / int / int | joint.meta.fps、joint.meta.window_config（window_frames/step_frames） | READY |
| start_ts / end_ts | 秒，视频相对 | window.frame_start/frame_end ÷ fps（时间基 FIXED_FPS_TIME_BASE） | READY |
| **last_valid_frame / last_valid_ts** | int / 秒，视频相对 | `loaded.frame_status` 实际末次有效观测；**禁止直接复制 end_ts**（A1 实测帧 19） | READY |
| reference_config 版本与内容摘要 | string | integrate_window `reference_config.config_version/digest` | READY |
| 门控/M5/M6 完整候选参数快照 | object | gating_params、mech2 floors 配置、LV_CFG（含 candidate_test_labeled 与未冻结标注） | READY |
| rules_config_version | string | integrate_window `rules_config_version` | READY |
| config_version 兼容设计 | — | 同版本不同静态配置必须可隔离：输出保留 `config_version` + 配置内容摘要（digest/快照）双字段；**scope 仍由 Web 服务生成**，M7 不生成 scope | READY（设计） |
| 数据身份四字段（限定 B1 纠正） | string/bool | 严格沿用已会签 Web v0.3 字段：`data_origin = "synthetic"`、`run_mode = "replay"`、`purpose = "candidate"`、`formal_scoring_permitted = false`；`candidate_only = true` 作为独立附加字段。禁用 `data_origin={synthetic,replay}` 或 `evidence_class` 替代 | READY |

时间口径：`generated_at` 为 Unix 时间；窗口观测及确认时间为视频相对时间。

### B. 适用性与资格

四集合分列保留：`applicable`（A）、`raw_valid_set`（V）、`V_score`、
`critical`，并核验 V_score ⊆ V ⊆ A、Critical ⊆ A（M5 已独立重算保证）。
**A/V/V_score/Critical 只允许 D1–D7**；D8 为 diagnostic_only 独立诊断，
不进入评分集合、不参与 denominator、不占用集合席位。

**域级资格三层严格区分（限定 B2）**，不得混同，未知信息保持 PENDING：

| 资格 | 语义 | 实际来源 |
| --- | --- | --- |
| local_eligible | 局部可计算/展示资格（adapter 指标状态局部判定） | adapter indicator_states（**M7-P0.5 补丁后快照已可读，但实际 adapter `_state` 目前不生产 local_eligible**——禁止虚构；局部展示资格映射留待 M7-P1 独立解决） |
| 原始门控资格 | 域进入原始有效集合 | M4 `raw_valid_set`（V） |
| 最终归一化评分资格 | 域参与归一化评分 | **最终 V_score 取实际 M3 输出**（M3 `evaluate_scores` 归一化后有效域）；M1 window_density 的 scoring_eligible 仅为原始层资格留痕，**不得替代/反推最终 V_score** |

**Web v0.3 已会签路径映射（限定 B2）**：四集合按真实 Web 路径发布为
`domain_sets.A / domain_sets.V / domain_sets.V_score / domain_sets.critical`
（见 docs/CSI本地Web接口.md v0.3 示例）；窗口配置快照映射 `window_config`；
视频相对时间声明映射 `time_basis: "video_relative"`。

**Web final_qualification 顶层枚举（限定 B2）**：`candidate_met` /
`candidate_not_met` / `not_evaluable`；上游布尔值（candidate_scoring_eligible）、
门槛（min_valid_domains）与 reasons 单独留痕于扩展载荷，不替代顶层枚举。

顶层五态分列，**禁止将 raw_gate=computable 直接等同最终可评估**：

| 顶层字段 | 取值 | 来源 |
| --- | --- | --- |
| raw_gate_state | computable / partial / unavailable / fault | integrate_window `raw_gate_state`（M4 原始门控态） |
| final_qualification | candidate_met / candidate_not_met / not_evaluable（Web 顶层枚举） | 由 integrate_window `final_qualification` 映射（布尔仅对账，不直接发布） |
| aggregate_state | aggregated / not_aggregated | M5 输出 |
| evaluation_state | evaluated / idempotent_replay / interrupted / rejected / not_evaluable | M6 输出 |
| status（结果四态） | ok / not_evaluable / fault / no_data | M7 按 §F 规则映射，no_data 由服务侧识别无结果文件 |

### B3. 当前评分与历史状态发布规则（限定 B3）

当前候选分值与等级的发布要求**同时**满足：可信 M5 聚合
（aggregate_state=aggregated 且 M6 对账通过）**及** M6 当前有效同源结果
（evaluation_state ∈ {evaluated, idempotent_replay}）。M6 rejected /
interrupted / not_evaluable 或旧窗结果时，即使 M5 已产生数值，**也不得发布
为当前有效候选分值及等级**（A1/C9/C9b 实测：interrupted 下当前分值/等级
均 null）。历史状态单列（`last_known_level`，level/confirmed_at_s/expired）；
语义严格区分：真实空集合（[]，确无参与域）≠ null（未评估/不可得）≠ debug
留痕（debug_evidence，拒绝/打断路径调试证据，不得提升为可信提示）。

### B4. 静态配置身份方案（限定 B4）

候选输出的配置身份覆盖以下**静态**内容（不含每窗触发结果等动态内容）：

| 配置身份 | 留痕字段 | 来源 |
| --- | --- | --- |
| ROI（区域文件） | `joint.meta.roi_version`（区域文件 SHA-256） | M1 联合消费 |
| 标定 | `joint.meta.calibration`（version/sha256/raw_version） | M1 联合消费 |
| 参考内容摘要 | `reference_config.config_version` + `reference_config.digest`（同版本不同内容可隔离） | integrate_window |
| 实际门控参数 | 门控参数快照（high_density_threshold、mech2_candidate_lines、candidate_test_labeled） | 受信任调用侧随输出留痕 |
| M5 静态下限配置 | mechanism2.config_version + config_snapshot（含未触发线） | M5 输出 |
| M6 等级配置 | config_snapshot.level_config_version + caution_min/high_min/confirm_windows | M6 输出 |
| D6 方向与准入配置 | 实际生效主方向配置内容摘要（`direction_config_digest`：方向向量+版本）+ 单向准入证据配置（basis/版本/留痕） | integrate_window D6 复核留痕（**P0.5 收口：纳入完整静态身份考虑**） |
| D7 候选开关 | `allow_d7_candidate` 显式候选接线开关 + D7 统计配置版本（csi-dwell-online config_version） | integrate_window / adapter_meta（**P0.5 收口：纳入完整静态身份考虑**） |
| 规则配置版本 | `rules_config_version` | integrate_window/M5/M6 |

**动态内容边界（P0.5 收口）**：M5 `config_snapshot` 中每窗动态触发结果
（mechanism2.triggers、applied_floor、constraint_applied 等）**不得进入
静态身份摘要**——静态身份仅取配置版本与快照内容（含未触发线），动态触发
结果属每窗输出载荷。

**与已会签 Web scope 的兼容（docs/CSI本地Web接口.md §5.1）**：Web scope
为不透明 ID，由服务端生成并映射三项配置身份——`config_version`（参考/阈值
配置）、`rules_config_version`（规则配置版本）、`window_config` 快照内容
身份；session_id 与 zone_id 单独传递，与 scope 共同构成五元组。本方案的
ROI/标定/门控参数/M5/M6 配置身份**不改变 scope 三项配置身份的定义**，而是
作为候选扩展载荷中的附加身份摘要随结果发布；M7 侧生成 scope 的职责仍归
Web 服务端。**静态配置身份不能仅附加 digest 就宣称实现 scope 隔离；
不能仅新增 digest 就宣称现有 Web 已完成配置隔离**——上述完整身份方案
（含 D6 方向与准入配置、D7 候选开关）须与 Web 侧逐项对账后才会签。

**版本迁移与待会签事项**：候选分值与等级属于**新增扩展载荷**，不是现有
v0.3 已可直接消费字段；Web v0.3 的既有字段（domain_sets/final_qualification
枚举/time_basis 等）保持不变。待会签：① ROI/标定身份是否纳入 scope 或
仅作结果载荷留痕；② 门控参数快照的序列化格式；③ 机制 2/3 证据在 Web
响应中的展示层级。本阶段不修改 Web 合同。

### B5. 候选 Schema 草案（限定 B5；不创建生产 schema 文件）

候选 schema 版本提议：`csi-result-candidate/0.2`（契约版本随复审递增）。
目标 JSON 顶层路径与必填规则（结构校验归 JSON Schema；跨字段关系、集合
关系、有限数值、同源身份归程序语义校验）；身份与时间字段按 Web v0.3
既有 `window_id` / `window_config` 路径设计：

| 顶层路径 | 类型 | 必填 | null 条件 | 枚举/约束 |
| --- | --- | --- | --- | --- |
| schema_version | string | ✔ | — | `csi-result-candidate/0.2` |
| contract_version | string | ✔ | — | 候选合同版本 |
| status | string | ✔ | — | ok / not_evaluable / fault / no_data |
| data_origin / run_mode / purpose | string | ✔ | — | synthetic；replay；candidate |
| formal_scoring_permitted / candidate_only | boolean | ✔ | — | false / true（严格布尔） |
| session_id / zone_id | string | ✔ | — | 非空 |
| window_id.index / frame_start / frame_end | integer | ✔ | — | 非负整数，start ≤ end |
| revision / generated_at | integer | ✔（写入方提供） | — | revision 为正整数修订号；generated_at 独立为 Unix 时间 |
| fps / window_length / step_frames | number/integer | ✔ | — | 正数 |
| time_basis | string | ✔ | — | video_relative |
| start_ts / end_ts / last_valid_ts | number | ✔ | last_valid_ts 无有效观测时为 null | 视频相对秒 |
| last_valid_frame | integer/null | ✔ | 本窗口无有效观测为 null | 限定窗口闭区间 |
| raw_gate_state | string | ✔ | — | computable/partial/unavailable/fault |
| final_qualification | string | ✔ | — | candidate_met/candidate_not_met/not_evaluable |
| domain_sets.A/V/V_score/critical | array | ✔ | — | 元素 ∈ D1–D7（**D8 独立诊断，不进入集合**）且满足子集关系（程序语义校验） |
| local_eligible / scoring_eligible | object | PENDING | adapter 未执行/未知为 null | 见 §一表 3 |
| aggregate_state / evaluation_state | string | ✔ | — | aggregated/not_aggregated；evaluated/idempotent_replay/interrupted/rejected/not_evaluable |
| csi_base_candidate / csi_adjusted_candidate / level_candidate / confirmed_level_candidate | number/string/null | ✔（可 null） | 资格不成立/M6 非当前有效时 null | 分值 0–100 有限数 |
| history.last_known_level | object/null | ✔（可 null） | 无历史为 null | 空集合≠null≠debug |
| human_review.evidence_checked / recommended | boolean | ✔ | — | 严格布尔，附来源证据摘要 |
| mechanism3.fired / density_hint | boolean/object/null | ✔（可 null） | 未触发/分支未产生为 null | 见 §2.2 |
| config_identity | object | ✔ | — | §B4 七项静态身份摘要 |
| csi / level | null | ✔ | 恒 null | 正式字段关闭 |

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
| 机制 3 既有可靠证据（限定 A1 修正） | M4 `gating.trigger_evidence.mechanism3`（触发证据）与 `density_hint`（另列字段）**分列**；经 M5 只读透传至 `existing_evidence`；分支差异按 §2.2 保守映射 | 触发未成立 → fired 证据 null；分支未产生 → hint null；均禁止伪造 |

正式字段恒 `csi=null`、`level=null`、`formal_scoring_permitted=false`、
`candidate_only=true`。当前资格不成立时当前候选评分与等级必须为 null，历史
状态单列（M6 已保证）。40/70、N=3、最少有效域 4 及测试密度候选线未冻结，
参数快照随输出留痕。

### E. 人工核查提示（两类严格区分，限定 A1 修正）

1. **普通人工确认建议**（M6 已确认候选等级）：来源
   `human_review_recommended`（严格布尔，语义 = 已确认且非拒绝）。
2. **经核验的独立可靠异常证据 / 即时人工核查提示**（机制 3）：M7 独立回溯
   integrate_window 输出与可信 joint 产物，**同时**核验：M4 实际触发证据
   （fired）**与** density_hint 字段（分列读取，hint 未产生保持 null）、
   全局质量（usable 严格 true、覆盖 ≥ coverage_min）、标定有效、D1∈V
   同源可靠、身份/配置同源核验通过。三层区分：M4 fired（触发证据）→
   M4 density_hint（附加字段）→ M7 human_review（经核验表达）。
   - **允许仅依据 fired 证据即时表达**（B 场景实测成立，不等待普通等级
     确认、不因缺 hint 吞掉可靠证据）；
   - **不得直接复制 M6 human_review_recommended，不得将 debug_evidence
     升级为可信提示**（A1/C9/C9b 实测边界）；
   - B2 型（M4 原始 |V| 不足、仅 fired）保守暂不发布，标注"待会签策略"，
     不得扩大为所有无 hint 场景禁止发布（§2.2）。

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
| 可直接映射（已会签 v0.3 路径） | session/zone/window 身份、frame_start/end、fps、`domain_sets.A/V/V_score/critical`、`window_config`、`time_basis: "video_relative"`、raw_gate_state、final_qualification 顶层枚举、候选分值与等级（扩展载荷）、confirmation 计数、last_known_level、degraded、human_review、csi=null/level=null/formal=false、数据身份三维（data_origin/run_mode/purpose） |
| 新增候选输出字段（扩展载荷，非 v0.3 已可直接消费） | reference_config 摘要、门控/M5/M6 参数快照、机制 2 triggers 明细、机制 3 fired 证据与 density_hint（分列）、D3 成分级解释、config_identity 七项静态身份（§B4）、status 四态、last_valid_frame/ts、机制 3 经核验 human_review 即时提示、local_eligible（补丁后） |
| 历史描述待更新 | Web 文档中结果态描述需与四态对齐（M8 阶段处理，本阶段不改 Web 文档） |
| 兼容性问题 | 无破坏性变更：全部为新增候选字段；正式字段恒 null 不变；候选分值与等级属新增扩展载荷 |
| 未生产字段与 PENDING | n_excluded_pairs（禁止填造）、det_coverage（N/A 语义）、D2/D5 分值、D8 评分、D7 正式接线、local_eligible 原始层（待 §一最小补丁）、empty_valid_set / unmatched_computable_conditions 分支实测（§2.2）、B2 型提示发布策略（待会签） |

---

## 四、交付清单（授权书 §七逐项）

1. **完整 M7 输出合同设计文档及字段来源矩阵**：即本文 §一–§三。
2. **真实同源专项测试代码、执行命令、实际运行日志**：`code/tests/
   test_csi_explain_checkpoint.py`（限定整改后 1118 行）；命令 `python
   code/tests/test_csi_explain_checkpoint.py`；完整实际 stdout 日志（含执行
   命令、Python 版本、HEAD、退出码）随 PR #33 交付评论代码块发布；实测
   63×`[PASS]`、0 `[FAIL]`、退出码 0。
3. **逐场景 PASS/FAIL/BLOCKED 结果**：A1（14）、A1b（1）、A2（5+1 null
   合同）、B（11+手算 4）、B2（1）、C1–C9b（16）、D1–D4（10）、E1–E2（2）
   共 **63 PASS / 0 FAIL / 0 BLOCKED**（明细见 §2.1/§2.2/E；原 48 条主体
   断言语义保留，新增为限定整改项）。
4. **原始输出关键字段证据及最小手算对照**：§2.1 各表（峰值密度 6/49、
   D3=60.0（N_stag=2→0.2、growth=2.0 饱和→1.0）、D4=60、D6=1/3、
   base 未舍入 50.833325、最大适用下限 65 等；修正旧文档 D3=20.0/
   base=40.8333 误记——复审裁定引用的该值源自旧文档，实测值以本轮为准）。
5. **无法从现有模块取得的字段清单及最小补丁提案**：§一表 3 +
   `indicator_states_snapshot`/`adapter_meta` 最小补丁（字段/文件/必要性/
   反例/影响）。
6. **e01–e04 与异常边界验收矩阵**（e01 全维基准输出与手算一致；e02 缺失
   维原因链完整；e03 schema 校验通过；e04 触发依据定位正确——定义见
   docs/RQ2第三批CSI工程拆分.md M7 节）：

| 验收项 | 本阶段铺垫结论（M7-P1 正式执行） |
| --- | --- |
| e01 全维基准与手算一致 | B 场景已实测四域手算（D1=50/D3=60/D4=60/D6=33.33 → base 50.833325 未舍入），显式容差口径（D3/D4 1e-9、base 1e-6），字段来源全部可追溯；PENDING：补丁后 adapter 原始层纳入对照 |
| e02 缺失维原因链完整 | A1（region_purpose_unconfigured 三层原因）、A2（insufficient_samples）、D3 成分级留痕（含两成分参考界完整对照与 M3 纯函数缺一成分负例）均已实测可读 |
| e03 schema 校验通过 | 候选 schema 草案已补（§B5，版本提议 csi-result-candidate/0.2）；结构校验/语义校验分工已定（§G）；生产 schema 文件 M7-P1 再建 |
| e04 触发依据定位正确 | D1 多触发记录 + 最大适用下限 65、严格 > / ≥ 语义分离、非关键域 not_applicable 均已实测 |

7. **M6 原回归与 csi-rules 回归证据**（本分支未改任何既有文件，全部实测）：
   `test_csi_level.py` **164 PASS / 0 FAIL**；`test_csi_m4_quality_gate.py`
   **138 PASS / 0 FAIL**；`test_csi_m2_applicability.py`（csi-rules 回归）
   **106 PASS / 0 FAIL**；`test_csi_window_integration.py` **136 PASS /
   0 FAIL**；`test_csi_aggregate.py` **82 PASS / 0 FAIL**；检查点专项
   **63 PASS / 0 FAIL**（2026-12-22 限定整改轮复跑，仓库根目录，全部
   退出码 0；本分支不修改任何既有模块/测试，回归仅证明无连带影响）。
8. **精确 HEAD/Tree/Base/diff 与双 CI**：授权基线 Base = `6da51d2b21017cbc
   13abc0acf6c5aa80fcdf8b04`（Tree `c01fb6fe2fd00b6624a4ecb09ab05f41fb0e628a`）；
   限定整改轮 Base = 复审已审 HEAD `50f29ebbdf1f3539d0f012e8dfbf034c4db8e2fd`
   （Tree `7ad4d587bb2a4794f0ee6335170134d80b218932`），本轮增量与累计
   diff 以 PR #33 交付评论为准（仅两个白名单文件，累计 2 文件、零修改既有
   文件）。本阶段未将 P0 专项测试接入 CI：**双 CI 13/13 绿灯
   仅证明既有回归通过**，P0 验收依据为本节独立实际运行证据。

### M7-P0.5 交付补充（2026-12-24，handoff v3.34 授权）

9. **两键留痕补丁实施**：`code/scripts/csi_window_integration.py` 仅新增
   `indicator_states_snapshot` / `adapter_meta` 两返回键（同一次实际
   adapter 执行产物的独立深拷贝）及 adapter 未执行提前出口的两键 null
   出口（`_reject` + M2 两处提前返回）；不重跑 adapter/M4/M3、不改任何
   既有计算/门控/归一化/资格/身份/配置语义与异常行为。
10. **专项验收（§2.4，专项测试 §F 共 14 项新增断言，全部实测 [PASS]）**：
    出口覆盖、深拷贝隔离、原计算行为不变三项要求全部满足；跨版本基线
    对照采用**独立旧版 worktree**（基线 `06c078ba902cfc46b2881876f91dbcc3d
    dbbb255` 实际执行，非手写预期字典）：剔除新增两键后 B/A1/A1b/C7/C8/D7
    输出、M5 聚合、M6 确认**全部深度相等**；合法输出及快照通过严格 JSON
    `allow_nan=False` 序列化。
11. **P0 剩余小项同步关闭**：§五.1 B 无触发对照补齐实际身份/references/
    D6 准入上下文（此前遗漏 D6 domain_context），仅改变高密度候选线、
    各自独立 LevelTracker，两组 base/adjusted/counter/level 一致、唯有
    机制 3 触发证据变化，density_hint 明确断言 None，existing_evidence
    检查具体机制项为空；§五.2 C10 原 #31 C2 同构 gating 拼接反例（A1
    实际 gating 负例替换）实测 M5 对账拒绝、M6 无可信当前证据；§五.3
    合同文字收口十项见 §一/§三标注。
12. **回归与基线**：csi-rules 原八步骤完整回归 **933 PASS / 0 FAIL**
    （M2 106 / M4 138 / 接线 51 / M3 156 / D7 100 / 集成 136 / M5 82 /
    M6 164，各退出码 0，Python 3.12.16）；其余纯标准库与 numpy/scipy
    CI 步骤本地实跑全绿；依赖 cv2/onnx/ultralytics 的 RQ3 步骤本分支
    未触碰相关代码，由 push 后 GitHub 双 CI 13/13 验证。检查点专项
    **90 PASS / 0 FAIL**（原 63 条主体断言语义保留 + 新增 27 条）。
    精确基线：业务 HEAD `06c078ba902cfc46b2881876f91dbcc3ddbbb255`
    （Tree `6e2ea7c7cd161748897ddf861eaf98cef79472cd`，开工前已 fetch
    核验并与授权值一致），授权 main `d1317763afcd673c3a1b500dec1e50f602fa779f`
    （本地 main 已同步）。

---

## 五、停工声明

限定整改轮与 M7-P0.5 留痕补丁轮均已完成各自授权范围内的全部工作，
**保持 Draft 正式停工，等待独立复审**：不自行合并、不进入 M7-P1、不启动
M8/M9 新专项、不修改 Web。M7-P1 生产实现继续 HOLD（含 adapter
local_eligible 局部展示资格映射）；上游两键留痕补丁已按 handoff v3.34
限定授权实施完毕，待复审。本轮不创建生产 Schema、不修改已会签 Web 合同
（Schema 草案、候选扩展版本及 Web 兼容方案仍待 P1 及后续会签）。旧 stash
保留，正式评分关闭，候选参数未冻结。

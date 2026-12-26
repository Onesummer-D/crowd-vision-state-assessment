# CSI M8/W3 联合候选交换合同（P0 设计会签稿）

> **状态**：P0 共享合同 Draft，待 Web 消费侧在同一 PR 按 C01–C08 会签；**未冻结**。
> **唯一共享合同作者**：黄（RQ2 / M7 侧）。Web Agent 只做独立消费侧审计与同 PR 会签，双方不得另建竞争合同。
> **M7 内部 Schema / 正式 Schema**：本文件新增的是**候选交换合同版本** `csi-candidate-exchange/0.1`，**不是正式结果 Schema 冻结**；正式评分关闭，`formal_scoring_permitted` 恒 `false`，`csi`/`level` 恒 `null`。
> **P1 / M9 / W4 门禁**：本轮仅 P0 文档会签。P1 生产实施、M9、W4 均 **HOLD**；本文档不授权任何代码实现或合并。

---

## 0. 基线核验、依据与术语

### 0.1 精确 Git 与业务基线核验

本分支与 Draft PR 在创建前已实际执行 `git fetch origin` 与本地 Git 对象核验（本机 `127.0.0.1:12450` 代理未监听，git 操作均使用临时 `-c http.proxy= -c https.proxy=` 直连，未修改仓库 git 配置）：

| 核验项 | 实际值 / 核验结果 |
| --- | --- |
| 原任务授权 main（v3.46） | `30bb47132e0381c08cbae21b55c066fc0412fb7c`；Tree `ff878c84588d16754384737af47dcd3b6b1b49cb`（`git rev-parse 30bb...^{tree}` 实测一致） |
| 总控补充裁定 main（v3.47） | `214e93fa3c068fa8c8cee9b2556d01fde656c24f`；Tree `a207b4d1abdff88e64689d8413f10e1042cbd21f` |
| 本合同创建时最新 `origin/main` | `02fa4c1bbb76536af3e1fe18966f22ed74630885`；Tree `1870cefb872fc49d94b1f598a2da90fac0d46b34`（handoff v3.48） |
| main 增量范围 | `git diff 30bb4713..02fa4c1` **仅改 `handoff.md`**（v3.46→v3.47→v3.48）；`git diff --stat 30bb4713..02fa4c1 -- code docs .github` 为空，业务源码/文档/CI 与 `30bb4713` 完全一致 |
| 分支起点（PR Base） | 基于最新 `origin/main` `02fa4c1bbb76536af3e1fe18966f22ed74630885` 创建 `rq2/m8-w3-contract-p0`；`30bb4713`、`214e93f` 均为其祖先 |
| M7 已合并提交 | `61c7bb8a683bdc2ec2c779b0cf1ce9ba6d19c04b`（`git merge-base --is-ancestor ... 30bb4713` 通过）；PR #33 已 MERGED / CLOSED，**不复用** |
| W2 已合并提交 | `0718ef3abe16729353d0a88366a1e0abbfa42ad3`（ancestor 核验通过）；PR #30 已 MERGED / CLOSED |
| CI 与回归基线 | 据 handoff v3.46/v3.47 登记：M7 合并后 CI `51768678397` 与 v3.45 CI `51768822140` 均 13/13 success，CSI 十步骤 1149 PASS / 0 FAIL；v3.46 CI `51769359311`、v3.47 CI `51930987422` 13/13 success。P0 不重跑全部已结项算法测试（本轮本地实测见 §11） |
| 开放 PR 状态 | 创建分支前 `gh pr list --state open` 返回 `[]`（无竞争 PR） |
| 旧 stash | `stash@{0}: On rq2/csi-dwell-online-v1: WIP: local edits on csi-dwell-online-v1 before RQ2 window integration` 原样保留，未触碰 |
| 本轮 diff 白名单 | 仅新增 `docs/CSIM8-W3候选交换合同.md` 一个文件；不改生产代码、既有 Schema、既有 Web 合同/测试、CI、`PROGRESS.md`、`handoff.md`、RQ3 |

### 0.2 已实际阅读的源码与文档（均以合并后实际代码为准）

- `docs/RQ2第三批CSI工程拆分.md`（M8 定义与 w01–w03 在 L305–320；M7 L290–303）。
- `docs/CSI本地Web接口.md` v0.3（§一–§八；注意其 L8/L122/L212 等处“M5 尚未实施”以及 L559“M7 尚未实现”为**历史草案表述**，仅作历史留痕，**不作为当前实现状态**：当前 M5 `csi_aggregate.py`、M6 `csi_level.py`、M7 `csi_explain.py` 均已实施并合并，B 场景实测 `aggregate_state="aggregated"`）。
- `docs/CSIM7输出合同与实施准备.md`（含 v3.36/v3.38/v3.43 更新；其早期表格中的 PENDING 已按最新 v3.43/v3.44 收口状态理解）。
- `code/scripts/csi_explain.py`（1475 行全文，HEAD `02fa4c1`）、`code/scripts/csi_rules.py`（`validate_params` L105–177、`normalize_window_config` L180–203）、`csi_window_integration.py`（L859–915、L916–1010）、`csi_window_adapter.py`（L405–436）、`csi_level.py`（L629–950）、`csi_aggregate.py`（L166–180、L617–650）、`rq2_joint_consume.py`（L336–373）。
- `code/schemas/csi_result.schema.json`（draft-07，`$id = csi-result-candidate/0.2`）。
- `code/tests/test_csi_explain.py`、`code/tests/test_csi_explain_checkpoint.py`、`code/tests/test_csi_window_integration.py`（场景夹具与真实调用方式）。
- `code/web/server/repository.py`、`identity.py`、`app.py`、`validate.py`、`snapshots.py` 全文。
- Web 前端：`code/web/frontend/src/providers/httpMapping.ts`、`httpProvider.ts`、`src/state/appStore.ts`、`src/types/domain.ts`、`src/viewmodels/detailViewModels.ts`（相关片段与全文）。
- `handoff.md` v3.41（L366–369）、v3.44（L347–351）、v3.46（L335–340）、v3.47（L325–333）、v3.48（L319–323）。
- 负责人转发的两份任务/裁定材料：`M8/W3-P0｜联合候选交换合同设计与生产侧会签` 与 `M8/W3-P0｜消费侧独立审计后的总控补充裁定`。

**未直接读取的材料（如实声明）**：Web 本地报告 `outputs/M8-W3-P0消费侧独立审计.md` 及其附录 A.1–A.6 原文不在仓库中，本工作区亦未检索到该文件。本文引用 J 编号时严格以 `handoff.md` v3.47 已转引裁定的条目（J1/J2/J3/J4/J5/J6/J9/J11/J14）为准；未转引的 J 编号及 A.1–A.6 原文映射由 Web 在本 PR 会签时核对确认（见 §14 PENDING）。

### 0.3 术语、集合与时间基

- **评分域**：`D1–D7` 为候选评分候选域；`D8` 恒 `diagnostic_only`，永不进入 `A/V/V_score/critical`、不占分母席位。
- **四集合**：`A`（M2 适用集）、`V`（M4 原始有效观测集，`raw_valid_set`）、`V_score`（M3 归一化后最终有效集）、`critical`（M2 关键集，M7 字段名 `critical`，接口矩阵与 UI 亦称 Critical）；结构约束 `V_score ⊆ V ⊆ A`、`critical ⊆ A`。**`V` 是原始门控集合，不等于候选可聚合集合**（实测 D2 可在 `V` 中但 `state=pending`、`inmv=null`、`final_scoring_eligible=false`）。
- **三层域资格（必须独立保留，不互相替代）**：
  1. 局部展示资格 `local_eligible`（M7 依真实原始状态派生；adapter 本身不生产该键）；
  2. adapter 原始层评分资格 `scoring_eligible`（严格布尔）+ `scoring_eligible_known`（adapter 是否生产了严格布尔）；
  3. 原始门控资格 `raw_gate_eligible`（`dim ∈ V`）与最终评分资格 `final_scoring_eligible`（`dim ∈ V_score`）。
- **窗口长度/步长不等式（含 v3.48 勘误，唯一口径）**：设窗口长度 `W = window_frames`、步长 `S = step_frames`。依 `code/web/server/identity.py` L78–79 `canonical_window_config` 与 v3.48 勘误：
  - 恒要求 **`0 < S ≤ W`**（且 `W ≥ 1`，均为严格整数）；
  - `S < W`：合法重叠窗口；
  - `S = W`：合法无重叠窗口；
  - `S > W`：非法，拒绝（不是合法空洞/跳跃配置）。历史 `S<W` 重叠下相邻窗口帧区间允许重叠，历史序列按 `index` 严格降序，允许合法缺窗，不要求相邻点帧区间互不重叠或首尾相接。
- **双时间基与三种新鲜度**：
  - 窗口 `start_ts/end_ts/last_valid_ts` 及 M6 `confirmed_at_s`：视频相对秒（`frame / fps`，固定帧率离线契约），顶层 `time_basis = "video_relative"`；
  - `generated_at`：Unix 绝对秒（W2 `check_input_boundary` 要求有限且 `0 < generated_at ≤ 4102444800`）；
  - **禁止**用 Unix `generated_at` 减视频相对 `last_valid_ts` 推断观测陈旧，**禁止**用 `generated_at` 做增量/新旧判定（增量只看 `index` 与 `revision`）。生成滞后 = 判断端当前 Unix 时刻 − `generated_at`（同绝对时钟），仅 live 语义使用，replay 回放不按 `generated_at` 裁剪；服务连接状态由 `/health` 与前端连接态独立表达。

---

## 1. 范围与版本策略

### 1.1 本阶段数据与运行范围

| 维度 | P1 允许值（交换记录强制） | 边界与未授权范围 |
| --- | --- | --- |
| `data_origin` | `"synthetic"`（严格字符串） | W2 `check_input_boundary` L106 拒绝 `authorized`；M7 Schema L30 亦 const `synthetic`。`authorized` 属后续另行授权范围，本轮 **PENDING/HOLD** |
| `run_mode` | `"replay"` | W2 `VALID_RUN_MODES` 仅 `("replay",)`；`live` 不在 P1 范围 |
| `purpose` | `"candidate"` | M7 输出固定 `candidate`；W2 同时兼容旧 fixture 的 `debug`（旧 fixture 语义不追溯改变） |
| `formal_scoring_permitted` | `false`（显式键，不可删） | 恒 false；正式评分未获许可 |
| `candidate_only` | `true`（M7 原生字段，保留在 `m7` 与顶层） | 标明全部为候选输出 |
| `status`（磁盘交换记录） | `"ok"` / `"not_evaluable"` / `"fault"` | **磁盘交换文件禁止 `no_data`**；`no_data` 仅由 Web 服务按已登记作用域无已提交窗口推导（旧 W2 fixture 的 `status=no_data` 兼容不追溯废除，见 C06/J2） |
| `csi` / `level` | `null` / `null`（显式键，不可删） | 恒 null；附 `csi_null_reason = "formal_scoring_pending_signoff"`；候选分值/候选等级独立成字段，绝不写入 `csi`/`level` |

### 1.2 四层版本标识（各管一层，不混用）

| 标识 | 本合同规定值 | 所有者 / 说明 |
| --- | --- | --- |
| M7 内部候选 Schema `schema_version`（位于 `m7.schema_version`） | 当前代码为 `csi-result-candidate/0.2`；**P1 最小补丁提议升为 `csi-result-candidate/0.3`**（仅因新增两个显式结构化键 `m7_disposition`、`domain_sets_evaluated` 并调整 `gating_params.effective` 来源，避免同版本字符串对应两种必填结构） | 黄。候选 Schema，仍未冻结为正式 Schema |
| 候选交换载荷版本 `schema_version`（交换顶层） | **`csi-candidate-exchange/0.1`**（本合同提议值，随双方 C01–C08 会签在本 HEAD 冻结用于 P1 实施；非正式 Schema 冻结） | 黄主笔映射，双方会签 |
| 轨迹接口契约 `contract_version` | 交换顶层 `contract_version: "1.2"`（沿用 v0.3 轨迹契约声明）；M7 内部 `contract_version = "csi-candidate-contract-0.2"` 原样保留于 `m7.contract_version`，不覆盖 | W2 `identity.py` 不校验该字段；仅作留痕，禁止拿它当 scope 配置身份 |
| 规则与配置身份 `rules_config_version` / `config_version` / `window_config` | `rules_config_version` 取非空字符串（`config_identity.rules_config_version`，当前为 `"csi-rules-v3.1"`）；`config_version` 取配置包内容身份（§6）；`window_config` 为交换 5 字段快照（§5.1） | `config_version` 是内容身份，不是人工版本标签 `ref-cand-0.1` |

**M7 `rules_config_version` 可空陷阱（实测）**：`m7.rules_config_version` 在 M2 早退出口为 `null`（`csi_result.schema.json` L74 允许 `null`，`05_C7_early_fault.json` 实测 `rules_config_version: null`），而 `identity.compute_scope_id` L87–88 强制非空字符串。因此**交换顶层 `rules_config_version` 必须取自非空的 `m7.config_identity.rules_config_version`（即 `cr.RULES_CONFIG_VERSION`）并与配置包登记值逐字相等**；若 `m7.rules_config_version` 非 null 还须与之相等。绝不直接用可空的 `m7.rules_config_version` 计算 `scope_id`。

---

## 2. 端到端数据流与唯一映射责任

### 2.1 唯一数据流（只读 GET，无 HTTP 写端点）

```
[串行生产侧，黄]
ExplainContext（每实例绑定单一 session_id + 单一 zone + 单一静态配置，同实例严格串行）
  │  唯一可信生产入口
  ▼
ExplainContext.consume(...) ──► 返回真实 M7 dict（m7_result）
  │
  │  生产侧单一 Writer 公开写入入口 write_from_consume(ctx, consume_kwargs, *, revision, generated_at, ...)
  │  （Writer 自己在锁内调用 ctx.consume 并立即处理其返回值；公开 API 不接受外部 dict / seal / 自报 publishable）
  ▼
生产侧唯一版本化映射 build_exchange_record(m7_result, bundle, ...)（拟新增 code/scripts/csi_exchange.py）
  ├─ 生成配置包/scope（会话启动预登记阶段，先于任何窗口结果文件）
  ├─ 独立语义校验 + jsonschema 校验（交换 Schema + M7 Schema）
  ▼
本地文件原子提交（sessions.json/bundle 预登记 → 不可变窗口 .json → commit-ledger.jsonl fsync 追加）
  │
  ▼
[消费侧，Web（只读，不触发计算）]
W2 Repository.reload（最小扩展：读账本、核已提交记录与配置包、不发布孤儿文件）
  ▼
现有 7 个 GET 端点（app.py：/sessions、/zones、/result/latest、/result/window、/series、/quality/latest、/health）
  ▼
httpProvider.ts（身份/scope_identity 回显核验、共享 windowRevWatermark、一次 409 重试）→ httpMapping.ts（纯搬运与类型收窄）
  ▼
Vue 页面/ViewModel（四态分离、正式 csi/level 恒 null、候选独立展示、C07 人工核查展示复核、零外部请求）
```

- **M8 与 W3 是同一个接口项目**（handoff v3.46）：直接复用 W2 已验收的 HTTP 服务、只读仓储、快照与查询端点主体，**不另起 HTTP 服务器、不新增写接口**。
- **完整 M7 证据作为事实源**：交换顶层保留 Web 直接消费的平面字段，同时在 `m7` 键内嵌**完整、逐字未改的 `ExplainContext.consume` 返回对象**。平面字段只能由 `build_exchange_record` 从同一 `m7_result` 生成，Web 在入库时核验两者关键投影一致。
- **避免两端重复转换**：M7 → 交换包络的转换**只发生在生产侧 `code/scripts/csi_exchange.py`**。Web 服务端按交换包络核验并原样透传（`app.py` `_window_view` 保持 `return rec.payload`），前端 `httpMapping.ts` 只做交换字段 → 前端领域类型的**一次纯字段搬运**，不做二次归一化、不做 ×100 缩放、不从分数反推提示。

### 2.2 唯一哈希与规范化实现归属（禁止两套算法）

经本地源码与实跑验证（§11.2），以下三个函数均为纯标准库、无 HTTP 启动副作用，是跨双方共享的**唯一实现**：

| 用途 | 唯一实现位置与签名 | 文件所有者 | 复用方式 |
| --- | --- | --- | --- |
| 5 字段 `window_config` 规范化 | `code/web/server/identity.py`：`canonical_window_config(cfg)` | Web | 黄 Writer/映射器只读导入调用，不修改 |
| `scope_id` 计算 | `code/web/server/identity.py`：`compute_scope_id(config_version, rules_config_version, window_config)` | Web | 黄 Writer/manifest 生成器离线导入调用；Web 仓储与 `_load_manifest` 独立重算核验。P1 **禁止改变其哈希输入格式**（仍是三字段 `config_version`/`rules_config_version`/`canonical_window_config` 的 `sort_keys=True, ensure_ascii=False, separators=(",",":")` JSON → SHA-256 → `"sc-"+hex[:16]`） |
| 规范 JSON 内容 SHA-256 指纹 | `code/web/server/validate.py`：`canonical_hash(obj)`（对 bundle 对象、静态身份 `static_identity` 与最终交换载荷统一适用） | Web | 黄 Writer 计算账本 `content_hash`、配置包摘要、静态身份摘要复核时离线导入调用；Web 重算 `canonical_hash` 核验 |

**Python 导入可行性（已实测）**：仓库顶层目录名为 `code`，与 Python 标准库 `code` 模块同名；直接把仓库根加入 `sys.path` 后 `import code.web...` 会命中标准库 `code` 而报 `ModuleNotFoundError: 'code' is not a package`（本轮实测复现）。因此黄侧 `csi_exchange.py` 必须将**仓库绝对路径下的 `code/web` 子目录**加入 `sys.path`（或包路径加载后别名），再执行 `from server.identity import canonical_window_config, compute_scope_id` 与 `from server.validate import canonical_hash`；`code/web/server/__init__.py` 仅含 docstring，无启动副作用。严禁黄在 `code/scripts` 另写一套 `scope_id` 或 `canonical_hash` 算法。

**与 M7 `static_identity_digest` 的一致性（已实测）**：对真实 B 载荷 `config_identity.static_identity`（纯 JSON 对象）计算 `validate.canonical_hash(sid)`，结果与 M7 `static_identity_digest` **完全相等**（均为 64 位小写 hex）。因此交换层与 Web 统一使用 `canonical_hash` 重算核对静态身份摘要即可；M7 内部 `_sha256_canonical` 对纯 JSON 对象与之逐字节等价。

---

## 3. C01 生产状态、发布许可与写入许可

### 3.1 核心问题：M6 `evaluation_state="rejected"` 一词两义（实测证据）

静态阅读与实跑共同发现，**不能**用以下任何单字段直接决定 Writer 是否写入：

1. M7 `publishable` 当前仅是 `status == "ok"`（`csi_explain.py` L1167），会把 A1/A2 合法 `not_evaluable` 双真提示和合法当前 `fault` 全部挡在门外。
2. M6 `evaluation_state == "rejected"` 同时出现在两类完全不同场景：
   - **旧窗/水位拒绝**：如消费 idx 1、2、3 后再消费 idx 2，`rejection_reasons` 为 `out_of_order_window: ...`（`06_old_window_rejected.json`），确属禁写旧窗；此时 M7 顶层 `status` 实测为 **`not_evaluable`**、`final_qualification` 为 **`candidate_met`**、`aggregate_state` 为 `aggregated`，而当前候选分值/等级仍被 M7 置 null（若只看 `status` 或 `final_qualification` 都会误判）。
   - **当前位置输入门控拒绝**：A1b 窗口增长基线缺失导致 M4 `fault`（`05c_A1b_fault.json`）以及顺序实测“先消费窗口 0 不可用（`interrupted`）再消费窗口 1 fault”中，M6 在身份/可消费性预检返回 `evaluation_state="rejected"`（首条原因 `unidentifiable_input: ... raw_gate_not_scorable: 'fault' ...`，`tracker_state_unchanged=True`），但 M7 顶层 `status` 为 **`fault`**、`raw_gate_state` 为 `fault`，这是**合法配置下的当前窗口业务故障**，按 C01 与补充裁定 IV **必须可存储、可查询（HTTP 200 业务 fault）**。

因此合同规定：禁止 Writer/Web 通过 `rejection_reasons` 中文字符串模糊匹配判断旧窗，也禁止仅凭 `evaluation_state=="rejected"` 一刀切。改由 M7 内部基于**结构化配置标志 + 消费前跟踪器数值游标谓词**产生显式结构化分类 `m7_disposition`。

### 3.2 P1 M7 最小补充的两个显式字段（仅 P1 实施，本轮不改代码）

在 `code/scripts/csi_explain.py` 内部（M7 可直接访问 `joint`、`out`、请求窗口与 `self._tracker`），计算并输出两个必填键（同步 `csi_result.schema.json` 升 `csi-result-candidate/0.3` 与专项测试）：

1. **`domain_sets_evaluated`**（严格布尔）：`out.get("gating") is not None and out.get("raw_gate_state") != "fault"`。
   - 依据：M2 `region_config_missing`/`config_invalid` 早退出口 `gating=None` 且 `out` 把 `applicable/critical` 写死为 `[]`（`csi_window_integration.py` L873–890、L895–912）；M4 `fault` 时实测 `domain_sets` 四集合也被塌缩为 `[]`（`05c_A1b_fault` 实测 `A=[]`、`critical=[]`，且全部指标 `state=not_applicable`）。这些 `[]` **不是“已评估后真实空集”**。
   - A1/A2/B2 等 M4 非 fault 门控输出 `domain_sets_evaluated = true`，集合为真实集合（可为真实空集 `[]`）。
2. **`m7_disposition`**（字符串枚举，按以下优先级判定）：

| 优先级 | 值 | 精确结构化判据（无中文自由文本模糊匹配） | Writer 处置 |
| --- | --- | --- | --- |
| 1 | `illegal_config` | `app.region_config_missing is True` 或 `bool(app.config_invalid)`（`app` 取 `joint.meta.csi_applicability[zone]`，缺省 `{}`），或 `candidate_qualification.reasons` 中含精确 token `"region_config_missing"` / `"config_invalid"`；此外调用侧未给非空 `{zone: zone_cfg}`（`zone_cfgs={}` 会在 `rq2_joint_consume.py` L337 `if zone_cfgs:` 跳过 M2）或配置包预登记已排除该区域时，由 Writer 直接判不可写 | **禁止写入**窗口目录；不写文件、不建账本 commit |
| 2 | `current_ok` | `status == "ok"` 且 `aggregate_state == "aggregated"`、`evaluation_state ∈ {"evaluated","idempotent_replay"}`、`candidate_qualification.candidate_scoring_eligible is True`、`raw_gate_state ∈ {"computable","partial"}`（即 M7 `current_ok` 同源条件） | 可写；当前候选分值与等级可发布 |
| 3 | `stale_rejected` | `m6.evaluation_state == "rejected"` 且命中下述**消费前数值游标谓词**（捕获 `trial = deepcopy(self._tracker)` **之前**的游标：`last_index/last_fs/last_fe/wm/broken`）：<br>• `last_index is not None and (fe < last_fe or idx < last_index)`（对齐 `csi_level.py` L720）<br>• 或 `last_fe is not None and fe == last_fe and not (idx == last_index and fs == last_fs)`（对齐 L729–730）<br>• 或 `wm is not None and end_s < wm`（对齐 L768，`end_s = fe/fps`）<br>• 或 `wm is not None and end_s == wm and broken`（对齐 L776 打断水位内重放） | **禁止写入、禁止覆盖**；不改账本已提交水位 |
| 4 | `current_fault` | 非上述三类且 `status == "fault"`（合法静态配置、当前位置窗口级 M4 fault，如 A1b `growth=None`；允许 `evaluation_state=="rejected"` 系输入门控拒绝） | **允许写入**；读取时 HTTP 200 `status="fault"` 业务结果 |
| 5 | `current_not_evaluable` | 其余非早退/非旧窗的 `status == "not_evaluable"`（含 A1/A2/B2 `interrupted`、低覆盖/标定无效/资格不足等当前窗口不可评估） | **允许写入**；当前候选分值与等级恒 null |

- `consume` 的集成错配（如 `session_id` 不符）在 `csi_explain.py` L1401–1404 抛 `ExplainError("integration_rejected: ...")`，**根本不返回载荷**；`static_config_changed` 在 L1426 先验抛 `ExplainError`；非法 `revision`/`generated_at` 在 L1380–1384 先验抛 `ExplainError`。这类异常路径无文件产生。
- 非法门控参数（`cr.validate_params` 不通过、`min_valid_domains < 4`）当前由 `integrate_window` L864–868 抛 `ValueError`；P1 在 `consume` 先验阶段将其捕获转为 `ExplainError` 并在任何有状态消费前终止（非法参数不冒充合法当前诊断）。

### 3.3 三种许可的正式定义

交换顶层提供两个显式布尔 `candidate_score_releasable`、`diagnostic_storable`，与 M7 遗留 `publishable` 分列：

| 语义 | 字段与公式 | 对载荷与展示的要求 |
| --- | --- | --- |
| **1. 当前候选分值可发布** | `candidate_score_releasable := (m7_disposition == "current_ok")`（并交叉核验分值非 null、有限、∈[0,100]、`base ≤ adjusted + 1e-9`、等级与 adjusted 映射一致——M7 `_verify_inputs` 已做部分核验） | 仅此时顶层 `aggregation.csi_base_candidate`、`aggregation.csi_adjusted_candidate`、`level_block.level_candidate`、`level_block.confirmed_level_candidate` 可为非 null（`confirmed_level_candidate` 本身在确认未达成时合法为 null，确认状态看 `level_block.confirmation`）。其余一切情况这四个当前候选字段**必须为 null**（`level_candidate` 与 `confirmed_level_candidate` 亦 null） |
| **2. 当前合法诊断结果可存储并展示** | `diagnostic_storable := (m7_disposition ∈ {"current_ok", "current_not_evaluable", "current_fault"})` | 凡成功落盘的交换窗口文件，顶层 `diagnostic_storable` **恒为 `true`**（非 true 的根本不写盘；Web `repository` 复核非 true 一律拒收）。其中：<br>• A1/A2：保留 `status="not_evaluable"`、`quality`（usable/coverage/calibration）、`local_eligible=true` 的真实可展示原始指标（如 D1 `raw.peak_per_m2`）、独立可信人工核查双真提示（`human_review.evidence_checked=true, recommended=true`）、当前候选分值与等级为 `null`。<br>• B2：`status="not_evaluable"`、`m7_disposition="current_not_evaluable"`，可存储诊断证据，但提示 `recommended=false`（保守不发布）。<br>• 合法当前 fault（`current_fault`）：可存储；HTTP 查询返回 200 与 `status:"fault"`，候选分值/等级 null，不伪造指标；`last_valid_frame/last_valid_ts` 保留窗内真实观测游标（`05c_A1b` 实测 19/1.9s），`local_eligible` 全 false，前端不得把 `m7` 原始留痕 raw 值当当前有效指标展示（见 C05/C07） |
| **3. 拒绝型结果禁止写入与覆盖** | `m7_disposition ∈ {"stale_rejected", "illegal_config"}`、未捕获前抛出的 `ExplainError`（身份错配 `integration_rejected`、静态配置变化 `static_config_changed`、非法 revision/generated_at 等）、任何非 `write_from_consume` 来源的字典/自封结果 | **一律不写窗口文件、不覆盖已有文件、不推进账本提交水位、不解除冲突闩锁**；也不得以高 `revision` 或独立离线补算绕过旧窗拒绝 |

### 3.4 对现有 `publishable` 的最小调整结论

- **不**要求把 M7 `publishable` 改成“诊断可写”从而混淆原字段含义；P1 最小方案是：
  1. M7 层 `publishable` 数值仍保留 `status == "ok"`（兼容 M7 既有断言与审计含义），但**在 `csi_explain.py` docstring / Schema description 中明确降级为 M7 历史兼容字段，禁止作为 Writer 存储许可或 Web 候选值有效性的单独依据**（若 P1 白名单允许同步 `csi_result.schema.json` description 文字，仅改描述不改判定）；
  2. Writer 与 Web 一律只认交换层显式 `m7_disposition` / `candidate_score_releasable` / `diagnostic_storable` 三件套加独立语义核验，**绝不单独相信自报 `publishable`**（交换载荷中的 `publishable` 仅作透传留痕，且必须与 `m7.publishable` 相等）。

---

## 4. C02 Writer 合同与持久化提交账本

### 4.1 单一 Writer 与可信来源边界

- **本地 Writer，不实现 HTTP 写入端点**。Web 服务永远只读（`do_GET` only），文件写入由生产侧独立进程/运行器完成。
- **公开写入 API 形态**：`CandidateResultWriter.write_from_consume(ctx, consume_kwargs, *, bundle_ref, revision, generated_at, cancel_check=None)`。
  - Writer 内部持有单进程互斥锁（同一 `data_dir` 通过文件锁防多进程并发写，锁内全程串行），**在同一临界区内先记录 `ctx` 消费前游标快照、再调用 `ctx.consume(..., revision=revision, generated_at=generated_at)`，拿到返回 dict 后立即映射、校验、落盘**。公开 API **不接受** `result`/`joint`/`m5` 字典、不接受 `seal_payload`、不接受外部自报 `publishable`/`m7_disposition`。
  - 为支持“文件已改名落盘但账本追加前崩溃”后的同字节恢复提交，另设内部方法 `_resume_commit(intent)`（只读取 Writer 自己持久化的待提交意图或同路径已存在不可变文件的字节哈希，校验与账本/包络一致后补账本记录），不开放给外部任意字典。
- **Context 串行纪律**：同一 `ExplainContext` 实例严格单线程串行调用；每个实例只绑定一个 `session_id`、一个 `zone` 和一份静态配置（M7 `_static_identity` 含 `session_id` 与 `zone`，跨 zone/跨 session 调用必然触发 `static_config_changed` 或身份拒绝，因此多区域生产必须为每个区域建立独立 `ExplainContext` 与对应跟踪器，禁止多区域共享一个 Context）。
- **不夸大的安全边界**：沿用 handoff v3.44 裁定——该信任链防普通错误调用、跨窗拼接、外部手拼字典与自封结果，不宣称防御任意同进程恶意代码沙箱逃逸。

### 4.2 Schema 与独立语义校验（两层都要）

Writer 在任何写盘动作前依次执行：

1. **JSON Schema 结构校验（生产侧执行）**：
   - 内嵌 `m7` 通过 `code/schemas/csi_result.schema.json`（P1 `0.3`）`jsonschema.validate`；
   - 交换包络通过拟新增 `code/schemas/csi_candidate_exchange.schema.json`（draft-07，`additionalProperties: false` 约束固定顶层键；`m7` 子对象引用或内嵌 M7 schema）。`jsonschema` 已是 M7 CI 固定依赖（4.23.0）。
2. **独立程序语义校验（不依赖 Schema 跨字段能力）**：
   - 严格 JSON 序列化 `json.dumps(..., allow_nan=False)` 与 `strict_loads` 口径（拒 NaN/Inf、拒重复键、拒布尔充当整数）；
   - `m7.m7_disposition` 与 `m7_disposition` 重算一致；`status`/`m7_disposition` 配对合法；`status="ok"` ⇔ `m7_disposition="current_ok"`；`candidate_score_releasable` ⇔ `m7_disposition=="current_ok"`；非 `current_ok` 时四个当前候选分值/等级字段全 null；
   - `canonical_window_config(window_config)` 通过（5 键齐全、`0 < S ≤ W`、`fps > 0` 有限、`coverage_min ∈ (0,1]`），且与 `m7.window_config` 四键逐值相等；`fps == m7.fps == window_config.fps`（浮点规范化后严格相等）；`window_length == window_config.window_frames`；`step_frames == window_config.step_frames`；
   - `check_window_bounds(window_id, window_config)` 通过：`index ∈ [0, 1_000_000]` 严格整数，`revision ∈ [1, 1_000_000]` 严格整数，`frame_start == index*S`、`frame_end == frame_start + W - 1`（闭区间）、`start_ts/end_ts` 与 `frame/fps` 误差 `≤ 1e-4`、`last_valid_frame/last_valid_ts` 成对出现或同 null 且 `last_valid_frame ∈ [frame_start, frame_end]`（**不支持的部分尾窗若不满足 `fe = fs+W-1` 则拒写，绝不补齐伪造帧号**）；`generated_at ∈ (0, 4102444800]`；
   - `session_id`/`zone_id` 与 `bundle` 绑定区域一致，`static_identity_digest` 等于 `bundle.zone_static_digests[zone_id]`，且 `canonical_hash(m7.config_identity.static_identity) == static_identity_digest`；
   - 集合与资格一致性（按 `sets_status` 分支，细则见 C05 校验矩阵）；`m7.domain_sets` 满足 `V_score ⊆ V ⊆ A`、`critical ⊆ A` 当 `domain_sets_evaluated` 为 true；
   - **Write 写前对顶层平面视图与 `m7` 事实源的投影一致性自检**（`window_id`、`status`、`domain_sets`（在 `sets_status` 映射规则下）、`metrics`（映射规则下）、`aggregation`、`level_block`、`quality`、`human_review` 逐键深度相等）。

### 4.3 目录组织、路径安全、普通文件与大小/数量上限

| 项 | 合同规定（对齐并满足 W2 `repository.py` 上限） |
| --- | --- |
| 目录布局 | `<data_dir>/sessions.json`；窗口结果放在子目录 `<data_dir>/w/<session_id>/<zone_id>/<scope_id>/w{index:06d}.r{revision:06d}.json`（不可变文件名，含 `index` 与 `revision`；同一 key+revision 只有一个规范最终路径） |
| 路径与 ID 安全 | `session_id`、`zone_id` 匹配 `^[A-Za-z0-9_.\-]{1,64}$` 且**额外显式拒绝 `"."` 与 `".."`**（注意该正则本身允许 `".."`，必须单独挡）；所有最终路径、父目录逐级 `os.path.realpath` 核验位于 `os.path.realpath(data_dir)` 之内；禁止任何符号链接（目录或文件），禁止写入链接替换竞态目录 |
| 普通文件与有界读写 | 写入临时文件用排他创建（`O_CREAT \| O_EXCL`，不存在即报错）的 `.tmp-<random>` 文件（**绝不以 `.json` 结尾**）；读取复核用有界循环读取（参照 `_read_bounded`），不依赖读取前 `getsize`；写后 `os.fstat` 确认普通文件（非 FIFO/设备/链接） |
| 临时文件排除扫描 | 临时文件后缀一律非 `.json`（`.tmp-*`/`.partial`）。现有 W2 `repository.py` L301 `if not name.endswith(".json") or name == "sessions.json": continue` 天然忽略；P1 `repository.py` 再显式排除 `commit-ledger.jsonl` 与账本锁文件 |
| 单窗口文件大小 | 序列化后 UTF-8 字节数 `≤ MAX_FILE_BYTES = 5 MiB = 5,242,880` 字节；超限拒写（实测 M7 B 单份 JSON 约 27.1 KB，内嵌 `m7` 的交换包络约 50–60 KB，远低于上限） |
| `sessions.json` 上限 | `≤ MAX_MANIFEST_BYTES = 1 MiB = 1,048,576` 字节；`sessions` 数 `≤ 1024`，每 session `zones` 数 `≤ 256`。Writer 每次预登记更新 manifest 后先序列化测字节数，超 1 MiB 即停止登记并报容量错误（`bundle` 内嵌使大 zone 数清单膨胀，必须实测控制，不擅自调高 W2 上限） |
| 文件数量上限与到限停写 | 沿用 W2 `MAX_FILES = 20,000` 个 `.json` 窗口文件上限。Writer 在新建窗口文件前检查当前目录内窗口 `.json` 总数（含已存在孤儿文件，**不含** `.jsonl` 账本），达到 `20,000` 时**明确拒绝继续新建窗口文件**（抛 `WriterCapacityError` 并记录诊断），绝不自动清理/覆盖旧 revision 腾位置 |
| 提交账本容量上限 | `commit-ledger.jsonl` 每行 `≤ 4 KiB`，账本总字节 `≤ 64 MiB`、总行数 `≤ 500,000` 行；接近/达到上限即**停止新提交并显式报错**（账本文件存在性/可读性异常按 C02 损坏处理）。P1 **不开放自动清理、不开放日志压缩删历史** |

### 4.4 `generated_at` 与内容指纹、重试幂等

- **内容指纹定义**：`content_hash = canonical_hash(exchange_payload)`（`validate.py` 同一实现：完整交换包络（含内嵌 `m7` 与顶层 `generated_at`）经 `sort_keys=True, ensure_ascii=False, separators=(",",":")` 序列化后的 SHA-256）。这与 W2 `repository.py` L328 计算磁盘文件指纹的 `canonical_hash(payload)` **完全同算法同输入**，因此账本登记的 `content_hash` 可直接与 Web 扫描文件所得 `canonical_hash(payload)` 对账。
- **`generated_at` 包含在指纹内，但重试不得重生成**：
  - 因为 `generated_at` 在载荷内，同一 `(key, revision)` 若重试时重新取系统时钟，就会制造“同 revision 不同 `generated_at` → 不同 `content_hash` → 冲突”。
  - 规则：每个逻辑提交 `(session_id, zone_id, scope_id, index, revision)` 在**首次尝试前固定一次 `generated_at`**，持久化在 Writer 的小型待提交意图文件 `<data_dir>/w/_intents/<hash>.json.tmp`（改名前仅供 Writer 恢复用，后缀非最终 `.json`；或直接由运行器为本次逻辑窗口固定并传入同一个 `generated_at` 参数调用 `write_from_consume`）。**任何同一次重试必须复用首次的 `generated_at` 与同一字节序列，不得重新调用 `ctx.consume` 取新时钟**。
  - `generated_at` 只表达“结果生成时刻”，不参与新旧、先后顺序或修订大小判断（修订顺序只看 `window_id.revision`）。
  - `revision` 由谁分配：由生产侧运行器按 `(session_id, zone_id, scope_id, index)` 维护并持久化在账本中（同窗口每次需要替换展示内容的**新逻辑修订**递增分配新 `revision`；同一逻辑提交的失败重试沿用同一 `revision`）。严禁用 `generated_at` 冒充 `revision`。

### 4.5 最小持久化提交账本（`commit-ledger.jsonl`）

**为什么必须有账本（对应补充裁定 V / K7）**：W2 当前 `repository.py` 的 `_watermark` 只存在进程内存（L98–103）；只追加不可变结果文件只能证明正常路径不覆盖，**不能证明异常删除/停机损坏后重启不会把低 revision 复活为当前**。因此 P1 引入唯一 Writer 写、Web 只读的追加式账本：

- **文件名与位置**：`<data_dir>/commit-ledger.jsonl`。
  - 后缀是 `.jsonl` 而非 `.json`，因此现有 W2 扫描（仅处理 `.endswith(".json")`）不会把它误当窗口文件；P1 `repository.py` 仍显式排除该文件名和账本临时/锁文件，并在遍历计数中明确不把它计入 20,000 窗口文件。
  - 每个记录占**一整行** UTF-8 JSON（紧凑序列化，行尾固定 `\n`），写入后 `flush() + os.fsync()`。
- **预初始化**：Writer 在会话首次预登记写 `sessions.json` 的同时，若账本尚不存在则排他创建空账本文件并 `fsync`。由此在 Exchange 模式下，**账本文件缺失永远是异常**，不会被误解释为“全新空数据集”。
- **记录格式**（严格 JSON 对象，禁止多余未知操作）：

| 字段 | 类型 / 约束 | 说明 |
| --- | --- | --- |
| `ledger_format` | const `"m8w3-commit-ledger/1"` | 账本格式版本 |
| `seq` | 严格正整数，账本内严格连续递增（从 1 起，每条 +1） | 重放顺序依据；发现跳号/重复/回退视为账本损坏（完整行范围内） |
| `op` | `"commit"` 或 `"conflict_latch"` | 记录类型 |
| `session_id` / `zone_id` / `scope_id` | 非空字符串，符合安全 ID 规则 | 与结果键绑定（**key = `(session_id, zone_id, scope_id, index)`**） |
| `index` | 严格整数 `0..1,000,000` | 窗口序号（`window_id.index`） |
| `revision` | 严格整数 `1..1,000,000` | 本次提交或闩锁的修订号 |
| `content_hash` | 64 位小写 hex 字符串；`conflict_latch` 可为 `null`（与 W2 `_watermark` 冲突闩锁语义一致） | `commit` 时必须等于对应窗口文件 `canonical_hash(payload)` |
| `rel_path` | 相对 `data_dir` 的正斜杠规范路径，不含 `..`、不以 `/` 开头 | `commit` 的最终不可变窗口文件相对路径（`w/...`）；`conflict_latch` 可为 `null` |
| `commit_state` | `"committed"`（对应 `op="commit"`）或 `"conflict_latched"`（对应 `op="conflict_latch"`） | 已提交状态显式绑定 |

### 4.6 提交顺序、原子可见与 `sessions.json` 顺序

一次新窗口（或新 revision）提交严格按以下顺序，前一步未持久化成功不得进入下一步：

1. **预登记先行（首次出现该 scope/bundle 时；普通窗口追加时核对）**：
   - Writer 先在内存构造/更新 `sessions.json` 候选对象：**追加式**增加新 `scope`（及其 `bundle`、`zones`）到对应 session 的 `scopes` 列表；若该 `scope_id` 已存在，必须三配置（`config_version`/`rules_config_version`/`window_config`）及 `bundle` **逐值相等**，否则停止写入并报配置冲突；**绝不删除、绝不修改任何已登记旧 scope 的内容或历史绑定**；session `zones` 取所有已绑定 scope 区域清单的并集（保持原有项不删）。
   - 序列化校验 `≤ 1 MiB` 后：写入 `sessions.json.tmp-<random>` → `flush/fsync` → `os.replace` 原子替换 `sessions.json` → 尽可能对父目录 `fsync`（平台支持时）。
   - **必须先于任何窗口 `.json` 发布**：否则 W2 扫描会在 `_identity_of` 因“未登记会话/区域/scope”把窗口隔离为 `corrupted`。
2. **不可变窗口文件原子可见**：
   - 在目标最终路径同目录写临时文件 `.tmp-<random>`，完整写入规范 UTF-8 JSON 字节（`json.dumps` 固定紧凑格式）→ `fsync` 临时文件 → 关闭 → 原子改名到最终路径。
   - 最终文件名含 `revision`，新 revision 对应新路径；**禁止以不同内容覆盖同名最终 `.json` 文件**。若最终路径已存在（如崩溃恢复重试）：有界读取并对账 `canonical_hash`，完全相同则视为已落盘、进入第 3 步补账本；不同则判同 revision 冲突（第 4.7 节），绝不覆盖。
3. **账本提交记录最后落盘**：
   - 向 `commit-ledger.jsonl` 追加一行 `op="commit", commit_state="committed"` 记录（含 `seq` 递增）→ `flush() + os.fsync()`。
   - **唯一提交点 = 账本 `commit` 记录 `fsync` 完成**。P1 Web `repository.reload` 只把“在账本中存在有效 `committed` 记录、且磁盘文件存在且 `canonical_hash(payload)` 与账本 `content_hash` 一致”的窗口纳入可发布索引；无账本记录但已落盘的 `.json` 一律是**未提交孤儿文件**，不进入当前结果。

> 该顺序同时保证：① Web 在任一瞬间重扫目录都看不到半写 `.json`；② 窗口文件虽已原子改名但账本未提交时，即使 Web 立即 `reload` 也不会把未提交文件当作当前结果（解决单靠文件扫描在崩溃窗口期的竞态）；③ `sessions.json` 不会引用未登记的 scope/zone；④ 账本记录指向的文件必然已经完整可见（不会在账本提交后才发现文件尚未改名）。

### 4.7 幂等、冲突、高修订恢复与低修订禁回退规则

Writer 重放账本后为每个 `key = (session_id, zone_id, scope_id, index)` 维护：
- `max_committed_rev` 与对应的 `committed_hash`（若有多个 `commit` 取最大 `revision`；同 revision 只允许一条 `committed` 账本记录）；
- `conflict_latch_rev`：曾经写入 `conflict_latch` 的最高 `revision`（冲突闩锁）；综合保护水位 `guard_rev = max(max_committed_rev 或 0, conflict_latch_rev 或 0)`。

| 到达请求 | Writer 判定与动作（均在同一单 Writer 锁内） |
| --- | --- |
| 载荷属于不可写类（`stale_rejected`/`illegal_config`/未登记 zone/静态摘要与包不符/`status` 非法） | 拒绝（抛 `WriterRejectError` 或返回结构化拒绝结果）；不写窗口文件、不写 commit 账本、不推进水位、不解除既有冲突 |
| 文件数量/大小/manifest/账本容量达到上限 | 拒绝新建（抛 `WriterCapacityError`）；到限停写，不自动清理 |
| `rev < guard_rev` | **低 revision 拒绝**：拒写并返回明确 `low_revision_rejected` 结果；已有更高 revision 文件与账本不受影响，绝不回退 |
| `rev == guard_rev` | • 若 `rev` 无冲突闩锁且账本已有 `committed(rev, H0)`：请求内容哈希 `H == H0` → **幂等成功 no-op**（不重写文件、不重复追加 commit 行，返回原提交信息）；`H != H0` → **同 revision 不同内容冲突**：不写覆盖文件，追加 `conflict_latch(rev, null)` 并 `fsync`，该 key 进入冲突状态。<br>• 若 `rev` 已有冲突闩锁（即使本次内容与原内容相同）→ **保持冲突闩锁，不自动解除**（与 W2 `prev_hash is None` 闩锁语义一致），仅更高 `rev > guard_rev` 的合法提交可推进 |
| 磁盘上发现同 `(key, rev)` 存在另一文件内容不同（如同 rev 被改名放入两份 `.json` 或改名恢复文件冲突） | Writer 单写纪律下正常不发生（文件名固定 `w{index}.r{revision}.json`）；若外部拷入同 key 异内容文件导致重算哈希与账本不符，按 §4.8 冲突/篡改规则 fail-closed |
| `rev > guard_rev` 且载荷可写、全部校验通过 | 按 §4.6 写新不可变文件并追加 `commit` 记录（`fsync`）；推进 `max_committed_rev`；若此前有较低 revision 冲突闩锁，当前指针前进到更高合法 revision，**旧冲突仅作历史诊断保留在账本中，不阻断更高合法 revision**（对齐 W2 L363–365 语义）；低 revision 旧文件不删不改 |

### 4.8 重启、崩溃、损坏与恢复矩阵（持久水位与 Web 查询行为）

Web `repository` 在 Exchange 模式下每次 `reload` 都从账本重建已提交集合与水位（进程内 `_watermark` 只是缓存，账本才是持久权威），并与当前磁盘文件交叉核验；`reset_watermark()` 这类仅清内存的维护方法**不得清除账本**，在 Exchange 模式下调用它后下一次 `reload` 仍从账本恢复全部已提交水位。

| 场景 | 重启 / reload 判定 | Web 查询与 HTTP 结果（与现有 W2 状态码体系统一） |
| --- | --- | --- |
| **正常重启** | 重放 `commit-ledger.jsonl` 得全部 `committed` 记录与冲突闩锁；对每个 key 取最高已提交 revision 对应记录，核对磁盘文件存在且 `canonical_hash` 一致。低 revision 文件存在但只标 `superseded`，不作当前 | `/result/latest` 返回该作用域最高 `index` 的最新已提交 `revision`（200）；`/result/window` 返回该 `index` 最新已提交 `revision`（200）；低 rev 不复活 |
| **写入与提交之间崩溃**（窗口 `.json` 已原子改名，账本 `commit` 行未写入或未 fsync） | 该 `.json` 在磁盘存在但无匹配 `committed` 账本记录 → **未提交孤儿文件**，永不进入发布索引、永不影响 `latest`/`no_data` 的业务语义。Writer 重启后遇同字节同 key+rev 重试可补写账本完成提交；否则孤儿文件保留在盘并计入容量，health 报告 `uncommitted_orphans` 计数（P1 不自动删） | 未提交孤儿文件完全不可见：若该窗口从未有其他已提交 revision，精确查该 `index` 按“无已提交结果窗口”处理（`/result/window` **404**；`/result/latest` 若作用域完全无已提交窗口则 **200 `no_data`**）；注意这不允许“曾提交过最高 rev 后被删”的场景走 404/no_data（见下一行） |
| **已提交最高 revision 文件缺失或不可解析**（文件被外部删除、变成半写/损坏 JSON，导致无法得到有效已提交最高结果） | 账本仍有最高 `rev` 的 `committed` 记录，但磁盘文件不存在或读取/严格解析失败 → 该 key 进入 `_unavailable`（水位不可用），**绝不复活低 revision，绝不报 `no_data`** | `/result/window` 对该 `index` → **409**（沿用 W2 `_require` L616–620 对 unavailable 的 409）；`/result/latest` 与 `/series` 检测到序列存在 `unavailable` → **409**（沿用 L641–646、L339–344）；health 中 `unavailable_windows > 0` |
| **已提交最高 revision 文件内容与账本 `content_hash` 不符**（同 rev 被替换/篡改/外部拷入异内容） | 账本承诺的 `committed_hash` 与磁盘文件 `canonical_hash(payload)` 不一致 → 判内容冲突/篡改，保持账本记录水位与冲突事实，不允许任何同 rev 文件自动顶替 | 该 key 进入 `_conflicts`：`/result/window` → **500**（沿用 W2 L614–615 冲突 500 与 `{status:"fault", detail, at}` 服务异常包），`/result/latest` → **500**，`/series` → **500** |
| **同 revision 不同内容冲突**（正常请求触发 `conflict_latch` 后） | 账本持久化 `conflict_latch(rev)`，重启后闩锁仍在；同 rev 恢复原字节也不自动解除 | 该窗口及序列 `latest`/`series` 在闩锁未解除且未有更高合法提交时返回 **500**（冲突），不静默任选内容 |
| **合法更高 revision 恢复** | Writer 提交 `rev > guard_rev` 且文件完整、账本 `commit` fsync 成功 → 新 `committed` 记录使 `max_committed_rev = rev`；文件哈希核对通过 | `/result/latest` 与 `/result/window` 恢复 **200**，展示 `revision = rev`；`/series` 新查询看到新 revision（旧快照分页规则见 C06）。冲突闩锁历史保留在账本但不阻断更高 revision |
| **提交索引（账本）缺失或损坏** | Exchange 模式下：`commit-ledger.jsonl` 缺失（而 `sessions.json` 或窗口 `.json` 已存在），或存在以下任一项 → **fail-closed**：<br>• 任一以 `\n` 结束的完整行非合法 UTF-8/JSON/非对象、`ledger_format` 错、`seq` 不连续递增、`commit_state` 与 `op` 不配、哈希或路径格式非法；<br>• 账本引用的 `session/zone/scope` 未在 manifest 登记。<br>**例外（防 torn tail 误判）**：账本最后一行若以非换行符结尾（追加写中途崩溃留下的未 fsync 完整尾片），视为**尚未提交的尾部残片**：Web 只重放到上一个换行符为止，忽略该尾片并在 health 记 `ledger_partial_tail_ignored: true`；Writer 下次追加前先把文件截断到最后一个 `\n` 并 `fsync` 再写新行。<br>**绝不**从现存窗口 `.json` 文件反向重建“可信账本”（文件扫描无法证明历史最高水位与冲突闩锁），**绝不**把账本缺失当作空账本/全目录 `no_data` | • 服务已在运行：`reload` 抛 `ApiError(500, ...)`，沿用 W2 L280–286 保留旧发布视图并置 `last_reload_ok=False`、`last_reload_error`；若重启后首次加载即损坏，`build_server` 的 `repo.reload()` 直接抛错使服务启动失败（不开放未核验数据）；<br>• `/health`（若运行中）返回 `last_reload_ok: false`；结果端点在旧视图不可信/初始化失败时不返回伪造 `no_data`（请求经 5xx/连接失败表达，不冒充 200 `no_data`） |
| **承诺边界（非目标）** | 明确**不承诺**防御“整个数据目录与持久账本一起被回滚到旧快照”的攻击/故障；不引入大型数据库；不开放自动清理；不提供独立历史补算绕过 M6 | 合同中如实标注为已知边界，不作为 P1 验收虚假承诺 |

### 4.9 合法历史修订与旧窗拒绝的区别（及本轮边界）

| 概念 | 判据 | 生产侧与 Writer 行为 |
| --- | --- | --- |
| **当前窗口的合法修订 / 幂等重放** | 对当前正在推进的窗口 `index`，通过同一 `ctx.consume` 产生：`evaluation_state == "idempotent_replay"`（M6 未打断、同窗口同内容幂等）或当前新修订窗口正常 `evaluated`；`m7_disposition` 为 `current_ok` / `current_not_evaluable` | Writer 按 `revision` 规则处理：同一逻辑提交重试必须同 `revision` 同字节幂等；生产侧决定重新发布修订结果时分配严格更高 `revision`（即使 M6 因同窗内容冲突进入 `interrupted` 而当前候选值 null，只要属于当前窗口非 stale 的 `current_not_evaluable` 修订，也以更高 `revision` 写入新的保守状态，防止 Web 继续展示旧 `ok` 分值冒充当前） |
| **旧窗 / 水位内迟到拒绝** | `m7_disposition == "stale_rejected"`（M6 因 `out_of_order_window`、`within_break_watermark`、`stale_window_replay`、`watermark_collision` 拒绝，游标数值谓词复核成立）；集成身份错配已抛 `ExplainError` | Writer 禁止写文件/覆盖/补计数。典型实测：先消费 idx 1,2,3 后重放 idx 2 返回 `status=not_evaluable` 但 `evaluation_state=rejected`、`m7_disposition=stale_rejected`，即使调用方给它更大的 `revision=99` 也拒写 |
| **独立历史补算** | 事后离线重跑旧视频段、跳过当前 `ExplainContext` 串行水位去生成历史窗口文件并回填目录 | **本轮明确不授权**；P1 Writer 也不提供“绕过 `consume` 导入补算 JSON”的公开写接口 |

---

## 5. C03 静态配置身份、`window_config` 与 `report_event`

### 5.1 `window_config` 五字段裁定与 `fps` 来源

- **M7 内部四字段保持不变**：`m7.window_config` 及 `m7.config_identity.static_identity.window_config` 继续为 `{window_frames, step_frames, min_samples, coverage_min}`（`cr.normalize_window_config` 输出），不修改 M7 内部 4 字段契约。
- **交换包络 `window_config` 明确为五字段**（与 `identity.WINDOW_CONFIG_FIELDS` 完全一致）：

```json
{"window_frames": 10, "step_frames": 10, "min_samples": 3, "coverage_min": 0.8, "fps": 10.0}
```

  上例数值仅为本轮合成测试实测值（`01_B_ok` 的 `window_frames=10, step_frames=10, min_samples=3, coverage_min=0.8, fps=10.0`），**不作为冻结默认参数**。
- **`fps` 唯一可信来源**：M7 顶层 `fps`（`csi_explain.py` L992 已校验为 `>0` 有限数）与 `joint.meta.fps` 同源（L419–423 已核验 `ident.fps == meta.fps`）。Writer 取 `m7.fps` 转 `float` 写入五字段 `window_config.fps`。
  - **禁止默认填值**（不得缺省补 30/10 等）、**禁止用 `start_ts/end_ts` 时间戳反推 `fps`**；`fps` 非正有限或缺失一律拒写。
  - **顶层 `fps` 与交换 `window_config.fps` 必须严格相等**（均规范化为 `float` 后比较），`window_length` 与 `window_config.window_frames` 相等、`step_frames` 与 `window_config.step_frames` 相等；四键 `window_frames/step_frames/min_samples/coverage_min` 与 `m7.window_config` 对应键相等。
- **同 scope 内 `window_config` 恒定**：`window_config` 是 `compute_scope_id` 三元组输入之一，`sessions.json` scope 条目保存规范化后的五字段对象，Writer 与 Web 均重算 `compute_scope_id` 并比对；任何 `W/S/fps/min_samples/coverage_min` 变化产生不同 `scope_id`（不同配置身份），不得在同一 scope 下混写不同 `window_config`。

### 5.2 C03 稳定有效门控参数（消除早退身份漂移）

**当前缺陷源码定位**：`_static_identity` 在 `csi_explain.py` L266 读取 `ameta_eff = (out.get("adapter_meta") or {}).get("gating_params")` 作为 `gating_params.effective`。adapter 未执行的 M2 早退出口 `adapter_meta` 为 `None`（`05_C7_early_fault` 实测 `static_identity.gating_params.effective = null`），导致同一静态门控输入在不同出口产生不同摘要；同时 `adapter_meta.gating_params`（`csi_window_adapter.py` L422–428）只含 5 个键，缺 `candidate_test_labeled`，而 `gating_params.declared` 是未规范化合并的原始输入（`None` 与 `{}` 语义相同但哈希不同）。

**P1 最小修复方案（不修改 M1–M6 任何算法计算，只统一身份取数）**：

在 `_static_identity` 与 `config_identity.gating_params.effective` 中，统一用**与 `integrate_window` 完全相同的生效参数合并公式**（`csi_window_integration.py` L859–864）加 `cr.validate_params`：

```python
wc4 = cr.normalize_window_config(out["window_config"])   # 四键规范化（或 context 预登记时同一 wc4）
gp = {"coverage_min": wc4["coverage_min"], "min_samples": wc4["min_samples"]}
gp.update({k: v for k, v in (gating_params or {}).items() if k not in gp})
effective_gating = cr.validate_params(gp)   # 6 键：coverage_min, min_samples, min_valid_domains,
                                            # mech2_candidate_lines, high_density_threshold, candidate_test_labeled
```

- 注意 `integrate_window` L860–863 的优先级：共享 `window_config` 的 `coverage_min` 和 `min_samples` **强制覆盖** `gating_params` 里的同名项，其他键从 `gating_params` 并入。上面的公式逐行复刻该优先级，因此算出的 `effective_gating` 就是 M4 实际 `evaluate_gating` 使用的参数全集（M4 内部亦经 `validate_params`）。
- **身份摘要只用规范化 `effective`**：`static_identity["gating_params"]` 改为只含 `{"effective": effective_gating}`（`candidate_test_labeled` 已在 `effective` 内）；原始 `declared` 保留在非哈希的便捷视图 `config_identity.gating_params.declared` 供审计对照，**不让原始未规范化 `declared` 的 `None` vs `{}` 差异制造伪配置漂移**。M4 数值计算路径不变（`integrate_window` 仍按原逻辑合并并调用 M4）。
- **实测验证（本轮离线对真实 `consume` 结果应用该公式，不改源码）**：
  - `05_C7_early_fault` 现有 `effective` 为 `null`；用上述公式对 C7 输入算出的 `effective` 为：
    `{"candidate_test_labeled": true, "coverage_min": 0.8, "high_density_threshold": 0.05, "mech2_candidate_lines": {}, "min_samples": 3, "min_valid_domains": 4}`；
  - 用相同 `gating_params` 在正常 adapter 执行的窗口 `consume` 上算出的上述公式结果与 C7 **完全相等**，`canonical_hash` 均为 `57d5efb2a3f7bd3ca5451930f350de6fcaba030186c4951f631d57d907ff1b51`。这证明早退与正常路径的静态有效门控身份可稳定一致。

### 5.3 完整静态身份组成、动态排除与 `zone_cfgs` 按区隔离

P1 修正后进入 `static_identity` 并参与 `static_identity_digest` 的字段（保持 M7 现有十组结构，仅按 §5.2 修正第 5 项）：

| 身份组 | `static_identity` 键 | 来源（早退出口同样可得，不依赖动态 adapter 结果） |
| --- | --- | --- |
| 会话与区域 | `session_id`、`zone` | `joint.meta.session_id` 与实际请求 `zone`（且与 `identity_echo` 核验一致） |
| ROI 与标定内容 | `roi_version`、`calibration{version, sha256}` | `joint.meta.roi_version`（区域文件内容指纹）、`joint.meta.calibration` 的 `version` 与内容 `sha256`（早退回退 `quality` 也来自同一 meta/dynamic，不取动态缺失值） |
| 参考配置 | `reference_config{config_version, digest}` | `out.reference_config`（早退出口 L906–908 同样生成 `reference_config_digest`）；同版本不同内容隔离 |
| 共享窗口配置 | `window_config`（内部 4 键） | `cr.normalize_window_config` 后的 `out.window_config`；其 5 字段版本（含 `fps`）另由配置包与交换顶层 `window_config` 绑定，补全 `fps` 身份维度 |
| 实际 M4 生效门控参数 | `gating_params.effective`（含 `candidate_test_labeled`） | §5.2 `validate_params` 稳定公式（替换 adapter_meta 来源）；`declared` 不进摘要 |
| M5 静态下限与门槛 | `mech2_floors`、`expected_min_valid_domains` | Context 构造时显式配置的静态 floors 快照（含未触发线）与预期门槛；**排除每窗 `triggers`、`applied_floor`、`constraint_applied`** |
| M6 实际等级参数 | `level_config{config_version, caution_min, high_min, confirm_windows}` | `m6.validate_level_config(level_config)` 规范化后的四项 |
| D6 实际方向与准入证据 | `d6_direction_digest`、`d6_admission` | `wi.direction_config_digest(joint, zone)`（向量+版本内容摘要）与 `_normalize_d6_admission(domain_context)`（`present` 存在/缺失分列，绑 session/zone/roi/direction_version/direction_digest、mode 三项与实际 `evidence`） |
| 可信区域静态配置 | `zone_cfgs{digest, snapshot}` | `joint` 可信印记 `zone_cfgs_digest` 与 `zone_cfgs_snapshot`；**P1 交换生产强制每次 `consume` 传 `zone_cfgs = {zone: zone_cfg}`（只含本区域）**，保证 `snapshot` 只含 `{zone: cfg}` |
| D7 候选开关 | `allow_d7_candidate` | Context 严格布尔开关（不含每窗动态 `d7_online` 统计值或 `d7_note`；`config_identity.d7_candidate.stats_config_version` 仅作非哈希审计视图，早退时 null 不影响静态摘要） |
| 规则与模块版本 | `rules_config_version`、`module_versions{explain, integration, aggregation, level}` | `cr.RULES_CONFIG_VERSION` 与各静态模块版本常量 |

**`zone_cfgs` 按区隔离的实测依据与必要性**：`csi_window_integration.py` L305–307 将调用方传入的**整个 `zone_cfgs` 字典**放进 `zone_cfgs_snapshot` 并计算 `zone_cfgs_digest`。若给区域 A 的 `consume` 传入全多区字典 `{A: cfgA, B: cfgB}`，则区域 B 的配置变化会同时改变 A 的 `zone_cfgs_digest` 和 A 的 `static_identity_digest`（违背“单一区域配置变化只产生该区域的隔离变化”之外的不可控耦合——虽然按 C04 配置包设计，任一区域变化本就会产生新配置包与新 scope，但若 A 的单区身份 digest 因 B 改动而变，会破坏“区域摘要只代表该区域真实静态身份”的核验语义）。因此合同规定：**传给单区域 `ExplainContext.consume` 的 `zone_cfgs` 恒为 `{zone: 本区zone_cfg}`**，并在 Writer/预登记校验 `sid.zone_cfgs.snapshot` 的键集合恰为 `{zone}`。

**明确排除的动态内容**（早退/中断/恢复不改变身份）：`window_id`（`index`/帧区间/`last_valid_*`）、`generated_at`、每窗 `M5 triggers/applied_floor`、`M6 confirmation` 计数、`last_known_level`、`d6_note`、`adapter_meta.window`、动态 `d7_online` 统计、`scores` 每窗结果、`debug_evidence`。

**静态身份稳定性验证要求（P1 测试必含）**：对同一真实配置证明“正常 `ok` → 合法当前早退/当前 `fault`（含 adapter 执行与 adapter 未执行但属合法早退的边界）→ 恢复”的规范化 `static_identity_digest` 相等（或按 §5.2 在无 `adapter_meta` 出口使用同一 `effective` 公式后相等）；真实配置变化（`references` 同版本异内容、`main_directions` 向量变化、D6 `admission` 证据内容变化/有无切换、`zone_cfgs` 同版本异内容、`gating_params` 生效值变化、`level_config` 变化）必须在消费前由 `static_config_changed` 拒绝或生成不同预登记 bundle（新 scope）。非法配置（`config_invalid` / 未配置区域）**不得**借上述摘要获得合法 scope 的准入资格。

### 5.4 `report_event` 拒绝反馈与状态消费语义

**源码与实测**：
- `csi_explain.py` L1360–1364 当前实现为 `self._tracker.report_event(event_type, observed_at_s, note=note)`，**缺少 `return`**，导致无论事件被接受还是被拒绝，调用方收到的都是 `None`（本轮实测接受事件与过期事件返回值均为 `null`）。
- 底层 `m6.LevelTracker.report_event`（`csi_level.py` L890–913）真实返回结构化 dict：
  - 事件类型非法（不在 `_EVENT_TYPES`）或 `observed_at_s` 非有限数/负数：抛 `ValueError`；
  - `observed_at_s < self._last_window_end_s`：**拒绝倒写**，返回 `evaluation_state="rejected"`、`rejection_reasons=["stale_event: ..."]`、`tracker_state_unchanged=True`，`candidate_csi/level_candidate/confirmed_level_candidate` 全 null，跟踪器计数与时间游标不变（实测对已消费窗口末 1.9s 之后的 `101.0s` 有效事件打断后，再发 `0.5s` 事件：`counter` 保持 0、`_last_window_end_s` 保持 `101.0`）；
  - 接受事件：`evaluation_state="interrupted"`，清零确认计数（`_counter=0`）、打断当前确认状态，返回 `rejection_reasons=["interrupted: event:..."]`，当前分值/等级为 null，保留时间水位与已消费窗口身份（不复活已消费窗口计数）。

**P1 最小修正与消费纪律**：
1. `ExplainContext.report_event` 改为 `return self._tracker.report_event(event_type, observed_at_s, note=note)`（一行返回透传，不改动 M6 内部状态逻辑）；调用方检查返回 dict 的 `evaluation_state`（`"interrupted"` = 已接受打断，`"rejected"` = 已拒绝未生效）获取明确反馈，不再凭 `None` 猜测。
2. `report_event` 是跟踪器显式打断事件入口，**不是窗口评估**，不产生 M7 窗口结果 JSON；Writer **禁止**将 `report_event` 返回值写入窗口结果文件，也不为其生成窗口 `revision`。打断后的下一窗口仍须经 `ExplainContext.consume` 单次串行消费，M6 按打断后的水位与计数规则重新累计（`l05`/间断恢复语义保持）。

---

## 6. C04 配置包、`config_version`、`scope_id` 与注册纪律

### 6.1 为什么不能直接用单区 `static_identity_digest` 当多区 `config_version`

`csi_explain.py` L268–271 的 `static_identity` 包含 `session_id` 和 `zone`，因此 `static_identity_digest` 是**单区域**静态身份摘要：两个区域内容完全不同。同时 M7 原生输出**没有**顶层 `config_version` 和 `scope_id`（`csi_explain.py` L1160–1296 实测组装键列表确认，只有 `config_identity` 内的 `reference_config.config_version` 等局部配置标签）。若把某个区的 `static_identity_digest` 直接当成多区共用 `config_version`，另一个区（或同区另一套配置）就会被错误归并或错误隔离。故正式采用总控裁定的**配置包（config bundle）+ 顶层 `config_version`** 方案。

### 6.2 预登记流程：在首个结果文件之前、独立于首窗取得

配置包与所有区域静态身份摘要**在任何窗口结果文件落盘之前**由生产侧预登记阶段生成，**禁止**从首个结果文件反向推导未经验证的全局配置：

1. **可信会话元信息预构造**：生产侧对每个会话先以注册的真实静态输入调用 `wi.trusted_consume(model_dir, ..., zone_cfgs=registered_zone_cfgs, ...)` 取得带可信印记的 `joint` / `loaded`（这是会话级输入构造，不产生、不提交任何窗口 M7 结果）。校验 `joint.meta.csi_applicability` 中**每个拟登记区域**都不存在 `region_config_missing is True`、无 `config_invalid`；否则该区域配置非法，拒绝把它登记进合法 bundle（不能登记后再靠首窗 fault 洗白）。
2. **按区构造与正式消费完全相同的 `static_identity`**：
   - P1 在 `csi_explain.py` 内提供一个纯预演函数 `preview_static_identity(*, joint, zone, references, gating_params, mech2_floors, expected_min_valid_domains, level_config, allow_d7_candidate, domain_context, window_config_4)`（内部直接复用 `_static_identity` 与 §5.2 `validate_params` 有效门控公式，不重跑 adapter、M5、M6，也不需要窗口 `adapter_meta`）。
   - 对 `domain_context` 按区域分别给出该区域的 D6 上下文（无该区域准入证据则显式 `None` → `present:false`，与后续 `consume` 调用传入值保持一致）。
   - 对每个登记 `zone` 以 `zone_cfgs_snapshot = {zone: zone_cfg}` 计算 `sid_zone`，得 `digest_zone = canonical_hash(sid_zone)`（与 M7 `static_identity_digest` 同一规范序列化）。
   - **一致性闭环**：后续 `consume` 内部 `_static_identity` 使用同一函数同一参数来源；Writer 每次消费后核验 `m7.config_identity.static_identity_digest == bundle.zone_static_digests[zone]`。若不等，说明调用参数偏离预登记（或预演函数与运行函数实现不一致），**拒绝写入**并在 P1 测试中保证两者同源逐字节相等。
3. **预登记写入 `sessions.json` 与空账本初始化**：按 §4.6 顺序第 1 步原子写入 manifest（含完整 `bundle` 对象）并确保 `commit-ledger.jsonl` 存在后，才开始窗口消费与写入。因此未产生任何窗口的已登记区域，其区域摘要与 bundle 身份也已经固定可查。

### 6.3 配置包规范对象、`config_version` 与 `scope_id`

**配置包规范 JSON 对象（纯 JSON 值、字段集合固定）**：

```json
{
  "bundle_format": "m8w3-config-bundle/1",
  "session_id": "<会话 session_id>",
  "rules_config_version": "<非空 rules_config_version，当前 csi-rules-v3.1>",
  "window_config": {
    "window_frames": 10,
    "step_frames": 10,
    "min_samples": 3,
    "coverage_min": 0.8,
    "fps": 10.0
  },
  "zone_static_digests": {
    "<zone_id_1>": "<该区域 static_identity 的 64 位 hex 摘要>",
    "<zone_id_2>": "<另一区域摘要，包含尚无窗口的区域>"
  }
}
```

（上例 `window_config` 数值仅为格式示例，实际取自会话预登记的真实规范化参数。）

**规范化与哈希（唯一实现，见 §2.2）**：
1. `bundle_canonical`：五键 `window_config` 先经 `canonical_window_config` 规范化；`zone_static_digests` 的键集合**必须等于该 scope 登记的区域集合**（非空，每个值都是 64 位小写 hex），序列化用 `json.dumps(..., sort_keys=True, ensure_ascii=False, separators=(",",":"))` —— 因此字典键书写顺序不影响摘要。
2. `bundle_digest = canonical_hash(bundle)`（64 位小写 hex SHA-256，Web 与 Writer 调用同一个 `validate.canonical_hash`）。
3. **顶层 `config_version`**：`"cfgpkg-" + bundle_digest`（共 71 字符的非空字符串，含完整配置包内容身份，不用截断哈希做 `config_version`）。
4. **`scope_id`**：仍由 Web 现有规范函数生成——`compute_scope_id(config_version, rules_config_version, window_config)`（输出 `"sc-" + 16 hex` 共 19 字符，满足查询参数 `[A-Za-z0-9_.\-]{1,64}` 限制）。Writer 离线调用同一函数填入交换记录与 manifest；Web `_load_manifest` 和 `_identity_of` 独立重算比对。

**`sessions.json` 中的 manifest 扩展（向后兼容 W2 `_load_manifest`）**：

在 session 的 `scopes` 数组条目中，除 W2 已有四键外，追加 `bundle` 对象：

```json
{
  "scope_id": "sc-101a1027ed499cfa",
  "config_version": "cfgpkg-<64hex>",
  "rules_config_version": "csi-rules-v3.1",
  "window_config": {"window_frames": 10, "step_frames": 10, "min_samples": 3, "coverage_min": 0.8, "fps": 10.0},
  "zones": ["A", "B"],
  "bundle": {
    "bundle_format": "m8w3-config-bundle/1",
    "session_id": "<同外层 session_id>",
    "rules_config_version": "csi-rules-v3.1",
    "window_config": {"window_frames": 10, "step_frames": 10, "min_samples": 3, "coverage_min": 0.8, "fps": 10.0},
    "zone_static_digests": {"A": "<64hex>", "B": "<64hex>"}
  }
}
```

> 实际 JSON 中 `bundle.window_config` 必须与外层 `window_config` 是**完全相同的规范化五键对象**（上例数值仅为格式示例），且外层与内层 `rules_config_version` 也完全一致；正式实现严格按 JSON Schema 生成，不保留任何占位字符串。

规则：
- `scope.zones` **必须显式列出该 bundle 登记的全部区域**（即 `sorted(bundle.zone_static_digests.keys())`），**包括尚未产生任何窗口的区域**，且必须是 session 级 `zones` 的子集（`repository.py` L211 已有子集校验）。**禁止**把 `scope.zones` 收窄成“目前已有结果文件的区域”，否则未产窗的已登记区域会被 `/zones` 隐藏并在 `_identity_of` 被拒。
- session 级 `zones` 为会话全部登记区域的并集（保留 W2 行为）；`scope.zones` 精确等于 `bundle.zone_static_digests` 的键集合，使该 scope 下只能出现其登记区域的结果文件。
- 跨 session 若复用同一 `scope_id`：`bundle` 内含 `session_id` 会使 `bundle_digest`/`config_version` 不同，从而 `scope_id` 自然不同——即**配置包天然按会话绑定，不跨会话共享 scope**，杜绝跨会话借用配置身份（比仅靠 W2 逐值比较更严格，且不破坏 W2 同 scope 内容一致检查）。
- manifest 尺寸计入 §4.3 的 `1 MiB` 硬上限：Writer 预登记每次原子替换前实测序列化字节数。

### 6.4 Web 端独立登记核验（不信任首错载荷建基线）

Web `repository.py` 在 Exchange 模式下对每个 scope 登记和每个窗口文件执行以下核验（全部基于 `sessions.json` 中独立的 manifest 登记，而非从首个窗口建立基线）：

1. `bundle.bundle_format == "m8w3-config-bundle/1"`，`bundle.session_id == 该 manifest session_id`，`bundle.rules_config_version == scope.rules_config_version`，`bundle.window_config` 经 `canonical_window_config` 后等于 `scope.window_config`（逐值相等）。
2. `scope.zones` 为 `bundle.zone_static_digests` 键集合的非重复排列（集合相等、长度相等），且是 session `zones` 的子集。
3. `config_version == "cfgpkg-" + canonical_hash(bundle)`；`scope_id == compute_scope_id(config_version, rules_config_version, window_config)`；不同内容不得复用同一 `config_version`/`scope_id`。
4. 对任一窗口结果文件（在账本已提交的前提下）：
   - 顶层 `session_id`、`zone_id` 在 manifest 登记，`zone_id ∈ scope.zones` 且在 `bundle.zone_static_digests` 中；`scope_id` 等于载荷 `scope_id` 参数与重算结果；
   - 顶层 `config_version`、`rules_config_version`、`window_config` 与 manifest scope 三元组完全一致；
   - `m7.config_identity.static_identity_digest == bundle.zone_static_digests[zone_id]`，且 `canonical_hash(m7.config_identity.static_identity)` 等于该摘要（共享规范化哈希，**不重新推断算法配置语义**）；
   - 顶层 `window_config` 等于 manifest 五字段 `window_config`，顶层 `fps` 等于 `window_config.fps`；
   - 平面映射字段与 `m7` 内嵌证据的对应关系通过语义校验（§7）；上述任一项失败 → 该文件按隔离/损坏处理，**绝不**以首个到达的错误文件建立可信基线，也不改写 manifest。

### 6.5 七个重点语义场景验证

| 场景 | 本合同下的确定行为（源码可行性说明） |
| --- | --- |
| **多区域同一 scope 查询** | 会话内多个区域若共享同一 `bundle`（`zone_static_digests` 含全部登记区域），则它们共享同一 `config_version` 与 `scope_id`。前端/查询方对每个区域分别调用 `GET /result/latest?session_id=S&zone_id=<z>&scope=<同一scope>` 或 `/zones?session_id=S&scope=<scope>`（v0.3 第 18 项不新增聚合端点）。W2 `_identity_of` 以 `(session_id, zone_id, scope, index)` 为键（`repository.py` L55–59），同 scope 不同 zone 互不覆盖（源码直接支持） |
| **未产生窗口的已登记区域** | 该区域在 `bundle.zone_static_digests` 与 `scope.zones` 中，因此 `/zones` 返回它；对它调用 `/result/latest` 时，因该 `(session, zone, scope)` 无任何已提交窗口且序列无冲突/不可用，返回 **HTTP 200 `status:"no_data"`**（`app.py` L198–206），**不伪造窗口文件** |
| **同版本不同配置内容** | 人工标签版本（如 `reference_config.config_version` 或 `level_config.config_version`）保持 `"v1"` 但内容改变：内容改变已进入 `static_identity`（`reference_config.digest`、`level_config` 数值、`zone_cfgs.snapshot` 内容等），所以 `digest_zone` 变 → `bundle_digest` 变 → `config_version` 变 → `scope_id` 变。即使有人手改标签字符串，`bundle` 内容哈希也会改变，绝不会把不同内容归到同一 `config_version` |
| **单一区域配置变化** | 区域 B 的真实静态 `zone_cfg`（或仅 B 的 D6 准入证据）改变：因 §5.3 规定 `consume` 只传 `{zone: zone_cfg}`，预登记重算后只有 B 的 `digest_B` 改变（A 的 `digest_A` 不变）；但 `bundle.zone_static_digests` 映射改变 → 整体 `bundle_digest`/`config_version` 改变 → **产生新配置包与新 `scope_id`**。新 scope 的 A 区域从新序列/新确认上下文重新开始（符合“禁止跨配置继承确认计数”） |
| **旧 scope 历史数据隔离** | 旧 scope 在 `sessions.json` 中永不删除、永不改内容；旧 scope 的窗口文件路径含旧 `scope_id`、账本 `scope_id` 与查询 `scope` 三元隔离。查询旧 `scope` 只读旧 scope 历史数据；新配置写入新 `scope`，两套数据从不混查。前端切换 `scope` 时走 C08 代次与守卫清理旧数据 |
| **注册身份独立于首个结果文件取得** | §6.2 预登记在首个窗口结果前由 `trusted_consume` 元信息 + 纯静态函数 `preview_static_identity` 生成 bundle 并落盘 manifest；首窗结果只负责与预登记摘要比对，**不是**身份的生成来源 |
| **不能从首窗倒推未验证全局配置** | manifest 中 `bundle` 是唯一登记依据；若只存在一个区的首个窗口文件，而另一个已登记区域尚无窗口，Web 也只信 manifest `zone_static_digests` 中两区摘要，不会拿首窗摘要冒充未验证区的摘要，也不会用首窗文件反推出全量 zone 清单 |

**“更简单替代方案”评估**：理论上也存在把 `config_version` 设为所有区摘要拼接串的替代写法，但那等价于换一种 `bundle_digest` 编码且失去结构化自描述，Web 仍需从 manifest 拿映射表核验单区摘要。因此采用上述带规范字段名的最小 `bundle` JSON 对象 + 唯一 `canonical_hash` + 现有 `compute_scope_id`，已足够简单且完全保持全部语义，源码可行性已逐项核对 `repository.py` 行号。

---

## 7. C05 完整字段映射矩阵

### 7.1 阅读约定与交换包络总结构

- 下表“实际 M7 路径”相对于 **`ExplainContext.consume` 返回对象根**（记作 `m7` 对象；其中 `metrics` 是固定长度 7 的数组，用 `metrics[dim=D1]` 表示 `dim=="D1"` 的元素；“当前是否生产”指当前已合并 M7 是否真实产出该值，非旧 v0.3 草案文字）。
- **交换路径**是写入磁盘并被 Web 透传的 `csi-candidate-exchange/0.1` 包络路径。包络在顶层给出平面字段供 W2 现有机制直接消费，同时把完整 M7 原文放在顶层 **`m7`** 键下（`m7` 内部不再向顶层重复复制 `config_identity` 全块——静态身份统一从 **`m7.config_identity`** 读取，满足“不生成重复配置载荷”）。
- Web `repository` 在入库时做**平面视图与 `m7` 事实源一致性校验**：凡由 `m7` 直接复制或按确定规则映射的顶层字段，必须与 `m7` 中对应内容一致；任何手工修改平面视图而 `m7` 未同步的文件视为篡改/映射不一致拒收。
- 唯一映射函数：拟新增 `code/scripts/csi_exchange.py` 中的 `build_exchange_record(m7_result, bundle, scope_id, rules_version)`（黄生产侧）；Web 不再做 M7→Web 转换，只在 `httpMapping.ts` 把交换包络搬到 UI 类型。

### 7.2 身份、时间、版本与状态字段矩阵

| 实际 M7 路径 | 类型 | 单位 | 空值语义 | 交换路径 | Web 消费路径（API → 前端/ViewModel） | 校验责任 | 当前是否生产 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `schema_version` | string | — | 非空，当前 `csi-result-candidate/0.2`（P1 `0.3`） | `m7.schema_version`（顶层交换版号另列） | 顶层 `schema_version` 由 `httpMapping` 按版本分流；`m7.schema_version` 供详情审计 | 黄：Schema const；Web：核 `m7.schema_version` 在允许集 | 生产（const） |
| —（包络新增） | string | — | 非空枚举，不可为 null | `schema_version = "csi-candidate-exchange/0.1"` | `httpMapping` 分支判据；非该值走旧 v0.3 逻辑 | 黄：映射写入；Web：`repository` 白名单版本识别 | 新增（交换版本） |
| `contract_version` | string | — | 非空（M7 为 `csi-candidate-contract-0.2`） | `m7.contract_version`；顶层 `contract_version = "1.2"`（轨迹契约声明） | 顶层 `contract_version` 不参与 scope 哈希；仅留痕 | 黄写入非空；Web 不误用于 scope | 生产 |
| `explain_module_version` / `integration_version` / `aggregation_rule_version` / `level_rule_module_version` | string | — | `integration/aggregation` 允许 null（正常非空） | `m7.*`（原样）；`config_identity` 内版本亦保留在 `m7` | 详情页“版本与证据”面板只读展示（`m7` 路径） | 黄透传；Web 展示层类型收窄 | 生产 |
| `data_origin` | string const `"synthetic"` | — | 非 null | `data_origin`（及 `m7.data_origin`） | `GET /result/*` 原载荷 → `httpMapping.mapTripleDim` → `origin`（显示“合成数据”） | 黄固定 `synthetic`；Web `check_input_boundary`/`mapTripleDim` 拒绝非 synthetic | 生产（当前只允许 synthetic） |
| `run_mode` | string const `"replay"` | — | 非 null | `run_mode` | `mapTripleDim` → `runMode`（显示“回放”） | 同上；`live` 拒收 | 生产 |
| `purpose` | string const `"candidate"` | — | 非 null | `purpose` | `mapTripleDim` → `purpose`（显示“候选用途”） | 同上 | 生产 |
| `formal_scoring_permitted` | boolean const `false` | — | 不可 null，必须显式存在 | `formal_scoring_permitted` | `assertFormalDiscipline` 核验 → `formalScoringPermitted` | 黄恒 false；Web 服务端与前端双核验 | 生产（恒 false） |
| `candidate_only` | boolean const `true` | — | 不可 null | `candidate_only` | 候选标注 badge；正式评分标签依据 formal 字段独立判定 | 黄恒 true；Web Schema/语义核验 | 生产 |
| `csi` | null | — | **恒 null**，必须显式键 | `csi`（及 `m7.csi`） | `GET /result/*` → `mapWindow`/`assertFormalSnapshot` → `csi`（null） | 双方强校验非 null 即拒 | 生产（恒 null） |
| `level` | null | — | **恒 null**，必须显式键 | `level`（及 `m7.level`） | 同上 → `level`（null） | 双方强校验 | 生产（恒 null） |
| `csi_null_reason` | string | — | 非空（`formal_scoring_pending_signoff`） | `csi_null_reason` | 正式 CSI/等级占位提示原因（UI 展示） | 黄非空字符串；Web 可选展示 | 生产 |
| `session_id` | string | — | 非空，禁 null | `session_id` | 查询参数 `session_id` ↔ 响应回显 / `mapWindow(sessionId)`；错误回显前端拒批 | 黄：与 meta 一致；Web：`session_known`、正则及回显对账 | 生产 |
| `zone_id` | string | — | 非空，禁 null | `zone_id` | 查询参数 `zone_id` ↔ 响应回显 → `zoneId`；多区逐区请求 | 黄：与 identity/meta 一致且在 bundle；Web：`zone_known`、`scope.zones` 子集 | 生产 |
| `window_id.index` | integer（严格 int，非 bool） | 窗口序号 | `0 ≤ index ≤ 1,000,000`，不可 null | `window_id.index` | `/result/window?index=` 精确定位；`/series` 排序与 `mapPoint.windowId` | 黄：`fs == index*S`；Web：`check_window_bounds`、strict_int | 生产 |
| `window_id.revision` | integer（严格 int） | 修订号 | `1 ≤ revision ≤ 1,000,000`，不可 null、不自动补 1 | `window_id.revision` | `httpProvider` `windowRevWatermark` 比较；series 点 `revision` | 黄：调用侧提供、账本判单调；Web：严格整数 + 共享水位对账 | 生产（值由 `consume` 入参提供） |
| `window_id.frame_start` / `frame_end` | integer | 帧号 | 不可 null；闭区间 `[fs, fe]`，`fs ≤ fe` | `window_id.frame_start` / `frame_end` | 窗口区间展示与边界核对 | 黄/ Web：`fs == index*S`、`fe == fs+W-1`（W2 L150–153） | 生产 |
| `window_id.start_ts` / `end_ts` | number（float） | 视频相对秒 | 不可 null，有限数 | `window_id.start_ts` / `end_ts` | `mapWindow` → `windowStart`/`windowEnd`（`fmtRelTs` 格式化显示，直渲不重采样） | 黄：`fs/fps`；Web：`abs(v - frame/fps) ≤ 1e-4` | 生产 |
| `window_id.last_valid_frame` / `last_valid_ts` | int / number 或 null | 帧号 / 视频相对秒 | 本窗闭区间无有效观测时**两者同时 null**（禁回取前窗、禁补窗口末帧）；成对非 null | `window_id.last_valid_frame` / `last_valid_ts` | `mapWindow` → `lastObservedAt`（末次观测时间展示） | 黄：从 `loaded.frame_status` 窗内取最大 valid；Web：成对检查与区间/`lvf/fps` 容差 ≤1e-4 | 生产 |
| `time_basis` | string | — | `"video_relative"` | `time_basis` | 前端时间轴标注（视频时间，不与 Unix 混算） | `check_input_boundary` 严格相等 | 生产 |
| `generated_at` | number | Unix 秒 | 有限数，`0 < gen ≤ 4,102,444,800`（W2 范围） | `generated_at` | `fmtGeneratedAt` → ISO 字符串；`freshnessOf`（replay 恒 historical） | 黄：消费入参固定、重试不变；Web：`check_input_boundary` | 生产（值由入参给定） |
| `fps` | number（float） | 帧/秒 | 正有限，不可 null；与 `window_config.fps` 严格相等 | `fps` | 详情窗口元信息；时间显示辅助（不用于时间轴重采样） | 黄：取 `m7.fps`（来自 `joint.meta.fps`）；Web：与 5 键 wc.fps 一致 | 生产 |
| `window_length` / `step_frames` | integer | 帧 | 正整数；等于 `window_config.window_frames` / `step_frames` | `window_length` / `step_frames` | 包络顶层辅助字段（`check_window_bounds` 以 `window_config` 为准） | 黄写入一致值；Web 语义校验相等 | 生产 |
| `window_config`（M7 四键） | object（4 键） | frames / ratio | 四键非 null，`coverage_min ∈ (0,1]` | `m7.window_config`（原样四键）；顶层 `window_config` 为**五键** | 顶层五键 `window_config` → `scope_identity` 核验、`coverageMin` 来源 | 黄：顶层加 `fps` 且四键与 M7 相等；Web：`canonical_window_config`（`0<S≤W` 等） | 生产（M7 四键；顶层五键为映射补齐） |
| `rules_config_version`（M7 顶层） | string 或 null | — | 早退可 null | `m7.rules_config_version`；顶层 `rules_config_version` 取非空 `m7.config_identity.rules_config_version` | 顶层 `rules_config_version` 参与 `compute_scope_id` 与 `scope_identity` 对账 | 黄：非空且与 `config_identity` 一致；Web：`compute_scope_id` 重算 | 顶层非空映射；M7 原字段部分出口 null |
| —（包络新增） | string | — | 非空 `"cfgpkg-"+64hex` | `config_version` | 配置身份回显、`scope_identity.config_version`、`httpProvider.verifyScopeIdentityEcho` 比对 | 黄：`"cfgpkg-"+canonical_hash(bundle)`；Web：重算 bundle 摘要并核 manifest | 映射生成（M7 无顶层同名字段） |
| —（包络新增） | string | — | `"sc-"+16hex` | `scope_id` | 查询参数 `scope` ↔ 载荷 `scope_id` 与 `identity.scope` 核对 | 黄：离线调 `compute_scope_id`；Web：`compute_scope_id` 重算 + manifest 绑定 | 映射生成（scope 归 Web 规范） |
| `config_identity`（整块） | object（15 键） | — | 非 null；内含 `static_identity`、`static_identity_digest`、`module_versions` 等 | **仅放在 `m7.config_identity`**（顶层不重复整块配置载荷） | 详情“静态身份/配置摘要”抽屉读 `m7.config_identity`；Web 入库直接读该路径核验 bundle | 黄透传；Web 重算 `canonical_hash(static_identity)` 并对照 bundle 区摘要 | 生产 |
| `status` | string（M7 三态） | — | `ok` / `not_evaluable` / `fault`（M7 永不产 `no_data`） | `status`（与 `m7.status` 相等） | `/result/latest`、`/result/window` 直接作窗口 `status` → `statusOf` → `ZoneWindowSnapshot.status` | 双方枚举核验；磁盘禁 `no_data` | 生产 |
| `publishable` | boolean | — | 严格布尔（`status=="ok"`） | `publishable`（及 `m7.publishable`） | **不参与 Writer 或 Web 显示许可判断**，仅审计展示 | Web 若存在须与 `m7.publishable` 相等；不作权限源 | 生产（已降级为留痕） |
| —（P1 M7 新增） | string | — | 五值枚举：`current_ok/current_not_evaluable/current_fault/stale_rejected/illegal_config` | `m7_disposition`（及 `m7.m7_disposition`） | Writer 写入与 Web 展示辅助（`status` 仍为主四态；`m7_disposition` 用于解释 fault/not_evaluable 来源） | 黄在 `consume` 内结构化生成；Web 校验与 `status` 一致 | P1 新增（当前未生产；P0 已实测分类逻辑） |
| —（包络新增） | boolean | — | 严格布尔，不可 null | `candidate_score_releasable` | 控制候选综合分值/等级当前值是否可展示（与值非 null 交叉核验） | 黄生成；Web 核等于 `m7_disposition=="current_ok"` | 映射生成 |
| —（包络新增） | boolean | — | 严格布尔；已落盘文件**恒 true** | `diagnostic_storable` | Web `repository` 入库门控（非 true 拒收），不向 UI 展示为评分字段 | 黄非 true 不写；Web 核严格 true | 映射生成 |
| `raw_gate_state` | string | — | `computable/partial/unavailable/fault` | `raw_gate_state` | `mapWindow` → `rawGateState`（原始门控展示） | 双方 `VALID_RAW_GATE_STATES` 核验 | 生产 |
| `final_qualification` | string | — | `candidate_met/candidate_not_met/not_evaluable`（M7 映射后值） | `final_qualification` | `mapWindow` → `finalQualification` | 双方词表核验；**不得单凭它判当前分值**（旧窗实测 `candidate_met` 但候选值 null） | 生产 |
| `aggregate_state` | string | — | `aggregated/not_aggregated` | `aggregate_state`（及 `aggregation.aggregate_state`） | 详情聚合状态标签 | 与 `aggregation.aggregate_state` 一致校验 | 生产 |
| `evaluation_state` | string | — | `evaluated/idempotent_replay/interrupted/rejected/not_evaluable` | `evaluation_state` | 详情跟踪器评估状态标签（与四态分离展示） | 双方词表核验；`stale_rejected` 不入盘 | 生产 |
| `status_note` | string | — | 字符串（可为空串） | `status_note` | `httpMapping.statusReasonOf`（P1 交换分支）补充显示原因 | Web 只读展示，不解析数值 | 生产 |
| `status`（服务 `no_data` 响应，非磁盘） | string | — | 仅 HTTP 响应 `"no_data"` | **不存在磁盘文件**；由 `app.py` 合成 | `isEmptyPayload` 识别 → 四态“暂无数据”UI | Web 服务判定无已提交窗口且无冲突/不可用 | 服务运行时推导（不伪造窗口文件） |

### 7.3 集合、候选资格与逐域字段矩阵

| 实际 M7 路径 | 类型 | 单位 | 空值语义 | 交换路径 | Web 消费路径（API → 前端/ViewModel） | 校验责任 | 当前是否生产 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `domain_sets.A` | array[string]（M7 原字段） | 域编号 | M7 早退/fault 可能为塌缩 `[]`（非真实空集） | `domain_sets.A`：当 `sets_status="evaluated"` 原样列表（`[]` 为真实空集）；当 `not_evaluated` 为 `null` | `mapWindow` `applicableDims`（`not_evaluated` 分支由 `setsStatus` 控制 UI 显“未评估”，不显示成 0 个适用域） | 黄：`domain_sets_evaluated` 决定；Web：交换版 `check_domain_sets` 分支核验 `A` 成员 ∈D1–D7 无重复 | 生产（`domain_sets.A`）；`sets_status` 由 P1 标志映射 |
| `domain_sets.V` | array[string] | 域编号 | 已评估真实空集为 `[]`；未评估为 `null`（交换层） | `domain_sets.V` | `mapWindow` `validDims`；集合面板显示原始有效集 `V`（标注“原始门控集”） | `V_score ⊆ V ⊆ A`；`V` 内成员 `raw_gate_eligible=true` | 生产（早退需 `sets_status` 区分） |
| `domain_sets.V_score` | array[string] | 域编号 | 已评估无归一化有效域可为真实 `[]`；未评估 `null` | `domain_sets.V_score` | `mapWindow` `scoredDims`（候选评分有效集展示） | `V_score ⊆ V`；每个成员 `final_scoring_eligible=true` 且 `inmv` 为 0–100 有限数 | 生产（同上） |
| `domain_sets.critical` | array[string] | 域编号 | 已评估可为真实 `[]`；未评估 `null` | `domain_sets.critical` | `mapWindow` `criticalDims`（关键域标注） | `critical ⊆ A`；成员 ∈D1–D7（不含 D8） | 生产（fault 时 M7 塌缩需 `sets_status`） |
| `domain_sets_note` | string | — | 字符串 | 仅在 `m7.domain_sets_note` | 说明文本留痕 | 不用于逻辑判断 | 生产 |
| —（包络新增 `sets_status`） | string enum | — | `"evaluated"` 或 `"not_evaluated"` | `sets_status`（映射自 P1 `m7.domain_sets_evaluated`） | `httpMapping` 据此决定 `ZoneWindowSnapshot.setsStatus`（新增可选字段）与未评估渲染 | 双方校验：`not_evaluated` 仅允许 `status ∈ {not_evaluable, fault}` 且四集合全 null；`detail_missing` 不得为 true | P1 标志映射（防 `or[]` 假空集） |
| `detail_missing` | 布尔（W2 旧字段，M7 不生产） | — | **新交换记录禁止携带为 true**（省略或显式 `false`；本合同规定省略该键） | 省略（不出现该键） | 旧 W2 fixture 历史明细缺失专用；新交换记录 `strict_detail_missing` 得 false | Web：Exchange 模式拒绝 `detail_missing === true`（防借其绕过当前身份/集合核验） | 非 M7 字段（仅旧 fixture/旧历史机制） |
| `candidate_qualification` | object（4 键） | — | `candidate_scoring_eligible` 可为布尔或 null（实测非 null）；`min_valid_domains` int | `candidate_qualification` | 候选资格详情面板（`reasons` 数组用于原因列表） | 黄透传；Web 核 `min_valid_domains` 严格 int ≥4 时按下方 `coverage` 规则校验 | 生产 |
| —（`coverage` 交换顶层映射） | object（3 键） | 比例字符串 / 整数 | `min_valid_domains` 非 null；`not_evaluated` 时两个比例串为 null | `coverage = {valid_over_applicable, scoring_over_valid, min_valid_domains}` | `check_qualification`（交换分支 `candidate_met` 门槛核对）与 UI 覆盖信息 | `min_valid_domains = m7.candidate_qualification.min_valid_domains`（≥4，整数；前端不硬编码）；`valid_over_applicable` 等由真实集合长度格式化（`len(V)/len(A)`），纯计数展示 | 映射生成（数据来自 M7 实字段） |
| `metrics`（整体） | array（7 对象，D1–D7 各一） | — | 7 域齐全；`dim` 唯一，顺序 D1..D7 | `metrics`（映射见下） | `httpMapping.mapMetric` → `domains` | 双方：无 D8 混入、无重复 `dim`、7 域齐备 | 生产 |
| `metrics[].dim` | string | — | `D1..D7` | `metrics[].dim` | `dimId` | 枚举核验 | 生产 |
| `metrics[].state` | string | — | M7 七值：`valid/degraded/missing/not_applicable/config_not_ready/diagnostic_only/pending`（`metrics` 实测出现前 6 种 + `pending`） | `metrics[].state`：`sets_status="evaluated"` 原样保留；`not_evaluated` 时统一显式改为 `"not_evaluated"` | 经 `ELIGIBILITY_BY_STATE`（P1 增加 `pending`、`not_evaluated` 映射）→ `DomainEligibility` → `ELIGIBILITY_LABEL` | 黄：版本化词表；Web `identity` **Exchange 分支**允许 `EXCHANGE_DIM_STATES`（旧版词表不动） | 生产（映射仅对未评估加显式态） |
| `metrics[].local_eligible` | boolean | — | 严格布尔（M7 派生，非 adapter 原生） | `metrics[].local_eligible`（`not_evaluated` 时强制 false） | `mapMetric` → `localEligible`；**控制 `rawValue` 是否作当前局部指标展示**（仅 `true` 且状态可展示时显示数值） | 双方严格布尔；与 `state` 一致（`not_evaluated/not_applicable/missing/pending` 等为 false；实测 A1 `D3 config_not_ready` local 为 false） | 生产（M7 派生并明示） |
| `metrics[].local_eligible_reason` | string | — | 非空原因串 | `metrics[].local_eligible_reason` | 详情悬停/原因列表展示 | Web 类型字符串检查 | 生产 |
| `metrics[].scoring_eligible` | boolean | — | 严格布尔（adapter 原始层 `scoring_eligible is True`；**不等于最终评分资格**） | `metrics[].scoring_eligible`（`not_evaluated` 时交换视图置 false，原值留 `m7.metrics`） | `mapMetric` → `scoringEligible`；C07 可靠 D1 提示核验必查为 `true` | 黄透传/早退收敛；Web 交换分支按 C05 语义规则校验 | 生产（原始层语义） |
| `metrics[].scoring_eligible_known` | boolean | — | 严格布尔（adapter 是否给出严格布尔） | `metrics[].scoring_eligible_known` | C07 人工核查展示前置核验（必须 `true`） | C07 Web 核验；非 true 不可显示机制 3 提示 | 生产 |
| `metrics[].raw_gate_eligible` | boolean | — | 严格布尔（`dim ∈ V` 等价标记） | `metrics[].raw_gate_eligible`（`not_evaluated` 时 false） | 三层资格表展示（原始门控层） | `sets_status="evaluated"` 时严格等于 `(dim ∈ domain_sets.V)`（Web 交叉核验） | 生产 |
| `metrics[].final_scoring_eligible` | boolean | — | 严格布尔（`dim ∈ V_score` 等价标记） | `metrics[].final_scoring_eligible`（`not_evaluated` 时 false） | 三层资格表展示（最终归一化评分层）；C07 **不要求** D1 此值为 true | `sets_status="evaluated"` 时严格等于 `(dim ∈ domain_sets.V_score)` | 生产 |
| `metrics[].is_critical` | boolean | — | 严格布尔（来自 M7 `critical`） | `metrics[].is_critical`（`not_evaluated` 时 false，UI 依 `setsStatus` 不渲染“非关键”断言） | 关键域标签（`not_evaluated` 时标签显示“关键性未评估”或不显示） | `sets_status="evaluated"` 时与 `(dim ∈ critical)` 一致 | 生产（依赖上游 `critical` 可用） |
| `metrics[].scoring_eligible_note` | string | — | 说明文字（固定模板） | `metrics[].scoring_eligible_note` | 说明文字留痕 | 类型字符串 | 生产 |
| `metrics[].inmv` | number 或 null | 0–100 候选域分 | 无归一化有效分时 `null`；**真实 `0.0` 保留为 0** | `metrics[].inmv` | `mapMetric` → `inmv`（0–100 校验）与 `metric=D1..D7` series 点值 | 双方：若数值须有限且 `0≤inmv≤100`；`V_score` 成员必须非 null 数值；`state ∈ {pending, not_applicable, not_evaluated, missing, config_not_ready}` 时 `inmv` 必须 null（实测 D2/D5 pending 均 null；D7 默认 missing 为 null） | 生产（含真实 0.0，如 A1 D1 `inmv=0.0`） |
| `metrics[].normalization` | object 或 null | — | M3 快照对象或 null | `metrics[].normalization` | 详情归一化参考界/公式展示（不二次计算） | 对象时透传；数值精度不改 | 生产（M3 快照存在时） |
| `metrics[].reasons.{applicability, quality, normalization}` | string 或 null | — | 对应层无原因时 `null`（三键都显式存在） | `metrics[].reasons.*` | 三层原因链面板展示 | 三键必填、值限 string/null | 生产 |
| **D1** `metrics[dim=D1].raw.peak_per_m2` | number 或 null | `人/m²`（注意 M7 `raw.unit` 字符串为中文 `人/m²`，与 `csi_rules.DOMAIN_UNITS` 一致） | 标定无效/无证据时 `null`；真实密度 `0` 为 `0` | `metrics[dim=D1].raw.peak_per_m2` | ① `mapMetric` `RAW_VALUE_KEY.D1` → `rawValue`（受 `local_eligible` 与状态门控）；② `metric=peak_density` series 经 P1 `app.py` 交换分支读此路径 | 黄透传；Web C07 核验 `peak_per_m2` 有限且 **`≥ 0`**；不可用值禁显示为当前指标 | 生产（B 实测 `0.122449`） |
| **D1** `metrics[dim=D1].raw.mean_per_m2` | number 或 null | `人/m²` | 无 M1 值时 `null`（实测 B 有值 `0.122449`，部分出口 null） | `metrics[dim=D1].raw.mean_per_m2` | 仅辅助展示附列（详情 D1 卡片/说明），**不参与归一化与聚合** | 有限数或 null 检查；禁止替代 `peak_per_m2` 当主标量 | 生产（字段已产；M7 文档注明 mean 口径辅助确认项按现状展示） |
| D1 `raw.unit` / `raw.samples` / `raw.mean_note` | string / number|null / string | 同主标量 | `samples` 可 null | 原样保留于 `metrics[D1].raw.*` | 单位标签与样本数展示（`samples=null` 显示 `—`） | 类型检查 | 生产（`samples` 在 D1 实测为 null，如实保留） |
| **D3** `metrics[dim=D3].raw.components` | object（固定两键 `N_stag`、`growth_per_s` 的对象，**不是数组**） | 各成分不同 | 缺成分时 `normalized_0_1`/`weight`/`reference_bounds` 可为 `null` | `metrics[dim=D3].raw.components`（**保留对象结构**，不改成 W2 旧 `components` 数组） | P1 `httpMapping.mapMetric` 直接读 `m.raw.components` 映射 `rec.d3Components`（见下方路径对照） | Web 校验两键对象结构与数值范围（成分 0–1） | 生产 |
| D3 子路径 `components.N_stag.{raw, unit, normalized_0_1, weight, reference_bounds}` | number/null, string, number|null(0–1), number|null, `{low,high}` 或 null | `人` / 无量纲 | 见上 | 同左 | `n_stag = .raw`、`n_stag_norm = .normalized_0_1`、`n_stag_bounds = [bounds.low, bounds.high]` | 成分尺度 `0–1` 不乘 100；`reference_bounds` 对象转二元组仅做格式转换 | 生产（B 实测 N_stag raw=2、norm=0.2、weight=0.5、bounds `{low:0,high:10}`） |
| D3 子路径 `components.growth_per_s.*` | 同上 | `人/s` / 无量纲 | growth 可有限负数或按 M3 规则缺失（raw 层语义保留） | 同左 | `growth_per_s = .raw`、`growth_norm = .normalized_0_1`、`growth_bounds = [low, high]` | 成分 `0–1` 尺度与域级 `0–100` 分开 | 生产（B 实测 raw=2.0、norm=1.0、weight=0.5、bounds `{0,1}`） |
| D3 `raw.domain_score_0_100` / `metrics[dim=D3].inmv` | number 或 null | `0–100`（INMV） | M3 missing 时 null | 原样（`inmv` 为唯一权威域级展示分，`raw.domain_score_0_100` 与之一致核验） | `inmv` 卡片展示；两成分只占**一个**聚合席位 | 黄：两者非 null 时相等；Web 不重复相加成分当多域 | 生产（B 实测 60.0） |
| D3 `raw.{single_denominator_seat, unit, samples, note}` | bool / string / int|null / string | 复合单位串 | `samples` 可 null | 原样保留 | `single_denominator_seat=true` 用于说明“双成分单席位” | 类型校验 | 生产 |
| **D4** `metrics[dim=D4].raw.person_median_mps` | number 或 null | `m/s` | 无可靠速度时 null | `metrics[dim=D4].raw.person_median_mps` | `RAW_VALUE_KEY.D4` → `rawValue`（受 `local_eligible` 门控） | 非负有限或 null；物理速度不可用时不伪造 | 生产（B 实测 1.0） |
| D4 `raw.phase_reference_mps` | number 或 null | `m/s` | M3 未评估/无参考时 null（`normalization` snapshot 中 `mu` 同源） | 同左 | 详情参考速度展示 / `provenanceNote`（`μ=... m/s`） | 正有限或 null（M3 参考要求 `mu>0`） | 生产（B 实测 2.5） |
| D4 `raw.deviation_ratio_0_1` | number 或 null | **无量纲比例 0–1** | M3 缺失时 null | 原样保留 `raw.deviation_ratio_0_1`（交换层不另建 `deviation.deviation_ratio` 副本） | P1 `httpMapping.mapMetric` 从 `m.raw.deviation_ratio_0_1` 直读写入 `rec.d4Deviation`（`domain.ts` L95 定义就是 0–1 比例） | 若数值须有限且 `0≤r≤1`（容差按 M3 归一化范围）；**禁止乘 100**（域级百分值用 `inmv`） | 生产（B 实测 0.6，对应 INMV 60.0） |
| **D6** `metrics[dim=D6].raw.reverse_ratio` | number 或 null | 无量纲比例 `0–1` | 非 corridor / 证据不足时 null | `metrics[dim=D6].raw.reverse_ratio` | `RAW_VALUE_KEY.D6` → `rawValue` | 数值须 `0≤r≤1`（M4 输入范围）；`raw.unit` 当前为 `"[0,1]"` | 生产（B 实测 `0.333333`，INMV `33.3333` 为 M3 四位小数透传） |
| D6 `raw.dimensionless` / `raw.unit` | boolean / string | — | `dimensionless` 恒 true | 原样 | 前端标注“无量纲比例”，不加 m/s 单位 | `dimensionless is True` | 生产 |
| **D7** `metrics[dim=D7].raw.median_lower_bound_s` | number 或 null | `s` | 默认未接线或样本不足时为 null | 同左 | `RAW_VALUE_KEY.D7` → `rawValue`（受 `local_eligible` 门控） | 非负有限或 null；禁止用完整停留段中位数冒充 | 生产（默认入口实测 null；显式 `allow_d7_candidate=True` 接线时有值） |
| D7 `raw.wiring` | string | — | `"default_pending"` 或 `"explicit_candidate"` | `metrics[dim=D7].raw.wiring` | P1 `httpMapping` 读 `m.raw.wiring` 生成 `provenanceNote`（如“接线：default_pending / explicit_candidate”） | 枚举核验（M7 L875 两值） | 生产 |
| D7 `raw.online_stats` | object 或 null | — | 默认入口 `null`；显式接线时 M1/M7 在线统计 dict | `metrics[dim=D7].raw.online_stats` | P1 `httpMapping` 读 `m.raw.online_stats`（替代旧 `m.online_stats` 顶层路径），有值时标注在线统计可用 | 对象或 null；内部数值只读透传 | 生产（默认 null，显式候选时有值） |
| D7 `state` / `inmv` 接线语义 | string / number|null | — | 默认 `state="missing"`、`inmv=null`、`scoring_eligible=false`、`raw_gate_eligible=false` | 原样 | 显示“在线统计未就绪/未入候选评分”或显式接线实际状态；不把 D7 统计可用直接当可聚合 | 交换校验：默认 `state="missing"` 时 `inmv` 必须 null（W2 L308 同义规则在交换分支保留） | 生产 |
| **D2** `raw.q_in_out_confirmed_per_s` / **D5** `raw.resultant_R` | number 或 null | D2 `人/s（confirmed 合计）`；D5 无量纲 | `pending` 时可有原始值或 `0.0`，也可为 null（实测 A1 D5 `resultant_R=null`、B D5 `resultant_R=0.0`） | `metrics[dim=D2/D5].raw.*` 原样 | 因 `state="pending"` 且 `local_eligible=false`（见下），UI 显示“待接入（pending）”占位，`rawValue` 置 null（原始留痕仅在抽屉查看） | 原始值有限或 null；D5 若数值须在 `[0,1]`（M4 范围） | 部分原始值生产，但**候选分值未生产** |
| D2/D5 `state` | string | — | adapter 执行时 `pending`（M7 L774）；不在 `A` 时 `not_applicable`（但正常 A 含 D2/D5） | `metrics[D2/D5].state` 保留 `"pending"`（交换词表显式支持） | P1 `ELIGIBILITY_BY_STATE.pending` → `'pending'` → 标签“待接入（pending）”（区别于 `config_not_ready`） | 交换 `identity` 分支：D2/D5 在 `sets_status="evaluated"` 时必须 `state="pending"`、`inmv is null`、`final_scoring_eligible is False` | 生产（pending 状态语义） |
| D2/D5 `scoring_eligible` 与 `V` 关系 | boolean | — | 实测 B 中 D2/D5 `scoring_eligible=true` 且 ∈ `V`，但 `inmv=null`、`final_scoring_eligible=false`（上游 adapter 原始层事实） | 原样保留真实布尔与真实 `V` 集合 | UI 三层资格表同时展示三者，禁止把 D2/D5 显示为“已进入候选聚合” | **交换 `identity` 版本化分支**（详见 §7.5）：允许 `pending` 持有 `scoring_eligible=true` 与 `V` 成员资格，但强制 `inmv=null`、`final_scoring_eligible=false`、`V_score` 不含 D2/D5 | 生产（当前上游真实结构） |
| D8 `diagnostics` 元素 `status` / `trend_realtime` / `reason` / `note` | string / object / string / string | 趋势指标内部口径 | adapter 未执行时 `diagnostics` 为空数组 `[]`（真实无诊断产物，非故障） | `diagnostics` 映射为对象数组（正常 1 项）：每项含 `dim:"D8"`、**`state:"diagnostic_only"`**、`inmv:null`、`raw:null`，并保留 `status`（如 `diagnostic_only`）、`trend_realtime`、`reason`、`note` | `mapWindow` 合并 `metrics + diags` → `mapMetric`：`eligibility = diagnostic_only`；`RAW_VALUE_KEY.D8 = slope_per_min` 因无该键 → `rawValue = null`（**严禁伪造 `slope_per_min`**）；`trend_realtime` 详情原样展示 | Web 交换分支：`diagnostics` 只允许 `dim="D8"`、`state="diagnostic_only"`、`inmv` 为 null；`dim` 不与 metrics 重复 | 生产（D8 块）；数值 `slope_per_min` **未按 v0.3 形态生产**（如实 null） |

### 7.4 聚合、等级、机制 2/3、提示、质量与未生产字段矩阵

| 实际 M7 路径 | 类型 | 单位 | 空值语义 | 交换路径 | Web 消费路径（API → 前端/ViewModel） | 校验责任 | 当前是否生产 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `aggregation`（整块 10 键） | object | — | 非 null | `aggregation`（与 `m7.aggregation` 深度相等） | Web 透传；前端读 `aggregation.*` 展示候选聚合卡 | 双方核顶层与 `m7.aggregation` 一致 | 生产 |
| `aggregation.aggregate_state` | string | — | `aggregated` 或 `not_aggregated` | `aggregation.aggregate_state` | 候选聚合卡状态标签 | 与顶层 `aggregate_state` 一致 | 生产 |
| `aggregation.csi_base_candidate` | number 或 null | `0–100` 候选分 | 非 `current_ok` 时**必须 null**；当前可聚合时 0–100 有限数 | `aggregation.csi_base_candidate` | 前端“候选基础分（未冻结）”卡；`/series?metric=csi_base_candidate` 点 `value` | 有限 `0≤v≤100`；`candidate_score_releasable=false` 时强制 null；与 `m7` 一致 | 生产（B 实测 `50.833325`；A1/A2 实测 null） |
| `aggregation.base_unrounded` | number 或 null | `0–100` | 非 `current_ok` 时 null | `aggregation.base_unrounded` | 详情高精度留痕（展示舍入仅 UI） | 当前发布时与 `csi_base_candidate` 相等（M5 等权基线直传） | 生产 |
| `aggregation.csi_adjusted_candidate` | number 或 null | `0–100` 候选分 | 非 `current_ok` 时 null | `aggregation.csi_adjusted_candidate` | 前端“候选调整后分（未冻结）”卡；`/series?metric=csi_adjusted_candidate` 点 `value` | 有限 `0≤v≤100` 且 `base ≤ adjusted + 1e-9`；与 `m7` 一致 | 生产（B 实测 `50.833325`） |
| `aggregation.participants` | array[object] 或 null | — | 未聚合时实测可为 `[]`（M5 `_base_out` 给 `[]`）或按 M5 返回；逐对象含 `domain/score/raw/weight/normalized_weight` 等 | `aggregation.participants` | 聚合明细表（参与域与各域未舍入分、权重） | 成员 `domain ∈ D1..D7`，每项只算一次席位；不得把 D3 两成分当两域 | 生产 |
| `aggregation.weights` | object 或 null | 原始权重（当前等权 `1`） | 键限 `D1..D7`，值 `≥0` 有限数 | `aggregation.weights` | 详情权重展示（原始权重，勿与 normalized 混淆） | 数值 `≥0` 有限；键名正则 `^D[1-7]$` | 生产 |
| `aggregation.normalized_weights` | object 或 null | 0–1 比例 | 值在 `[0,1]` | `aggregation.normalized_weights` | 归一化权重展示 | 值 `[0,1]` 有限 | 生产 |
| `aggregation.denominator` | integer 或 null | 席位计数（当前等权 `Σw` 的整数等价，M5 L623–628） | 未聚合时 `0`（或整数） | `aggregation.denominator` | 聚合分母展示 | 严格整数 `≥0`（schema 允许 null 时按非 null 整数产出处理） | 生产（B 实测 `4`；D3 单席位） |
| `aggregation.not_aggregated_reasons` | array[string] | — | **聚合成功为 `[]`（真实空列表=无原因）**；未聚合为非空原因数组（M5 L618/L626） | `aggregation.not_aggregated_reasons` | 未聚合原因列表展示（`[]` 显示“无未聚合原因”） | 元素均为字符串 | 生产 |
| `aggregation.publish_rule` | string | — | 非空说明串 | `aggregation.publish_rule` | 详情口径说明（静态规则文案） | 非空字符串 | 生产 |
| `level_block`（整块 11 键） | object | — | 非 null | `level_block`（与 `m7.level_block` 相等） | 前端候选等级区块 | 双方一致性核验 | 生产 |
| `level_block.level_candidate` | string 或 null | — | `normal/caution/high` 或 null；非 `current_ok` 必须 null | `level_block.level_candidate` | **当前瞬时候选等级**唯一展示源 → UI“瞬时候选等级（候选）” | 枚举核验；`candidate_score_releasable=false` 必须 null | 生产（B 实测 `caution`，pending 未确认也有瞬时值） |
| `level_block.confirmed_level_candidate` | string 或 null | — | `normal/caution/high` 或 null；非 `current_ok` 必须 null | `level_block.confirmed_level_candidate` | **当前已确认候选等级**唯一展示源（未确认时 null 显示“尚未确认”，**不回退取 `last_known_level`**） | 枚举；非当前为 null；与 `confirmation.state=="confirmed"` 时等于 `level_candidate`（M7 L590 已核） | 生产（B 首窗实测 null） |
| `level_block.confirmation`（含 5 子键） | object | — | 非 null；`state ∈ {pending, confirmed, not_evaluable}`；`counter` int ≥0；`required` int ≥1；`pending_level` enum|null；`confirmed_at_s` number|null（视频相对秒） | `level_block.confirmation` | 确认进度展示（`counter/required`、`pending_level`、`state`、`confirmed_at_s` 视频秒） | 类型与枚举校验；`confirmed_at_s` 若数值须有限 `≥0` | 生产 |
| `level_block.confirmation.state` 的历史提示 | string | — | 见下（实测旧窗/跟踪器状态快照会带 `confirmed`） | 同上 | **不得仅凭 `confirmation.state=="confirmed"` 渲染当前已确认等级**；当前确认只看 `confirmed_level_candidate` 与 `level_block` 是否当前发布 | 前端展示规则强制（配合 `candidate_score_releasable`） | 生产（有跟踪器快照语义，非纯当前窗标记） |
| `level_block.last_known_level` | object 或 null | — | 无历史 null；有值含 `{level: enum, confirmed_at_s: number|null, expired: boolean}` | `level_block.last_known_level` | 历史卡“最后已知等级（历史记录）”，`expired=true` 标“已过期”；**永不作当前等级** | `level` ∈三枚举、`expired` 布尔（若对象存在） | 生产（旧窗实测 `{"level":"caution","expired":false,"confirmed_at_s":3.9}` 而当前等级 null） |
| `level_block.degraded` | boolean 或 null | — | 跟踪器输出降级标记 | `level_block.degraded` | 详情降级标记展示 | 布尔或 null | 生产 |
| `level_block.window_end_s` | number 或 null | 视频相对秒 | 可 null | `level_block.window_end_s` | 跟踪器时间标签（视频相对秒，标注非 Unix） | 非负有限或 null | 生产 |
| `level_block.rejection_reasons` | array[string] | — | 无原因空列表 `[]` | `level_block.rejection_reasons` | 原因列表展示（不作资格推断、不作旧窗字符串匹配依据） | 元素 string | 生产 |
| `level_block.tracker_state_unchanged` | boolean 或 null | — | 跟踪器是否未因本次消费改变（旧窗/输入拒绝时 true） | `level_block.tracker_state_unchanged` | 调试/审计信息展示 | 布尔或 null | 生产 |
| `level_block.human_review_note` | string 或 null | — | 可 null | `level_block.human_review_note` | 普通等级说明留痕 | 字符串或 null | 生产 |
| `level_block.debug_evidence` | object 或 null | — | 未生产或无调试证据为 null；A1 等拒绝/打断路径可能有调试证据 | `level_block.debug_evidence` | 仅在“调试证据（非可信结论）”折叠抽屉展示，带显著隔离标识 | 对象或 null；**UI/服务禁止把其内容提升为人工核查提示或当前分数** | 生产（未有时 null） |
| `mechanism2_raw_evidence` | object 或 null | — | 未产生为 `null`（B 关闭机制 2 实测 null） | `mechanism2_raw_evidence`（顶层）及 `m7` | 详情“M4 原始机制 2（首个触发证据）”抽屉 | 对象或 null | 生产（未触发时 null，机制 2 开启触发时实测 M4 证据） |
| `level_block.mechanism2`（M5 候选下限机制） | object | — | `enabled` 布尔；关闭时 `triggers=[]`、`constraint_applied=false`、`applied_floor=null` | `level_block.mechanism2` | “M5 候选下限机制”详情块（与上面 M4 原始机制 2 分开两个区块） | 若 `constraint_applied` 存在须布尔；`triggers` 若存在须数组；未评估/未聚合时不得声称 `constraint_applied=true` | 生产（B 实测 `enabled:false, constraint_applied:false, triggers:[]`） |
| `mechanism2` 子键 `triggers` / `applied_floor` / `constraint_applied` / `config_snapshot` / `enabled` / `config_version` / `not_applicable` | array / number|null / bool / object|null / bool / string|null / array | 0–100 候选下限 | 关闭或未评估时 null / [] | `level_block.mechanism2.*` | 多触发列表、最大适用下限、是否施加约束展示 | `constraint_applied is true` ⇒ `applied_floor` 为有限数（一致性核验） | 生产（关闭态结构与触发态均已有 M5/M7 测试） |
| `mechanism3.fired` | object 或 null | — | 未触发或分支无证据为 null；非 null 时 5 键必填且 `fired=true`、`density_valid=true` const | `mechanism3`（含 `fired`） | 详情机制 3 证据块（`density`、`threshold`、`unit`、`density_valid`） | 子键类型、`density`/`threshold` 有限 `≥0`、const true 核验 | 生产（B/A1/A2/B2 fired 存在时实测有值） |
| `mechanism3.density_hint` | object 或 null | — | 分支未产生为 null（B、B2 实测 null；A1/A2 实测非 null） | `mechanism3.density_hint` | 附加证据展示；**null 不吞 B 型 fired 提示**，也非触发必需条件 | 对象或 null；不得伪造该字段 | 生产（按 M4 分支有/无） |
| `mechanism3.note` | string | — | 非空说明串 | `mechanism3.note` | 证据说明展示 | 字符串 | 生产 |
| `human_review.evidence_checked` | boolean | — | 严格布尔 | `human_review.evidence_checked` | C07 展示复核条件之一（必须 `true`） | 双方严格布尔 | 生产 |
| `human_review.recommended` | boolean | — | 严格布尔 | `human_review.recommended` | C07 上游建议布尔（必须双真且通过 C07 其余复核才显示提示） | 双方严格布尔 | 生产（A1/A2/B 双 true；B2 为 `evidence_checked=true, recommended=false`） |
| `human_review.note` | string | — | 非空说明串 | `human_review.note` | 提示原因文案（显示前仍需过 C07 门槛） | 字符串 | 生产 |
| `human_review.verification` | object | — | 各核验项布尔（实测 15 键）；无 fired 时可为 `{}` | `human_review.verification` | 详情“提示核验项”展开列表（只读） | 对象内布尔值检查（非 bool 拒收或仅展示） | 生产 |
| `human_review.level_confirmation_recommended` | boolean | — | 严格布尔（M6 已确认等级人工确认建议且 `current_ok`） | `human_review.level_confirmation_recommended` | **与普通等级确认建议分开**展示（标注“候选等级人工确认建议”），与机制 3 异常提示不混 | 严格布尔；`candidate_score_releasable=false` 时必须 false | 生产（B 未确认实测 false） |
| `human_review.level_confirmation_note` / `policy_note` | string | — | 非空说明 | `human_review.*` | 说明文案留痕 | 字符串 | 生产 |
| `quality.usable` | boolean 或 null | — | `true/false/null`（null=质量未知） | `quality.usable` | `/quality/latest` `quality` 与 `mapWindow` `frameCoverage` 同源质量面板；C07 必须严格 `true` | 三态类型校验；C07 null/false 均抑制提示 | 生产（B/A1/A2/C7 实测 true，C4 实测 false） |
| `quality.valid_frame_coverage` | number 或 null | 0–1 比例 | 无覆盖数据时 null | `quality.valid_frame_coverage` | `mapWindow.frameCoverage` 与质量面板覆盖率 | 若数值须有限且 `0≤cov≤1`（Web 交换校验明确核上界 1） | 生产 |
| `quality.calibration` | object 或 null | — | 可 null；非 null 时实测含 `{valid: bool, version, source, binding_mismatch}`（早退回退也产） | `quality.calibration` | `/quality/latest` 与质量面板标定状态 | C07 要求 `calibration` 为对象且 `calibration.valid === true` 严格布尔；`binding_mismatch === true` 视为绑定污染抑制提示 | 生产（C5 标定失败时 `valid=false`） |
| `quality.det_coverage` | string const `"N/A"` | — | 恒 `"N/A"`（无人工 GT 口径不可用，非 0 非 null） | `quality.det_coverage` | 质量面板显示 `N/A`（禁止显示 0%） | const `"N/A"` 核验 | 生产（恒值表达） |
| `quality.det_coverage_semantics` / `track_obs_to_det_ratio_semantics` | string | — | 非空语义说明（后者为 `observation_ratio_not_recall`） | 原样 | 质量面板语义提示；比值不得写成“召回率/人数低估率” | `track_obs_to_det_ratio_semantics` 建议校验等于 `"observation_ratio_not_recall"` | 生产 |
| `quality.track_obs_to_det_ratio` | number 或 null | 数量比（无量纲） | 无比值数据时 null | 原样 | 质量面板展示并附 `observation_ratio_not_recall` 说明 | 非负有限或 null | 生产（B 实测 0.5） |
| `counts`（W2 旧合成字段；M7 **不生产**） | —（M7 无此键） | — | 无来源 | 交换顶层 `counts = {"headcount": null, "area_m2": null, "frames_valid": null, "frames_total": null, "peak_density": null}`（全显式 null） | `mapWindow` 现有 `counts` 读取得到 `headcount/areaM2/framesValid/framesTotal` 全 null（UI 显示 `—`/PENDING，不显示 0） | 交换 Schema 强制 `counts` 各值为 null；禁止任何非 null 人数/面积 | **未生产**（补充裁定 IX / K6：人数、面积 P1 不纳入，严禁 `峰值密度×面积` 推算人数） |
| 真实人数 `headcount`（概念） | — | 人 | 未生产保持 null / PENDING | 顶层 `counts.headcount = null`；`/series?metric=headcount` 对交换记录 `value=null` | 人数卡片与人数趋势显示“暂无数据来源（PENDING）”或空断点，不补 0 | Web 序列构造器交换分支强制 headcount 为 null | **未生产（PENDING）**（注意 M7 `pending_fields` 原文 7 项未列人数，本合同按 K6 更正在交换 PENDING 中明确补列，不冒充 M7 原字符串） |
| 真实趋势 `trend` / `slope_per_min` 与 `n_excluded_pairs` | — / — | — | 无来源不伪造 | `trend`/`n_excluded_pairs` 不设伪造顶层数值；`pending_fields` 保留 M7 原 7 项并在包络附加说明或 UI 标注人数/面积未生产 | UI 对未生产指标显示 PENDING；不展示虚构趋势线 | 禁止映射层或 UI 推算补值 | **未生产（PENDING）**（D8 `trend_realtime` 仅按原始留痕在诊断区展示） |
| `device_fault` / `not_evaluable_reason`（v0.3 可选字段，M7 **不直接产此键名**） | object/null | — | M7 用 `status`/`status_note`/`quality.calibration`/`rejection_reasons` 表达故障与不可评估原因 | `device_fault` 可省略（或显式 `null`）；不设伪造 `device_fault`；`not_evaluable_reason` 不伪造对象 | `httpMapping.statusReasonOf` **P1 交换分支**：按 `candidate_qualification.reasons` → `level_block.rejection_reasons` → `status_note` 顺序生成可读 `statusReason`（仅原因字符串展示，不改数值） | Web 映射只拼接已有真实原因字符串 | 原因内容已生产，但 v0.3 两个包装键名 M7 未直接产出（如实映射原因，不伪造设备组件） |
| `pending_fields` | array[string] | — | 非空字符串列表（M7 实测 7 项） | `m7.pending_fields`（原样）+ 交换顶层 `pending_fields` 追加 `"headcount/area_m2（人数/面积无来源，保持 null/PENDING）"` 两项（或顶层独立数组，见注） | 详情“未生产与 PENDING 清单”面板直接渲染数组 | 字符串数组校验 | 生产（M7 原清单）；交换层扩展清单如实标注扩展项 |

> 上表最后一行说明：为避免篡改“M7 原数组”语义，最终定为：**顶层 `pending_fields` 放交换包络的 PENDING 清单**（= `m7.pending_fields` 全部元素原样追加，外加明确的两项人数/面积 PENDING 字符串，且保持纯字符串数组），M7 原始 7 项数组完整保留在 `m7.pending_fields` 中。两者各自归属明确、无矛盾。

### 7.5 版本化词表与 `identity.py` 冲突的精确解法（实测驱动）

本地对 8 份真实 `consume` 产物直接调用现有 W2 校验器，结果如下（原始记录保存在 §11 实测证据中）：

- 8 份的 `check_input_boundary` **全部 ACCEPT**（`synthetic/replay/candidate/false/null/status` 都符合基础边界）；
- 8 份的 `check_window_bounds` 与 `canonical_window_config` **全部拒绝**：`ValueError: window_config 缺少字段 fps`（M7 四键 vs W2 五键）——由顶层五键映射解决后，`check_window_bounds` 对真实 `window_id` 直接通过；
- 原始 M7 直接跑 `check_qualification` **全部拒绝**，首个拒绝原因是：
  - B/A1/旧窗：`域 D2 状态非法：pending（仅允许 valid/degraded/missing/config_not_ready/diagnostic_only）`；
  - C7/未配置区域早退：`域 D1 状态非法：not_applicable ...`（因为 adapter 未执行时 M7 把 7 域全标 `not_applicable`）。

进一步对照 `identity.py` 全部规则，发现**仅靠改字段名映射无法在不篡改事实的前提下通过旧 `check_qualification`**，必须在 P1 对 `identity.py` 做**严格按 `schema_version` 隔离的版本化交换分支**（旧 v0.3 分支代码路径保持逐字不变，保证 W2 原 76 项服务端测试与旧 fixture 行为零回归）：

1. **保留 M7 语义，不把 `pending` 伪装成 `config_not_ready` 或 `valid`**：
   - `EXCHANGE_DIM_STATES = ("valid", "degraded", "missing", "not_applicable", "config_not_ready", "diagnostic_only", "pending", "not_evaluated")`。
   - `pending` 仅允许用于 `D2`/`D5`（当 `sets_status="evaluated"`），强制 `inmv is None`、`final_scoring_eligible is False`；**允许**它们像真实 M7 一样出现在 `V`（`raw_gate_eligible=true`）并拥有 adapter 原始层 `scoring_eligible=true`（这是对旧规则 L303/L311 的版本化替代，不改旧规则）。
2. **`not_applicable` 只在真实结构不适用时允许**：`sets_status="evaluated"` 且 `dim ∉ A`、`dim ∉ V`、`dim ∉ V_score`、`inmv is None`、`local_eligible is False`（实测 A1 的 D6 符合）。在 `sets_status="not_evaluated"` 时不允许用 `not_applicable` 冒充已评估不适用（映射成 `not_evaluated`）。
3. **保留三层资格而不是用旧单层假设覆盖**：
   - `local_eligible`、`scoring_eligible` 为严格布尔；额外要求 `scoring_eligible_known`、`raw_gate_eligible`、`final_scoring_eligible` 均为严格布尔。
   - `dim ∈ V` ⇒ `raw_gate_eligible is True` 且 `scoring_eligible is True`（本轮 8 场景实测全部成立，作为交换不变量保留；P1 测试若发现上游新分支例外须回会签而不是静默放宽）；`dim ∈ V_score` ⇒ `final_scoring_eligible is True` 且 `inmv` 为 0–100 有限数。`dim ∉ V` ⇒ `raw_gate_eligible is False`；`dim ∉ V_score` ⇒ `final_scoring_eligible is False`（`not_evaluated` 时集合为 null，直接强制三者 raw/final 标志 false）。
   - `degraded` ⇒ `scoring_eligible is False`、`dim ∉ V`、`local_eligible is True`（对齐 M4 降级不入 V）；`missing`/`config_not_ready` ⇒ `dim ∉ V_score`（并保留 `inmv is None`）；`not_applicable` 规则见上。
   - 相比旧 L303 的一刀切（`config_not_ready` 必配 `scoring_eligible=false`），交换分支允许 `config_not_ready` 保留 adapter 原始层 `scoring_eligible` 原值（实测 A1 D3 `config_not_ready` 而 adapter `scoring_eligible=true`），因为**真正决定能否进入候选聚合的是 `V_score`/`final_scoring_eligible` 与当前 `candidate_score_releasable`**，原始层标志如实保留。
4. **集合校验分支**：
   - 交换记录禁止 `detail_missing=True`（若键出现必须为 false，规范要求省略）；
   - `sets_status="evaluated"`：`A/V/V_score/critical` 都必须是字符串列表、无重复、成员仅 D1–D7，且 `V_score ⊆ V ⊆ A`、`critical ⊆ A`；
   - `sets_status="not_evaluated"`：`A/V/V_score/critical` **必须全部为 `null`**，且 `status ∈ {"not_evaluable","fault"}`、`m7_disposition ∈ {"current_not_evaluable","current_fault"}`；此时不得判“V=0 个有效域”，UI 依 `setsStatus` 显示“未评估”。由于 Writer 拒写 `illegal_config`（`region_config_missing`/`config_invalid`），`not_evaluated` 落盘主要对应合法静态配置下的窗口级 `raw_gate_state="fault"`（如 A1b）。
5. **`candidate_met` 与 `status` 组合**：磁盘合法记录 `status ∈ {ok, not_evaluable}` 时允许 `final_qualification == "candidate_met"`（因为 `final_qualification` 是 M6 确认前的上游资格判断，M5/M6 后续打断时 `status` 会变 `not_evaluable` 而当前候选值仍 null）；`status == "fault"` 禁止 `candidate_met`。若 `final_qualification == "candidate_met"`，要求 `coverage.min_valid_domains` 为严格整数且 `≥4`、`|V_score| ≥ min_valid_domains`、`critical ⊆ V_score`（这些在 `sets_status="evaluated"` 下核验；`status="ok"` 必有 `sets_status="evaluated"`）。
6. **D8 包装修正**：交换 `diagnostics` 每项显式带 `state: "diagnostic_only"` 与 `inmv: null`，因此通过 `state` 词表检查；`D8` 不要求双资格（沿用 L293–294 对 D8 跳过资格检查的做法），且 `D8` 不得出现在任何 `domain_sets` 集合。
7. **`status == "fault"` 的 `quality.usable` 与 `last_valid` 说明**：实测 C7/A1b `quality.usable` 可为 true、`last_valid_frame` 可为 19（fault 是门控/增长基线异常而非所有观测帧无效）。合同不强迫业务 fault 的 `usable` 改为 false（保持上游真实值），前端按 `status` 为 fault 渲染故障视觉态、按 `local_eligible` 决定局部指标是否展示。

---

## 8. C06 查询、HTTP 状态与历史兼容合同

### 8.1 保留的 W2 七端点与查询参数（不新增写端点、不建第二服务器）

以下端点与查询参数风格保持 `app.py` 现状（所有结果端点必须带 `session_id`、`zone_id`、`scope`，查询参数均拒绝重复键——`app.py` L108–113 `dup` 参数返回 400）：

| 端点 | 参数（查询字符串风格） | 响应主体（现有实现 + 本合同补充） | 异常 HTTP 码 |
| --- | --- | --- | --- |
| `GET /sessions`（及 `/api/sessions`） | 无必填参数 | `200 {"status":"ok","sessions":[manifest session 对象...]}`（含 `session_id`、`zones`、`scopes` 各 scope 的 `scope_id/config_version/rules_config_version/window_config` 及附加 `bundle`/`zones`；不暴露内部磁盘绝对路径） | 500（manifest 损坏时 reload 失败状态） |
| `GET /zones` | `session_id` 必填；`scope` 可选 | `200 {"status":"ok","identity":{"session_id","scope"},"scope_identity":...或 null,"zones":[zone_id 字符串...]}`（实际代码返回 zone_id 字符串数组，以 `app.py` L188–194 为准） | 400 参数非法；404 未知 session / 未知 scope / scope 未绑定该 session |
| `GET /result/latest` | `session_id`、`zone_id`、`scope` 必填；`snapshot` 可选 | 有窗口：`200` 完整窗口交换载荷（原样透传，含 `session_id/zone_id/window_id/status/scope_id/window_config` 等，无单独 `identity` 包装——前端按载荷自身字段核验）；无已提交窗口：`200 {"status":"no_data","identity":{"session_id","zone_id","scope"},"scope_identity":{...},"detail":...}` | 400；404 未知 session/zone/scope 或跨会话借用；409（见 8.3）；500（冲突或序列不可用错误） |
| `GET /result/window` | `session_id`、`zone_id`、`scope`、`index` 必填；`snapshot` 可选 | `200` 指定 `index` 的最新已提交 `revision` 窗口载荷（即使历史目录存在低 rev 旧文件，也只返回最高已提交 revision） | 400（index 非整数/负数/超范围、参数缺失）；404（**未知** index 或无已提交窗口且非高 rev 删除不可用）；409（高 revision 已提交后缺失导致 unavailable，或 snapshot 不含该 index/内容已修订）；500（同 rev 冲突/内容哈希不符） |
| `GET /series` | `session_id`、`zone_id`、`scope`、`metric` 必填；`from`、`to`、`offset`、`limit`、`snapshot` 可选 | `200` 结构见 8.3：`{status:"ok", identity:{session_id,zone_id,scope,metric,from,to}, scope_identity, snapshot, snapshot_points, metric_origin, total, offset, limit, points}` | 400（metric 不在白名单、from>to、from/to 超界、offset/limit 非法）；404 目标未登记；409（token 失效/身份不符、序列 unavailable）；500（序列冲突）；413（单快照超 32MiB 字节预算） |
| `GET /quality/latest` | `session_id`、`zone_id`、`scope` 必填；`snapshot` 可选 | 有窗口：`200 {"status":"ok","identity":{...},"scope_identity":{...},"window_id":...,"window_status":<窗口业务status，可为 ok/not_evaluable/fault>,"quality":<quality 对象>,"quality_reason":calib.reason 或 null}`；无窗口：`200 status="no_data"` 包 | 同 `result/latest`（注意 `quality.calibration.reason` 在实测 M7 calibration 对象中未产 `reason` 键，故 `quality_reason` 常为 null；真实标定原因查看 `quality.calibration` 其它键与窗口 `metrics[].reasons.quality`，UI 如实处理 null） |
| `GET /health` | 无 | `200 {"status":"ok", "data_dir_ok":..., "sessions":..., "zones":..., "windows":..., "corrupted_files":..., "conflicted_windows":..., "unavailable_windows":..., "superseded_files":..., "last_reload_ok":..., "last_reload_error":..., snapshot stats..., "uptime_s":...}`。P1 交换扩展可加 `ledger_ok` / `uncommitted_orphans` / `ledger_partial_tail_ignored` 字段（保留原键不变） | 仅服务进程本身无法响应时连接失败；`health` 的 `status:"ok"` 表示 HTTP 进程存活，**数据健康必须看 `data_dir_ok` 与 `last_reload_ok` 等字段** |

### 8.2 200 业务 `fault` 与 HTTP 5xx 的严格分离（及前端判据）

| 类型 | HTTP 码 | 响应体特征 | 产生场景 | 前端处理 |
| --- | --- | --- | --- | --- |
| **合法当前业务 fault** | `200` | 完整窗口载荷：`status: "fault"`，**有 `session_id`、`window_id`、`zone_id`**（及 `scope_id`、`m7` 证据） | Writer 合法写入的 `m7_disposition="current_fault"` 当前窗口结果，经 `/result/latest` 或 `/result/window` 查询命中 | `httpProvider.getJson` L152–158 已按 `body.session_id/window_id` 是否存在区分 → 不抛 `ServiceError`，进入 `mapWindow` 得 `status="fault"`，UI 渲染四态之“系统故障/窗口业务故障”，候选分值与等级为 null，质量/原因可展开。它不是“加载失败” |
| **HTTP 服务/仓储错误** | `4xx` / `5xx`（500/503 等） | `{ "status": "fault", "detail": "...", "at": <Unix秒> }`（**无 `session_id`/`window_id`**） | 同 revision 不同内容冲突、账本损坏/已提交文件哈希不符、目录不可读、manifest 非法（500）；序列或目标窗口高 rev 被删不可用、快照不匹配（409）；参数非法（400）；未登记资源（404）；并发超上限（503） | `httpProvider.getJson` 先检查 `!resp.ok` 抛 `ServiceError(message, status)`（L148–151），不会误入 `mapWindow`；页面显示可见错误态，**禁止回退 fixture、禁止用上一次结果冒充当前**，保持 `/health` 连接状态独立展示 |

> 注意 v0.3 §三表格把 `fault` 描述为“结果文件损坏/解析失败”，而 W2 实际实现已把文件损坏/解析失败隔离为仓储异常（500 或在 Exchange 模式账本保护下 409/500），并把 `status:"fault"` 留给 M7 合法窗口故障载荷。本合同按**已验收 W2 实际源码**明确：200 `status:"fault"` = 合法窗口级业务故障；文件损坏/服务故障 = HTTP 4xx/5xx。

### 8.3 快照冻结、分页、修订水位与 409/400/404/5xx 精确规则（吸收 J3 与补充 X）

1. **`/series` 排序、时间筛选与分页**：
   - 按 `window_id.index` **降序**（`repository.py` L669）；`offset` 默认 0、`limit` 默认 100、范围 `1..500`，`offset ≤ 1,000,000`（`validate.py` L100–110）。
   - `from` / `to` 是**视频相对秒**筛选边界（作用于点的 `start_ts`：`st >= from`、`st <= to`；`start_ts` 为 null 的点在有 `from`/`to` 筛选时不满足条件，`start_ts=0` 合法不排除——`app.py` L346–354 已正确处理 `0`）。`from > to` 返回 400。
   - 序列点结构（`app.py` L41–71 `_series_point`）：`{index, revision, start_ts, end_ts, generated_at, status, value, headcount, peak_density}`；`csi`/`level` 时 `value` 恒 null。
2. **允许新增两个候选 series metric 与既有 metric 规则**：
   - `app.py` `SERIES_METRICS` 保留现有 `("headcount", "peak_density", "csi", "level", "D1".."D8")` 全部成员，并**追加 `"csi_base_candidate"`、`"csi_adjusted_candidate"`**（共 14 个）。
   - 对 **Exchange 载荷**的 `points` 取值与 `metric_origin`（在 `app.py` `_series_point` 按 `schema_version` 分支，旧 fixture 分支逐字不动）：

| 查询 `metric` | 交换记录点 `value` 来源 | `metric_origin` | 其他点字段（`headcount` / `peak_density`） |
| --- | --- | --- | --- |
| `csi` / `level` | **恒 `null`**（正式评分未开通，正式 series 恒 null） | `"contract"`（沿用） | `headcount` 恒 null；`peak_density` 可附真实 D1 峰值（同下，作辅助字段但 chart 主值看 `value`） |
| `csi_base_candidate` / `csi_adjusted_candidate` | `payload["aggregation"][metric]`（非当前发布窗已为 null，点值为 null 形成断点而非 0） | **`"candidate_aggregate"`**（新标签，明确候选聚合来源） | 同上 |
| `peak_density` | **真实 D1 峰值** `metrics[dim=D1].raw.peak_per_m2`（非 `counts.peak_density` 旧合成值）；仅当数值有限且 `local_eligible` true 时给值，否则 null | **`"m7_raw_d1_peak"`**（新标签，区别于旧 `"synthetic_extension"`） | 点顶层 `headcount` 恒 null；`peak_density` 与该值一致 |
| `headcount` | **恒 `null`**（无真实人数来源；不通过密度×面积推算） | `"m7_unproduced_headcount"` 或沿用并如实置 null（建议新标签明确来源非合成演示，Web 会签确认具体字符串后冻结） | `headcount` 恒 null |
| `D1`–`D7` | 对应 `metrics[dim].inmv`（0–100 候选域分；D2/D5 pending 与缺失时 null） | `"contract"`（INMV 候选域分） | 同上 |
| `D8` | **恒 `null`**（D8 `diagnostic_only` 无 INMV，禁止拿趋势标签数值化） | `"contract"` | 同上 |

   - 前端 `mapPoint` 目前只映射 `headcount`/`peakDensity`（`httpMapping.ts` L467–490）：Web P1 若要在历史趋势图展示 `csi_base_candidate`/`csi_adjusted_candidate` 或通用 `value`，在 `httpProvider.seriesPoints` 放开 `metric` 参数（当前 L454/L498 **硬编码 `metric=headcount`**，参数化时必须同步把 L498 断言改为 `ident.metric !== metric`）并让 `mapPoint`/趋势 ViewModel 携带 `value` 与 `metricOrigin`（按需最小改 `domain.ts` 类型与历史卡片，列入 Web P1 白名单建议）。**候选等级（`level_candidate`）不转成数值趋势**（不开放 `level` 数值化，也不新增 level 数值 metric）。
3. **冻结快照语义（保留并精确表述）**：
   - 首次不带 `snapshot` 的 `/series`：在 `series_view` 同一把锁下检查序列 `conflicted`/`unavailable`（有则分别 500/409）并冻结**当前过滤后**所有点的 `{index, revision, content_hash, point}` 深拷贝，返回新 `snapshot` token（32 位 hex）。
   - 续页带 `snapshot`：`snapshots.resolve` 检查 token 存在（否则 **409**）且 `SeriesIdentity(session_id, zone_id, scope, metric, from, to)` 完全相等（`offset/limit` **不属于** token 身份），再切 `snap.points[offset:offset+limit]`。响应回显 `total = snapshot_points`、相同 token、相同 `identity`。
   - **新合法 revision 或新窗口插入，本身不导致旧快照续页 409**：续页返回的是冻结成员与冻结点值（成员集合、每点内容指纹与 `value` 均不变）。
   - **会触发 409/5xx 的情况（按现有源码执行顺序说明）**：
     - `/series` 每次先查当前**整条序列**的 `problems`（`app.py` L332–344）：当前序列存在任何已知冲突窗口 → **500**，存在已知 `unavailable`（高 rev 缺失）窗口 → **409**（即使这些窗口不在旧冻结点内也会先触发，因现有实现查的是当前序列；该行为保留并在测试明确）；
     - 无上述序列异常时，token 不存在/过期（TTL 默认 300s）/身份或 `metric/from/to` 不匹配 → **409**；
     - 非分页 `/result/latest` 带 `snapshot`：token 适用范围不符（session/zone/scope 不同）或冻结视图为空 → **409**；冻结最新点 `content_hash` 与当前最新 `rec.content_hash` 不同（该窗口已修订）→ **409**（`app.py` L301–302）；
     - `/result/window` 带 `snapshot`：先查 token 适用范围（不符 409），再查 `index` 是否在 `snap.points`（不在 **409**，即使该窗口在现行目录中存在或不存在——**409 先于 404**），再核 `pt.content_hash == rec.content_hash`（不符 **409**，`app.py` L223/L301）；
     - `/result/latest` 无数据但带非空冻结快照 token：`_check_no_data_snapshot` 返回 **409**（原非空冻结视图变成无数据 → 结果不可用，不冒充合法 no_data）；只有冻结视图本就为空的合法空快照才继续返回 200 `no_data`（`app.py` L152–165）。
   - **`/result/window` 不携带 snapshot 时**：未知 `index`（含从未提交过的 index、未提交孤儿文件 index）→ **404**；该 index 曾提交更高 revision 但文件缺失/损坏 → **409**；冲突 → **500**。这就是“合法无结果窗口/未知窗口（404 或作用域级 200 no_data）”与“历史已提交结果被删不可用（409）”的严格区别。
4. **前端共享水位与一次重试（保留 W2 主体）**：
   - `httpProvider.ts` 的 `windowRevWatermark` 以 `(session, zone, scope, index)` 为键，跨 `fetchWindow` 与 `seriesPoints` 共享；低于已见 revision 的点一律拒绝，绝不回退。
   - `seriesPoints` 分页过程中把观察到的 revision 写入局部 `pendingWm`，整次分页结束后再与全局共享水位做最终对账（L577–592），发现任何窗口在分页期间已被更高 revision 推进 → **整次拒绝、不部分提交、不污染水位**。
   - 遇到 409 时保留现有 `retried` 标志**仅重试一次**（清空局部累计、token 置空重查首屏）；第二次仍失败或任意非 409 错误直接抛 `ServiceError`/错误给页面展示，**绝不回退 fixture**。若 P1 进一步收窄 `isConflict` 仅对快照相关 409 重试（避免对已删除不可用 409 做无意义重查），属于 Web 内部安全收紧，需在测试中保持“一次重试上限”不变。

### 8.4 旧 W2 合成 fixture 与新交换记录的兼容（J2）

- **旧 fixture 模式不追溯废除**：`code/web/fixtures/server-data` 下既有合成文件（含 `status:"no_data"`、`detail_missing:true`、`config_version` 旧标签、`window_config` 五键但旧 `scope` 无 `bundle`）保持现有加载与断言结果。W2 原服务端 76 项测试与前端 Vitest 既有断言不得通过删改期望来“放行”。
- **目录模式明确区分**：
  - `Repository` 对 manifest 中**不含 `bundle`** 的旧 scope 及无账本依赖的旧数据目录沿用原扫描逻辑；
  - 含 `bundle` 的 scope / Exchange 模式目录启用账本核验、五字段+`m7` 核验与交换版 `check_qualification`。
  - 同一 `data_dir` 若同时放旧合成 fixture 与真实 consume 交换文件，易混淆数据来源与作用域；P1 联调建议**使用独立的数据目录**装载 `ExplainContext.consume` 产物，测试中也分目录断言（旧 fixture 测试目录与新集成测试目录分离），如需同目录混跑则必须逐 scope 绑定模式（manifest `bundle` 有无）且禁止同 `(session,zone,scope)` 混写两种 schema 来源。

---

## 9. C07 四态表达与人工核查提示合同

### 9.1 四态视觉与数据语义分离

- 四态为 `ok`（正常候选评估，含合法 partial 与等级 pending）、`not_evaluable`（不可评估）、`no_data`（暂无已提交结果窗口）、`fault`（窗口业务故障）。`status` 只表达数据/评估/服务可用性，**不表达人群风险等级**；人群候选等级只看候选等级字段，正式 `level` 恒 null。
- 前端四态必须四种视觉样式分离：`not_evaluable` 不得渲染成绿色正常或 0 分；`fault`（HTTP 200 业务 fault）展示故障态与原因，候选当前分值/等级区域显示 null 占位。
- `no_data` **不补 0、不继承最近窗口指标/人数/集合/等级/人工核查提示**；最近可用窗口若作为参考展示，必须明确标为“历史参考（非当前窗口）”且数值不得填入当前 KPI。磁盘不存在 `no_data` 文件，因此不存在 `no_data` 窗口伪造 `last_valid` 或文件哈希的问题；服务 200 `no_data` 响应不含伪造 `window_id`（现有 `app.py` 响应无 `window_id` 键，`isEmptyPayload` 已据此区分）。
- **degraded**：`local_eligible=true`、`scoring_eligible=false`、不进 `V`；raw 降级下界值可展示并标注降级原因（如 `partial_exclusion`），INMV 为 null（不进 `V_score`）。C06 D1 degraded 实测即满足该组合（降级下界值与 null INMV 可并存）。
- **真实 0 / null / unknown / 空集合**前端区分表（含实测锚点）：

| 形态 | 含义 | 本轮实测锚点 | 前端必须渲染为 |
| --- | --- | --- | --- |
| 数值 `0` / `0.0` | 真实计算结果为零或截断到参考下界 | A1 `D1.inmv = 0.0`（`peak=0.122449` 低于参考下界 0.2，M3 clip 后为 0.0）；B D5 `resultant_R = 0.0`（`samples=30`）；`quality` 覆盖 `0.0` 合法零 | `0`（或 `0.0%` 等对应单位，INMV 标 0 分候选域值）——**绝不渲染成 `—`** |
| `null`（值类字段） | 该值未产生/不可评估/不适用 | A1 候选 `csi_base_candidate=null`、`level_candidate=null`；B 未确认 `confirmed_level_candidate=null`；B 默认 D7 `raw.median_lower_bound_s=null`；未生产 `counts.headcount=null` | `—` / “未产生” / “null（附相邻原因）”，**绝不补 0** |
| `unknown`（未知/不可判定） | 集合或资格未评估/不可得（与空集区分） | `sets_status="not_evaluated"` 时 `domain_sets` 全 null；`local_eligible=false` 且早退未评估 | “未评估 / 未知”，显示 `setsStatus` 说明，**不显示“有效域 0 个”**（集合计数徽标显示“—”而非 `0`） |
| 空数组 `[]` | **已评估且确无成员**（或确无原因/无触发） | `aggregation.not_aggregated_reasons = []`（B 聚合成功）；`metrics` 中评估后的 `domain_sets`（在 `sets_status="evaluated"` 下若为空） | 空集合如实显示（如“0（已评估空集）”），不与 `null`/未评估混淆；`not_aggregated_reasons=[]` 显示无未聚合原因 |
| 历史 `detail_missing` / `last_known_level` | 历史明细缺失回放（仅旧 fixture）或跟踪器历史快照 | 旧 W2 fixture `detail_missing:true`；`06_old_window` 的 `last_known_level` | 明确标“历史回放/历史最后已知（可能已过期）”，不冒充当前资格或当前等级 |

### 9.2 人工核查提示：两类分开与不可反推纪律

1. **机制 3 独立人工核查提示**（本合同主控）：来源是 M7 `human_review.evidence_checked` 与 `human_review.recommended`，表达“存在经核验的可靠 D1 高密度异常证据，建议人工核查”。它与普通候选等级确认**相互独立**：`level_block.confirmation.state == "pending"` 或 `level_block.level_candidate` 尚非 confirmed 时仍可提示（实测 B：`confirmation.state="pending"`, `level_candidate="caution"`, `confirmed_level_candidate=null`，而 `human_review` 双 true）。
2. **普通 M6 候选等级人工确认建议**：来自 `human_review.level_confirmation_recommended`（M7 已要求 `M6 human_review_recommended is True` 且 `current_ok`），单独文案/入口标注“候选等级已确认，建议人工确认”，**不得**混入机制 3 的“高密度即时核查”证据展示，也不得用其替代机制 3 提示。
3. **绝对禁止**：从候选综合分值（`csi_base_candidate`/`csi_adjusted_candidate`）或候选等级（`level_candidate`/`confirmed_level_candidate` 为 high/caution）反向生成机制 3 提示；从 `debug_evidence` 提升提示；从 `last_known_level` 生成当前提示。

### 9.3 可信机制 3 提示的完整条件（Web 展示前独立复核）

M7 在 `_verify_mechanism3`（L604–726）已做同源与触发核验并计算双布尔；**Web 端不能盲信双布尔**，无论服务端还是前端显示前必须再次独立满足以下全部条件（任一不满足 → 不显示机制 3 提示，并可显示“已抑制人工核查提示”及对应原因码）：

| 序号 | 复核项 | 精确判据（字段均在交换包络/顶层与 `m7` 交叉核对过） |
| --- | --- | --- |
| 1 | 上游双布尔 | `human_review.evidence_checked is True` **且** `human_review.recommended is True`（严格布尔 `=== true`） |
| 2 | 合法窗口与状态 | 顶层 `status ∈ {"ok", "not_evaluable"}`（排除 `fault`、`no_data`）；`raw_gate_state` 非 `"fault"`；`m7_disposition`（若读取）为 `"current_ok"` 或 `"current_not_evaluable"`；顶层与 `m7` 的 `session_id/zone_id/scope_id/window_id` 一致且通过身份回显核验 |
| 3 | 无拒绝/旧窗/水位拒绝 | `evaluation_state !== "rejected"`（旧窗 `rejected` 已禁入盘；此处双保险拒绝一切携带 rejected 评估态的载荷）；`m7` 的对应身份与顶层一致 |
| 4 | D1 原始资格已知且为真 | D1 条目中 `scoring_eligible_known === true` **且** `scoring_eligible === true`（原始层资格，不是 final）；不得用 `local_eligible` 替代此项 |
| 5 | D1 ∈ V 且原始门控标志一致 | `sets_status === "evaluated"` 且 `domain_sets.V` 包含 `"D1"`，**且** D1 条目 `raw_gate_eligible === true`（两者必须一致同时成立，禁止把 `D1∈V` 或 `scoring_eligible` 用 OR 替代）；**不要求** `D1 ∈ V_score`，**不要求** `D1.inmv` 非 null |
| 6 | D1 峰值物理有效 | `D1.raw.peak_per_m2` 为 `number`、有限（`Number.isFinite`）且 **`>= 0`**（负峰值一律抑制，修补现 `httpMapping.ts` L447 未查负值的缺口）；单位按 `人/m²` 语义标注 |
| 7 | D1 非降级且局部旁证如实 | D1 不满足降级入 V（规则 5 的 `D1∈V` 已排除 degraded）；`local_eligible` **仅作旁证展示**（v3.47 K4），不单独作为可信提示判据（若 `local_eligible===true` 可标“局部值可展示”，若为 false 而其余资格在边缘场景成立时提示区如实并列局部旁证状态，但不得反向推断 D1 异常） |
| 8 | 全局质量与标定严格合格 | `quality.usable === true`（严格 true，缺失/null/false 全抑制）；`quality.calibration` 是非空对象且 `quality.calibration.valid === true`（严格 true）；若 `quality.calibration` 含 `binding_mismatch` 键且 `=== true`（如 `bound=false` 合成污染实测 `B2` 的 `binding_mismatch:true`），视为绑定污染**额外抑制** |
| 9 | 覆盖率在 [0,1] 且达真实共享门槛 | `quality.valid_frame_coverage` 为有限数值，**`0 <= cov <= 1`**（补上现 `httpMapping.ts` L425 未查 `cov <= 1` 的缺口），且 `cov >= coverage_min`；`coverage_min` 必须取自**已核验的登记 `scope_identity.window_config.coverage_min`**（且与载荷顶层 `window_config.coverage_min` 数值相等，`httpProvider` 已传 `metaOf(scope).windowConfig.coverage_min`，仍需核响应 `window_config` 与 `scope_identity` 一致） |
| 10 | 分支政策一致（不重算分数） | B2 保守策略下 M7 已给 `recommended=false`（条件 1 拦截）；Web 不再根据 `mechanism3.fired` 自行把 false 改 true。若未来会签开放 B2 或新分支，必须另起合同版本并经双方确认 |

**各场景预期**（均与本轮实测一致）：
- **A1/A2 正例**：`status=not_evaluable`、全局质量合格、`D1∈V` 且 `scoring_eligible=true`、`usable=true`、`calibration.valid=true`、`coverage` 达标、M4 `critical_domain_not_valid` 双真提示 → **保留并展示独立人工核查提示**（M6 `interrupted` 不吞提示），同时候选综合分与当前等级为 null，候选评分标签显示“不可聚合/未评分”，D1 原始峰值及可用原始指标正常展示。
- **A1/A2 低覆盖率 / 全局质量不合格 / 标定无效反例**：即使有人篡改或构造双真 `human_review`（Writer 正常路径不会产生，但 Web 仍须独立防御），只要 `cov < coverage_min` 或 `usable !== true` 或 `calibration.valid !== true`，一律**抑制提示**。测试必须包含“全局合格局部缺失 + 覆盖率低于门槛”的组合反例（v3.47 对报告 J4 写反的更正）。
- **B 正例**：普通等级 `pending`（首窗 counter=1）仍可表达机制 3 提示；`density_hint` 为 null 不影响（B 实测 hint 为 null 而 recommended=true）。
- **B2 保守提示**：`|V|=3` 原始有效域不足、`fired=true` 但 `density_hint=null`、M7 `evidence_checked=true, recommended=false` → **不显示机制 3 提示**；`pending_fields`/详情注明“B2 型提示发布策略 PENDING，保守不发布”。B2 当前候选规则独立：`status=not_evaluable` 且当前候选分/等级全 null。
- **fault / no_data / 旧窗 / 降级 / 未知质量 / 标定失败**：全部抑制机制 3 提示（C4/C5/C6/旧窗实测 `recommended` 已为 false，Web 规则再加一层防线）。
- **无污染/管理处置扩展**：提示 UI 文案仅为“建议人工核查”，不输出具体人流管控调度指令，不冒充正式风险等级。

---

## 10. C08 配合 Web 边界会签

### 10.1 生产侧承诺（不制造身份、修订与配置混乱）

黄生产侧与 Writer 保证：
1. **身份唯一且不冲突**：同一 `(session_id, zone_id, scope_id, index)` 只对应一个当前已提交 `revision`；同一 `revision` 的字节内容全局唯一（重试复用首次 `generated_at` 与字节，绝不产生同 rev 双内容）；绝不产生两个不同内容却同 `config_version` 的 bundle，也不产生同 `scope_id` 不同三配置或不同 `bundle` 的 manifest 条目。
2. **载荷不自相矛盾、不重复配置**：`window_config` 五字段固定且 `fps` 与顶层一致；`rules_config_version` 恒非空并与 manifest 一致；静态身份完整块只放 `m7.config_identity` 一份（不复制第二份顶层 `config_identity`）；内嵌 `m7` 与平面映射视图经一致性强校验；`publishable` 仅为透传兼容字段。
3. **只写合法当前结果**：绝不写 `no_data` 磁盘文件、绝不写 `stale_rejected`/`illegal_config`/未登记区域/身份错配产物；不向结果目录写入半写 `.json`、符号链接、非普通文件或超容量文件；目录和账本到达 W2 上限即明确停写并报告。
4. **修订与恢复有序**：单 Writer 串行提交；先登记 manifest 再写窗口文件最后 fsync 账本；高 revision 正常推进，低 revision 拒绝；冲突闩锁不被低内容偷偷解除；重启从持久账本恢复水位。`generated_at` 不冒充修订号，也不因重试随意变动。

### 10.2 Web 负责的既有准入债务（v3.41 + v3.47 C08）

以下由 **Web Agent 在 P1 负责实施与测试**，黄不修改 Web 代码。现状源码问题已核实：

- **现状 1（`appStore.ts` L123–152）**：`selectScopeSerial` 在 `await provider.selectScope(sid, scopeId)` 后，若发现选择已作废（`seq !== scopeSelectSeq` 或 session 已变），执行 `await provider.selectScope(sid, before)` 的**事后补偿写**，并用 `try/catch` **吞掉恢复异常**。在旧 S1 迟到、作废无合法恢复目标、恢复本身失败或半旧请求并发时，仍可能污染 provider 持久选择或造成不可控交错。
- **现状 2（`httpProvider.ts` L94–131）**：`scopeOf(sessionId)` 是**读方法却带写副作用**（L99 `this.scopeBySession.set(sessionId, scopes[0])`）；`selectScope` 在 `await this.listScopes(sessionId)` 后写入 `scopeBySession`，缺少“验证与提交之间无其他选择插入”的原子同步提交原语；`currentScope()` 调用 `scopeOf` 也会间接触发写入。
- **现状 3（v3.41 同名会话往返残余）**：`selectSession` L73 对相同 `sessionId` 直接 return；旧 S1 的异步 `resolveScope` 虽检查 `gen === epoch` 与 `currentSessionId`，但 `provider.scopeBySession` 的异步写入与 `httpProvider` 的读取缓存（`scopesBySession`）在同名 `S1→S2→新S1` 往返中缺少统一单调“会话代次令牌”保护；请求发起期间在 `selectScope` 串行链提交前启动的“半旧请求”（新 epoch 但 provider 仍是旧 scope）依赖提交后 `epoch += 1` 补救，若请求在提交前读取并使用了变化中的 provider scope 仍可能错配。

**Web P1 合同要求（允许满足语义的等效实现，不强制全文件重构）**：
1. **无副作用验证 + 唯一最新代次同步提交（或等效隔离）**：
   - Provider 增加纯验证方法（如 `validateScope(sessionId, scopeId): Promise<void>`，**不修改** `scopeBySession`、不调用会写缓存的 `scopeOf`）与**同步原子提交方法**（如 `commitScope(sessionId, scopeId): void`，只做一次内存写入 `scopeBySession.set` 并更新 `currentScope` 视图，内部无 `await`）。
   - `appStore` 在串行链内：先重断言 `seq === scopeSelectSeq && state.currentSessionId === sid` 与统一选择代次 `selEpoch`；调用无副作用 `validateScope`；`await` 返回后**立即**在同步代码段内再次检查全部代次/会话令牌，若有效则同步调用 `commitScope` 并同步提交 `state.currentScopeId`、同步推进 `epoch`（使切换窗口内启动的半旧请求 `isStale` 为 true）——**整个提交段不含 `await`**。
   - **消除事后补偿写**：不再出现“先写入作废身份，再 `selectScope(before)` 恢复”的流程，因此也不存在“恢复失败被吞”问题。若 Web 采用等效隔离（如每次请求显式传入不可变 `{sessionId, scopeId, selectionToken}` 固定作用域快照，完全不依赖可变的全局 `scopeOf` 隐式状态），也视为满足，但须提供同等或更强反例证明。
2. **统一会话/区域/scope 代次与读取令牌**：
   - 所有 `init / resolveScope / selectSession / selectScope / selectZone` 共享单调递增 `epoch`（或独立但互相绑定的 `selectionEpoch` + `sessionToken`），同名会话往返 `S1 → S2 → S1` 也必须产生**不同**的会话代次令牌（不能只比字符串 `sessionId`）。
   - `scopeOf` 的“首次默认选择”写副作用从请求读取路径剥离（提供纯读取 `peekScope` 或在初始化/提交阶段一次性确定默认 scope），保证请求读取作用域是无副作用操作。
   - 每次数据请求在**发起瞬间**固定 `{sessionId, zoneId, scopeId, gen}` 快照用于 URL 拼接与响应回显比对；响应落地时同时检查本请求 `RequestGuard.isStale(gen)`（含全局 `epoch` 未变）、`sessionId`/`zoneId`/`scopeId` 与当前选择快照一致，才允许写入 UI。
   - 保留已验收的 `windowRevWatermark` 共享水位主体与分页结束最终对账（`httpProvider` L577–592），不因 scope 守卫改造而回退。
3. **Web 侧明确白名单文件建议（互不越过黄边界）**：
   - `code/web/frontend/src/state/appStore.ts`
   - `code/web/frontend/src/providers/httpProvider.ts`
   - `code/web/frontend/src/providers/types.ts`（若 `DataProvider` 接口增 `validateScope`/`commitScope`）
   - `code/web/frontend/src/providers/fixtureProvider.ts`（同步实现接口新方法以保持 fixture 模式类型通过，不改变 fixture 数据语义）
   - 直接对应的现有/新增前端守卫测试文件（`code/web/frontend/src/__tests__/` 下相关 provider/store 测试）。

### 10.3 双方共同确定的端到端反例（设计层共认，P1 联合执行）

| 反例编号 | 构造方式（真实产物或真实请求交错） | 期望共同结果（双方任何一端未满足即联合 FAIL） |
| --- | --- | --- |
| X-C08-1：旧 S1 迟到成功 | 可控 deferred：发起 S1 的 scope 验证/选择，未回前切到 S2（或切到新 `scopeB`），随后旧 S1 deferred 成功返回 | provider 与 `appStore` 最终 `currentSessionId`/`currentScopeId` 一致为最新选择；**无**补偿写调用，无旧 scope 短暂成为有效身份；在途窗口请求只接受新 scope 响应 |
| X-C08-2：旧 S1 迟到失败 / 验证拒绝 | 同上，但旧 S1 的 `listScopes`/`validateScope` reject 或 `scopeId` 不属于该会话 | 旧失败不清空新选择的 `currentScopeId`，不写 `scopeBySession`；新选择正常展示；错误只归属其发起代次 |
| X-C08-3：作废后恢复目标本身失效 / 无恢复依赖 | 旧选择已作废，其 `before` scope 在目录中已不可用或模拟原补偿写抛错 | 由于合同已**取消事后补偿写**，作废选择在提交前被拦截，根本不发起恢复调用；即使模拟底层网络/存储错误也不吞异常造成半提交（store 与 provider 始终一致，或一致地停在已确认旧状态并显式报错） |
| X-C08-4：切换窗口内的半旧请求 | 在 `selectScope` 的异步验证阶段（provider 尚未提交新 scope）发起窗口请求 `R`；随后新 scope 同步提交；再令 `R` 返回 | 提交时全局 `epoch` 前移，`R` 的 `RequestGuard` 判 stale，落地被丢弃；即便 `R` 成功返回 HTTP 200，也绝不把旧 scope 数据写进当前 UI |
| X-C08-5：真实同名 `S1 → S2 → 新S1` 往返（含 scope 选择交错） | 真实重叠 deferred：首个 S1 慢请求未回 → 切 S2 → 再切回 S1（新令牌）→ 新 S1 先完成 → 旧 S1 后完成（分别覆盖旧 S1 resolveScope 成功、旧 S1 reject、旧 S1 `selectScope` 迟到三种子用例） | 旧 S1 的成功或失败均不能倒写新 S1 的 scope 或清空新 S1 状态；`httpProvider.scopeBySession` 中 S1 的记忆值保持最新 S1 选定值（或请求显式固定 scope 不受其干扰）；最终 store/provider 一致 |
| X-C08-6：同 scope 迟到低水位响应 | 同一 `(session, zone, scope, index)` 已观察并提交 `revision=2`，随后该 scope 的旧请求返回 `revision=1`（或 series 跨页期间详情已推进到 rev 2 而 series 含 rev 1） | `windowRevWatermark` 拒绝低 revision；series 整次拒绝不部分提交；当前展示保持 rev 2 |
| X-C08-7：两端配置包/账本核验不一致 | 黄 Writer 写入文件但测试注入账本缺失/同 rev 异 hash/首错区摘要；或 Web 收到未在 manifest 登记的 zone 摘要 | Writer 在写前或 Web 在 `reload` 独立拦截；Web 绝不以首窗载荷建立信任；HTTP 不返回该错误窗口冒充正常 200，health 明确异常 |


---

## 11. 实际 ExplainContext.consume 代表性证据

### 11.1 运行环境、源码入口与实际执行命令

| 项 | 实测记录 |
| --- | --- |
| 本机日期与时区 | 2026-12-26，Asia/Shanghai |
| Python 环境 | 托管 Python 3.12.16（MSC v.1944 64 bit，Windows）；`jsonschema` 4.23.0（实际调用 `jsonschema.validate` 校验 M7 载荷） |
| 代码 HEAD | `02fa4c1bbb76536af3e1fe18966f22ed74630885`（与授权 `30bb4713` 的 `code/`、`docs/`、`.github/` 完全一致） |
| 唯一生产入口 | `code/scripts/csi_explain.py` 中 `ExplainContext.consume`（本组证据全部通过该入口返回，未调用 `_assemble_explanation` 或 `seal_payload` 伪造生产输出；`seal` 仅由 `consume` 内部正常调用） |
| 场景与配置来源 | 复用仓库已验收测试夹具构造合成输入 CSV/ROI/标定：`code/tests/test_csi_explain.py`、`test_csi_explain_checkpoint.py`、`test_csi_window_integration.py`；所有阈值与 `zone_cfg` 均带 `candidate_test_labeled=True` / `synthetic_fixture_not_real_cosign` 标记，**是合成测试输入驱动真实算法链路，不是手拼 JSON 产物，也不代表参数冻结或真实采集** |
| 落盘与隔离 | 所有模型目录与完整 JSON 均生成在系统临时目录/仓库外本地目录（位于仓库 Git 工作树之外的 `_m8w3_evidence/`），**未向 Git 仓库写入任何数据文件** |
| 实际执行命令 | 在仓库根目录（Windows 路径 `crowd-vision-state-assessment`）执行 `python <脚本绝对路径>`，脚本退出码 `EXIT=0`；完整脚本如下（Web 可将代码块保存为本地临时 `.py` 后在仓库根目录用 `python <临时脚本>` 原样复跑） |

<details>
<summary>展开：完整可复现 Python 脚本（只读仓库源码，临时目录运行 consume，输出规范 JSON 与哈希）</summary>

```python
# -*- coding: utf-8 -*-
"""M8/W3-P0 可复现 consume 证据脚本（仓库根目录执行；不入库，只写系统临时目录）。
运行：python <此文件路径>
"""
import copy, hashlib, json, sys, tempfile
from pathlib import Path

REPO = Path.cwd()  # 在仓库根目录运行
sys.path.insert(0, str(REPO / "code" / "scripts"))
sys.path.insert(0, str(REPO / "code" / "tests"))
sys.path.insert(0, str(REPO / "code" / "web"))

import jsonschema
import csi_explain as m7
import csi_rules as cr
import csi_window_integration as wi
import test_csi_explain as te
import test_csi_explain_checkpoint as ck
import test_csi_window_integration as tw
from server import identity as wid

GEN = 1766000000
SCHEMA = json.loads((REPO / "code/schemas/csi_result.schema.json").read_text(encoding="utf-8"))

def sha_file_obj(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()

def pick(p, keys):
    return {k: p[k] for k in keys}

def brief(p):
    d1 = next(m for m in p["metrics"] if m["dim"] == "D1")
    return {
        **pick(p, ["schema_version", "status", "publishable", "raw_gate_state",
                   "final_qualification", "aggregate_state", "evaluation_state"]),
        "window_id": p["window_id"],
        "domain_sets": p["domain_sets"],
        "candidates": {**pick(p["aggregation"], ["csi_base_candidate", "csi_adjusted_candidate"]),
                       **pick(p["level_block"], ["level_candidate", "confirmed_level_candidate"]),
                       "confirmation_state": p["level_block"]["confirmation"]["state"],
                       "confirmation_counter": p["level_block"]["confirmation"]["counter"]},
        "human_review": pick(p["human_review"], ["evidence_checked", "recommended"]),
        "m3_fired": (p["mechanism3"]["fired"] or {}).get("fired"),
        "m3_hint_present": p["mechanism3"]["density_hint"] is not None,
        "quality": pick(p["quality"], ["usable", "valid_frame_coverage"]),
        "calibration_valid": (p["quality"]["calibration"] or {}).get("valid"),
        "d1": pick(d1, ["state", "local_eligible", "scoring_eligible", "scoring_eligible_known",
                        "raw_gate_eligible", "final_scoring_eligible", "inmv"]),
        "d1_peak_per_m2": d1["raw"]["peak_per_m2"],
        "rules_config_version_top": p["rules_config_version"],
        "rules_config_version_ci": p["config_identity"]["rules_config_version"],
        "sid_digest": p["config_identity"]["static_identity_digest"],
        "sid_effective_gp": p["config_identity"]["static_identity"]["gating_params"]["effective"],
        "m7_canonical_sha256": sha_file_obj(p),
    }

out = {}
with tempfile.TemporaryDirectory() as tdir:
    td = Path(tdir)
    refs_b = tw.make_references()
    refs_b["bounds"]["D1"] = {"low": 0.0, "high": round(2.0 * ck.PEAK_6, 6), "unit": "人/m²"}
    dets_b, trks_b = ck.scene_dense_moving()

    # B
    ck.build_scene(td / "b", dets_b, trks_b, "sess_b", tw.CFG_A, corridor=True)
    ctx_b = te.make_ctx()
    _, jb = wi.trusted_consume(td / "b", coverage_min=ck.WC["coverage_min"],
        window_frames=ck.WC["window_frames"], step_frames=ck.WC["step_frames"],
        zone_cfgs={"A": tw.CFG_A}, min_samples=ck.WC["min_samples"])
    r_b = te.consume(ctx_b, td / "b", jb, 1, refs_b, tw.CFG_A, domain_context="d6")
    jsonschema.validate(r_b, SCHEMA)
    out["B"] = brief(r_b)

    # A1
    cfg_a1 = dict(ck.CFG_BN, activity_phase="entry", region_purpose=None)
    dets_a1, trks_a1 = ck.scene_dense_stationary()
    ck.build_scene(td / "a1", dets_a1, trks_a1, "sess_a1", cfg_a1)
    r_a1 = te.consume(te.make_ctx(), td / "a1", wi.trusted_consume(td / "a1",
        coverage_min=ck.WC["coverage_min"], window_frames=ck.WC["window_frames"],
        step_frames=ck.WC["step_frames"], zone_cfgs={"A": cfg_a1},
        min_samples=ck.WC["min_samples"])[1], 1, tw.make_references(), cfg_a1)
    jsonschema.validate(r_a1, SCHEMA)
    out["A1"] = brief(r_a1)
    d3 = next(m for m in r_a1["metrics"] if m["dim"] == "D3")
    out["A1"]["D3_state_reason"] = [d3["state"], d3["reasons"]["applicability"]]

    # A2
    ck.build_scene(td / "a2", dets_a1, trks_a1, "sess_a2", tw.CFG_A, corridor=True)
    _, ja2 = wi.trusted_consume(td / "a2", coverage_min=ck.WC["coverage_min"],
        window_frames=ck.WC["window_frames"], step_frames=ck.WC["step_frames"],
        zone_cfgs={"A": tw.CFG_A}, min_samples=ck.WC["min_samples"])
    r_a2 = te.consume(te.make_ctx(), td / "a2", ja2, 1, tw.make_references(), tw.CFG_A, domain_context="d6")
    jsonschema.validate(r_a2, SCHEMA)
    out["A2"] = brief(r_a2)
    d6 = next(m for m in r_a2["metrics"] if m["dim"] == "D6")
    out["A2"]["D6_state_reason"] = [d6["state"], d6["reasons"]["quality"]]

    # B2
    dets_nb, _ = ck.scene_dense_stationary()
    ck.build_scene(td / "b2", dets_nb, [], "sess_b2", ck.CFG_OB, bound=False)
    _, jnb = wi.trusted_consume(td / "b2", coverage_min=ck.WC["coverage_min"],
        window_frames=ck.WC["window_frames"], step_frames=ck.WC["step_frames"],
        zone_cfgs={"A": ck.CFG_OB}, min_samples=ck.WC["min_samples"])
    r_b2 = te.consume(te.make_ctx(), td / "b2", jnb, 1, tw.make_references(), ck.CFG_OB)
    out["B2"] = brief(r_b2)
    out["B2"]["binding_mismatch"] = r_b2["quality"]["calibration"].get("binding_mismatch")

    # 早期 fault：C7 M2 config_invalid（adapter 未执行）
    cfg_bad = dict(ck.CFG_OB, main_directions={"vector": [1, 0], "version": "md-v1"})
    ck.build_scene(td / "c7", dets_b, trks_b, "sess_c7", cfg_bad)
    _, jc7 = wi.trusted_consume(td / "c7", coverage_min=ck.WC["coverage_min"],
        window_frames=ck.WC["window_frames"], step_frames=ck.WC["step_frames"],
        zone_cfgs={"A": cfg_bad}, min_samples=ck.WC["min_samples"])
    r_c7 = te.consume(te.make_ctx(), td / "c7", jc7, 1, refs_b, cfg_bad)
    out["C7_config_invalid_early_fault"] = brief(r_c7)

    # 早期 fault（合法静态配置下的当前窗口 M4 fault）：顺序 0(unusable)->1(A1b fault)->2
    status = [[str(f), "valid"] for f in range(30)]
    for f in (0, 1, 2):
        status[f][1] = "missing"
    dets_s = [r for r in dets_a1 if int(r[0]) not in (0, 1, 2)]
    trks_s = [r for r in trks_a1 if int(r[0]) not in (0, 1, 2)]
    ck.build_scene(td / "seq", dets_s, trks_s, "sess_seq", ck.CFG_BN, status_rows=status)
    _, js = wi.trusted_consume(td / "seq", coverage_min=ck.WC["coverage_min"],
        window_frames=ck.WC["window_frames"], step_frames=ck.WC["step_frames"],
        zone_cfgs={"A": ck.CFG_BN}, min_samples=ck.WC["min_samples"])
    ctx_s = te.make_ctx()
    seq_rows = []
    for idx in (0, 1, 2):
        r = te.consume(ctx_s, td / "seq", js, idx, tw.make_references(), ck.CFG_BN)
        seq_rows.append({"idx": idx, "status": r["status"], "raw_gate": r["raw_gate_state"],
            "eval_state": r["evaluation_state"], "sid_digest": r["config_identity"]["static_identity_digest"],
            "rejection_reason_head": (r["level_block"]["rejection_reasons"] or [None])[0]})
    out["seq_fault_early_recovery"] = seq_rows

    # 旧窗 rejected（消费 idx 1,2,3 后重放 idx 2，revision=2 也拒）
    dets_w, trks_w = te.scene_slow_moving(60)
    ck.build_scene(td / "w", dets_w, trks_w, "sess_w", tw.CFG_A, corridor=True)
    ctx_w = te.make_ctx()
    _, jw = wi.trusted_consume(td / "w", coverage_min=ck.WC["coverage_min"],
        window_frames=ck.WC["window_frames"], step_frames=ck.WC["step_frames"],
        zone_cfgs={"A": tw.CFG_A}, min_samples=ck.WC["min_samples"])
    for idx in (1, 2, 3):
        te.consume(ctx_w, td / "w", jw, idx, refs_b, tw.CFG_A, domain_context="d6")
    r_old = te.consume(ctx_w, td / "w", jw, 2, refs_b, tw.CFG_A, revision=2, domain_context="d6")
    out["old_window_rejected"] = brief(r_old)
    out["old_window_rejected"]["rejection_reasons"] = r_old["level_block"]["rejection_reasons"]
    out["old_window_rejected"]["tracker_state_unchanged"] = r_old["level_block"]["tracker_state_unchanged"]

    # 配置变化拒绝与恢复（同 ctx_b 改 references 同版本不同内容）
    d_before, c_before = ctx_b.static_identity_digest, ctx_b.tracker._counter
    refs_alt = copy.deepcopy(refs_b)
    refs_alt["bounds"]["D1"]["high"] = round(1.5 * ck.PEAK_6, 6)
    try:
        te.consume(ctx_b, td / "b", jb, 1, refs_alt, tw.CFG_A, domain_context="d6")
        out["config_change_reject"] = {"unexpected": "accepted"}
    except m7.ExplainError as e:
        out["config_change_reject"] = {"error": str(e), "digest_unchanged": ctx_b.static_identity_digest == d_before,
                                      "counter_unchanged": ctx_b.tracker._counter == c_before}
    r_rec = te.consume(ctx_b, td / "b", jb, 1, refs_b, tw.CFG_A, revision=2, domain_context="d6")
    out["config_change_reject"]["recovery"] = {"status": r_rec["status"],
        "eval_state": r_rec["evaluation_state"], "revision": r_rec["window_id"]["revision"]}

    # 身份错配
    ibad = tw.make_identity(jb, "A", 1, refs_b)
    ibad["session_id"] = "sess_other"
    try:
        ctx_b.consume(model_dir=td / "b", zone="A", window_index=1, identity=ibad, references=refs_b,
            domain_context=ck.d6_ctx(jb, ibad), coverage_min=ck.WC["coverage_min"],
            window_frames=ck.WC["window_frames"], step_frames=ck.WC["step_frames"],
            zone_cfgs={"A": tw.CFG_A}, min_samples=ck.WC["min_samples"], revision=3, generated_at=GEN)
        out["identity_mismatch"] = {"unexpected": "accepted"}
    except m7.ExplainError as e:
        out["identity_mismatch"] = {"error": str(e)}

    # report_event 返回 None 实测
    ctx_ev = te.make_ctx()
    te.consume(ctx_ev, td / "b", jb, 1, refs_b, tw.CFG_A, domain_context="d6")
    out["report_event_returns"] = {"accepted_event": ctx_ev.report_event("system_fault", 100.0),
                                  "stale_event": ctx_ev.report_event("system_fault", 0.5)}

    # C03 公式一致性验证
    def eff_gp(wc4_in, g):
        gp = {"coverage_min": wc4_in["coverage_min"], "min_samples": wc4_in["min_samples"]}
        gp.update({k: v for k, v in (g or {}).items() if k not in gp})
        return cr.validate_params(gp)
    # 直接比较同一 gp 下正常 B 与早退 C7 的公式输出
    out["c03_effective_formula"] = {
        "c7_formula_sha": sha_file_obj(eff_gp(r_c7["window_config"], {"high_density_threshold": ck.HDT, "candidate_test_labeled": True})),
        "b_formula_sha": sha_file_obj(eff_gp(r_b["window_config"], {"high_density_threshold": ck.HDT, "candidate_test_labeled": True})),
    }

print(json.dumps(out, ensure_ascii=False, indent=2))
```

</details>

注：上游测试夹具 `build_scene`/`make_dir` 会向 stdout 打印 `[summary]` 等日志行，本报告 JSON 输出位于其后（从首个 `{` 起为纯 JSON）。

### 11.2 实测关键结果与规范哈希总表

下表哈希为对真实 `consume` 返回 dict 计算 `canonical_hash`（`sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False`）所得完整 64 hex 值；固定 `generated_at=1766000000` 保证重复运行结果逐字节一致。

| 场景 | `status` / `publishable` / M6 `evaluation_state` | `human_review`（checked, rec） | 关键实测事实 | `m7_canonical_sha256` |
| --- | --- | --- | --- | --- |
| B 合法候选（B 型提示） | `ok` / `true` / `evaluated` | `true` / `true` | `csi_base=csi_adjusted=50.833325`；`level_candidate=caution`、确认 `pending(1/3)`；`hint` 为 null 但双真提示成立 | `510ffb1510e83d8540e857d90278f1fd5efb2e6b0f60b93e39db21520c5f523f` |
| A1 局部关键缺失（D3） | `not_evaluable` / `false` / `interrupted` | `true` / `true` | D3 `config_not_ready` / `region_purpose_unconfigured`；`hint` 存在；D1 ∈ V 且 D1 `inmv=0.0` | `d3481ee595a5fffe3729b98ebcb80f13d49e13176ba5c4b055eef2df907aef8c` |
| A2 局部关键缺失（D6） | `not_evaluable` / `false` / `interrupted` | `true` / `true` | D6 `missing` / `insufficient_samples`；`hint` 存在；D1 ∈ V | `90a2a16278b1b5059f218f2aa33ebe4e9ae8530ac4194962a9b50d92b8759a7e` |
| B2 保守提示 | `not_evaluable` / `false` / `interrupted` | `true` / `false` | 仅 fired、`hint` 无；`binding_mismatch=true`；`recommended=false` | `64e0b81bd4a75c1319c0174a8666053edc2ec74e47ba602a8013f9f09f9b554a` |
| C7 早退配置非法 fault | `fault` / `false` / `rejected` | `false` / `false` | adapter 未执行；`sid` 内 `effective=null`；M7 顶层 `rules_config_version=null` | `175e3d684eeb5a3b49970beb8dc8af879d05a20723242bbc06dd33c76c69a8ac` |
| 旧窗重放 rejected（rev=2） | `not_evaluable` / `false` / `rejected` | `true` / `false` | `out_of_order_window`；`tracker_state_unchanged=true`；`stale_rejected` 禁写 | `6404e3e33640a8831aa23f7fbb128aa669df9d3b71753c6113ced34727d65984` |

各场景 `config_identity.static_identity_digest` 完整值：

| 场景 | `static_identity_digest`（当前已合并 M7 实测输出） |
| --- | --- |
| B | `24ed70a8d4c82e181d196f63ef7a76065e04804bb6d7b2ee89fa2804b1fdb2bd` |
| A1 | `4945a2fcc0854b487a4da82801cd8a5908a3e481110b7ab6713cb2cd25c7ba55` |
| A2 | `1f03eeb59e3f2765080c884d09e0b254a2faf0e56d29361a5262ea47e473b45a` |
| B2 | `79d25c32ea1ed4934d4f8cd14bf9207277c5e9b40c2564a5b0f98a8e9359e16a` |
| C7 config_invalid | `1a3d829ba90d9e2c2a3f0d5fcfd97a3aa0a49c59f614d1fb96e5a31af2eb6129` |
| 旧窗 rejected | `b9fbbd6e7b6849ce294ce7bec9d68348fd8f7ec88bd210ff389ed15a13d2df33` |

### 11.3 六类代表性真实产物子集摘录

说明：以下代码块**均由脚本从真实 `consume` 返回 JSON 文件中用 Python 读取后按所列键抽取并格式化**，所列字段值与真实产物逐字一致（为控制篇幅省略未列字段，非全量载荷）；`m7_disposition` 当前 M7 `0.2` 代码尚未输出，因此凡提到 `m7_disposition` 处均为**按 §3.2 规则在脚本外用同一真实产物与消费前游标离线推导的分类结果**，不冒充当前 M7 已输出字段。完整原文件未入库，可用 §11.1 脚本重生成。

#### 11.3.1 B 合法候选评估（`ExplainContext.consume` 实测）

- 来源：`ck.scene_dense_moving()` → `ck.build_scene(..., corridor=True)` → `te.make_ctx()` → `consume(ctx, ..., window_index=1, revision=1, domain_context="d6")`。
- 实测要点：`status=ok`、`publishable=true`、`raw_gate_state=partial`（M4 非关键域 issue 分支，非 `computable`）、`final_qualification=candidate_met`、`aggregate_state=aggregated`、`evaluation_state=evaluated`。
- 候选值：`csi_base_candidate = csi_adjusted_candidate = 50.833325`；`level_candidate="caution"`、`confirmed_level_candidate=null`、`confirmation={state:"pending", counter:1, required:3}`。
- 提示：`human_review` 双 true（普通等级 pending 时可靠机制 3 即时提示成立），`level_confirmation_recommended=false`；`mechanism3.fired` 存在（`density=0.122449 > threshold=0.05`），`density_hint` 为 null。正式 `csi/level` 为 null。
- 按 §3.2 推导：`m7_disposition=current_ok`、`sets_status=evaluated`、`candidate_score_releasable=true`、`diagnostic_storable=true`。

```json
{
  "schema_version": "csi-result-candidate/0.2",
  "status": "ok",
  "publishable": true,
  "csi": null,
  "level": null,
  "formal_scoring_permitted": false,
  "data_origin": "synthetic",
  "run_mode": "replay",
  "purpose": "candidate",
  "window_id": {
    "end_ts": 1.9,
    "frame_end": 19,
    "frame_start": 10,
    "index": 1,
    "last_valid_frame": 19,
    "last_valid_ts": 1.9,
    "revision": 1,
    "start_ts": 1.0
  },
  "fps": 10.0,
  "window_config": {"coverage_min": 0.8, "min_samples": 3, "step_frames": 10, "window_frames": 10},
  "raw_gate_state": "partial",
  "final_qualification": "candidate_met",
  "aggregate_state": "aggregated",
  "evaluation_state": "evaluated",
  "domain_sets": {
    "A": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
    "V": ["D1", "D2", "D3", "D4", "D5", "D6"],
    "V_score": ["D1", "D3", "D4", "D6"],
    "critical": ["D1", "D6"]
  },
  "D1": {
    "state": "valid",
    "raw": {
      "mean_note": "mean 仅在实际存在时辅助展示，不参与归一化",
      "mean_per_m2": 0.122449,
      "peak_per_m2": 0.122449,
      "samples": null,
      "unit": "人/m²"
    },
    "local_eligible": true,
    "scoring_eligible": true,
    "raw_gate_eligible": true,
    "final_scoring_eligible": true,
    "inmv": 50.0
  },
  "D3_raw": {
    "components": {
      "N_stag": {
        "normalized_0_1": 0.2,
        "raw": 2,
        "reference_bounds": {"high": 10.0, "low": 0.0},
        "unit": "人",
        "weight": 0.5
      },
      "growth_per_s": {
        "normalized_0_1": 1.0,
        "raw": 2.0,
        "reference_bounds": {"high": 1.0, "low": 0.0},
        "unit": "人/s",
        "weight": 0.5
      }
    },
    "domain_score_0_100": 60.0,
    "note": "D3 两成分只占一个聚合分母席位；缺成分走 M3 保守 missing 规则（整体 missing，不按 0 计）",
    "samples": 3,
    "single_denominator_seat": true,
    "unit": "N_stag(人) 与 growth_per_s(人/s) 成分（M4 不合成）"
  },
  "D4_raw": {
    "deviation_ratio_0_1": 0.6,
    "note": "速度、阶段参考速度与偏离率分列；偏离率由实际 M3 归一化值换算（未重新计算）",
    "person_median_mps": 1.0,
    "phase_reference_mps": 2.5,
    "samples": 3,
    "unit": "m/s"
  },
  "D6_raw": {
    "dimensionless": true,
    "note": "逆向比例为无量纲口径（界 [0,1]）",
    "reverse_ratio": 0.333333,
    "samples": 30,
    "unit": "[0,1]"
  },
  "D2_D5_D7_brief": [
    {
      "dim": "D2",
      "state": "pending",
      "local_eligible": false,
      "scoring_eligible": true,
      "raw_gate_eligible": true,
      "final_scoring_eligible": false,
      "inmv": null
    },
    {
      "dim": "D5",
      "state": "pending",
      "local_eligible": false,
      "scoring_eligible": true,
      "raw_gate_eligible": true,
      "final_scoring_eligible": false,
      "inmv": null
    },
    {
      "dim": "D7",
      "state": "missing",
      "local_eligible": false,
      "scoring_eligible": false,
      "raw_gate_eligible": false,
      "final_scoring_eligible": false,
      "inmv": null
    }
  ],
  "aggregation": {
    "csi_base_candidate": 50.833325,
    "base_unrounded": 50.833325,
    "csi_adjusted_candidate": 50.833325,
    "denominator": 4,
    "not_aggregated_reasons": []
  },
  "level_block": {
    "level_candidate": "caution",
    "confirmed_level_candidate": null,
    "confirmation": {"confirmed_at_s": null, "counter": 1, "pending_level": "caution", "required": 3, "state": "pending"},
    "last_known_level": null
  },
  "human_review": {
    "evidence_checked": true,
    "recommended": true,
    "level_confirmation_recommended": false,
    "note": "机制 3 即时人工核查提示（B 型：仅fired 证据、经全部核验且 M6 当前有效；density_hint 未产生保持 null 不吞证据；不等普通等级确认）"
  },
  "mechanism3": {"density": 0.122449, "density_valid": true, "fired": true, "threshold": 0.05, "unit": "人/m²"},
  "quality": {
    "calibration": {"binding_mismatch": false, "source": "measured", "valid": true, "version": "calib-v1"},
    "det_coverage": "N/A",
    "det_coverage_semantics": "无人工 GT，口径不可用（非 null 非数）；n_excluded_pairs 等排除留痕计数未生产，保持 PENDING 不伪造",
    "track_obs_to_det_ratio": 0.5,
    "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
    "usable": true,
    "valid_frame_coverage": 1.0
  },
  "static_identity_digest": "24ed70a8d4c82e181d196f63ef7a76065e04804bb6d7b2ee89fa2804b1fdb2bd"
}
```

#### 11.3.2 A1 / A2 可靠局部关键域缺失（当前候选分/等级 null、质量与独立双真提示保留）

- **A1**：`CFG_BN` 改 `activity_phase="entry", region_purpose=None`（瓶颈区 open），驱动真实 M2 把 D3 标 `config_not_ready`（`reasons.applicability` 为 `region_purpose_unconfigured`）且保持关键；`raw_gate_state=unavailable`、`final_qualification=candidate_not_met`、`aggregate_state=not_aggregated`、`evaluation_state=interrupted`、`status=not_evaluable`。`publishable=false`，但按本合同 `diagnostic_storable=true`：D1 可靠（`peak=0.122449`、`local_eligible=true`、`scoring_eligible=true`、`D1∈V`），且 `D1.inmv=0.0`（真实 0，非 null）与独立双真提示同时保留。

```json
{
  "status": "not_evaluable",
  "publishable": false,
  "raw_gate_state": "unavailable",
  "final_qualification": "candidate_not_met",
  "aggregate_state": "not_aggregated",
  "evaluation_state": "interrupted",
  "window_id": {
    "end_ts": 1.9,
    "frame_end": 19,
    "frame_start": 10,
    "index": 1,
    "last_valid_frame": 19,
    "last_valid_ts": 1.9,
    "revision": 1,
    "start_ts": 1.0
  },
  "domain_sets": {
    "A": ["D1", "D2", "D3", "D4", "D5", "D7"],
    "V": ["D1", "D2", "D4"],
    "V_score": ["D1"],
    "critical": ["D1", "D3"]
  },
  "candidate_scores": {"csi_base_candidate": null, "csi_adjusted_candidate": null},
  "levels": {
    "level_candidate": null,
    "confirmed_level_candidate": null,
    "confirmation": {"confirmed_at_s": null, "counter": 0, "pending_level": null, "required": 3, "state": "not_evaluable"},
    "last_known_level": null
  },
  "metrics_selected": {
    "D1": {
      "state": "valid",
      "raw": {
        "mean_note": "mean 仅在实际存在时辅助展示，不参与归一化",
        "mean_per_m2": 0.122449,
        "peak_per_m2": 0.122449,
        "samples": null,
        "unit": "人/m²"
      },
      "local_eligible": true,
      "scoring_eligible": true,
      "scoring_eligible_known": true,
      "raw_gate_eligible": true,
      "final_scoring_eligible": true,
      "inmv": 0.0,
      "reasons": {"applicability": null, "normalization": null, "quality": null}
    },
    "D3": {
      "state": "config_not_ready",
      "raw": {
        "components": {
          "N_stag": {"normalized_0_1": null, "raw": 3, "reference_bounds": null, "unit": null, "weight": null},
          "growth_per_s": {"normalized_0_1": null, "raw": 3.0, "reference_bounds": null, "unit": null, "weight": null}
        },
        "domain_score_0_100": null,
        "note": "D3 两成分只占一个聚合分母席位；缺成分走 M3 保守 missing 规则（整体 missing，不按 0 计）",
        "samples": 3,
        "single_denominator_seat": true,
        "unit": "N_stag(人) 与 growth_per_s(人/s) 成分（M4 不合成）"
      },
      "local_eligible": false,
      "scoring_eligible": true,
      "scoring_eligible_known": true,
      "raw_gate_eligible": false,
      "final_scoring_eligible": false,
      "inmv": null,
      "reasons": {
        "applicability": "region_purpose_unconfigured",
        "normalization": "eligibility: 适用但未入 M4 原始 valid_set（归一化资格上界），M3 不得恢复门控未通过指标；M4 原因=region_purpose_unconfigured",
        "quality": null
      }
    }
  },
  "human_review": {
    "evidence_checked": true,
    "recommended": true,
    "note": "机制 3 即时人工核查提示（A1/A2 分支：可靠 D1 异常证据 ∧ 全局质量合格 ∧ 可信候选线对账通过，其他关键域缺失导致不能聚合；不等普通等级确认，M3 分值未产生时不虚构分值对账，不提升 debug_evidence）"
  },
  "mechanism3": {
    "density_hint": {"density": 0.122449, "note": "独立密度提示；最终等级映射待 M5/M6", "threshold": 0.05, "unit": "人/m²"},
    "fired": {"density": 0.122449, "density_valid": true, "fired": true, "threshold": 0.05, "unit": "人/m²"},
    "note": "三层分列：M4 fired（触发证据）/ M4 density_hint（未产生保持 null）/ M7 human_review（经核验表达）；M7 不重新生成密度触发证据"
  },
  "quality": {
    "calibration": {"binding_mismatch": false, "source": "measured", "valid": true, "version": "calib-v1"},
    "det_coverage": "N/A",
    "det_coverage_semantics": "无人工 GT，口径不可用（非 null 非数）；n_excluded_pairs 等排除留痕计数未生产，保持 PENDING 不伪造",
    "track_obs_to_det_ratio": 0.5,
    "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
    "usable": true,
    "valid_frame_coverage": 1.0
  },
  "static_identity_digest": "4945a2fcc0854b487a4da82801cd8a5908a3e481110b7ab6713cb2cd25c7ba55",
  "gating_effective_in_sid": {
    "coverage_min": 0.8,
    "high_density_threshold": 0.05,
    "mech2_candidate_lines": {},
    "min_samples": 3,
    "min_valid_domains": 4
  },
  "rules_config_version_m7": "csi-rules-v3.1"
}
```

- **A2**：corridor `CFG_A` 配静止轨迹（缺可靠方向证据），D6 `state=missing`、`reasons.quality` 为 `insufficient_samples`；`raw_gate_state=unavailable`、`evaluation_state=interrupted`、`status=not_evaluable`；当前候选 base/adjusted 与 level 全 null，D1 保留且 `human_review` 双 true，`density_hint` 非 null。按 §3.2 推导 `m7_disposition=current_not_evaluable`（可写盘展示）。

```json
{
  "status": "not_evaluable",
  "publishable": false,
  "raw_gate_state": "unavailable",
  "final_qualification": "candidate_not_met",
  "aggregate_state": "not_aggregated",
  "evaluation_state": "interrupted",
  "window_id": {
    "end_ts": 1.9,
    "frame_end": 19,
    "frame_start": 10,
    "index": 1,
    "last_valid_frame": 19,
    "last_valid_ts": 1.9,
    "revision": 1,
    "start_ts": 1.0
  },
  "domain_sets": {
    "A": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
    "V": ["D1", "D2", "D3", "D4"],
    "V_score": ["D1", "D3", "D4"],
    "critical": ["D1", "D6"]
  },
  "candidate_scores": {"csi_base_candidate": null, "csi_adjusted_candidate": null},
  "levels": {
    "level_candidate": null,
    "confirmed_level_candidate": null,
    "confirmation": {"confirmed_at_s": null, "counter": 0, "pending_level": null, "required": 3, "state": "not_evaluable"},
    "last_known_level": null
  },
  "metrics_selected": {
    "D1": {
      "state": "valid",
      "raw": {
        "mean_note": "mean 仅在实际存在时辅助展示，不参与归一化",
        "mean_per_m2": 0.122449,
        "peak_per_m2": 0.122449,
        "samples": null,
        "unit": "人/m²"
      },
      "local_eligible": true,
      "scoring_eligible": true,
      "scoring_eligible_known": true,
      "raw_gate_eligible": true,
      "final_scoring_eligible": true,
      "inmv": 0.0,
      "reasons": {"applicability": null, "normalization": null, "quality": null}
    },
    "D6": {
      "state": "missing",
      "raw": {
        "dimensionless": true,
        "note": "逆向比例为无量纲口径（界 [0,1]）",
        "reverse_ratio": null,
        "samples": null,
        "unit": "[0,1]"
      },
      "local_eligible": false,
      "scoring_eligible": false,
      "scoring_eligible_known": true,
      "raw_gate_eligible": false,
      "final_scoring_eligible": false,
      "inmv": null,
      "reasons": {
        "applicability": null,
        "normalization": "eligibility: 适用但未入 M4 原始 valid_set（归一化资格上界），M3 不得恢复门控未通过指标；M4 原因=insufficient_samples",
        "quality": "insufficient_samples"
      }
    }
  },
  "human_review": {
    "evidence_checked": true,
    "recommended": true,
    "note": "机制 3 即时人工核查提示（A1/A2 分支：可靠 D1 异常证据 ∧ 全局质量合格 ∧ 可信候选线对账通过，其他关键域缺失导致不能聚合；不等普通等级确认，M3 分值未产生时不虚构分值对账，不提升 debug_evidence）"
  },
  "mechanism3": {
    "density_hint": {"density": 0.122449, "note": "独立密度提示；最终等级映射待 M5/M6", "threshold": 0.05, "unit": "人/m²"},
    "fired": {"density": 0.122449, "density_valid": true, "fired": true, "threshold": 0.05, "unit": "人/m²"},
    "note": "三层分列：M4 fired（触发证据）/ M4 density_hint（未产生保持 null）/ M7 human_review（经核验表达）；M7 不重新生成密度触发证据"
  },
  "quality": {
    "calibration": {"binding_mismatch": false, "source": "measured", "valid": true, "version": "calib-v1"},
    "det_coverage": "N/A",
    "det_coverage_semantics": "无人工 GT，口径不可用（非 null 非数）；n_excluded_pairs 等排除留痕计数未生产，保持 PENDING 不伪造",
    "track_obs_to_det_ratio": 0.5,
    "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
    "usable": true,
    "valid_frame_coverage": 1.0
  },
  "static_identity_digest": "1f03eeb59e3f2765080c884d09e0b254a2faf0e56d29361a5262ea47e473b45a",
  "gating_effective_in_sid": {
    "coverage_min": 0.8,
    "high_density_threshold": 0.05,
    "mech2_candidate_lines": {},
    "min_samples": 3,
    "min_valid_domains": 4
  },
  "rules_config_version_m7": "csi-rules-v3.1"
}
```

#### 11.3.3 B2 保守提示

- 来源：`scene_dense_stationary()` + `CFG_OB`（`bound=False`）→ 普通 open 非瓶颈区 `|V|=3`（`V=[D1,D2,D3]`）触发 M4 `insufficient_valid_domains` 分支。
- 实测：`mechanism3.fired.fired=true`、`density_hint=null`、`human_review.evidence_checked=true` 而 **`recommended=false`**（note 含 `B2` 保守待策略字样）；`status=not_evaluable`、当前候选分与等级 null。注意 `quality.calibration.binding_mismatch=true`（`bound=False` 夹具属性，且 `valid` 仍 true），支持 C07 对绑定污染额外抑制的防线。B2 当前候选分规则独立：当前候选分值保持 null 除非 `current_ok`。

```json
{
  "status": "not_evaluable",
  "publishable": false,
  "raw_gate_state": "unavailable",
  "final_qualification": "candidate_not_met",
  "aggregate_state": "not_aggregated",
  "evaluation_state": "interrupted",
  "window_id": {
    "end_ts": 1.9,
    "frame_end": 19,
    "frame_start": 10,
    "index": 1,
    "last_valid_frame": 19,
    "last_valid_ts": 1.9,
    "revision": 1,
    "start_ts": 1.0
  },
  "domain_sets": {
    "A": ["D1", "D2", "D3", "D4", "D5", "D7"],
    "V": ["D1", "D2", "D3"],
    "V_score": ["D1", "D3"],
    "critical": ["D1"]
  },
  "candidate_scores": {"csi_base_candidate": null, "csi_adjusted_candidate": null},
  "levels": {
    "level_candidate": null,
    "confirmed_level_candidate": null,
    "confirmation": {"confirmed_at_s": null, "counter": 0, "pending_level": null, "required": 3, "state": "not_evaluable"},
    "last_known_level": null
  },
  "metrics_selected": {
    "D1": {
      "state": "valid",
      "raw": {
        "mean_note": "mean 仅在实际存在时辅助展示，不参与归一化",
        "mean_per_m2": 0.122449,
        "peak_per_m2": 0.122449,
        "samples": null,
        "unit": "人/m²"
      },
      "local_eligible": true,
      "scoring_eligible": true,
      "scoring_eligible_known": true,
      "raw_gate_eligible": true,
      "final_scoring_eligible": true,
      "inmv": 0.0,
      "reasons": {"applicability": null, "normalization": null, "quality": null}
    }
  },
  "human_review": {
    "evidence_checked": true,
    "recommended": false,
    "note": "B2 保守策略：M4 原始有效域不足（insufficient_valid_domains），仅fired、无 density_hint，保守暂不发布，待会签策略"
  },
  "mechanism3": {
    "density_hint": null,
    "fired": {"density": 0.122449, "density_valid": true, "fired": true, "threshold": 0.05, "unit": "人/m²"},
    "note": "三层分列：M4 fired（触发证据）/ M4 density_hint（未产生保持 null）/ M7 human_review（经核验表达）；M7 不重新生成密度触发证据"
  },
  "quality": {
    "calibration": {"binding_mismatch": true, "source": "measured", "valid": true, "version": "calib-v1"},
    "det_coverage": "N/A",
    "det_coverage_semantics": "无人工 GT，口径不可用（非 null 非数）；n_excluded_pairs 等排除留痕计数未生产，保持 PENDING 不伪造",
    "track_obs_to_det_ratio": 0.0,
    "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
    "usable": true,
    "valid_frame_coverage": 1.0
  },
  "static_identity_digest": "79d25c32ea1ed4934d4f8cd14bf9207277c5e9b40c2564a5b0f98a8e9359e16a",
  "gating_effective_in_sid": {
    "coverage_min": 0.8,
    "high_density_threshold": 0.05,
    "mech2_candidate_lines": {},
    "min_samples": 3,
    "min_valid_domains": 4
  },
  "rules_config_version_m7": "csi-rules-v3.1"
}
```

#### 11.3.4 早期 fault / 不可评估（C7 M2 早退 fault + 合法配置顺序“不可用 → 当前 fault → 恢复”）

- **C7**：`CFG_OB`（`open` 区域）被配上 `main_directions={"vector":[1,0],"version":"md-v1"}`，上游真实 `config_invalid` 原因实测为 `main_directions: 仅 corridor 生效（open 区域不得配置主方向）`，触发 M2 `config_invalid` 早退 → adapter **未执行**（`gating=null`、`indicator_states_snapshot=null`、`adapter_meta=null`）。M7 输出 `status=fault`、`raw_gate_state=fault`、`publishable=false`；7 个 `metrics` 全部 `state=not_applicable`（`local_eligible=false`、`scoring_eligible=false`、`scoring_eligible_known=false`），`domain_sets` 四键全 `[]`；`config_identity.static_identity.gating_params.effective=null`，`rules_config_version` 顶层为 `null`。
- 按 §3.2 与 §6 预登记规则，C7 属于 **`illegal_config`（非法配置早退）**：即使 M7 `status=fault`，也**不得写入合法 bundle 的 scope 目录冒充合法当前诊断**，更不能覆盖已有窗口文件。它作为生产侧配置错误日志留在结果数据目录之外。

```json
{
  "status": "fault",
  "publishable": false,
  "raw_gate_state": "fault",
  "final_qualification": "not_evaluable",
  "aggregate_state": "not_aggregated",
  "evaluation_state": "rejected",
  "window_id": {
    "end_ts": 1.9,
    "frame_end": 19,
    "frame_start": 10,
    "index": 1,
    "last_valid_frame": 19,
    "last_valid_ts": 1.9,
    "revision": 1,
    "start_ts": 1.0
  },
  "domain_sets": {"A": [], "V": [], "V_score": [], "critical": []},
  "candidate_scores": {"csi_base_candidate": null, "csi_adjusted_candidate": null},
  "levels": {
    "level_candidate": null,
    "confirmed_level_candidate": null,
    "confirmation": {"confirmed_at_s": null, "counter": 0, "pending_level": null, "required": 3, "state": "not_evaluable"},
    "last_known_level": null
  },
  "metrics_selected": {
    "D1": {
      "state": "not_applicable",
      "raw": {
        "mean_note": "mean 仅在实际存在时辅助展示，不参与归一化",
        "mean_per_m2": null,
        "peak_per_m2": null,
        "samples": null,
        "unit": "人/m²"
      },
      "local_eligible": false,
      "scoring_eligible": false,
      "scoring_eligible_known": false,
      "raw_gate_eligible": false,
      "final_scoring_eligible": false,
      "inmv": null,
      "reasons": {"applicability": "not_applicable（M2 结构不适用）", "normalization": null, "quality": null}
    }
  },
  "human_review": {"evidence_checked": false, "recommended": false, "note": "无机制 3 实际触发证据：人工核查提示关闭（不从候选综合分值或 high 等级反向生成异常提示）"},
  "mechanism3": {
    "density_hint": null,
    "fired": null,
    "note": "三层分列：M4 fired（触发证据）/ M4 density_hint（未产生保持 null）/ M7 human_review（经核验表达）；M7 不重新生成密度触发证据"
  },
  "quality": {
    "calibration": {"binding_mismatch": false, "source": "measured", "valid": true, "version": "calib-v1"},
    "det_coverage": "N/A",
    "det_coverage_semantics": "无人工 GT，口径不可用（非 null 非数）；n_excluded_pairs 等排除留痕计数未生产，保持 PENDING 不伪造",
    "track_obs_to_det_ratio": 0.5,
    "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
    "usable": true,
    "valid_frame_coverage": 1.0
  },
  "static_identity_digest": "1a3d829ba90d9e2c2a3f0d5fcfd97a3aa0a49c59f614d1fb96e5a31af2eb6129",
  "gating_effective_in_sid": null,
  "rules_config_version_m7": null
}
```

- **合法静态配置下的窗口级 fault 与恢复（真实顺序 `consume` idx=0→1→2，同 `ctx`、同 `zone_cfgs`）**：前 3 帧设 `frame_status=missing` 使窗口 0 `coverage=0.7 < 0.8`（`usable=false`），窗口 1 因前窗不可用 `growth=None` 触发 M4 fault（`status=fault, raw_gate=fault, evaluation_state=rejected`，M6 原因是 `unidentifiable_input/raw_gate_not_scorable`，非旧窗 `out_of_order`）。三窗实测：

| 顺序消费 index | 实测 `status` | 实测 `raw_gate_state` | 实测 `evaluation_state` | 当前 `static_identity_digest` | §3.2 推导 `m7_disposition` 与 Writer 处置 |
| --- | --- | --- | --- | --- | --- |
| 0 | `not_evaluable` | `unavailable` | `interrupted` | `a3812c829260a41f7b565b90c9e071ad337c8c93f67b070af145a3c192a54560` | `current_not_evaluable`，可写（不可评估） |
| 1 | `fault` | `fault` | `rejected` | `a3812c829260a41f7b565b90c9e071ad337c8c93f67b070af145a3c192a54560` | `current_fault`，**可写**（合法当前业务 fault，读时 HTTP 200） |
| 2 | `not_evaluable` | `partial` | `interrupted` | `a3812c829260a41f7b565b90c9e071ad337c8c93f67b070af145a3c192a54560` | `current_not_evaluable`，可写（恢复窗口继续评估） |

三窗 `static_identity_digest` 完全相同（同一合法配置身份稳定，无早退/故障漂移）；其中 idx=1 的 `m7_disposition=current_fault` 证明不能因 M6 `evaluation_state=rejected` 而拒绝写入合法当前 fault。A1b 单窗产物摘录如下（`raw.peak_per_m2` 非 null 但 `local_eligible=false`、未评估态需收敛），用于印证 C05 前端展示必须按 `local_eligible` 门控：

```json
{
  "status": "fault",
  "publishable": false,
  "raw_gate_state": "fault",
  "final_qualification": "not_evaluable",
  "aggregate_state": "not_aggregated",
  "evaluation_state": "rejected",
  "window_id": {
    "end_ts": 1.9,
    "frame_end": 19,
    "frame_start": 10,
    "index": 1,
    "last_valid_frame": 19,
    "last_valid_ts": 1.9,
    "revision": 1,
    "start_ts": 1.0
  },
  "domain_sets": {"A": [], "V": [], "V_score": [], "critical": []},
  "candidate_scores": {"csi_base_candidate": null, "csi_adjusted_candidate": null},
  "levels": {
    "level_candidate": null,
    "confirmed_level_candidate": null,
    "confirmation": {"confirmed_at_s": null, "counter": 0, "pending_level": null, "required": 3, "state": "not_evaluable"},
    "last_known_level": null
  },
  "metrics_selected": {
    "D1": {
      "state": "not_applicable",
      "raw": {
        "mean_note": "mean 仅在实际存在时辅助展示，不参与归一化",
        "mean_per_m2": 0.122449,
        "peak_per_m2": 0.122449,
        "samples": null,
        "unit": "人/m²"
      },
      "local_eligible": false,
      "scoring_eligible": true,
      "scoring_eligible_known": true,
      "raw_gate_eligible": false,
      "final_scoring_eligible": false,
      "inmv": null,
      "reasons": {"applicability": "not_applicable（M2 结构不适用）", "normalization": null, "quality": null}
    }
  },
  "human_review": {"evidence_checked": false, "recommended": false, "note": "无机制 3 实际触发证据：人工核查提示关闭（不从候选综合分值或 high 等级反向生成异常提示）"},
  "mechanism3": {
    "density_hint": null,
    "fired": null,
    "note": "三层分列：M4 fired（触发证据）/ M4 density_hint（未产生保持 null）/ M7 human_review（经核验表达）；M7 不重新生成密度触发证据"
  },
  "quality": {
    "calibration": {"binding_mismatch": false, "source": "measured", "valid": true, "version": "calib-v1"},
    "det_coverage": "N/A",
    "det_coverage_semantics": "无人工 GT，口径不可用（非 null 非数）；n_excluded_pairs 等排除留痕计数未生产，保持 PENDING 不伪造",
    "track_obs_to_det_ratio": 0.5,
    "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
    "usable": true,
    "valid_frame_coverage": 1.0
  },
  "static_identity_digest": "3ea834140fa934552566a6d685e2f01a708cf6b7166147e88837600057e1f9ee",
  "gating_effective_in_sid": {
    "coverage_min": 0.8,
    "high_density_threshold": 0.05,
    "mech2_candidate_lines": {},
    "min_samples": 3,
    "min_valid_domains": 4
  },
  "rules_config_version_m7": "csi-rules-v3.1"
}
```

#### 11.3.5 旧窗 rejected（显式禁写/禁覆盖证据）

- 来源：同一 `ctx` 先顺序消费 idx=1、2、3，再以 `revision=2` 重放窗口 idx=2。
- 实测结果：M6 拒绝，`evaluation_state=rejected`、`rejection_reasons` 首条为 `out_of_order_window: ...`、`level_block.tracker_state_unchanged=true`。但顶层 `status` 是 **`not_evaluable`**，`final_qualification` 仍是 **`candidate_met`**，且 `level_block.confirmation` 快照为 `{state:"confirmed", counter:3, required:3}`、`last_known_level` 非 null——**这些都只是跟踪器既有历史状态快照，不是当前窗口新等级**（M7 已把 `level_candidate/confirmed_level_candidate` 置 null）。
- 分类结果：`m7_disposition=stale_rejected`。即使调用方传入更高的 `revision=2`（或任意大 revision），Writer 也必须**拒绝写入、禁止覆盖 idx=2 已有文件、不推进账本水位**。

```json
{
  "status": "not_evaluable",
  "publishable": false,
  "raw_gate_state": "partial",
  "final_qualification": "candidate_met",
  "aggregate_state": "aggregated",
  "evaluation_state": "rejected",
  "window_id": {
    "end_ts": 2.9,
    "frame_end": 29,
    "frame_start": 20,
    "index": 2,
    "last_valid_frame": 29,
    "last_valid_ts": 2.9,
    "revision": 1,
    "start_ts": 2.0
  },
  "domain_sets": {
    "A": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
    "V": ["D1", "D2", "D3", "D4", "D5", "D6"],
    "V_score": ["D1", "D3", "D4", "D6"],
    "critical": ["D1", "D6"]
  },
  "candidate_scores": {"csi_base_candidate": null, "csi_adjusted_candidate": null},
  "levels": {
    "level_candidate": null,
    "confirmed_level_candidate": null,
    "confirmation": {"confirmed_at_s": 3.9, "counter": 3, "pending_level": "caution", "required": 3, "state": "confirmed"},
    "last_known_level": {"confirmed_at_s": 3.9, "expired": false, "level": "caution"}
  },
  "metrics_selected": {
    "D1": {
      "state": "valid",
      "raw": {
        "mean_note": "mean 仅在实际存在时辅助展示，不参与归一化",
        "mean_per_m2": 0.122449,
        "peak_per_m2": 0.122449,
        "samples": null,
        "unit": "人/m²"
      },
      "local_eligible": true,
      "scoring_eligible": true,
      "scoring_eligible_known": true,
      "raw_gate_eligible": true,
      "final_scoring_eligible": true,
      "inmv": 50.0,
      "reasons": {"applicability": null, "normalization": null, "quality": null}
    }
  },
  "human_review": {
    "evidence_checked": true,
    "recommended": false,
    "note": "机制 3 实际触发证据存在，但 M7 独立核验未通过（m6_not_rejected_structured）：保守不发布人工核查提示"
  },
  "mechanism3": {
    "density_hint": null,
    "fired": {"density": 0.122449, "density_valid": true, "fired": true, "threshold": 0.05, "unit": "人/m²"},
    "note": "三层分列：M4 fired（触发证据）/ M4 density_hint（未产生保持 null）/ M7 human_review（经核验表达）；M7 不重新生成密度触发证据"
  },
  "quality": {
    "calibration": {"binding_mismatch": false, "source": "measured", "valid": true, "version": "calib-v1"},
    "det_coverage": "N/A",
    "det_coverage_semantics": "无人工 GT，口径不可用（非 null 非数）；n_excluded_pairs 等排除留痕计数未生产，保持 PENDING 不伪造",
    "track_obs_to_det_ratio": 0.5,
    "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
    "usable": true,
    "valid_frame_coverage": 1.0
  },
  "static_identity_digest": "b9fbbd6e7b6849ce294ce7bec9d68348fd8f7ec88bd210ff389ed15a13d2df33",
  "gating_effective_in_sid": {
    "coverage_min": 0.8,
    "high_density_threshold": 0.05,
    "mech2_candidate_lines": {},
    "min_samples": 3,
    "min_valid_domains": 4
  },
  "rules_config_version_m7": "csi-rules-v3.1"
}
```

#### 11.3.6 配置变化拒绝、身份错配、report_event 与 C03 公式实测结果

1. **配置变化拒绝与状态不变**（真实调用 `ctx_b.consume`）：在已完成 B 窗（确认计数 `counter=1`）的 `ctx_b` 上，仅把 `references` 的 D1 `high` 改为同版本不同值再次调用 `consume`，实际抛出 `ExplainError`：
   > `static_config_changed: 本次调用静态配置身份与上下文绑定不符（会话/区域/ROI/标定/参考配置/窗口配置/门控参数/机制 2 下限/最少有效域门槛/M6 等级/D6 方向/D7 开关/规则版本之一变化）——禁止跨配置继承确认计数；请按新配置实例化独立 ExplainContext/跟踪器（M6 跟踪器状态未被改变）`
   拒绝后 `ctx_b.static_identity_digest` 前后完全相等（实测 `true`），`tracker._counter` 未变（实测 `true`）；随后以原 `references`、`revision=2` 正常消费返回 `status=ok`、`evaluation_state=idempotent_replay`、`revision=2`（同窗口紧接修订合法恢复、不重复计确认数）。

2. **身份错配（`session_id` 篡改）**：将 `identity["session_id"]` 改为 `"sess_other"` 后调用 `ctx_b.consume`，未生成任何窗口载荷，直接抛 `ExplainError`：
   > `integration_rejected: identity_mismatch: session_id 与实际联合消费结果不符（声明 'sess_other' vs 实际 'sess_b'），禁止跨会话消费（保守拒绝，不生成伪造窗口载荷）`
   Writer 对此类异常自然零写入（没有返回值可写），且该错误不改变 `ctx_b` 已提交确认计数。

3. **`report_event` 返回值实测**：`ctx.report_event("system_fault", 100.0)`（合法打断）与 `ctx.report_event("system_fault", 0.5)`（过期事件）返回值实测分别为 `{"accepted_event": null, "stale_event": null}`（两者均为 `None`），但后者底层实际未生效（见 §5.4），证实 P1 必须 `return` 底层结果。

4. **C03 `validate_params` 有效参数公式一致性实测**：对 C7 早退产物 `window_config` 与正常 B 产物应用 §5.2 公式，所得规范 `effective` 字典 `canonical_hash` 实测分别为：
   - C7 早退：`57d5efb2a3f7bd3ca5451930f350de6fcaba030186c4951f631d57d907ff1b51`
   - 正常路径：`57d5efb2a3f7bd3ca5451930f350de6fcaba030186c4951f631d57d907ff1b51`（两者完全相等）

### 11.4 W2 现有校验器直接消费原始 M7 的实测结果与映射原型验证

在本机直接导入 `code/web/server`（`sys.path` 加 `code/web` 后以 `server.identity` 导入，绕开标准库 `code` 同名冲突），对落盘的真实 M7 JSON 调用现有函数：

| 真实 M7 文件 | `check_input_boundary` | `canonical_window_config` / `check_window_bounds`（传 M7 四键 `window_config`） | `check_domain_sets` | `check_qualification` 首个报错 |
| --- | --- | --- | --- | --- |
| B_ok 真实文件 | ACCEPT | `ValueError: window_config 缺少字段 fps` | ACCEPT | `ValueError: 域 D2 状态非法：pending（仅允许 valid/degraded/missing/config_not_ready/diagnostic_only）` |
| A1 真实文件 | ACCEPT | `ValueError: window_config 缺少字段 fps` | ACCEPT | `ValueError: 域 D2 状态非法：pending（仅允许 valid/degraded/missing/config_not_ready/diagnostic_only）` |
| C7 早退 fault 真实文件 | ACCEPT | `ValueError: window_config 缺少字段 fps` | ACCEPT | `ValueError: 域 D1 状态非法：not_applicable（仅允许 valid/degraded/missing/config_not_ready/diagnostic_only）` |
| `zone_cfgs={}` 调用返回文件 | ACCEPT | `ValueError: window_config 缺少字段 fps` | ACCEPT | `ValueError: 域 D1 状态非法：not_applicable（仅允许 valid/degraded/missing/config_not_ready/diagnostic_only）` |
| 旧窗 rejected 真实文件 | ACCEPT | `ValueError: window_config 缺少字段 fps` | ACCEPT | `ValueError: 域 D2 状态非法：pending（仅允许 valid/degraded/missing/config_not_ready/diagnostic_only）` |

此外在仓库外临时原型脚本（未改仓库任何代码）中对 8 个真实场景按 §7 规则构造交换包络并断言：① `check_input_boundary`、`check_window_bounds`（5 键 `window_config`）、`compute_scope_id` 重算全部通过；② §7.5 交换版词表与集合/资格断言全部通过；③ Writer 按 `m7_disposition` 的存储决策（B/A1/A2/B2/A1b 当前 fault 五例存、旧窗/C7 `config_invalid`/`region_config_missing` 三例拒）全部与预期一致。这验证了本合同映射方案的源码级可行性，但它只是离线验证，**不冒充已实现 P1 Web 服务端到端测试**。

### 11.5 证据边界与仍缺失证据（如实登记，不夸大）

1. **全部来自合成输入驱动的真实算法链路**：本批产物为 `synthetic / replay / candidate`，非真实受控采集视频、非授权真实数据（`authorized`）、非 `live` 实时模式；`formal_scoring_permitted` 恒 false。真实采集/板端/live 准入仍需另行授权与证据。
2. **未修改 M7/Web 源码验证 P1 新字段运行**：`m7_disposition`、`domain_sets_evaluated`、`m7.schema_version=0.3`、修正后的 `effective` 写入 `_static_identity`、以及 `report_event` 返回 dict 均为 **P1 待实施项**；P0 已用真实 `consume` 输出和数值游标离线验证了分类与公式的确定性及一致性，但没有把离线推导写成“当前代码已输出”。
3. **`region_config_missing` 精确分支本轮未单独跑出两区样本**：本轮曾以 `zone_cfgs={}` 调用，实测发现空字典因 `rq2_joint_consume.py` L337 `if zone_cfgs:` 为 falsy 而**跳过 M2 适用性生成**（未走 `app.region_config_missing=True` 分支），该结果进一步证明合同必须强制非空 `{zone: zone_cfg}` 且绑定预登记摘要。`region_config_missing=True` 分支（ROI 有 A/B 两区但 `zone_cfgs` 只给 A 消费 B）在既有 `test_csi_explain_checkpoint.py` F1 与 `rq2_joint_consume.py` L347–356 已有依据，P1 集成测试须用**两区非空 `zone_cfgs` 子集**显式重跑一次断言并纳入联合验收。
4. **M4 分支覆盖缺口**：`empty_valid_set` 与 `unmatched_computable_conditions` 两分支当前仅有静态源码分析，仍无实测样本（M7 文档原 PENDING 保留）；两者当前策略均为不发布机制 3 提示，P1 联合测试补充实测或继续显式登记 PENDING。
5. **回归执行范围说明**：除上述聚焦脚本外，本轮已在仓库根目录实跑 `python code/tests/test_csi_explain.py`，实测 **126 PASS / 0 FAIL，退出码 0**（完整 stdout 在本地临时日志，未入库），证明所引 M7 场景夹具在基线 HEAD 全部通过。**未**在本轮重跑完整十步骤合计 1149 项全量回归、W2 的 76/159/26/29 测试或浏览器端到端；联合 HTTP、快照、账本重启、浏览器真实展示与零外部请求验收列为 P1 联合验收条件（§13）。

---

## 12. 后续双方实施责任与 P1 白名单建议（仅建议，须负责人另行授权）

> 本节仅是会签后的 P1 分工提案。**当前 P0 不授权实施以下任何代码、Schema 或测试改动**。P1 须在本合同由双方对同一 HEAD 会签并由负责人独立审查 ACCEPT、明确下发 P1 授权后才启动。

### 12.1 实施顺序与接口冻结门禁

1. **P0 收口**：黄建立本 Draft PR（只含本文件）→ Web 在同一 PR 评论中按 C01–C08 对精确 HEAD 给出逐项 `ACCEPT / ADJUST / PENDING`（Web 不直接推 commit 到黄分支）→ 黄统一在本文件收口修改并推送新 HEAD → 双方针对**同一个新 HEAD** 明确签署 `ACCEPT`（记录精确 HEAD/Tree/时间）→ 停工交负责人独立审查。
2. **P1 开工前置**：负责人明确授权 P1；冻结本合同的工程接口版本（`csi-candidate-exchange/0.1`、字段路径、状态词表、`bundle`/`scope_id` 规范、账本格式与规则）。正式评分 Schema、正式 `csi/level`、候选参数冻结仍不在 P1 自动获得。
3. **双线并行但契约单源**：
   - **黄先交可执行生产链**：最小 M7 `0.3` 两个显式字段与 `effective` 来源修正、`report_event` 返回值透传、预演 `preview_static_identity`、唯一交换映射 `build_exchange_record`、单 Writer 与账本提交，以及本地可执行的 `test_csi_exchange.py`（含真实 `consume` 产物端到端写盘）。
   - **Web 基于冻结交换 Schema 并行开发消费侧**：可先用黄通过本合同一致性校验生成的真实 `consume` 产物（非手拼成功 dict）做仓储/HTTP/前端联调；Web 不得为赶进度手拼不符合 `m7` 事实源的假载荷宣称集成通过。跨线联调前双方核对所用产物对应的合同版本与 `m7` 摘要规则。

### 12.2 黄（生产侧）P1 建议白名单（仅以下文件）

| 文件 | 变更性质 | 允许范围（严格限定） |
| --- | --- | --- |
| `code/scripts/csi_explain.py` | 最小修改 | ① `_static_identity` 的 `gating_params` 改为规范化 `effective`（§5.2 公式）用于哈希，`declared` 只放非哈希 `config_identity` 视图；② 新增 `m7_disposition`（§3.2）与 `domain_sets_evaluated`（严格布尔）到输出，`EXPLAIN_SCHEMA_VERSION` 升 `csi-result-candidate/0.3`；③ `report_event` 增加 `return`；④ `consume` 先验校验 `validate_params`/`normalize_window_config` 非法参数抛 `ExplainError`（先于有状态消费）；⑤ 新增 `preview_static_identity` 纯预演函数供配置包预登记复用（内部复用 `_static_identity`，不重跑评分/跟踪器）。**不改 M1–M6 任何算法计算、权重、阈值、确认逻辑** |
| `code/schemas/csi_result.schema.json` | 最小修改（候选 Schema） | `$id`/`enum` 更新为 `csi-result-candidate/0.3`；`required` 与 `properties` 增加 `m7_disposition`（五值枚举）和 `domain_sets_evaluated`（boolean）；`publishable` description 注明仅 `status==ok` 兼容字段、不作交换写入许可；正式 `csi`/`level` 恒 null 与 `status` 三态枚举不变 |
| `code/scripts/csi_exchange.py` | **新增**（唯一生产交换与 Writer 模块） | `build_exchange_record`（唯一 M7→交换映射）、配置包预登记与 `sessions.json` 原子更新、`commit-ledger.jsonl` 追加/重放/截尾恢复、`CandidateResultWriter`（`write_from_consume` 唯一公开写入入口、路径/普通文件/大小/数量校验、不可变原子文件提交、冲突闩锁、容量到限停写）。离线导入 `server.identity` 与 `server.validate` 的唯一哈希/规范化函数，不复制算法 |
| `code/schemas/csi_candidate_exchange.schema.json` | **新增**（候选交换 Schema） | `csi-candidate-exchange/0.1` 交换包络结构定义；含 `m7` 内嵌对象约束、5 键 `window_config`、正式字段 null、`m7_disposition` 枚举与 `diagnostic_storable` const true 等；供黄侧 `jsonschema` 校验 |
| `code/tests/test_csi_explain.py` | 最小修改与补充 | 适配 `0.3` 两个新增键与 `effective` 来源（保留原 126 项断言语义，不删负例）；补：无 `adapter_meta` 早退有效门控参数稳定、顺序正常→当前 fault→恢复身份摘要稳定（adapter 已执行与适用早退）、`report_event` 返回 `interrupted`/`rejected` dict、`zone_cfgs` 按区传 `{zone: cfg}` 检查 |
| `code/tests/test_csi_exchange.py` | **新增**（交换/Writer/账本专项） | 覆盖 C02/C04/C05/C01 全部生产侧正反例（含真实 `consume` 产物端到端写盘、不可篡改来源拒绝、冲突/重启/孤儿/损坏/容量/两区 bundle 等） |

**黄明确不碰（除非负责人另行书面扩大授权）**：`code/web/**`（含 `identity.py`、`validate.py`、`repository.py`、`app.py`、全部前端文件）、`docs/CSI本地Web接口.md`（v0.3 原文保留，本合同作为 v0.3 之上的联合补充实现依据；若后续需合并修订 v0.3 另走双方确认）、既有其他 `code/schemas/*`、`.github/workflows/**`、`PROGRESS.md`、`handoff.md`、`RQ3` 相关文件、旧 stash。

### 12.3 Web（消费侧）P1 建议白名单（仅 Web 侧文件）

| 文件 | 变更性质 | 允许范围（严格限定） |
| --- | --- | --- |
| `code/web/server/identity.py` | 最小版本化扩展 | ① 新增 `EXCHANGE_DIM_STATES` 与 Exchange 分支的集合/资格校验（§7.5），在 `check_domain_sets`/`check_qualification` 内按 `payload.get("schema_version") == "csi-candidate-exchange/0.1"` 分流，**旧 v0.3 分支逻辑保持原语义逐字不动**；② `compute_scope_id`、`canonical_window_config` 规范化与哈希公式保持不变（它们是双方共享单一实现）；③ `check_window_bounds` 复用不变 |
| `code/web/server/repository.py` | Exchange 模式最小扩展 | ① `_load_manifest` 增加 `bundle` 校验（§6.4），无 `bundle` 的旧 scope 走原逻辑；② `reload` 在 Exchange 模式读取并重放 `commit-ledger.jsonl`（有界读取、完整行与尾片处理、缺失/损坏 fail-closed），只发布账本已提交且文件哈希匹配的最高 revision 窗口；孤儿 `.json` 不入发布视图；③ 显式忽略 `.jsonl` 账本与临时文件；④ 交叉核验 `m7.config_identity` 区摘要、顶层平面与 `m7` 关键字段一致、`diagnostic_storable is True`、`detail_missing` 非 true；⑤ 账本持久冲突/不可用与文件缺失/哈希不符映射到现有 `_conflicts`/`_unavailable` 与 HTTP 500/409 语义，保留内存视图失败保护 |
| `code/web/server/app.py` | 最小扩展 | ① `SERIES_METRICS` 增加 `csi_base_candidate`、`csi_adjusted_candidate`；② `_series_point` 按 Exchange 版本分支取真实 D1 峰值与候选聚合值、固定正式 `csi/level` 与 `headcount` 为 null、标注新 `metric_origin`；③ 其余 7 端点与错误包结构保持不变 |
| `code/web/server/validate.py`、`snapshots.py` | **不改（默认）** | `canonical_hash`/`strict_loads` 已满足共享规范；`snapshots.py` 现有冻结成员/TTL/字节预算逻辑满足合同。若 P1 实现中确需改动须先说明理由并确保既有测试全绿 |
| `code/web/frontend/src/providers/httpMapping.ts` | Exchange 版本化映射 | ① `ELIGIBILITY_BY_STATE` 增 `pending`、`not_evaluated`（映射到新增 `DomainEligibility` 或明确对应值）；② `mapMetric` 支持 D3 `raw.components` 对象（含 `normalized_0_1` 与 `reference_bounds.low/high`）、D4 `raw.deviation_ratio_0_1`（0–1 直读）、D7 `raw.wiring`/`raw.online_stats`、D8 `state`；③ `rawValue` 仅在 `local_eligible===true` 且 `state∈{valid,degraded}` 且窗口非 fault 时给数值（`mapMetric` 增传窗口状态参数）；④ `mapWindow` 显式处理 `sets_status="not_evaluated"`（不把 null 经 `strs` 静默当空集合 `[]` 渲染为 0，写 `setsStatus`）与 `statusReason` 生成（读 `candidate_qualification.reasons` 等）；⑤ 新 `mapHumanReview` 交换分支实现 C07 全 10 条（含 `cov<=1`、`peak>=0`、原始双资格与 `V` 一致、`evaluation_state!=="rejected"`、`binding_mismatch` 污染抑制）；旧分支保持原断言行为；⑥ 增加候选聚合/候选等级/确认/历史等级与机制证据的领域模型映射（见下文件） |
| `code/web/frontend/src/types/domain.ts` | 类型最小扩展 | `DomainEligibility` 增加 `'pending' | 'not_evaluated'`；`ZoneWindowSnapshot` 增加可选 `setsStatus`、`candidateBaseCandidate`、`candidateAdjustedCandidate`、`levelCandidate`、`confirmedLevelCandidate`、确认状态/历史等级只读字段（正式 `csi`/`level` 类型仍为 null）；`HistoryPoint` 按需增加 `value`/`metricOrigin` 以支持候选曲线 |
| `code/web/frontend/src/viewmodels/detailViewModels.ts` 及直接展示候选字段的详情/质量/历史组件 | 最小适配 | `ELIGIBILITY_LABEL` 增 `pending: '待接入（pending）'`、`not_evaluated: '未评估'`；展示候选综合分/瞬时候选等级/已确认候选等级（标“候选，未冻结”）、`last_known_level` 标“历史（含过期标记）”、机制 2 双来源分列、机制 3 提示与普通等级确认建议分开；`setsStatus="not_evaluated"` 时集合计数徽标显示“未评估”而非 `0`；未生产人数/面积显示 PENDING/`—`；历史趋势卡支持选择 `csi_base_candidate`/`csi_adjusted_candidate`/`peak_density`/`D1` 等真实来源 metric（候选等级不数值化） |
| `code/web/frontend/src/providers/httpProvider.ts` | 最小修改（C08 与 metric 参数） | ① `seriesPoints` 参数化 `metric`（默认保持 `"headcount"` 兼容），L498 断言改为核对请求的 `metric`，URL 与回显一致；② 实现无副作用 `validateScope`、同步 `commitScope` 或等效不可变作用域快照机制，消除 `scopeOf` 读取副作用对请求路径的影响；③ 保留 `windowRevWatermark` 共享水位与分页最终对账、一次 409 重试上限，HTTP 失败不回退 fixture |
| `code/web/frontend/src/state/appStore.ts` | C08 守卫收口 | 统一会话/选择代次（含 `S1→S2→同名S1` 单调令牌）与同步无 `await` 提交段；**移除事后补偿写与吞异常**（或实现经双方认可的等效隔离）；提交时推进 `epoch` 失效半旧请求；保留 `RequestGuard` 与既有并发串行主体 |
| `code/web/frontend/src/providers/types.ts`、`fixtureProvider.ts` | 接口同步（仅当接口新增方法时） | 同步实现 `validateScope`/`commitScope` 等接口以通过类型检查；**不改变** `fixtureProvider` 的合成数据值与 fixture 模式既有语义 |
| `code/web/tests/server/**` 与 `code/web/frontend/src/__tests__/**`（及必要的新增专项测试文件） | 新增与必要扩展 | 为上述 Exchange 分支、账本、C07、C08 增加真实正反例；**不删改**旧 W2 76/159/26 与 W1 29 断言的原始验收语义 |

**Web 明确不碰**：`code/scripts/**`、`code/schemas/**`、`code/tests/**`（黄侧算法/Writer 目录）、`docs/CSIM7输出合同与实施准备.md`、`.github/workflows/**`（公共 CI 根配置若需新增 Web 步骤须单独向负责人申请授权）、`handoff.md`、`PROGRESS.md`、RQ3。

### 12.4 跨文件共享函数的修改门禁

`code/web/server/identity.py` 的 `compute_scope_id` / `canonical_window_config` 与 `code/web/server/validate.py` 的 `canonical_hash` 由 Web 持有文件所有权、黄只读离线复用。P1 双方须共同遵守：**禁止在 Web 侧为局部便利改变这三个函数的输出格式或序列化口径**；若确需修改，必须先在本合同升版本并经双方同 HEAD 会签。双方在 CI/测试中各加一项交叉断言（黄侧测试用 `compute_scope_id` 生成 fixture 后由 Web 仓储重算接受；Web 侧测试用黄预生成的 manifest/包络核对 `compute_scope_id` 与 `canonical_hash` 结果一致）。

---

## 13. 联合验收设计矩阵（P1 验收条件，本轮不要求执行）

### 13.1 原 M8 w01–w03 覆盖（`docs/RQ2第三批CSI工程拆分.md` L305–320）

| 验收项 | 验收场景与输入来源 | 必须满足的 PASS 判据（精确到 HTTP、字段与状态） | 负责方与证据 |
| --- | --- | --- | --- |
| **w01 四态响应结构** | 使用 `ExplainContext.consume` 真实产物写入独立 Exchange 目录，覆盖 `B`（ok）、`A1` 或 `A2`（not_evaluable）、合法作用域未产窗区域（no_data）、顺序 `idx0→idx1` 当前 fault（业务 fault）；另模拟仓储同 rev 冲突/账本损坏（HTTP 5xx） | ① `ok`：HTTP 200，`status="ok"`，`candidate_score_releasable=true`，`csi_base_candidate/csi_adjusted_candidate` 为有限数，`level_candidate` 非 null，正式 `csi/level` 仍 null；② `not_evaluable`：HTTP 200，`status="not_evaluable"`，当前候选 base/adjusted/level 全 null，`quality` 面板完整，A1/A2 可靠双真提示可查询展示；③ `no_data`：HTTP 200，`status="no_data"` 且带正确 `identity` 与 `scope_identity`，磁盘上**不存在**对应 `no_data` `.json` 文件，前端人数/指标显示 null 占位、不补 0、不继承上一窗口；④ 业务 fault：HTTP 200，`status="fault"` 且带 `session_id/window_id`，候选值全 null，前端渲染故障视觉态而非加载失败页；⑤ 仓储/服务故障：HTTP 5xx（或规定 409）且响应体为 `{status:"fault", detail, at}`（无窗口身份），前端显示服务错误、不回退 fixture、不把旧值当当前 | 双方联合（黄供真实写盘产物，Web 起真实 HTTP socket 服务）；HTTP 响应原始记录与前端 Vitest/浏览器证据 |
| **w02 无数据时暂无数据态** | ① manifest 已登记 scope 与区域 B（`scope.zones` 与 `zone_static_digests` 均含 B），但 B 从未产生任何窗口结果；② 区域 A 有结果、B 无结果时 `/result/latest?zone_id=B`；③ 目录全新且未登记任何窗口 | ① `/zones?session_id=S&scope=...` 返回包含 B 的区域清单；② `/result/latest` 对 B 返回 **200 `status:"no_data"`**；③ `/series` 对 B 返回 200 `total=0, points=[]` 并正常签发空快照 token（此时携带该空快照再查 `latest` 仍为合法 200 `no_data`）；④ 前端切到 B 后当前 KPI、集合、等级、提示全部清空显示 `no_data`/null 占位，不残留 A 的数值，且**磁盘新增窗口 `.json` 数为 0**；⑤ 若 B 曾提交过最高 revision 后文件被删，则**不得**走本用例的 `no_data`，必须返回 409（见修订矩阵） | Web 主验，黄核对目录无伪造文件 |
| **w03 历史序列分页与时序正确** | 写入 ≥ 7 个真实 consume 窗口（含缺窗 index 跳跃、S<W 重叠窗口合法序列、A1 `not_evaluable` 与当前 `fault` 混合、含真实 `0.0` INMV 与 null `inmv`），`limit=2/3` 分页，查询 `metric` 分别测 `csi`（恒 null）、`level`（恒 null）、`csi_base_candidate`、`csi_adjusted_candidate`、`peak_density`、`D1` | ① 每页 `index` 严格降序且无重复（跨页合并后集合等于冻结集合），允许缺窗，不要求相邻窗口帧区间无重叠；② `from`/`to` 按视频相对 `start_ts` 筛选边界正确（含 `from=0` 边界值），`from>to` 为 400；③ 分页中途插入更高 `index` 新窗口或对旧窗口提交更高合法 revision：**冻结快照续页成员、顺序、每点 `value` 与 `content_hash` 对应内容不变**，不触发 409（除非触发序列级已知冲突/不可用规则）；④ 不带 token 的新查询看到新 revision；⑤ `csi`/`level` 点 `value` 恒 null；`csi_base_candidate` 在非当前发布窗点值 `value` 为 null（断点非 0）；候选等级不生成数值序列点；⑥ `httpProvider` 分页完成前若另一请求把某窗口推进到更高 revision，前端整次拒绝不部分提交、不污染共享水位 | Web 主验（HTTP 分页记录 + Vitest + 浏览器历史页） |

### 13.2 联合边界验收矩阵（覆盖任务书全部点名项与补充裁定反例）

| 边界编号 / 主题 | 具体测试操作（全部以真实链路或真实交错驱动，负向篡改仅作用于外部输入/磁盘以测防线） | PASS 判据 |
| --- | --- | --- |
| **J-A1：A1 可靠局部缺失端到端正例** | 真实 `consume` A1（`entry` + `region_purpose=None`）经 Writer 写盘 → Web HTTP → 浏览器区域详情 | Writer 接受（`diagnostic_storable=true`）并落盘 `status=not_evaluable`；磁盘 JSON 通过 M7 `0.3` Schema 与交换 Schema；HTTP 200；D1 原始峰值与 `inmv` 如实展示（`0.122449` / 本夹具实值），A1 双真机制 3 提示可见，普通等级确认建议独立区分；当前候选综合分与 `level_candidate/confirmed_level_candidate` 均为 null；`m7` 证据完整可读 |
| **J-A2：A2 corridor 局部缺失正例 + A1/A2 提示抑制反例组** | ① A2 正例；② 反例对（仅单变量差异）：低覆盖使 `coverage < coverage_min`、窗口 `usable=false`、标定无效 `calibration.valid=false`、D1 `degraded`（不入 V）、D1 `scoring_eligible=false` 或 `scoring_eligible_known=false`、D1 不在 `V` 或与 `raw_gate_eligible` 不一致、`peak_per_m2 < 0` 或 NaN（NaN 在 `strict_loads`/序列化层已拒）、覆盖率 `cov > 1`（负向构造测试校验器）、“全局合格但局部缺失 + 低覆盖”组合（更正后 J4）、`binding_mismatch=true` 且尝试发布提示 | 正例显示提示且分值/等级 null；所有反例 Web 服务端校验与/或前端 C07 复核抑制提示（`humanReview` 为 null 且给出 `humanReviewSuppressed` 原因），不出现从 `inmv`/综合分/high 等级反推的提示；正例低覆盖反例配对通过 |
| **J-B / J-B2：B 即时提示与 B2 保守、真实零值** | B（`level_candidate` 存在但 `confirmation.state=pending`）、B 无触发对照（抬高候选线独立 Context）、B2（`|V|=3`、`hint=null`、双真不成立）、C1 峰值等于候选线（严格 `>` 不触发）、真实 0（`inmv=0.0`、`resultant_R=0.0`、`coverage=0` 边界与 `n_excluded` 如存在） | B 提示显示且普通等级确认进度独立显示 pending（不提前冒充已确认等级）；B 无触发对照不显示提示；B2 存储诊断记录可查询但**不显示**机制 3 提示（`B2` 提示发布策略仍 PENDING，默认关闭）；C1 等于线不触发；所有真实 `0/0.0` 在 UI 显示为 0 而非 `—`/`null`，所有真 `null` 显示 `—` 不补 0 |
| **J-EARLY：配置早退、当前 fault、恢复与非法配置区分** | ① 同一合法静态配置顺序消费正常窗 → 窗口不可用 `interrupted` → 当前 M4 `fault`（`growth=None`）→ 下一正常窗（真实连续调用同一 `ctx`）；② 测试 P1 `effective` 公式使无 `adapter_meta` 的合法早退/产物与正常路径静态摘要一致；③ C7 `config_invalid` 与两区非空 `zone_cfgs` 子集导致的真实 `region_config_missing`（ROI 有 A/B，只传 `{A: cfgA}` 消费 B）；④ `zone_cfgs={}` 空字典调用 | ① 合法配置全程同一 `static_identity_digest`（及同一 bundle `config_version`/`scope_id`）；当前 fault 窗口可写盘并经 HTTP 200 `status="fault"` 查询展示，下一窗恢复后正常查询；② 各出口 `effective` 参数一致非 null；③ `config_invalid` 与 `region_config_missing` 在预登记或 Writer 处被拒（`illegal_config`），数据目录内不生成对应窗口文件、不覆盖已有结果；`region_config_missing` 测试使用两区非空 `zone_cfgs` 显式覆盖（补齐 §11.5 第 3 项证据）；④ 拒绝写，不借 `domain_sets=[]` 冒充已评估空集 |
| **J-MULTI：多区域 scope、空区与配置包隔离** | ① 两区 A/B 同一 bundle（manifest `zone_static_digests` 含 A、B）同一 `scope`：A 产窗、B 不产窗；② 区域 B 的 `zone_cfg` 改变（或同版本不同内容 references、或同版本不同 D6 admission 证据）：预登记生成新 bundle；③ 尝试同 `scope_id` 写入不同 `window_config`/`rules_config_version`/`config_version`；④ 跨会话借用 scope；⑤ 交换载荷 `config_identity.static_identity_digest` 与 bundle 中该区摘要不符（首错文件隔离测试） | ① 两区均共享同一 `scope_id`（若登记于同一 bundle），`latest?zone_id=B` 返回 200 `no_data`，`zones` 含 B；② B 的 `digest_B` 变、A 的 `digest_A` 不变（单区 `zone_cfg` 变化下），新 `config_version` 与新 `scope_id` 生成；新 scope 下 A 用新 Context 重新累计确认计数（不继承旧计数）；③ `compute_scope_id` 不符的文件被 `repository` 隔离；④ 跨会话 scope 404/隔离；⑤ 首错文件拒绝入库且不改变 manifest 基线 |
| **J-REV：修订幂等、冲突、恢复、重试 `generated_at`** | 对同一 `(session,zone,scope,index)`：① 同 `revision` 同字节提交两次（第二次用同一 `write_from_consume` 重试或恢复路径，验证 `generated_at` 未重生成导致冲突）；② 同 `revision` 不同内容请求；③ 更高 `revision` 合法当前结果；④ 更低 `revision` 到达；⑤ 冲突后只用同 `revision` 原内容重发；⑥ 冲突后提交严格更高 `revision` | ① 第二次幂等成功 no-op，目录只有一个最终文件，账本不重复推进该 key；② 拒绝覆盖且写入 `conflict_latch`（落盘 fsync），相关查询返回 500 冲突；③ 更高 revision 写新不可变文件并提交，HTTP 返回新 `revision`；④ 低 revision 被拒，当前仍高 revision；⑤ 冲突闩锁不自动解除（仍冲突）；⑥ 更高合法 revision 正常恢复 200（低 rev 冲突仅作诊断记录） |
| **J-RESTART：重启、崩溃孤儿、最高已提交缺失/损坏、账本损坏** | 独立进程重启 `build_server` 或全新 `Repository(data_dir)`（验证不依赖进程内 `_watermark`）：<br>R1 正常重启；<br>R2 注入“窗口 `.json` 已 rename 但账本未追加”崩溃点（可子进程 `os._exit` 或 monkeypatch 账本 fsync 前抛异常）；<br>R3 已提交最高 `revision` 文件被删除（低 rev 文件保留）；<br>R4 已提交最高文件内容被改为另一份合法 JSON（哈希与账本不符）；<br>R5 已提交最高文件变为坏 JSON；<br>R6 账本文件被删除（目录非空）；R7 账本中间完整行损坏/seq 跳号；R8 账本仅最后一行无 `\n` 半截残片；R9 后续提交严格更高 revision 恢复 | R1 与关机前完全一致；R2 孤儿文件不发布、不冒充当前（无其它已提交时 `latest` 合法 `no_data`/精确窗 404），health 报孤儿计数，后续同字节重试可正常补提交；R3 不复活低 rev、不报 `no_data`，`/result/window` 与 `latest`/`series` **409**；R4 **500** 冲突且重启后仍不解除；R5 **409**（不可解析最高已提交文件视为 unavailable）且不复活低 rev；R6/R7 **fail-closed**（运行中 reload 失败保留旧视图并 `last_reload_ok=false`；冷启动失败拒绝服务），绝不报 `200 no_data`；R8 忽略未换行尾片并正常服务此前完整已提交记录，Writer 追加前先截断尾片；R9 以更高合法 revision 恢复 200 |
| **J-LEDGER-CAP：容量上限与到限停写** | 模拟接近文件上限（或用可配置测试钩子把测试实例限额调小并同时断言生产常量不变：窗口 `.json` `20000`、单文件 `5 MiB`、manifest `1 MiB`、账本字节/行上限） | 到限前正常提交；到限时 Writer 明确报错停写，**不自动删除/覆盖旧文件**；Web 扫描行为有界且不阻塞（FIFO/设备/符号链接在制造测试中被拒），health 如实反映容量/损坏状态 |
| **J-UNPROD：未生产人数/趋势、D2/D5/D7/D8 边界与词表版本差异** | 查询任意 Exchange 窗口的 `counts` 与 `series?metric=headcount`；检查 D2/D5 `pending`（含其在 `V` 且 `scoring_eligible=true` 样本）、D6 `not_applicable`（open 区）、D7 默认 `missing` 与显式 `allow_d7_candidate=True` 两态、D8 `diagnostics`；检查 `detail_missing` 注入 | 人数/面积恒 `null`、UI 标 PENDING，没有任何密度×面积推算代码或数值；D2/D5 `state=pending`、`inmv=null` 且 Web 交换校验通过（旧 v0.3 校验器对同样数据仍按旧规则处理旧 fixture）；D8 `state=diagnostic_only` 不进任何集合、`slope_per_min` 不伪造；交换记录 `detail_missing:true` 被服务端拒收；旧 W2 fixture（含 `no_data` 文件、`detail_missing` 历史回放）全部原测试通过 |
| **J-IDENT：非法身份、非法修订、路径与文件安全** | `revision=1.0`（float）、`True`、`0`、负值、字符串、`1000001`；`index` 负/超界；`frame_start != index*S`；`S>W`；`last_valid_frame` 与 `last_valid_ts` 只给一个；`last_valid_frame` 越界或回取前窗；`session_id=".."` / 含 `/` / 符号链接文件 / FIFO / `.tmp` 半写文件 / `.jsonl` 账本被误扫 | `consume` 入口对非法 revision/generated_at 抛 `ExplainError`（M7 当前 `_strict_positive_int` 注意：L140–143 对 `float 1.0` 在 `_strict_positive_int` 内转 int，但 `consume` L1380 先 `isinstance(revision, int)` 拦截了 float 1.0——P1 测试以 `consume` 实际先验拒绝为准）；Writer 与 Web 对全部非法身份/路径拒写或隔离，无路径逃逸、无 FIFO 阻塞（写后 3 秒内返回明确失败）、临时文件与账本永不出现在 `/result` 响应 |
| **J-J3 / 快照与一次重试（含 J3、J14 真实 deferred）** | ① 冻结 series 后提交新合法 revision → 用旧 token 续页；② 非分页 `/result/window?snapshot=` 在该窗口修订后请求；③ token 跨 session/zone/scope/metric/from/to 复用；④ token 过期（测试缩短 TTL）或伪造 token；⑤ 旧快照对应原非空视图被删至不可用；⑥ **真实 deferred（J14）**：首屏 rev1 过检后 `await` 次页，期间详情请求返回该窗口 rev2 并已提交共享水位，再完成 series 分页 | ① 续页 200，冻结成员与点值保持 rev1 不变（不因新合法 revision 自动 409）；② 非分页核内容指纹不符 → 409；③ 任一身份/metric/from/to 不匹配 → 409；④ 过期/伪造 token → 409；⑤ 已知 unavailable/冲突按规则 409/500；⑥ 前端分页完成后与共享 `windowRevWatermark` 最终对账发现 rev 低于已见 rev2 → **整次 series 拒绝、不部分提交、不更新水位**；由上层发起不带旧快照的一次重查可恢复拿到 rev2（前端保留 409 重试上限一次，不无限循环） |
| **J-ENDPOINT 词表（J1）与旧/新隔离（J2）** | 按各端点自身合同核对响应形状（不要求 7 端点响应同形）；新交换目录与旧 W2 合成 fixture 目录分别跑测试 | `latest/window` 返回窗口载荷本身，`latest` 无数据返回带 `identity` 的 `no_data` 包，`quality/latest` 用 `window_status` 表达业务窗口状态且外层 `status` 为 `"ok"`，`zones` 返回字符串数组，`series` 返回分页包，`health` 返回健康字典——全部与 `app.py` 及本文档 §8.1 一致（J1 按各自合同验收，不强求同形）。旧 W2 fixture 目录在无 `bundle`/无账本模式下行为与合并基线完全一致（J2） |
| **J-M6-FEEDBACK：`report_event` 反馈与状态消费** | 调用 `ctx.report_event` 接受事件（合法 `observed_at_s`）与过期事件（早于 `_last_window_end_s`），再消费下一窗口 | 返回值分别为底层 `interrupted`（计数清零、原因 `event:...`）与 `rejected`（`stale_event`、`tracker_state_unchanged=true`）结构化 dict；非法 event_type 抛 `ValueError`；不产生窗口文件；下一窗经 `consume` 正常从打断后状态重新累计 |
| **J-BROWSER：浏览器实际展示、多宽度与零外部请求** | 用真实 HTTP 服务托管生产构建 `dist`（`vite build`），浏览器连本地 `127.0.0.1` 服务与真实 consume 数据集：四态切换、A1/A2 提示展开与抑制提示说明、B/B2、候选综合分与候选等级展示、正式 CSI/level null 占位、历史多页与快照修订交互、多区域同 scope 查询与空区 no_data、375px / 390px / 1280px（桌面）视口、离线断网/服务不可达时错误态 | 页面展示与本文档 C01/C05/C07 逐项一致（无正式分值/正式等级冒充、无候选等级转数值趋势、无未生产人数 0 填充、无历史等级冒充当前）；375/390 无横向溢出、桌面布局正常；`windowRevWatermark` 与 C08 守卫在真实异步交错下无旧数据倒写；**网络面板记录外部请求数为 0**（仅同源本地 HTTP 请求）；服务断连时显示可见错误且不回落 fixture；`npm run build`（含 `vue-tsc`）与 `check:offline` 通过 |
| **J-REG：已结项主体非回归** | 完整重跑 csi-rules 十步骤（含 M7 新断言）、W2 服务端与前端全套回归 | 原 csi-rules **1149 PASS / 0 FAIL** 基线及 M7 原断言全绿（适配 `0.3` 新增键的机械期望除外且不得删语义断言）；W2 原服务端 **76**、Vitest **159**、HTTP **26**、W1 浏览器 **29** 主体断言全部保留通过（Windows 有跳过项须如实注明平台与 skip 原因，公共 Linux 全量不 skip 为验收依据）；公共双 CI 各 **13/13 success**（若 Web CI 未接入公共根 job，则如实报告本地与归档证据，不冒充公共 CI 覆盖） |

### 13.3 会签附录 J 编号与 v3.47 裁定对应速查

| v3.47 提及编号 | 本文档落点 |
| --- | --- |
| J1（各端点按各自合同，不强求同形） | §8.1、J-ENDPOINT |
| J2（区分旧 W2 fixture 与新交换记录） | §8.4、J-UNPROD / J-ENDPOINT |
| J3（新合法 revision 不使所有旧快照续页自动 409） | §8.3、J-J3 |
| J4（全局合格局部缺失正例与低覆盖反例；更正报告写反） | §9.3、J-A1 / J-A2 |
| J5（当前候选值/确认等级/历史 `last_known_level` 分离） | §7.4、C05 矩阵与 J-A1/J-B |
| J6（B2 提示不发布且当前候选规则独立） | §3.3、§9.3、J-B2 |
| J9（合法早退 vs 真正非法配置） | §3.1–3.2、§5.3、J-EARLY |
| J11（持久水位/崩溃/损坏与合法更高恢复） | §4.5–4.8、J-RESTART |
| J14（真实 deferred 跨页竞态） | §8.3 第 4 点、J-J3 第 ⑥ 项 |
| 其余 Web 审计报告 J 编号与 A.1–A.6 原文未直接获取 | 见 §14 PENDING-W2 项，由 Web 在同一 PR 会签核对 |

---

## 14. 待决事项与双方会签记录

### 14.1 显式 PENDING / 未冻结清单（不得以口头同意替代）

以下事项按补充裁定与 v3.46–v3.48 如实登记。**其中标 [合同内默认已明确] 的项已有保守默认值，可在 P1 按默认值实施而不阻塞会签，但其未来放宽仍属 PENDING；标 [需会签确认] 的项请 Web 在本次会签中明确表态后收口。**

| 编号 | 事项 | 当前默认 / 状态 | 阻塞级别与负责人 |
| --- | --- | --- | --- |
| PEND-01 | **B2 型机制 3 提示发布策略** | 默认保守不发布（M7 已 `recommended=false`，Writer 可存诊断记录但 Web 不显示提示） | [合同内默认已明确] 默认关闭；未来是否开放 B2 为 PENDING，需双方另行会签。负责人（未来调整）：黄+Web+总控 |
| PEND-02 | `empty_valid_set` 与 `unmatched_computable_conditions` 两 M4 分支实测映射 | 无实测样本；当前一律不发布机制 3 提示 | [合同内默认已明确] 默认不发布；P1 补实测或继续 PENDING（黄） |
| PEND-03 | `n_excluded_pairs` 排除留痕计数、`area_m2` 独立展示来源、真实人数 `headcount`、v0.3 形态 `trend/slope_per_min` 数值来源、D2/D5 生产评分值与正式聚合接入、D7 正式接线（非 debug 显式候选） | 人数/面积等无来源保持 `null`/`PENDING`；D2/D5 `pending` 不产出 INMV；D8 `slope_per_min` 不伪造；D7 区分默认/显式候选 | **PENDING**（不在 P1 自动纳入，禁止推测补齐）；后续算法与数据负责人 |
| PEND-04 | `data_origin="authorized"` 与 `run_mode="live"` | P1 仅 `synthetic/replay/candidate`；W2 与 M7 现有 Schema 均拒绝 authorized/live | **PENDING / HOLD**（真实采集授权、live 时钟锚点另行会签）；负责人 |
| PEND-05 | 正式 `csi`/`level`、正式评分许可与正式 Schema 冻结、候选参数冻结（40/70、N=3、min_valid_domains=4、测试密度候选线等） | 全部未冻结/未开通：`csi/level` 恒 null，`formal_scoring_permitted` 恒 false，候选阈值保留 `candidate` 与未冻结标注 | **PENDING / HOLD**（须 P1–P6 受控验证及后续专项授权）；负责人 |
| PEND-06 | Web 审计报告 `outputs/M8-W3-P0消费侧独立审计.md` 正文及附录 A.1–A.6 原文核对（含 v3.47 未逐一点名的 J 编号） | 黄未直接读取到原文；v3.47/v3.48 与总控补充裁定已全部吸收 | **[需会签确认]** Web 在本 PR 核对 C01–C08 无遗漏冲突后确认 `ACCEPT` 或列出 `ADJUST`（Web Agent） |
| PEND-07 | 交换包络细节命名确认：`schema_version = "csi-candidate-exchange/0.1"`、`config_version` 前缀 `"cfgpkg-"+64hex`、新 series `metric_origin` 标签字符串（§8.3 表建议值）、`scope_id` 沿用 `"sc-"+16hex` | 本文已给出具体完整方案，非模糊待定 | **[需会签确认]** Web 对 C04/C05/C06 会签确认或提出最小 ADJUST；双方在同一 HEAD 收口后视为 P1 冻结输入 |
| PEND-08 | 公共根 CI 是否新增 Web 测试步骤 | 本合同不授权改 `.github/workflows/**`；P1 公共双 CI 13/13 只证明其已覆盖的步骤 | PENDING（如需扩大根 CI 白名单须负责人单独授权，不在 P1 默认范围）；负责人 |
| PEND-09 | live 模式下视频相对时间到 Unix 墙上时钟的可信转换锚点 | 当前 `run_mode` 仅 `replay`，无实时观测陈旧计算 | PENDING（与后续 live 准入一并处理，当前禁止用 Unix−视频秒计算观测陈旧） |

### 14.2 会签规则（双方必须针对同一个精确 HEAD 签署）

1. **本轮首轮提交（黄）**：本文件随 Draft PR 首次提交，作者为黄侧唯一共享合同作者。此时状态为 **PENDING Web 消费侧会签**，不代表双方已会签完成。
2. **Web 会签方式**：Web Agent 读取远端 PR 精确 HEAD（核对 Tree、Base、diff 仅本文件）后，**在同一 PR 发表评论**（不直接推送到黄分支、不另建 PR 或竞争文档），逐项给出：
   - `C01`（发布与存储许可）：`ACCEPT` / `ADJUST`（具体条款与反例）/ `PENDING`（所需证据）
   - `C02`（Writer、文件与账本持久化合同）：同上
   - `C03`（静态身份、五字段 `window_config` 与 `report_event`）：同上
   - `C04`（配置包、`config_version`、`scope_id` 与 manifest 登记核验）：同上
   - `C05`（完整字段矩阵、词表版本化与唯一映射责任）：同上
   - `C06`（GET 查询、快照分页、HTTP 错误码与旧 fixture 兼容）：同上
   - `C07`（四态展示与 C07 人工核查 10 条复核条件）：同上
   - `C08`（生产侧承诺与 Web scope/代次边界配合）：同上
   每条评论必须注明**所审精确 HEAD SHA**。
3. **统一收口与终签**：黄根据 Web `ADJUST` 意见统一修改本文件（如需变更任务范围先报告负责人，不自行扩大）并推送新 HEAD。Web 对收口后的新 HEAD 逐项复核，双方在同一 PR 分别留下针对**同一个精确 HEAD SHA** 的明确 `ACCEPT`（或若仍有分歧则如实标 `PENDING`，不得提交总控假称一致）。任何一方在新 commit 后都须重新确认 HEAD，不得以旧 HEAD 的 ACCEPT 顶替新 HEAD。
4. **停工点**：双方同一 HEAD 会签完成后，黄保持 Draft、**不解除 Draft 合并、不自行 merge、不进入 P1**，将 PR 链接、精确 Base/HEAD/Tree、双方会签评论链接与 CI 状态提交负责人独立审查。负责人独立 ACCEPT 并下发 P1 授权前，一切生产与 Web 代码实施保持 **HOLD**。

### 14.3 会签记录表（随会签推进由黄在同一文件内如实回填）

| 角色 | 姓名 / Agent 身份 | 针对 HEAD SHA | C01–C08 裁定 | 证据（PR 评论 URL / 本地复核范围） | 状态与时间（UTC 或本地时区标注） |
| --- | --- | --- | --- | --- | --- |
| 生产侧合同主笔（作者） | 黄（黄侧 Agent 提交） | 见 PR 首次提交精确 HEAD（以 PR 页面/远端 `git rev-parse` 为准，本文件内不预填未产生的提交哈希以免自指失效） | 提交 C01–C08 设计稿供会签（生产侧方案自洽性已由本文 §11 实测与原型核验支撑） | 本文 §11 实际 `consume` 脚本与输出哈希；分支 `rq2/m8-w3-contract-p0` | **2026-12-26 已提交 Draft 会签请求（Asia/Shanghai）** |
| 消费侧审计与会签方 | Web Agent | PENDING（待黄 Draft 创建后由 Web 填写精确 HEAD） | **PENDING**（待逐项 C01–C08 会签） | PENDING | **PENDING** |
| 收口后生产侧终签 | 黄 | PENDING（待 Web 首轮意见后统一收口 HEAD） | PENDING | PENDING | **PENDING** |
| 收口后消费侧终签（须与上一行同一 HEAD） | Web Agent | PENDING | PENDING | PENDING | **PENDING** |
| 负责人独立审查 | 邓（负责人/总控） | PENDING | 不在本表代签，须负责人独立裁定 | PENDING | **PENDING / P1 HOLD** |

---

**合同结束声明**：本文件为 M8/W3-P0 唯一共享候选交换合同。它冻结的是经双方会签后的**候选工程交换接口依据**，不冻结正式 Schema、不冻结候选参数、不授予正式评分许可、不授权 P1 生产实施、不启动 M9/W4；`formal_scoring_permitted` 与 `csi/level` 保持恒 false / null，D2/D5 `pending`、D7 显式候选区分、D8 `diagnostic_only`、RQ3 原纪律与旧 stash 保留纪律全部不变。

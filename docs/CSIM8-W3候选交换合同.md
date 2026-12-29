# CSI M8/W3 联合候选交换合同（P0 设计会签稿）

> **状态**：P0 共享合同 Draft（PR #34）。Web 首轮会签（评论 `8151190688`，针对初稿 HEAD `daa3e434…`）对 C03–C08 设计主体 `ACCEPT`、PEND-06/07 确认可关闭，对 C01/C02 各提 1 项限定 ADJUST；总控 v3.50 裁定 **ADJUST WITH PARTIAL ACCEPTANCE**，本轮仅限定收口 C01/C02 及直接关联的枚举、矩阵、白名单建议与会签记录，待 Web 对新 HEAD 限定复核后双方在同一精确 HEAD 分别发表明确 `ACCEPT`（终签以 PR 评论绑定 SHA 为准）；**未冻结**。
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
| 初稿会签精确 HEAD（Web 首轮已审） | `daa3e4346930d93080b01d6596b9a91164a2fc7b`；Tree `f1c130d840d6a63605658941f184d85eeb6cf7be`；当时累计 diff 仅新增本文件 `+1991/-0` |
| 本轮收口前最新 `origin/main`（handoff v3.50） | `897f5bc071c3c8e2a0c5fe4965aed7acb20a55ba`；Tree `efdd23b1fc573852b97ab609b4ad1026e62067d8`（2026-12-29 已用 `git -c http.proxy= -c https.proxy= fetch origin main` 实测拉取核验） |
| v3.50 main 增量与实际 merge base | `git diff 02fa4c1..897f5bc --stat` 实测**仅改 `handoff.md`**（v3.48→v3.49→v3.50，共 +18/-6 行；`code/`、`docs/`、`.github/` 零变化）；`git merge-base HEAD origin/main` 实测仍为 `02fa4c1bbb76536af3e1fe18966f22ed74630885`。按 v3.50 裁定不为 handoff-only 同步反复 rebase/合并改变合同分支基线 |
| 首轮会签与本轮裁定 | Web 正式会签评论 [issuecomment-8151190688](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/34#issuecomment-8151190688)（所审 HEAD `daa3e43…`，C01 ADJUST-C01-1、C02 ADJUST-C02-1，C03–C08 ACCEPT，PEND-06/07 声明可关闭）；总控 v3.50 裁定 **ADJUST WITH PARTIAL ACCEPTANCE**：仅允许收口 C01/C02 及其直接关联枚举、矩阵、白名单建议和会签记录，不重开 C03–C08 设计主体 |
| main 增量范围 | `git diff 30bb4713..02fa4c1` **仅改 `handoff.md`**（v3.46→v3.47→v3.48）；`git diff --stat 30bb4713..02fa4c1 -- code docs .github` 为空，业务源码/文档/CI 与 `30bb4713` 完全一致 |
| 分支起点（PR Base） | 基于最新 `origin/main` `02fa4c1bbb76536af3e1fe18966f22ed74630885` 创建 `rq2/m8-w3-contract-p0`；`30bb4713`、`214e93f` 均为其祖先 |
| M7 已合并提交 | `61c7bb8a683bdc2ec2c779b0cf1ce9ba6d19c04b`（`git merge-base --is-ancestor ... 30bb4713` 通过）；PR #33 已 MERGED / CLOSED，**不复用** |
| W2 已合并提交 | `0718ef3abe16729353d0a88366a1e0abbfa42ad3`（ancestor 核验通过）；PR #30 已 MERGED / CLOSED |
| CI 与回归基线 | 据 handoff v3.46/v3.47 登记：M7 合并后 CI `51768678397` 与 v3.45 CI `51768822140` 均 13/13 success，CSI 十步骤 1149 PASS / 0 FAIL；v3.46 CI `51769359311`、v3.47 CI `51930987422` 13/13 success。P0 不重跑全部已结项算法测试（本轮本地实测见 §11） |
| 开放 PR 状态 | 创建分支前 `gh pr list --state open` 返回 `[]`（无竞争 PR） |
| 旧 stash | `stash@{0}: On rq2/csi-dwell-online-v1: WIP: local edits on csi-dwell-online-v1 before RQ2 window integration` 原样保留，未触碰 |
| 本轮（v3.50 限定收口）diff 白名单 | 相对初稿 `daa3e43` 增量**仅修改** `docs/CSIM8-W3候选交换合同.md` 一个文件；相对 merge base `02fa4c1` 累计 diff **仍仅为新增该 1 个文件**。不改生产代码、Schema、测试、CI、`PROGRESS.md`、`handoff.md`、RQ3；保持 PR #34 Draft |

### 0.2 已实际阅读的源码与文档（均以合并后实际代码为准）

- `docs/RQ2第三批CSI工程拆分.md`（M8 定义与 w01–w03 在 L305–320；M7 L290–303）。
- `docs/CSI本地Web接口.md` v0.3（§一–§八；注意其 L8/L122/L212 等处“M5 尚未实施”以及 L559“M7 尚未实现”为**历史草案表述**，仅作历史留痕，**不作为当前实现状态**：当前 M5 `csi_aggregate.py`、M6 `csi_level.py`、M7 `csi_explain.py` 均已实施并合并，B 场景实测 `aggregate_state="aggregated"`）。
- `docs/CSIM7输出合同与实施准备.md`（含 v3.36/v3.38/v3.43 更新；其早期表格中的 PENDING 已按最新 v3.43/v3.44 收口状态理解）。
- `code/scripts/csi_explain.py`（1475 行全文，HEAD `02fa4c1`）、`code/scripts/csi_rules.py`（`validate_params` L105–177、`normalize_window_config` L180–203）、`csi_window_integration.py`（L859–915、L916–1010）、`csi_window_adapter.py`（L405–436）、`csi_level.py`（L300–355、L405–620、L629–1041）、`csi_aggregate.py`（L166–180、L617–650）、`rq2_joint_consume.py`（L336–373）。
- `code/schemas/csi_result.schema.json`（draft-07，`$id = csi-result-candidate/0.2`）。
- `code/tests/test_csi_explain.py`、`code/tests/test_csi_explain_checkpoint.py`、`code/tests/test_csi_window_integration.py`（场景夹具与真实调用方式）。
- `code/web/server/repository.py`、`identity.py`、`app.py`、`validate.py`、`snapshots.py` 全文。
- Web 前端：`code/web/frontend/src/providers/httpMapping.ts`、`httpProvider.ts`、`src/state/appStore.ts`、`src/types/domain.ts`、`src/viewmodels/detailViewModels.ts`（相关片段与全文）。
- `handoff.md` v3.41、v3.44、v3.46、v3.47、v3.48，以及 `origin/main` `897f5bc` 上的 v3.49（初稿交付与双 CI 1149 PASS 记录）与 v3.50（`ADJUST WITH PARTIAL ACCEPTANCE` 限定收口裁定原文）。
- 负责人转发的任务/裁定材料：`M8/W3-P0｜联合候选交换合同设计与生产侧会签`、`M8/W3-P0｜消费侧独立审计后的总控补充裁定`，以及本轮《PR #34｜M8/W3-P0 最终限定合同收口》。
- PR #34 Web 消费侧正式会签评论 `id=8151190688`（2026-12-28T13:05:59Z，`https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/34#issuecomment-8151190688`，针对初稿 HEAD `daa3e434…`，全文已读取核验）。

**证据来源分级说明（保留如实声明）**：Web 本地报告 `outputs/M8-W3-P0消费侧独立审计.md` 及其附录原文不在仓库中，黄侧工作区亦未检索到该文件，因此黄**仍未直接读取报告原文件**。Web 在正式会签评论 `8151190688` 中声明持有正文 §0–§13 及附录 A.1–A.7（含 v3.48 两处勘误）原文，逐项给出 J1–J16 与合同章节/验收编号的映射（J11 对应 §4.5–4.8/J-RESTART，J14 对应 §8.3/J-J3⑥ 等），并声明 PEND-06 可关闭；总控 v3.50 已接受该覆盖与命名确认，并要求在最终 HEAD 完成签署确认（见 §14 PEND-06/07 与 §14.3）。本文不将“Web 声明持有并核对”写成“黄已直接读取原文件”。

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
| M7 内部候选 Schema `schema_version`（位于 `m7.schema_version`） | 当前代码为 `csi-result-candidate/0.2`；**P1 最小补丁提议升为 `csi-result-candidate/0.3`**（仅因新增两个显式结构化键 `m7_disposition`（固定为 §3.2 **六值枚举**）、`domain_sets_evaluated` 并调整 `gating_params.effective` 来源，避免同版本字符串对应两种必填结构） | 黄。候选 Schema，仍未冻结为正式 Schema |
| 候选交换载荷版本 `schema_version`（交换顶层） | **`csi-candidate-exchange/0.1`**（本合同提议值，随双方 C01–C08 会签在本 HEAD 冻结用于 P1 实施；非正式 Schema 冻结） | 黄主笔映射，双方会签 |
| 轨迹接口契约 `contract_version` | 交换顶层 `contract_version: "1.2"`（沿用 v0.3 轨迹契约声明）；M7 内部 `contract_version = "csi-candidate-contract-0.2"` 原样保留于 `m7.contract_version`，不覆盖 | W2 `identity.py` 不校验该字段；仅作留痕，禁止拿它当 scope 配置身份 |
| 规则与配置身份 `rules_config_version` / `config_version` / `window_config` | `rules_config_version` 取非空字符串（`config_identity.rules_config_version`，当前为 `"csi-rules-v3.1"`）；`config_version` 取配置包内容身份（§6）；`window_config` 为交换 5 字段快照（§5.1） | `config_version` 是内容身份，不是人工版本标签 `ref-cand-0.1` |

**M7 `rules_config_version` 可空陷阱（实测）**：`m7.rules_config_version` 在 M2 早退出口为 `null`（`csi_result.schema.json` L74 允许 `null`，`05_C7_early_fault.json` 实测 `rules_config_version: null`），而 `identity.compute_scope_id` L87–88 强制非空字符串。因此**交换顶层 `rules_config_version` 必须取自非空的 `m7.config_identity.rules_config_version`（即 `cr.RULES_CONFIG_VERSION`）并与配置包登记值逐字相等**；若 `m7.rules_config_version` 非 null 还须与之相等。绝不直接用可空的 `m7.rules_config_version` 计算 `scope_id`。

---

## 2. 端到端数据流与唯一映射责任

### 2.1 唯一数据流（只读 GET，无 HTTP 写端点）

```
[串行生产侧，黄]
ExplainContext（每实例绑定单一 session_id + 单一 zone + 单一静态配置，同实例严格串行；绑定存活 context_binding_token）
  │  唯一可信生产入口（所有窗口 consume 与 report_event 均经 Writer 锁内临时 Context 试消费）
  ▼
CandidateResultWriter.write_from_consume(ctx, consume_kwargs, *, bundle_ref, revision, generated_at, ...)
  │  锁内预检（登记/参数/revision 水位/容量/无未决 intent/存活 Context 令牌；同 rev 已提交走账本 no-op 不消费）
  ├─ 受控临时 Context（trial_ctx = deepcopy(ctx)，含身份/tracker/确认/时间/事件水位）调用真实 trial_ctx.consume
  ├─ 得到真实 m7_result（含六值 m7_disposition）→ 非可写类立即拒写（原 ctx 零污染、无 intent/文件/账本写入）
  ├─ 生产侧唯一映射 build_exchange_record(m7_result, bundle, ...) + JSON Schema/语义/大小校验 + 独立重算 disposition
  ├─ 原子持久化可信待提交意图 w/_intents/<id>.intent（绑定 key/rev/固定 generated_at/输入身份/精确结果字节/哈希）
  ▼
持久提交阶段（任何失败/崩溃均不重新 consume、不换 rev、不改 generated_at，凭 intent 同字节恢复）
  ├─ 不可变窗口 .json（临时文件 fsync + 原子改名，新 rev 新路径不覆盖）
  ├─ commit-ledger.jsonl 追加账本行 + flush/fsync（完整行未进 head 前缀前对 Reader 不可见）
  └─ commit-head.meta 原子替换（提交点：head_rev+1，钉死 ledger_bytes/ledger_seq/ledger_chain_sha256 与 manifest 哈希）
  │
  ▼（仅持久提交点确认成功后）
正式 Context 状态仅提交一次（提交 trial_ctx 的 tracker/身份快照，不重跑 consume）→ 收尾 intent → 才允许下一窗/事件
  │
  ▼
[消费侧，Web（严格只读，不写任何文件，不触发计算）]
W2 Repository.reload（一致快照：读 head H1 → manifest 字节哈希 → 只读 [0, H1.ledger_bytes) 账本前缀并核链式哈希
  → 复读 head H2 一致后核验不可变文件哈希与六值/配对 → 内存锁内一次性原子发布；未提交尾部与孤儿永不发布）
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

### 3.1 核心问题：M6 `rejected` 与 `interrupted` 多义性（源码行号与实测证据）

静态阅读与实跑共同证明，**不能**用 `status`、`publishable` 或 `evaluation_state=="rejected"` 任一单字段决定 Writer 是否写入，也**不能**采用“`rejected` + 非旧窗游标 + `status=="fault"` 即自动判 `current_fault`”的漏洞封底：

1. **M7 `publishable` 与 `status` 的来源**：`publishable` 仅为 `status == "ok"`（`csi_explain.py` L1167）；`status` 在 L1041–1047 组装——只要 `raw_gate == "fault"` 顶层就是 `"fault"`，否则仅当 `aggregate_state == "aggregated"` 且 `evaluation_state ∈ _M6_CURRENT_STATES`（`"evaluated","idempotent_replay"`，L127）时为 `"ok"`，其余均为 `"not_evaluable"`。
2. **M6 `rejected` 分布在大量不同分支**（`csi_level.py` 实读行号）：
   - L656–663：`unidentifiable_input`（`ident` 或 `win` 非 dict）——**既**包含集成/身份异常，**也**包含 A1b 这类合法当前业务 fault：因为 `_extract` L405/L413/L430 从 **`m5.identity_echo` 与 `m5.window`** 取身份和窗口，而 M4 `fault` 时 M5 合法未聚合（`aggregate_state="not_aggregated"`），M5 的 `identity_echo`/`window` 为 `None`，于是 M6 在 L657 早退返回 `rejected`（`window=None`、`window_end_s=None`、`tracker_state_unchanged=True`）。与此同时，**集成层与动态窗口证据仍然完整**：实测 A1b 的 `out.identity_echo.identity` 包含全部 `_IDENTITY_KEYS`、`out.window` 为 `{"index":1,"frame_start":10,"frame_end":19}` 并与 `joint.dynamic_digest.windows[1]` 一致。这就是“合法业务 fault 即使 M6 未提供完整 `window`，也可依据同次可信请求与集成证据定位”的源码依据。
   - L669–675 `identity_incomplete`（缺 `_IDENTITY_KEYS`）、L689–695 `window_time_identity_invalid`（帧号/索引非非负严格整数或 `fs>fe`）、L699–707 `scope_unserializable`、L708–717 `scope_mismatch`（M6 内部 `_scope` 与本次 `_scope_of` 指纹不一致）——全部返回 `rejected` 且 `tracker_state_unchanged=True`。若此时 `out.raw_gate_state` 恰为 `fault`，M7 `status` 也会被置为 `fault`；**这类身份错配/时间非法绝不可写**。
   - L719–737 `out_of_order_window`/`watermark_collision`、L767–787 `within_break_watermark`/`stale_window_replay`/`watermark_collision`：旧窗/乱序/事件或打断水位拒绝（禁写）。
   - L755–762 `observation_time_not_finite`：`fe/fps` 溢出为 `inf` 或 `OverflowError`（如 `fe=10**308`、`fps=1e-9`）→ `rejected`（禁写，时间非法）。
   - `report_event` 过期事件 L901–908 `stale_event` 也返回 `rejected`（事件入口本身不产生窗口文件，见 §5.4）。
3. **M6 `interrupted` 同样多义**（L738–746、L788–836）：帧数学失败（`S>W`、跨度非 W、`idx*S!=fs`、`fps` 非法、时间基不符，L739–746）会 `_break_locked` 后返回 `interrupted`；对账失败（`_reconcile` L448–505 的 `m5_reconciliation_mismatch` 等）、`content_key_invalid`（L797–805）与真实质量不可用（A1/A2/B2 的 `m5_not_aggregated`）都在 L791–796 走 `interrupted`；未打断同一窗口 `content_key` 不一致（`window_content_conflict`）在 L829–836 走 `interrupted`（其前 L820–828 同内容才返回 `idempotent_replay`）。此外 `_output` 出口序列化守卫 L995–1040 触发时会回滚并返回 **`evaluation_state="not_evaluable"`** 的安全兜底对象。
4. **同窗内容冲突 vs 身份错配必须区分**：前者（M6 已到达 L829）说明身份/窗口/帧数学/作用域均合法、只是同一未打断窗口的内容发生修订冲突，M6 保守打断并令当前候选分/等级 null——合同允许以**更高 revision 发布保守 `not_evaluable`**（避免 Web 继续展示旧 `ok` 分值冒充当前）；后者（`integration_rejected` 抛异常、`scope_mismatch`、`static_config_changed`、身份/时间非法）属于身份或来源不可信，**一律禁写**，绝不以“同窗修订”名义写入。

因此合同规定：禁止 Writer/Web 通过 `rejection_reasons` 中文字符串模糊匹配判断任何分支，也禁止任何“未识别组合默认落入可写”的兜底。改由 M7 内部基于**结构化字段 + 消费前跟踪器快照的正向定位谓词 `P_pos`** 产生显式六值枚举 `m7_disposition`，且前三可写类**必须**逐一通过 `P_pos` 正向准入。

### 3.2 P1 M7 最小补充的两个显式字段与六值分类（仅 P1 实施，本轮不改代码）

在 `code/scripts/csi_explain.py` 内部（M7 可直接访问 `joint`、`loaded`、`out`、`agg`、`lv_trial`、请求参数与消费前 `self._tracker`），计算并输出两个必填键（同步 `csi_result.schema.json` 升 `csi-result-candidate/0.3` 与专项测试）：

1. **`domain_sets_evaluated`**（严格布尔）：`out.get("gating") is not None and out.get("raw_gate_state") != "fault"`（定义不变）。
   - M2 `region_config_missing`/`config_invalid` 早退 `gating=None` 且 `[]` 非真实空集；M4 `fault` 时实测 `domain_sets` 四集合也塌缩为 `[]`。A1/A2/B2 等 M4 非 fault 门控输出 `domain_sets_evaluated=true`。
2. **`m7_disposition`**（字符串枚举，**恰为六值**：`current_ok`、`current_not_evaluable`、`current_fault`、`stale_rejected`、`illegal_config`、`rejected_unknown`）。

#### 3.2.1 正向当前位置准入谓词 `P_pos`（前三可写类共同的必要前提）

以下子谓词全部使用结构化数值、布尔、键集合、规范化哈希与 M6 自有函数计算，**零中文文本匹配**。游标取自**试消费前**跟踪器深拷贝快照 `pre_t`（M7 内部在 L1443 前捕获 `pre_t = copy.deepcopy(self._tracker)`；Writer 独立重算时在 `trial_ctx.consume` 前捕获 `trial_ctx` 的同状态深拷贝）：

| 子谓词 | 精确结构化判据（全部满足才为 True） |
| --- | --- |
| **(a) 可信请求与真实集成/成对来源 `pair_ok`** | ① `out.integration_state == "integrated"`（集成错配在 `csi_explain.py` L1401–1404 已抛 `ExplainError` 无载荷；`_check_seal` L960–962 与完整 `_verify_inputs` L963–967 必须在本次 `consume` 内零错误通过，否则同样抛 `ExplainError`）；② `m5.aggregate_state == m7.aggregate_state` 且 `m7.aggregate_state == m7.aggregation.aggregate_state`，`m6_out.evaluation_state == m7.evaluation_state`；③ 可信请求 `req_window_index` 为严格 int（非 bool）`≥0` 且等于 `m7.window_id.index`，`m7.session_id == joint.meta.session_id == static_identity.session_id`、`m7.zone_id == req_zone == static_identity.zone`；④ `canonical_hash(m7.config_identity.static_identity) == m7.config_identity.static_identity_digest`，且与 `trial_ctx` 绑定后的静态摘要（或调用侧预登记 `bundle.zone_static_digests[zone]`）一致；⑤ `agg` 为同次调用内由 `m5.aggregate_candidate(deepcopy(out), mech2_floors=self._floors, expected_min_valid_domains=self._mvd)` 生成、`lv_trial` 为同次 `trial` 上真实 M6 `consume` 产物（内部变量直接来源，非外部传入） |
| **(b) 身份必需键与窗口边界 `id_keys_ok / win_ok`** | `ident` 取 `out.identity_echo.identity`（集成层身份回声，A1b 中完整存在；**不**取 M4 fault 时可空的 `m5.identity_echo`），要求 `all(k in ident for k in m6._IDENTITY_KEYS)`；`win_ref`（`out.window` 若含 `index` 则取之，否则 `ident.window`）的 `(index, frame_start, frame_end)` 等于 `(idx, fs, fe)` 且等于 `joint.dynamic_digest.windows[req_window_index]` 的 `frame_start/frame_end`（`_verify_inputs` L436–441 亦已核）；`ident.window` 若存在其帧边界也与之一致；若 `m6_out.window`（M6 窗口留痕）非 `None`，其 `(index, frame_start, frame_end)` 也等于 `(idx, fs, fe)`（允许其为 `None`，如 A1b 早退） |
| **(c) 帧数学与有限 FPS/时间 `frame_time_ok`** | `W = m7.window_config.window_frames`、`S = m7.window_config.step_frames` 为严格 int（非 bool）且 `W≥1, S≥1, 0<S≤W`；`idx, fs, fe` 为严格 int（非 bool）且 `≥0`、`fs≤fe`、`fe-fs+1 == W`、`idx*S == fs`（复刻 `_frame_math` L569–601 全部通过条件）；`fps = m7.fps` 为非布尔有限数且 `>0`，且 `fps == ident.fps == joint.meta.fps`；`ident.time_base == "fixed_fps_offline_contract"` 且 `m7.time_basis == "video_relative"`；`start_s = fs/fps`、`end_s = fe/fps` 均无 `OverflowError` 且 `math.isfinite`（排除 `observation_time_not_finite` 与超大整数溢出），且 `abs(m7.window_id.start_ts - start_s) ≤ 1e-4`、`abs(m7.window_id.end_ts - end_s) ≤ 1e-4` |
| **(d) 作用域指纹一致 `scope_ok`** | 复用 M6 自有方法 `scope_now = pre_t._scope_of({"ident": ident, "m5": agg})`（只读复用，不重写指纹公式），`m6._canonical(scope_now)`（规范 JSON 序列化，`allow_nan=False` 口径）可计算成功；若 `pre_t._scope is not None`，必须 `m6._canonical(scope_now) == m6._canonical(pre_t._scope)`（直接排除 M6 L708–717 `scope_mismatch`）；若 `pre_t._scope is None`（尚未有 evaluated 窗建立 scope），`scope_now` 仍须可规范化序列化 |

`P_pos := pair_ok and id_keys_ok and win_ok and frame_time_ok and scope_ok`。

此外定义**当前位置时间水位谓词 `is_current_pos`**（非旧窗/非事件水位内/非等水位歧义身份）：设 `last_index/last_fs/last_fe/wm/broken` 取自 `pre_t`（`_last_index/_last_frame_start/_last_frame_end/_last_window_end_s/_broken`），在 `end_s` 已验证有限时，`is_current_pos` 为以下三者之一成立：
- (i) `wm is None`（当前尚无已推进时间水位：含全新 Context 首窗（含首窗非 0 号合法 `gap_break`）以及首窗即 `interrupted`/`rejected` 未推进水位后的当前窗，如实测顺序 idx0 不可用后 idx1 仍 `wm is None`）；
- (ii) `wm is not None and end_s > wm`（严格晚于当前时间水位，正常顺序或合法跳窗打断后推进）；
- (iii) `not broken and last_index is not None and (idx, fs, fe) == (last_index, last_fs, last_fe)`（未打断跟踪器上的**同一当前窗口**幂等/冲突定位；对应 M6 L810–836 分支，包含合法同窗内容冲突）。

#### 3.2.2 六值枚举优先级与精确判据（无模糊匹配、无未知可写兜底）

M7 内部分类函数命名为内部纯函数 `classify_m7_disposition(...)`（输入为上述结构化对象与快照，返回六值之一），按以下**严格优先级**从上到下命中即返回：

| 优先级 | 值 | 精确结构化判据 | Writer 处置 |
| --- | --- | --- | --- |
| 1 | `illegal_config` | `app`（`(joint.meta or {}).get("csi_applicability", {}).get(zone)`，缺省 `{}`）满足 `app.region_config_missing is True` 或 `bool(app.config_invalid)`，或 `candidate_qualification.reasons` 列表中含**精确相等** token `"region_config_missing"`/`"config_invalid"`（精确 token 成员判断，非子串/中文模糊匹配）；或调用侧未传非空 `{zone: zone_cfg}`（`zone_cfgs` 非 dict、为空 dict 或未含 `zone`——防 `zone_cfgs={}` 在 `rq2_joint_consume.py` L337 跳过 M2）；或 `zone` 不在预登记 `bundle.zone_static_digests` / 配置包已排除该区域 | **禁止写入**：不写窗口文件、不写 intent、不写账本 commit、不推进水位、不提交正式 Context |
| 2 | `stale_rejected` | `m7.evaluation_state == "rejected"` 且 `frame_time_ok` 成立（`end_s` 有限）且命中以下**消费前数值游标谓词**（与 M6 L720/L729/L768/L776 对齐）：<br>• `last_index is not None and (fe < last_fe or idx < last_index)`<br>• 或 `last_fe is not None and fe == last_fe and not (idx == last_index and fs == last_fs)`（等末帧不同身份冒认）<br>• 或 `wm is not None and end_s < wm`（含事件/打断水位内迟到）<br>• 或 `wm is not None and end_s == wm and broken`（打断后等号边界重放） | **禁止写入、禁止覆盖**：即使传入更高 `revision`（如 `rev=99`）也拒写；不写账本、不推进持久水位、不提交正式 Context |
| 3 | `current_ok` | `P_pos` 且 `is_current_pos` 均成立，且 `status == "ok"`、`aggregate_state == "aggregated"`、`evaluation_state ∈ {"evaluated","idempotent_replay"}`、`candidate_qualification.candidate_scoring_eligible is True`、`raw_gate_state ∈ {"computable","partial"}` | **允许写入**；当前候选分值与候选等级按规则可发布（`candidate_score_releasable=true`） |
| 4 | `current_fault` | `P_pos` 且 `is_current_pos` 均成立，且 `status == "fault"`、`raw_gate_state == "fault"`、`evaluation_state ∈ {"interrupted","rejected"}`（涵盖 A1b：M4 当前窗口业务 fault 致 M5 未聚合、M6 早退 `rejected` 未提供完整 `window`，凭同次可信请求与集成层身份/动态窗口定位） | **允许写入**；读取时 HTTP 200 `status="fault"` 业务结果，候选分值/等级恒 null，`candidate_score_releasable=false` |
| 5 | `current_not_evaluable` | `P_pos` 且 `is_current_pos` 均成立，且 `status == "not_evaluable"`、`evaluation_state == "interrupted"`（精确覆盖 A1/A2/B2 实测 `interrupted`、合法当前不可用 `interrupted`，以及未打断同一当前窗口的合法 `window_content_conflict` → 保守 `not_evaluable` 更高 revision 路径；**明确不含** M6 序列化守卫兜底的 `evaluation_state=="not_evaluable"`） | **允许写入**；当前候选分值与等级恒 null（`candidate_score_releasable=false`），按真实 `local_eligible`/`human_review` 展示 |
| 6 | `rejected_unknown` | **其余一切未命中上述五类的情况**（唯一禁写兜底值）：包括未命中游标谓词的 `rejected`（无论 `status` 是 `not_evaluable` 还是 `fault`）、`P_pos` 或 `is_current_pos` 不成立的任何组合（身份缺项/帧数学非法/时间非有限/`scope_mismatch`/来源或配对不一致/水位等号歧义等）、`status=="fault"` 但非 `raw_gate=="fault"` 等矛盾配对、`evaluation_state=="not_evaluable"` 的 M6 安全守卫输出、`status`/`evaluation_state` 未识别新枚举组合等 | **禁止写入、禁止覆盖、禁止推进任何持久水位、禁止提交正式 Context**（不写窗口文件、不写 commit 账本行、不写 head 水位；仅返回/抛出结构化拒绝诊断供运行器记录） |

- **先验异常（不产生 M7 载荷，直接禁写）**：`consume` 的 `integration_rejected`（身份/session 错配，L1401–1404）、`static_config_changed`（L1424–1433）、非法 `revision`/`generated_at`（L1380–1384）、`_verify_inputs` 或 `_check_seal` 失败均在 `trial_ctx.consume` 内抛 `ExplainError`；非法门控参数在 P1 先验阶段抛 `ExplainError`/`ValueError`。由于 C02-A 在**临时 Context** 上试消费，这些异常发生时**正式 `ctx` 完全未被触碰**，Writer 直接终止本次调用（不写 intent/文件/账本），比初稿“先污染正式 ctx 再事后补救”更严格。
- **同名易混字段区分**：`evaluation_state` 是 M6 原生五值词表（`evaluated/idempotent_replay/interrupted/rejected/not_evaluable`，见 §7.2），不新增枚举值；`rejected_unknown` 是 `m7_disposition` 的第六值（禁写兜底类），不要把它写进 `evaluation_state`。
- **P0 离线规则核验（已实测）**：在仓库外临时脚本中用真实 `ExplainContext.consume` 与真实 `LevelTracker.consume`（含受控故障注入）对上述 `P_pos` + 六值优先级规则做了等价离线验证，全部正例/负例均命中预期六值（详见 §11.5 第 6 项，含脚本与结果 JSON 的 SHA-256）。

### 3.3 三种许可的正式定义

交换顶层提供两个显式布尔 `candidate_score_releasable`、`diagnostic_storable`，与 M7 遗留 `publishable` 分列：

| 语义 | 字段与公式 | 对载荷与展示的要求 |
| --- | --- | --- |
| **1. 当前候选分值可发布** | `candidate_score_releasable := (m7_disposition == "current_ok")`（并交叉核验分值非 null、有限、∈[0,100]、`base ≤ adjusted + 1e-9`、等级与 adjusted 映射一致） | 仅此时顶层 `aggregation.csi_base_candidate`、`aggregation.csi_adjusted_candidate`、`level_block.level_candidate`、`level_block.confirmed_level_candidate` 可按规则非 null（`confirmed_level_candidate` 在确认未达成时合法为 null，确认状态看 `level_block.confirmation`）。其余五种 `m7_disposition` 下这四个当前候选字段**必须为 null** |
| **2. 当前合法诊断结果可存储并展示** | `diagnostic_storable := (m7_disposition ∈ {"current_ok", "current_not_evaluable", "current_fault"})`（且相应 §4.2 语义校验全过） | 凡成功落盘的交换窗口文件，顶层 `diagnostic_storable` **恒为 `true`**（非 true 的根本不写盘；Web `repository` 复核非 true 一律拒收）。其中：<br>• A1/A2：保留 `status="not_evaluable"`、`m7_disposition="current_not_evaluable"`、`quality`、可靠可展示原始指标（`local_eligible=true` 时）与双真提示（`evidence_checked=true, recommended=true`），当前候选分/等级 null。<br>• B2：`status="not_evaluable"`、`m7_disposition="current_not_evaluable"`，可存诊断证据，但提示 `recommended=false`（保守不发布，PEND-01 默认不变）。<br>• 合法当前 fault（`current_fault`）：可存储；HTTP 查询返回 200 与 `status:"fault"`，候选分值/等级 null，`local_eligible` 全 false（前端不得把 `m7` 留痕 raw 值当当前有效指标展示），`last_valid_frame/last_valid_ts` 保留真实观测游标（A1b 实测 19/1.9s）。<br>• 合法当前同窗内容冲突保守修订：`m7_disposition="current_not_evaluable"`、`status="not_evaluable"`，以更高 `revision` 写入，Web 当前视图随之切换为保守不可评估，不再展示旧 revision 分值（M6 打断状态随临时 Context 单次提交到正式 `ctx`） |
| **3. 拒绝型/未证明合法当前诊断结果禁止写入与覆盖** | `m7_disposition ∈ {"stale_rejected", "illegal_config", "rejected_unknown"}`（或任何不满足 `P_pos` 的注入结果）、未捕获前抛出的 `ExplainError`（`integration_rejected`、`static_config_changed`、非法 revision/generated_at 等）、任何非 `write_from_consume` 来源的字典/自封结果 | **一律不写窗口文件、不覆盖已有文件、不写持久 intent（若分类在 intent 前已完成则根本不生成 intent）、不追加账本 commit 行、不推进 `commit-head.meta` 提交水位、不解除冲突闩锁、不提交临时 Context 状态到正式 `ctx`**；也不得以高 `revision` 或独立离线补算绕过 |

### 3.4 对现有 `publishable` 的最小调整结论

- **不**要求把 M7 `publishable` 改成“诊断可写”从而混淆原字段含义；P1 最小方案是：
  1. M7 层 `publishable` 数值仍保留 `status == "ok"`（兼容 M7 既有断言与审计含义），但**在 `csi_explain.py` docstring / Schema description 中明确降级为 M7 历史兼容字段，禁止作为 Writer 存储许可或 Web 候选值有效性的单独依据**（若 P1 白名单允许同步 `csi_result.schema.json` description 文字，仅改描述不改判定）；
  2. Writer 与 Web 一律只认交换层显式 `m7_disposition`（六值）/ `candidate_score_releasable` / `diagnostic_storable` 三件套加独立语义核验，**绝不单独相信自报 `publishable`**（交换载荷中的 `publishable` 仅作透传留痕，且必须与 `m7.publishable` 相等）。

### 3.5 Web 独立校验同步与 C01 负例构造纪律

1. **Schema 与词表同步（P1）**：`code/schemas/csi_result.schema.json`（`0.3`）与拟新增 `code/schemas/csi_candidate_exchange.schema.json` 中 `m7_disposition` 的 `enum` 均为且仅为 `["current_ok", "current_not_evaluable", "current_fault", "stale_rejected", "illegal_config", "rejected_unknown"]`。旧 M7 `0.2` 分支与旧 W2 fixture（无 `m7_disposition`）按原逻辑处理，不追溯改写。
2. **Web 端独立校验（不盲信自报 `m7_disposition`）**：Web `repository`/`identity.py` 在 Exchange 分支对每一份待发布记录独立核验：
   - `m7.m7_disposition` 与顶层 `m7_disposition` 相等且属于六值枚举；已提交窗口记录必须满足 `diagnostic_storable is True` 且 `m7_disposition ∈ {"current_ok", "current_not_evaluable", "current_fault"}`；
   - **枚举与状态配对核验**：`current_ok` ⇔ `status=="ok"` 且 `candidate_score_releasable is True` 且 `evaluation_state ∈ {"evaluated","idempotent_replay"}`；`current_fault` ⇒ `status=="fault"`、`raw_gate_state=="fault"`、`evaluation_state ∈ {"interrupted","rejected"}`；`current_not_evaluable` ⇒ `status=="not_evaluable"`、`evaluation_state=="interrupted"`、`candidate_score_releasable is False`；非 `current_ok` 四个当前候选分值/等级字段全 null；
   - **无状态结构核验**（Web 只读、无 M6 跟踪器，不重放 M6）：`window_id` 帧数学（`fs==index*S`、`fe==fs+W-1`、`0<S≤W`、时间戳容差 ≤1e-4，即 §4.2 `check_window_bounds`）、`fps` 正有限且与 `window_config.fps`/`m7.fps` 相等、静态摘要与 bundle 登记一致、平面与 `m7` 投影一致、账本 `content_hash` 与文件规范哈希一致。
   - **出现禁写 disposition 或配对矛盾的处置**：若磁盘文件不在账本已提交前缀内 → 本就不发布；若位于已提交前缀指向的最高已提交文件中却出现上述禁写值或矛盾（只可能来自外部篡改/损坏，因为 Writer 已双重拦截）→ 判已提交文件内容校验失败，按 §4.8 **500 内容冲突/篡改**处理（不静默降级为 404/`no_data`）。
   - Web 无法也不需重放 M6 内部状态游标：消费前跟踪器游标与 `P_pos` 的有状态证明由生产侧 M7 + Writer 在写前双层保证，Web 负责信封/配对/哈希/账本一致性核验——双方责任边界在此写明，互不越权冒充。
3. **负例构造纪律（满足 C01-C 第 8 点）**：`rejected_unknown`、身份/时间非法、`scope_mismatch` 等负例一律通过以下两种途径测试，**绝不**为测试给公开 `write_from_consume` 增加 `result`/`m7_dict`/`seal` 参数：
   - **内部分类器单测**：直接调用内部纯函数 `classify_m7_disposition(...)` 传入受控构造的 `(m7, out, m5, m6_out, pre_tracker, ...)` 元组断言返回六值及拒绝判定；
   - **受控故障注入**：在测试中 monkeypatch 内部 `integrate_window` 输出、临时跟踪器输入或对 `trial_ctx` 内部对象做受控篡改后调用真实 `write_from_consume`，断言公开入口拒绝写盘且正式 `ctx` 与账本完全不变。所有公开写盘测试的真实正例必须经 `trial_ctx` 真实 `consume` 产出。

---

## 4. C02 Writer 合同与持久化提交账本

> 本节按总控 v3.50 裁定收口 Web 的 `ADJUST-C02-1` 及 C02-A（Context 与持久化提交事务）、C02-B（账本提交与读写一致性）全部要点。核心变更：① 拒绝“意图前崩溃后相同 kwargs 重跑必 `idempotent_replay`”的假设，改用**临时 Context 试消费 + 可信持久意图（intent）+ 正式 Context 状态单次提交**；② 账本保留 `commit-ledger.jsonl`，但**唯一持久提交点改为 `commit-head.meta` 原子替换**（钉死已提交前缀长度/seq/链式哈希），消除“完整带换行账本行在 fsync 前被 Reader 提前发布”与“旧 torn-tail 规则误截已提交尾行”两个缺陷。

### 4.1 单一 Writer、锁与可信来源边界（含 C02-A1 单次提交七步协议）

- **本地 Writer，不实现 HTTP 写入端点**。Web 服务永远只读（`do_GET` only，磁盘零写入），文件写入由生产侧独立进程/运行器完成。
- **单 Writer 同步**：同一 Writer 实例内使用一把 `threading.RLock`（窗口 `write_from_consume`、`report_event`、manifest 更新、intent 恢复共用），并使用跨进程排他锁文件 `<data_dir>/.writer.lock`（Linux `fcntl.flock(LOCK_EX|LOCK_NB)` 持有 fd 全程不关闭；Windows `msvcrt.locking(LK_NBLCK, 1)` 锁第 1 字节且该文件永不 rename/delete；已被持有则抛 `WriterBusyError`，绝不无界阻塞或双 Writer 并发写）。锁文件本身永不删除。Reader（Web）**不加这把写锁**（一致快照见 §4.6）。
- **公开写入 API 形态**：`CandidateResultWriter.write_from_consume(ctx, consume_kwargs, *, bundle_ref, revision, generated_at, cancel_check=None)`。
  - `consume_kwargs` 仅允许白名单业务输入键（`model_dir/zone/window_index/identity/references/current_scopes/domain_context/zones_path/calib_path/coverage_min/window_frames/step_frames/zone_cfgs/min_samples`）；`revision` 与 `generated_at` 只由显式关键字参数传入，若 `consume_kwargs` 内重复出现同名键先验抛 `ValueError`（拒绝双源不一致）。
  - 公开 API **不接受**外部 `result`/`m7`/`out`/`m5` 字典、`seal_payload`、外部自报 `publishable`/`m7_disposition`。
  - 内部恢复入口 `_resume_intent()` **只读磁盘上 Writer 自己持久化并通过完整性校验的 `.intent` 文件**，不向外部开放“传任意 dict 恢复提交”的接口；普通重试通过再次调用 `write_from_consume` 进入锁内预检自动识别已提交/有意图记录并转入对应分支。
- **Context 串行与存活绑定纪律**：同一 `ExplainContext` 实例严格单线程串行；每实例只绑定一个 `session_id`、一个 `zone` 和一份静态配置（跨 zone/session 由独立 `ExplainContext` 承担）。Writer 首次挂载一个存活 `ctx` 时生成随机 `context_binding_token`（`secrets.token_hex(16)`），原子写入 `<data_dir>/w/_control/ctx-<token>.marker`（非 `.json` 后缀）并在进程内存记录 `_live_contexts[token] = ctx`（绑定到 `(session_id, zone_id, scope_id)`）；后续该 scope 的每次窗口/事件操作都要求传入的 `ctx` 与绑定的**同一对象**（`is`）一致。换用另一个新 Context 对象接续已绑定 scope 一律视为非法冒充（见 §4.8.1）。
- **不夸大的安全边界**：沿用 handoff v3.44 裁定——防普通错误调用、跨窗拼接、外部手拼字典与自封结果，不宣称防御任意同进程恶意代码沙箱逃逸；Writer 写前从内部状态与共享纯函数重算校验，Web 再做无状态核验。

#### 4.1.1 C02-A1 单次提交七步协议（P1 最小可恢复方案）

每次新窗口/新修订提交严格在 Writer 锁内按以下 7 步执行（同一 Context 串行序列**任一时刻至多 1 个在途 intent**，上一步未完成不得进入下一步）：

1. **锁内登记、请求、水位与容量预检（尚未触碰任何 Context 状态）**：
   - 核对 `bundle_ref` 与 `sessions.json` 预登记一致：`session_id`、`zone`、`scope_id`（由 `compute_scope_id` 重算）、`config_version`、`rules_config_version`、5 键 `window_config` 以及 `bundle.zone_static_digests[zone]` 非空存在；核对 `zone` 对应 `zone_cfgs` 非空且含该区（防跳过 M2）。
   - 参数先验：`revision` 严格 int（非 bool）`∈[1,1_000_000]`、`generated_at` 有限且在 `(0, 4102444800]`、`window_index` 严格非负 int；校验 `references` 可规范 JSON 序列化。
   - 无未决状态检查：无未处理完的 `.intent`、无 `commit_uncertain` 内存标记、该 scope 不存在 `sequence_stop` 持久标记、当前 `ctx` 为该 scope 绑定的存活实例。
   - **持久账本水位先行判定**（依据已见证 `commit-head.meta` 前缀重放结果，不消费）：先按 §4.4 定义计算请求输入摘要 `request_input_digest`（纯输入哈希，消费前可算）：若 `(key, rev)` 已是该 key 当前 `max_committed_rev` 且账本已有 `committed(rev, H0)` 且无冲突闩锁：当请求的 `request_input_digest` 等于该 committed 行登记的 `input_identity_digest` → **直接返回幂等成功 no-op（不调用 `trial_ctx.consume`、不写文件、不追加账本行，正式 `ctx` 不动，原 `generated_at` 与字节保持不变）**；若不等 → 属“同 revision 不同内容请求”，**不消费、不覆盖文件**，直接按 §4.7 持久追加 `conflict_latch` 并更新 head 后返回冲突错误。其余 `rev < guard_rev` 或已有冲突闩锁情形按 §4.7 表直接返回/拒绝（不进入试消费）。
   - 容量预检：新建目标路径时当前窗口 `.json` 总数 `< 20,000`；账本总字节预计 `≤64 MiB`、行数 `<500,000`、单行 `≤4 KiB`；manifest `≤1 MiB`。
   - 捕获正式 `ctx` 的试消费前状态摘要 `pre_state_digest`：对 `{tracker: ctx._tracker._snapshot() 的 14 项按固定键名转 JSON 对象, identity: ctx._identity, identity_digest: ctx._identity_digest}` 计算 `canonical_hash`（键名固定见本节末注）。同时生成或读取该 scope 的 `context_binding_token`。
2. **受控临时 Context 试消费（仍调用真实 `ExplainContext.consume`）**：
   - `trial_ctx = copy.deepcopy(ctx)`——深拷贝完整 `ExplainContext` 实例，天然覆盖 `_cfg_norm/_floors/_mvd/_gating_params/_allow_d7/_identity/_identity_digest` 与整个 `_tracker`（含 M6 `_scope`、`_last_index/_last_frame_start/_last_frame_end/_last_content_key`、时间水位 `_last_window_end_s`、`_broken`、确认状态 `_counter/_pending_level/_confirmed_level/_confirmed_at_s/_last_known`、`_last_eval`）。其中 `_last_window_end_s` 同时承载窗口末帧水位与 `report_event` 的打断事件水位（`report_event` 调 `_break_locked(at_s)` 写入 `_last_window_end_s`，L901–912）——因此**身份、跟踪器、确认状态、时间水位、事件水位五项全部覆盖**。
   - 调用 **`trial_ctx.consume(...)` 真实方法**一次（M7 内部仍执行其自身的 `trial` 深拷贝与真实 M6 跟踪器逻辑；Writer **不复制、不修改任何 M1–M6 算法**）。若抛 `ExplainError`/`ValueError` 等异常，直接丢弃 `trial_ctx`，正式 `ctx` 零变化，终止本次调用。
3. **交换映射及独立校验（原 `ctx` 不提前污染）**：
   - 从 `trial_ctx.consume` 返回真实 `m7_result`；用共享内部纯函数 `classify_m7_disposition`（从 `csi_explain` 导入同一实现，结合试消费前 `pre_t` 快照与内部上下文重算）独立重算 `m7_disposition` 并断言与 `m7_result["m7_disposition"]` 一致；仅当 `m7_disposition ∈ {"current_ok", "current_not_evaluable", "current_fault"}`（即 `diagnostic_storable` 为 true 且 `P_pos` 成立）时继续，否则**立即拒写**（抛 `WriterRejectError` 携带结构化 disposition，无文件、无 intent、无账本写入）。
   - 调唯一映射 `build_exchange_record(m7_result, bundle, ...)` 生成包络，执行 §4.2 JSON Schema + 语义校验，`json.dumps(..., sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")` 得到**精确规范字节 `payload_bytes`**，检查 `len(payload_bytes) ≤ 5 MiB`，计算 `content_hash = canonical_hash(exchange_payload)` 与 `payload_sha256 = sha256(payload_bytes).hexdigest()`。
   - 计算 `post_tracker_snapshot` 与 `post_state_digest`（同第 1 步格式对 `trial_ctx._tracker`/`_identity`/`_identity_digest` 计算）。以上任一步失败 → 丢弃 `trial_ctx`，正式 `ctx` 保持 `pre_state_digest` 完全不变，磁盘上无 intent、无新窗口文件、无账本行。
4. **持久化可信待提交意图**：按 §4.4 构造 intent 对象并原子写入 `<data_dir>/w/_intents/<key_hash>.intent`（同目录 `O_CREAT|O_EXCL` `.tmp-*` 文件 → 完整写入 → `flush()+os.fsync()` → 关闭 → `os.replace` 原子改名 → 平台支持的父目录 fsync）。只有原子改名与文件 fsync 均成功才进入步骤 5；不确定是否改名成功时按 §4.4 态 1 的磁盘 `.intent` 完整性判据处理。
5. **按既定规则提交不可变窗口及持久账本**：按 §4.6 第 2–4 步执行（不可变窗口 `.json` 临时文件 fsync+原子改名 → `commit-ledger.jsonl` 追加账本行 + `flush/fsync` → **`commit-head.meta` 原子替换**）。若 `commit-head.meta` 原子替换或其完成结果不确定（异常/进程中断），**不得假定已提交或未提交**：置 `commit_uncertain`，停止后续一切窗口与事件，进入 §4.4 态 2 对账；已持久提交的文件/账本行绝不回滚。
6. **持久提交成功后，正式 Context 状态仅提交一次**：复读确认 `commit-head.meta` 新前缀已生效后，在锁内校验正式 `ctx` 当前状态摘要仍等于 `pre_state_digest`（确保期间未被旁路改动），然后一次性提交试消费状态：`ctx._tracker = copy.deepcopy(trial_ctx._tracker)`；若 `ctx._identity is None` 则同步固化 `ctx._identity = deepcopy(trial_ctx._identity)` 与 `ctx._identity_digest = trial_ctx._identity_digest`（非 None 时断言与 `trial_ctx` 相等），并断言提交后状态摘要等于 `post_state_digest`。**此处绝不重新调用 `ctx.consume`**——试消费已经跑过一次真实算法，直接移植其算出的状态快照保证确认计数、确认状态、时间/事件水位精确推进一次且绝不 double count。若同进程此处发生 Python 异常或进程崩溃，按 §4.4 态 3 恢复，绝不回滚已提交文件。
7. **收尾后才允许处理下一窗口及事件**：在锁内删除已完成的 `<key_hash>.intent` 小型事务控制文件（必要时 fsync 父目录，删除失败仅留诊断、不影响已提交状态；重启时若发现对应 `(key, rev)` 已在已提交前缀则直接按态 3 核验并清理残留 intent）。**明确边界**：`.intent` 临时控制文件是唯一允许清理的文件类型，合同“不自动清理”针对业务窗口 `.json` 与账本历史——绝不删除/修改任何窗口 `.json`、账本行或冲突闩锁历史；清理前持久账本已记录同一 `content_hash` 与 `input_identity_digest`，后续同 rev 同输入重试走步骤 1 的账本幂等 no-op。清除 `_pending`/`commit_uncertain` 内存标记后，才解锁放行下一窗口或 `report_event`。

**键名固定说明**：`csi_level.py` L345–351 `_snapshot()` 返回值恰为 **13 项元组**，顺序固定对应键名列表 `SNAP_KEYS = ["_scope", "_last_index", "_last_frame_start", "_last_frame_end", "_last_content_key", "_last_window_end_s", "_last_eval", "_broken", "_counter", "_pending_level", "_confirmed_level", "_confirmed_at_s", "_last_known"]`（`_cfg` 为构造期校验持有的静态等级配置，不在 `_snapshot` 中，深拷贝 `trial_ctx` 时已原样复制）。`tracker_snapshot_dict(tracker)` 断言 `len(snap) == 13` 后组成 `dict(zip(SNAP_KEYS, snap))` 并用 `json.dumps(..., allow_nan=False)` 规范化；从 `post_tracker_snapshot` 恢复时按 `SNAP_KEYS` 顺序取元组并调用 M6 既有 `_restore(snap_tuple)`（L353–358，直接复用既有方法、不复制恢复算法）一次性还原 `_tracker`。

**`report_event` 纳入同一 Writer 事务纪律**：
- 新增 `Writer.report_event(ctx, event_type, observed_at_s, note=None)`：在同一 Writer `RLock` 内先确认无未决 intent/无 `commit_uncertain`/无 `sequence_stop`，然后 `trial_ctx = copy.deepcopy(ctx)`、调真实 `trial_ctx.report_event(event_type, observed_at_s, note=note)`（P1 `report_event` 返回底层 `interrupted`/`rejected` dict，见 §5.4）；若返回 `interrupted`（已接受事件）则一次性 `ctx._tracker = deepcopy(trial_ctx._tracker)` 提交打断状态与时间/事件水位，若返回 `rejected`（如 `stale_event`）则跟踪器未变、直接透传返回。不写窗口文件、不追加账本行；异常时原 `ctx` 不变。生产运行器**禁止**在 Writer 外直接调用正式 `ctx.consume` 或 `ctx.report_event` 旁路推进状态。

**对 Web `ADJUST-C02-1` 建议②推论的明确否定（源码依据）**：Web 原建议“意图持久化前崩溃后以完全相同 kwargs 重新 consume，M6 返回 `idempotent_replay` 且不重复计数”。经源码复核该推论**不能成立，不予接受**：
- 新建 `LevelTracker`（`csi_level.py` L304–318）的 `_scope/_last_index/_last_frame_start/_last_frame_end/_last_content_key/_last_window_end_s/_last_eval` 全 `None`、`_counter=0`、`_broken=False`、确认状态为空；`idempotent_replay` **只在** L820–828“同一存活跟踪器、未打断、同一 `(idx,fs,fe)` 窗口且 `content_key` 相同”分支返回；新跟踪器或打断后恢复在 L843–870/L837–842 从 1 重新累计或先 `gap_break`。
- `ExplainContext.consume`（`csi_explain.py` L1443–1475）在组装成功后**已经直接执行 `self._tracker = trial`** 替换正式跟踪器并固化 `_identity`（L1471–1474）。初稿若直接对正式 `ctx` 调 `ctx.consume` 再做映射/写盘，映射或写盘失败时正式 `ctx` 已被污染。
- 因此本合同改为：**试消费在 `trial_ctx` 上进行，正式 `ctx` 在持久提交前绝不执行 `consume`；恢复重试只读持久 intent 的同字节与同快照，从不依赖 M6 跨重试 `idempotent_replay` 保证**。

### 4.2 Schema 与独立语义校验（两层都要）

Writer 在**持久化意图（§4.1 步骤 4）之前**依次完成以下全部校验（任何一步失败原 `ctx` 零污染、不落任何文件）：

1. **JSON Schema 结构校验（生产侧执行）**：
   - 内嵌 `m7` 通过 `code/schemas/csi_result.schema.json`（P1 `0.3`）`jsonschema.validate`，其中 `m7_disposition` `enum` 为**六值** `["current_ok", "current_not_evaluable", "current_fault", "stale_rejected", "illegal_config", "rejected_unknown"]`；
   - 交换包络通过拟新增 `code/schemas/csi_candidate_exchange.schema.json`（draft-07，`additionalProperties: false`；顶层 `m7_disposition` 同为六值枚举，`diagnostic_storable` 约束布尔）。`jsonschema` 为 M7 CI 固定依赖（4.23.0）。
2. **独立程序语义校验（不依赖 Schema 跨字段能力）**：
   - 严格 JSON 序列化 `json.dumps(..., allow_nan=False)` 与 `strict_loads` 口径（拒 NaN/Inf、拒重复键、拒布尔充当整数）；
   - **六值与配对核验**：`m7.m7_disposition` 与顶层 `m7_disposition` 相等且 ∈ 六值；Writer 用共享内部函数 `classify_m7_disposition` 独立重算结果与之相等；`status="ok"` ⇔ `m7_disposition="current_ok"`；`candidate_score_releasable` ⇔ `m7_disposition=="current_ok"`；`current_fault` 必须满足 `status="fault"` 且 `raw_gate_state="fault"` 且 `evaluation_state ∈ {"interrupted","rejected"}`；`current_not_evaluable` 必须满足 `status="not_evaluable"` 且 `evaluation_state="interrupted"`；非 `current_ok` 时四个当前候选分值/等级字段全 null；`evaluation_state` ∈ 原五值词表 `{evaluated, idempotent_replay, interrupted, rejected, not_evaluable}`；**凡 `m7_disposition ∈ {stale_rejected, illegal_config, rejected_unknown}` 一律拒写**；
   - `canonical_window_config(window_config)` 通过（交换顶层 5 键齐全、`0 < S ≤ W`、`fps > 0` 有限、`coverage_min ∈ (0,1]`），且与 `m7.window_config` 四键逐值相等；`fps == m7.fps == window_config.fps`（浮点规范化后严格相等）；`window_length == window_config.window_frames`；`step_frames == window_config.step_frames`；
   - `check_window_bounds(window_id, window_config)` 通过：`index ∈ [0, 1_000_000]` 严格整数，`revision ∈ [1, 1_000_000]` 严格整数，`frame_start == index*S`、`frame_end == frame_start + W - 1`（闭区间）、`start_ts/end_ts` 与 `frame/fps` 误差 `≤ 1e-4`、`last_valid_frame/last_valid_ts` 成对出现或同 null 且 `last_valid_frame ∈ [frame_start, frame_end]`（**不支持的部分尾窗若不满足 `fe = fs+W-1` 则拒写，绝不补齐伪造帧号**）；`generated_at ∈ (0, 4102444800]`；
   - `session_id`/`zone_id` 与 `bundle` 绑定区域一致，`static_identity_digest` 等于 `bundle.zone_static_digests[zone_id]`，且 `canonical_hash(m7.config_identity.static_identity) == static_identity_digest`；
   - 集合与资格一致性（按 `sets_status` 分支，细则见 C05 校验矩阵）；`m7.domain_sets` 满足 `V_score ⊆ V ⊆ A`、`critical ⊆ A` 当 `domain_sets_evaluated` 为 true；
   - **写前对顶层平面视图与 `m7` 事实源的投影一致性自检**（`window_id`、`status`、`domain_sets`（在 `sets_status` 映射规则下）、`metrics`（映射规则下）、`aggregation`、`level_block`、`quality`、`human_review` 逐键深度相等）。

### 4.3 目录组织、路径安全、普通文件与大小/数量上限

| 项 | 合同规定（对齐并满足 W2 `repository.py` 上限） |
| --- | --- |
| 目录布局 | `<data_dir>/sessions.json`；`<data_dir>/commit-ledger.jsonl`（账本）；`<data_dir>/commit-head.meta`（已提交前缀见证头，紧凑 JSON）；`<data_dir>/.writer.lock`（Writer 排他锁文件）；窗口结果放在 `<data_dir>/w/<session_id>/<zone_id>/<scope_id>/w{index:06d}.r{revision:06d}.json`（不可变文件名，含 `index` 与 `revision`，同一 key+revision 只有一个规范最终路径）；在途意图在 `<data_dir>/w/_intents/<key_hash>.intent`；Context 绑定与 `sequence_stop` 标记在 `<data_dir>/w/_control/*.marker` |
| 路径与 ID 安全 | `session_id`、`zone_id` 匹配 `^[A-Za-z0-9_.\-]{1,64}$` 且**额外显式拒绝 `"."` 与 `".."`**（注意该正则本身允许 `".."`，必须单独挡）；所有最终路径、父目录逐级 `os.path.realpath` 核验位于 `os.path.realpath(data_dir)` 之内；禁止任何符号链接（目录或文件），禁止写入链接替换竞态目录 |
| 普通文件与有界读写 | 写入临时文件用排他创建（`O_CREAT \| O_EXCL`）的 `.tmp-<random>` 文件（**绝不以 `.json` 结尾**）；读取复核用有界循环读取（参照 `_read_bounded`），不依赖读取前 `getsize`；写后 `os.fstat` 确认普通文件（非 FIFO/设备/链接） |
| 非窗口控制文件与扫描排除（不污染 20,000 上限） | 所有临时文件后缀非 `.json`；账本后缀 `.jsonl`、提交头文件名 `commit-head.meta`（后缀 `.meta`）、意图后缀 `.intent`、控制标记后缀 `.marker`、锁文件 `.lock`——**全部不以 `.json` 结尾**。现有 W2 `repository.py` L301 `if not name.endswith(".json") or name == "sessions.json": continue` 即使经 `os.walk` 递归进入 `_intents`/`_control` 也会**天然全部跳过**；P1 `repository.py` 仍显式排除 `commit-ledger.jsonl`、`commit-head.meta`、`.writer.lock` 及 `w/_intents/`、`w/_control/` 子目录并跳过这些目录的深入遍历（减少 I/O），且上述文件**一律不计入** `MAX_FILES = 20,000` 窗口文件上限 |
| 单窗口文件大小 | 序列化后 UTF-8 字节数 `≤ MAX_FILE_BYTES = 5 MiB = 5,242,880` 字节；超限拒写（实测 M7 B 单份 JSON 约 27.1 KB，内嵌 `m7` 的交换包络约 50–60 KB，远低于上限） |
| `sessions.json` 上限 | `≤ MAX_MANIFEST_BYTES = 1 MiB = 1,048,576` 字节；`sessions` 数 `≤ 1024`，每 session `zones` 数 `≤ 256`。Writer 每次预登记更新 manifest 后先序列化测字节数，超 1 MiB 即停止登记并报容量错误 |
| 提交头与 intent 大小上限 | `commit-head.meta ≤ 64 KiB`（紧凑 JSON 对象固定 7 个键，正常不足 1 KiB）；单个 `.intent` 文件 `≤ 8 MiB`（内含 5 MiB 窗口字节的 base64（约 6.67 MiB）+ `post_tracker_snapshot` 与元数据；序列化超过 8 MiB 时在 intent 持久化前拒写，正式 `ctx` 不变）。`_intents/` 目录内在途 `.intent` 每个串行 Context 至多 1 个；Writer 启动恢复时若发现同 Context 存在多个无法判定的 `.intent` 则 fail-closed 不自动挑选 |
| 文件数量上限与到限停写 | 沿用 W2 `MAX_FILES = 20,000` 个 `.json` 窗口文件上限。Writer 在新建窗口文件前检查当前目录内窗口 `.json` 总数（含已存在孤儿文件，**不含** `.jsonl`/`.meta`/`.intent`/`.marker`/`.lock`），达到 `20,000` 时**明确拒绝继续新建窗口文件**（抛 `WriterCapacityError` 并记录诊断），绝不自动清理/覆盖旧 revision 腾位置 |
| 提交账本容量上限 | `commit-ledger.jsonl` 每行 `≤ 4 KiB`，账本总字节 `≤ 64 MiB`、总行数 `≤ 500,000` 行；接近/达到上限即**停止新提交并显式报错**（账本文件存在性/可读性异常按 C02 损坏处理）。P1 **不开放自动清理、不开放日志压缩删历史** |

### 4.4 `generated_at`、内容指纹、可信持久意图（intent）与重试三态

- **内容指纹定义**：`content_hash = canonical_hash(exchange_payload)`（`validate.py` 同一实现：完整交换包络经 `sort_keys=True, ensure_ascii=False, separators=(",",":")` 序列化后的 SHA-256）。这与 W2 `repository.py` L328 计算磁盘文件指纹的 `canonical_hash(payload)` **完全同算法同输入**，因此账本登记的 `content_hash` 可直接与 Web 解析文件所得 `canonical_hash(payload)` 对账；另存 `payload_sha256 = hashlib.sha256(payload_bytes).hexdigest()` 用于**恢复时逐字节**比对（防止 JSON 解析再序列化引入任何格式差异）。

- **`generated_at` 固定与 `revision` 分配纪律**：
  - `generated_at` 包含在载荷内。每个**逻辑提交** `(session_id, zone_id, scope_id, index, revision)` 在试消费前固定一次 `generated_at`（运行器首次为该逻辑修订生成后传入 `write_from_consume`，并在步骤 4 持久化于 intent）。此后该逻辑提交的**任何恢复与重试都必须使用 intent 中固定的 `generated_at` 与 intent 中的精确 `payload_bytes` 字节序列**——绝不重新取系统时钟、绝不重新序列化另一份 JSON 去替换它。
  - `generated_at` 只表达“结果生成时刻”，不参与新旧、先后顺序或修订大小判断（修订顺序只看 `window_id.revision`）。
  - `revision` 由生产侧运行器按 `(session_id, zone_id, scope_id, index)` 分配并与账本 `guard_rev` 对齐：需要替换展示内容的新逻辑修订必须分配严格更高 `revision`（`rev > guard_rev`）；同一逻辑提交的失败/中断恢复沿用同一 `revision`。严禁用 `generated_at` 冒充 `revision`。

#### 4.4.1 可信持久待提交意图文件（`<data_dir>/w/_intents/<key_hash>.intent`）

`<key_hash>` 为 `sha256(f"{session_id}|{zone_id}|{scope_id}|{index}|{revision}".encode("utf-8")).hexdigest()`（安全 hex 文件名）。意图文件内容为紧凑 UTF-8 JSON（`ensure_ascii=False, sort_keys=True, allow_nan=False`），**后缀 `.intent`**（不被窗口扫描吞入）：

| 字段 | 类型 / 约束 | 作用与生成来源 |
| --- | --- | --- |
| `intent_format` | const `"m8w3-commit-intent/1"` | 意图格式版本 |
| `session_id` / `zone_id` / `scope_id` / `index` / `revision` | 五元组身份键（类型/范围同 §4.2） | 绑定唯一逻辑提交 key + revision；`rel_path` 由此五元组确定 |
| `rel_path` | 规范相对正斜杠路径 `w/<session_id>/<zone_id>/<scope_id>/w{index:06d}.r{revision:06d}.json` | 最终不可变窗口路径，恢复时校验与五元组推导值逐字相等且不含 `..` |
| `generated_at` | 有限数，`0 < v ≤ 4,102,444,800` | 首次固定的生成时间；恢复绝不重生成 |
| `config_version` / `rules_config_version` / `static_identity_digest` | 非空字符串 / 非空规则版本 / 64 hex | 绑定预登记 `bundle` 与该区域登记静态摘要（须与 `sessions.json` 内嵌 bundle 相等） |
| `input_identity_digest` | 64 hex（请求输入摘要 `request_input_digest`） | 定义为 `canonical_hash({"session_id","zone_id","scope_id","window_index","identity_sha256","references_sha256"})`，其中 `identity_sha256 = canonical_hash(consume_kwargs.identity)`、`references_sha256 = canonical_hash(consume_kwargs.references)`。纯请求输入侧哈希，**试消费前即可计算、不含 `generated_at`**，用于区分“同 `(key,rev)` 同输入重试（幂等）”与“同 rev 不同输入冲突” |
| `context_binding_token` | 32 位小写 hex | 绑定试消费时的存活 `ExplainContext` 令牌（用于判断恢复时 `ctx` 是否为同一存活绑定） |
| `pre_state_digest` / `post_state_digest` | 64 hex | 试消费前/后正式 Context 应处的状态摘要（§4.1.1 步骤 1/3），用于同进程恢复时判断 `ctx` 尚未提交还是已提交，防重复移植 |
| `post_tracker_snapshot` | JSON object（13 个固定键名） | `trial_ctx._tracker` 试消费后的完整 M6 跟踪器快照（含 `_counter`、确认状态、`_last_window_end_s` 等），供态 3 恢复时通过 M6 既有 `_restore` 一次性移植（不重跑 consume） |
| `payload_bytes_b64` | 标准 base64 字符串（解码后 ≤5 MiB） | 待写入最终窗口文件的**精确 UTF-8 字节**（逐字节保存，不依赖重新 `json.dumps`） |
| `payload_sha256` / `content_hash` | 64 hex / 64 hex | 精确字节 SHA-256 与 `canonical_hash(payload)` 双哈希（后者与账本/Web 一致） |
| `intent_digest` | 64 hex | 对**除 `intent_digest` 外全部上述字段**的规范 JSON 对象计算 `canonical_hash`，防意图文件被外部篡改或半写替换 |

**恢复读取 `.intent` 的强制校验顺序（任一不过即拒绝该 intent，绝不按其字节写盘）**：有界读取（`≤8 MiB`，普通文件非链接）→ `strict_loads`（拒重复键/NaN/Inf）→ 字段集合与类型严格匹配 → 重算 `intent_digest` 相等 → 由五元组推导 `rel_path` 与 `rel_path` 字段一致且通过 §4.3 路径安全 → base64 解码得 `payload_bytes`（长度 `≤5 MiB`、`sha256 == payload_sha256`）→ `strict_loads(payload_bytes)` 得 `exchange_payload` 且重算 `canonical_hash == content_hash` → 包络内 `session_id/zone_id/scope_id/window_id.index/window_id.revision/generated_at` 与 intent 对应字段逐一相等，`m7.config_identity.static_identity_digest` 与 `static_identity_digest` 及 manifest bundle 登记值相等 → 所属 scope 未越界（仍须满足账本 `rev` 水位规则，低 rev 不回退）。

**绝不凭孤儿文件自封建立意图**：磁盘上同路径或别处的孤儿 `.json` 窗口文件（无匹配的有效 `.intent`）**永远**不能作为 Writer 补写账本或恢复提交的依据——文件自报的身份、`generated_at`、`content_hash` 均不可信（可能是外部拷入）。恢复提交的字节来源**只能是**校验通过的有效 `.intent`。

#### 4.4.2 三态失败与重试规则（取代 Web“同 kwargs 重 consume”建议）

| 状态（按崩溃/异常发生时持久化进度划分） | 原正式 `ctx` 状态 | 恢复 / 重试协议（全程 Writer 锁内，禁止重新 consume） |
| --- | --- | --- |
| **态 1：意图持久化前失败/崩溃**（试消费异常、映射失败、Schema/语义/大小/容量校验失败，或 intent `.tmp` 写入/fsync/`os.replace` 尚未成功完成） | 始终未被修改（保持 `pre_state_digest`；试消费只发生在被丢弃的 `trial_ctx` 上） | • **进程存活、异常返回**：直接抛出结构化错误（分类拒绝/映射校验失败/容量超限）。运行器如仍需该窗口可重新发起一次新的 `write_from_consume`：由于正式 `ctx` 从未被旧试消费推进，重新试消费是干净的当前状态消费，不存在对正式 `ctx` 的重复计确认数。• **进程崩溃后重启**：以磁盘上**是否存在通过 §4.4.1 全部完整性校验的 `.intent` 文件**为唯一判据（`.tmp` 残片不算）：① 存在有效 `.intent` → 说明实际已进入持久意图阶段，转**态 2** 恢复（不得因调用方“以为没落盘”而重新 consume）；② 不存在有效 `.intent` → 意图未建立，账本/已提交前缀未变；残留孤儿 `.tmp` 可在 Writer 锁内清理后正常处理后续窗口，该逻辑窗口如需生产由存活 Context 按全新逻辑修订正常发起（若 Context 已随进程丢失则转 §4.8.1）。若 `.intent` 文件存在但 `intent_digest` 损坏 → 不可静默丢弃当作无意图，须 fail-closed 停止该序列并报 `WriterIntentCorruptError` 人工核查，防止误把损坏意图对应窗口跳过重算 |
| **态 2：意图已持久化，持久提交（文件/账本/head）未完成或结果不确定** | 进程存活时仍为 `pre_state_digest`（步骤 6 尚未执行）；进程崩溃则原 `ctx` 丢失 | • **立即冻结后续输入**：停止本 Context 一切后续窗口 `consume` 与 `report_event`（置 `commit_uncertain`），先完成持久提交对账。• **用 intent 同字节恢复文件与账本**：重新校验 `.intent` → 按 §4.6 写目标不可变 `.json`（临时文件写入 base64 解码的**原始精确字节** → fsync → 原子改名；若目标已存在则核对字节/`payload_sha256` 完全一致后复用，不一致走 §4.7 冲突闩锁，绝不覆盖）→ 对账本按 §4.8 已提交前缀截断未确认尾部并核验后，检查已提交前缀是否已含该 `(key, rev)`：未含则追加与 intent 完全一致的 `commit` 行（`seq` 取当前已提交前缀最大 `seq + 1`、`content_hash`/`rel_path` 取自 intent）→ `flush+fsync` → 按 §4.5.1 原子替换 `commit-head.meta`（`ledger_bytes` 等精确反映新前缀）。• **不重新 consume、不换 revision、不重生成 `generated_at`、不重新序列化 payload 字节**。• 若进程存活且 `ctx` 状态摘要仍为 `pre_state_digest`：head 替换确认后执行一次 §4.1 步骤 6 状态移植（若 `ctx` 已等于 `post_state_digest` 则跳过移植，直接收尾）。若 `ctx` 已丢失 → 按 §4.8.1 处理（持久文件/账本提交可完成并保留可查，但原 scope 标记 `sequence_stop` 禁止续算） |
| **态 3：持久提交已确认（新 head 已见证），正式状态提交或 intent 收尾前异常/崩溃** | 持久提交已不可逆；`ctx` 可能尚未移植、已移植一次或已随进程丢失 | • **已持久提交结果绝不回滚**（不删已提交 `.json`、不截已提交账本前缀、不回退 `commit-head.meta`）。• **同进程/原 `ctx` 存活时恢复**：读取有效 `.intent` 并计算当前正式 `ctx` 状态摘要：① 等于 `post_state_digest` → 状态早已移植成功，仅清理 intent 控制文件并返回幂等成功（**不重复移植、不重复计数**）；② 仍等于 `pre_state_digest`（例如步骤 6 前抛 Python 异常或 Writer 对象重建但 `ctx` 未丢）→ 按 intent 的 `post_tracker_snapshot` 构造 13 元组并调用 `ctx._tracker._restore(snap)` 一次性还原跟踪器（或替换为同等深拷贝），同步补齐 `_identity/_identity_digest`（仅当原 None 时），核验当前状态摘要等于 `post_state_digest` 后清理 intent——**不重跑 consume，确认计数精确等于试消费结果一次，绝不 double count**；③ 两者皆不等于（状态被外部改动或上下文不明）→ 立即停止该 Context 在原 scope 的生产（落持久 `sequence_stop` 标记），保留已提交结果只读服务，绝不强行覆盖计数器。• **原 `ctx` 已随进程丢失**：文件与账本已提交部分完整保留（若 intent 对应记录尚未在已提交前缀——理论上态 3 已确认在，但若仅窗口/账本局部可见仍按态 2 先对齐持久提交），收尾 intent，随后按 §4.8.1 标记 `sequence_stop`、禁止用新空 Context 续算原 scope |

### 4.5 最小持久化提交账本（`commit-ledger.jsonl`）与前缀链式哈希

**为什么必须有账本与提交见证（对应补充裁定 V / K7 与 v3.50 C02-B）**：W2 当前 `repository.py` 的 `_watermark` 只存在进程内存（L98–103）；只追加不可变结果文件只能证明正常路径不覆盖，**不能证明异常删除/停机损坏后重启不会把低 revision 复活为当前**。同时，**仅有账本完整行仍不够**：完整 JSON+`\n` 在 Writer 调 `fsync` 之前就可能已被 Reader 读到，甚至未 fsync 的页在特定 OS/断电序列下仍可能残留——所以必须有 `commit-head.meta` 有界持久前缀见证与之配合。

- **文件名与位置**：`<data_dir>/commit-ledger.jsonl`。
  - 后缀 `.jsonl`（非 `.json`），现有 W2 扫描（仅处理 `.endswith(".json")`）天然忽略；P1 `repository.py` 仍显式排除并在遍历计数中明确不把它计入 20,000 窗口文件。
  - 每个记录占**一整行** UTF-8 JSON（紧凑序列化 `sort_keys=True, separators=(",",":"), ensure_ascii=False`，行尾固定单个 `\n`）。
- **初始化与缺失语义**：仅在满足 §4.8.2“全新空目录”条件时才排他创建空账本并随初始 `commit-head.meta` 一起原子生效。此后在 Exchange 模式下，**账本文件或 `commit-head.meta` 缺失永远是异常**（fail-closed），绝不被解释为“全新空数据集”或“重建空账本”。
- **记录格式**（严格 JSON 对象，禁止多余未知操作）：

| 字段 | 类型 / 约束 | 说明 |
| --- | --- | --- |
| `ledger_format` | const `"m8w3-commit-ledger/1"` | 账本格式版本 |
| `seq` | 严格正整数，账本已提交前缀内严格连续递增（从 1 起，每条 +1） | 重放顺序依据；在已提交前缀内发现跳号/重复/回退视为已提交前缀损坏（fail-closed） |
| `op` | `"commit"` 或 `"conflict_latch"` | 记录类型（不新增其他 `op`，`sequence_stop` 用 §4.8.1 独立 `.marker` 文件） |
| `session_id` / `zone_id` / `scope_id` | 非空字符串，符合安全 ID 规则 | 与结果键绑定（**key = `(session_id, zone_id, scope_id, index)`**） |
| `index` | 严格整数 `0..1,000,000` | 窗口序号（`window_id.index`） |
| `revision` | 严格整数 `1..1,000,000` | 本次提交或闩锁的修订号 |
| `content_hash` | 64 位小写 hex 字符串；`conflict_latch` 为 `null`（与 W2 `_watermark` 冲突闩锁语义一致） | `commit` 时必须等于对应窗口文件 `canonical_hash(payload)` |
| `rel_path` | 相对 `data_dir` 的正斜杠规范路径，不含 `..`、不以 `/` 开头 | `commit` 的最终不可变窗口文件相对路径（`w/...`）；`conflict_latch` 为 `null` |
| `commit_state` | `"committed"`（对应 `op="commit"`）或 `"conflict_latched"`（对应 `op="conflict_latch"`） | 已提交状态显式绑定 |
| `input_identity_digest` | 64 位小写 hex 字符串；`conflict_latch` 为 `null` | `commit` 时等于 intent 的 `input_identity_digest`（请求输入摘要），供重试预检在不消费的情况下区分同输入重试与同 rev 异内容冲突 |

**前缀链式哈希（防前缀内换行/篡改/重排，O(前缀长度) 一次流式计算）**：令原始行字节 `line_k`（含末尾 `\n`），定义：
`C_0 = hashlib.sha256(b"").hexdigest()`；对 `k = 1, 2, ...`，`C_k = hashlib.sha256(bytes.fromhex(C_{k-1}) + line_k).hexdigest()`。
Writer 在内存中基于上一已提交 head 的 `(ledger_seq, ledger_chain_sha256)` 逐行滚动计算新行链值，无需在每次提交时读取整个账本；启动或恢复重放时按已提交前缀字节流式重算校验。

#### 4.5.1 有界持久提交前缀见证 `commit-head.meta`

`commit-head.meta` 是 Writer 唯一写、Web 只读的原子替换小文件（紧凑 JSON，UTF-8 字节 `≤64 KiB`，正常不足 1 KiB），用于把“哪些账本字节已被 Writer fsync 确认并可发布”钉死：

| 字段 | 类型 / 约束 | 说明 |
| --- | --- | --- |
| `head_format` | const `"m8w3-commit-head/1"` | 见证头格式版本 |
| `head_rev` | 严格 int `≥1`，每次原子替换严格 `+1` | 见证头版本序号（单调递增，用于双读一致性诊断） |
| `manifest_version` | 严格 int `≥1`，每次 manifest 更新严格 `+1` | 由 Writer 在 head 中独立维护递增，不往 `sessions.json` 强加新字段（保持 W2 manifest 结构不变） |
| `manifest_bytes_sha256` | 64 hex | 当前已生效 `sessions.json` **精确文件字节**的 SHA-256 |
| `ledger_bytes` | 严格 int `≥0`（`≤64 MiB`） | 已提交账本前缀的精确字节长度（必须恰好落在某条记录末尾 `\n` 之后） |
| `ledger_seq` | 严格 int `≥0`（`≤500,000`） | 该已提交前缀最后一行的 `seq`（空前缀为 `0`） |
| `ledger_chain_sha256` | 64 hex | 该已提交前缀末尾的链式哈希 `C_{ledger_seq}`（空前缀为 `C_0`） |

**写入规则**：始终先写同目录 `commit-head.meta.tmp-<random>`（`O_EXCL`）→ `flush()+os.fsync()` → 关闭 → `os.replace` 原子替换 `commit-head.meta` → 平台支持的父目录 fsync（§4.8.3）。Reader 单次读取要么得到完整旧 head、要么得到完整新 head，绝不读到半写 JSON head。

### 4.6 提交顺序、原子提交点、一致快照与 `sessions.json` 顺序

#### 4.6.1 预登记与单窗口提交的固定顺序

前一步未持久化成功不得进入下一步：

1. **预登记先行（首次出现该 scope/bundle 时更新 manifest；普通窗口追加时核对 manifest 包含该 scope 且 bundle 一致）**：
   - Writer 先在内存构造/更新 `sessions.json` 候选对象：**追加式**增加新 `scope`（及其 `bundle`、`zones`）到对应 session 的 `scopes` 列表；若该 `scope_id` 已存在，必须三配置（`config_version`/`rules_config_version`/`window_config`）及 `bundle` **逐值相等**，否则停止写入并报配置冲突；**绝不删除、绝不修改任何已登记旧 scope 的内容或历史绑定**；session `zones` 取所有已绑定 scope 区域清单的并集（保持原有项不删）。
   - 以固定紧凑格式序列化为 `manifest_bytes`（`≤1 MiB`）→ 写 `sessions.json.tmp-<random>` → `flush/fsync` → `os.replace` 原子替换 `sessions.json` → 平台支持的父目录 fsync。
   - **紧随同步更新 `commit-head.meta`**：保持 `ledger_bytes/ledger_seq/ledger_chain_sha256` 不变，更新 `manifest_version`（+1）与 `manifest_bytes_sha256`（= `sha256(manifest_bytes)`），`head_rev` +1，按 §4.5.1 原子替换。两次 `os.replace` 之间的极短交错窗口由 Reader 的一致快照双读校验兜住（§4.6.2），绝不发布“新 manifest + 旧 head”混合态。
   - **必须先于任何窗口 `.json` 发布**：否则 W2 扫描会在 `_identity_of` 因“未登记会话/区域/scope”把窗口隔离为 `corrupted`。全新空目录的首次初始化顺序见 §4.8.2。
2. **不可变窗口文件原子落盘**（对应 §4.1 步骤 5 的前半段；Reader 此阶段仍看不到它）：
   - 在目标最终路径同目录写临时文件 `.tmp-<random>`，完整写入 intent 的精确字节（或当前新提交序列化的精确字节）→ `fsync` 临时文件 → 关闭 → 原子改名 `os.replace` 到最终路径（若最终路径不存在；若已存在须先核哈希一致才复用，异内容绝不覆盖）→ 平台支持的目录 fsync。
3. **账本记录追加与 `fsync`**（对应 §4.1 步骤 5 的中段）：
   - 向 `commit-ledger.jsonl` 在 `head.ledger_bytes` 偏移处（恢复截断未提交尾部后该偏移即 EOF）追加一行 `op="commit", commit_state="committed", seq=旧ledger_seq+1` 记录 → `flush() + os.fsync()`。
   - **注意：此步完成仍不是对外可见提交点**。即便该行完整带 `\n` 并已 fsync，只要 `commit-head.meta` 尚未更新，Reader 就不会读取或发布它。
4. **唯一持久提交点 = `commit-head.meta` 原子 `os.replace` 成功**：
   - 用已 fsync 的新前缀长度 `ledger_bytes`、最后 `seq`、`ledger_chain_sha256` 及当前 manifest 哈希构造新 head（`head_rev` +1）→ 写临时文件 → `fsync` → **`os.replace` 原子替换 `commit-head.meta`**。
   - **从此刻起该窗口记录进入可发布候选集**（Reader 仍须通过文件哈希与语义核验才实际发布）。若在第 4 步原子改名前崩溃（窗口 `.json` 已改名、账本行完整甚至已刷盘但 head 未更新），该窗口仍是**未确认提交**，对 Reader 不可见；恢复按 §4.4 态 2 凭有效 intent 同字节补齐，或无 intent 时不发布并截除未确认尾部（见 §4.8）。这彻底解决了“单靠账本换行或文件扫描在崩溃窗口期误发布未提交数据”的竞态。
5. 随后在同一 Writer 锁内完成 §4.1 步骤 6（正式 `ctx` 状态单次移植）与步骤 7（intent 收尾），才放行下一窗口或事件。

> 顺序保证汇总：① Reader 永不见半写 `.json`（临时文件非 `.json` 后缀 + 原子改名 + 只按账本 `rel_path` 读）；② `sessions.json` 不会引用未登记 scope/zone（manifest 先行且哈希与 head 配对校验）；③ 账本行指向的文件必然已 fsync 落盘（先文件后账本）；④ 账本完整行在 fsync 完成前甚至 fsync 后 head 未更新前都不会被 Reader 提前发布（head 见证前缀边界）；⑤ 已提交前缀不被 torn-tail 规则误删（前缀损坏直接 fail-closed）。

#### 4.6.2 单 Writer 与只读 reload 的一致快照协议（manifest、账本前缀、不可变文件、发布视图协调）

- **协调机制总览**：Writer 在单进程 `RLock` + 跨进程 `.writer.lock` 内串行执行上述原子步骤；Web `Repository.reload` **严格只读**（不创建/修改/锁定写文件、不获取 `.writer.lock`），通过 **“head 双读一致 + manifest 文件字节哈希一致 + 账本已提交前缀长度/seq/链式哈希核验”** 取得无混合阶段的快照，并在 `repository._lock` 内一次性原子切换最终发布视图。
- **Reader 一致快照算法（每次 `reload` 严格执行）**：
  1. 有界读取 `commit-head.meta` 精确字节 `hb1` 并严格解析为 `H1`（校验格式、各整数/哈希字段范围合法）。
  2. 有界读取 `sessions.json` 精确字节 `mb`（`≤1 MiB`）→ 计算 `m_sha = sha256(mb).hexdigest()` 并严格解析 manifest 对象。
  3. 有界读取 `commit-ledger.jsonl`：循环读取直到累计 `H1.ledger_bytes` 字节（不依赖单次 `read` 返回值；若文件物理长度不足以读满 `ledger_bytes`，立即判已提交前缀截断 fail-closed）→ 解析这恰好 `ledger_bytes` 字节：最后一字节必须是 `\n`、按 `\n` 切分恰有 `H1.ledger_seq` 条非空行 → 逐行严格 UTF-8/JSON 解析并校验 `ledger_format`、`seq` 恰为 `1..H1.ledger_seq` 连续、`op`/`commit_state` 配对、哈希与 `rel_path` 格式合法、`session/zone/scope` 已在该 manifest 登记 → 同时流式重算链式哈希并与 `H1.ledger_chain_sha256` 比对。**绝不把解析范围延伸到 `ledger_bytes` 之后**（后面即使有完整带 `\n` 的新行或残片也不属于本次快照）。
  4. 再次有界读取 `commit-head.meta` 得到 `hb2`：必须 `hb2 == hb1` 且 `m_sha == H1.manifest_bytes_sha256`（同时校验 `sessions.json` 解析对象规范哈希与之前一致）。若任一不等，说明读取期间 Writer 正在推进 head 或 manifest → **本次候选快照整体作废**，有界重试（最多连续 3 次，每次短退避数毫秒）；3 次仍不一致 → `reload` 以同步冲突失败返回（按第 6 步失败规则处理），绝不发布半成品。
  5. 在 `H1` 已提交前缀内重放 `committed` 记录与 `conflict_latch` 恢复每个 key 的最高已提交 `revision`、水位与闩锁；在 `repository._lock` **之外**读取这些已提交记录对应的不可变窗口 `.json`（普通文件、非链接、有界读取），严格解析并核验 `canonical_hash(payload)` 等于账本 `content_hash`、manifest `bundle` 区摘要、§3.5 六值/配对与平面-`m7` 一致性，构建**完整的候选内存索引**（窗口映射、水位缓存、`_conflicts`、`_unavailable`、superseded 标记、session/zone/scope 视图全部基于同一 `H1`）。
     - 锁外核验的安全性：不可变窗口文件绝不覆盖、manifest 只增不改旧 scope、已提交账本前缀被链式哈希钉死，因此即使第 5 步期间 Writer 提交了新 revision 或登记了新 scope，也**不会 retroactively 改变** `H1` 引用的任何文件内容或 manifest 条目；新提交的文件不在 `H1` 前缀内自然不被引用。
  6. 全部核验通过后，在 `repository._lock` 内**一次性原子替换**发布视图的全部组成（索引/水位/冲突/不可用集合/manifest 快照引用同步切换，无 `await`/无释放锁间隙），并清除 `_ledger_broken` 标记、置 `last_reload_ok=True`。若第 1–5 步任一步核验失败（非可重试的 hash 不匹配重试耗尽，或任何损坏/缺失）→ **不替换任何部分索引**，按 §4.8 第 4–5 行置 `last_reload_ok=False` 并 fail-closed。

### 4.7 幂等、冲突、高修订恢复与低修订禁回退规则

Writer 重放**已见证 `commit-head.meta` 前缀**（不含任何未提交尾部）后为每个 `key = (session_id, zone_id, scope_id, index)` 维护：
- `max_committed_rev` 与对应的 `committed_hash`（同 key 取最高 `revision` 的 `commit` 记录；同一 `(key, revision)` 只允许一条 `committed` 账本记录）；
- `conflict_latch_rev`：已提交前缀内曾经写入 `conflict_latch` 的最高 `revision`（冲突闩锁）；综合保护水位 `guard_rev = max(max_committed_rev 或 0, conflict_latch_rev 或 0)`。
- `conflict_latch` 自身的持久化同样遵循“账本行 `flush+fsync` → `commit-head.meta` 原子替换”顺序：只有进入已提交前缀的闩锁才是跨重启持久的闩锁（若闩锁行写入后 head 替换前崩溃，Reader 从未发布过该闩锁，重启后按未确认尾部处理，状态保持一致）。

以下判定全部在 §4.1 同一 Writer 锁内按优先级执行：

| 到达请求 | Writer 判定与动作（均在同一单 Writer 锁内） |
| --- | --- |
| 所属 scope 已标 `sequence_stop`，或传入 `ctx` 不是该 scope 绑定的存活实例 / 无存活绑定 `ctx` 试图写已有提交 scope | **拒绝写入**（抛 `WriterSequenceStoppedError` 或 `WriterRejectError`）；不写文件、不写账本、不推进水位；不得用新空 Context 冒充原 Context |
| 结果属于不可写类（`m7_disposition ∈ {stale_rejected, illegal_config, rejected_unknown}`、重算 `m7_disposition` 不符、`P_pos` 不成立、未登记 zone/scope、静态摘要与 bundle 不符、`status` 非法） | **拒绝**（抛 `WriterRejectError` 携带结构化原因）；不写窗口文件、不写账本 commit、不推进水位、不解除既有冲突、不提交临时 Context 状态到正式 `ctx` |
| 存在未决持久 `.intent` 或 `commit_uncertain` 标记（同 Context 上一笔尚未对账完成） | **暂停新窗口与新事件**（`report_event` 同样暂停）；先按 §4.4 态 2/3 对账恢复；未对账完成前拒绝越过未决提交消费下一窗 |
| 文件数量/大小/manifest/账本/intent 容量达到上限 | 拒绝新建（抛 `WriterCapacityError`）；到限停写，不自动清理；发生在 intent 前则正式 `ctx` 零变化 |
| `rev < guard_rev`（含对同一 key 重发低于 `max_committed_rev` 的历史旧 rev） | **低 revision 拒绝**：拒写并返回明确 `low_revision_rejected` 结果（不消费、不写文件、不解除闩锁）；已有更高 revision 文件与账本不受影响，绝不回退 |
| `(key, rev)` 已 committed 且无冲突闩锁（在未被上一行低 rev 拦截的前提下，即 `rev == max_committed_rev`） | 比对请求预计算的 `request_input_digest` 与 committed 行的 `input_identity_digest`：① **相等（同输入同 rev 重试）** → **幂等成功 no-op**：直接返回原已提交记录信息（**不消费、不重写文件、不重复追加 commit 行**，`generated_at` 与字节沿用首次提交）；② **不等（同 revision 不同内容请求）** → **不消费、不覆盖文件**，按 §4.5 持久追加 `conflict_latch(rev, null)`（账本 fsync + head 原子替换）使该 key 进入持久冲突状态 |
| `rev == guard_rev` 且该 rev 存在冲突闩锁（`conflict_latch_rev == rev`，即该 rev 已有持久冲突闩锁且未被上行同输入 no-op 吸收） | **保持冲突闩锁，不自动解除**（与 W2 `prev_hash is None` 闩锁语义一致）：拒写并返回冲突状态；不重新消费提交，仅更高 `rev > guard_rev` 的合法提交可推进当前视图 |
| 磁盘上发现同 `(key, rev)` 最终文件已存在且字节哈希与待写 `payload_sha256` 不符（外部拷入或异常改名冲突） | **绝不覆盖**已存在 `.json`；按冲突处理（持久化 `conflict_latch` 或按已提交文件篡改规则 fail-closed，视该 rev 是否已 committed 而定），原 `ctx` 不提交本次试消费状态 |
| `rev > guard_rev` 且载荷可写、全部校验通过 | 按 §4.1 七步协议与 §4.6 顺序（intent → 不可变文件 → 账本 fsync → head 原子替换 → 正式 `ctx` 单次移植）提交；推进 `max_committed_rev`；若此前有较低 revision 冲突闩锁，当前指针前进到更高合法 revision，**旧冲突记录永久保留在已提交账本前缀中作历史诊断，不阻断更高合法 revision**（对齐 W2 L363–365 语义）；低 revision 旧文件不删不改 |

### 4.8 重启、崩溃、损坏与恢复矩阵（持久水位与 Web 查询行为）

Web `repository` 在 Exchange 模式下每次 `reload` 都从 `commit-head.meta` 与已提交账本前缀重建已提交集合与水位（进程内 `_watermark` 只是缓存），并与当前磁盘文件交叉核验；`reset_watermark()` 这类仅清内存的维护方法**不得清除账本或 `commit-head.meta`**，调用后下一次 `reload` 仍从已提交前缀恢复全部水位。

| 场景 | 重启 / reload 判定 | Web 查询与 HTTP 结果（与 W2 状态码体系统一） |
| --- | --- | --- |
| **正常重启** | 按 §4.6.2 读取一致 head 前缀得全部已提交 `committed` 与 `conflict_latch` 记录；对每个 key 取最高已提交 revision 记录，核对磁盘文件存在且 `canonical_hash` 与语义配对一致。低 revision 文件存在但只标 `superseded`，不作当前 | `/result/latest` 返回该作用域最高 `index` 的最新已提交 `revision`（200）；`/result/window` 返回该 `index` 最新已提交 `revision`（200）；低 rev 不复活 |
| **未提交孤儿窗口 `.json`**（窗口 `.json` 已原子改名，但账本行未写入，或账本行已写入但 head 未推进） | 该 `.json` 不在已提交前缀内 → **未提交孤儿文件**，在补提交完成前永不进入发布索引、不影响 `latest`/`no_data` 语义。<br>• **有有效 `.intent`**：按 §4.4 态 2 由 Writer 用 intent **同字节**恢复补提交（绝不重新 consume）；补提交未完成前 Web 仍不发布。<br>• **无有效 `.intent`**：**永不**凭孤儿文件自报身份/哈希补写账本或建立可信意图；孤儿保留在盘计入容量，health/诊断记录 `uncommitted_orphans` 计数（P1 不自动删 `.json`） | 未提交孤儿完全不可见：若该 `index` 无其他已提交 revision，`/result/window` **404**、`/result/latest` 若作用域无已提交窗口则 **200 `no_data`**（若已有其他已提交窗口则正常返回已提交内容）；**绝不**让本行把“曾提交最高 rev 后被删”的场景降级成 404/no_data（那属下述 409 行） |
| **未确认账本尾部**（位于 `[head.ledger_bytes, EOF)`：含①**完整 JSON+`\n` 但未 fsync/未被 head 见证的行**，以及②**半截无换行部分尾片**） | 仅以 `head.ledger_bytes/ledger_seq/ledger_chain_sha256` 界定已提交范围——**末尾有换行符不是持久提交的充分证明**。Reader 只读取 `[0, ledger_bytes)`，对超出部分**完全不解析发布**（仅统计 `ledger_uncommitted_tail_bytes` 作 health/诊断信息）。<br>**Writer 恢复截断顺序（仅处理未提交尾部）**：在 Writer 排他锁内先完整校验 `[0, ledger_bytes)` 前缀字节数与链式哈希 `== head.ledger_chain_sha256`（不等则按下一行已提交前缀损坏 fail-closed，**绝不截断**）→ `os.truncate(fd, ledger_bytes)` + `os.fsync(fd)` 精确截断到已提交边界（崩溃可重入、幂等）→ 若有有效 `.intent` 按 §4.4 态 2 重新干净追加 commit 行 + fsync + head 替换；若无有效 `.intent` 则不追加（对应窗口保持未提交，不自动补算） | Reader 正常服务已提交前缀（200/404），**未确认完整行不会被提前发布**；被截断的未确认尾部从未对任何一次成功 `reload` 可见过，因此截除后也不存在“先 200 后 409/404”的回退幻觉 |
| **已提交账本末行截断 / 已提交前缀缺失损坏 / `commit-head.meta` 损坏** | **fail-closed**，以下任一命中即判持久权威破坏：<br>• 账本物理长度 `< head.ledger_bytes`，或 `[0, ledger_bytes)` 末字节非 `\n`、最后一行 JSON 不完整（**已提交末行截断**）；<br>• 已提交前缀内任一完整行非合法 UTF-8/JSON/非对象、`ledger_format` 错、`seq` 不连续、`commit_state` 与 `op` 不配、哈希/`rel_path` 非法、`session/zone/scope` 未在 manifest 登记、链式哈希 `!= head.ledger_chain_sha256`；<br>• `commit-head.meta` 读取失败、JSON/字段非法、`ledger_bytes` 超上限。<br>**严禁**把已提交末行截断当普通 torn tail 自动截除、严禁截断 `[0, ledger_bytes)` 内任何字节、严禁从窗口 `.json` 反建账本 | • 冷启动首次加载即失败：`build_server` 的 `repo.reload()` 抛错使服务启动失败（不开放未核验数据）。<br>• 运行中 `reload` 失败：置 `_ledger_broken=True` 与 `last_reload_ok=False`、写 `last_reload_error`（`reload` 抛 `ApiError(500)`）；此后 `/result/latest`、`/result/window`、`/series`、`/quality/latest` 返回 **500 `{status:"fault", detail, at}`**（不拿内存里保留的旧视图冒充刚通过新核验的当前成功结果，也不伪造 `no_data`）；`/health` 返回 **200** 且 `last_reload_ok:false`（`app.py` L170 透传 `repository.health()` L529–530 既有字段）。只有后续某次 `reload` 完整通过 §4.6.2 一致快照核验才清除 `_ledger_broken` 恢复 200 |
| **已登记 Exchange 但账本或提交头见证缺失** | 只要 `sessions.json`（含 Exchange 登记）存在、或 `w/` 下存在窗口 `.json`、或已有 `commit-ledger.jsonl`，而 `commit-ledger.jsonl` 或 `commit-head.meta` 任一缺失 → **fail-closed**（详见 §4.8.2 初始化边界）。**绝不**重建空账本/初始 head、绝不把账本缺失当作全目录 `no_data` | 同上一行（运行中 500 + `last_reload_ok:false`，冷启动拒绝启动；绝不 200 `no_data`） |
| **已提交最高 revision 文件缺失或不可解析**（文件被外部删除、变成半写/损坏 JSON） | 账本已提交前缀仍有最高 `rev` 的 `committed` 记录，但磁盘文件不存在或读取/严格解析失败 → 该 key 进入 `_unavailable`（水位不可用），**绝不复活低 revision，绝不报 `no_data`**（不触发 `_ledger_broken`，因为账本前缀本身完好） | `/result/window` 对该 `index` → **409**（沿用 W2 `_require` L616–620）；`/result/latest` 与 `/series` 检测到序列存在 `unavailable` → **409**（沿用 L641–646、L339–344）；`/health` 中 `unavailable_windows > 0` |
| **已提交最高 revision 文件内容哈希不符或信封/六值语义核验失败**（同 rev 被替换/篡改/外部拷入异内容或禁写 disposition 文件） | 磁盘文件 `canonical_hash(payload)` 与账本 `content_hash` 不一致，或文件含 `stale_rejected/illegal_config/rejected_unknown` 或 §3.5 配对矛盾 → 判内容冲突/篡改，保持账本记录水位与冲突事实，不允许任何同 rev 文件自动顶替 | 该 key 进入 `_conflicts`：`/result/window` → **500**，`/result/latest` → **500**，`/series` → **500**（沿用 W2 L614–615 冲突 500 与 `{status:"fault", detail, at}` 服务异常包） |
| **同 revision 不同内容冲突**（Writer 已持久 `conflict_latch` 并推进 head） | 账本已提交前缀含 `conflict_latch(rev)`，重启后闩锁仍在；同 rev 恢复原字节也不自动解除；仅更高合法 revision 可推进当前视图（历史闩锁保留） | 该窗口及序列 `latest`/`series` 在闩锁存在且无更高合法提交覆盖时返回 **500**（冲突），不静默任选内容 |
| **合法更高 revision 恢复**（须明确 Context 状态） | **仅限原 `ctx` 存活**（生产进程未崩溃，或仅 Web/Writer 控制对象重启而绑定 `ctx` 仍为原实例）且通过七步协议提交 `rev > guard_rev` 的合法可写结果：新不可变文件与 head 已提交前缀生效、正式 `ctx` 状态单次移植成功 → `max_committed_rev = rev`。<br>若原 `ctx` 已丢失（生产进程彻底崩溃）：**禁止**用新空 Context 在原 scope 走本行高 rev 覆盖，改走 §4.8.1 `sequence_stop`（若磁盘文件只是曾丢失后被外部按原字节补回且哈希匹配，Web 只读视图可恢复 200，但算法生产序列仍不得用新空 Context 续算） | 原 Context 存活且提交完成时：`/result/latest` 与 `/result/window` 恢复 **200**，展示新 `revision = rev`；`/series` 新查询看到新 revision（旧快照分页规则见 C06）。冲突闩锁历史保留但不阻断更高 revision |
| **承诺边界（非目标，不夸大）** | ① 不承诺防御“**整个数据目录连同账本与 `commit-head.meta` 权威见证一起被回滚**”到旧快照的攻击/故障；② 不承诺“**纯 Web 观察到的外部瞬态篡改、随后外部恢复原字节且全程无持久见证**”跨 Web 重启仍保持闩锁（§4.8.3）；③ Windows 不承诺父目录项元数据的跨整机断电 fsync（§4.8.3）；④ 不引入大型数据库、不开放自动清理窗口/账本、不提供独立历史补算或 P1 同 scope 空 Context 自动续算 | 合同中如实标注为已知边界，写入验收说明，不作为 P1 虚假承诺项 |

#### 4.8.1 两类重启、双权威分离与 `sequence_stop`（C02-A3）

1. **两种水位权威严格分离**：
   - **文件 `revision` / 冲突水位**：**持久账本已提交前缀 + `commit-head.meta`** 是唯一持久权威（Writer 与 Web 重启重放均以此为准）。
   - **算法确认状态 / M6 时间水位 / 事件水位**：**可信存活的 `ExplainContext`（其内部 `LevelTracker`）** 是唯一运行时权威。账本与窗口文件**不保存、也不反推重建** M6 确认计数或跟踪器内部状态（窗口文件中的 `confirmation.counter`/`last_known_level` 只是发布留痕，严禁用来初始化或修补跟踪器计数）。

2. **情形 A：Web 服务重启或 Writer 控制对象重启，但原生产进程与原 `ctx` 存活**：
   - 仅 Web 服务重启：生产 `ctx` 本就不在 Web 进程内，不受影响；新 Web 进程启动时按 §4.6.2 从 `commit-head.meta` 重放一致快照即可继续提供只读查询。
   - Writer 进程/控制对象重启（例如运行器只重建了 `CandidateResultWriter` 包装对象，原 `ExplainContext` 实例仍在同一进程内继续存活并被同一运行器持有）：Writer 重新关联同一存活 `ctx`（对象身份 `is` 一致、`context_binding_token` 匹配），先完成未决 `.intent` 对账（§4.4 态 2/3）与 head/账本前缀一致性核验，确认无未决提交后**可继续合法消费**，包括合法更高 `revision` 恢复。**验收中“合法更高 revision 恢复”正例必须显式注明原 Context 存活，不得偷换成新建空 Context。**

3. **情形 B：生产进程彻底崩溃且原 `ctx` 丢失**（新建进程内的 `ExplainContext` 是全新空跟踪器：`_scope/_last_index/_last_window_end_s` 全 None、`_counter=0`，Writer 进程内 `_live_contexts` 也不存在原存活绑定）：
   1. **保留已提交结果与旧历史查询**：所有已提交窗口 `.json`、账本已提交前缀、`commit-head.meta` 原样保留；Web 只读服务对该目录的已提交历史查询照常工作（HTTP 200，历史快照不丢）。
   2. **仅允许基于可信持久意图恢复原文件提交**：若磁盘存在有效 `.intent` 且其持久提交尚未进入已提交前缀，Writer 按 §4.4 态 2 用 intent 的同字节补齐不可变窗口文件与账本 commit 行并推进 head（若该记录其实已在已提交前缀内则仅核验一致性并收尾 intent 控制文件，不重复追加账本行）。**绝不重新 `consume`，也绝不用新空 `ctx` 去“吸收”这笔恢复**。原 Context 已丢失导致该 intent 无法完成正式状态移植时，持久提交完成后同样进入下述 `sequence_stop`。
   3. **禁止新空 Context 在原会话 scope 续算、补旧窗或以高 revision 覆盖**：新空 Context 即便对 `window_index` 大于已提交最大窗口的新输入算出了 `status="ok"`，也**不代表原会话算法状态连续**，一律拒写。
   4. **停止原生产序列（持久可跨重启）**：Writer 在识别到 Context 丢失（进程重启后发现已存在已提交窗口的 scope 无存活 Context 绑定、收到非绑定 `ctx` 写入请求、或态 3 状态不一致）时，在排他锁内原子写入持久停止标记 `<data_dir>/w/_control/seqstop-<sha256(canonical_json([session_id,zone_id,scope_id]))>.marker`（后缀 `.marker` 非 `.json`；内容紧凑 JSON 含 `session_id, zone_id, scope_id, stopped_head_rev, stopped_at_unix, reason_code`，tmp 排他创建 + fsync + `os.replace`）。该标记一旦写入**永不自动删除**（属于持久停止见证，不随 intent 收尾清理）；此后该 `(session_id, zone_id, scope_id)` 的全部窗口写入在 §4.7 首行直接拒绝（即便进程再次重启仍有效）。Web 无需读该标记也能正确只读展示已提交历史。
   5. **如需继续生产：显式创建新 session 与新 Context**：运行器必须显式指定**新的 `session_id`**（重新走 §6 预登记，新 bundle/manifest session 条目）及**新的 `ExplainContext`**（新 `context_binding_token`），确认计数从 `_counter=0` 重新开始，**不继承旧确认状态、不继承旧 `last_known`、不继承旧时间水位**；旧 session 与新 session 在目录和 7 个 GET 端点按 `session_id` 完全隔离，旧历史可查、新历史正常增长。

4. **同 scope 完整状态恢复（未来可选扩展，明确不纳入本 P1 强制实现范围）**：若未来确需在同一 `session_id`/`scope_id` 恢复连续算法状态，唯一可信路径是基于**完整冻结输入、静态配置与有序事件（全部窗口输入与 `report_event` 类型/观测时间/顺序）的可信重放**在临时 Context 中重建状态，并逐窗核验重放得到的跟踪器状态摘要链以及已提交前缀中每个窗口的 `content_hash` 完全吻合；该机制须另行专项设计与授权，**本 P1 不实现、不宣称当前已支持自动续算**。

#### 4.8.2 首次空目录初始化、中断初始化与缺账本边界（C02-B3）

- **“全新从未初始化目录”的严格判据**：目录内**不存在** `sessions.json`、`commit-ledger.jsonl`、`commit-head.meta`、`w/` 下任何窗口 `.json`、任何 `.intent`、任何 `.marker` 文件（目录本身可以尚不存在而由 Writer 创建，或为空目录）。只有满足此条件才允许执行首次初始化；只要上述任一 Exchange 痕迹已存在，即按已有 Exchange 目录处理，缺失账本或 head 一律 fail-closed。
- **首次初始化固定三步（Writer 排他锁内顺序执行）**：
  1. 创建并锁定 `.writer.lock`，排他创建 0 字节 `commit-ledger.jsonl` → `flush()+os.fsync()`。
  2. 写入首份预登记 `sessions.json`（含完整 `bundle`）临时文件 → fsync → `os.replace` → 平台支持的父目录 fsync。
  3. 原子写入初始 `commit-head.meta`（`head_rev=1`、`manifest_version=1`、`manifest_bytes_sha256=sha256(第2步manifest字节)`、`ledger_bytes=0`、`ledger_seq=0`、`ledger_chain_sha256=C_0`）tmp → fsync → `os.replace`。**步骤 3 的 `os.replace` 是初始化对 Reader 的原子生效点**；此后才开始窗口消费与写入（对应 §6.2 预登记）。
- **中断初始化恢复边界**：
  - **中断发生在步骤 3 完成前**（例如磁盘上有 `sessions.json` 和 0 字节空账本，但无 `commit-head.meta`）：目录已有 Exchange 痕迹 → **Web 只读侧一律按“提交头缺失”fail-closed**（500/`last_reload_ok:false` 或冷启动拒绝启动，绝不当作合法空 `no_data` 200，也不替 Writer 补 head）。
  - **Writer 补全中断初始化的窄条件**（仅生产侧 Writer 在排他锁内）：必须同时满足①存在合法 `sessions.json` 且其精确字节哈希等于当前预登记意图的 `manifest_bytes_sha256`（内容逐字节相同，无漂移）、②`commit-ledger.jsonl` 存在且大小恰为 0、③`w/` 下不存在任何窗口 `.json` 文件、④`w/_intents/` 下不存在有效窗口 `.intent`——才允许补写初始 `commit-head.meta` 完成初始化；**任一条件不满足立即 fail-closed 报错人工核查，绝不重建空账本覆盖非空账本、绝不删目录重来**。

#### 4.8.3 Windows/Linux 锁、fsync、父目录持久化与冲突闩锁保证边界（C02-B3/B4）

| 平台项 | Linux（公共 CI 平台） | Windows（本机开发/部分测试平台） |
| --- | --- | --- |
| 单 Writer 文件锁 | `.writer.lock` fd 持有期间 `fcntl.flock(fd, LOCK_EX \| LOCK_NB)`；进程退出/崩溃内核自动释放。属劝告式锁：只约束同样遵守该锁协议的 Writer 进程，不防御绕过协议的外部程序直接改文件 | `msvcrt.locking(fd, LK_NBLCK, 1)`（`LK_NBLCK` 失败直接报 `WriterBusyError`，避免 `LK_LOCK` 默认长重试卡死）锁第 1 字节；锁文件永不 rename/delete；进程句柄关闭释放 |
| 文件内容 `fsync` | 窗口临时文件、账本、manifest 临时文件、`commit-head.meta` 临时文件、`intent` 临时文件均在关闭/改名前执行 `flush()+os.fsync()`（ext4/xfs 等常规文件系统可保证数据落盘） | `os.fsync()`（底层 `_commit`）对普通文件刷新文件缓冲有效；与 Linux 相同要求“先 fsync 临时文件、后 `os.replace`、账本在 head 前 fsync”顺序 |
| 原子改名与父目录 `fsync` | `os.replace` 同文件系统内原子替换；父目录通过 `os.open(dir_path, os.O_RDONLY)` + `os.fsync(dir_fd)` 持久化目录项。若特定文件系统对目录 `fsync` 返回 `EINVAL` 等不支持错误，记录 `dir_fsync_unsupported=true` 并如实声明：**目录项跨整机断电持久性降级不承诺**，但进程崩溃恢复与运行期一致快照保证不变；若 `os.replace` 本身失败，则该步未提交并停止后续步骤 | `os.replace` 同卷原子替换，但目标文件若被其他进程以不共享删除的句柄占用会抛 `PermissionError`：Writer 写后即时关闭句柄、Web 每次短句柄“打开-有界读取-立即关闭”；遇 `PermissionError` 有界短退避重试（最多 3 次），仍失败则该步视为未提交并停止后续阶段 fail-closed，绝不继续改 head 造成账本/文件阶段错位。Windows **不支持目录句柄 `os.fsync`**（`OSError`）→ 合同明确：**Windows 不承诺父目录项元数据跨整机断电 fsync**；进程崩溃（非断电）恢复、运行期原子改名可见性与一致快照仍保证。验收报告须按平台如实标注 |

**冲突与持久保证（C02-B4）补充规则**：

- **Writer 已持久 `conflict_latch` 跨重启保持**：只要 `conflict_latch` 记录位于已提交前缀内（head 已见证），重启后闩锁保持，同 rev 同内容重发不解除；只有 `rev > guard_rev` 的合法提交推进当前展示，旧闩锁历史保留。
- **外部文件损坏/篡改仍存在时 Web 重算必拒**：Web 每次 `reload` 对已提交窗口重新计算 `canonical_hash` 并做六值/投影核验；只要外部损坏或篡改仍存在，Web reload 与重启后持续按 §4.8 返回 500（哈希/语义冲突）或 409（最高已提交缺失/不可解析），绝不静默恢复低 rev。
- **仅 Web 观察到的外部瞬态篡改随后外部恢复、且无持久见证**：Web **严格只读**，绝不写账本、绝不写 `conflict_latch`、绝不写任何持久文件。因此：① 在同一 Web 进程存活期间观察到冲突后，可在内存中保留该 key 的冲突闩锁标记直到进程退出；② 若外部随后把文件恢复为与账本 `content_hash` 逐字节匹配的原始内容，且期间**没有** Writer 持久写入 `conflict_latch` 或其他持久见证，则 **Web 进程重启（或下次全新重算确认哈希已匹配时）不保证继续闩锁**。**本合同把“纯外部瞬态篡改后外部已复原且无持久见证”明确列为本轮承诺的故障模型外边界**，不虚构跨重启持久闩锁；若需对 Writer 可见的冲突持久留痕，由生产侧 Writer 在写前/恢复对账发现冲突时按 §4.7 持久追加 `conflict_latch` 实现（Web 始终只读）。
- **不承诺整体目录与权威见证同时回滚**：整个 `data_dir`（含 `sessions.json`、窗口 `.json`、`commit-ledger.jsonl` 与 `commit-head.meta`）若被一起回滚到旧快照，属于明确声明的非目标边界，不在合同承诺范围内。

### 4.9 合法历史修订与旧窗拒绝的区别（及本轮边界）

| 概念 | 判据 | 生产侧与 Writer 行为 |
| --- | --- | --- |
| **当前窗口的合法修订 / 幂等重放** | 通过同一存活 `ctx` 在 Writer 临时 Context 上 `consume` 且满足 `P_pos` 与 `is_current_pos`：正常当前窗口新修订返回 `evaluated`（或 `interrupted`）；未打断同一窗口同 `content_key` 且 M6 自然返回 `evaluation_state == "idempotent_replay"`（**注意：仅 M6 内部自然幂等场景才出现，Writer 从不把它当作崩溃恢复前提**）；合法同窗内容冲突 `window_content_conflict` 返回 `interrupted` 且 `status="not_evaluable"`。对应 `m7_disposition ∈ {"current_ok", "current_not_evaluable", "current_fault"}` | Writer 按 §4.4/§4.7 规则处理：① 同一逻辑提交（同 `(key, rev)` 已有已提交记录或有效 intent）的重试直接走账本幂等 no-op 或 intent 同字节恢复，**不重新 consume**；② 生产侧决定发布新逻辑修订时分配严格更高 `revision`——包括同窗内容冲突产生的保守 `current_not_evaluable`（防止 Web 继续展示旧 `ok` 分值冒充当前）与合法 `current_fault` 修订；写入走七步协议，正式 `ctx` 状态只提交一次 |
| **旧窗 / 水位内迟到拒绝与未知拒绝** | `m7_disposition == "stale_rejected"`（命中 §3.2.2 四个消费前数值游标谓词的 M6 `rejected`），或 `m7_disposition == "rejected_unknown"`（未命中游标但未通过 `P_pos`/`is_current_pos` 的 `rejected`、时间/身份非法、未知 `interrupted` 等），或 `illegal_config`；集成身份错配 `integration_rejected` 已抛 `ExplainError` 无载荷 | Writer **禁止写文件/覆盖/写 intent/补账本/推进持久水位/提交正式 Context**。典型实测：先消费 idx 1,2,3 后重放 idx 2 返回 `status=not_evaluable` 但 `evaluation_state=rejected`，判为 `stale_rejected`；即使调用方给更大 `revision=99` 也拒写。未来 M6 新增未识别拒绝类同样落入 `rejected_unknown` 禁写兜底 |
| **独立历史补算** | 事后离线重跑旧视频段、跳过当前 `ExplainContext` 串行水位去生成历史窗口文件并回填目录 | **本轮明确不授权**；P1 Writer 也不提供“绕过 `consume` 导入补算 JSON”的公开写接口；Context 丢失后的原 scope 亦禁止借补算续写（§4.8.1） |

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
3. **预登记写入 `sessions.json`、空账本与提交头初始化**：全新空目录按 §4.8.2 首次初始化三步原子写入 `sessions.json`（含完整 `bundle` 对象）、0 字节 `commit-ledger.jsonl` 与初始 `commit-head.meta`（既有已登记目录追加新 scope 时按 §4.6.1 第 1 步原子更新 manifest 并紧随同步更新 `commit-head.meta` 的 `manifest_version`/`manifest_bytes_sha256`）后，才开始窗口消费与写入。因此未产生任何窗口的已登记区域，其区域摘要与 bundle 身份也已经固定可查。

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
| —（P1 M7 新增） | string | — | **六值枚举**：`current_ok/current_not_evaluable/current_fault/stale_rejected/illegal_config/rejected_unknown` | `m7_disposition`（及 `m7.m7_disposition`） | Writer 写入许可仅前三可写类（后三类禁写；已落盘记录不得出现）；`status` 仍为主四态，`m7_disposition` 用于解释 fault/not_evaluable/禁写来源 | 黄在 `consume` 内按 §3.2 `P_pos`+游标纯函数生成且 Writer 重算复核；Web 按 §3.5 校验六值词表及与 `status`/`raw_gate_state`/`evaluation_state` 配对（Web 校验不通过拒收） | P1 新增（当前未生产；P0 已对真实 consume/M6 产物与注入反例离线核验六值规则，见 §11.5 第 6 项） |
| —（包络新增） | boolean | — | 严格布尔，不可 null | `candidate_score_releasable` | 控制候选综合分值/等级当前值是否可展示（与值非 null 交叉核验） | 黄生成；Web 核等于 `m7_disposition=="current_ok"` | 映射生成 |
| —（包络新增） | boolean | — | 严格布尔；已落盘文件**恒 true** | `diagnostic_storable` | Web `repository` 入库门控（非 true 拒收），不向 UI 展示为评分字段 | 黄非 true 不写；Web 核严格 true 且 `m7_disposition ∈ {current_ok, current_not_evaluable, current_fault}` | 映射生成 |
| `raw_gate_state` | string | — | `computable/partial/unavailable/fault` | `raw_gate_state` | `mapWindow` → `rawGateState`（原始门控展示） | 双方 `VALID_RAW_GATE_STATES` 核验 | 生产 |
| `final_qualification` | string | — | `candidate_met/candidate_not_met/not_evaluable`（M7 映射后值） | `final_qualification` | `mapWindow` → `finalQualification` | 双方词表核验；**不得单凭它判当前分值**（旧窗实测 `candidate_met` 但候选值 null） | 生产 |
| `aggregate_state` | string | — | `aggregated/not_aggregated` | `aggregate_state`（及 `aggregation.aggregate_state`） | 详情聚合状态标签 | 与 `aggregation.aggregate_state` 一致校验 | 生产 |
| `evaluation_state` | string | — | `evaluated/idempotent_replay/interrupted/rejected/not_evaluable`（五值词表不变，`rejected_unknown` 只属于 `m7_disposition`） | `evaluation_state` | 详情跟踪器评估状态标签（与四态分离展示） | 双方词表核验；`m7_disposition` 为 `stale_rejected/illegal_config/rejected_unknown` 的结果禁写不入盘 | 生产 |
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
   - `sets_status="not_evaluated"`：`A/V/V_score/critical` **必须全部为 `null`**，且 `status ∈ {"not_evaluable","fault"}`、`m7_disposition ∈ {"current_not_evaluable","current_fault"}`；此时不得判“V=0 个有效域”，UI 依 `setsStatus` 显示“未评估”。由于 Writer 拒写全部禁写类（`illegal_config`、`stale_rejected`、`rejected_unknown`），`not_evaluated` 落盘只可能对应通过 `P_pos` 正向准入的合法当前窗口级 `raw_gate_state="fault"`（`m7_disposition=current_fault`，如 A1b），绝不来自拒绝类结果。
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
| **合法当前业务 fault** | `200` | 完整窗口载荷：`status: "fault"`，**有 `session_id`、`window_id`、`zone_id`**（及 `scope_id`、`m7` 证据） | Writer 合法写入的 `m7_disposition="current_fault"` 当前窗口结果（已通过 §3.2.1 `P_pos` 正向定位，非身份/时间非法/未知拒绝导致的 fault），经 `/result/latest` 或 `/result/window` 查询命中 | `httpProvider.getJson` L152–158 已按 `body.session_id/window_id` 是否存在区分 → 不抛 `ServiceError`，进入 `mapWindow` 得 `status="fault"`，UI 渲染四态之“系统故障/窗口业务故障”，候选分值与等级为 null，质量/原因可展开。它不是“加载失败” |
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
| `headcount` | **恒 `null`**（无真实人数来源；不通过密度×面积推算） | `"m7_unproduced_headcount"`（命名已由 Web 会签评论 `8151190688` 确认，见 §14 PEND-07） | `headcount` 恒 null |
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
3. **只写合法当前结果**：绝不写 `no_data` 磁盘文件、绝不写 `stale_rejected`/`illegal_config`/`rejected_unknown` 或任何不满足 `P_pos` 正向准入的结果/未登记区域/身份错配产物；窗口 `consume` 与 `report_event` 均经 Writer 临时 Context 试消费且只在持久提交成功后单次移植正式 `ctx`；不向结果目录写入半写 `.json`、符号链接、非普通文件或超容量文件；目录和账本到达上限即明确停写并报告。
4. **修订与恢复有序**：单 Writer 串行提交；先登记 manifest 并同步 `commit-head.meta` 的 manifest 哈希；窗口提交严格按持久 intent → 不可变窗口文件 → 账本 fsync → `commit-head.meta` 原子替换（唯一持久提交点）→ 正式 `ctx` 单次状态提交执行；高 revision 正常推进，低 revision 拒绝；已入已提交前缀的冲突闩锁跨重启不被低内容偷偷解除；重启从持久账本已提交前缀与 head 恢复文件水位，Context 丢失时不以新空 Context 冒充原状态续算（持久 `sequence_stop` + 显式新 session）。`generated_at` 不冒充修订号，也不因重试随意变动。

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
6. **v3.50 限定收口新增离线规则核验（2026-12-29 实际执行，未改仓库任何代码）**：针对本轮新增的六值 `m7_disposition`/`P_pos` 分类规则与 C02-A 临时 Context 事务协议，在仓库外临时脚本 `verify_c01_c02_design.py`（SHA-256 `c9013233e4c5a022e8e211ad592c5acb9393d9499ac4530c0cffb11dc8ec85ea`）中实现与 §3.2 判据等价的离线函数，直接驱动**未修改的真实 `ExplainContext.consume`、`LevelTracker.consume` 与 `aggregate_candidate`** 并做受控内部故障注入（结果 JSON `verify_c01_c02_design_out.json`，SHA-256 `9b4fb2828de4e41c71b4aec4c4eb8af523a0f7975b6a9847702576b93c2613f7`）。实测结果：
   - **正例全部命中预期**：B→`current_ok`；A1/A2/B2→`current_not_evaluable`（A1 双真提示与 B2 `recommended=false` 断言同时通过）；C7 `config_invalid` 与 `zone_cfgs={}` 跳过 M2→`illegal_config`；顺序 idx0→1→2 依次为 `current_not_evaluable`/`current_fault`/`current_not_evaluable`；A1b 作为全新跟踪器首窗（无 M6 `window` 留痕）也独立判为 `current_fault`；消费 idx 1,2,3 后以 `revision=99` 重放 idx 2 判为 `stale_rejected`；未打断同窗内容冲突经真实 M6 产生 `interrupted: window_content_conflict` 与 `status=not_evaluable` → 判为 `current_not_evaluable`（合法更高 rev 保守修订路径）。§11.2–§11.3 原推导的各场景 disposition 在六值新规则下**全部保持不变**。
   - **负例全部禁写为 `rejected_unknown`（除上述非法配置/旧窗外）**：非游标命中的 `rejected + status=not_evaluable`（`wm=None` 新跟踪器也不落入可写兜底）；身份必需键缺失（缺 `roi_version`）且配 `status=fault`；窗口帧身份非法（`frame_start` 破坏 `index*S`）且配 `status=fault`；真实触发 M6 `observation_time_not_finite` 分支（`idx=fe=10**308`、`S=W=1`、`fps=1e-9`）后配 `status=fault`；仅污染 `input_fingerprints` 触发真实 M6 `scope_mismatch`（其余窗口/帧/FPS 均合法、`end_s>wm` 且配 `status=fault`）→ 全部判为 `rejected_unknown`。
   - **临时 Context 事务等价性实测**：试消费后不提交状态时原 `ctx` 的 `_snapshot()` 与 `static_identity_digest` 逐值不变（模拟映射失败零污染）；连续 3 窗“`deepcopy` 临时 `ctx` 真实 `consume` → 单次 `_tracker` 状态移植”与对照组直接连续 `ctx.consume` 的最终完整 `_snapshot()` **逐项相等**（证明确认计数/水位精确推进一次、无 double count）；`report_event` 在临时 `ctx` 上先推进事件水位、原 `ctx` 在提交前完全不变，提交后事件水位正确生效。
   - **边界声明**：该离线脚本只是外部包装/核验代码（文件存于仓库外 `_m8w3_evidence/`，未提交 git），M7 原生输出 `m7_disposition` 键、正式 `csi_exchange.py` Writer、`.intent`/`commit-head.meta` 落盘协议与 Web 端扩展**仍是 P1 待实施项**，不能用离线推导冒称 P1 代码已实现或已通过端到端测试。本轮限定收口未重跑本地 1149 项全量回归（改动的仅为设计文档；push/PR 双 CI 实际结果以 GitHub 运行记录为准并在交付评论如实报告）。

---

## 12. 后续双方实施责任与 P1 白名单建议（仅建议，须负责人另行授权）

> 本节仅是会签后的 P1 分工提案。**当前 P0 不授权实施以下任何代码、Schema 或测试改动**。P1 须在本合同由双方对同一 HEAD 会签并由负责人独立审查 ACCEPT、明确下发 P1 授权后才启动。

### 12.1 实施顺序与接口冻结门禁

1. **P0 收口**：黄建立本 Draft PR（只含本文件）→ Web 在同一 PR 评论中按 C01–C08 对精确 HEAD 给出逐项 `ACCEPT / ADJUST / PENDING`（Web 不直接推 commit 到黄分支）→ 黄统一在本文件收口修改并推送新 HEAD → 双方针对**同一个新 HEAD** 明确签署 `ACCEPT`（记录精确 HEAD/Tree/时间）→ 停工交负责人独立审查。
2. **P1 开工前置**：负责人明确授权 P1；冻结本合同的工程接口版本（`csi-candidate-exchange/0.1`、字段路径、状态词表、`bundle`/`scope_id` 规范、账本格式与规则）。正式评分 Schema、正式 `csi/level`、候选参数冻结仍不在 P1 自动获得。
3. **双线并行但契约单源**：
   - **黄先交可执行生产链**：最小 M7 `0.3` 两个显式字段（六值 `m7_disposition` 内部纯函数 `classify_m7_disposition` + `P_pos`、`domain_sets_evaluated`）与 `effective` 来源修正、`report_event` 返回值透传、预演 `preview_static_identity`、唯一交换映射 `build_exchange_record`、单 Writer 七步事务（临时 Context 试消费、`.intent` 持久意图、`commit-head.meta` 前缀见证、正式 `ctx` 单次状态移植、`report_event` 同纪律）与账本提交，以及本地可执行的 `test_csi_exchange.py`（含真实 `consume` 产物端到端写盘与 J-C01-SEAL/J-CTX-TX/J-SNAPSHOT 矩阵）。
   - **Web 基于冻结交换 Schema 并行开发消费侧**：可先用黄通过本合同一致性校验生成的真实 `consume` 产物（非手拼成功 dict）做仓储/HTTP/前端联调；Web 不得为赶进度手拼不符合 `m7` 事实源的假载荷宣称集成通过。跨线联调前双方核对所用产物对应的合同版本与 `m7` 摘要规则。

### 12.2 黄（生产侧）P1 建议白名单（仅以下文件）

| 文件 | 变更性质 | 允许范围（严格限定） |
| --- | --- | --- |
| `code/scripts/csi_explain.py` | 最小修改 | ① `_static_identity` 的 `gating_params` 改为规范化 `effective`（§5.2 公式）用于哈希，`declared` 只放非哈希 `config_identity` 视图；② 新增 `m7_disposition`（§3.2 **六值枚举**，由内部纯函数 `classify_m7_disposition` 实现 `P_pos` 与消费前游标优先级分类）与 `domain_sets_evaluated`（严格布尔）到输出，`EXPLAIN_SCHEMA_VERSION` 升 `csi-result-candidate/0.3`；③ `report_event` 增加 `return`；④ `consume` 先验校验 `validate_params`/`normalize_window_config` 非法参数抛 `ExplainError`（先于有状态消费）；⑤ 新增 `preview_static_identity` 纯预演函数供配置包预登记复用（内部复用 `_static_identity`，不重跑评分/跟踪器）。**不改 M1–M6 任何算法计算、权重、阈值、确认逻辑，不改 `csi_level.py`** |
| `code/schemas/csi_result.schema.json` | 最小修改（候选 Schema） | `$id`/`enum` 更新为 `csi-result-candidate/0.3`；`required` 与 `properties` 增加 `m7_disposition`（**六值枚举**：`current_ok/current_not_evaluable/current_fault/stale_rejected/illegal_config/rejected_unknown`）和 `domain_sets_evaluated`（boolean）；`publishable` description 注明仅 `status==ok` 兼容字段、不作交换写入许可；正式 `csi`/`level` 恒 null 与 `status` 三态枚举不变 |
| `code/scripts/csi_exchange.py` | **新增**（唯一生产交换与 Writer 模块） | `build_exchange_record`（唯一 M7→交换映射）；配置包预登记与 `sessions.json` 原子更新并同步 `commit-head.meta` 的 `manifest_version`/`manifest_bytes_sha256`；`CandidateResultWriter`：`write_from_consume` 唯一公开窗口写入入口（**不接受外部结果字典**）实现 §4.1.1 七步协议（锁内预检/`request_input_digest` 幂等与冲突判定/`deepcopy(ctx)` 临时 Context 真实 `consume` 试消费/`classify_m7_disposition` 重算与映射校验/`.intent` 精确字节意图原子持久化/不可变窗口文件原子提交/账本 fsync/`commit-head.meta` 原子替换提交点/正式 `ctx` 单次状态移植与 intent 收尾）；`report_event` 同锁内临时 Context 协议；`.writer.lock` 排他锁与存活 `context_binding_token` 绑定、持久 `sequence_stop` 标记与两类重启恢复；账本与 `commit-head.meta` 重放、链式哈希核验、仅对未提交尾部 `[ledger_bytes, EOF)` 精确截断（不截已提交前缀）、容量到限停写、路径/普通文件/大小校验。离线导入 `server.identity` 与 `server.validate` 唯一哈希/规范化函数，不复制算法 |
| `code/schemas/csi_candidate_exchange.schema.json` | **新增**（候选交换 Schema） | `csi-candidate-exchange/0.1` 交换包络结构定义；含 `m7` 内嵌对象约束、5 键 `window_config`、正式字段 null、`m7_disposition` **六值枚举**与 `diagnostic_storable` 等约束；供黄侧 `jsonschema` 校验 |
| `code/tests/test_csi_explain.py` | 最小修改与补充 | 适配 `0.3` 两个新增键与 `effective` 来源（保留原 126 项断言语义，不删负例）；补：无 `adapter_meta` 早退有效门控参数稳定、顺序正常→当前 fault→恢复身份摘要稳定（adapter 已执行与适用早退）、`report_event` 返回 `interrupted`/`rejected` dict、`zone_cfgs` 按区传 `{zone: cfg}` 检查 |
| `code/tests/test_csi_exchange.py` | **新增**（交换/Writer/账本专项） | 覆盖 C01/C02/C04/C05 全部生产侧正反例：真实 `consume` 产物端到端写盘；`J-C01-SEAL` 六值正反例（内部 `classify_m7_disposition` 单测 + 受控故障注入，公开 API 不收外部 dict）；`J-CTX-TX` 七步事务 9 类失败/崩溃注入与两类重启（断言身份/确认计数/时间/事件水位/精确字节）；`J-SNAPSHOT`/`J-RESTART` 一致快照、未确认完整行、尾片三分法、初始化/缺账本/缺 head、跨重启闩锁、瞬态篡改模型外边界与合法更高 rev 恢复（注明 Context 存活状态）；两区 bundle、不可篡改来源拒绝与容量/路径纪律 |

**黄明确不碰（除非负责人另行书面扩大授权）**：`code/web/**`（含 `identity.py`、`validate.py`、`repository.py`、`app.py`、全部前端文件）、`docs/CSI本地Web接口.md`（v0.3 原文保留，本合同作为 v0.3 之上的联合补充实现依据；若后续需合并修订 v0.3 另走双方确认）、既有其他 `code/schemas/*`、`.github/workflows/**`、`PROGRESS.md`、`handoff.md`、`RQ3` 相关文件、旧 stash。

### 12.3 Web（消费侧）P1 建议白名单（仅 Web 侧文件）

| 文件 | 变更性质 | 允许范围（严格限定） |
| --- | --- | --- |
| `code/web/server/identity.py` | 最小版本化扩展 | ① 新增 `EXCHANGE_DIM_STATES` 与 Exchange 分支的集合/资格校验（§7.5），在 `check_domain_sets`/`check_qualification` 内按 `payload.get("schema_version") == "csi-candidate-exchange/0.1"` 分流，**旧 v0.3 分支逻辑保持原语义逐字不动**；② `compute_scope_id`、`canonical_window_config` 规范化与哈希公式保持不变（它们是双方共享单一实现）；③ `check_window_bounds` 复用不变；④ Exchange 分支同步 §3.5 六值 `m7_disposition` 词表与状态配对校验（`status`/`raw_gate_state`/`evaluation_state` 配对、`candidate_score_releasable` 与非 `current_ok` 当前候选字段 null 核验） |
| `code/web/server/repository.py` | Exchange 模式最小扩展 | ① `_load_manifest` 增加 `bundle` 校验（§6.4），无 `bundle` 的旧 scope 走原逻辑；② `reload` 在 Exchange 模式按 §4.6.2 一致快照读取：复读 `commit-head.meta` 得 `H1==H2`、比对 `sessions.json` 字节哈希 `manifest_bytes_sha256`、只读取并解析 `[0, H1.ledger_bytes)` 账本已提交前缀（核 `seq` 连续与 `ledger_chain_sha256` 链式哈希），有界重试失败不发布混合视图；只发布已提交前缀指向且文件哈希/语义匹配的最高 revision 窗口；未确认尾部（含完整未见证带换行）与孤儿 `.json` 均不发布；③ 显式忽略 `.jsonl`、`commit-head.meta`、锁文件及 `w/_intents/`、`w/_control/` 子目录与非 `.json` 临时文件；④ 交叉核验 `m7.config_identity` 区摘要、顶层平面与 `m7` 一致、§3.5 六值枚举与配对、`diagnostic_storable is True` 且 `m7_disposition` ∈ 三可写值、`detail_missing` 非 true；⑤ 已提交前缀缺失/截断/损坏、链式哈希不符、`commit-head.meta` 缺失/损坏、已登记目录缺账本/head → fail-closed（运行中置 `_ledger_broken=True` 与 `last_reload_ok=False`、结果端点返回 500、只有后续完整一致快照 reload 通过才恢复，冷启动抛错拒绝启动，绝不重建空账本或拿旧视图冒充新核验成功）；最高已提交文件缺失/不可解析 → `_unavailable` 409，哈希/六值语义不符与持久 `conflict_latch` → `_conflicts` 500；保留 `repository.health()` 既有 `last_reload_ok`/`last_reload_error` 输出（纯 Web 瞬态篡改无持久见证边界按 §4.8.3 如实实现） |
| `code/web/server/app.py` | 最小扩展 | ① `SERIES_METRICS` 增加 `csi_base_candidate`、`csi_adjusted_candidate`；② `_series_point` 按 Exchange 版本分支取真实 D1 峰值与候选聚合值、固定正式 `csi/level` 与 `headcount` 为 null、标注新 `metric_origin`；③ 其余 7 端点与错误包结构保持不变（持久权威失效的 500 与既有冲突错误同用 `{status:"fault", detail, at}` 包格式，`/health` 继续经 `app.py` L170 透传 `last_reload_ok`） |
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

| **J-C01-SEAL：C01 六值封底与 `P_pos` 正向定位（覆盖任务书 C01-C 1–8）** | 正例全走公开 `write_from_consume`（内部临时 Context 真实 `consume`）；负例只用**内部 `classify_m7_disposition` 单测**或**受控故障注入**（monkeypatch 内部 `integrate_window` 输出/临时跟踪器输入），公开 API 绝不收外部手拼结果字典：1. A1b 合法当前 fault（全新首窗及顺序 idx0→1 两种）；2. A1/A2 双真提示；3. B 与 B2 原有语义；4. 旧窗（已消费 1,2,3 后重放 idx2）携带 `revision=99`；5. 非游标命中的未知 `rejected + not_evaluable`（含未来新增拒绝类模拟）；6. 身份非法（缺 `roi_version`、`integration_rejected` 错配、`scope_mismatch`）或时间非法（帧号非整数/起止颠倒/`idx*S!=fs`/`fe=10**308,fps=1e-9` 触发 `observation_time_not_finite`）且 `status=fault`（受控注入）；7. 合法当前同窗内容冲突（同一未打断存活 `ctx` 已提交窗 idx rev1 `ok` 后，同窗异内容触发真实 M6 `window_content_conflict`）对照身份错配 `scope_mismatch`；8. 上述全部负例调用 `write_from_consume` 或分类路径时检查正式 `ctx` 与账本/head | 1→`current_fault` 写入成功且 HTTP 200 `status=fault`、当前候选分/等级 null；2→`current_not_evaluable` 且 A1/A2 `evidence_checked=true,recommended=true` 提示可查展示；3→B `current_ok`、B2 `current_not_evaluable` 且 `recommended=false` 不显示提示；4→判 `stale_rejected` 拒写，已有高 rev 与当前指针不变；5→判 `rejected_unknown` 拒写（不落入可写兜底）；6→全部拒写（抛 `ExplainError` 或判 `rejected_unknown`），**绝不因 `status=fault` 落入 `current_fault`**；7→同窗冲突判 `current_not_evaluable` 并以更高 `rev=2` 发布成功，Web 当前视图转为保守 `not_evaluable` 不再显示 rev1 分值，而 `scope_mismatch` 身份错配拒写；8→每次非法结果后断言：正式 `ctx` 的 `_identity_digest`、完整 `_snapshot()`（含 `_counter`、确认等级、`_last_window_end_s`）、`commit-head.meta` 的 `head_rev`/`ledger_bytes`/`ledger_seq`/`ledger_chain_sha256` 及账本精确字节与调用前**逐字节不变**，磁盘新增窗口 `.json` 数与账本行数为 0 |
| **J-MULTI：多区域 scope、空区与配置包隔离** | ① 两区 A/B 同一 bundle（manifest `zone_static_digests` 含 A、B）同一 `scope`：A 产窗、B 不产窗；② 区域 B 的 `zone_cfg` 改变（或同版本不同内容 references、或同版本不同 D6 admission 证据）：预登记生成新 bundle；③ 尝试同 `scope_id` 写入不同 `window_config`/`rules_config_version`/`config_version`；④ 跨会话借用 scope；⑤ 交换载荷 `config_identity.static_identity_digest` 与 bundle 中该区摘要不符（首错文件隔离测试） | ① 两区均共享同一 `scope_id`（若登记于同一 bundle），`latest?zone_id=B` 返回 200 `no_data`，`zones` 含 B；② B 的 `digest_B` 变、A 的 `digest_A` 不变（单区 `zone_cfg` 变化下），新 `config_version` 与新 `scope_id` 生成；新 scope 下 A 用新 Context 重新累计确认计数（不继承旧计数）；③ `compute_scope_id` 不符的文件被 `repository` 隔离；④ 跨会话 scope 404/隔离；⑤ 首错文件拒绝入库且不改变 manifest 基线 |
| **J-REV：修订幂等、冲突、恢复、重试 `generated_at`** | 对同一 `(session,zone,scope,index)`：① 同 `revision` 同 `request_input_digest` 重发（第二次走 `write_from_consume` 预检 no-op 或有效 `.intent` 恢复路径）；② 同 `revision` 不同 `request_input_digest`（如改 `references` 内容）请求；③ 更高 `revision` 合法当前结果（**显式注明原 Context 存活**）；④ 更低 `revision` 到达；⑤ 冲突闩锁已入已提交前缀后只用同 `revision`（同或异输入）重发；⑥ 冲突后提交严格更高 `revision`（**原 Context 存活**） | ① 幂等成功 no-op / intent 同字节补齐：目录该 `(key,rev)` 只有一个最终 `.json`，账本 `head.ledger_seq` 不重复推进，`generated_at` 与精确字节与首次完全相同（不重新 consume 伪造新时间）；② 拒绝覆盖且持久写入 `conflict_latch`（账本 fsync + `commit-head.meta` 更新），相关查询返回 500 冲突；③ 更高 revision 写新不可变文件并完成 head 提交，正式 `ctx` 只提交一次，HTTP 返回新 `revision`；④ 低 revision 被拒且不消费，当前仍高 revision；⑤ 已持久冲突闩锁不自动解除（仍 500 冲突）；⑥ 更高合法 revision 正常恢复 200（旧 rev 冲突记录仍保留在已提交账本前缀作诊断） |
| **J-RESTART：重启、崩溃孤儿、最高已提交缺失/损坏与已提交账本损坏** | 独立进程重启 `build_server` 或全新 `Repository(data_dir)`（验证不依赖进程内 `_watermark`）：<br>R1 正常重启；<br>R2 注入“窗口 `.json` 已 rename 但 head 未推进”崩溃点（分两种：账本行未写；账本完整行带 `\n` 已 flush/甚至已 fsync 但 `commit-head.meta` 未替换），并分别覆盖有有效 `.intent` 与无有效 `.intent` 两组；<br>R3 已提交最高 `revision` 文件被删除（低 rev 文件保留）；<br>R4 已提交最高文件内容被改为另一份合法 JSON（哈希与账本不符）或塞入含 `rejected_unknown` 的文件；<br>R5 已提交最高文件变为坏 JSON；<br>R6 账本文件被删除 / `commit-head.meta` 被删除（目录已有 `sessions.json` 或窗口）；<br>R7 已提交前缀中间完整行损坏、seq 跳号、链式哈希与 `ledger_chain_sha256` 不符、`commit-head.meta` JSON/字段损坏；<br>R8 未确认账本尾部（半行无 `\n` 残片及完整但未见证行）；<br>R9 已提交末行截断（物理文件截短到 `head.ledger_bytes` 以内）；<br>R10 `conflict_latch` 已入已提交前缀后重启；<br>R11 后续提交严格更高 revision 恢复（注明原 Context 存活） | R1 与关机前完全一致；R2 所有未进已提交前缀的文件在恢复完成前均不发布（无其它已提交时 `latest` 合法 `no_data`/精确窗 404），无有效 intent 的孤儿永不凭自报内容补账本且 health/诊断报孤儿计数，有有效 intent 的由 Writer 同字节补提交后可见（同字节、同 rev、同 `generated_at`）；R3 不复活低 rev、不报 `no_data`，`/result/window` 与 `latest`/`series` **409**；R4 **500** 冲突且不自动顶替；R5 **409**（不可解析最高已提交文件视为 unavailable）且不复活低 rev；R6/R7 **fail-closed**（运行中 `_ledger_broken=true`、结果端点 **500**、`/health` 200 且 `last_reload_ok=false`；冷启动拒绝启动；后续一致快照完整核验通过才恢复），绝不报 `200 no_data`；R8 只服务已提交前缀，完整未见证行也不发布，Writer 校验前缀链式哈希后精确 `truncate(ledger_bytes)` 清理未提交尾部再写；R9 判已提交末行截断 **fail-closed**（500/`last_reload_ok=false`），**绝不按 torn tail 自动截除或复活低 rev**；R10 重启后闩锁仍在，同 rev 重发仍 500；R11 以更高合法 revision（原 Context 存活）恢复 200 |
| **J-CTX-TX：C02-A Context 事务原子性、重试不重复计数与两类重启（覆盖 C02-A4 全 9 项）** | 在独立临时目录用真实 `ExplainContext` 驱动 `write_from_consume`，用 monkeypatch/子进程故障钩子依次注入：T1 试消费后映射失败（`build_exchange_record` 受控抛错）；T2 容量或 Schema/语义校验失败（测试限额钩子调小单文件/账本上限，或注入 Schema 不通过变体）；T3 意图持久化前失败（intent `.tmp` fsync 抛错、`os.replace` 前异常，外加 `os.replace` 已生效后才抛错的边界子用例）；T4 意图持久化后文件失败（intent 已落盘后注入窗口临时文件写入/改名失败）；T5 窗口落盘后账本失败（窗口 `.json` 已 rename 后注入账本写/fsync 失败）；T6 持久提交后正式状态提交前异常（head 原子替换成功后、步骤 6 前注入异常）及同进程异常重入；T7 同进程幂等恢复（对 T1–T6 分别以重试/恢复重放调用）；T8 真正新进程（子进程 `os._exit` 硬崩溃）新建空 Context 尝试在原 session/scope 续算下一窗、补旧窗、以高 rev 覆盖旧窗，以及尝试在未持久提交时绕过 intent 凭孤儿文件建提交；T9 显式新 `session_id` + 新 `ExplainContext` 重新开始生产的正例。另在 T4/T5 前插入一次 `Writer.report_event` 验证事件水位与未决提交互斥 | 对全部用例断言四类不变量：① **身份**：`_identity_digest` 与 `static_identity` 正确不变（新 session 独立）；② **确认状态**：`_counter`/`_confirmed_level`/`_confirmed_at_s`/`_last_known` 在 T1–T3（未建立有效 intent）失败前后与试消费前完全一致；T4/T5 在持久提交完成前同样不变；T6 存活 `ctx` 经恢复后完整 `_snapshot()` **恰好等于试消费后 `post_state_digest` 一次**，与连续直接 `consume` 对照组逐字段相等（绝不 double count）；③ **时间/事件水位**：`_last_window_end_s`/`_last_index` 不在失败/未对账窗口上提前推进，存在未决 intent 时拒绝后续窗口与 `report_event`；④ **持久字节与账本**：已持久提交的文件/账本行绝不回滚，T4/T5 恢复只使用 `.intent` 同字节（不重新 consume、不换 rev、不改 `generated_at`），无有效 intent 的孤儿永不触发补账本。T8 新空 Context 的所有原 scope 写入/覆盖/补窗尝试全部拒绝，持久 `sequence_stop` 标记跨重启有效；已提交历史 HTTP 200 可查，`.intent` 恢复仅限原文件/账本同字节完成。T9 新 session 正常写入并从 `_counter=1` 起（不继承旧确认），旧 session 查询保持不变。所有合法更高 revision 恢复用例显式记录 `context_alive=True` |
| **J-SNAPSHOT：C02-B 提交见证、并发一致快照、尾片三分法与初始化边界（覆盖 C02-B5 全 8 项）** | S1 **并发 reload**：Writer 在独立进程/线程连续提交多窗、更高 rev 并穿插新 scope 预登记更新 `sessions.json`，Web 端 2–4 个只读 `Repository` 实例并发循环 `reload` 并查询 `latest`/`window`；S2 **完整未 fsync/未见证行**：测试钩子在账本写入完整合法 JSON+`\n` 并 flush（不调用 `os.fsync`、不更新 `commit-head.meta`），模拟 fsync 前崩溃后 OS 仍留完整行的场景，调用 Web `reload`；S3 **未提交部分尾片**：向账本末尾追加半段无换行 JSON；S4 **已提交末行截断**：把账本物理长度截短到 `head.ledger_bytes - k`（1≤k≤末行长度）；S5 **已有数据但账本/见证缺失**：已提交目录删账本、删 `commit-head.meta`、或保留 `commit-ledger.jsonl` 删 `commit-head.meta`；S6 **初始化边界**：全新空目录按 §4.8.2 三步初始化正例；步骤 3 前中断（仅有 `sessions.json`+0 字节账本）的 Web 冷启动表现与满足窄条件的 Writer 补全恢复、以及目录已有窗口/非空账本时拒绝初始化恢复的反例；S7 **冲突持久与瞬态边界**：Writer 持久 `conflict_latch` 重启保持（交叉 J-RESTART R10）；另测“纯 Web 观察外部瞬态篡改后外部恢复原字节且无持久见证”（记录进程内存闩锁与重启后行为，核对合同不夸大边界）；S8 **最高已提交缺失/损坏与合法更高 rev 恢复**在一致快照并发下的表现（交叉 J-RESTART） | S1 每次成功发布的视图**严格对应某一个完整 `commit-head.meta`**：manifest 字节哈希与 `manifest_version` 匹配、`ledger_bytes` 恰好是 `ledger_seq` 行结尾、链式哈希匹配、发布窗口集合均为该前缀已提交集合（不出现“新账本行配旧 manifest”或跨阶段半更新视图）；有界重试内不撕裂，重试耗尽则 `reload` 失败不部分覆盖。S2 完整未 fsync/未见证行**绝不发布**（对应窗口保持旧视图/无结果而非新结果），Writer 恢复精确截断未提交尾部后重放可正常补提交。S3 残片不阻塞已提交前缀服务，恢复后不粘连后续行。S4 **fail-closed**（500/`last_reload_ok=false`、冷启动拒绝启动），绝不按 torn tail 截除已提交前缀。S5 全部 **fail-closed**（绝不重建空账本/空 head、绝不返回 200 `no_data`）。S6 全新初始化后空 scope 查询返回合法 200 `no_data`；中断初始化对 Web 严格 fail-closed，Writer 仅在窄条件全部满足时补全初始 head，否则拒绝且现场不毁。S7 持久 `conflict_latch` 跨重启保持；纯外部瞬态篡改且外部复原且无持久见证的场景按 §4.8.3 明确记录为故障模型外边界（不虚报跨 Web 重启闩锁断言通过）。S8 缺失/损坏不复活低 rev（409/500），存活 Context 更高合法 rev 正常恢复 200。平台 fsync/目录 fsync 差异按 §4.8.3 在测试报告中如实标注（Windows 不宣称目录项跨整机断电持久） |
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
| J9（合法早退 vs 真正非法配置） | §3.1–3.2、§5.3、J-EARLY、J-C01-SEAL |
| J11（持久水位/崩溃/损坏与合法更高恢复） | §4.5–4.8、J-RESTART、J-CTX-TX、J-SNAPSHOT |
| J14（真实 deferred 跨页竞态） | §8.3 第 4 点、J-J3 第 ⑥ 项 |
| 其余 Web 审计报告 J 编号与 A.1–A.7 覆盖（J5/J7/J8/J10/J12/J13/J15/J16 等） | Web 已在评论 `8151190688` 的 PEND-06 关闭声明中给出逐项映射（J5→§7.4、J7→§7.3、J8→§8.2、J10→§6.5/J-MULTI、J12→§9.1、J13→J-IDENT、J15/J16→J-BROWSER）并确认覆盖无遗漏；黄仍未直接读取原报告本地文件（PEND-06 状态见 §14.1） |

---

## 14. 待决事项与双方会签记录

### 14.1 显式 PENDING / 未冻结清单（不得以口头同意替代）

以下事项按补充裁定与 v3.46–v3.48 及 v3.50 限定裁定如实登记。**其中标 [合同内默认已明确] 的项已有保守默认值，可在 P1 按默认值实施而不阻塞会签，但其未来放宽仍属 PENDING；标 [需会签确认] 的项请 Web 在本次会签中明确表态后收口。**

| 编号 | 事项 | 当前默认 / 状态 | 阻塞级别与负责人 |
| --- | --- | --- | --- |
| PEND-01 | **B2 型机制 3 提示发布策略** | 默认保守不发布（M7 已 `recommended=false`，Writer 可存诊断记录但 Web 不显示提示） | [合同内默认已明确] 默认关闭；未来是否开放 B2 为 PENDING，需双方另行会签。负责人（未来调整）：黄+Web+总控 |
| PEND-02 | `empty_valid_set` 与 `unmatched_computable_conditions` 两 M4 分支实测映射 | 无实测样本；当前一律不发布机制 3 提示 | [合同内默认已明确] 默认不发布；P1 补实测或继续 PENDING（黄） |
| PEND-03 | `n_excluded_pairs` 排除留痕计数、`area_m2` 独立展示来源、真实人数 `headcount`、v0.3 形态 `trend/slope_per_min` 数值来源、D2/D5 生产评分值与正式聚合接入、D7 正式接线（非 debug 显式候选） | 人数/面积等无来源保持 `null`/`PENDING`；D2/D5 `pending` 不产出 INMV；D8 `slope_per_min` 不伪造；D7 区分默认/显式候选 | **PENDING**（不在 P1 自动纳入，禁止推测补齐）；后续算法与数据负责人 |
| PEND-04 | `data_origin="authorized"` 与 `run_mode="live"` | P1 仅 `synthetic/replay/candidate`；W2 与 M7 现有 Schema 均拒绝 authorized/live | **PENDING / HOLD**（真实采集授权、live 时钟锚点另行会签）；负责人 |
| PEND-05 | 正式 `csi`/`level`、正式评分许可与正式 Schema 冻结、候选参数冻结（40/70、N=3、min_valid_domains=4、测试密度候选线等） | 全部未冻结/未开通：`csi/level` 恒 null，`formal_scoring_permitted` 恒 false，候选阈值保留 `candidate` 与未冻结标注 | **PENDING / HOLD**（须 P1–P6 受控验证及后续专项授权）；负责人 |
| PEND-06 | Web 审计报告 `outputs/M8-W3-P0消费侧独立审计.md` 正文及附录原文核对（含 J 编号与 A.1–A.7 映射） | **Web 已确认覆盖并声明可关闭**：Web 在 PR #34 评论 `8151190688`（所审 HEAD `daa3e434…`）声明持有正文 §0–§13 及附录 A.1–A.7（含 v3.48 两处勘误）原文，逐项列出 J1–J16 映射并声明“PEND-06 可关闭”；总控 v3.50 接受该覆盖确认，要求“在最终 HEAD 完成签署确认”。**黄仍未直接读取本地报告原文件**（证据分级如实保留） | **[已由 Web 评论确认，待最终 HEAD 签署确认]** 依据评论 [issuecomment-8151190688](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/34#issuecomment-8151190688) 与总控 v3.50；Web 在最终同 HEAD 签署评论中顺带确认维持即可，无需重开映射 |
| PEND-07 | 交换包络细节命名确认：`schema_version`、`config_version`、`metric_origin`、`scope_id`、`bundle_format` | **Web 已确认命名并声明可关闭**：Web 评论 `8151190688` 确认 `bundle_format="m8w3-config-bundle/1"`、`config_version="cfgpkg-"+64hex`、`scope_id="sc-"+16hex`、`schema_version="csi-candidate-exchange/0.1"`，以及 `metric_origin ∈ {"candidate_aggregate","m7_raw_d1_peak","m7_unproduced_headcount","contract"}`（D1–D7 沿用 `"contract"`；§8.3 表已将 `headcount` 建议项固化为 `"m7_unproduced_headcount"`）。总控 v3.50 接受该命名确认，于最终 HEAD 完成签署确认 | **[已由 Web 评论确认，待最终 HEAD 签署确认]** 上述命名作为 P1 冻结输入候选；本轮 C01/C02 收口未改动 C04/C06 命名，最终同 HEAD 签署时确认维持即可 |
| PEND-08 | 公共根 CI 是否新增 Web 测试步骤 | 本合同不授权改 `.github/workflows/**`；P1 公共双 CI 13/13 只证明其已覆盖的步骤 | PENDING（如需扩大根 CI 白名单须负责人单独授权，不在 P1 默认范围）；负责人 |
| PEND-09 | live 模式下视频相对时间到 Unix 墙上时钟的可信转换锚点 | 当前 `run_mode` 仅 `replay`，无实时观测陈旧计算 | PENDING（与后续 live 准入一并处理，当前禁止用 Unix−视频秒计算观测陈旧） |

### 14.2 会签规则（双方必须针对同一个精确 HEAD 签署）

1. **首轮提交与首轮会签历史（已完成）**：本文件初稿随 Draft PR 首次提交（HEAD `daa3e4346930d93080b01d6596b9a91164a2fc7b`），作者为黄侧唯一共享合同作者；Web 已于评论 `8151190688` 对该 HEAD 完成首轮会签（C01/C02 各一项 ADJUST、C03–C08 ACCEPT、PEND-06/07 确认）。总控 v3.50 裁定 `ADJUST WITH PARTIAL ACCEPTANCE`，进入本轮限定收口。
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
3. **统一限定收口与终签（v3.50 规则）**：黄仅在本文件收口 C01/C02 及直接关联的枚举、矩阵、白名单建议与会签记录并推送新 HEAD（保持 Draft），不提前实施 P1。随后 Web 对收口后的**新精确 HEAD** 做限定复核（重点核对 C01 六值封底/`P_pos` 正向准入、C02-A 七步事务与两类重启、C02-B `commit-head.meta` 前缀见证/一致快照/尾片三分法，以及直接交叉引用；并确认 C03–C08 主体未重开、PEND-06/07 确认维持），在本 PR 发表针对该精确 SHA 的评论。之后双方在**同一个精确最终 HEAD SHA** 于同一 PR 分别留下明确的 `ACCEPT` 评论（任一方仍修改文件产生新 commit，则旧 HEAD 签署失效，须对新 HEAD 重新确认）。**终签以 PR 评论绑定精确 SHA 为准**：本文 §14.3 只回填**已经存在的历史被审 HEAD** 与评论 URL，**绝不预写本文件所在新 commit 自身的 HEAD SHA**（避免自指哈希失效，也绝不为回填文档自身 HEAD 再次产生 commit）。
4. **停工点**：双方同一最终 HEAD 会签完成后即停工，提交总控（负责人）独立终审。黄保持 Draft、**不解除 Draft、不自行 merge、不进入 P1**。负责人独立 ACCEPT 并下发 P1 授权前，一切生产与 Web 代码实施保持 **HOLD**；M9/W4 亦保持 HOLD，正式评分、正式 Schema 与候选参数均未冻结。

### 14.3 会签记录表（随会签推进由黄在同一文件内如实回填）

| 角色 | 姓名 / Agent 身份 | 针对 HEAD SHA | C01–C08 裁定 | 证据（PR 评论 URL / 本地复核范围） | 状态与时间（UTC 或本地时区标注） |
| --- | --- | --- | --- | --- | --- |
| 生产侧合同主笔（初稿作者提交） | 黄（黄侧 Agent 提交） | `daa3e4346930d93080b01d6596b9a91164a2fc7b`（初稿已审 HEAD；Tree `f1c130d8…`） | 提交 C01–C08 初稿供会签（§11 真实 `consume` 证据支撑） | PR #34 初稿提交（https://github.com/Onesummer-D/crowd-vision-state-assessment/commit/daa3e4346930d93080b01d6596b9a91164a2fc7b）；§11 实测脚本与哈希 | **2026-12-26 已提交 Draft 会签请求（Asia/Shanghai）** |
| 消费侧首轮会签 | Web Agent | `daa3e4346930d93080b01d6596b9a91164a2fc7b` | **ADJUST**：C01 `ADJUST-C01-1`、C02 `ADJUST-C02-1`；C03–C08 **ACCEPT**；PEND-06/07 声明可关闭；其余 PEND 保守默认确认 | https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/34#issuecomment-8151190688 | **2026-12-28T13:05:59Z（UTC）已发表首轮会签** |
| 负责人/总控限定裁定（非终签） | 邓（负责人/总控） | 基线针对 `daa3e4346930d93080b01d6596b9a91164a2fc7b` | **ADJUST WITH PARTIAL ACCEPTANCE**：仅 C01/C02 限定收口；C03–C08 主体接受；PEND-06/07 接受确认 | handoff v3.50（`origin/main` `897f5bc071c3c8e2a0c5fe4965aed7acb20a55ba`）及负责人下发《PR #34｜M8/W3-P0 最终限定合同收口》 | **2026-12-28 至 2026-12-29（Asia/Shanghai）** |
| 收口后生产侧终签 | 黄 | **以本 PR 黄侧终签评论绑定的最终精确 HEAD SHA 为准**（不在本文件内自指预写本 commit 哈希） | 待限定收口推送后发表黄侧明确 `ACCEPT`（如后续再改文件则重新对最新 HEAD 签署） | 将落在 PR #34 评论 URL（交付时在 PR 评论中互相引用核对） | **PENDING（待本次收口 HEAD 发布后发表）** |
| 收口后消费侧终签（须与上一行同一 HEAD） | Web Agent | **以 Web 终签评论绑定的最终精确 HEAD SHA 为准（须与黄侧终签同一 SHA）** | PENDING（待对最终 HEAD 限定复核 C01/C02 与交叉引用后发表明确 `ACCEPT`） | 将落在 PR #34 评论 URL | **PENDING** |
| 负责人独立审查 | 邓（负责人/总控） | PENDING | 不在本表代签，须负责人独立裁定 | PENDING | **PENDING / P1 HOLD** |

---

**合同结束声明**：本文件为 M8/W3-P0 唯一共享候选交换合同。它冻结的是经双方会签后的**候选工程交换接口依据**，不冻结正式 Schema、不冻结候选参数、不授予正式评分许可、不授权 P1 生产实施、不启动 M9/W4；`formal_scoring_permitted` 与 `csi/level` 保持恒 false / null，D2/D5 `pending`、D7 显式候选区分、D8 `diagnostic_only`、RQ3 原纪律与旧 stash 保留纪律全部不变。

# Web 工作线（code/web/）

人群视觉感知与状态评估系统的本地监测工作台。**当前进度：W1 静态原型已合并；
W2 本地只读 HTTP 服务与前后端联调（本分支，Draft PR）**。
全部数据为本地合成数据（synthetic/debug），不读真实 M7、不开启正式评分。

## 边界与纪律（W1 + W2 延续）

- `csi=null`、`level=null`、`formal_scoring_permitted=false` 贯穿全部演示窗口；
  不提供任何模拟综合评分或人群等级，不自行计算 INMV/CSI/阈值。
- 四态（数据可用 / 不可评估 / 暂无数据 / 设备故障）为服务与评估语义，非人群等级；
  `fault` 为强制第四态。
- 真实零值与缺失值区分（0 是观测值，"—" 是缺失）；趋势缺失留断点不填零。
- 数据质量、设备故障、人群状态三者独立表达；人工核查提示独立于等级。
- 保留计算精度，仅在展示层（`viewmodels/format.ts`）控制小数位数。
- 区分原始值 V、参与分值 V_score、适用集合 A 与关键域；|V|/|A| 仅作覆盖信息。
- 数据来源 / 运行方式 / 算法用途三维独立声明（`types/domain.ts` 的 DemoContext）。
- 无自动控制、告警推送、用户管理、事故预测功能。

## W2 服务端（`server/` + `fixtures/` + `tests/server/`）

Python 3.11+ 标准库薄服务（零第三方运行时依赖），JSON 文件 + 内存索引（过渡方案，
存储抽象保留，后续可换本地数据库）。**只读**：服务端从不修改数据目录；
载荷原样透传，服务不做任何归一化/评分计算。

- 七端点（仅 GET，兼容 `/api/` 前缀）：
  `/health` `/sessions` `/zones` `/result/latest` `/result/window` `/series` `/quality/latest`
- 固定快照分页（W2 核心）：`/series` 首请求不传 `snapshot` → 服务端发 token 冻结
  结果修订视图；后续原样回传；`offset/limit` 不属于快照身份（换身份回传 → 409）；
  快照 TTL 300s / 最多 64 个 / 32MB 上限（`--snapshot-ttl` 可调）
- 索引键 `(session_id, zone_id, scope, window_id.index)`；
  `scope` 为服务端不透明 ID，映射 `config_version` + `rules_config_version` +
  `window_config` 内容身份（sha256 前 16 位）
- revision 规则：同 revision 同内容幂等；同 revision 异内容 → 该窗口查询 500（冲突显式可见，
  不毒化同区域其他窗口）；低 revision 文件视为已被取代的归档；冲突窗口不进入 `latest`/`series`
- 错误合同：400（缺参/非法值）/ 404（窗口不存在）/ 409（快照失效或身份不匹配）/ 500（冲突）；
  HTTP 错误与结果内 `status=fault` 分离；错误响应不泄漏内部路径
- 安全边界：默认仅监听 `127.0.0.1`，局域网访问须显式 `--host 0.0.0.0`；
  静态托管 realpath 防路径穿越、无目录列表、SPA 无后缀回退 index.html；
  数据文件上限 20000 个 / 单文件 5MB；JSON 严格解析（拒重复键、NaN/Inf），
  损坏文件隔离进 health 计数而不拖垮服务

### 数据目录结构

```text
<data>/
├── sessions.json                 # 会话清单 + 每会话可用 scope（配置身份）
└── <session>/<zone>/w_<index>.<scope_tag>[.r<rev>].json
```

文件名含 scope 身份：同区域同序号的不同配置身份不互相覆盖；`.r<N>` 为低 revision 归档。
每个结果文件必填身份字段：`session_id` `zone_id` `window_id{index,revision}` `status`
（ok/not_evaluable/no_data/fault）`generated_at` `data_origin`（synthetic/authorized）
`run_mode` `purpose` `scope_id`。

### 启动（Windows / Linux 相同）

```bash
# 1. 生成合成数据集（synthetic/debug）
python code/web/fixtures/gen_synthetic.py
#    大规模资源测量集：python code/web/fixtures/gen_synthetic.py --windows 720 --zones 4

# 2. 构建前端
cd code/web/frontend && npm ci && npm run build && cd ../..

# 3. 启动只读服务（同源托管 dist；默认仅本机）
python -m server.app --data fixtures/server-data --dist frontend/dist --port 8000
#    从 code/web/ 目录执行（server 为相对导入包）；局域网显式放开：
#    python -m server.app --data ... --dist ... --host 0.0.0.0 --port 8000

# 4. 浏览器访问 http://127.0.0.1:8000/ （默认 http provider；?mode=fixture 走 W1 演示）
```

### 测试

```bash
# 服务端集成测试（实际启动 HTTP 服务，43 项含身份/冲突/快照/预算反例，stdlib unittest）
python -m unittest discover -s code/web/tests/server -v
# 前端（Vitest 默认 fixture 模式，HTTP 用例 mock fetch）
cd code/web/frontend && npm test
# HTTP 联调浏览器验收（自起 Python 服务 + puppeteer-core 驱动本机 Edge）
node scripts/browser-test-http.mjs
```

## W2 首轮复审集中整改记录（2026-12-20）

整改裁定 ADJUST WITH PARTIAL ACCEPTANCE 的对照与验证结果：

| 组别 | 整改要点 | 验证 |
| --- | --- | --- |
| P0.1 仓储与合成数据合同 | 配置身份（scope）由 `identity.compute_scope_id` 唯一入口规范化并逐文件重算核验；同 scope 异配置/未登记 scope/错绑会话隔离；合成数据统计口径修正（headcount=末帧在框、peak_density=峰值人数/面积、D1 raw 与 counts 严格一致、INMV 正向 clip）；资格语义与接口文档示例对齐（corridor 候选满足 / open 三域候选不足 / 真实零值 / degraded） | 服务端新增 15 项反例测试 |
| P0.2 HTTP 与资源边界 | 请求并发信号量（超限 503）；未知 session/zone/scope 404 区别于已知区域 200 no_data；latest 序列冲突显式 500 禁止回退冒充最新；快照按实际字节预算（超限 413）+ 适用范围核验（修订后 409）；`_in_range` 修复 start_ts=0 边界 | 服务端测试 + 浏览器验收 |
| P0.3 provider 与前端映射 | ServiceError（非 2xx）与 200 业务 fault 分类；series 首响应必须带 token、续页 token 变更/缺 token/offset 回声/降序/重复 index/total 不一致即拒；409 有界重查一次（清累计重取首屏）；scope 选择入口（listScopes/selectScope + 顶栏下拉，切换后全局请求代次失效）；rawValue 按域显式映射（D1 peak_per_m2 等，删 firstNumeric）；未知资格状态抛错；人工核查必须 evidence_checked=true 且 recommended=true；三维度（data_origin/run_mode/purpose）映射并校验；质量报告按 /quality/latest 逐区域消费当前质量 + series 窗口状态统计分离；单区域服务显式拒绝（冲突 500）逐区域容错为 fault 卡 + 汇总置空 | Vitest 111→117（新增 6 组正反例） |

工程验证：npm ci / typecheck / build / check:offline 全过；Vitest 117/117；服务端 unittest 43/43（1 项符号链接用例 Windows 环境 skip）；HTTP 浏览器验收 24/24（新增四态冲突卡、scope 切换重载、600 窗口历史分页、375/390/桌面无横向溢出、断连无回退）；W1 浏览器回归 29/29；断网零外部请求。
资源复测（720 窗 × 4 区，本机 Windows 开发机，非 RK3588 实测）：reload 1173 ms（身份核验优化后；逐文件 realpath 版本 12.8 s 已修正）、/series 首查 44.1 ms、latest p50 6.9 ms、工作集 86 MB（详见 evidence/w2/resource-measurement.log）。

## W2 限定收尾整改记录（2026-12-24）

集中复审裁定（P0.1/P0.2/P0.3 三组封闭缺口）的对照与验证结果：

| 组别 | 整改要点 | 验证 |
| --- | --- | --- |
| P0.1 仓储与合成载荷 | `identity.check_qualification`（双资格布尔/词表/门槛矛盾/fault 门控/no_data last_valid 必须 null）；`check_window_bounds` 修正为 last_valid 必须等于 last_valid_frame/fps 且不越出窗口；manifest 会话级 zones 登记 + **scope 级可选区域清单**（区域发现按配置身份区分，必须是会话级登记子集；修复 scope B 视图混入无结果区域导致同窗判定被破坏的回归）；revision 水位（删高 revision 后低 revision 显式 409）；`sorted` 显式键；`_read_bounded` 有界读取；生成器资格语义对齐 raw_gate、corridor 零值专用集合、fault/no_data last_valid 置 null | 服务端 55→57（新增 12 项反例 + scope 级区域子集/超集 2 项）；Linux (WSL) 57/57 无 skip |
| P0.2 修订/快照/资源边界 | 重复查询参数 400；no_data 路径同样核验 snapshot 适用范围；空 snapshot 结构化 409（先验证适用范围与冻结成员资格）；series 冲突/不可用显式 500/409 不静默缺点；series/quality/zones 回显 `scope_identity`；quality 回显 `window_status`/`quality_reason`；`_BoundedThreadingHTTPServer` 线程创建前有界接入（超限 503） | 服务端反例 + 资源复测：启动 1549.7 ms、series 720 点 20.4 ms、latest p50 15.1 ms、工作集 86.1 MB（非 RK3588） |
| P0.3 provider/状态/映射 | scope 按会话记忆 + `currentScope()`；窗口载荷第四态 fault 修正为合法业务结果（原判定误抛服务故障）；fetchWindow index 回显核验 + no_data 身份核验；seriesPoints 严格核验（筛选回显/整数 index/页长/缺页/点数==total）；qualityReport pinnedScope + 逐区域容错（单区冲突不再致概览 0 卡）；`assertFormalDiscipline` 显式抛错；映射 `rawGateState`/`finalQualification`；humanReview fault 抑制；appStore 迟到不倒写守卫 | Vitest 117→126（新增 9 项）；HTTP 浏览器验收 24/24；W1 回归 29/29 |

工程验证：npm ci / typecheck / build / check:offline 全过；Vitest 126/126；服务端 unittest 57/57（Windows 1 项 symlink skip，Linux WSL 57/57 全执行）；HTTP 浏览器验收 24/24；W1 浏览器回归 29/29；断网零外部请求。
注意：服务必须从 `code/web` 目录内以 `python -m server.app` 启动；仓库根 `code/` 目录会被 Python 标准库 `code` 模块遮蔽。

## W2 终审整改记录（2026-12-24，P0.1/P0.2/P0.3 封闭）

终审裁定 ADJUST WITH PARTIAL ACCEPTANCE 三组缺口的对照与验证结果：

| 组别 | 封闭要点 | 验证 |
| --- | --- | --- |
| P0.1 资格合同 | `check_qualification` 语义对账：域状态词表（D8 禁入任何集合）、degraded 获得评分资格即拒、D2/D5 config_not_ready 与 D7 missing 产生候选分值（inmv 数值）即拒、unavailable/fault 门控与 candidate_met 矛盾即拒、`min_valid_domains` 严格整数且 ≥4、集合↔明细一致性（V∪V_score 的域必须存在于 metrics 且 scoring_eligible=true）、`detail_missing` 严格布尔（字符串 "false" 不得经 bool() 绕过）、`canonical_window_config` step_frames≤window_frames、`window_id.revision` 必须显式；scope 级区域绑定（scope 登记 [A] 下出现 B 的载荷越界隔离） | 服务端 57→68（新增 11 项：8 组非法资格结构、配置/revision 身份、越界载荷、损坏高 revision 不回退、同 revision 跨刷新内容替换冲突、冲突后仅剩低 revision 不可用、合法高 revision 恢复、消失窗口 409、并发刷新串行化、冻结成员资格=筛选范围、非空快照变无数据 409） |
| P0.2 修订水位与冻结快照 | 水位升级为 `(revision, 内容指纹)` 二元组：低 revision 回退/同 revision 内容替换/已观察键整体消失分别显式冲突或不可用（latest/series 409、window 409/500），禁止静默回退 no_data；`reload()` 经 `_reload_lock` 串行化（`series_view` 同一锁内取 problems+recs）；os.walk `onerror` 显式失败；`/series` 先按 from/to 过滤再冻结（token 成员资格=筛选范围，被排除窗口不得经 token 点查） | 同上 11 项反例 + Windows 68/68（1 symlink skip）、Linux WSL 68/68 无 skip |
| P0.3 四态与身份核验 | `WindowFetchResult` 联合（ok/no_data）：200/no_data 为合法空结果，区域/历史/总览页第四态独立展示，绝不落入错误路径；前端三配置身份对账（/sessions 登记三元组，窗口载荷顶层三字段逐项核验；zones/series/quality 的 `scope_identity` 回显核验；元数据缺失 fail-closed）；分页严格合同（offset/limit 必须逐项回显、total 非负整数）；域级双资格 `local/scoringEligible` 映射（非布尔即拒）；`selectScope` epoch 前移（await 前在途请求即失效） | Vitest 126→134（新增 8 项：no_data 联合、配置身份篡改、元数据缺失、scope_identity 回显、分页回显三组、双资格映射、epoch 门控、zone 级乱序）；HTTP 浏览器 24/24、W1 回归 29/29 |

工程验证：npm ci / typecheck / build / check:offline 全过；Vitest 134/134；服务端 unittest 68/68（Windows 1 项 symlink skip，Linux WSL 68/68 全执行无 skip）；HTTP 浏览器验收 24/24；W1 浏览器回归 29/29；断网零外部请求。
资源复测（720 窗 × 4 区，Windows 开发机，非 RK3588 实测）：启动含全量扫描 2754.4 ms（新增校验与水位的确定性开销，较上轮 1549.7 ms 增加）、series 首查 16.2 ms、latest p50 5.3 ms / max 27.6 ms、工作集 86.2 MB（详见 evidence/w2/resource-measurement.log 修正口径）。

## W2 最小反例终审收口记录（2026-12-24）

终审收口裁定（输入合同漏检 / 首次高修订冲突水位 / 前端身份与并发收口）的对照与验证结果：

| 组别 | 封闭要点 | 验证 |
| --- | --- | --- |
| A 服务端输入合同 | `check_input_boundary`：csi/level 必须显式存在且为 null（删除字段不得绕过）、time_basis 显式 video_relative、generated_at 必须有限数且 0 < g ≤ 4102444800；`check_window_bounds`：frame_start/frame_end/start_ts/end_ts 必须显式给出（缺失不得跳过边界校验）、last_valid_frame/last_valid_ts 必须成对；`check_qualification`：inmv 必须在 0–100 量程、missing/config_not_ready 域持有评分资格即拒、D2/D5 伪装 valid/missing 即拒（工程 pending 口径）、V_score 成员 inmv 必须 0–100 数值（null 即拒）、status fault/no_data 与 candidate_met 矛盾即拒 | 服务端 68→73（新增 `test_input_contract_bypass_rejected` 11 组绕过载荷全部隔离且 404） |
| B 修订水位与刷新边界 | 冲突同样推进观察水位 `(observed_rev, None)` 冲突闩锁：首次扫描即出现两份同 revision 不同内容时，随后删除全部高 revision 文件不得回退低 revision（409），仅严格更高合法 revision 可恢复；同 revision 跨刷新内容替换同样闩锁；`sessions.json` 已登记但消失 → 刷新显式失败、旧发布视图保留（不再发布空登记结构）；manifest 为 FIFO/设备类非普通文件 → 拒绝阻塞读取；os.walk 遍历异常统一更新 `last_reload_ok=false` 后抛出 | 服务端新增 4 项（首次扫描高修订冲突不回退、manifest 消失保留旧视图、walk 异常标记刷新失败、FIFO manifest 拒绝）；Windows 73（1 symlink skip）、Linux WSL 73/73 无 skip |
| A 前端映射收紧 | `assertFormalDiscipline`：csi/level 键缺失即拒；三维度收紧为仅 synthetic 来源 + replay 运行方式（authorized/live 拒绝）；非 D8 域 local/scoring_eligible 必须显式布尔；`detail_missing` 严格布尔（字符串 "false" 即拒）；domain_sets 成员非字符串即拒（不静默过滤）；非 detail_missing 窗口 V/V_score 为 null 即拒；no_data 窗口与 raw_gate fault/unavailable 时人工核查提示抑制 | Vitest 新增 6 项映射反例 |
| C provider 身份与并发 | `fetchWindow` 建立 per-window revision 水位：整体验证与映射通过后才提交，陈旧 revision 响应（回退）即拒；窗口边界时间身份核验（revision/index 正整数、帧边界 fe≥fs、时间基 end≥start、last_valid 成对且 ts≈frame/fps）；合法 no_data 同样核验 `scope_identity` 回显；series points 必须数组、index 非负整数、total 非负有界；`qualityReport` 不再构造伪造 no_data 字典（失败即失败）、单区域身份/配置核验纳入该区域容错（`latest_quality_identity_mismatch`，其余合法区域正常入报告）、`latest_quality_unusable` 附带 `window_status`；`selectScope` 提交时重断言生效身份并推进 epoch，迟到完成分支恢复已提交身份（乱序完成不得把 provider 写回旧 scope） | Vitest 新增 6 项（revision 水位、边界身份缺失、no_data scope_identity、series 分页严格四连、qualityReport 单区域容错）+ `appStoreScopeRace` 2 项乱序/epoch 反例 |
| 浏览器验收 | 新增 no_data 空态用例：独立数据集会话 ND（区域 A/B 均登记，仅 A 有结果窗口），总览对 ND/B 明确展示第四态空态卡（"暂无数据 · 当前配置身份下无结果窗口"），非故障、非错误路径、不置空同窗汇总 | HTTP 浏览器验收 24→26 全通过；W1 回归 29/29 |

工程验证：npm ci / typecheck / build / check:offline 全过；Vitest 134→148；服务端 unittest 68→73（Windows 1 项 symlink skip，Linux WSL 73/73 全执行无 skip）；HTTP 浏览器验收 26/26；W1 浏览器回归 29/29；断网零外部请求。

夹具合同对齐（非放宽预期）：服务端 `test_series_snapshot_freezes_view` 与 `test_snapshot_applicability_on_point_endpoints` 的载荷补齐完整 window_id 边界身份并在用例结束恢复数据集原文件字节（修复既有夹具销毁数据集窗口的泄漏）；前端 `windowBody` 补齐完整边界身份，内联 metrics 补双资格字段，no_data 夹具补 `scope_identity` 回显。

资源复测（2885 文件数据集，Windows 开发机，非 RK3588 实测）：启动含全量扫描 3749.7 ms、health 16.2 ms、series 首查 720 点 31.2 ms、latest p50 14.9 ms、latest max 30.9 ms、进程工作集 86.1 MB（详见 evidence/w2/resource-measurement.log；口径修正：latest max 为延迟毫秒，86.1 MB 为内存占用，二者不混淆）。

## 字段映射与 PENDING 清单（W2）

| 项 | 状态 |
| --- | --- |
| csi / level | 恒 null（服务端强制），正式评分未开通 |
| `formal_scoring_permitted` | 恒 false |
| headcount / peak_density | **synthetic 扩展 metric**（`metric_origin=synthetic_extension`），非 v0.3 签认 metric；M7 接入时人数来源需与算法侧确认 |
| D1–D7 INMV、域级双资格 | 合成手算常量/声明（文档 A/C 同型），前端不做归一化 |
| 设备信息 | v0.3 无来源：前端显示空/未知，不凭服务可连接宣称设备正常 |
| 时间新鲜度 | `generated_at` 为 Unix 生成时刻；生成滞后=当前绝对时间−生成时刻；末次观测=窗口内 `last_valid_ts`；live 时间锚点待 M7 |
| `qualityReport` | v0.3 为区域级；前端 HTTP provider 内部逐区域查询合并为会话视图（不虚构跨区域统计） |
| `n_excluded_pairs` 等明细 | M7 未生产，接口保留、前端不展示伪造值 |
| RK3588 实测 | 未进行；资源数字均为 Windows 开发机测量 |

## 目录

```text
code/web/
├── docs/          W0 设计审查回填版文档（01–05）
├── evidence/      W1 验收证据（页面截图/日志）；w2/ 为 W2 联调证据
├── server/        W2 只读 HTTP 服务（Python stdlib：validate/repository/snapshots/app）
├── fixtures/      合成数据生成器 gen_synthetic.py + server-data/（synthetic/debug）
├── tests/server/  服务端集成测试（unittest，实际起 HTTP 服务）
└── frontend/      Vue 3 + Vite + TypeScript + ECharts（按需模块引入）
    ├── src/components/    AppShell / StatusBadge / KpiCard / TrendChart / SourceTag
    ├── src/pages/         监测总览 / 区域详情 / 历史回溯 / 质量诊断 / 设备信息 / 关于
    ├── src/viewmodels/    独立 ViewModel 层 + 展示层格式化（唯一舍入入口）
    ├── src/providers/     数据适配层：types 接口 + fixture provider + http provider（W2）
    ├── src/fixtures/      本地合成数据（fixture 演示模式，与算法输出隔离）
    ├── src/state/         全局上下文（会话/区域选择、加载与错误态、请求代次守卫）
    └── src/__tests__/     Vitest 单元/组件/页面级测试（默认 fixture 模式）
```

## 本地运行

```bash
cd code/web/frontend
npm ci          # 锁文件可复现
npm run dev     # 开发预览（?mode=fixture 无后端演示）
npm run build   # 类型检查 + 生产构建（vue-tsc --noEmit && vite build）
npm test        # Vitest 单元/组件/语义/页面级测试（默认 fixture 模式）
npm run test:browser      # W1 浏览器级验收（fixture 模式，自托管 dist）
npm run test:browser:http # W2 HTTP 联调浏览器验收（自起 Python 只读服务）
npm run capture:evidence  # 证据截图采集（覆盖 ../evidence/）
npm run check:offline     # 构建产物无外部 URL 引用
```

## W1 验收记录（2026-12-16，限定收尾整改后）

环境：Node v24.21.0 / npm 11.12.1（Windows 11，本机 Edge 无头）。

| 验收项 | 结果 |
| --- | --- |
| 锁文件 + npm ci / build / typecheck / test 可复现 | npm ci 重装后 build/typecheck/test 全部通过 |
| 单元/组件/语义测试 | vitest **85/85 通过**（含 fixture 语义/时间因果 20 项） |
| 页面级流程反例（jsdom + 真实路由 + 可控延迟/失败 provider） | 下钻 S1/D 后切区域 A/切会话 S2 不被旧 query 拉回、延迟旧请求不覆盖、失败无残留、no_data 区域 C 下钻、非法 query 回退 |
| 页面级浏览器测试 | `test:browser` **29/29 通过**（六页面走查、下钻三元组、下钻后连续操作、历史快速切换、fault 无残留、历史真实零值/缺失、S1→S2→S1 往返、未核验证据抑制、D7 pending 无分值、键盘可达、375/390px 无横向溢出），**非本地请求拦截 0 个**，日志见 `evidence/browser-test.log` |
| 六页面可交互、控件真实可用 | 顶栏全局会话切换、区域卡下钻（带 session/zone）、区域/历史页窗口选择器、质量行展开定位均真实驱动数据加载 |
| 异步乱序防护 | 每页统一请求代次守卫；异步返回先核验代次再写入；路由离开使旧请求失效；含可控延迟反例测试 |
| 四态/零值/null/过期语义 | 四态卡齐全（含 fault 强制第四态）；0 与 — 区分；趋势缺失留断点；回放数据标"历史"不套实时过期 |
| 科研语义（D4/D5/D6 合同修正） | D4 严格采用 M3 公式 100×clip((μ−v)/μ,0,1)（v=1.05、μ=1.2 → 12.5，不再额外除以 0.5）；D3 成分含参考界可手算（7/20=0.35、0.0132/0.04=0.33 → 34.0）；D5=resultant_R、D6=reverse_ratio 无量纲；A/Critical 按 main csi_applicability.py 核对（D2/D5/D7 保留适用性，D6 仅 corridor 关键）；degraded 不入 V；D8 恒 diagnostic_only |
| 时间身份 | 全部快照满足 start ≤ 末次观测 ≤ end ≤ 生成时间；no_data/fault 不伪造末次观测；HistoryPoint 保存真实窗口起止；历史快照不回填最新窗口面积/域明细 |
| ≥2 会话 × 多区域多窗口反例 | S1（A–D 四区域四态）/ S2（A–C 三区域），多窗口历史，含故障、缺失、not_evaluable、no_data |
| 移动端响应式 | 真实修复 390px 溢出（移除全局 overflow-x:hidden 掩盖）；桌面 1280 + 390px + 375px 截图共 10 张（`evidence/01–10`），由 `capture:evidence` 脚本采集 |
| 导航选中态 / 信息层级 | router-link-active 选中态；顶栏全局上下文（会话下拉 + 回放标注）；KPI 口径次级文字 |
| 键盘可达 | 原生 select / router-link / 统一 :focus-visible 样式；浏览器测试含 Tab 走查断言 |
| 断网构建产物 + 体积 | check:offline 通过；ECharts 改 `echarts/core` 按需引入后 dist JS **609.11 kB（gzip 210.46 kB）** |
| 不触碰公共 CI | 本 PR 不含 CI 改动 |

## 后续阶段（不在本 PR）

- W3：按 v0.3 对齐字段，消费 M7 真实输出（本服务 Repository 抽象保留，JSON 仅为过渡）。
- W4：RK3588 板端静态托管部署与局域网访问联调（`--host 0.0.0.0` 显式放开 +
  局域网安全要求，见任务书）。

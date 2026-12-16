# CSI 本地 Web 协作清单（原致夏，2026-12-15 更新）

状态：**draft v0.3 配套，未冻结。现协作对象：邓（Web 前端/服务）/ 黄（算法结果与数据契约）**（原"待夏确认"随 Web 责任人变更失效；保留原路径不更名）。
本清单按 PR #18 复审 §四与 PR #26 复审 P0.5 更新，作为协作讨论基础。
接口约定正文见 `docs/CSI本地Web接口.md`（**草案 v0.3 draft，2026-12-15，
pending 黄签认**）。**双方确认前不实现 Web 业务接口。**

## 一、五项待对齐问题（源自接口草案，P2，可随原型推进逐步确认）

1. **端点命名与分页参数风格**：`/result/window?index=` 查询参数风格
   vs 路径参数风格（如 `/result/window/12`）；历史序列 `/series` 的
   分页参数（offset/limit vs cursor）；
2. **前端轮询/推送方式与增量判断**：轮询间隔建议、是否使用
   `generated_at`（Unix）做增量判断、离线回放阶段是否只需要手动刷新
   （实时模式才应用过期判定）；
3. **时间轴展示**：用 `window_id.start_ts/end_ts`（视频相对时间）直接
   渲染窗口轴，还是由服务端提供重采样序列；多窗口时间轴的缩放与
   对齐方式；
4. **区域多选/全局视图**：接口层不做聚合的前提下，前端多次请求
   （每区域一次 `/result/latest`）还是增加 `/result/latest?zone_id=all`
   一次取回；全局总览页面（多区域卡片）的数据组织方式；
5. **不可评估态的前端交互**：not_evaluable 窗口是否允许用户展开质量
   面板、查看可用人数/趋势；no_data 窗口的占位与最近可用窗口跳转
   行为。

## 二、请黄确认的事项（Web → 算法/数据契约，P1 字段级）

1. **数据身份三维度字段名**：数据来源（`synthetic`/`authorized`）、
   运行方式（`replay`/`live`）、算法用途及许可（`debug`/`candidate`/
   `formal_scoring_permitted`）——维度划分与独立语义已由负责人
   2026-12-15 终审锁定，具体字段名待黄确认；
2. **结果 schema 顶层透传项**：`window_config` 快照、`rules_config_version`
   （v3.1）是否入 schema 顶层；
3. **质量面板扩充字段**：分子排除留痕（截断框/GCP 域外/奇异投影等按
   原因计数）、`n_excluded_pairs`、密度局部资格 `local_eligible` vs
   `scoring_eligible` 双资格分层——字段清单待黄确认后冻结；
4. **degraded 参与条件声明字段**：降级值展示与"显式声明可参与评分"
   的字段表达；
5. **D7 接线状态字段**：在线统计版本（dwell_online PR #25）与
   adapter/M3 接线状态的表达（v0.3 草案用 `online_stats` +
   `adapter_wiring` 两块，待确认）；
6. **raw 字段名对齐**：`dim` 采用 D1–D8 编号 + 语义名，`raw` 字段名
   与 adapter/M7 输出一致（`peak_per_m2`、`N_stag`、`growth_per_s`、
   `person_median_mps`、`resultant_R`、`reverse_ratio`、
   `median_lower_bound_s`），确认无歧义。

## 三、RQ2 侧已固定的口径（v0.3 已定结论，不再重复讨论）

- 只读本地 HTTP，仅 GET；数据由服务端离线生成 JSON（M7），Web 层
  只读展示；
- 数据身份三维度独立表达：合成数据标 `data_origin: "synthetic"` +
  用途 `debug`/`candidate`；获授权真实数据标 `data_origin: "authorized"`；
  **获授权 ≠ 具备正式评分许可**（`formal_scoring_permitted` 当前恒
  false，M5–M7 HOLD）；
- 四态 ok / not_evaluable / no_data / fault 必须视觉分离，
  not_evaluable 不得渲染为正常 0 分；
- `status`（数据/系统状态）与 `level`（人群状态）分离；正式评分许可
  授予前 `csi`/`level` 恒 null，前端不得展示任何模拟等级；
- 标定无效窗口 CSI 与 level 为 null，物理密度缺失，质量面板如实
  展示原因；
- 域集合 A ⊇ V ⊇ V_score，D8 恒 diagnostic_only，D2/D5 pending、
  D7 接线验收前候选分值恒 null；聚合分母为 Σwᵢ，|V|/|A| 仅覆盖信息；
- 数值精度：未舍入值加权，舍入仅发生在展示层；
- 人工核查提示独立于 level，仅在有可靠异常证据时产生；
- 轨迹观测/检出数量比仅以 `observation_ratio_not_recall` 语义展示，
  不得呈现为"真实人数低估率/召回率"；
- 候选阈值（40/70、10s、3-out-of-3、P10/P90 参考界）全部不冻结，
  接口如实透传 `candidate: true`，前端不得硬编码阈值判断。

## 四、下一步

黄签认 v0.3 数据语义与 §二字段后，双方冻结一版接口约定；Web 侧
按 W2 计划实现只读 GET stub（合成 fixture），W3 按冻结版对齐字段并
消费 M7 真实输出。签认前 Web 仅维护静态原型（fixture provider，
无业务端点）。

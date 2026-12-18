# CSI 本地 Web 协作清单（原致夏，2026-12-18 更新）

状态：**v0.3 双方候选语义已确认（2026-12-18）**。协作对象：邓（Web 前端/服务）/ 黄（算法结果与数据契约）（原"待夏确认"随 Web 责任人变更失效；保留原路径不更名）。
会签依据：黄已于 PR #28 评论 7833427698（thisisCarys，2026-12-18）正式接受接口文档原第七节第 11–19 项全部会签意见。
接口约定正文见 `docs/CSI本地Web接口.md`（v0.3，2026-12-18 双方候选语义确认修订）。**真实 M7 输出仍待实施验收，正式 schema 未冻结；双方确认的业务接口实现按 W2 放行后开始。**

## 一、五项接口设计问题（原 P2，2026-12-18 已全部确认）

1. **端点命名与分页参数风格**：确认查询参数风格（`/result/window?index=`），不改造为路径参数；`/series` 按 `window_id.index` 降序 + offset/limit 分页；W2 必须实现固定查询快照或等效冻结结果视图（**强制交付要求**，不允许仅以 index 上界的弱一致分页过渡）；snapshot token 随响应返回、后续请求原样回传，与查询条件及配置身份五元组绑定；
2. **前端轮询/推送与增量判断**：禁止单独用 `generated_at` 判增量；新窗口按 index，同窗口修订须加单调递增 `revision`（同 revision 幂等，迟到低 revision 不得覆盖）；`generated_at` 仅表达结果生成滞后；replay 手动刷新，live 可选 5 s 轮询（建议值，不冻结）；
3. **时间轴展示**：前端按 `window_id.start_ts/end_ts` 直接渲染窗口轴，不重采样、不由服务端重采样序列；
4. **区域多选/全局视图**：接口层不做聚合、不增 `zone_id=all`；前端每区域独立请求 `/result/latest`；查询作用域绑定 session / zone / scope（scope 为不透明 ID，映射三项配置身份）；
5. **不可评估态的前端交互**：`not_evaluable` 窗口允许展开质量面板并查看可用人数/趋势；no_data 窗口占位展示、不补零、不继承最近可用窗口指标或资格。

## 二、请黄确认的事项（原 P1 字段级，2026-12-18 已全部确认）

1. **数据身份字段名已确认**：`data_origin`（synthetic/authorized）、`run_mode`（replay/live）、`purpose`（debug/candidate/…）、`formal_scoring_permitted`（当前恒 false）；三维度语义独立——获授权真实数据 replay 候选算法不自动具有正式评分许可；
2. **结果 schema 顶层透传项已确认**：`rules_config_version` 与 `window_config` 快照入结果顶层；
3. **质量面板扩充字段已确认**：域级双资格字段统一为 `local_eligible` / `scoring_eligible`（区分原始门控与最终资格、历史未知资格与真实空集合；历史实际保存的资格如实回放，仅明细不可用时置未知）；窗口级另有独立 `raw_gate_state` / `final_qualification`，与域级双资格并存、不互相替代；排除留痕计数 `n_excluded_pairs` 等未生产字段保持 PENDING、不伪造；
4. **degraded 参与条件声明字段已确认**：降级值可展示；按现行 M4 不进入 V、不预设评分例外；若未来开放须由算法侧显式声明参与条件字段，前端不得自行计入；
5. **D7 接线状态表达已确认**：`online_stats` + `adapter_wiring` 两块表达"统计可用、评分未接线"两态；
6. **raw 字段名已确认**：`dim` 采用 D1–D8 编号 + 语义名，`raw` 字段名与 adapter/M7 输出一致（`peak_per_m2`、`N_stag`、`growth_per_s`、`person_median_mps`、`resultant_R`、`reverse_ratio`、`median_lower_bound_s`）。

## 三、RQ2 侧已固定的口径（v0.3 已定结论，不再重复讨论）

- 只读本地 HTTP，仅 GET；数据由服务端离线生成 JSON（M7），Web 层只读展示；
- 数据身份三维度独立表达：合成数据标 `data_origin: "synthetic"` + 用途 `debug`/`candidate`；获授权真实数据标 `data_origin: "authorized"`；**获授权 ≠ 具备正式评分许可**（`formal_scoring_permitted` 当前恒 false，M5–M7 HOLD）；
- 四态 ok / not_evaluable / no_data / fault 必须视觉分离，not_evaluable 不得渲染为正常 0 分；
- `status`（数据/系统状态）与 `level`（人群状态）分离；正式评分许可授予前 `csi`/`level` 恒 null，前端不得展示任何模拟等级；
- 标定无效窗口 CSI 与 level 为 null，物理密度缺失，质量面板如实展示原因；
- 域集合 A ⊇ V ⊇ V_score，D8 恒 diagnostic_only，D2/D5 配置未就绪保留适用性、D7 接线验收前候选分值恒 null；聚合分母为 Σwᵢ，|V|/|A| 仅覆盖信息；degraded 不进入 V；
- 数值精度：未舍入值加权，舍入仅发生在展示层；
- 人工核查提示独立于 level，仅在有可靠异常证据时产生，候选分数不得自行触发；
- 轨迹观测/检出数量比仅以 `observation_ratio_not_recall` 语义展示，不得呈现为"真实人数低估率/召回率"；
- 候选阈值（40/70、10s、3-out-of-3、P10/P90 参考界）全部不冻结，接口如实透传 `candidate: true`，前端不得硬编码阈值判断。

## 四、下一步

- **W2（HOLD，待本文档验收合并后由负责人另行放行）**：Web 侧按确认版 v0.3 实现只读 GET（JSON 文件存储仅为 W2 过渡方案，不取消阶段五数据库要求）；HTTP 错误合同（400/404/409/5xx）与结果内 `status:"fault"` 分离；`scope` 统一为不透明 ID（映射 config_version、rules_config_version、window_config 内容身份三项配置），session_id / zone_id 单独传递、完整五元组绑定；snapshot token 为强制交付（首次 series 不传、后续原样回传；offset/limit 不属于快照身份）；`GET /sessions` 返回可选 scope、不暴露内部数据目录实际路径；前端逐请求身份核验沿用 PR #27 验收纪律；
- **W3**：消费 M7 真实输出，按实施验收对齐最终 schema（live 时间转换锚点与采集侧确认）；
- 接口实现放行前 Web 仅维护静态原型（fixture provider，无业务端点）。

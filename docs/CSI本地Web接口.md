# CSI 本地 Web 接口约定（草案 v0.3，2026-12-18 双方候选语义确认修订）

状态：**草案 v0.3（双方候选接口语义已确认 2026-12-18，未冻结）**（Web 责任人：邓；
算法与数据契约：黄）。**2026-12-18 黄已在 PR #28（评论 7833427698）正式接受
全部补充会签意见（原第七节第 11–19 项），负责人侧已确认**；真实 M7 输出
及正式数据接入仍待实施和验收，正式结果 schema 未冻结。
本版在 2026-12-15 v0.3 draft 基础上按 PR #26 限定收尾复审（收尾 D）纠正
残余合同错误：全部 JSON 示例通过标准解析；删除候选综合聚合数值演示
（M5 未实施，且有效域数不得低于候选门槛 4）；D4/D5/D6/D7 及集合资格
按现行已验收工程纠正；degraded 按现行 M4 不进入 V；删除无可靠证据的
人工核查提示示例。修订依据：`docs/CSI指标公式对照.md`（会签 v4）、
`docs/RQ2第三批CSI工程拆分.md`（v2）、PR #22/#24/#25 已合并工程
（csi_rules v3.1 / csi_applicability / csi_quality_gate / csi_inmv /
csi_dwell_online / csi_window_adapter）、`code/scripts/csi_applicability.py`
（M2）、`code/scripts/csi_inmv.py`（M3）、PR #28 候选窗口集成（Draft，
v0.2，待最终验收）。差异明细见
`code/web/docs/03-接口v0.2差异审查与v0.3待确认清单.md`；端点风格、
分页、刷新与错误合同按 2026-12-18 会签结论修订（见 §五、§七）。

批准范围（继承 PR #18 复审 §四）：起草接口约定及 JSON Schema，可用合成数据
建立只读离线原型并明确标注数据来源；**不得实现与对方前端不兼容的接口**
——字段分歧以双方确认后的修订版为准。

## 一、总体约定

- 传输：本地 HTTP，**只读**，仅 GET；不提供任何写/触发计算的端点；
- 数据流：服务端按 CSI 更新周期离线生成结果 JSON（M7 输出），Web 层
  只负责读取与展示；原型阶段数据来源为**合成数据**
  （`data_origin: "synthetic"`），真实数据须获授权并标注
  （`data_origin: "authorized"`）；
- 标识三元组：每次评估结果必须携带 `zone_id`（区域）、`session_id`
  （采集/标定会话，合成数据用合成会话 id，不得为 null）、`window_id`
  （窗口序号 + 起止帧/时刻 + 修订号，见 §五 P0.3）；历史查询与最新结果
  查询均以三元组定位；
- 版本：`schema_version: "0.3"`（`contract_version` 保持 `"1.2"`，轨迹
  契约未变）、`config_version`（参考界/阈值配置版本，候选期必填并标注
  `candidate: true`）；**`rules_config_version`（工程 v3.1）与
  `window_config` 快照入结果 schema 顶层**（2026-12-18 会签确认，
  原第 12 项），`formal_scoring_permitted` 由 M2 透传；
- **数据身份四字段独立表达**（2026-12-18 会签确认字段名，原第 11 项；
  替代 v0.2 单字段 `mode`）：
  | 字段 | 取值 | 语义 |
  |---|---|---|
  | `data_origin` | `synthetic` / `authorized` | 数据是合成还是获授权真实数据 |
  | `run_mode` | `replay` / `live` | 离线回放还是实时轮询 |
  | `purpose` | `debug` / `candidate` | 算法用途性质 |
  | `formal_scoring_permitted` | 布尔，**当前恒 false** | 是否具备正式评分许可 |

  四个字段语义必须独立：例如**获授权真实视频可用于离线候选算法回放**
  （authorized + replay + candidate + formal_scoring_permitted=false），
  并不意味着它具有正式评分许可。
  前端按字段分别渲染标注，禁止用单一 badge 混写；
- 合成示例必须 `data_origin: "synthetic"`、用途标注 `debug` 或
  `candidate`；正式评分许可未授予前 `formal_scoring_permitted: false`，
  此时 `csi` 与 `level` 必须为 null（见 §二）；
- 时间：**双时间基，必须区分**——窗口内所有 `*_ts` 为视频相对时间
  （秒，自视频起点），顶层 `time_basis: "video_relative"` 声明；
  `generated_at` 为 Unix 秒（结果文件生成时刻，服务端时钟）。禁止
  将两类时间混用或互相推断。

## 二、域集合与评分资格（v0.3 新增，替代 v0.2 隐式表达）

- 适用指标域集合 **A**、M4 原始质量门控输出 **V**、M3 归一化后最终有效
  集合 **V_score**、当前场景关键域集合 **Critical** 为四个独立集合，
  必须满足 **V_score ⊆ V ⊆ A**；禁止将原始值称为 V 或将归一化分值
  称为 V_score；关键域采用具体域编号（D1–D7），不使用区域名称代替；
- **INMV** 为单个指标域的归一化分值，尺度 0–100；
- **A 与 Critical 按 M2（csi_applicability.py）判定**：D1 恒适用、恒
  关键；D2/D5 待决映射**保留适用性**并标记配置未就绪，不移出 A；
  D3 瓶颈 true/unconfirmed 时关键；D4 适用，当前 M2 未规定为关键域；
  D6 仅 corridor 适用且关键，open 区域为结构不适用；D7 保留适用性
  （存在非瓶颈通行区 entry 阶段诊断例外，严格按 M2）；D8 恒
  `diagnostic_only`，不入 A/V/V_score；
- **D5 为方向集中度 resultant_R，D6 为逆向比例 reverse_ratio，均为
  无量纲比例**；raw 字段不带速度单位；
- **D8 趋势恒 `diagnostic_only`**（会签方案 C）：不入 A、不入评分分母，
  永不进入 `participating_dims` 与 `weights`，仅作解释展示（单列
  `diagnostics` 区块或 metrics 中状态 `diagnostic_only`）；
- 候选评分域 D1–D7 共 7 域；D7 独立在线原始统计已验收（PR #25），
  adapter 与 M3 归一化接线为候选集成（PR #28，Draft，尚待最终验收）
  ——字段须能表达"统计可用、评分未接线"两态，接线验收前 D7 候选分值
  恒 null、不进入 V_score；普通入口 D7 保守 missing；
- **域级双资格（2026-12-18 会签确认，原第 13 项）**：每域两个平铺
  布尔字段 **`local_eligible`**（本窗口局部可计算/可展示）与
  **`scoring_eligible`**（严格进入评分流程），A/B/C 示例字段位置
  一致；仅 `scoring_eligible: true` 的域可进入 V/V_score；degraded
  域 `local_eligible: true` 时原始值仍可展示，但 `scoring_eligible`
  不得自动为 true；
- **窗口级门控与最终资格（独立于域级双资格）**：`raw_gate_state`
  采用实际 M4 词表（`fault` / `unavailable` / `partial` /
  `computable`）；`final_qualification`（归一化后窗口级最终资格：
  `candidate_met` / `candidate_not_met` / `not_evaluable`）为结果
  顶层独立字段，**不替代域级双资格**；`final_qualification` 属候选
  Web 载荷设计，真实 M7 映射待实施验收；域级归一化参考无效时须
  重新核对该域最终资格；
- **V 与 V_score 分别判定，不得合并**：V 对应 M4 原始质量门控输出
  集合，V_score 对应 M3 归一化后的最终有效集合，必须满足
  V_score ⊆ V，但**允许 V ⊋ V_score**——如归一化参考（如 D4 阶段
  参考速度、D1 P10/P90 参考界）无效或窗口配置不兼容时，该域
  ∈ V 但 ∉ V_score（示例：D4 ∈ V，但阶段参考未标定 → D4 ∉
  V_score，前端按两集合分别渲染，不得以 |V| 顶替 |V_score|）；
- **历史资格回放**：历史结果中**实际保存的资格信息如实回放**，不得
  一律置空；仅当历史明细未保存/不可用（未知）时，V/V_score 与资格
  字段置 null/占位并标注"历史明细不可用/未知"，与真实空集合（当前
  窗口 V=∅，如实显示 0）严格区分。此为接口通用规则；W1 fixture
  因未保存历史资格而一律不回放属**实现期简化**，不得写成永久接口
  规则；
- **未生产字段保持 PENDING**：分子排除留痕计数、`n_excluded_pairs`
  等尚未由算法侧生产的字段在 schema 中保留占位说明，**不伪造数值**，
  不随双资格分层提前宣称已生产；
- **degraded（降级）值可展示；按现行 M4 质量门控，degraded 不进入
  V**，本草案不预设任何"降级可参与评分"的新例外；若未来开放，必须由
  算法侧显式声明参与条件字段，前端不得自行计入；
- 候选最少有效域数 `min_valid_domains = 4` 为整数候选口径，不冻结；
  **聚合分母 = 有效集合权重和 Σwᵢ**，`|V|/|A|` 仅作覆盖信息展示；
  前端不得硬编码域数门槛；
- **数值精度**：统计与聚合保留计算精度（未舍入值），加权使用未舍入
  INMV，**禁止"先舍入后加权"**；小数位数控制仅发生在展示层；
- 正式评分许可未授予期间（当前 `formal_scoring_permitted` 恒 false）：
  `csi: null`、`level: null`，结果须携带原因说明（如
  `formal_scoring_pending_signoff`）；前端渲染 null 态与原因，
  不得用候选分值顶替正式 CSI，不得展示任何模拟等级。**M5（聚合）
  尚未实施，接口层不提供任何候选综合分值载荷**。

## 三、四态表达与时间新鲜度（必须分别可区分）

| 状态 | `status` | 含义 | 响应内容 |
|---|---|---|---|
| 正常 | `ok` | 本窗口评估完成（含降级/候选标注） | 完整结果 |
| 不可评估 | `not_evaluable` | 关键输入缺失/标定无效/质量不足 | 质量面板 + 可用人数与趋势 + 不可评估原因；**CSI 与 level 必须为 null**，无分值 |
| 暂无数据 | `no_data` | 该窗口尚无结果文件 | 空数据标记 + 最近可用窗口指针 |
| 系统故障 | `fault` | 结果文件损坏/解析失败/依赖服务异常 | 故障原因，**不伪造任何指标** |

- 前端应以四种视觉状态渲染，禁止把 not_evaluable 渲染为正常 0 分；
- `status` 只表达**数据与系统状态**，人群状态一律由 `level` 表达，
  两者分离、互不推断；
- **时间新鲜度三要素必须区分**：结果生成时间 `generated_at`、末次
  观测时间 `window_id.last_valid_ts`、服务连接状态（`/health` 与前端
  连接态，独立于前两者）。数据过期标注仅表达**结果生成滞后**：
  `generated_at` 距当前超过展示周期（建议前端可配，草案默认 2 个窗口
  周期）时标注"数据过期"，过期结果可按原样展示但不得视为当前状态；
  过期不改变 `status`；观测新鲜度不得仅依据 `generated_at` 判定；
- **新鲜度以实际观测为准**：对历史数据重新打包产生的新
  `generated_at` 不代表数据新鲜，观测新鲜度以 `last_valid_ts` 为准；
  回放模式不按 `generated_at` 裁剪；
- **no_data 不补零、不继承旧结果**：no_data 窗口人数/指标一律 null
  （禁止回填 0 或继承最近可用窗口数值）；最近可用窗口只能作为
  **明确标注的历史记录**展示，不得冒充当前状态；
- **HTTP 传输错误与结果状态分离**：请求失败（4xx/5xx、连接异常）
  与成功返回中 `status: "fault"` 是两层语义，分别处理（错误响应
  建议见 §五）；

## 四、结果 JSON 结构（M7 输出 = 本接口载荷）

### 示例 A：合成有效窗口（corridor 区域，域集合结构演示，candidate 标注，分值可手算）

```json
{
  "schema_version": "0.3",
  "contract_version": "1.2",
  "config_version": "csi-candidate-0.1",
  "rules_config_version": "csi-rules-v3.1",
  "window_config": {"window_frames": 300, "step_frames": 300, "min_samples": 200, "coverage_min": 0.8, "fps": 30.0, "window_s": 10.0, "note": "窗口配置快照：结果绑定时生效的窗口长度/步长/帧率与采样门槛"},
  "candidate": true,
  "data_origin": "synthetic",
  "run_mode": "replay",
  "purpose": "candidate",
  "formal_scoring_permitted": false,
  "status": "ok",
  "raw_gate_state": "partial",
  "final_qualification": "candidate_met",
  "zone_id": "east_corridor",
  "session_id": "sess_synth_001",
  "window_id": {"index": 12, "revision": 1, "frame_start": 3600, "frame_end": 3899, "start_ts": 120.0, "end_ts": 129.966667, "last_valid_frame": 3899, "last_valid_ts": 129.966667},
  "time_basis": "video_relative",
  "generated_at": 1764348800,
  "domain_sets": {"A": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"], "V": ["D1", "D3", "D4", "D6"], "V_score": ["D1", "D3", "D4", "D6"], "critical": ["D1", "D3", "D6"]},
  "coverage": {"valid_over_applicable": "4/7", "scoring_over_valid": "4/4", "min_valid_domains": 4},
  "csi": null,
  "csi_null_reason": "formal_scoring_pending_signoff",
  "level": null,
  "metrics": [
    {"dim": "D1", "name": "peak_density", "source": "dets", "raw": {"peak_per_m2": 1.85, "mean_per_m2": 1.42, "unit": "person/m2"}, "inmv": 91.666667, "inmv_display": 91.67, "direction": "forward", "state": "valid", "local_eligible": true, "scoring_eligible": true, "normalization": {"L": 0.2, "U": 2.0, "saturated": false, "basis": "candidate_P10_P90"}, "note": "D1 唯一主标量为 peak_per_m2；mean 仅附列展示不参与归一化"},
    {"dim": "D3", "name": "stagnation", "source": "tracks", "raw": {"N_stag": 7, "growth_per_s": 0.0132, "unit": "person|person/s"}, "components": [{"component": "N_stag", "raw": 7, "bounds": [0, 20], "component_score": 0.35, "scale": "0-1"}, {"component": "growth_per_s", "raw": 0.0132, "bounds": [0, 0.04], "component_score": 0.33, "scale": "0-1", "growth_basis": "ok"}], "inmv": 34.0, "direction": "forward", "state": "valid", "local_eligible": true, "scoring_eligible": true, "normalization": {"basis": "component_equal_weight", "note": "两成分域内等权合成域 0-100 分值；成分尺度 0-1 与域尺度 0-100 分开；缺一则 D3 整体 missing"}},
    {"dim": "D4", "name": "speed", "source": "tracks", "raw": {"person_median_mps": 1.05, "unit": "m/s"}, "deviation": {"phase_reference_mps": 1.2, "deviation_ratio": 0.125, "formula": "clip((mu-v)/mu,0,1), mu>0"}, "inmv": 12.5, "inmv_display": 12.5, "direction": "reverse", "state": "valid", "local_eligible": true, "scoring_eligible": true, "normalization": {"basis": "phase_reference_deviation", "note": "阶段参考偏离率尺度 0-100；与原始速度分列，不重复百分号"}},
    {"dim": "D6", "name": "reverse_ratio", "source": "tracks", "raw": {"reverse_ratio": 0.18}, "inmv": 18.0, "direction": "forward", "state": "valid", "local_eligible": true, "scoring_eligible": true, "normalization": {"L": 0.0, "U": 1.0, "basis": "candidate_unit_interval"}, "note": "D6 为逆向比例（无量纲）；corridor 适用且关键；M3 正向映射：逆向比例越高 INMV 越高"},
    {"dim": "D7", "name": "dwell_online_lower_bound", "source": "tracks", "raw": {"median_lower_bound_s": 8.4, "n_persons": 7, "unit": "s"}, "online_stats": {"available": true, "stats_version": "dwell_online_PR25", "entry_basis": "window_end_present"}, "adapter_wiring": {"state": "pending", "detail": "adapter_m3_wiring_pending_signoff"}, "inmv": null, "state": "missing", "local_eligible": true, "scoring_eligible": false, "missing_reason": {"layer": "engineering", "detail": "dwell_online_stats_ready_scoring_not_wired"}, "note": "在线原始统计已完成；adapter/M3 接线 pending 期间候选分值恒 null、不入 V_score；禁止用完整停留段中位数冒充"},
    {"dim": "D2", "name": "flow_ratio", "source": "tracks", "raw": null, "inmv": null, "state": "config_not_ready", "local_eligible": false, "scoring_eligible": false, "not_ready_reason": {"layer": "engineering", "detail": "D2_integration_pending"}, "note": "待决映射保留适用性（M2）：不移出 A，集成未就绪"},
    {"dim": "D5", "name": "resultant_R", "source": "tracks", "raw": null, "inmv": null, "state": "config_not_ready", "local_eligible": false, "scoring_eligible": false, "not_ready_reason": {"layer": "engineering", "detail": "D5_integration_pending"}, "note": "D5 为方向集中度 resultant_R（无量纲）；保留适用性，集成未就绪"}
  ],
  "diagnostics": [
    {"dim": "D8", "name": "trend", "state": "diagnostic_only", "raw": {"slope_per_min": 0.4, "unit": "person/min"}, "note": "D8 恒诊断域，不入 A/V/V_score，不参与任何聚合"}
  ],
  "human_review": {"evidence_checked": false, "recommended": false, "note": "无可靠异常证据：不得因候选分数自行产生人工核查提示"},
  "quality": {"usable": true, "valid_frame_coverage": 0.97, "det_coverage": "N/A", "track_obs_to_det_ratio": 0.802, "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall", "calibration": {"valid": true, "source": "synthetic", "version": "syn-calib-0.1", "reason": null}},
  "device_fault": null
}
```

手算复核（候选单域分值，未舍入存储）：D1 = (1.85−0.2)/(2.0−0.2)×100
= 91.666667；D3 = ((7/20)+(0.0132/0.04))/2×100 = (0.35+0.33)/2×100 =
34.0；D4 = (1.2−1.05)/1.2×100 = 12.5；D6 = 0.18/1.0×100 = 18.0。
窗口边界遵循 `frame_start = index × step_frames`、`timestamp_s =
frame_index / fps`（300 帧/窗、步长 300、30 fps，index 12 → 帧
3600–3899）；时间戳保留 frame/fps 计算精度（end_ts = 3899/30 =
129.966667，展示层才舍入为 129.97）；D3 非首窗 `growth_basis: "ok"`
（增长分母为相邻可评估统计时点的实际时间差，源码
zone_metrics_dynamic 口径；first_window/prev_unusable/degenerate_dt
仅在对应情形出现）；D7 在线下界 8.4 s 不超过截至窗口末的实际观测
时长（129.966667 s）。
V_score = [D1, D3, D4, D6]，|V_score| = 4 达到候选门槛（min_valid_domains=4，
候选口径）；`csi: null` 为当前工程真实状态（M5 未实施、M4 输出恒 null），
**本接口不提供候选综合分值载荷**；D2/D5 保留适用性（A 含 D2/D5）但
配置未就绪；D7 统计可用、评分未接线；D8 仅诊断。

### 示例 B：标定无效窗口（not_evaluable，CSI 与 level 为 null）

```json
{
  "schema_version": "0.3",
  "contract_version": "1.2",
  "config_version": "csi-candidate-0.1",
  "rules_config_version": "csi-rules-v3.1",
  "window_config": {"window_frames": 300, "step_frames": 300, "min_samples": 200, "coverage_min": 0.8, "fps": 30.0, "window_s": 10.0, "note": "窗口配置快照：结果绑定时生效的窗口长度/步长/帧率与采样门槛"},
  "candidate": true,
  "data_origin": "synthetic",
  "run_mode": "replay",
  "purpose": "debug",
  "formal_scoring_permitted": false,
  "status": "not_evaluable",
  "zone_id": "east_corridor",
  "session_id": "sess_synth_001",
  "window_id": {"index": 13, "revision": 1, "frame_start": 3900, "frame_end": 4199, "start_ts": 130.0, "end_ts": 139.966667, "last_valid_frame": 4199, "last_valid_ts": 139.966667},
  "time_basis": "video_relative",
  "generated_at": 1764348810,
  "not_evaluable_reason": {"layer": "quality", "detail": "calibration_invalid: no_calibration"},
  "raw_gate_state": "unavailable",
  "final_qualification": "not_evaluable",
  "domain_sets": {"A": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"], "V": [], "V_score": [], "critical": ["D1", "D3", "D6"]},
  "sets_note": "标定无效窗口 V 为空（原始质量门控不输出有效集合），V_score 不适用；A/Critical 为区域静态配置，缺失原因见 not_evaluable_reason",
  "csi": null,
  "level": null,
  "metrics": [
    {"dim": "D1", "name": "peak_density", "source": "dets", "raw": {"peak_per_m2": null, "mean_per_m2": null, "unit": "person/m2"}, "inmv": null, "direction": "forward", "state": "missing", "local_eligible": false, "scoring_eligible": false, "missing_reason": {"layer": "quality", "detail": "calibration_invalid: no_calibration"}},
    {"dim": "D4", "name": "speed", "source": "tracks", "raw": {"person_median_mps": null, "unit": "m/s"}, "inmv": null, "direction": "reverse", "state": "missing", "local_eligible": false, "scoring_eligible": false, "missing_reason": {"layer": "quality", "detail": "calibration_invalid: absolute_speed_unavailable"}}
  ],
  "quality": {"usable": false, "valid_frame_coverage": 0.95, "det_coverage": "N/A", "track_obs_to_det_ratio": 0.79, "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall", "calibration": {"valid": false, "source": null, "version": null, "reason": "no_calibration"}},
  "trend": {"slope_per_min": 0.3, "unit": "person/min", "coverage": 0.95, "coverage_gated": true},
  "device_fault": null
}
```

要点：标定无效时**不得出现**有效物理密度（D1 的 raw/inmv 为 null、
state=missing），**禁止以像素速度或估计值冒充**绝对速度；可靠人数与
趋势仍按质量面板如实给出；`level: null`（人群状态不可评估）与
`status: "not_evaluable"`（数据/系统状态）分离。

### 示例 C：降级值展示窗口（degraded 可展示但不进入 V；候选资格不足，not_evaluable）

```json
{
  "schema_version": "0.3",
  "contract_version": "1.2",
  "config_version": "csi-candidate-0.1",
  "rules_config_version": "csi-rules-v3.1",
  "window_config": {"window_frames": 300, "step_frames": 300, "min_samples": 200, "coverage_min": 0.8, "fps": 30.0, "window_s": 10.0, "note": "窗口配置快照：结果绑定时生效的窗口长度/步长/帧率与采样门槛"},
  "candidate": true,
  "data_origin": "synthetic",
  "run_mode": "replay",
  "purpose": "candidate",
  "formal_scoring_permitted": false,
  "status": "not_evaluable",
  "not_evaluable_reason": {"layer": "eligibility", "detail": "candidate_min_valid_domains_not_met: |V_score|=3 < min_valid_domains=4; critical D1 degraded (local_eligible only)"},
  "raw_gate_state": "unavailable",
  "final_qualification": "candidate_not_met",
  "zone_id": "east_corridor",
  "session_id": "sess_synth_001",
  "window_id": {"index": 14, "revision": 1, "frame_start": 4200, "frame_end": 4499, "start_ts": 140.0, "end_ts": 149.966667, "last_valid_frame": 4499, "last_valid_ts": 149.966667},
  "time_basis": "video_relative",
  "generated_at": 1764348825,
  "domain_sets": {"A": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"], "V": ["D3", "D4", "D6"], "V_score": ["D3", "D4", "D6"], "critical": ["D1", "D3", "D6"]},
  "sets_note": "D1 降级值可展示但不进入 V/V_score（现行 M4 门控）；V/V_score 为真实有效集合（非空集合占位）",
  "coverage": {"valid_over_applicable": "3/7", "scoring_over_valid": "3/3", "min_valid_domains": 4},
  "csi": null,
  "csi_null_reason": "formal_scoring_pending_signoff",
  "level": null,
  "metrics": [
    {"dim": "D1", "name": "peak_density", "source": "dets", "raw": {"peak_per_m2": 1.85, "mean_per_m2": 1.42, "unit": "person/m2", "peak_basis": "reliable_lower_bound"}, "inmv": null, "direction": "forward", "state": "degraded", "local_eligible": true, "scoring_eligible": false, "degraded_reason": {"layer": "quality", "detail": "partial_exclusion：raw peak_per_m2 本身按可靠下界口径给出（部分排除后的保守值 1.85 person/m2）；降级展示、不入评分；无 GT 时 det_coverage 保持 N/A，不以覆盖率数值充当降级依据"}, "note": "降级值按可靠下界口径展示并注明原因；按现行 M4 不进入 V，不自动获得有效评分资格"},
    {"dim": "D3", "name": "stagnation", "source": "tracks", "raw": {"N_stag": 7, "growth_per_s": 0.0132, "unit": "person|person/s"}, "inmv": 34.0, "direction": "forward", "state": "valid", "local_eligible": true, "scoring_eligible": true},
    {"dim": "D4", "name": "speed", "source": "tracks", "raw": {"person_median_mps": 1.05, "unit": "m/s"}, "deviation": {"phase_reference_mps": 1.2, "deviation_ratio": 0.125, "formula": "clip((mu-v)/mu,0,1), mu>0"}, "inmv": 12.5, "inmv_display": 12.5, "direction": "reverse", "state": "valid", "local_eligible": true, "scoring_eligible": true},
    {"dim": "D6", "name": "reverse_ratio", "source": "tracks", "raw": {"reverse_ratio": 0.18}, "inmv": 18.0, "direction": "forward", "state": "valid", "local_eligible": true, "scoring_eligible": true},
    {"dim": "D7", "name": "dwell_online_lower_bound", "source": "tracks", "raw": {"median_lower_bound_s": 6.8, "n_persons": 7, "unit": "s"}, "online_stats": {"available": true, "stats_version": "dwell_online_PR25", "entry_basis": "window_end_present"}, "adapter_wiring": {"state": "pending", "detail": "adapter_m3_wiring_pending_signoff"}, "inmv": null, "state": "missing", "local_eligible": true, "scoring_eligible": false, "missing_reason": {"layer": "engineering", "detail": "dwell_online_stats_ready_scoring_not_wired"}}
  ],
  "human_review": {"evidence_checked": false, "recommended": false, "note": "无可靠异常证据：不得因候选分数或降级状态自行产生人工核查提示"},
  "quality": {"usable": true, "valid_frame_coverage": 0.88, "det_coverage": "N/A", "track_obs_to_det_ratio": 0.79, "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall", "calibration": {"valid": true, "source": "synthetic", "version": "syn-calib-0.1", "reason": "partial_exclusion_degraded"}, "degraded_dims": ["D1"]},
  "device_fault": null
}
```

要点：关键域 D1 降级且 |V_score| = 3 < min_valid_domains=4，候选
评分资格不足，`status: "not_evaluable"`、`final_qualification:
"candidate_not_met"`（数据本身可用：`quality.usable: true`、窗口级
`raw_gate_state: "unavailable"`），独立可靠原始指标（D1 降级 raw 按
可靠下界口径）与候选单域分值（D3/D4/D6 INMV）**仍可展示**；D1
降级依据 partial_exclusion 口径（无 GT 时 `det_coverage: "N/A"`，
不使用未经 GT 支撑的覆盖率数值）；域级双资格字段在 A/B/C 中位置
统一为平铺 `local_eligible` / `scoring_eligible`，degraded 域为
`true / false` 且**不出现在 V/V_score**；窗口级 `raw_gate_state` /
`final_qualification` 为独立顶层字段，不替代域级双资格；人工核查
提示仍独立于 level，降级状态不得自行触发提示；`n_excluded_pairs`
等排除留痕计数未生产，本示例不携带、
不伪造。

### 字段约定

- 空值语义：`null` 一律表示"不可评估/不适用/未确认"三者之一，必须在
  相邻字段给出原因（`missing_reason` / `not_applicable_reason` /
  `not_ready_reason` / `not_evaluable_reason` /
  `quality.calibration.reason` / `device_fault` / `csi_null_reason`）；
  **禁止用 0 或 -1 表达缺失**；
- `dim` 采用 **D1–D8 域编号 + 语义名**；`raw` 字段名与 adapter/M7
  输出一致（`peak_per_m2`、`N_stag`、`growth_per_s`、
  `person_median_mps`、`resultant_R`（D5，无量纲）、`reverse_ratio`
  （D6，无量纲）、`median_lower_bound_s` 等），避免前端再做一次映射；
- `metrics[].state` 取值统一（2026-12-18 会签确认措辞，原第 14 项）：
  `valid` / `degraded` / `missing` /
  `not_applicable`（真实结构不适用）/ `config_not_ready`（配置未就绪，
  保留适用性；**统一废弃 `pending_config` 旧措辞**）/
  `diagnostic_only`（D8）；非适用/诊断域从 missing 集合单列，不伪装
  缺失；
- **域级双资格字段（A/B/C 示例统一平铺位置）**：`local_eligible`
  （本窗口局部可计算/可展示）与 `scoring_eligible`（严格进入评分
  流程）双布尔；degraded 域 `local_eligible: true` 时原始值仍可
  展示，但 `scoring_eligible` 不得自动为 true；窗口级另有独立字段
  `raw_gate_state`（实际 M4 词表：`fault` / `unavailable` / `partial` /
  `computable`）与 `final_qualification`（归一化后窗口级最终资格：
  `candidate_met` / `candidate_not_met` / `not_evaluable`；属候选
  Web 载荷设计，真实 M7 映射待实施验收），与
  域级双资格并存、不互相替代；`n_excluded_pairs` 等未生产字段保持
  PENDING 占位，不伪造数值；
- **时间合同（2026-12-18 会签确认）**：`generated_at`（Unix 秒，结果
  生成时刻，服务端时钟）；`window_id.last_valid_ts`（实际末次有效观测，
  视频相对时间）；`time_basis`（时间基声明）；服务连接状态（`/health`
  与前端连接态）——四者分别表达，禁止互相推断。**固定帧率离线契约**
  中视频时间为相对秒（`timestamp_s = frame_index / fps`，帧号/帧率
  同源时钟）；**禁止直接用 Unix 时间减去视频相对时间计算观测陈旧**
  ；真实实时模式须有可信时间转换锚点及同源时钟依据，无法转换时
  观测陈旧程度明确为**未知**；窗口时间轴直接使用 `start_ts/end_ts`
  渲染，不重采样；
- **数值精度**：`raw` 与 INMV 保留计算精度；`inmv_display` 等展示
  字段才做舍入（展示层职责）；聚合用未舍入值加权后再舍入展示；
- `status` 仅表示**计算或数据状态正常与否**，不表示人群状态；人群
  状态一律由 `level` 表达；不凭 `status: "ok"` 推导评分资格——
  区域窗口质量计数与域资格分层独立；
- `window_id` 含窗口边界、末次有效观测（last_valid_frame/
  last_valid_ts）、窗口序号与**单调递增 `revision`**（同窗口修订
  判定依据，见 §五 5.3）；`generated_at` 为结果生成时刻（Unix）；
- 结果顶层携带 `rules_config_version` 与 `window_config` 快照
  （绑定时生效的配置版本与窗口长度/步长/帧率/采样门槛，第 12 项
  已确认）；查询作用域绑定 session / zone / scope（见 §五 5.1）；
  **示例中的 `min_samples=200`、`coverage_min=0.8` 等为合成示例配置，
  不冻结默认参数**；时间戳保留 frame/fps 计算精度，示例中六位小数
  仅为文档示意，不冻结默认参数或改变计算精度；
- `quality.det_coverage`：无人工 GT 时为字符串 `"N/A"`（口径不可用
  而非数据缺失）；质量面板扩充字段已确认采用双资格分层（原第 13
  项），排除留痕计数 `n_excluded_pairs` 等**未生产字段保持 PENDING**；
- `device_fault`：设备/解码故障对象 `{"component": ..., "detail": ...}`
  或 null；存在故障的窗口 status 不得为 ok；fault/no_data 窗口不得
  输出伪造指标或末次观测时间；
- `human_review.recommended` **独立于 `level`**：仅在有可靠异常证据
  （`evidence_checked: true` 且证据摘要成立）时置 true；前端/后端均
  不得因候选分数自行产生人工核查提示；
- `config_version` + `candidate: true`：任何阈值/参考界均为候选，
  接口层如实透传，不替后端隐藏候选性质。

## 五、查询、分页、刷新与错误合同（v0.3 双方确认）

### 5.1 端点与作用域（第 15、18 项已确认）

| 端点 | 说明 |
|---|---|
| `GET /sessions` | 会话发现（session_id、标签、**可选 scope**、时间基与起止；**不暴露内部数据目录实际路径**），供前端在无任何本地状态时发现可查询会话 |
| `GET /zones?session_id=&scope=` | 区域列表（按 session/scope 发现；zone_id、类型、瓶颈属性、坐标系声明） |
| `GET /result/latest?zone_id=&session_id=&scope=&snapshot=` | 最新窗口结果（含三元组；无则 no_data） |
| `GET /result/window?zone_id=&session_id=&index=&scope=&snapshot=` | 指定窗口结果（按 window_id.index 精确定位） |
| `GET /series?zone_id=&session_id=&metric=csi&from=&to=&offset=&limit=&scope=&snapshot=` | 历史序列（csi/level/单指标 INMV），排序与分页见 5.2 |
| `GET /quality/latest?zone_id=&session_id=&scope=&snapshot=` | 最新质量面板（覆盖率、标定状态、比值语义、not_evaluable 原因） |
| `GET /health` | 服务与数据目录健康；异常时 fault 结构 |

- 端点风格确认为**查询参数风格**（不引入 RESTful 路径参数改造）；
- 所有结果端点**均以 session_id + zone_id 定位**（session_id 必填，
  禁止只按时间模糊匹配跨会话取数）；
- **配置身份五元组**：查询作用域与 `revision` 作用域均须同时区分
  **session_id、zone_id、`config_version`（参考/阈值配置）、
  `rules_config_version`（规则配置版本）与窗口配置身份**
  （`window_config` 快照内容，如窗口长度/步长/帧率）；同 zone 在
  不同配置身份下的结果视为不同数据域。`scope` 统一为**不透明
  ID**，由服务端生成并映射上述三项配置身份（config_version、
  rules_config_version、window_config 内容身份）；session_id 与
  zone_id **单独传递**，与 scope 共同构成完整五元组绑定；
- **snapshot token 传递方式**：服务端在分页响应中返回不透明
  `snapshot` token，前端后续分页请求原样回传；token 与查询条件及
  配置身份绑定，不匹配不得复用（见 5.2）；
- 各端点响应**回显完整查询身份**（session_id / zone_id / scope 各
  项 / window_config 快照或哈希 / snapshot token），前端逐请求比对
  身份，不一致即按第 5.4 节保守拒绝（沿用 PR #27 验收的数据身份
  校验纪律）；
- 多区域全局视图**不新增聚合端点**：由前端对每个区域独立请求
  `/result/latest`（第 18 项已确认）。

### 5.2 排序与分页（第 15 项已确认）

- `/series` 统一按 `window_id.index` **降序**返回（新窗口在前），
  使用 `offset` / `limit` 分页；
- **W2 必须实现固定查询快照或等效的冻结结果视图，为强制交付要求**
  （不允许仅以 index 上界的弱一致分页作为过渡交付）：
  1. 仅固定最大 index 上界**不足以**防止旧窗口修订改变分页视图
     （低 index 窗口的 revision 更新会改变该页内容）；因此每轮
     分页查询须在**冻结快照**上进行，分页期间新窗口插入或旧窗口
     修订**不得改变已定页的组成**；
  2. 快照一致性采用**不透明 snapshot token**：**首次 `/series` 请求
     不传 snapshot**，服务端在响应中返回；后续分页请求**原样回传**
     （token 的生成与校验为 W2 服务端职责）；**分页 offset/limit
     不属于快照筛选身份**，仅定位快照内的页位置；
  3. snapshot token 与其**查询条件及配置身份五元组绑定**
     （session / zone / scope 三项配置身份）；token 与当前查询
     条件或配置身份不匹配时不得复用；
  4. **非分页端点**（`/result/latest`、`/result/window`、
     `/quality/latest`）snapshot **可选**：若前端提供，服务端须
     核验 token 对该查询的适用范围，不适用即按 5.4 错误处理；
- 快照失效（token 过期或配置身份变更）时服务端返回错误（见 5.4），
  前端重查首屏，不得在原快照上续翻。

### 5.3 窗口修订与刷新（第 16 项已确认）

- **禁止单独使用 `generated_at` 判定增量**。增量判定规则：
  1. 新窗口：按 `window_id.index`（大于本地最大已知 index）；
  2. 同窗口修订：服务端为该窗口维护**单调递增的 `revision`**
     （入 `window_id`，见 §四示例）；高 revision 覆盖旧结果，
     同 revision 幂等，**迟到的低 revision 不得覆盖高 revision**；
     **同 revision 不同内容视为冲突**，按 5.4 服务异常处理，
     不得静默取舍；
  3. `revision` 与**配置身份五元组**绑定，任一配置身份变更后旧
     revision 序列不再适用；
- **时间语义**：`generated_at` 为 Unix 秒（绝对时钟）的结果生成
  时刻；**生成滞后 = 当前绝对时间 − `generated_at`**（判断端与
  服务端使用同一绝对时钟基准），**禁止直接用 `generated_at` 减去
  视频相对观测时间**（两者时间基不同，见 §四时间合同）；
  `generated_at` 不参与增量判定；
- replay 模式默认**手动刷新**；live 模式可选 5 s 轮询（建议值，
  不冻结）。

### 5.4 错误合同（HTTP 层与结果层分离）

| 情形 | HTTP 行为 |
|---|---|
| 参数非法（缺 session_id、index 非整数、配置身份参数缺失或不合法等） | 400 |
| 资源不存在（未知 zone / 未知 index / 未知 session） | 404 |
| 快照失效（token 过期、上界被压缩或配置身份变更） | 409（建议值，410 亦可，实现前再定） |
| 服务异常（数据目录不可读、同 revision 不同内容冲突、内部错误） | 5xx，包 `{"status": "fault", "detail": ..., "at": ...}` |

- **HTTP 传输/服务错误与结果内 `status:"fault"` 严格分离**（第 19 项
  相关已确认）：前者是请求未得到有效响应，后者是请求成功但该区
  域该窗口的结果本身为故障态；
- `not_evaluable` 窗口**仍可查询**人数、趋势与质量面板（第 19 项
  已确认）；
- 前端收到响应后逐项核验返回身份（session_id / zone_id / 配置
  版本与请求一致）；批次或逐请求身份不一致、响应数量与请求不符
  时，保守拒绝该批次（沿用 PR #27 验收纪律）。

### 5.5 回放 vs 实时与两类时间判断

- 回放模式展示全部历史窗口，不按 `generated_at` 裁剪；
- 实时模式才应用**结果生成滞后**判定（当前绝对时间 − `generated_at`，
  同一绝对时钟基准，见 5.3）；
- **观测陈旧**以 `window_id.last_valid_ts` 为准，与生成滞后相互
  独立判断，不互相推断；服务连接状态由 `/health` 与前端连接态
  表达，与上述时间判断分离。

## 六、前端展示要求

1. **四态视觉分离**：ok / not_evaluable / no_data / fault 四种视觉
   状态；not_evaluable 禁止渲染为正常 0 分或绿色；
2. **数据身份三维度分别标注**（数据来源/运行方式/算法用途及许可），
   禁止单一 badge 混写；
3. **结果生成滞后标注**：`generated_at` 超期即标注"数据过期（生成滞后）"，
   过期内容降灰并保留原始值与生成时刻；观测陈旧以 `last_valid_ts`
   为准，与生成滞后独立表达；服务连接状态另行表达，三者不互相推断；
4. **质量面板**：not_evaluable 与 ok 窗口均可展开质量面板（有效帧
   覆盖率、标定状态与原因、轨迹观测/检出数量比及其
   `observation_ratio_not_recall` 语义提示、降级原因）；数量比**不得**
   在前端以"真实人数低估率/召回率"等字样呈现；
5. **人工核查提示**：独立于 `level`，仅当 `human_review.evidence_checked
   : true` 且有可靠证据时给出显著入口提示（仅提示，不替代人工流程）；
   候选分数不得自行触发提示；
6. **集合与覆盖信息**：区分 A / V / V_score / Critical；`|V|/|A|`
   仅作覆盖信息；A 与 Critical 按 M2 判定，待决/未就绪域保留适用性；
   前端不硬编码 `min_valid_domains` 门槛；
7. **degraded**：降级值可展示并注明降级原因；按现行 M4 不进入 V，
   不自动获得有效评分资格，不预设评分例外；
8. **no_data 不补零**：无数据窗口的指标、人数与域集合一律展示
   no_data 占位，禁止补 0、禁止继承最近可用窗口的指标或资格；
   最近可用窗口仅可作"历史参考"标注展示；
9. **数据身份校验**：前端逐请求比对返回的 session_id / zone_id /
   配置版本；发现错误会话、重复区域冲突或身份不符时，汇总 KPI
   保守置空、异常记录隔离并给出身份异常说明（沿用 PR #27 验收
   纪律）。

## 七、会签结果（2026-12-18 双方确认）

会签依据：PR #28 评论 7833427698（thisisCarys，2026-12-18），黄正式
接受原第七节第 11–19 项全部会签意见。本版文档已按确认结果完成
修订。

**已定结论（第 1–10 项，此前已确认，维持有效）**
1. D8 趋势移出评分表达（diagnostic_only，会签方案 C）；
2. D1 主标量 `peak_per_m2`，`mean_per_m2` 仅附列；
3. 候选单域 INMV 按 D1–D7 域集合表达；聚合分母 Σwᵢ、
   min_valid_domains=4 候选口径（M5 实施前不提供综合分值载荷）；
4. D7 在线下界口径（`median_lower_bound_s`），"统计可用、评分未接线"
   两态表达；禁止用完整停留段中位数冒充；
5. 三维度独立表达替代单字段 mode；
6. D4 阶段参考偏离率 `clip((μ−v)/μ,0,1)×100`；
7. 数值精度：未舍入加权、展示层舍入；
8. 人工核查独立于 level；
9. D5 = resultant_R（方向集中度）、D6 = reverse_ratio（逆向比例），
   均无量纲；D6 仅 corridor 适用且关键；
10. degraded 按现行 M4 不进入 V，不预设评分例外。

**本轮会签确认（第 11–19 项）**
11. **三维度字段名已确认**：`data_origin` / `run_mode` / `purpose`
    三字段独立表达，另加 `formal_scoring_permitted`（当前恒 false）；
    语义维度独立，获授权真实数据 replay 候选算法不自动具有正式
    评分许可（§一）；
12. **已确认**：`rules_config_version` 与 `window_config` 快照入结果
    schema 顶层（§一、§四）；
13. **已确认**：质量面板采用域级双资格分层（`local_eligible` /
    `scoring_eligible`；窗口级另有独立 `raw_gate_state` /
    `final_qualification`），区分原始门控与最终评分资格、历史未知
    资格与真实空集合；`n_excluded_pairs` 等未生产字段保持 PENDING，
    不伪造（§二）；
14. **已确认**：state 措辞统一为 `config_not_ready`，废弃
    `pending_config`（§四）；
15. **已确认**：端点查询参数风格；查询作用域绑定 session / zone /
    配置版本；`window_id.index` 降序 + offset/limit 分页；每轮固定
    查询快照（本轮快照或显式查询上界）（§五 5.1/5.2）；
16. **已确认**：禁止单独用 `generated_at` 判增量；新窗口按 index，
    同窗口修订须加 `revision` 或内容指纹，`generated_at` 仅表达
    生成滞后；replay 手动刷新（§五 5.3）；
17. **已确认**：时间轴前端按 `start_ts`/`end_ts` 直渲，不重采样
    （§四时间合同）；
18. **已确认**：多区域全局视图由前端每区域独立请求 `/result/latest`，
    不新增聚合端点（§五 5.1）；
19. **已确认**：`not_evaluable` 窗口可展开质量面板，并可查询可用
    人数与趋势（§五 5.4）；HTTP 请求错误与结果 `status:"fault"`
    分离。

**仍 PENDING（不得宣称已解决）**
- M7 尚未实现，真实输出 schema 未冻结；本文档为双方确认的候选
  契约，以 M7 实施验收时的实际输出为准做最终对齐；
- `n_excluded_pairs` 等排除留痕计数字段未生产（保持 PENDING）；
- snapshot token 分页机制为候选设计，服务端尚未实现；
- live 模式下视频相对时间 → 墙上时钟的转换锚点待 W3 接入时
  与采集侧确认；
- `formal_scoring_permitted` 在正式评分资格获批前恒为 false。

## 八、v0.2 归档说明

以下 v0.2 表述自本版起**废止**，仅作历史留痕，不得再作为实现依据：

- `CSI=63.22` 三域等权聚合示例（density/dwell/trend）——dwell 为
  完整段中位数口径、trend（D8）参与评分，均违反会签方案 C 与 D7
  口径；
- `mode` 单字段词表（`debug`/`formal`）——由三维度独立表达替代，
  原 `authorized` 数据即 `formal` 模式的混淆表述作废；
- `level.candidate_state: "caution"` 候选等级示例——level 恒 null
  期间不得展示任何等级；如需演示须为完全隔离的 UI 合成 fixture，
  不得冒充算法输出；
- "INMV 先四舍五入 2 位、CSI 用已舍入值加权"——违反数值精度条款，
  改为未舍入加权、展示层舍入；
- `speed` 维度旧版绝对界反向归一化——由阶段参考偏离率替代；
- 候选综合聚合数值演示载荷——M5 未实施，接口不提供综合分值；
- 无可靠异常证据的人工核查提示示例——违反人工核查独立条款。

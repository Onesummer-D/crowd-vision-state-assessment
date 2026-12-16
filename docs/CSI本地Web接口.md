# CSI 本地 Web 接口约定（草案 v0.3 draft，2026-12-16 修订）

状态：**草案 v0.3（draft，未冻结），数据语义待黄签认**（Web 责任人：邓；算法与数据契约：黄）。
本版在 2026-12-15 v0.3 draft 基础上按 PR #26 限定收尾复审（收尾 D）纠正
残余合同错误：全部 JSON 示例通过标准解析；删除候选综合聚合数值演示
（M5 未实施，且有效域数不得低于候选门槛 4）；D4/D5/D6/D7 及集合资格
按现行已验收工程纠正；degraded 按现行 M4 不进入 V；删除无可靠证据的
人工核查提示示例。修订依据：`docs/CSI指标公式对照.md`（会签 v4）、
`docs/RQ2第三批CSI工程拆分.md`（v2）、PR #22/#24/#25 已合并工程
（csi_rules v3.1 / csi_applicability / csi_quality_gate / csi_inmv /
csi_dwell_online / csi_window_adapter）、`code/scripts/csi_applicability.py`
（M2）、`code/scripts/csi_inmv.py`（M3）。差异明细见
`code/web/docs/03-接口v0.2差异审查与v0.3待确认清单.md`；**具体字段名、
端点、分页、错误合同及 M7 绑定合同留待双方确认，确认前不实现正式业务
端点**。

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
  （窗口序号 + 起止帧/时刻）；历史查询与最新结果查询均以三元组定位；
- 版本：`schema_version: "0.3"`（`contract_version` 保持 `"1.2"`，轨迹
  契约未变）、`config_version`（参考界/阈值配置版本，候选期必填并标注
  `candidate: true`）；`rules_config_version`（工程 v3.1）与
  `formal_scoring_permitted` 由 M2 透传，是否入结果 schema 顶层**待黄
  确认**；
- **数据身份三维度独立表达**（替代 v0.2 单字段 `mode`；字段名待黄
  确认，维度划分与独立语义已锁定）：
  | 维度 | 候选取值 | 语义 |
  |---|---|---|
  | 数据来源 `data_origin` | `synthetic` / `authorized` | 数据是合成还是获授权真实数据 |
  | 运行方式 `run_mode` | `replay` / `live` | 离线回放还是实时轮询 |
  | 算法用途及许可 | `debug` / `candidate` / `formal_scoring_permitted`（布尔，当前恒 false） | 用途性质与是否具备正式评分许可 |

  三个维度语义必须独立：例如**获授权真实视频可用于离线候选算法回放**
  （authorized + replay + candidate），并不意味着它具有正式评分许可。
  前端按三维度分别渲染标注，禁止用单一 badge 混写；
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
- 候选评分域 D1–D7 共 7 域；D7 在线原始统计已完成（PR #25），adapter
  与 M3 归一化接线仍 pending——字段须能表达"统计可用、评分未接线"
  两态，接线验收前 D7 候选分值恒 null、不进入 V_score；
- **degraded（降级）值可展示；按现行 M4 质量门控，degraded 不进入
  V**，本草案不预设任何"降级可参与评分"的新例外；若未来开放，必须由
  算法侧显式声明参与条件，前端不得自行计入；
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
  回放模式不按 `generated_at` 裁剪。

## 四、结果 JSON 结构（M7 输出 = 本接口载荷）

### 示例 A：合成有效窗口（corridor 区域，域集合结构演示，candidate 标注，分值可手算）

```json
{
  "schema_version": "0.3",
  "contract_version": "1.2",
  "config_version": "csi-candidate-0.1",
  "candidate": true,
  "data_origin": "synthetic",
  "run_mode": "replay",
  "purpose": "candidate",
  "formal_scoring_permitted": false,
  "status": "ok",
  "zone_id": "east_corridor",
  "session_id": "sess_synth_001",
  "window_id": {"index": 12, "frame_start": 120, "frame_end": 419, "start_ts": 4.0, "end_ts": 13.97, "last_valid_frame": 419, "last_valid_ts": 13.97},
  "time_basis": "video_relative",
  "generated_at": 1764348800,
  "domain_sets": {"A": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"], "V": ["D1", "D3", "D4", "D6"], "V_score": ["D1", "D3", "D4", "D6"], "critical": ["D1", "D3", "D6"]},
  "coverage": {"valid_over_applicable": "4/7", "scoring_over_valid": "4/4", "min_valid_domains": 4},
  "csi": null,
  "csi_null_reason": "formal_scoring_pending_signoff",
  "level": null,
  "metrics": [
    {"dim": "D1", "name": "peak_density", "source": "dets", "raw": {"peak_per_m2": 1.85, "mean_per_m2": 1.42, "unit": "person/m2"}, "inmv": 91.666667, "inmv_display": 91.67, "direction": "forward", "state": "valid", "normalization": {"L": 0.2, "U": 2.0, "saturated": false, "basis": "candidate_P10_P90"}, "note": "D1 唯一主标量为 peak_per_m2；mean 仅附列展示不参与归一化"},
    {"dim": "D3", "name": "stagnation", "source": "tracks", "raw": {"N_stag": 7, "growth_per_s": 0.0132, "unit": "person|person/s"}, "components": [{"component": "N_stag", "raw": 7, "bounds": [0, 20], "component_score": 0.35, "scale": "0-1"}, {"component": "growth_per_s", "raw": 0.0132, "bounds": [0, 0.04], "component_score": 0.33, "scale": "0-1", "growth_basis": "first_window"}], "inmv": 34.0, "direction": "forward", "state": "valid", "normalization": {"basis": "component_equal_weight", "note": "两成分域内等权合成域 0-100 分值；成分尺度 0-1 与域尺度 0-100 分开；缺一则 D3 整体 missing"}},
    {"dim": "D4", "name": "speed", "source": "tracks", "raw": {"person_median_mps": 1.05, "unit": "m/s"}, "deviation": {"phase_reference_mps": 1.2, "deviation_ratio": 0.125, "formula": "clip((mu-v)/mu,0,1), mu>0"}, "inmv": 12.5, "inmv_display": 12.5, "direction": "reverse", "state": "valid", "normalization": {"basis": "phase_reference_deviation", "note": "阶段参考偏离率尺度 0-100；与原始速度分列，不重复百分号"}},
    {"dim": "D6", "name": "reverse_ratio", "source": "tracks", "raw": {"reverse_ratio": 0.18}, "inmv": 18.0, "direction": "forward", "state": "valid", "normalization": {"L": 0.0, "U": 1.0, "basis": "candidate_unit_interval"}, "note": "D6 为逆向比例（无量纲）；corridor 适用且关键；M3 正向映射：逆向比例越高 INMV 越高"},
    {"dim": "D7", "name": "dwell_online_lower_bound", "source": "tracks", "raw": {"median_lower_bound_s": 42.5, "n_persons": 7, "unit": "s"}, "online_stats": {"available": true, "stats_version": "dwell_online_PR25", "entry_basis": "window_end_present"}, "adapter_wiring": {"state": "pending", "detail": "adapter_m3_wiring_pending_signoff"}, "inmv": null, "state": "missing", "missing_reason": {"layer": "engineering", "detail": "dwell_online_stats_ready_scoring_not_wired"}, "note": "在线原始统计已完成；adapter/M3 接线 pending 期间候选分值恒 null、不入 V_score；禁止用完整停留段中位数冒充"},
    {"dim": "D2", "name": "flow_ratio", "source": "tracks", "raw": null, "inmv": null, "state": "config_not_ready", "not_ready_reason": {"layer": "engineering", "detail": "D2_integration_pending"}, "note": "待决映射保留适用性（M2）：不移出 A，集成未就绪"},
    {"dim": "D5", "name": "resultant_R", "source": "tracks", "raw": null, "inmv": null, "state": "config_not_ready", "not_ready_reason": {"layer": "engineering", "detail": "D5_integration_pending"}, "note": "D5 为方向集中度 resultant_R（无量纲）；保留适用性，集成未就绪"}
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
  "candidate": true,
  "data_origin": "synthetic",
  "run_mode": "replay",
  "purpose": "debug",
  "formal_scoring_permitted": false,
  "status": "not_evaluable",
  "zone_id": "east_corridor",
  "session_id": "sess_synth_001",
  "window_id": {"index": 13, "frame_start": 420, "frame_end": 719, "start_ts": 14.0, "end_ts": 23.96, "last_valid_frame": 719, "last_valid_ts": 23.96},
  "time_basis": "video_relative",
  "generated_at": 1764348810,
  "not_evaluable_reason": {"layer": "quality", "detail": "calibration_invalid: no_calibration"},
  "domain_sets": {"A": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"], "V": [], "V_score": [], "critical": ["D1", "D3", "D6"]},
  "sets_note": "标定无效窗口 V 为空（原始质量门控不输出有效集合），V_score 不适用；A/Critical 为区域静态配置，缺失原因见 not_evaluable_reason",
  "csi": null,
  "level": null,
  "metrics": [
    {"dim": "D1", "name": "peak_density", "source": "dets", "raw": {"peak_per_m2": null, "mean_per_m2": null, "unit": "person/m2"}, "inmv": null, "direction": "forward", "state": "missing", "missing_reason": {"layer": "quality", "detail": "calibration_invalid: no_calibration"}},
    {"dim": "D4", "name": "speed", "source": "tracks", "raw": {"person_median_mps": null, "unit": "m/s"}, "inmv": null, "direction": "reverse", "state": "missing", "missing_reason": {"layer": "quality", "detail": "calibration_invalid: absolute_speed_unavailable"}}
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
- `metrics[].state` 取值：`valid` / `degraded` / `missing` /
  `not_applicable`（真实结构不适用）/ `config_not_ready`（配置未就绪，
  保留适用性）/ `diagnostic_only`（D8）；
- **数值精度**：`raw` 与 INMV 保留计算精度；`inmv_display` 等展示
  字段才做舍入（展示层职责）；聚合用未舍入值加权后再舍入展示；
- `status` 仅表示**计算或数据状态正常与否**，不表示人群状态；人群
  状态一律由 `level` 表达；不凭 `status: "ok"` 推导评分资格——
  区域窗口质量计数与域资格分层独立；
- `window_id` 含窗口边界、末次有效观测（last_valid_frame/
  last_valid_ts）与窗口序号；`generated_at` 为结果生成时刻（Unix）；
- `quality.det_coverage`：无人工 GT 时为字符串 `"N/A"`（口径不可用
  而非数据缺失）；质量面板扩充字段（分子排除留痕、
  `local_eligible` vs `scoring_eligible` 双资格分层等）**待黄确认**
  后冻结；
- `device_fault`：设备/解码故障对象 `{"component": ..., "detail": ...}`
  或 null；存在故障的窗口 status 不得为 ok；fault/no_data 窗口不得
  输出伪造指标或末次观测时间；
- `human_review.recommended` **独立于 `level`**：仅在有可靠异常证据
  （`evidence_checked: true` 且证据摘要成立）时置 true；前端/后端均
  不得因候选分数自行产生人工核查提示；
- `config_version` + `candidate: true`：任何阈值/参考界均为候选，
  接口层如实透传，不替后端隐藏候选性质。

## 五、端点草案（继承 v0.2，待双方确认）

| 端点 | 说明 |
|---|---|
| `GET /zones` | 区域列表（zone_id、类型、瓶颈属性、坐标系声明） |
| `GET /result/latest?zone_id=&session_id=` | 最新窗口结果（含三元组；无则 no_data） |
| `GET /result/window?zone_id=&session_id=&index=` | 指定窗口结果（按 window_id.index 定位） |
| `GET /series?zone_id=&session_id=&metric=csi&from=&to=` | 历史序列（csi/level/单指标 INMV），分页 |
| `GET /quality/latest?zone_id=&session_id=` | 最新质量面板（覆盖率、标定状态、比值语义、not_evaluable 原因） |
| `GET /health` | 服务与数据目录健康；异常时 fault 结构 |

- 所有结果端点的响应均携带三元组，历史与最新查询**均以 session_id +
  zone_id 定位**（session_id 必填，禁止只按时间模糊匹配跨会话取数）；
- 错误与故障响应统一包 `{"status": "fault", "detail": ..., "at": ...}`;
- **回放 vs 实时与两类时间判断**：回放模式展示全部历史窗口，不按
  `generated_at` 裁剪；实时模式才应用**结果生成滞后**判定（依据
  `generated_at`）。**观测陈旧**以 `window_id.last_valid_ts` 为准，
  与生成滞后相互独立判断，不互相推断。服务连接状态
  由 `/health` 与前端连接态表达，与上述时间判断分离；
- 端点风格、分页参数、错误合同及 M7 绑定合同**留待双方确认**，
  本草案不冻结。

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
   不自动获得有效评分资格，不预设评分例外。

## 七、待黄签认清单（v0.3 未冻结项）

**已定结论（依据会签/负责人终审/已验收工程，直接修订）**
1. D8 趋势移出评分表达（diagnostic_only，会签方案 C）；
2. D1 主标量 `peak_per_m2`，`mean_per_m2` 仅附列；
3. 候选单域 INMV 按 D1–D7 域集合表达；聚合分母 Σwᵢ、
   min_valid_domains=4 候选口径（M5 实施前不提供综合分值载荷）；
4. D7 在线下界口径（`median_lower_bound_s`），"统计可用、评分未接线"
   两态表达；禁止用完整停留段中位数冒充；
5. 三维度独立表达替代单字段 mode（字段名待确认，维度语义锁定）；
6. D4 阶段参考偏离率 `clip((μ−v)/μ,0,1)×100`；
7. 数值精度：未舍入加权、展示层舍入；
8. 人工核查独立于 level；
9. D5 = resultant_R（方向集中度）、D6 = reverse_ratio（逆向比例），
   均无量纲；D6 仅 corridor 适用且关键；
10. degraded 按现行 M4 不进入 V，不预设评分例外。

**待黄确认（字段级，P1）**
11. 三维度具体字段名（`data_origin` / `run_mode` / `purpose` /
    `formal_scoring_permitted` 为候选命名）；
12. `window_config` 快照 / `rules_config_version` 是否入结果 schema 顶层；
13. 质量面板扩充字段（排除留痕计数、`local_eligible` vs
    `scoring_eligible` 双资格分层）；
14. `config_not_ready` 与 `pending_config` 的措辞统一。

**待双方确认（P2，可随原型推进逐步确认）**
15. 端点风格与分页（默认查询参数 + offset/limit）；
16. 轮询与刷新（离线手动刷新 + 可选 5 s 轮询；增量用 window_id.index
    与 generated_at）；
17. 时间轴展示（前端按 start_ts/end_ts 渲染窗口轴，不重采样）；
18. 多区域全局视图（前端每区域一次 /result/latest，暂不增聚合端点）；
19. not_evaluable 交互形态（允许展开质量面板与可用人数/趋势）。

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

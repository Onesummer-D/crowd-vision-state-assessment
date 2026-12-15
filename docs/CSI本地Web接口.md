# CSI 本地 Web 接口约定（草案 v0.2，2026-11-29）

状态：**草案 v0.2（draft，未冻结）。Web 工作现由邓负责，数据语义待黄签认**（原"待与夏共同确认"随 Web 责任人变更失效，2026-12-15）。v0.2 按 PR #18 复审 §四 7 条要求修订：
无效标定示例不得出现有效物理密度与正式 CSI；合成示例明确标注 synthetic
与调试模式；等权示例参与维度与指标列表完全一致且分值可手算；`status`
（数据/系统状态）与 `level`（人群状态）分离；区分视频相对时间与 Unix
生成时间并增加 `time_basis`；历史查询与最新结果明确 `session_id`、
`zone_id`、`window_id`；补充数据过期、不可评估、故障及质量面板展示约定。

批准范围（PR #18 复审 §四）：起草接口约定及 JSON Schema，可用合成数据
建立只读离线原型并明确标注数据来源；**不得实现与夏的前端不兼容的接口**
——字段分歧以双方确认后的修订版为准。**双方确认前不实现 Web 业务接口。**

## 一、总体约定

- 传输：本地 HTTP，**只读**，仅 GET；不提供任何写/触发计算的端点；
- 数据流：服务端按 CSI 更新周期离线生成结果 JSON（M7 输出），Web 层
  只负责读取与展示；原型阶段数据来源为**合成数据**（`source:
  "synthetic"`），真实数据须获授权并标注（`source: "authorized"`）；
- 标识三元组：每次评估结果必须携带 `zone_id`（区域）、`session_id`
  （采集/标定会话，合成数据用合成会话 id，不得为 null）、`window_id`
  （窗口序号 + 起止帧/时刻）；历史查询与最新结果查询均以三元组定位；
- 版本：`config_version`（参考界/阈值配置版本，候选期必填并标注
  `candidate: true`）、`schema_version`、`contract_version`（轨迹契约
  版本，当前 v1.2）；
- 模式：`mode` 取值 `debug`（合成/调试）或 `formal`（正式）；合成示例
  必须 `source: "synthetic"` 且 `mode: "debug"`；
- 时间：**双时间基，必须区分**——窗口内所有 `*_ts` 为视频相对时间
  （秒，自视频起点），顶层 `time_basis: "video_relative"` 声明；
  `generated_at` 为 Unix 秒（结果文件生成时刻，服务端时钟）。禁止
  将两类时间混用或互相推断。

## 二、四态表达（必须分别可区分）

| 状态 | `status` | 含义 | 响应内容 |
|---|---|---|---|
| 正常 | `ok` | 本窗口评估完成（含降级/候选标注） | 完整结果 |
| 不可评估 | `not_evaluable` | 关键输入缺失/标定无效/质量不足 | 质量面板 + 可用人数与趋势 + 不可评估原因；**CSI 与 level 必须为 null**，无分值 |
| 暂无数据 | `no_data` | 该窗口尚无结果文件 | 空数据标记 + 最近可用窗口指针 |
| 系统故障 | `fault` | 结果文件损坏/解析失败/依赖服务异常 | 故障原因，**不伪造任何指标** |

- 前端应以四种视觉状态渲染，禁止把 not_evaluable 渲染为正常 0 分；
- `status` 只表达**数据与系统状态**，人群状态一律由 `level` 表达，
  两者分离、互不推断；
- 数据过期：`generated_at` 距当前超过展示周期（建议前端可配，草案
  默认 2 个窗口周期）时，前端必须在结果旁标注"数据过期"提示，过期
  结果仍可按原样展示但不得视为当前状态；过期不改变 `status`。

## 三、结果 JSON 结构（M7 输出 = 本接口载荷）

### 示例 A：合成有效窗口（等权候选方案，分值可手算复核）

```json
{
  "schema_version": "0.2",
  "contract_version": "1.2",
  "config_version": "csi-candidate-0.1",
  "candidate": true,
  "source": "synthetic",
  "mode": "debug",
  "status": "ok",
  "zone_id": "east_corridor",
  "session_id": "sess_synth_001",
  "window_id": {"index": 12, "frame_start": 120, "frame_end": 419,
                 "start_ts": 4.0, "end_ts": 13.97,
                 "last_valid_frame": 419, "last_valid_ts": 13.97},
  "time_basis": "video_relative",
  "generated_at": 1764348800,
  "csi": {"value": 63.22, "candidate": true,
          "scheme": "equal_weight",
          "participating_dims": ["density", "dwell", "trend"],
          "weights": {"density": 0.333333, "dwell": 0.333333,
                       "trend": 0.333333},
          "weight_note": "等权 1/N（N=3），各维度权重 1/3，此处展示六位"
                          "小数；CSI=Σ(weight_i × INMV_i)",
          "rounding": "INMV 统一四舍五入保留 2 位小数；CSI 为参与维度"
                       "INMV（已舍入）加权平均后再舍入 2 位",
          "constraint_flags": {"key_metric_noncompensation": true,
                                  "high_density_independent": false}},
  "level": {"candidate_state": "caution",
             "confirmed": false, "confirm_count": 1, "confirm_required": 3,
             "confirmed_at": null, "human_review_recommended": true},
  "metrics": [
    {"dim": "density", "source": "dets",
     "raw": {"mean_per_m2": 1.85, "unit": "person/m2"},
     "inmv": 91.67, "direction": "forward", "state": "valid",
     "normalization": {"L": 0.2, "U": 2.0, "saturated": false,
                        "basis": "candidate_P10_P90"}},
    {"dim": "dwell", "source": "tracks",
     "raw": {"median_s": 240.0, "unit": "s"},
     "inmv": 50.0, "direction": "forward", "state": "valid",
     "normalization": {"L": 60.0, "U": 420.0, "saturated": false,
                        "basis": "candidate_P10_P90"}},
    {"dim": "trend", "source": "tracks",
     "raw": {"slope_per_min": 0.4, "unit": "person/min"},
     "inmv": 48.0, "direction": "forward", "state": "valid",
     "normalization": {"L": -2.0, "U": 3.0, "saturated": false,
                        "basis": "candidate_P10_P90"}},
    {"dim": "speed", "source": "tracks",
     "raw": {"median_mps": 1.3, "unit": "m/s"},
     "inmv": null, "direction": "reverse", "state": "not_applicable",
     "not_applicable_reason": {"layer": "applicability",
        "detail": "corridor_phase_speed_threshold_pending_signoff"}}
  ],
  "quality": {"usable": true, "valid_frame_coverage": 0.97,
              "det_coverage": "N/A", "track_obs_to_det_ratio": 0.802,
              "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
              "calibration": {"valid": true, "source": "synthetic",
                               "version": "syn-calib-0.1",
                               "reason": null}},
  "trend": {"slope_per_min": 0.4, "unit": "person/min",
             "coverage": 0.97, "coverage_gated": false},
  "device_fault": null
}
```

手算复核：INMV 统一保留 2 位小数——density=(1.85−0.2)/(2.0−0.2)×100
=91.67，dwell=(240−60)/(420−60)×100=50.00，trend=(0.4−(−2))/(3−(−2))×100
=48.00；等权 1/3 下 CSI=(91.67+50.00+48.00)/3=63.2233…→**63.22**，与
`csi.value` 一致。`participating_dims` 为有效参与子集 [density, dwell,
trend]；`metrics` 同时保留未参与项（speed 为 not_applicable 及原因），
不参与分子分母。示例场景自洽声明：east_corridor 为 corridor、live
阶段、主方向已配置；speed 因 corridor 阶段速度下限未会签而
not_applicable（`direction_pending_signoff` 类原因），不参与评分。
`level.candidate_state` 为人群状态候选（caution），与 `status: "ok"`
（计算/数据状态正常）分离表达、互不推断。

### 示例 B：标定无效窗口（not_evaluable，CSI 与 level 为 null）

```json
{
  "schema_version": "0.2",
  "contract_version": "1.2",
  "config_version": "csi-candidate-0.1",
  "candidate": true,
  "source": "synthetic",
  "mode": "debug",
  "status": "not_evaluable",
  "zone_id": "east_corridor",
  "session_id": "sess_synth_001",
  "window_id": {"index": 13, "frame_start": 420, "frame_end": 719,
                 "start_ts": 14.0, "end_ts": 23.96,
                 "last_valid_frame": 719, "last_valid_ts": 23.96},
  "time_basis": "video_relative",
  "generated_at": 1764348810,
  "not_evaluable_reason": {"layer": "quality",
                             "detail": "calibration_invalid: no_calibration"},
  "csi": null,
  "level": null,
  "metrics": [
    {"dim": "density", "source": "dets",
     "raw": {"mean_per_m2": null, "unit": "person/m2"},
     "inmv": null, "direction": "forward", "state": "missing",
     "missing_reason": {"layer": "quality",
                         "detail": "calibration_invalid: no_calibration"}},
    {"dim": "speed", "source": "tracks",
     "raw": {"median_mps": null, "unit": "m/s"},
     "inmv": null, "direction": "reverse", "state": "missing",
     "missing_reason": {"layer": "quality",
        "detail": "calibration_invalid: absolute_speed_unavailable"}}
  ],
  "quality": {"usable": false, "valid_frame_coverage": 0.95,
              "det_coverage": "N/A", "track_obs_to_det_ratio": 0.79,
              "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
              "calibration": {"valid": false, "source": null,
                               "version": null,
                               "reason": "no_calibration"}},
  "trend": {"slope_per_min": 0.3, "unit": "person/min",
             "coverage": 0.95, "coverage_gated": true},
  "device_fault": null
}
```

要点：标定无效时**不得出现**有效物理密度（density 的 raw/inmv 为
null、state=missing）与正式 CSI（`csi: null`）；绝对速度同样不可用
（raw/inmv 为 null），**禁止以像素速度或估计值冒充**；可靠人数与趋势仍
按质量面板如实给出；`level: null`（人群状态不可评估），与
`status: "not_evaluable"`（数据/系统状态）分离。

### 字段约定

- 空值语义：`null` 一律表示"不可评估/不适用/未确认"三者之一，必须在
  相邻字段给出原因（`missing_reason` / `not_applicable_reason` /
  `not_evaluable_reason` / `quality.calibration.reason` /
  `device_fault`）；**禁止用 0 或 -1 表达缺失**；
- `csi.participating_dims` 为**有效参与子集**（valid 且适用的维度），
  `metrics` 保留全部维度项（含 missing / not_applicable 及原因），
  不参与分子分母；`csi: null` 时 `participating_dims` 不存在；
- INMV 统一四舍五入保留 2 位小数；CSI 由参与维度 INMV（已舍入）按
  `weights` 加权平均后再舍入 2 位；`weight_note` 记录等权 1/N 语义，
  与 `weights` 数值分离；
- `status` 仅表示**计算或数据状态正常与否**（ok / not_evaluable /
  no_data / fault），**不表示人群状态**；人群状态一律由 `level` 表达；
- `window_id` 含窗口边界（frame_start/frame_end 与 start_ts/end_ts）、
  **末次有效观测**（last_valid_frame/last_valid_ts：窗口内最后一个
  有效帧，可与 frame_end 不同）与窗口序号；`generated_at` 为结果
  生成时刻（Unix）；
- `metrics[].raw`：原始值带单位；`inmv`：0–100 或 null；`state` 四值
  （not_applicable/valid/degraded/missing）；
- `quality.det_coverage`：无人工 GT 时为字符串 `"N/A"`（不是 null——
  表示口径上不可用而非数据缺失）；
- `device_fault`：设备/解码故障对象 `{"component": ..., "detail": ...}`
  或 null；存在故障的窗口 status 不得为 ok；
- `config_version` + `candidate: true`：任何阈值/参考界均为候选，接口
  层如实透传，不替后端隐藏候选性质。

## 四、端点草案

| 端点 | 说明 |
|---|---|
| `GET /zones` | 区域列表（zone_id、类型、瓶颈属性、坐标系声明） |
| `GET /result/latest?zone_id=&session_id=` | 最新窗口结果（含 zone_id、session_id、window_id 三元组；无则 no_data） |
| `GET /result/window?zone_id=&session_id=&index=` | 指定窗口结果（按 window_id.index 定位） |
| `GET /series?zone_id=&session_id=&metric=csi&from=&to=` | 历史序列（csi/level/单指标 INMV），分页 |
| `GET /quality/latest?zone_id=&session_id=` | 最新质量面板（覆盖率、标定状态、比值语义、not_evaluable 原因） |
| `GET /health` | 服务与数据目录健康；异常时 fault 结构 |

- 所有结果端点的响应均携带 `session_id` / `zone_id` / `window_id`
  三元组，历史查询与最新结果查询**均以 session_id + zone_id 定位**
  （session_id 必填，禁止只按时间模糊匹配跨会话取数）；
- 错误与故障响应统一包 `{"status": "fault", "detail": ..., "at": ...}`;
- **离线回放 vs 实时过期**：离线回放模式展示全部历史窗口，不按
  `generated_at` 裁剪；实时模式才应用数据过期判定（`generated_at`
  超展示周期标注"数据过期"）。后端如实提供 `generated_at` 与
  `window_id.last_valid_ts`，过期策略由前端按运行模式执行。

## 五、前端展示要求（四态 + 过期 + 质量面板）

1. **四态视觉分离**：ok / not_evaluable / no_data / fault 四种视觉
   状态；not_evaluable 禁止渲染为正常 0 分或绿色；
2. **数据过期标注**：`generated_at` 超期即标注"数据过期"，过期内容
   降灰并保留原始值与生成时刻；
3. **质量面板**：not_evaluable 与 ok 窗口均可展开质量面板（有效帧
   覆盖率、标定状态与原因、轨迹观测/检出数量比及其
   `observation_ratio_not_recall` 语义提示、降级原因）；数量比**不得**
   在前端以"真实人数低估率/召回率"等字样呈现；
4. **人工确认提示**：`level.human_review_recommended` 为 true 时给出
   显著的人工确认入口提示（仅提示，不替代人工流程）。

## 六、与夏的待对齐清单

见 `docs/CSIWeb协作清单-致夏.md`（五项待对齐问题 + 技术栈确认项）。

## 七、离线原型要求

- 合成样本生成器（M9 c 系列用例输出可直接复用）+ `source`/`mode`
  标注；
- 不接入真实视频数据；获授权数据单独目录并标注
  `source: "authorized"`、`mode: "formal"`；
- 原型实现（Web stub）待接口约定确认后进行，本草案确认前不编码。

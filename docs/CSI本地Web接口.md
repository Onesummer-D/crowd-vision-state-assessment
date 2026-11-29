# CSI 本地 Web 接口约定（草案 v0.1，2026-11-28）

状态：**草案，待与夏共同确认**。批准范围（PR #18 复审 §四）：起草接口约定
及 JSON Schema，可用合成数据建立只读离线原型并明确标注数据来源；
**不得实现与夏的前端不兼容的接口**——字段分歧以双方确认后的修订版为准。

## 一、总体约定

- 传输：本地 HTTP，**只读**，仅 GET；不提供任何写/触发计算的端点；
- 数据流：服务端按 CSI 更新周期离线生成结果 JSON（M7 输出），Web 层
  只负责读取与展示；原型阶段数据来源为**合成数据**（`source:
  "synthetic"`），真实数据须获授权并标注；
- 标识三元组：每次评估结果携带 `zone_id`（区域）、`session_id`
  （采集/标定会话）、`window_id`（窗口序号+起止帧/时刻）；
- 版本：`config_version`（参考界/阈值配置版本，候选期必填并标注
  `candidate: true`）、`schema_version`、`contract_version`（轨迹契约
  版本，当前 v1.2）；
- 时间：所有时刻为 Unix 秒（离线视频为相对视频起点的秒）；`updated_at`
  为结果生成时刻，`window_end_ts` 为该窗口最后有效帧时刻。

## 二、四态表达（必须分别可区分）

| 状态 | `status` | 含义 | 响应内容 |
|---|---|---|---|
| 正常 | `ok` | 本窗口评估完成（含降级/候选标注） | 完整结果 |
| 不可评估 | `not_evaluable` | 关键输入缺失/标定无效/质量不足（P0.4） | 质量状态 + 可用人数与趋势 + 不可评估原因，**无 CSI 分值** |
| 暂无数据 | `no_data` | 该窗口尚无结果文件 | 空数据标记 + 最近可用窗口指针 |
| 系统故障 | `fault` | 结果文件损坏/解析失败/依赖服务异常 | 故障原因，**不伪造任何指标** |

前端应以四种视觉状态渲染，禁止把 not_evaluable 渲染为正常 0 分。

## 三、结果 JSON 结构（M7 输出 = 本接口载荷）

```json
{
  "schema_version": "0.1",
  "contract_version": "1.2",
  "config_version": "csi-candidate-0.1",
  "candidate": true,
  "source": "synthetic",
  "status": "ok",
  "zone_id": "east_corridor",
  "session_id": null,
  "window_id": {"index": 12, "frame_start": 120, "frame_end": 419,
                 "start_ts": 4.0, "end_ts": 13.97},
  "updated_at": 13.97,
  "csi": {"value": 58.3, "candidate": true,
          "participating_dims": ["density", "dwell", "trend"],
          "weights": {"density": 0.4, "dwell": 0.3, "trend": 0.3},
          "constraint_flags": {"key_metric_noncompensation": true,
                                  "high_density_independent": false}},
  "level": {"candidate_state": "caution",
             "confirmed": false, "confirm_count": 1, "confirm_required": 3,
             "confirmed_at": null, "human_review_recommended": true},
  "metrics": [
    {"dim": "density", "source": "dets",
     "raw": {"mean_per_m2": 1.85, "unit": "person/m2"},
     "inmv": 92.0, "direction": "forward",
     "state": "valid",
     "normalization": {"L": 0.2, "U": 2.0, "saturated": false,
                        "basis": "candidate_P10_P90"}},
    {"dim": "speed", "source": "tracks",
     "raw": {"median_mps": null, "unit": "m/s"},
     "inmv": null, "direction": "reverse", "state": "missing",
     "missing_reason": {"layer": "quality",
                         "detail": "calibration_invalid: no_calibration"}}
  ],
  "quality": {"usable": true, "valid_frame_coverage": 0.97,
              "det_coverage": "N/A", "track_obs_to_det_ratio": 0.802,
              "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
              "calibration": {"valid": false, "source": null,
                               "reason": "no_calibration"}},
  "trend": {"slope_per_min": 1.2, "unit": "person/min",
             "coverage": 0.97, "coverage_gated": false},
  "device_fault": null
}
```

### 字段约定

- 空值语义：`null` 一律表示"不可评估/不适用/未确认"三者之一，必须在
  相邻字段给出原因（`missing_reason` / `calibration.reason` /
  `device_fault`）；**禁止用 0 或 -1 表达缺失**；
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
| `GET /result/latest?zone_id=` | 最新窗口结果；无则 no_data |
| `GET /result/window?zone_id=&index=` | 指定窗口结果 |
| `GET /series?zone_id=&metric=csi&from=&to=` | 历史序列（csi/level/单指标 INMV），分页 |
| `GET /quality/latest?zone_id=` | 最新质量状态与覆盖率 |
| `GET /health` | 服务与数据目录健康；异常时 fault 结构 |

错误与故障响应统一包 `{"status": "fault", "detail": ..., "at": ...}`。

## 五、与夏的待对齐清单

1. 端点命名与分页参数风格（`/result/window?index=` vs 路径参数）；
2. 前端轮询/推送方式与 `updated_at` 的使用；
3. 时间轴展示用 `window_id.start_ts/end_ts` 还是服务端重采样序列；
4. 区域多选/全局视图的数据聚合（接口层不做聚合，前端多次请求 or
   增加 `/result/latest?zone_id=all`）；
5. 不可评估态的前端交互（是否允许查看质量面板）。

## 六、离线原型要求

- 合成样本生成器（M9 c 系列用例输出可直接复用）+ `source` 标注；
- 不接入真实视频数据；获授权数据单独目录并标注 `source: "authorized"`；
- 原型实现（Web stub）待接口约定确认后进行，本草案确认前不编码。

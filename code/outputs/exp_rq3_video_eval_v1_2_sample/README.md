# RQ3 统筹复审整改后真实样本（契约 v1.2，2026-11-28）

生产端：`rq3_video_eval v1.2.0`（分支 `rq3/video-eval-contract-v1.1`，PR #13，基于 PR #10 HEAD 1d54ffca 重建（含复审裁定基线 3fe1965f））。
本目录为统筹复审（ADJUST WITH PARTIAL ACCEPTANCE，2026-11-28 14:27）裁定后的**最终收敛格式**真实样本。
历史三模型评价产物（`exp_rq3_video_eval` / `exp_rq3_video_eval_v3` / `exp_rq3_video_eval_v1_1_sample`）
全部保留未动，未做任何覆盖；v1.1 样本保留为原始记录。

## 数据来源与授权

- 视频：`data/raw/baseline_video_sample04.mp4`（项目组自采，2026-09-13 火把节场景）
- SHA-256：`08ce59bd6eadded491e0a6c25e77efa9c2ab4588f5bac66dd99ee87594c8db03`（与 `records/video_source_registry.json` 登记一致，运行时完整 SHA-256 自动核验）
- 授权状态：已获授权；**仅限本地推理，不得提交任何外部 AI 服务**（授权红线）。轨迹衍生数据经负责人确认允许团队仓库共享（2026-11-28 裁定，仓库按公开仓库管理）。
- 采集会话：`sess_sample04_20260913`
- 相机绑定：**unbound**（`camera_id=null`；本视频为离线固定帧率素材，无实际相机绑定，显式声明不虚构）
- 视频规格：3840×2160 @ 30.00738186164609 fps（video_metadata 全精度，未取整），1313 帧
- 时间基：`frame_index_over_fps`（离线固定帧率视频）；`timestamp_s = frame_id / fps` 全精度（17 位有效数字）

## 目录结构（契约 v1.2 扁平布局）

```
exp_rq3_video_eval_v1_2_sample/
├── run_summary.json           # 视频级汇总（fps/n_frames/video/session_id 同消费端顶层口径）
├── frame_status.csv           # 三模型合并帧状态（invalid > missing > valid；本样本三模型一致）
├── count_points.json          # 人工计数固定时点（10 点，推理前锁定，仅存档）
├── count_points_worksheet.csv # 人工计数工作表（P0 人工计数已取消，不回填）
├── delivery_manifest.json     # 逐文件 SHA-256 + 来源/授权/标定/GT 状态
├── zones.json                 # 分区定义（west_open / east_corridor 两凸四边形，验证用途）
├── b0/  (B0 基线 yolov8n.pt)
│   ├── dets.csv               # 检出层：NMS 后、ByteTrack 更新前钩子捕获，含未分配身份
│   │                          #   （frame_id,timestamp_s,x1,y1,x2,y2,conf,cls）
│   ├── tracks.csv             # 轨迹层：仅有效身份 track_id≥1；timestamp_s 全精度 + 绑定列
│   ├── frame_status.csv       # 每帧 valid/missing/invalid（1313 帧全 valid）
│   ├── count_curve.csv        # 逐帧 n_dets/n_tracked/n_unassigned/track_det_count_ratio
│   ├── run_summary.json       # 消费端 load_run_metadata 入口（顶层 fps/n_frames/video 必需键）
│   └── zones.json             # 同根目录（rq2_real_consumption_test.py 直接消费 <model>/ 所需）
├── e0/  …（同构，E0 微调权重）
└── e4a/ …（同构，E4a 混合训练权重）
```

## 三模型总览（全片 1313 帧，解码 1313/1313，missing 0 / 推理失败 0 / 钩子失效 0）

| 模型 | 检出总数 | 轨迹观测总数 | 未关联检出 | 轨迹观测/检出数量比 | 轨迹数 | 真实零检出帧 |
|---|---|---|---|---|---|---|
| B0  | 5715  | 4142  | 1573 | 0.724759 | 245 | 145 |
| E0  | 18162 | 14434 | 3728 | 0.794736 | 513 | 13  |
| E4a | 13633 | 10546 | 3087 | 0.773564 | 424 | 38  |

口径：conf=0.25 / NMS IoU=0.7 / imgsz=1280 / max_det=300 / ByteTrack；B0 仅 person 类，
E0/E4a 为单类 person 权重（nc=1）。检出层为钩子对账保证逐帧捕获（尝试 1313 = 捕获 1313 + 跳过 0 + 失效 0）。

**命名口径（复审 §一.9）**：`track_det_count_ratio` 仅为**轨迹观测/检出数量比**，只直接证明数量比；
在具备关联索引或可靠证据前**不宣称实际关联覆盖率**。真实关联覆盖率由检测与轨迹的实际关联关系另行计算。

## 标定状态

**未标定**：无实测标定（`calibration_id=null`，`calibrated=false`）。
物理面积/物理密度/绝对速度不可用；坐标为原图像素（左上原点、y 向下，`coordinate_system=image_px_top_left_y_down`）。
本样本不含任何虚构标定参数；正式标定到位前消费端物理指标一律为 null。

## 真值状态

P0 火把节视频人工计数已**正式取消**（统筹复审 §四裁定）：`GT=UNAVAILABLE`、`MAE=N/A`。
人工计数时点仅存档，不等待回填；后续定量评价改用受控采集数据。

## 黄侧消费端验证指引

```bash
# 端到端消费冒烟（需要本仓库 code/scripts 下 zone_metrics_v1.py、zone_metrics_dynamic.py）
code/.venv/Scripts/python.exe code/scripts/rq2_real_consumption_test.py \
    code/outputs/exp_rq3_video_eval_v1_2_sample/b0   # e0、e4a 同理

# 契约校验器五件套（生产端脚本内置自检同构，可独立复跑）
code/.venv/Scripts/python.exe code/scripts/rq3_track_contract_check.py \
    code/outputs/exp_rq3_video_eval_v1_2_sample/b0
```

验证范围（复审 §三）：分别验证检测层与轨迹层区域人数，以及速度、方向、流量、停留与质量门控；
两套人数分别保留，双数据源口径以交付黄后的对比证据再冻结 CSI 最终输入。

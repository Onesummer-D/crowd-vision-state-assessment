# CV 实验与评测代码（crowd-vision-state-assessment）

本目录是项目的算法实验代码区。所有实验可复现：固定清单、固定配置、两次运行 SHA-256 自验，复核人按本文档命令重跑应得到一致结果（R1/R2/R3 已由黄玥复核签字，见 `records/验收表_R1R2R3_黄玥_20260919.xlsx`）。

## 环境与准备

- Python 环境：`.venv/`（Windows，已装 torch+cu128、ultralytics 8.4.150、opencv、scipy、yaml）
- 权重：`weights/yolov8n.pt`（ultralytics 官方 COCO 预训练，sha256 留档 `records/yolov8n.pt.sha256`）
- 数据：按 `../data/data_registry.csv` 的说明放置；未下载项脚本会给出明确报错

## 任务卡总览

| 日期 | 任务 | 状态 | 产物目录 |
|---|---|---|---|
| 9/12 | YOLOv8n 视频检测基线 | ✅ R1 通过 | `outputs/exp_20260913_det_baseline/` |
| 9/18 | COCO val2017 person 基线 | ✅ R2 通过 | `outputs/exp_20260918_coco_baseline/` |
| 9/18 | CrowdHuman val 遮挡基线 | ✅ R3 通过 | `outputs/exp_20260918_crowdhuman_baseline/` |
| 9/25 | ByteTrack 跟踪基线 | ✅ 自验完成 | `outputs/exp_20260925_track_baseline/` |
| 9/28 | 同源对照（Gamma/CLAHE）+ ONNX 导出 | ✅ 完成 | `outputs/exp_20260928_pairwise/` |
| 11/24 | 遮挡口径整改与基线重测 | ✅ 完成 | `outputs/exp_20261124_crowdhuman_recheck/` |
| 11/24 | 区域指标 v0.1 + 11 手算用例 | ✅ ALL PASS | `scripts/zone_metrics.py`、`tests/hand_cases/` |

## 9月12日任务卡 —— 视频检测基线（R1 通过）

```bash
cd code
.venv/Scripts/python scripts/detect_baseline.py configs/config.yaml
```

- 输入：`data/raw/baseline_video_sample04.mp4`（火把节火堆旁超高密度固定近景，4K30，43.8s）
- 输出：1313 帧 / 5715 个 person 框 / 端到端 6.3 fps（`detections.csv`）
- 复跑校验：两次运行 + 黄玥复核运行，detections.csv SHA-256 逐位一致
- 人眼抽查（黄玥）：前景/中景人员有框；**强光区与深度遮挡的中后排人群大量漏检**；未发现框套非人物体的误检

## 9月18日任务卡 —— COCO val2017 person 基线（R2 通过）

```bash
cd code
.venv/Scripts/python scripts/coco_eval.py configs/config_eval_coco.yaml
```

- 固定清单：seed=0 从含 person 的 2693 张 val2017 图中抽 200 张（`baseline_ids.csv`）
- 结果：precision=0.6222, recall=0.7427, count_MAE=1.66 人/图, 61.8ms/图（P95 76.2ms）
- 口径：IoU≥0.5 匈牙利匹配、conf≥0.25、crowd GT 剔除；口径与推理参数分开记录在 config 的 eval 节
- 复跑校验：detections_coco.csv 两次运行 sha256 一致（4d80fb69e4c22ea9…）
- 产物：`outputs/exp_20260918_coco_baseline/`（metrics.csv / baseline_ids.csv / detections_coco.csv / per_image_detail.csv / run_log.txt）

**CrowdHuman 状态**：✅ 已完成（2026-09-13）。百度网盘图像链接失效，改从 hf-mirror.com 镜像
（sshao0516/CrowdHuman）下载 `CrowdHuman_val.zip`，标注 `annotation_val.odgt` 人工下载，
二者经 4370 条记录交叉校验一致。全过程见 `data/crowdhuman/download_attempt.log`。

```bash
cd code
.venv/Scripts/python scripts/crowdhuman_eval.py configs/config_eval_crowdhuman.yaml
```

- 固定清单：seed=0 抽 200 张（`baseline_ids.csv`）
- 结果：precision=0.6311, recall=0.4633, count_MAE=8.54 人/图, 51.2ms/图（P95 71.9ms）
- **遮挡分层**：被遮挡 GT（extra.occ=1）召回 0.4094（1313/3207）为**旧口径**（一检测框可重复匹配
  多个遮挡 GT）。2026-11-24 整改口径（全体一对一匹配分层）修正基线为 **0.3346（1073/3207）**，
  见 `outputs/exp_20261124_crowdhuman_recheck/`；正式引用一律用修正值。
  遮挡漏检仍是 RQ1 要解决的核心退化，直接作为 9/28 对照实验和 9/30 基线报告的输入
- 复跑校验：detections_crowdhuman.csv 两次运行 sha256 一致（c412b1c92652ca7a…）
- 产物：`outputs/exp_20260918_crowdhuman_baseline/`（metrics.csv / baseline_ids.csv /
  detections_crowdhuman.csv / occlusion_recall_detail.csv / run_log.txt）

## 9月25日任务卡 —— ByteTrack 跟踪基线（已完成自验 2026-09-13）

```bash
cd code
.venv/Scripts/python scripts/track_baseline.py configs/config_track.yaml
```

- 跟踪器：ultralytics 内置 ByteTrack（tracker 参数已固定进 config），检测器仍是 yolov8n，权重与 9/12 基线同一份
- 两个来源：
  - MOT17-02-FRCNN 训练序列 600 帧（50s，含官方 GT，序列经 hf-mirror 镜像逐文件校验下载）
  - 自选视频：火把节 Sample_04 全段 1313 帧
- 输出：`tracks_mot17.csv`（7857 行 / 183 条轨迹）、`tracks_self_video.csv`、
  `track_mot17.mp4`、`track_self_video.mp4`
- **失败候选 24 个**（清单 `failure_candidates.csv` + 片段 `clips/`）：
  - MOT17：9 个短命轨迹、3 个疑似 ID 切换
  - 自选视频：8 个短命轨迹、4 个漏检段
- 人工确认要求：至少确认 5 个失败案例并逐条写说明（→ `failure_review.md`）
- 失败归因初步判断：检测层（遮挡/强光导致置信度走低）为主，跟踪匹配层为辅

## 9月28日任务卡 —— 同源对照 + ONNX 导出

```bash
cd code
.venv/Scripts/python scripts/pairwise_compare.py configs/config_pairwise.yaml
```

- 同一批输入（CrowdHuman 固定 200 张 + 火把节夜间 30 帧），每组只改一个预处理因素：
  - 原图（对照）
  - Gamma 0.5 提亮
  - CLAHE (clip 2.0, 8x8)
- 定量结论（详见 `outputs/exp_20260928_pairwise/` 的 metrics）：
  - 三组 P/R/MAE 基本打平
  - **夜间 30 帧：原图 138 检出 / Gamma 33 / CLAHE 143 —— Gamma 提亮使夜间检出大幅下降**
  - 结论："看起来更亮"≠"检测更好"；暗光适配应走数据增强/微调路线
- ONNX 导出：opset 12、imgsz 1280，导出成功（13.4s）；`weights/yolov8n.onnx`
- PC(GPU) vs ONNX(CPU) 一致性：90 张图对比，43 张检出数有零星差异，平均最优 IoU 0.8607（跨设备浮点差异属预期）

## 11月24日整改 —— 校验命令

```bash
cd code
.venv/Scripts/python tests/test_occluded_matching.py   # 遮挡匹配单测 4 例
.venv/Scripts/python tests/run_hand_cases.py           # 手算用例 11 例
.venv/Scripts/python scripts/crowdhuman_recheck.py     # 遮挡基线重测（新口径 0.3346）
.venv/Scripts/python scripts/zone_metrics.py <tracks.csv> <zones.json> <out_dir> [fps] [frame_status.csv]
```

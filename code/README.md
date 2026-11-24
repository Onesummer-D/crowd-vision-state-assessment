# 大创项目代码仓库 —— CV 基线（邓童心 9月任务卡）

项目：面向快速部署场景的人群视觉感知与状态评估系统
分工与执行计划见仓库上级目录 `大创项目执行计划.docx`。

## 目录约定（与执行计划第九节一致）

```
code/                 本仓库
  configs/            固定配置(config.yaml)，改动须另存新文件
  scripts/            可运行脚本
  weights/            固定权重文件
  records/            权重校验值等记录
data/
  raw/                原始视频(仅项目成员访问)
  annotations/        标注
  splits/             数据划分
outputs/
  <experiment_id>/    每次实验一个目录: detections.csv / 日志 / 产物
logs/                 其他日志
```

## 9月12日任务卡交付物

目标：固定一个轻量检测模型 + 一个 30–60 秒视频，任何人按本 README 可复现同一输出。

- 模型：YOLOv8n（COCO 预训练，ultralytics 官方权重；选型理由：有官方 RKNN 导出路径，适配 9/25 RK3588 路线核查）
- 视频：`data/raw/baseline_video_sample04.mp4`（火把节火堆周边超高密度固定近景，43.8s，4K30，sha256 已记入 config）
- 输出：`outputs/exp_20260913_det_baseline/detections.csv` + `annotated.mp4` + `run_log.txt`

## 复现步骤（复核人按此执行）

> 国内网络建议：COCO 官方源在本网络下极慢，可用 ModelScope 的 PAI/COCO2017 官方镜像
> （复核人黄玥已用该镜像验证：SHA-256 与官方源逐位一致）。CrowdHuman 用 hf-mirror 镜像（见下文）。

```bash
cd code
python -m venv .venv
.venv/Scripts/python -m pip install torch --index-url https://download.pytorch.org/whl/cu128
.venv/Scripts/python -m pip install ultralytics opencv-python pandas pyyaml
.venv/Scripts/python scripts/detect_baseline.py configs/config.yaml
```

验收标准：复核人运行同一命令后，detections.csv 内容一致（同帧同框同置信度）。

**复核已完成（2026-09-19，复核人：黄玥）**：R1/R2/R3 三项全部通过，三项 SHA-256 与期望逐位一致；
另以 CPU 方式B交叉验证一轮，指标误差 ≤±0.02，结论一致。复核期间 ultralytics 版本从 8.4.150
升级到 8.4.155，复现仍逐位一致（跨补丁版本可复现性加分项）。归档：`records/验收表_R1R2R3_黄玥_20260919.xlsx`。

**复核带出的失败边界素材（R1 人眼抽查，供 9/30 基线报告引用）**：
火把节视频中前景/中景人员有框，但**强光区与深度遮挡的中后排人群大量漏检，密度最高处漏检最严重**；
未发现框套在非人物体上的误检；画面开头结尾正常。

**已完成自验（2026-09-13）**：同配置连续运行两次，detections.csv sha256 完全一致
（`dc2bb47e…e80`）。1313 帧 / 5715 个 person 框 / 端到端 6.3 fps（4K 解码 + 推理 + 绘框）。
本机 `.venv` 已装好（torch 2.11.0+cu128, ultralytics 8.4.150, Python 3.13, RTX 5060），复核人可直接复用。

## 接下来（9月18日）

- 固定 COCO val2017 与 CrowdHuman val 各 100–200 张调试清单
- 分别计算 precision、recall、人数 MAE 和耗时，两套口径不混用
- 交付 baseline_ids.csv、config.yaml、metrics.csv、日志，结果可重复

## 9月18日任务卡 —— COCO person 基线（已完成自验 2026-09-13）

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
- **遮挡分层**：被遮挡 GT（extra.occ=1）召回仅 0.4094（1313/3207），即约六成被遮挡人员漏检——
  这就是 RQ1 要解决的核心退化，直接作为 9/28 对照实验和 9/30 基线报告的输入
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
  - **候选是启发式产出的，需人工看片段确认后，挑至少 5 个写一句话说明，才是任务卡要求的"失败片段及说明"**（建议人：邓自己看一遍 + 黄复核时顺带确认）
  - 人工确认说明归档于 `failure_review.md`（2026-11-24 补充）
- 注意：MOT17 官方整包下载速率仅约 70KB/s（真实记录），改用镜像逐文件下载单序列 103MB；
  后续若需更多序列，脚本化方法见 `data/mot17/` 的下载记录

## 9月28日任务卡 —— 同源对照 + ONNX导出验证（已完成自验 2026-09-13）

```bash
cd code
.venv/Scripts/python scripts/pairwise_compare.py configs/config_pairwise.yaml
```

- 同源原则：同一批输入（CrowdHuman 固定 200 张清单 + 火把节视频 30 个夜间帧），每组只改一个预处理因素
- **定量结果（CrowdHuman 200 张，有 GT）**：
  | 变体 | precision | recall | count_MAE | 耗时 |
  |---|---|---|---|---|
  | 原图(对照) | 0.6311 | 0.4633 | 8.54 | 65.2ms |
  | Gamma 0.5 提亮 | 0.6395 | 0.4505 | 8.64 | 27.2ms* |
  | CLAHE | 0.6296 | 0.4585 | 8.55 | 26.5ms* |
  (*首图含warmup差异，耗时以同批重复测为准；对照结论不依赖耗时)
- **夜间帧对照（火把节 30 帧，无 GT 只比检出数）**：原图 138 个 / Gamma 33 个 / CLAHE 143 个。
  **Gamma 提亮使夜间检出大幅下降**——预处理对"看起来更亮"不等于"检测更好"，CLAHE 在夜间略优且不伤白天指标。
- 结论（供 9/30 报告与 10 月选题参考）：单纯 Gamma 提亮不是有效的暗光适配手段；
  CLAHE 中性偏正；暗光适配应转向数据增强/微调路线（与申报书候选一致）。
- ONNX 导出：成功（opset 12, imgsz 1280, 13.4s），产物 `weights/yolov8n.onnx`。
  PC(PyTorch/GPU) 与 ONNX(CPU) 对 90 张图验证：43 张检出数有零星差异、平均最优 IoU 0.8607
  （跨设备浮点差异属预期，RKNN 部署后需在板端按同口径再测，此表即任务卡要求的"输出差异记录"）
- 产物：`outputs/exp_20260928_pairwise/`（paired_results_*.csv / onnx_diff.csv / export_log.txt / per_image_pairs.csv）
- 待人工项：与陈核对预处理参数（输入尺寸1280、BGR、/255归一化）——微信确认即可，确认记录记入验收表备注

# E4-a 训练配置与 E0 逐项比对记录

审查要求：归档 E4-a 实际 `args.yaml` 并与 E0 逐项比对，证明两次正式训练除数据与实验名外配置完全一致（同训练预算口径）。

## 比对方法

- E4-a：`code/outputs/exp_e4a_formal_yolov8n_sgd_b8_mix/args.yaml`（训练实际产物，非手写）
- E0：`code/outputs/exp_e0_formal_yolov8n_sgd_b8/args.yaml`（训练实际产物）
- 两份 YAML 解析后按键名并集逐项比对，共 **115 个键**。
- 比对时间：2026-11-26，工具：PyYAML（code/.venv）。

## 比对结果

**差异共 3 处，全部为预期差异（数据路径 / 实验名 / 保存目录）：**

| 键 | E0 | E4-a |
|---|---|---|
| `data` | `datasets\crowdhuman_finetune\dataset.yaml` | `datasets\e4a_mix\dataset.yaml` |
| `name` | `exp_e0_formal_yolov8n_sgd_b8` | `exp_e4a_formal_yolov8n_sgd_b8_mix` |
| `save_dir` | `outputs\exp_e0_formal_yolov8n_sgd_b8` | `outputs\exp_e4a_formal_yolov8n_sgd_b8_mix` |

其余 **112 个键完全一致**，包括但不限于：

- 模型：`model=yolov8n.pt`，`imgsz=1280`
- 优化器与预算：`optimizer=SGD`，`epochs=100`，`batch=8`，`lr0=0.01`，`momentum=0.937`，`weight_decay=0.0005`，`cos_lr=True`，`patience=100`（无早停），`seed=0`
- 增强关闭项（两次训练均不启用额外几何/色彩增强，E2/E1 的增强差异不混入本对照）：`mosaic=0.0`、`mixup=0.0`、`copy_paste=0.0`、`degrees=0.0`、`translate=0.0`、`scale=0.0`、`shear=0.0`、`perspective=0.0`、`fliplr=0.0`、`flipud=0.0`、`hsv_h=0.0`、`hsv_s=0.0`、`hsv_v=0.0`、`erasing=0.0` 等
- 损失权重：`box=7.5`、`cls=0.5`、`dfl=1.5`

## 结论

E4-a 与 E0 为**同结构（YOLOv8n）、同初始化权重（`weights\smoke_init.pt`，SHA-256 `f59b3d83…cc83b36`）、同超参、同训练预算**下的唯一变量对照，差异仅在训练数据来源（CrowdHuman 3200 vs CrowdHuman 3200 + COCO 800 混合）。E4-a 相对 E0 的指标变化可归因于训练数据构成。

## 附：归档清单

以下文件已随本记录入库（`code/records/rq1_evidence/` 与训练目录）：

- `e4a_args_vs_e0.md`（本文件）
- E4-a 实际 `args.yaml`：`outputs/exp_e4a_formal_yolov8n_sgd_b8_mix/args.yaml`
- E0 实际 `args.yaml` 此前已入证据目录：`records/rq1_evidence/e0_formal_args.yaml`

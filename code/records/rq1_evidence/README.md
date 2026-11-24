# RQ1 证据归档（第五轮复审 一.3）

小体积证据原样归档，便于 PR 审查核对；大型权重与数据集图像不入库。

| 文件 | 来源 | 内容 |
| --- | --- | --- |
| e0_smoke_args.yaml | outputs/exp_e0_smoke/ | E0 冒烟训练完整参数快照 |
| e0_smoke_results.csv | outputs/exp_e0_smoke/ | 1 epoch 训练/验证指标（box/cls/dfl loss、mAP 等） |
| e0_smoke_gpu_log.csv | outputs/exp_e0_smoke/ | 进程内显存监控（峰值 alloc 8378 MB，batch=16） |
| e2_aug_counters.json | outputs/exp_e2_chain_check/ | E2 遮挡增强训练链计数（128 图 / 触发 65 / 触发率 0.5078 / 贴人 115 / 删框 4） |
| init_weight_sha256.txt | certutil 实测 | 初始权重 SHA-256：yolov8n.pt 与中性名 smoke_init.pt 完全一致（f59b3d83…3b36） |

补充记录（2026-11-25）：

- 中性名权重实际模型结构已核验：DetectionModel、3.16M 参数、80 类 COCO 检测头，即标准 YOLOv8n。
- E0/E2/E1 均将从同一 `code/weights/yolov8n.pt`（SHA-256 同上）出发，初始化一致性有保障。
- batch=8 短程验证（正式配置同参）实测结果归档于 outputs/exp_e0_batch8_dryrun/，验证后补记于此。

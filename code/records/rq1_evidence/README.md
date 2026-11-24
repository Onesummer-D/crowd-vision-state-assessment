# RQ1 证据归档（第五轮复审 一.3）

小体积证据原样归档，便于 PR 审查核对；大型权重与数据集图像不入库。

| 文件 | 来源 | 内容 |
| --- | --- | --- |
| e0_smoke_args.yaml | outputs/exp_e0_smoke/ | E0 冒烟训练完整参数快照 |
| e0_smoke_results.csv | outputs/exp_e0_smoke/ | 1 epoch 训练/验证指标（box/cls/dfl loss、mAP 等） |
| e0_smoke_gpu_log.csv | outputs/exp_e0_smoke/ | 进程内显存监控（峰值 alloc 8378 MB，batch=16） |
| e2_aug_counters.json | outputs/exp_e2_chain_check/ | E2 遮挡增强训练链计数（128 图 / 触发 65 / 触发率 0.5078 / 贴人 115 / 删框 4） |
| init_weight_sha256.txt | certutil 实测 | 初始权重 SHA-256：yolov8n.pt 与中性名 smoke_init.pt 完全一致（f59b3d83…3b36） |
| e0_batch8_args.yaml | outputs/exp_e0_batch8_dryrun/ | batch=8 短程验证完整参数（与正式 E0 冻结配置同参：SGD/lr0=0.01/AMP/workers=2） |
| e0_batch8_results.csv | outputs/exp_e0_batch8_dryrun/ | batch=8 短程验证 1 epoch 指标（loss 正常、mAP50=0.194，与冒烟同量级） |
| e0_batch8_gpu_log.csv | outputs/exp_e0_batch8_dryrun/ | batch=8 显存监控（峰值 alloc 3677 MB，远低于 batch=16 的 8378 MB） |

补充记录（2026-11-25）：

- 中性名权重实际模型结构已核验：DetectionModel、3.16M 参数、80 类 COCO 检测头，即标准 YOLOv8n。
- E0/E2/E1 均将从同一 `code/weights/yolov8n.pt`（SHA-256 同上）出发，初始化一致性有保障。
- **batch=8 短程验证实测**（正式配置同参，smoke 128 张 + dev 200 张）：
  - 峰值显存 alloc 3677 MB（torch 峰值含缓存 4597 MB），8 GB 物理显存内安全运行，无共享内存回退；
  - 稳态训练速度 2.3–2.4 it/s（约 0.43 s/it）；1 epoch（16 iter 训练 + 13 iter 验证）全程 132.6 s，train 段 32.5 s；
  - loss 正常（box 1.90 / cls 2.87 / dfl 1.77），与冒烟一致，验证链路通，权重保存正常；
  - **E0 正式训练耗时重估**：15000 iter × 0.43 s ≈ 1.8 h 纯训练，加每轮验证约 30–40 s × 30 ≈ 0.3 h，**合计约 2–2.5 h/组**（此前按 batch=16 共享内存回退的慢速外推 9–12 h 作废）。
  - 对照解释：batch=16 时峰值 8.38 GB 超出物理显存触发共享内存回退，迭代被严重拖慢（约 3.5 s/it）；batch=8 完全驻留显存故远快。batch=8 确认为正式配置。

# E4-a 证据索引（冒烟测试 / 评价清单 / 权重哈希）

审查要求：补齐实际评价清单校验记录与冒烟证据索引。本文件汇总 E4-a 正式训练与评价所依赖的可核验证据链。

## 1. 冒烟测试证据（E0/E2/E1/E4-a 同一冒烟协议）

| 证据 | 位置 |
|---|---|
| 冒烟运行指标（逐 epoch loss / 显存 / 迭代速度） | `code/outputs/exp_e4a_smoke/results.csv`、`gpu_log.csv` |
| 冒烟配置 | `code/outputs/exp_e4a_smoke/args.yaml`（与正式训练同超参，epochs=3） |
| 冒烟通过评审记录 | GitHub PR #6 评审评论（E0/E2/E1/E4-a 冒烟协议批准） |
| E0 冒烟证据（对照） | `code/records/rq1_evidence/e0_smoke_args.yaml`、`e0_smoke_results.csv`、`e0_smoke_gpu_log.csv` |

冒烟核验结论（E4-a）：标签正常加载、train/box_loss 与 train/cls_loss 下降、显存占用正常、迭代速度符合 batch=8@1280 预期、验证集指标正常产出、权重正常保存（best.pt/last.pt 均生成）。

## 2. 评价清单校验记录（2026-11-26 重算）

校验脚本：就地 Python 校验（SHA-256 + 行数 + 唯一性 + 集合隔离），结果落盘 `code/outputs/exp_rq1_data_prep/eval_manifest_verify_20261126.json`。

| 清单 | 条数 | 唯一 | 重复 | SHA-256 |
|---|---|---|---|---|
| `dev_ids_coco200.csv` | 200 | 200 | 0 | `ca1314d01e18808ce63f0a8008016b2c094fafeda98bb55f3424e0d8d5b7ece1` |
| `dev_ids_crowdhuman200.csv` | 200 | 200 | 0 | `8320bf40691b5357adbeeab1b002a17bf4f94753d4d0a6afe35188f8d4fc1be5` |
| `test_ids_coco200.csv` | 200 | 200 | 0 | `c82fed0f0ad5f73d158983cf423e3bd165cf3b1b9957ccba5717a3117a4804d4` |
| `test_ids_crowdhuman200.csv` | 200 | 200 | 0 | `c786f7bde8ce2611bc63a4b4177bff1960fcc5c7d809fbc03b5b376668ab4743` |

隔离性：dev(COCO) ∩ dev(CH) = 0；dev ∪ test 交集 = 0。主报告所有开发集指标均只使用 `dev_*` 两份清单；`test_*` 两份清单（与训练集零重叠已验证）留作板端/系统联调阶段的冻结测试集，不参与模型选择。

## 3. 权重哈希记录

- E4-a 训练目录哈希记录：`code/outputs/exp_e4a_formal_yolov8n_sgd_b8_mix/sha256_record.json`
  - 含：训练清单 8 项 SHA、标签聚合 SHA、初始化权重 SHA、`dataset.yaml` SHA、冻结配置 SHA
  - `final_weights` 字段（2026-11-26 追加）：训练结束后对最终产物重算
    - `best.pt` = `5340c3a92709417aee548d0d683fe054c9cd091efebe765e9e64f6813f2075af`（与候选模型登记指纹一致）
    - `last.pt` = `94b8953951876948fc1a88196e54d0838b16604102417d977dc4492e3ba13c8a`
- E0 输出权重哈希：`code/records/rq1_evidence/e0_output_weights_sha256.txt`

## 4. 训练配置一致性证据

见 `code/records/rq1_evidence/e4a_args_vs_e0.md`：E4-a 与 E0 实际 args.yaml 115 键逐项比对，仅 3 处预期差异（数据/实验名/保存目录）。

# 4000 冻结清单两处 ID 修正的原始标注证据

日期：2026-11-25｜对应 PR：#6（E4-a 数据准备）｜要求来源：本轮复审一

## 一、修正内容

远端陈旧版清单（提交 `2f028ab2`，2026-11-24 16:09Z）两处 ID 末位错误，
修正版（本地冻结版，SHA-256 `6b81625b…66fba`）订正如下：

| # | 陈旧（错误） | 修正（正确） |
|---|---|---|
| 1 | `273275,14c3aa0007a1b9c5f` | `273275,14c3aa0007a1b9c5a` |
| 2 | `273275,34c1a000ac11633` | `273275,34c1a000ac116b33` |

## 二、原始标注证据（annotation_train.odgt 实测摘录）

### ID 1：`273275,14c3aa0007a1b9c5a`
- odgt 命中：**是**；gtboxes 共 **35** 个 person（前 3 个 fbox：
  `[28,85,190,507]`、`[1,185,164,538]`、`[121,173,161,529]`，occ=1）；
- 磁盘图像 `datasets/crowdhuman_finetune/images/train/273275,14c3aa0007a1b9c5a.jpg`：
  **存在**，151,337 字节。

### ID 2：`273275,34c1a000ac116b33`
- odgt 命中：**是**；gtboxes 共 **14** 个 person（前 3 个 fbox：
  `[-5,141,46,167]`、`[57,120,68,207]`、`[574,152,44,106]`，occ=1）；
- 磁盘图像 `datasets/crowdhuman_finetune/images/train/273275,34c1a000ac116b33.jpg`：
  **存在**，459,109 字节。

结论：两个修正版 ID 均为 odgt 与磁盘上的**真实样本**；陈旧版的两个 ID 在
odgt 与磁盘上均不存在（末位字符讹误），属清单转录错误，非数据本身问题。

## 三、与 E0/E1/E2 实际训练数据的一致性记录

- E0 冻结配置 `outputs/exp_e0_formal_yolov8n_sgd_b8/frozen_config.json` 的
  data = `datasets/crowdhuman_finetune/dataset.yaml`；
- E1 冻结配置 `outputs/exp_e1_formal_yolov8n_sgd_b8_lowlight/frozen_config.json` 的
  data 同上；
- E2（遮挡增强执行周期实验）在同一 `crowdhuman_finetune` 训练目录上附加增强，
  训练图像本体未变；
- 该 `crowdhuman_finetune/images/train` 即由本地修正版 4000 清单（SHA-256
  `6b81625b…66fba`）落地建成（prepare_finetune_data.py，2026-09 复核），
  **E0/E1/E2 实际训练数据与本清单逐 ID 一致**；
- 远端陈旧清单从未被任何本地训练流程使用——此前训练、评测、隔离核验全部
  基于本地修正版数据，历史实验结论不受影响。

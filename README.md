# 面向快速部署场景的人群视觉感知与状态评估系统

中央民族大学大创项目。单摄像头人群检测、跟踪与区域状态评估，目标平台 RK3588（RKNN）。

## 仓库结构

```
code/
  scripts/     可运行脚本（检测基线 / COCO评测 / CrowdHuman评测 / ByteTrack跟踪 / 同源对照+ONNX）
  configs/     固定配置（改动须另存新文件）
  records/     权重校验值等记录
data/
  data_registry.csv   数据台账（来源、许可、用途、访问范围）
docs/
  复核说明_R1R2R3.md  复核人操作手册（黄玥 2026-09-19 已按此完成复核）
PROGRESS.md    项目进度与缺口清单
```

## 当前进度（截至 2026-11-24）

9 月 CV 基线全部完成并通过复核（R1/R2/R3 SHA-256 逐位一致，复核人：黄玥）：

| 实验 | 结果 |
|---|---|
| 检测基线（火把节 4K 视频） | 1313 帧 / 5715 框 / 6.3 fps |
| COCO val2017（200 张固定清单） | precision 0.6222 / recall 0.7427 / 人数MAE 1.66 |
| CrowdHuman val（200 张固定清单） | precision 0.6311 / recall 0.4633 / 遮挡人员召回 0.4094 |
| ByteTrack 跟踪（MOT17 + 自选视频） | 有结果与 24 个失败候选片段，人工确认进行中 |
| 同源对照（Gamma/CLAHE）+ ONNX 导出 | Gamma 提亮反而降低夜间检出；ONNX 导出与跨设备差异已记录 |

详见 [PROGRESS.md](PROGRESS.md) 与 [code/README.md](code/README.md)。

## 未入库内容（体积或许可原因）

- `code/weights/`、`code/outputs/`、`data/` 原始数据与视频：体积大或许可禁止再分发（CrowdHuman CC BY-NC、MOT17 学术用途），仅存于项目成员本地，按 `docs/复核说明_R1R2R3.md` 可复现。
- `code/records/验收表_R1R2R3_黄玥_20260919.xlsx`：复核签署原件，本地归档。

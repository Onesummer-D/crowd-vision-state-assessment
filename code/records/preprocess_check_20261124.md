# 预处理参数核对记录（9/28 任务卡待办项）

核对日期：2026-11-24
核对方式：直接查阅本地实际使用的 ultralytics 8.4.150 源码（`ultralytics/engine/predictor.py` 的 `preprocess`、`ultralytics/data/augment.py` 的 `LetterBox`），逐项确认。

## 待核三项的结论

| 参数 | 值 | 源码依据 |
|---|---|---|
| 输入尺寸 | imgsz=1280（正方形 1280×1280） | `LetterBox(new_shape=self.imgsz, stride=32)`；4K 输入等比缩放后短边 pad 至 1280，**保持宽高比、不拉伸** |
| 色彩通道 | BGR（cv2 读入的原始顺序）→ 推理前翻转为 RGB | `preprocess` 中 `im.flip(1)  # BGR to RGB`；predict() 接口吃 BGR uint8，BGR→RGB 发生在预处理内部 |
| 归一化 | /255 到 [0,1]，fp16/fp32 | `im.float().div_(255)` |
| （附带）填充 | pad 值 114，居中填充，stride=32 对齐 | `LetterBox(padding_value=114, center=True, stride=32)` |

## 给陈 / RKNN 板端侧的落地口径

板端或 ONNX/RKNN 复现时必须与上述完全一致，任何一项不同都会引入系统性差异：

1. letterbox 到 1280×1280，**等比缩放 + pad 114 居中**（不是直接 resize 拉伸）；
2. BGR 输入，进网络前转 RGB；
3. 像素 /255 归一化到 [0,1]；
4. 输出坐标在 1280×1280  letterbox 坐标系，映射回原图时需先减去 pad 偏移再除以缩放比（ultralytics postprocess 已做，板端自写后处理时务必对齐）。

## 签署

- 算法侧（邓）：✅ 已按源码确认（2026-11-24，本次核对）
- 硬件侧（陈）：待微信确认后在此补签；板端首次推理时用同一张测试图比对 PC 与板端输出框，差异 >2px 先查这四项

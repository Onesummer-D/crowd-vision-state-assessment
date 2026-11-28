# 交付黄：RQ3 生产端轨迹样本（契约 v1.0，E4a 前 300 帧）

生成：2026-11-28｜生产端：`code/scripts/rq3_video_eval.py` v3｜
契约：`docs/RQ2_RQ3轨迹数据接口契约.md` v1.0（rq2/rq2-rq3-track-contract 分支）

## 内容

| 文件 | 说明 |
|---|---|
| `tracks_sample.csv` | E4a 有效身份轨迹前 300 帧切片（1825 行）。必需列 frame_id/timestamp_s/track_id/x1,y1,x2,y2/conf；绑定列 camera_id/image_width/image_height/coordinate_system=`image_px_top_left_y_down`（整列一致） |
| `zones_sample.json` | 整幅单区（全场）区域定义，coordinate_system 与轨迹绑定列一致（正式模式凸多边形） |
| `frame_status_e4a.csv` | 全片逐帧状态（本视频全部 valid；missing=视频缺帧、invalid=解码/推理失败，语义见契约 §三.1） |
| `summary_e4a.json` | 运行摘要：fps 全精度 30.00738186164609、decoded=expected=1313、missing=0、视频 SHA-256、权重 SHA-256 |

## 消费方式（供 zone_metrics_v1 测试）

```python
tracks, track_meta = load_tracks("tracks_sample.csv")
zones, zones_meta = load_zones_v1("zones_sample.json")
frame_status = load_frame_status("frame_status_e4a.csv")
compute(tracks, zones, fps=<summary 中 video_meta_fps 全精度>,
        n_frames=300, frame_status=frame_status,
        zones_meta=zones_meta, track_meta=track_meta)
```

## 口径声明

- 坐标为**原图**像素（3840×2160，左上原点、y 向下），非模型输入尺度；
- timestamp_s = frame_id / fps（fps 全精度，禁止取整 30）；
- track_id ≥ 1（-1 哨兵与 0 保留值已在生产端剔除，见 summary dropped_track_rows）；
- 完整 1313 帧产物在 `../`（e4a 子目录），本样本仅为前 300 帧交付切片。

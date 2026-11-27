# RQ2-RQ3 轨迹数据接口契约（2026-11-27）

缔约双方：RQ3 生产端（邓，`code/scripts/rq3_video_eval.py`，检测+ByteTrack 轨迹
生成）与 RQ2 消费端（黄，`code/scripts/zone_metrics_v1.py` 及其动态/CSI 下游）。
本文档是双方轨迹数据传递的唯一契约；字段变更须双方确认并同步修改本文档。

状态：**契约 v1.0**。消费端硬校验与合成联调测试已实现
（`code/tests/test_rq2_rq3_contract.py`，10 例全绿）；生产端整改项见 §五，
整改后样本到位前，真实轨迹消费测试状态为"等待生产端交付"。

## 一、生产端与消费端字段差异表（源码核查结论）

生产端基线：PR #9 `rq3_video_eval.py` + `code/outputs/exp_rq3_video_eval/`；
消费端基线：PR #3 `zone_metrics_v1.load_tracks` + `docs/区域指标v1空间尺度接口.md`。

| # | 项 | 生产端现状 | 消费端要求 | 差异处理 |
|---|---|---|---|---|
| 1 | 时间戳列名 | `ts` | `timestamp_s` | **生产端改**：rename 为 `timestamp_s`。旧名下消费端曾静默置 0（全部时间戳失真），现已硬拒绝（ValueError），不改生产端则联调直接失败 |
| 2 | 时间戳取值 | `round(n_frames / fps, 3)`，fps 取视频实际值（30.007…） | 秒，浮点；单调性按轨迹逐轨校验 | 保留生产端口径；fps 必须以**视频实际帧率全精度**（如 30.00738186164609）随数据提供，禁止取整 30（名义帧间隔 1/fps 用于停留/速度） |
| 3 | track_id | ByteTrack id；`boxes.id is None` 时写 **-1** | 非负整数；-1 硬拒绝 | **生产端改**：-1（未分配身份）行不得写入轨迹 CSV（丢弃或修复跟踪后输出）。消费端已硬拒绝 |
| 4 | 帧内唯一性 | ByteTrack 同帧 id 唯一 | (track_id, frame_id) 唯一，重复保留首条并计数 `dropped_duplicate_rows` | 无需变更；生产端保持唯一性，消费端留痕 |
| 5 | 检测框坐标 | `boxes.xyxy`，原图像素（实测输出 x 至 3729 > imgsz 1280，已确认是原图尺度） | 原图像素，左上角原点、y 向下 | 语义一致，但必须在交付说明中显式声明"原图坐标、非模型输入坐标"；推理后处理不得输出 letterbox/resize 后坐标 |
| 6 | camera_id | 未输出 | 可选绑定列（正式实测标定绑定校验用，须整列一致） | **生产端改**：追加 `camera_id` 列（或随附元数据文件），值=采集节点标识，与标定 JSON `camera_id` 一致 |
| 7 | 图像宽高 | 未输出 | 可选绑定列 `image_width`/`image_height` | **生产端改**：追加两列（原图宽/高，像素），与标定 `image_size` 一致 |
| 8 | 坐标系 | 未输出 | 可选绑定列 `coordinate_system`，当前合法值 `image_px_top_left_y_down` | **生产端改**：追加该列。若将来为 y-up 或其他系，先改本文档合法值清单 |
| 9 | quality_status | 存在但**硬编码 "ok"**（占位） | 不消费该列；帧质量以独立 frame_status CSV 为准 | **生产端整改（可选但建议）**：要么实现真实语义（如推理异常帧标注），要么删除该列；输出恒为常量的列有误导性。消费端在契约层面不依赖它 |
| 10 | frame_status | 未输出；`cap.read()` 失败即 break（视频尾部静默截断） | 可选 `frame_status.csv`：`frame_id,status`，status ∈ valid/missing/invalid；未列出的帧视为 valid | **生产端改**：逐帧记录解码/推理状态，视频截断处显式标 invalid，不得静默 break 后当作正常结束 |
| 11 | fps | 写入 summary JSON，轨迹 CSV 不含 | fps 为消费侧 `compute` 入参 | 契约：生产端 summary 必须有 `fps` 字段（视频实际帧率全精度），消费端从 summary 读取传入 |
| 12 | 空场/零行 | 无检出帧仅写计数曲线，轨迹 CSV 无该行 | 空 CSV（仅表头）= 有效空场 → 真实零值 | 语义一致：空场是合法输入，输出 0 而非 None |
| 13 | 标定 | 不涉及 | 见 `docs/区域指标v1空间尺度接口.md` §三 | 未提供正式实测标定时，物理面积/密度/绝对速度一律 None，不得虚构标定 |

## 二、轨迹 CSV 契约（tracks CSV）

必需列（顺序不限，按列名读取）：

| 列名 | 类型 | 单位 | 合法范围 / 约束 |
|---|---|---|---|
| `frame_id` | 整数 | 帧 | ≥ 0；从 0 起连续编号；允许整帧缺失（配合 frame_status 表达） |
| `timestamp_s` | 浮点 | 秒 | 有限、≥ 0；同一轨迹内按帧号递增 expect 单调，重复/倒序不被拒绝但计质量标记并降级使用（见 §四.3） |
| `track_id` | 整数 | — | **≥ 1**（0 保留不用；-1 为 ByteTrack 未分配哨兵，禁止出现） |
| `x1, y1, x2, y2` | 浮点 | 原图像素 | 有限数；x2 > x1 且 y2 > y1（退化框剔除并计数，不使消费失败） |
| `conf` | 浮点 | — | [0, 1] |

可选绑定列（正式实测标定消费时必须；**整列值一致**，不一致消费端显式拒绝）：

| 列名 | 类型 | 说明 |
|---|---|---|
| `camera_id` | 字符串 | 采集节点标识，与标定 JSON `camera_id` 一致 |
| `image_width`, `image_height` | 正整数 | 原图宽/高（像素） |
| `coordinate_system` | 枚举 | 当前唯一合法值 `image_px_top_left_y_down` |

保留列（生产端现状有、消费端不依赖）：`quality_status`——语义未定前不得承载
正式质量判断；帧质量以 frame_status 为准。

## 三、配套文件契约

1. **frame_status CSV**（可选但视频有缺失/推理失败时必须）：
   `frame_id,status`，status ∈ `valid` / `missing` / `invalid`。
   - missing：视频本身缺帧；invalid：解码失败或推理异常帧；
   - 未列出的帧一律视为 valid；
   - 轨迹 CSV 中落在 missing/invalid 帧上的观测行由消费端剔除并计数
     （`dropped_invalid_frame_rows`），生产端无需自行删除。
2. **run/summary JSON**：必须含 `fps`（视频实际帧率，全精度浮点）、`n_frames`、
   `video` 路径；fps 是消费端 `compute` 的必需入参。
3. **标定 JSON**：见 `docs/区域指标v1空间尺度接口.md` §三（版本/来源/相机/
   分辨率/坐标系/GCP/单应性/核验点/valid）。合成标定仅用于开发测试，正式结果
   必须用实测标定且通过绑定校验。
4. **区域定义 zones JSON**：见接口文档 §一；正式模式仅凸多边形、禁正面积重叠。

## 四、语义契约

### 4.1 坐标系与原图坐标

x1..y2 一律为**原图**像素坐标（左上角原点、y 向下）。生产端须保证坐标已从
模型输入尺度还原（letterbox 逆变换）；消费端不做任何尺度还原，坐标越界仅作
辅助质量信号（`calibration_resolution_mismatch_*`）。

### 4.2 track_id 与帧内唯一性

- track_id ≥ 1，同一 (track_id, frame_id) 只允许一行；重复行消费端保留首条、
  计数留痕（`dropped_duplicate_rows`）。
- track_id 在同一视频内必须稳定（同一物理目标的 id 不漂移）；疑似 ID 切换属
  跟踪质量问题，由生产端质量报告记录候选，不改变本契约。

### 4.3 时间戳来源与单调性

- timestamp_s 来源：视频时间轴 `frame_id / fps`（fps 为视频实际帧率）；
  禁止用推理墙钟时间。
- 消费端按轨迹逐轨校验：非有限/负值剔除（`observations_bad_ts`）；倒序剔除
  （`observations_out_of_order_ts`）；重复保留但计 `observations_duplicate_ts`
  并将受影响停留段降级 estimated——**异常时间戳不得作为可靠速度输入**
  （第二批B 动态模块只消费 ts_status=ok 的连续对）。

### 4.4 空场、缺失帧、推理失败、无效标定的处理

| 场景 | 消费端输出语义 |
|---|---|
| 有效空场（帧有效但无人） | 占用/密度/流量 0.0（真实零值），速度 None（无输入） |
| 全窗口无效帧 | 聚合指标 None（不可评估），与真实零值严格区分 |
| 推理失败帧（invalid） | 该帧观测剔除计数；占用在 valid 帧上计算 |
| 标定无效/缺失/绑定不通过 | 物理面积/密度/绝对速度 None；人数/事件/停留照常；原因写入 quality_report |

### 4.5 相机/分辨率/标定绑定规则

正式模式 + 实测标定下：轨迹 CSV 绑定列、区域文件声明、标定 JSON 三者必须
一致（分辨率可经区域文件 `pixel_scale_track_to_calib` 声明换算，定义：
**标定像素 = 系数 × 轨迹像素**）；不一致或无法验证 → 物理指标一律 None，
计数指标不受影响。合成标定跳过绑定校验，仅用于开发/测试/展示。

## 五、生产端整改项清单（给邓的 Agent）

| 优先级 | 项 | 对应差异表 # |
|---|---|---|
| P0 | `ts` → `timestamp_s` 列名迁移 | 1 |
| P0 | track_id=-1 行不得写入轨迹 CSV | 3 |
| P0 | 输出 frame_status.csv（解码/推理失败显式标 invalid，禁止静默 break） | 10 |
| P1 | 追加绑定列 camera_id / image_width / image_height / coordinate_system | 6–8 |
| P1 | summary JSON 保留全精度 fps（已具备，确认不取整） | 2、11 |
| P2 | quality_status 实现真实语义或删除 | 9 |

## 六、消费端整改项（黄，已完成）

- `load_tracks` 硬校验：缺 `timestamp_s` 列 / 旧 `ts` 名 → ValueError（修复
  静默置 0 缺陷）；track_id < 0 → ValueError；frame_id < 0 → ValueError。
- 回归/联调测试 `code/tests/test_rq2_rq3_contract.py`（10 例）：旧 ts 名拒绝、
  缺列拒绝、-1 拒绝、负 frame_id 拒绝、正常运动消费、跨界 confirmed 分类、
  异常时间戳降级、同帧重复身份去重、空场/缺失帧零值与 None 区分、分辨率
  绑定不匹配物理 None。全部通过；v0.2 14 例、v1 48 例、动态 12 例无回归。

## 七、验收状态

- [x] 接口契约文档与差异表
- [x] 消费端硬校验与合成联调测试（10 例）
- [ ] 生产端整改完成（等待邓的 Agent，见 §五）
- [ ] 整改后真实视频轨迹样本消费测试（**等待生产端交付**；样本到位后运行
      `zone_metrics_v1.py` 实际消费，核对区域归属/人数/停留/事件分类/质量状态，
      结果回填本文档与 PR 评论）

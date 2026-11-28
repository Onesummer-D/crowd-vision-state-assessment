# RQ2-RQ3 轨迹数据接口契约（2026-11-27）

缔约双方：RQ3 生产端（邓，`code/scripts/rq3_video_eval.py`，检测+ByteTrack 轨迹
生成）与 RQ2 消费端（黄，`code/scripts/zone_metrics_v1.py` 及其动态/CSI 下游）。
本文档是双方轨迹数据传递的唯一契约；字段变更须双方确认并同步修改本文档。

状态：**契约 v1.2.2**（2026-11-28 PR #13 统筹复审 ADJUST WITH PARTIAL
ACCEPTANCE 生产端收敛同步；v1.1 → v1.2 变更见文末；二轮整改见
v1.2.1 交付记录；**最终裁定（消费端签认/rect 修正/ROI 规则/§4.6/§4.7/
quality_status 删除/冻结范围）见 v1.2.2 记录**）。消费端硬校验与合成联调
测试已实现（`code/tests/test_rq2_rq3_contract.py`，16 例全绿）；生产端整改
**全部完成**（`rq3_video_eval v1.2.1`，PR #16——已合并的旧 PR #13 由
PR #16 接替，分支
`rq3/video-eval-contract-v1.1`，base = PR #10 HEAD `1d54ffca`（含复审裁定基线
`3fe1965f`））；整改后真实样本已交付（`code/outputs/exp_rq3_video_eval_v1_2_sample/`，
三模型全片 + 逐文件 SHA-256 manifest，可直接被
`code/scripts/rq2_real_consumption_test.py` 按模型目录消费）。
真实轨迹消费测试状态：**v1.1 样本已由黄完成（§七）；v1.2 样本消费已由黄完成并
正式签认（PR #17，HEAD `f4395255`，已合并 main）——24 文件 SHA-256 核验、
E0/E4a 大文件完整复核、missing/invalid 与真实空场消费测试、连续 ROI 区域复算、
固定帧率离线接口消费签认全部完成（最终裁定 §一，2026-11-28）**。

v1.0 → v1.1 变更（全部随 PR #10 交付，见 §八）：

- track_id 合法范围收紧为 ≥ 1：**0 为保留值，与 -1 哨兵一并硬拒绝**；
- 新增 run/summary JSON 消费端入口 `load_run_metadata`（§三.2），
  可选 `session_id` / `detected_persons` / `tracked_persons`；
- 标定 JSON 与 run 元数据新增 `session_id`（采集会话标识，§三.2/三.3）；
- 新增 §4.6 检测/轨迹/关联覆盖率口径（**待双方共同确认**，关联覆盖率
  指标未实现）；
- §八 交付计划按裁定更新：不再拆独立接口 PR，全部随第二批B PR #10。

v1.1 → v1.2 变更（2026-11-28，随 PR #13 生产端整改交付，增补模式：
不覆盖黄已完成的消费端整改；黄在 v1.1 后的 §4.6.1/§4.7.1 实测回填原文保留）：

- **§五 生产端整改项全部完成**（P0×3 + P1×2 + P2），并落实统筹复审 §一
  十项限定整改：dets/tracks 三层分离保留（含钩子捕获完整性与复制保护，
  真实零检出/空检测跳过/钩子失效三态区分）、FPS 硬校验禁静默 30fps、
  完整 SHA-256 可扩展来源登记（`code/records/video_source_registry.json`）、
  camera_id 不虚构（unbound 显式声明 + 列省略）、dets/tracks 统一
  `timestamp_s`（旧 ts 仅经 `legacy_ts_adapter`）、时间基
  `frame_index_over_fps | acquisition`、帧 ID 连续性/逐帧行数核对/有限值/
  数量比一致性校验测试补齐、**数量比命名**（`track_det_count_ratio` /
  `track_obs_to_det_ratio`，quantity_ratio 语义，不宣称实际关联覆盖率，
  复审一.9）、未标定禁虚构物理指标；
- **§4.6/§4.7 口径确认**：双数据源口径按统筹复审确认——检测框（dets 层）
  用于区域人数及物理密度（§4.7 建议口径）；有效身份轨迹（tracks 层）
  用于速度、方向、流量、停留；两套人数分别保留
  （`detected_persons`/`tracked_persons` + 逐帧 `n_dets`/`n_tracked`）；
  数量比按检测与轨迹的实际对应关系计算，**CSI 最终输入口径与质量阈值
  尚未冻结，不宣布双数据源实际消费完成**；
- run/summary schema 补充（§三.2）：按模型读取 `<model>/run_summary.json`
  （顶层 `fps`/`n_frames`/`video` 必需 + `session_id`/`detected_persons`/
  `tracked_persons` 可选全部提供）；新增 `source_id`、`camera_id`（null=
  unbound）/`camera_binding`、`timestamp_basis`、`fps_source`、
  `track_obs_to_det_ratio`、`ground_truth`（GT=UNAVAILABLE，MAE=N/A）；
- 样本目录为消费端扁平布局：`<model>/{tracks,dets,count_curve,
  frame_status}.csv + run_summary.json`，`rq2_real_consumption_test.py
  <model_dir>` 可直接消费。

## 一、生产端与消费端字段差异表（源码核查结论）

生产端基线：下表为最初核查基线（PR #9 `rq3_video_eval.py`）留档；**整改后现状 = `rq3_video_eval v1.2.0`（§五 逐项状态）**，新样本 `exp_rq3_video_eval_v1_2_sample/`；
消费端基线：PR #3 `zone_metrics_v1.load_tracks` + `docs/区域指标v1空间尺度接口.md`。

| # | 项 | 生产端现状 | 消费端要求 | 差异处理 |
|---|---|---|---|---|
| 1 | 时间戳列名 | `ts` | `timestamp_s` | **生产端改**：rename 为 `timestamp_s`。旧名下消费端曾静默置 0（全部时间戳失真），现已硬拒绝（ValueError），不改生产端则联调直接失败 |
| 2 | 时间戳取值 | `round(n_frames / fps, 3)`，fps 取视频实际值（30.007…） | 秒，浮点；单调性按轨迹逐轨校验 | 保留生产端口径；fps 必须以**视频实际帧率全精度**（如 30.00738186164609）随数据提供，禁止取整 30（名义帧间隔 1/fps 用于停留/速度） |
| 3 | track_id | ByteTrack id；`boxes.id is None` 时写 **-1** | 正整数 **≥ 1**（0 为保留值，-1 为未分配哨兵，二者均硬拒绝） | **生产端改**：-1（未分配身份）行不得写入轨迹 CSV（丢弃或修复跟踪后输出）。消费端已硬拒绝 -1 与 0 |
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
   `video` 路径；fps 是消费端 `compute` 的必需入参。消费端入口
   `zone_metrics_v1.load_run_metadata(path)` 读取并校验：fps 缺省/非正非有限、
   n_frames 为负、可选计数字段非整数均显式 ValueError；`n_frames=0`（有效空场）
   合法。可选字段：
   - `session_id`：采集会话标识（字符串），与标定 JSON `session_id` 对应（§三.3）；
   - `detected_persons` / `tracked_persons`：全片检出总数与有效身份轨迹观测
     总数（非负整数）；关联覆盖率口径见 §4.6。
3. **标定 JSON**：见 `docs/区域指标v1空间尺度接口.md` §三（版本/来源/相机/
   分辨率/坐标系/GCP/单应性/核验点/valid）。合成标定仅用于开发测试，正式结果
   必须用实测标定且通过绑定校验。可选 `session_id`：消费端透传到
   `quality["calibration_session"]`，供报告标注标定与轨迹是否同会话。
4. **区域定义 zones JSON**：见接口文档 §一；正式模式仅凸多边形、禁正面积重叠。

## 四、语义契约

### 4.0 三层数据的区分（裁定要求，独立语义）

生产端输出分三层，消费端只消费第二、三层；三层语义相互独立，不得混用：

| 层 | 文件 | 语义 | 消费端 |
|---|---|---|---|
| 原始检测结果 | `dets_<model>.csv`（frame_id, x1,y1,x2,y2, conf, ts） | 逐帧检出全集，未关联身份 | **不消费**；仅供计数曲线与人工计数对照 |
| 有效身份轨迹 | `tracks_<model>.csv`（本契约 §二） | 经跟踪确认身份的观测序列；**无身份（ByteTrack -1）的检出不属于本层**，不得写入 | 唯一轨迹消费面 |
| 逐帧质量状态 | `frame_status.csv`（§三.1） | 每帧解码/推理是否有效 | 与轨迹 CSV 按 frame_id 关联 |

以下四种状态**语义独立、分别表达**，生产端不得互相替代：

1. **缺失帧**（视频缺帧，frame_status=missing）：画面本身不存在；该帧无轨迹行，
   占用统计记 missing；
2. **推理失败**（解码失败/推理异常，frame_status=invalid）：画面存在但处理失败；
   若生产端已输出该帧轨迹行，消费端剔除并计数 `dropped_invalid_frame_rows`；
3. **有效空场**（帧 valid 且 dets/tracks 无人）：真实零值，消费端输出 0.0 而非 None；
4. **跟踪未确认**（轨迹层内部状态，与帧质量无关）：进入/离开事件分类
   appearance/disappearance/cross_gap（去向不可知，见接口文档 §五）以及被本契约
   禁止写入的 -1 哨兵——表示身份或边界未确认，**不影响帧本身的 valid 判定**。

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

## 4.6 检测/轨迹/数量比口径（v1.1 新增；v1.2 已确认并更名）

**状态（v1.2.2 最终正式裁定，2026-11-28）：`track_obs_to_det_ratio` 正式定义为
轨迹观测数/检出数（数量比），不是严格身份关联率，也不是真实召回率；
实际关联指标（需关联索引或等效证据验证当帧轨迹对应唯一检测）暂缓，
待后续专项。禁止以该比率宣称关联覆盖率或召回率。**

三层数据（§4.0）对应三种覆盖率，语义不得混用：

| 覆盖率 | 定义 | 数据来源 | 消费端状态 |
|---|---|---|---|
| 检测覆盖率 | 逐帧检出框数 / 人工计数（或对照基准） | `dets_<model>.csv` 与人工计数表 | 不消费（RQ2 不读检测层） |
| 轨迹覆盖率 | 有效身份轨迹观测数 / 检出总数 = `tracked_persons / detected_persons` | run 元数据两字段 | 元数据已校验保留（`load_run_metadata`）；**比率指标未实现**，确认口径后再加入质量报告 |
| 关联覆盖率（帧级） | 有效身份轨迹覆盖的帧数 / 总帧数 | 轨迹 CSV + run 元数据 | 未实现 |

**RQ2 占用口径声明**：占用/密度只统计有效身份轨迹（track_id ≥ 1 且通过校验
的观测）。未分配身份的检出（`detected_persons - tracked_persons` 部分）不计入
占用——物理密度因此可能**系统性低估**，正式报告必须随附该标注；低估幅度可由
轨迹覆盖率近似上界。

### 4.6.1 实测回填（2026-11-28，PR #13 样本 exp_rq3_video_eval_v1_1_sample）

消费端已按 §4.6 三种口径完成实测并本地复算核对（脚本
`code/scripts/rq2_dual_source_compare.py`）：

| 模型 | detected | tracked | 关联覆盖率（登记值） | 消费端本地复算 | 核对 |
|---|---|---|---|---|---|
| B0 | 5715 | 4142 | 0.724759 | 0.724759 | 一致 |
| E0 | 18162 | 14434 | 0.794736 | 0.794736 | 一致 |
| E4a | 13633 | 10546 | 0.773564 | 0.773564 | 一致 |

- **有效帧覆盖率**：1313/1313 = 1.0（三模型 frame_status 逐帧合并，
  invalid > missing > valid；模型间不一致计数 = 0）。
- **检测覆盖率**：人工计数流程已按负责人 2026-11-28 裁定取消（火把节 10 时点
  全画面计数不再执行），后续由负责人负责六类受控场景采集与真值标注；
  本样本 count_points.json 的 10 个时点 human_count 均为 null（待真值）。
- 区域级轨迹/检测观测比（§4.7.1）显示未分配身份检出在各区域分布**不均匀**
  （比值 0.67–0.81），系统性低估幅度不能只用全片单一比率近似，区域级报告
  应分列。

## 4.7 双数据源口径（复审 §四；v1.2 邓方确认采纳；v1.2.2 最终裁定）

**建议口径（后续采用；2026-11-28 起消费端已实现对照脚本
`rq2_dual_source_compare.py`，实测结果见 §4.7.1）**：

| 指标族 | 数据源 | 理由 |
|---|---|---|
| 区域人数、物理密度 | **有效检测框**（dets 层，逐帧） | 人数不需要身份连续性；未分配身份的检出也计入，密度不系统性低估 |
| 速度、方向、流量、停留 | **有效身份轨迹**（tracks 层，本契约 §二） | 必须跨帧关联身份才能定义位移与驻留 |

**当前状态**：RQ2 人数/密度指标只消费有效身份轨迹，**保留为对照口径，不直接
宣称其为完整区域人数**；与建议口径的差异 = 未分配身份的检出
（`detected_persons - tracked_persons`），报告必须随附标注（§4.6）。

**五种量的区别**（不得在报告或代码注释中混用）：

1. **检测人数**：逐帧有效检测框计数（dets 层，含未分配身份）；
2. **身份关联人数**：有效身份轨迹观测计数（tracks 层，本契约消费面）；
3. **轨迹观测/检出数量比**：`tracked_persons / detected_persons`（全片口径，
   §4.6 v1.2.2 正式裁定：数量比，非关联率/召回率）；
4. **有效帧覆盖率**：valid 帧 / 总帧（frame_status 口径，窗口 usable 判定）；
5. **人工计数误差**：人工计数与上述自动口径的对照差（独立人工计数流程；
   火把节 10 时点计数已取消，待负责人六类受控场景真值）。

### 4.7.1 区域级实测对照（2026-11-28，PR #13 样本）

消费端对整改后真实样本完成区域级双数据源对照（脚本
`code/scripts/rq2_dual_source_compare.py`；区域定义为**消费端自建**
——左/中/右三等分凸区域，样本不含区域文件，仅供对照，非经核验的正式
CSI 区域）。两套人数同一落脚点口径（框底边中点，position_mode=
"footpoint"）分别统计：

| 模型 | 区域 | 检测人数（dets 层） | 轨迹人数（tracks 层） | 轨迹/检测 |
|---|---|---|---|---|
| B0 | left | 1835 | 1360 | 0.741 |
| B0 | mid | 2559 | 1894 | 0.740 |
| B0 | right | 1321 | 888 | 0.672 |
| E0 | left | 8302 | 6495 | 0.782 |
| E0 | mid | 8146 | 6625 | 0.813 |
| E0 | right | 1714 | 1314 | 0.767 |
| E4a | left | 7792 | 6108 | 0.784 |
| E4a | mid | 5290 | 4065 | 0.768 |
| E4a | right | 551 | 373 | 0.677 |

区外观测三模型均为 0（自建区域覆盖全画面）。实测要点：

1. **轨迹人数与检测人数差异显著且区域不均匀**（轨迹/检测 0.67–0.81），
   若 CSI 以轨迹人数当区域人数会系统性低估约 19–33%，且低估幅度随
   区域、模型变化（拥挤/遮挡程度不同，ByteTrack 未分配身份比例不同）。
2. 三模型检测人数本身差异大（E0 检出 18162 vs B0 5715），检出层口径
   受模型置信度/NMS 影响；用检测框统计人数同样须固定模型与阈值并声明。
3. 本样本 **calibrated=false**：物理面积/密度/绝对速度一律 None
   （消费断言通过，未虚构标定）；密度对照待正式标定到位后补做。
4. **全局与区域级统计**（区分表达，复审 §四）：全局轨迹/检测 = 关联覆盖率
   （B0 0.724759 / E0 0.794736 / E4a 0.773564，与登记值一致）；区域级
   差值 det − track 分布不均（如 E0 left 差 1807、right 仅 400）。比值仅为
   轨迹观测数/检出数，未获得实际关联索引证明前不宣称为严格身份关联率或
   真实人员召回率。
5. **时间变化**（10 秒窗口逐窗口均值）：两套人数差值随时间增长——人群
   加密时段未分配身份检出增多（如 E0 left 差值均值 0.96/帧 → 1.83/帧，
   首窗口 → 末窗口），进一步说明低估幅度是时变的，单一全片比率不足以
   刻画；CSI 质量门控应按窗口随附覆盖率与比值标注。
6. **CSI 最终输入口径与质量门控：待 PR #10/#13 联合验收后冻结**（负责人
   2026-11-28 裁定）；当前建议口径（检测→人数/密度，轨迹→速度/方向/
   流量/停留）有实测差异数据支持，但仍需与邓共同确认后写入正式文档。

## 五、生产端整改项清单（给邓的 Agent）

| 优先级 | 项 | 对应差异表 # |
|---|---|---|
| P0 | `ts` → `timestamp_s` 列名迁移（dets 同步统一，旧 ts 仅经 legacy_ts_adapter） | 1 | ✅ v1.2.0 |
| P0 | track_id=-1 行不得写入轨迹 CSV（未关联检出保留 dets 层） | 3 | ✅ v1.2.0 |
| P0 | 输出 frame_status.csv（解码/推理失败显式标 invalid，禁止静默 break） | 10 | ✅ v1.2.0 |
| P1 | 追加绑定列 camera_id / image_width / image_height / coordinate_system | 6–8 | ✅ v1.2.0（camera_id 无真实绑定=unbound 列省略，禁虚构） |
| P1 | summary JSON 保留全精度 fps（已具备，确认不取整） | 2、11 | ✅ v1.2.0（FPS 硬校验，禁静默 30fps） |
| P2 | quality_status 实现真实语义或删除 | 9 | ✅ v1.2.0（已删除） |

## 六、消费端整改项（黄，已完成）

- `load_tracks` 硬校验：缺 `timestamp_s` 列 / 旧 `ts` 名 → ValueError（修复
  静默置 0 缺陷）；track_id < 1（含 -1 哨兵与 0 保留值）→ ValueError；
  frame_id < 0 → ValueError；绑定列**部分行缺失** → ValueError（复审三.5，
  整列缺失仍合法）；整数参数（含 run 元数据 n_frames、compute n_frames、
  DynamicConfig 全参数）禁止静默截断，非整数/布尔显式拒绝（复审三.4）。
- `load_run_metadata`：run/summary JSON 消费端入口（fps/n_frames 必需并校验，
  session_id / detected_persons / tracked_persons 可选校验）。
- 标定 `session_id` 透传到 `quality["calibration_session"]`。
- 回归/联调测试 `code/tests/test_rq2_rq3_contract.py`（14 例）：旧 ts 名拒绝、
  缺列拒绝、-1 拒绝、0 拒绝、负 frame_id 拒绝、正常运动消费、跨界 confirmed
  分类、异常时间戳降级、同帧重复身份去重、空场/缺失帧零值与 None 区分、分辨率
  绑定不匹配物理 None、run 元数据五分支、session 透传两分支、
  detected≠tracked 口径标注。全部通过；v0.2 14 例、v1 48 例、动态 21 例无回归。

## 七、验收状态

- [x] 接口契约文档与差异表（v1.1）
- [x] 消费端硬校验与合成联调测试（16 例：14 基线 + 绑定部分行缺失拒绝 +
      整数参数禁静默截断）
- [x] 三层数据语义区分（§4.0：原始检测 / 有效身份轨迹 / 逐帧质量状态；
      缺失帧 / 推理失败 / 有效空场 / 跟踪未确认四态独立）
- [x] §4.6 口径双方确认（2026-11-28：数量比语义，关联覆盖率指标待证据）
- [x] §4.7 双数据源口径双方确认（2026-11-28：检测框→区域人数/物理密度，
      轨迹→速度/方向/流量/停留；两套人数分列保留；**CSI 最终输入口径与
      质量阈值未冻结，不宣布双数据源实际消费完成**）
- [x] quality_status 真实语义（生产端 P2：已删除该列，消费端不依赖）
- [x] 生产端整改完成（`rq3_video_eval v1.2.1`，PR #16，统筹复审 §一
      十项 + PR #16 二轮复审 P0×3/P1×4 全部落地；接口测试
      `test_rq3_video_eval_v11.py` 15 组全绿（含真实视频冒烟）+
      缺陷注入 33 项全部检出 + PR #11 校验器/格式测试迁移
      `test_rq3_track_contract_format.py` 22 例全绿）
- [x] 独立校验器 v1.3 与生产端共享异常帧语义（P0）：missing/invalid 帧
      count_curve 空值合法、dets/tracks 失败帧无残留行；正式模式缺必需
      文件硬失败，`--legacy-compat` 保留历史 WARN；跨文件对账（帧归属/
      逐帧行数/三文件时间戳 == frame_id/fps/绑定列与 summary 一致/
      未标定禁物理指标）全部实现并经缺陷注入验证
- [x] 整改后真实视频轨迹样本交付（三模型全片 1313 帧，
      `code/outputs/exp_rq3_video_eval_v1_2_sample/`，逐文件 SHA-256
      manifest + 来源/授权/未标定/GT=UNAVAILABLE 声明；历史产物保留未动）
- [x] 整改后真实样本消费端验证（2026-11-28 黄完成并签认，PR #17 `f4395255`
      已合并 main；签认原文见下方" v1.2 最终样本正式联合验收"条目）
- [x] **v1.2 最终样本正式联合验收（黄签认原文，2026-11-28，PR #17
      `f4395255` 已合并 main，签认时 PR #16 HEAD `4788ceb8`，样本
      exp_rq3_video_eval_v1_2_sample）**：
  - manifest 24 条 blob 级 SHA-256 全部一致（git archive 解包的 README 行尾
    差异为伪影，blob 级为权威口径）；
  - E0 / E4a 大型轨迹完整本地复核：行数与登记一致（14434 / 10546）、轨迹数
    与 summary 一致（513 / 424）、轨迹内时间戳单调、绑定列结构完整；
  - 合法 missing / invalid 帧状态消费测试与真实空场消费测试通过（注入
    missing 10–19、invalid 500–509 → dropped_invalid_frame_rows=91 正常消费；
    空 tracks + 全 valid → 1313 帧行、占用全零、物理全 None、flow 全零）；
  - 双数据源对照在交付像素下标 ROI 与连续坐标全幅 ROI 两种口径下均完成并
    保留（§4.7.2），正式口径以连续 ROI 为准，三模型修正后区外比例均为 0，
    全局对账与登记值完全一致；
  - 检测层与轨迹层使用相同 ROI、落脚点、帧状态及时间基（same_basis_confirmation
    四键均为 true）。
- [x] 接口冻结范围签认（黄）：正式冻结范围限于**固定帧率离线视频**消费；
      实时相机及变帧率消费保证不在本次冻结范围内。
- [x] §4.6 覆盖率口径双方共同确认（2026-11-28 最终裁定固化：关联覆盖率指标
      未实现；track_obs_to_det_ratio 仅为轨迹观测数/检出数，不宣称为实际关联
      覆盖率——见 v1.2.2 记录）
- [x] §4.7 双数据源口径双方共同确认（2026-11-28 最终裁定固化：检测数统计
      人数/密度为建议口径，轨迹人数保留为对照，两套人数分别记录；正式双数据源
      指标实现归 RQ2 第三批——见 v1.2.2 记录）
- [x] quality_status 真实语义（生产端 P2 整改项已完成：该列自 v1.2.0 删除，
      帧质量统一由 frame_status 及独立质量信息表达，消费端不依赖）
- [x] 整改后真实视频轨迹样本消费测试（2026-11-28 完成，PR #13 样本
      exp_rq3_video_eval_v1_1_sample：三模型契约硬校验通过、质量零异常、
      未标定物理指标全 None；区域级双数据源对照见 §4.7.1。联合验收冻结
      前不宣布接口联调全部完成）

## 八、交付安排与变更范围（2026-11-27 裁定更新）

原“接口 PR 优先、第二批B随后”的计划已被复审裁定取代：**接口契约与消费端
整改全部随第二批B PR #10 交付，不拆独立接口 PR**。接口分支
`rq2/rq2-rq3-track-contract`（`97a2ec9`）已推送远端供邓的 Agent 读取源码与
完整契约，不创建面向 main 的 PR。

v1.0 → v1.1 变更范围与上下游兼容性：

| 变更 | 性质 | 对生产端影响 | 兼容性 |
|---|---|---|---|
| track_id 范围收紧为 ≥ 1（0 拒绝） | 消费端硬校验增强 | 生产端本就不得输出 -1/0（§五 P0），无新增约束 | 合法数据（≥1）不受影响 |
| `load_run_metadata` 新入口 | 纯新增 | 无需变更；summary 增配可选字段即可启用 | 完全向后兼容 |
| `session_id`（标定/元数据可选字段） | 纯新增透传 | 可选 | 完全向后兼容 |
| §4.6 覆盖率口径 | 文档新增，指标未实现 | 待共同确认 | 不影响现有数据流 |
| 动态指标遵守本契约（复审 §4.5） | 约束性 | 无 | — |

### v1.2 交付记录（2026-11-28 统筹复审）

- PR #13 方向被接受为最终视频生产端收敛方向；因旧 PR #13 已先行合并
  不可重开，由 **PR #16** 接替（分支 `rq3/video-eval-contract-v1.1`）。
  **Base 显式确认**：`rq2/zone-metrics-v1-dynamic` @ `1d54ffca`（PR #10
  当前 HEAD，包含复审裁定基线 `3fe1965f`；**非自动重定基假设**；PR #10
  合并 main 后须再次显式确认 PR #16 的 base/HEAD/Tree/diff 并人工 rebase）；
  PR #11 停止独立合并，其校验器与格式测试有效部分已迁移入 PR #16
  （`rq3_track_contract_check.py` v1.2 + `test_rq3_track_contract_format.py`
  12 例）。
- CI：保留 PR #10/#12/#13 全部有效测试（8 个既有 job + 新增
  `rq3-video-contract-v11` 与迁移的 `rq3-track-contract`，**共 10 job**；
  此前文档/PR 中"11 job"系误记，以此为准）。
- 授权：轨迹衍生数据经负责人确认允许团队仓库共享（2026-11-28 裁定，
  公开仓库保留样本）；视频本体不入库。**公开共享范围**（团队共享 vs
  公开发布）待负责人及夏、黄确认前，不新增公开真实样本；未来公开版本
  以 source_id + 文件名 + SHA-256 替代 manifest/summary 中的绝对本地路径。
- GT=UNAVAILABLE / MAE=N/A：P0 火把节视频人工计数正式取消；后续定量
  评价采用受控采集数据（新来源先登记
  `code/records/video_source_registry.json` 再运行）。

### v1.2.1 二轮整改记录（2026-11-28 PR #16 复审 ADJUST WITH PARTIAL ACCEPTANCE）

- **校验器异常帧语义（P0）**：`rq3_track_contract_check.py` v1.3——
  missing/invalid 帧 count_curve 空值合法（修复 int("") 误杀）；
  与生产端 `validate_model_dir` 共享契约语义、保持独立实现。
- **完整跨文件对账（P0）**：dets/tracks 行必须属于 valid 帧且在
  n_frames 范围内；逐帧行数与 count_curve 一致；固定帧率时间基三文件
  时间戳 == frame_id/fps；绑定列与 summary 双向一致；未标定禁物理指标；
  正式模式缺必需文件硬失败，`--legacy-compat` 为历史兼容模式。
- **帧状态与运行完整性（P0）**：合并帧状态禁止对缺记录模型默认 valid
  （覆盖缺口硬失败）；完整运行/冒烟截断/实际失败分别表达（run_mode +
  互斥计数：捕获 + 推理失败 + 钩子未触发 + 钩子重复触发 + 时间戳非法
  == 推理尝试数）；钩子重复触发单独计数且捕获剔除；钩子触发后跟踪
  异常的孤儿捕获剔除，禁止重复记账。
- **P1**：model.track 的 rect 行为与 letterbox 后实际输入张量形状
  落 run_summary 留证（input_shapes_observed / processing.rect），
  **P0 视频结果不得直接解释为固定 1280 方形板端输入的等价验证**；
  acquisition 时间基（CAP_PROP_POS_MSEC）逐帧严格递增/非全零硬校验，
  仅作待核验离线来源时间轴，真实相机采集时间戳由板端集成线验证；
  输出目录防默认覆盖（已冻结目录须另选 --outdir 或显式 --force）；
  n_unassigned/unassigned_dets 明确为算术差（nd-nt），非逐框身份关联
  证明。
- **回归**：正常样本不因校验器整改重跑（二轮裁定）；新校验器正式模式
  对既有 v1.2 全量样本三模型目录 0 ERROR 通过。

### v1.2.2 最终裁定记录（2026-11-28 PR #16 三轮整改复审 ACCEPT WITH SCOPE）

- **消费端正式签认（PR #17，HEAD `f4395255`，已合并 main，merge SHA
  `a4f3e0f5`）**：黄已完成 v1.2 样本 24 文件 SHA-256 核验、E0/E4a 大文件
  完整复核、missing/invalid 与真实空场消费测试、连续 ROI 区域复算、
  固定帧率离线接口消费签认。§七 消费端验证项正式关闭，不再要求重复。
- **rect 作用域修正**：`input_evidence()` 在各模型 `run_model()` 作用域内
  逐模型记录实际 rect 与输入张量 shape（rect_status recorded/unknown
  显式表达）；冒烟断言校验实际值、模型对应与 stride 对齐；16 组生产端
  测试（含真实视频冒烟）全绿。v1.2 样本保持 v1.2.0 原版本身份未重新生成。
- **ROI 边界规则对齐（roi_v2.1）**：共享边界正式采用**先声明先赢**规则，
  与消费端 `zone_metrics_v1.assign_zone_v1` 现有实现及测试一致（x=1920
  归 west_open）；`coordinate_system` 沿用 `image_px_top_left_y_down`，
  连续坐标范围 [0,W]×[0,H] 仅作独立几何说明。原始 v1.2 样本及 manifest
  保持不变；roi_v2.1 独立登记于
  `code/outputs/exp_rq3_video_eval_v1_2_roi_v2/`。
- **§4.6 正式裁定**：`track_obs_to_det_ratio` = 轨迹观测数/检出数（数量比），
  非严格身份关联率或真实召回率；实际关联指标暂缓。
- **§4.7 正式裁定**：检测框用于区域人数及物理密度，有效身份轨迹用于
  速度、方向、流量、停留，两套人数分别保留；正式双数据源指标实现归
  RQ2 第三批，不宣称现有全部计算路径已经实现；CSI 最终输入口径与
  质量阈值仍未冻结。
- **quality_status 正式删除**：从当前接口删除（v1.2.0 已移除该列），
  帧质量统一由 frame_status 及独立质量信息表达；此项关闭，
  不再保留为未解决 P2。
- **最终冻结范围**：固定帧率离线视频接口；实时相机及变帧率时间轴由
  后续板端集成专项验收。公开数据授权未确认前不得新增公开真实数据。

确认状态：本文档 v1.2 消费端部分为黄的实施（v1.1 + 1d54ffca 的
§4.6.1/§4.7.1 实测回填，PR #16 未改动消费端代码）；§4.6/§4.7 口径
2026-11-28 双方确认并经最终裁定固化（v1.2.2）；v1.1 与 v1.2 样本真实消费
测试黄均已完成并正式签认（PR #17 `f4395255` 已合并 main）。联合验收记录见
`docs/RQ2_RQ3联合验收记录_v1.2.md`（最终收尾版，黄签认已完成，
负责人公开共享范围确认仍 PENDING）。

# 项目交接手册 · Handoff

**项目：面向快速部署场景的人群视觉感知与状态评估系统**

版本：2026-12-24 / 交接快照 v3.35（#30 W2限定复审 ADJUST / #33 P0.5授权保持 / P1 HOLD）  
用途：项目负责人更换对话窗口、Agent 接手任务、成员协作与独立复审。  
仓库：https://github.com/Onesummer-D/crowd-vision-state-assessment

> 本文是工程交接入口，不替代申报书、阶段规划、正式接口与实验原始记录。仓库当前公开；本手册只保留工作职责和可公开的工程信息，不包含个人联系方式、密钥、私有本地路径或原始受限数据。sample04 公开授权已由负责人确认、Agent 4 依据 PR #16 最终评论登记于正式台账（main 3398d4aa）；该登记不外推至未来采集数据，原视频外部 AI 使用限制仍有效。任何新对话应先刷新远端状态，禁止把本快照中的旧 SHA 或旧 PR 状态当作实时事实。

## 0. 新对话接续指令

将本文交给新的审查对话，并附上最新 Agent 汇报：

```text
你是本项目的独立技术审查与统筹协调助手。阅读仓库根目录 handoff.md、
README.md、PROGRESS.md、docs/阶段规划.md、候选模型登记，以及本轮相关 PR
和实际源码。首先核验最新 main、PR HEAD/Tree/Base、真实 diff、CI job 及
实验产物；区分已合并、分支交付、Agent 自述、待验收与历史口径。
按 ACCEPT / ADJUST / HOLD 或 ACCEPT WITH SCOPE 裁定，明确可继续的工作、
不可越过的检查点、跨 Agent 影响和面向下一步的可复制指令。
保持现有研究目标、五阶段规划与实验冻结纪律；不反复布置已经完成的工作，
不依据聊天汇报直接宣布通过，不默认替负责人合并业务 PR。
每次完成与项目工作进度有关的复审后，必须在本轮同步更新仓库 handoff.md，
核验最新 main 后只提交交接文档，回读远端并报告 commit、变更范围和 CI 状态；
遇到并发冲突或权限限制必须说明，不宣称未实际完成的写入。
```

优先读取本文第 2 节当前基线、第 3 节角色与第 4 节待办；第 8 节是每次复审必须执行的检查单。收到多个 Agent 汇报时先按 PR、分支和实际 HEAD 去重；同一 Agent 的称呼不稳定时以任务职责和文件所有权识别。

## 1. 研究目标与方法边界

项目由四名学生成员协同完成，导师提供研究指导。正式申报书及经团队确认的设计是最高依据；本手册记录的是后续已形成的执行决策。尚未逐页重新核验申报书的内容，以原件为准，不能从本手册反推申报书原文。

| 研究问题 | 核心任务 | 对应成果 |
| --- | --- | --- |
| RQ1 | 单摄像头轻量检测、遮挡/低照度/外观域偏移适配、跟踪验证 | C1 方法与报告 |
| RQ2 | 区域人数/密度、速度、流量、方向、逆向、滞留及可解释 CSI | C1、C3 |
| RQ3 | RK3588 单节点、便携安装、离线本地 Web、供电与稳定性 | C2 边缘节点、C3 系统 |

方法边界：

- RQ1 使用 YOLOv8n 轻量检测和 ByteTrack；对照实验强调固定预算、单一变量、同口径，保留负结果。外观域偏移（含民族服饰等）为阶段五待验证事项。
- RQ2 使用近似共面地面、落脚点、多边形 ROI 和单应性；开放区域/通行区域及瓶颈属性分开，区域类型与运行阶段决定参考体系。无真实标定不得产出物理密度或绝对速度。
- CSI 拟将各指标映射为 INMV 0–100，使用有效指标集合及等权候选方案；此前 AHP 方案不再采用。统一分值方向，保留高密度约束及非补偿机制。40/70 为候选分界点而非正式阈值，等级为正常、关注、重点关注。正式参考值、最少有效指标条件、更新周期及质量门控需验证；质量不足时仅展示可用指标或不可评估，不自动判断正常。10 秒窗口/3-out-of-3 为候选确认策略，高密度即时关注需建立在有效计算和正式规则上。
- CSI 正式效度采用独立参考样本及盲评，计划 3–4 名评估者，候选 Fleiss Kappa；管理人员反馈及有序等级 Spearman 可作为补充，不能替代独立效度验证。
- RQ3 本地数据库与局域网/热点离线访问为主，4G 可选；30 分钟为阶段二台架出口，最终至少 2 小时连续运行；约 10 分钟部署为待验证候选目标，参考状态采样耗时单列。
- 系统仅提供人群状态辅助观察、可解释提示及人工确认的管理建议。无证据时不得宣称事故预测、自动控制、极端密集场景可靠计数或已实现实际硬件吞吐。

## 2. 精确交接基线

以下为 2026-12-19 本轮刷新快照（本次 handoff 更新提交前）。后续对话先刷新远端，不能将本表当永久实时基线。

| 项 | HEAD / 状态 | 下一步 |
| --- | --- | --- |
| main（本文更新前） | `d1317763afcd673c3a1b500dec1e50f602fa779f`；Tree `4b7ebe21567cd8f149e045361d96929860f7d751` | handoff v3.34；CI51374192674 13/13 success；本次仅更新handoff |
| [PR #18](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/18) CSI 工程设计 | HEAD `e01b0258a1642ce121c47fcad9cd8470c6f5dab7`；Tree `5fef0c963df8df8693d445c62e27d39c33bb35d6`；Base `5f8b9c67027e70cf272e7613b6de5fc33f075b8c` | ACCEPT，已合并 `fe720efc399661fd5a90f2bd09ae1821965b4002`；[CI 46217701366](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/46217701366) 10/10；5 文档，设计入库不等于参数或效度冻结 |
| [PR #19](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/19) M1 联合消费 | HEAD `d7587bb3b72a1735c5c5a5b7174d3b0fc81d9236`；Tree `0bd00b98858a0d41a77182354fa68a99ce3dda25`；Base `9f51b14d7c5b357173337a1e971d06972fc3b104`；merge `abfe39ea0b26f7cd6def60dd167ce58a8f62411b` | ACCEPT / CLOSED；[CI 46282508876](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/46282508876) 12/12；50 文件；终审 manifest 分类、单模型文件保护、空场窗口原因码及反例已入库；真实物理精度待实测 |
| [PR #20](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/20) Web 草案 v0.2 | HEAD `a82ba7c62c2e6e03c497d5d3503129befd0f2fad`；Tree `072eda04ef20f1e24a3e6eef07719765fe7b4661`；Base `fe720efc399661fd5a90f2bd09ae1821965b4002`；merge `00328b921d1f65aa2faff350fe812d5dc2fad922` | ACCEPT WITH SCOPE；2文档已入库；2026-12-15邓接手夏的Web工作，原协作对象变更为邓/黄，v0.2仍未冻结，仓库尚无Web实现目录 |
| [PR #21](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/21) M2/M4 规则表 v3 | HEAD `d977c0939803ca5668fc0ecef7fa022b6f5f1fdf`；Tree `d2fb59cb5cd13b36d2eadc668c80369f44206bd2`；Base `abfe39ea0b26f7cd6def60dd167ce58a8f62411b`；merge `af457b30e61d1aaf211d549738b5755c043f53a4` | ACCEPT WITH SCOPE，已合并；[CI 46282814974](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/46282814974) 12/12；4 文档；规则残余矛盾随 #22 限定修正，正式方法仍待会签 |
| [PR #22](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/22) M2/M4 实现 | HEAD `6c3be1c0bdea187aaee2da6fb80415783ce9fc21`；Tree `9b4f1fe9f33ca875035282126ddadf4490e2c92e`；Base `28ddb672cfe6e0ffcb4d71fb4894964eb579f260`；merge `c32280f1d651eedf481b87fb9e7d68b6a4f04284` | ACCEPT WITH SCOPE / CLOSED；[PR CI 46663309623](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/46663309623) 与 push 46663298793 各13/13；42 文件，三组限定收尾入库；[交付评论](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/22#issuecomment-7314072833) 已核验，正式评分未放行 |
| [PR #23](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/23) CSI 方法会签 v4 | HEAD `f00fc2ce482936593260742fe64a2fee82cfac17`；Tree `f4a72c7156dade6b1db8e12b48d6204a6f3a0543`；原 Base `60ed4f5a62dcba1e7f00ba291a69f9cc7f4fc84b`；merge `5f648eee41ae26864b572d3ce705dfd708bc883e`（父提交 7e790260 / f00fc2ce） | ACCEPT/CLOSED；实际 main 增量仅会签文档 +445；文档 blob 3968473732161e08aa7b5d70592491d9b7ef00a8、handoff v2.4 blob 660676643e3f15c87f8066cd25548cc2489c629f 均与合并前一致；合并后13/13；不再返工 |
| [PR #24](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/24) M3 第一批 | HEAD `50ced2c97b18170a67c424adb01e5f8d60b5a19f`；Tree `84e67f289471f87cd3ce287305ef3bec8f243bdc`；Base `58db3cfe9f7988bc648e0eda8fb63666f765796f`；merge `8f8d4cf8b871f67a4b7bfde317e1bd5b89bc60a8` | ACCEPT/CLOSED（候选四域范围）；最后两文件增量源码+15/-4、测试+43；main增量3文件+1655，合并Tree与HEAD一致；PR/push 47140255261/47140241464 各13/13；main CI 47141343917 13/13；不再返工 |
| [PR #25](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/25) D7 第一批 | 最终HEAD `e797d1fe0c1985a973d4d79528ab3f3e12e610bf`；Base `e300c0ad311d8b6501a70917d4bcae0cc48bf8ea`；merge `bc650b52b59108b9a136e4c20c6f949b7a7aa2ed`；HEAD/main Tree `aa819ae4d095d0cf3c49c70500237ec75b5c172c` | ACCEPT/CLOSED（独立候选原始统计范围）；main增量3文件+1254（源码532、测试720、CI2），最终HEAD PR/push 47302053124/47302046904各13/13；main CI 47302627410 13/13；不重开D7第一批 |
| [PR #26](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/26) Web W1 | HEAD `181cbbb3c81834859c31596aeba2436a2e7a4bd0`；Tree `ea1114ddd42565186b693fb96cd094702af74d44`；Base `b89a85002655fc95e8e5506629d83c4b3976e7b9`；merge `8d8e181b35bf8421aae24dcc41485c32443568fa`；merge Tree `792d67ac1157f18f51ffc864fe32cbcc5134f7bf` | ACCEPT WITH SCOPE / CLOSED（synthetic/debug/replay静态原型）；普通双父merge 57baae0+181cbbb；main业务增量58文件+8420/-186，白名单通过；HEAD到merge仅handoff，v3.6 blob一致；[PR CI 49791243513](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/49791243513)、[push CI 49791234131](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/49791234131)、[merge CI 49798468875](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/49798468875) 各13/13；92项Vitest及29项浏览器/0外部请求为交付证据；不重复W1，W2 HOLD及接入前债务保留 |
| [PR #27](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/27) Web 接入前债务 | HEAD `812c955ca07ae6214d9da64b621c98aa3c4a4b92`；Tree `353cbc52014f06d238f1928231a93bce1b8a1c22`；Base `454af05f43ee1d53c08475e746ed36798f6604f6`；merge `4b03140e292f71a3be91599f5e0873bd83b5a9cf`；Tree `5e4099c3401be30cf3817c79a3aa5e742b34d25c` | ACCEPT WITH SCOPE / CLOSED，普通双父53e118a+812c955，main业务增量7文件+363/-39；PR HEAD→merge仅handoff，v3.10 blob一致；[PR CI 49813601604](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/49813601604)、[push CI 49813589314](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/49813589314)、[merge CI 49816145434](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/49816145434) 各13/13；102 Vitest/29浏览器为此前交付证据；W1静态原型五项债务范围通过，W2待签及真实接入验收 |
| [PR #28](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/28) RQ2候选窗口集成 | HEAD `e2743e5f80eb00efbfac8037141dc716cec76ddc`；Tree `2c23812e3dec9367fa2e5e444f320664312a459d`；Base `ccef56468178b2d7905a20fcf28f1434fc2d14df`；merge `219273719549bfa8bc02accb719c9447da476f35` | ACCEPT WITH SCOPE/CLOSED，5文件+2533/-16，PR/push/main CI 50319488331/50319480696/50448138007各13/13；M5限定实施 |
| [PR #30](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/30) Web W2 | HEAD `089bea76c814d3407ed0bd295a5b4536f49575e4`；Tree `829f4ea8203f306c22cb03057dac92692b6642ad`；merge base `e24b57374e93c2e8db69fcf3e94560003f0a8315` | ADJUST WITH PARTIAL ACCEPTANCE；Draft，84文件+15080/-56，增量66文件+1899/-726；双CI13/13无Web步骤，v3.35限定收尾 |
| [PR #31](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/31) M5候选综合评分 | Merge `992d9d941e8ee5fbd766880abde8b25b8565aabe`；Tree `dd9013e9073e111ca3491af372164b716a9b53fd`；验收HEAD `ff3d8d7533823ccd3960180ff2d646a6ce554d1c` | ACCEPT WITH SCOPE / CLOSED；3文件+1506/-0、业务blob一致；main CI 50589627998 13/13，M5实际82条PASS；C2范围限定 |
| [PR #32](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/32) M6候选等级 | Merge `67a373079443255d8c7cb33bca240601959babea`；Tree `982cab9d7de36ce6273a2ed2b33028dadc97b89c`；已验收HEAD `66b29482c07dc97c07fd6c93e5fece2d1f3c9c94` | ACCEPT WITH SCOPE · CLOSED；3文件+2210/-0，main CI50743664888 13/13、实际164 PASS；v3.31 |
| [PR #33](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/33) M7-P0证据与合同 | HEAD `06c078ba902cfc46b2881876f91dbcc3ddbbb255`；Tree `6e2ea7c7cd161748897ddf861eaf98cef79472cd`；Base `8e152855c7094a1fa401379df50ad8ad67afa178` | ACCEPT WITH SCOPE；P0证据通过，Draft待P0.5留痕；2文件+1667/-0，双CI13/13、归档P0 63 PASS；v3.34 |
| [PR #29](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/29) Web v0.3 会签文档 | HEAD `feac35d2363c2d45bd6020bb52bacedeb52bcbcc`；Tree `4bbbd4022dc260046a19cd94073f64c97c562316`；merge `c7e3f6aac681f9c8751fd4c9b75338367c90f20c`；Tree `f859653f5281fb21aac967a0cf401d2057b9d1bc` | ACCEPT WITH SCOPE / CLOSED；双父5dfc4887+feac35d2；实际两文档+360/-139，HEAD至merge仅handoff，v3.19 blob一致；[PR CI 50305504037](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/50305504037)、[push CI 50305494189](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/50305494189)、[merge CI 50308358953](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/50308358953) 各13/13；候选合同确认完成，真实M7未验收；W2开工 |
| 板端分支 | `rq3/board-integration` @ `6ccbe38ff21bc68a809bc26739de13ecb971e291`；Tree `1864be699f1d8a2d7816865b788de0027ff0a1c0`；Base 3398d4aa | ACCEPT WITH SCOPE；CI [46145319013](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/46145319013) 10/10；仅新增五份板端文档；停工待设备，两处文档待实施前修正 |
| 固定帧率离线技术冻结基线 | main 历史合并 `62a23a2e84c044d7799d1664ebf1f620319f35f6`；Tree `be6ca2c0d9eee24e53b80064ce4a029450e2aeab` | [CI 46140212109](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/46140212109) 10/10；生产端 v1.2.1、校验器 v1.3、契约文档 v1.2.2、roi_v2.1 |
| [PR #10](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/10) 第二批B | HEAD `a5b7838dbba0395ef87b81c3e068c94cb50f62fd`；Tree `8550b01f569ecbc0f3298fb2a849c684ab64d08f`；Base 952add5 | ACCEPT；merge `3f133cd9f4b0758f72cd328333921bf5c057196b`；历史 CI [46130159324](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/46130159324) 8/8 |
| [PR #17](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/17) 黄签认 | HEAD `f43952559ca6233502864518df335bedc199c80e`；Tree `8240dd34161644efec6dcd00d734ce36056a3800`；Base 3f133cd9 | ACCEPT；merge `a4f3e0f50c00879468e8f3bf5f6a0f51d36eeef0`；[CI 46130711788](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/46130711788) 8/8 |
| [PR #16](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/16) 生产端收敛 | HEAD `0b8704c96ad673512f7373bbbfa2efab43bef115`；Tree be6ca2c0；Base a4f3e0f5 | ACCEPT WITH SCOPE / CLOSED；merge 62a23a2e；[CI 46139132467](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/46139132467) 10/10 |
| [PR #15](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/15) 采集文档 | HEAD `ece35007c033a6c4b98f82e3dc48de7803aa244b`；Tree `75c233851a576e50219217ff390d091599101b32`；Base 4346339c | ACCEPT；merge `77612e9de39ec516f0006a275d860e0462498bc3`；[CI 46126253908](https://github.com/Onesummer-D/crowd-vision-state-assessment/actions/runs/46126253908) 6/6 |

本轮独立刷新main与#28精确HEAD/Tree/Base/父/累计及末次实际diff、双CI各13 job及csi-rules实际集成/既有步骤、v3.20 CI；核读GA/GB源码、测试断言及终审评论7844006231。zone_cfgs快照结构及摘要重算、D7实际窗口/可信标记/目标窗口三方校验符合v3.15两项门槛，最终ACCEPT WITH SCOPE，不再追加整改。旧HEAD到新HEAD的全量差异还含已合并#29两文档及handoff同步，末次父到HEAD业务3文件+74/-3；与main三文件blob一致。未独立本机复跑、未改业务或合并；open PR仅#28，W2原授权不变。

main 与 #22 最终 HEAD Tree 完全一致，merge 的两父提交为 28ddb672 与 6c3be1c0；实际 Base→HEAD diff 42 文件，含 handoff 冲突收敛，未改 RQ3 生产端或第二批B核心。PR 与 main 各13/13 job success，逐项核验 csi-rules 的 M2/M4/联合接线三步成功；push 套件 success，不累加为单次测试数量。

合并后独立核验关键源码、测试及 CI：D7 保守缺失与按区离线诊断、原始范围/候选单位与标注、规则版本 v3.1、共享窗口规范化、ROI 配置对账、低覆盖资格剥夺均已入库；S6 为合成无标定样本。共享参数入口已存在，但 adapter/gate 仍由调用方传参，正式集成前应由唯一实际配置驱动并加不一致反例，不重开已结项 #22。黄的本地51项专项及全量测试为提交证据，本轮未独立本地复跑、未重复 CSV/GPU 推理；申报书原件、真实标定、实板待核验。

授权：main 的 video_source_registry.json、联合验收及契约已同步 sample04 视频与其已交付衍生数据团队共享及公开发布范围，依据 PR #16 评论 7238610241，原始视频本体仍不入库，外部 AI 限制继续有效，未来新来源单独登记。授权台账一致性已核验，不将登记等同独立法律权利证明。运行格式 v1.2、生产端软件 v1.2.1 与文档 v1.2.2 区分，历史样本保持身份。

## 3. 成员与 Agent 分工

人员名字使用任务沟通中的姓氏标识。Agent 是可切换的执行会话，按职责和分支识别，不虚构固定的机器人账户。

### 3.1 四名成员

| 角色 | 长期定位 | 当前任务及下一步 |
| --- | --- | --- |
| 邓（负责人） | 全局规划、RQ1、RQ3集成、Web应用当前负责人、独立审查协调 | #30 W2限定整改；W3/W4 HOLD；实验准备并行 |
| 黄（RQ2） | 区域指标、CSI、M7数据输出与Web数据契约 | #28/#31/#32已结项；#33 M7-P0通过，P0.5限定留痕授权；P1 HOLD |
| 陈（硬件） | 设备规格与兼容性、相机、真实标定、板端运行环境 | 夏采购已由负责人确认完成；陈的具体板型、相机、实际到货、点亮/NPU/Runtime仍待证据；到货后按原A1检查点、地面标定及独立核验、完整I/O契约、时延功耗持续运行测试执行 |
| 夏（系统与数据） | 采购执行、台账/授权、场地及系统测试协助 | 负责人2026-12-15确认其硬件采购已OK；保留订单/发票/物流及到货台账、数据许可/知情同意和现场记录职责；Web开发暂交邓，不再并行开发重复前端 |

导师提供研究指导及方法校准，不替代团队实际验收；中期/结项时间以学院通知为准。受控采集任务已调整为邓负责，黄不再承担 P0 全画面人工计数。

### 3.2 当前执行 Agent（编号与职责映射）

| Agent/工作线 | 唯一职责与可写范围 | 当前状态 | 禁区与下一检查点 |
| --- | --- | --- | --- |
| A1 / A：板端与证据链（原 #12/#14） | RKNN 环境、板端分支、设备侧代码及手册 | ACCEPT WITH SCOPE，`6ccbe38f` 五份文档；暂停 | 设备型号/到货后同步届时 main，修正区域配置目录及 count_curve 六列，再实施 M1–M8 板端链路；不反复同步、不虚构性能 |
| A2 / B：历史校验 | 历史校验、独立复核 | CLOSED，备用 | 不另写校验器；系统独立测试待明确对象及放行 |
| A3 / C：文档与采集方案（#15） | 采集方案、研究材料 | ACCEPT，暂停 | 不重写采集方案；后续报告/可视化待放行 |
| A4 / D：原唯一生产端（#16） | 生产端源码、校验器、来源登记 | ACCEPT / CLOSED，授权台账已入 main 3398d4aa | 不另建板端线或重复整改；仅出现明确生产端缺陷再恢复 |
| 黄的 Agent（M7） | RQ2 CSI与M7数据契约 | #33 ACCEPT WITH SCOPE（P0）；P0.5授权 | 仅integration两键+原P0测试/文档，P1 HOLD，旧stash保留 |
| Web Agent（W2） | code/web只读服务及前端 | #30 ADJUST WITH PARTIAL ACCEPTANCE | v3.35仅残留合同/修订/空态与身份反例，先同步main；W3/W4 HOLD |
| RQ1 历史训练 Agent | 训练/数据/评价、候选登记及报告 | 五模型集中训练已收尾 | 仅证据修复及后续正式评价，E4-b 暂缓/E3 搁置，不擅自重训或开启 test |
| 陈/夏执行 Agent（如启用） | 硬件/标定、授权/台账、测试协助 | 夏采购完成（负责人确认），板端到货/验收待反馈 | 陈核实实际硬件身份及A1启动条件；夏补台账/授权/测试协助，不再承担当前Web编码，不跨线改核心计算 |

一个核心文件只有一个当前维护者。A1 为板端分支维护者，黄维护 RQ2 消费与区域语义，A4 当前停工。共享 CI/PROGRESS 保留并集。审查助手独立核验，负责人批准业务 PR 合并和关键方案。不要为了让 Agent 持续运行而制造重复任务。

## 4. 立即执行的指令与合并队列

当前#18–#29（含#28）及#31/#32均已合并；#30 W2按v3.35限定收尾，M6 CLOSED，#33 M7-P0证据通过、P0.5按v3.34限定留痕，P1/M8及W3/W4 HOLD。夏采购完成，A1到货待核验，A4结项、A2/A3备用。板端M1–M8与CSI M1–M9不同。

### 4.1 项目负责人

1. 不再要求重做 #10/#16/#17、ROI、哈希或因果性实验。技术冻结基线见第 2 节；本次 handoff 提交后以实际最新 main 为准。
2. #19/#22/#23/#24/#25/#26/#27/#28/#29/#31/#32已结项，不重复派工；黄按v3.34执行#33 P0.5，Web#30按v3.35限定收尾，M7-P1/M8/W3/W4 HOLD，D2/D5 pending，正式许可false。
3. A1停在设备等待点，A2/A3备用，A4关闭。夏采购完成（12-15负责人确认），不重复要求选购；核实陈板卡/相机及实际SKU、订单、到货、发票、实物验收记录；负责人组织预采集与知情同意，正式采集按#15执行。
4. sample04授权留痕已完成，未来采集另行授权，原视频不得提交外部AI。Web当前由邓负责，黄提供结果数据契约及未来M7输出；接口草案双方确认后才做业务stub。
5. 无 GPU 租赁或新训练需求。M1 CSV、合成用例、CSI 设计及 Web 普通电脑即可；正式受控推理与独立测试按实际算力安排。
6. 阶段I尚未整体结束：M1/M2/M4、会签、M3第一批及D7独立统计入库，夏采购完成；Web W0/W1已结项，候选链路、后续评分、W2本地只读服务及实际硬件验收仍有缺口。
7. **负责人长期要求：每次工作进度复审完成后，同一轮更新 main 的 handoff.md 并回读核验。** 使用当前 main 精确基线、仅变更交接文件，记录实际 commit/diff/CI；若并发或权限阻塞，报告未完成，不擅自覆盖其他 Agent 修改。PR #18 及其他业务 PR 不由审查助手擅自合并。

### 4.2 给黄及其 Agent：第三批 CSI / 方法会签准备

#19 M1 ACCEPT/CLOSED，#21已入库，#22 ACCEPT WITH SCOPE/CLOSED，#23/#24/#25 ACCEPT/CLOSED（#25仅独立候选原始统计）。本轮核验#25最终合并与三套13/13 CI，缺参、空行、身份过滤前检查、坏ts标记排除、截断断段及未舍入/稳定中位数相关修正和测试；跨区证据全局时间基仍依赖调用方已验证前提，正式绑定与性能另验。未本地重跑全仓或真实实验。原#25条件任务结束，下一批按本轮双线授权执行。

**#23 v2→v3 历史限定方法修订（主体已完成，保留审查依据，非重复派工；审查建议尚非负责人签认）**：
- D8：首轮选择诊断拓扑 C 为建议，趋势实际参与 D3 增长及独立解释，并在 P1–P6 比较有/无趋势增益；不能宣称三个拓扑皆与申报书无冲突。D1–D7 共七域，D8 若独立为第八域，删除 D9/第九域；4 是候选最少有效域数，不是固定分母。当前 _trend_dict 为 mean_occupancy 人/min，D3 是 N_stag 差分 人/s；同源/相关不等同同一信息，不能把实际 occupancy slope 冒称 N_stag slope。
- D3：建议成分分别归一化、域内等权候选、缺一则 missing（可选单成分仅诊断，默认不评分）；写明高滞留人数且负增长不能被平均掩盖，机制2需保留成分证据/待标定非补偿规则；第一窗、前窗不可用、量纲、参考界及负增长反例。不能把 0–100 合成标量直接塞入现有原始单位门控形成 M3/M4 循环。
- 方向：D1 missing 触发机制1而非2；D2 总通行流量在各阶段均不能仅因大判风险，按稳定阶段基准与占用/进出/通行能力解释，缺参考或无法区分时 pending/missing；D4 优先阶段参考，mu>0、来源/准入/版本、稳定观演/排队/空场分流，低速不普遍等于异常；D5 低 R 只表方向分散，不能判逆行/冲突，构造对向和随机同R、同向高R反例，不能以 signoff 布尔替代定义；D6 仅合法主方向 corridor，正常双向通行策略待签；矩阵完整覆盖 entry/live/exit、区域用途及瓶颈优先，D3/D7 circulation 诊断例外按现行 M2。Fruin 仅经核验候选高密度约束，P10/P90 只能开发集候选参考而非真实风险边界；冻结数据隔离、阶段参考不足、mu=0、L=U、空场及分母变化的规则。
- D7：附录 D 的帧数误作秒、同窗时长超窗，修为时间戳/固定fps转换；候选用截至窗末仍在区域且有可靠前缀的全部可观测驻留者，包含跨窗/进入前已在场的下界，区分已离场、lost/estimated、重新出现、未知进入、覆盖/独立样本数；前缀同而未来不同反例，声明右删失/下界统计不等于完整停留中位数。会签前恒 missing。
- 三机制：建议按申报书保留基础 CSI 与约束后 CSI 分列；机制2是可靠异常的候选 CSI 下限映射（证据在 M4/M3，聚合后 M5，普通确认 M6），不是仅等级升级；实际 gate 在关键缺失判定前计算机制2/3，仍可能记录另一可靠关键域证据，机制1禁止 CSI/等级但不等于所有证据不触发。现 gate 只取首个机制2、严格 >/<，density_hint 在关键缺失分支另列而非所有合格密度/不足域情形；正式集成验收多异常最大下限、阈值等号统一、全局标定/覆盖/故障无提示 vs 局部缺失且密度独立可靠可提示，禁止绕过全局质量，区分提示与等级，保持候选关闭；仅记录差距，不回改 #22。
- 交付后负责人会签才可进入独立实现放行审查；不冻结参数、不自动放行 M3/M5/M6/M7。受控实验按申报书保留 Macro-F1/加权 Kappa（系统与参考等级）、独立评审者一致性另计、事件级误提示/漏提示/响应时延；不以 CI 证明方法效度。

**#23 v3 终审与负责人已确认的候选方法（对话确认已登记，PR 签认回填待办；不授权实现）**：
- 材料通过，五组主要修订已落实；不再单独要求全面 v4。以下残余口径以实际签认后同一 PR 最小更正闭环。D8 选 C 为首轮候选（mean_occupancy 趋势诊断，D3 保留增长，开发/初校比较 A/B/C 增益，独立验收前冻结），不宣称三方案天然均无申报书冲突。最少有效域数候选是整数4，|V|/|A| 为覆盖信息而非当前比例判定；聚合分母为 V 上权重和。
- D3 分别归一化、域内等权、缺一 missing；成分级原始单位异常证据独立保留，非补偿下限作用于 CSI；M4 原始资格→M3 归一化→M5，归一化参考无效时再形成最终可评分集合 V_score，重检关键域与最少有效数，不得借 M4 初步 V 假装可评分。
- 方向建议：D1 正向，D3 两成分正向，D6 仅明确单向主方向 corridor 正向（双向通道当前未支持则 D6 missing/关键缺失导致 unavailable，不改结构分母）；D4 以正常阶段参考偏离率 clip((mu-v)/mu,0,1)*100 作为候选，mu>0，参考与当前统计口径一致，稳定观演/正常排队参考准入不能照搬正常行走速度线；D2/D5 尚无可执行映射，所有未定义场景维持 pending/missing、仅诊断，不将 D2 总流量一概正向，也不通过 signoff 布尔直接放行。D3/D7 entry circulation 例外、瓶颈优先按 M2 已验收口径。Fruin/P10-P90/阶段参考分用途；P10=P90、无参考不评分。空场密度0有效、无轨迹样本缺失，整体按门控输出，不补0或强行判正常。
- D7 统计窗末确认在区且有可靠连续前缀者的可观测驻留下界中位数；跨窗仍在场每窗可计一次，同窗按轨迹去重，跨窗统计样本相关不得当独立人员；未知进入但可靠连续观测可从首次观测给明确下界（不冒充进入），lost 无窗末在场证据仅诊断/排除，不把最后在区当仍在区；estimated 排除、重现新段不跨缺口拼接。附录 D.1 30秒窗内45/88秒完整段矛盾须改为时间自洽；“在线上界”“上限约束”笔误修正，单轨迹下界非整个人群中位数单调。D7 保守缺失直到独立实现验收。
- 机制1 禁止不合格 CSI/等级；fault 或全局质量不达标无触发证据/提示；局部关键缺失可留其他可靠证据，密度自身和全局必要质量可靠且经核验才独立提示。机制2 候选 CSI_adjusted=max(base,所有适用触发下限)，原始证据与归一化证据单位分别配置，正式开关默认关闭，候选线等号显式约定；机制3 不等待普通等级确认，提示与正式等级分离。不得以候选值对真实现场输出正式等级。现有 #22 不返工，集成验收保留多触发/最大下限/等号/提示完整性与配置一致性。
- 路线：#23/#24/#25已合并结项。黄进入候选窗口集成（D7正向候选归一化、适用/质量/参考/身份绑定）；邓接手Web，先确认契约再独立原型；M5/M6/M7 HOLD，formal_scoring_permitted=false，正式CSI/参数/模型未冻结。

**M3 第一批独立实施授权（历史任务范围，#23 前置已通过，#24 正在限定整改）**：
- 白名单：新增 `code/scripts/csi_inmv.py`、`code/tests/test_csi_inmv.py`；仅在 `.github/workflows/ci.yml` 既有 csi-rules job 追加一个 stdlib 测试步骤，保留原13 job及三步。允许独立纯函数与只读测试消费，不接入生产链；不改 M1/M2/M4、adapter、dynamic、第二批B、RQ3、Web、PROGRESS、handoff、已签文档、历史产物；不实现 M5/M6/M7 或 D7 状态机。
- D1 peak_per_m2、D6 reverse_ratio 正向显式 L/U；D3 N_stag、growth_per_s 分别正向归一化再等权候选（保留成分原始值、分值、单位、参考与权重快照，不启动正式机制2）；D4 person_median_mps 阶段参考偏离率，有限 mu>0、同统计口径/空间阶段/用途及参考版本且已准入（只消费外部参考，不实现采集/准入算法）；显式参数注入，无默认正式值，不自动从本窗/验收集拟合。原始范围严格校验（D1/D4非负、D6[0,1]、N_stag非负整数、growth有限可负），None/非法类型含 bool/NaN/Inf/参考无效及单位不符结构化 missing 或 fault，不得产生评分。边界/极值运算有限安全；权重首轮等权或显式有限非负归一化且总和>0候选（缺一整体missing）。
- 纯函数可使用显式合成合格输入测试公式；若提供集合级只读接口，M4 原始 valid_set 为上界，检查 A、critical、状态、严格 scoring_eligible、not_ready、fault；绝不扩大 V，D2/D5/D7 强制 pending/missing（仍保留 A），D8 仅诊断，D6 仅显式可靠单向 corridor（主方向存在不证明单向），双向/未知不评；现行 M2 corridor D4 signoff=False 导致不就绪，不改开关、不通过测试配置伪造真实资格；归一化成功集合 V_score⊆原始V，输出缺失理由与快照，M5重检关键域/有效数量本轮仅记录或提供只读资格，不产生CSI/level。整体 fault 无分值；候选单域数学结果不代表整体可评估。
- 必测 n01–n06 及 D3 62.5/50/饱和/缺一/负增长，D4 0/低速/高于mu/缺参考/mu=0/统计口径不符，D6零/1/越界/单向vs双向、D1真实0、L=U/倒置/非有限/缺值/错误单位/布尔/配置注入；同一 raw valid_set 因缺参考缩小 V_score、原始无资格/未就绪不得恢复、D2/D5/D7/D8 不入评分；现有 M2/M4 联调与所有13 job 保留。开放区首轮最多 D1/D3/D4 三域，不能为了通过候选 min_valid_domains=4 放宽门槛；通道 D4 未就绪同理，不宣称完整CSI可算。候选测试标识明确，真实场景正式输出恒禁止。
- M3 新分支自 #23 合并后最新 main，建议 rq2/csi-inmv-v1；提交 Draft PR，报告 #23 merge SHA/Tree/CI、M3 Base/HEAD/Tree/diff、每项手算及测试命令与结果、CI及仍缺证据；停工等待独立复审，不自行合并 M3。若 #23 基线漂移、冲突、CI失败或超范围则停在前置检查点，不提前编码。

**#24 M3 上轮独立复审 ADJUST（历史整改依据，主体已完成；仅执行下列最小收尾）**：
- P0.1 集合入口资格与绑定：现 evaluate_scores L374–445 只查 raw valid_set 成员，未核对 A/critical/not_ready、原状态 status/scoring_eligible/单位，且直接复制 gate output_state；传同一 gate 与后来替换的原始状态仍可能评分。验证 gate schema（合法 output_state、列表类型、域唯一、V⊆A、critical⊆A、not_ready与V不相交）、已定义域原始状态 valid 且 strict true、单位一致；拒绝 gate/state 不一致，明确同窗/同区域/同快照调用契约，不能仅靠子集断言证明来源绑定。若上游未携带可验证身份，本轮不改上游，明确纯函数只读入口的信任前提，不宣称完整绑定已解决；测试构造已支持域 D1/D3/D4/D6 的 stale gate/状态替换、非适用、未就绪、资格false、错误单位；D2/D5 单独用例要以原V确实含域为反例仍被强制pending，D8不入分母；非适用/诊断不伪装缺失，保留 A/critical 与 raw V、V_score、raw_gate_state 区分，勿把原 computable 误称 M3 全可算；任何 fault 无分值；unavailable 可保留单域候选诊断、绝不产生CSI/level。保留 min_valid_domains=4，不打开 signoff；合成四域 fixture 显式标为非真实接线，实际 M2 open/corridor 用例不绕过现有规则。
- P0.2 数值闭包：L71–74/164–176 math.isfinite(10**400) OverflowError；L125–135 有限 L=-1.7e308,U=1.7e308,x=1.7e308 得 inf/inf→NaN，x=0 得0而非50；L179–193 容差接受权重0.5000000004+0.5，双饱和得到100.00000004。先处理端点、采用稳定比例或拒绝无法安全计算的界，确保所有成功结果/快照有限且0–100；超大int结构化拒绝，不让异常逃逸；权重统一严格合同（首轮等权，显式候选归一化并留实际使用权重，不在容差内直接使用大于1的和）；拒绝非法嵌套配置类型（bounds非dict、states域非dict、domain_context D6非dict、valid_set含不可哈希项等），不能抛非约定异常；JSON allow_nan=False可序列化。补独立反例。
- P0.3 参考身份与测试：集合入口 config_version 非空字符串且快照一致（当前可None仍评分）；D4 caliber 必须 person_median_mps，阶段 entry/live/exit，scope 字符串一致不等于统计定义合法；参考准入证据作为外部声明，不证明真实采集，显式标 candidate/synthetic，正常排队/观演/通行分别验证、参考与实际窗区域/阶段/用途一致；D6 除单向断言还需明确 corridor 与已配置主方向的上下文，不能把单字符串当全部证明；不改 M2/M4 或扩生产 schema，上游缺必要上下文则保守拒绝，真实跨窗绑定作为后续集成验收。修 D6测试L268用0.5却称1，补真实1端点、raw unit错、D4相同错误caliber、空版本、缺参考、四域真实M2边界、非法嵌套及有限数闭包。D3成分0–1与域0–100快照明确尺度。
- 白名单保持原3文件，仅同一 Draft PR #24 修复，不扩展未定义域、不实施M5–M7、不打开正式阈值或signoff，不改已签文档/上游/PROGRESS/handoff。CI 原13 job保留，新增反例与原回归全过；提交精确身份、负例前后与真实/合成区分，停工待独立复审，不自行合并。
- 后续：#24 通过后优先评估 D7 已签在线下界的独立实现授权（开放区最多三域，D7可帮助形成第四域，但须真实质量门控和验收，D2/D5仍待数据与公式）；M5 可在独立授权后用合成有效集合开发，不能提前接生产或降门槛。采购/采集准备与Web接口继续并行，12-05采购检查点不变。

**#24 上轮最小收尾（历史依据，主体已落实；剩余两处按下列终审检查点）**：
- P0.A 原始单位与合法门控：csi_inmv.py L582–593 仅核对status/eligibility，无st.unit校验；L632–643 传裸数值，参考unit匹配不证明原始unit正确。对已实现且入raw V的域严格核对原状态unit==cr.DOMAIN_UNITS[d]（D3用现行adapter复合单位字符串及已约定成分结构），缺失/错单位结构化拒绝；更新合成fixture为显式真实单位，不通过默认值伪造。L522–523 禁止空A却M4 L263附近合法empty_applicable_set→unavailable，应允许A/V/critical均空的合法unavailable且无分值，不放宽非法集合；结构不适用/诊断域不混入实际缺失集合，先判A再pending，单独保留非适用或诊断标识，M4 原因保留。补D1错误m/s、缺unit、D3单位错、真实M2/M4合成状态带unit、空A、非适用D6与entry诊断D7反例；不改上游，不要求已记录跨窗绑定本轮完成。
- P0.B 有限数与嵌套闭包：L96–110 对任意int返回true后L156–157参考界转float、L362/414速度mu转float，10**400仍OverflowError；上轮明确超大整数结构化拒绝，统一对无法安全表示的raw/reference/weight拒绝（不再把10**400饱和100当验收），正常极端有限浮点跨度缩放保留。L531–536 not_ready含不可哈希domain→TypeError，L604 degraded 非列表/非法domain亦可能异常，L554 bounds=[]或false被or{}吞掉；显式区分None/空合法容器/错误类型，校验domain成员、唯一性及必要reason结构，统一ValueError或结构化missing，不泄漏未约定异常。D4 L428–429整份dict复制可能携带任意额外NaN或非JSON值，快照仅复制已验证字段或验证完整schema；确保成功输出及全部快照allow_nan=False，包括异常附加字段。补huge-int L/U/mu、原始超大整数、非法嵌套空容器/不可哈希域、D4 admission/scope附加NaN等负例。权重精确和=1的候选合同及已修浮点跨度保持，不引入新数值策略。
- 仅同一Draft #24 原3文件白名单（CI非必要不改），上述两组负例实际执行、既有131项主体及13 job回归保留；修正测试断言的优先级与明确验证D2/D5/D7实际在raw V后仍pending（不扩大范围）。报告精确Base/HEAD/Tree/diff、CI及反例，不自行合并。跨窗绑定、真实参考采集、D6真实单向证明继续留正式集成（M5前），不把合成测试称真实采集。通过后结项M3第一批并优先评估独立D7实现，不再开启已验收公式或重复文档轮次；M5–M7 HOLD。
 
**#24 条件合并与 D7 第一批独立授权（历史依据；#24已结项，#25待修）**：
- #24 合并前仅在原 `csi_inmv.py`、`test_csi_inmv.py` 修两处：references.bounds 缺键/合法空dict可按无参考处理，显式None/[]/False/0等非法类型按明确合同拒绝（不再or{}吞）；非适用/诊断域从实际 missing 集合单列，保留 A、原始 V、V_score 和域级原因，M4没有结构细分身份时用 not_applicable_or_diagnostic，不伪造类别；补 bounds 空非法/合法空dict、open D6及entry D7不在missing的断言。M4 missing/degraded 的 reason=None 是现有可能合法语义，不强行要求全为非空；不拓展校验重构。未完成跨窗口/区域/快照绑定、真实D4参考准入和D6单向证据仍为正式集成阻塞项。
- 同步最新main并保留handoff，验证原已审HEAD、两处增量限定、最终3白名单文件及精确HEAD PR/push 13/13 CI（四步）；可合并时条件授权黄合并#24，回读merge SHA/Tree、文件diff、main CI成功后直接开独立D7分支；若范围/CI/基线异常则停工。助手不合并。无需再开完整M3整改轮次。
- D7 第一批仅原始在线驻留下界候选统计（建议 `code/scripts/csi_dwell_online.py`、`code/tests/test_csi_dwell_online.py` 新增；`.github/workflows/ci.yml` 既有csi-rules追加一独立stdlib步，保留13 job及既有步骤）。允许只读调用现有M1/区域接口/动态模块测试，不改其代码；核对实际 obs_rows/frame_rows/OBSERVATION_HEADER 与冻结固定fps协议，使用前缀观测与帧有效状态；禁止以最终track_rows.dwell/status/未来exit/完整段质量推导历史D7，禁止仅截断完整段复用。现 dynamic._online_in_zone 的D3统计与D7用途有差异，不回改已验收D3，D7单独实现/复用可靠前缀逻辑并证明等价条件。
- 依据#23签认§六五条条件：窗末实际可靠在场、同窗按track_id去重、跨窗每窗可计、未知进入从可靠连续起点计下界、lost无窗末证据排除、estimated排除、重现仅最新连续前缀，跨区重置。时间以可靠实际秒级时间戳，固定fps仅按冻结合同核对/转换；明确窗末帧观测时刻与帧区间右端差别，保守使用最后可靠观测时间减连续起点（单观测可为0的已观测下界但不能因此宣称充分样本/真停留为0），不得加未观测一帧或跨缺口外推；单轨迹连续下界可单调，群体中位数不要求单调。记录区域、session/window/timebase/ROI版本等真实可用身份，缺必需绑定则候选missing；输入非法/重复冲突/时间回退拒绝或降级，不用未来数据影响历史结果（前缀相同后缀不同含未来异常，历史候选值/资格/样本及原因相同）。
- 输出候选原始中位秒数、去重n_persons、样本下界/起点类型、排除原因、覆盖率与窗口/参考配置留痕；明确无可靠窗末样本/空场/样本不足/低覆盖/无可靠区域及跟踪质量的missing或诊断语义，真实零与None区分；min_samples/coverage_min显式注入候选参数并用统一窗口配置，不能降低现门槛。D7方向与参考界未冻结，本批不归一化、不启用D7 scoring_eligible，不改 adapter/M3 pending，不生成CSI/level，正式许可false。跨窗统计样本相关，不冒充独立人群GT。原始模块验收后另审D7 adapter/归一化与完整窗口绑定。
- 测试：两区不同持续时长及中位数（奇偶）、窗末实际离开/区外/丢失短时暂存/estimated、重现与跨区、未知进入、同窗去重及跨窗/重叠窗、零和None、样本不足/低覆盖/无效末帧/异常时间戳/缺帧/重复身份、相同前缀不同未来完整离开/缺口/最终质量反例；实际M1区域观测产物的合成接线至少一例并与手算核对（不是现场数据）。无真实采集/GPU/阈值冻结。提交独立Draft，报告#24 merge身份与CI、D7 Base/HEAD/Tree/diff、输入字段合同/手算/前缀反例/实际CI/剩余缺口，停工待独立复审，不自行合并。
- 禁区：D7第一批不修改M1/M2/M4、adapter、dynamic、M3、第二批B、RQ3、Web、PROGRESS、handoff、已签文档或历史产物；不实施M5–M7、不改signoff。12-05采购检查点与Web对齐并行。
 
**#25 D7 上轮独立复审 ADJUST（历史整改依据，主体已完成，仅执行下列合并检查点）**：
- P0.1 统计对象：按签认组4，当前窗末仍在区内且可靠的轨迹为样本，回溯到同一连续可靠前缀起点，不限制为window_start。现L235丢弃窗前观测、L170窗口起点分类导致跨窗驻留被截断；10fps f0..19连续A，[0,9]下界0.9，[10,19]应1.9，[5,14]应1.4（而非0.9）。只使用截至窗末完整可用前缀或显式连续状态，本批建议纯函数消费完整前缀；缺历史只能标注可观测起点/历史截断，不能假定已知进入。窗内覆盖分母保持当前窗，前缀每帧均需有效；跨区/缺帧/坏ts/重现断段，单轨迹仅同一连续段单调，群体中位不单调。保留不加名义帧时长的保守定义，19.9s例不变。修原跨窗错误期望，补长驻留 vs 新到、跨窗前缺口与跨区、同窗末不同窗起点一致（同前缀且覆盖合格）。
- P0.2 因果与身份：L233先验证整行再过滤future，未来异常ts/列数/重复身份会改变旧窗口结果；先安全识别帧号，再只校验<=end的相关前缀，未来有可辨识合法帧号的坏行及future frame_valid异常不影响历史；无法识别帧号的畸形记录明确输入合同，不声称可定位未来。所有区域同track/frame唯一，禁止A/B同帧冲突被zone_at_frame覆盖（含窗前）；可拒绝或结构化降级，不依赖顺序，跨界证据也须可靠。严格相邻时间戳递增，不能仅信ok标签及端点差；固定fps一致性复用已有时间契约或明确外部已验证前提并保守拒绝不可信时间，不擅自冻结容差。补中间回退/重复但标ok、未来异常、同帧跨区冲突及重排反例。实际M1 obs列truncated/ambiguous含区域可靠性信息，明确可靠性处理（对疑似归属不确定的观测保守排除/断段；不回改M1，不把边界归属当未来信息），校验标志值；不能拿最终track_rows质量判断历史。
- P0.3 质量与数值：frame_valid None或稀疏dict默认true会制造覆盖，必须显式可信有效帧覆盖（完整状态/明确有效帧集合或显式已验全有效断言），未知/缺失不默认有效，前缀与当前窗同源；合法0不等于无样本，末帧不可用与真实空场/无可靠轨迹区分。session与roi版本均须非空，缺失→binding_missing不出中位，调用方绑定真实性仍待集成。min_samples/coverage_min与统一窗口配置显式注入（合成小样本明确标识），覆盖率未舍入值做门控，舍入仅展示。lost/timeout当前未用于诊断细分，落实或明确仅保留参数/统一no_window_end_presence不虚称细分。安全有限数/超大整数、极小fps/时间端点、median中点溢出、JSON allow_nan=False；不要让round6把微小正时长当真实零或向上夸大下界；输出可用精度与显示分离。补缺ROI/空绑定/稀疏帧状态、无效末帧、高覆盖但无可靠样本、超大int/非有限/极小fps等边界。
- 仅同一Draft #25原白名单 csi_dwell_online.py、test_csi_dwell_online.py、CI既有D7步（必要时）；保留所有13 job与既有步骤，不改M1/M2/M4、adapter、dynamic、M3、RQ3、Web、PROGRESS、handoff及签认文档；不解除D7 pending、不做归一化/正式接线、不实施M5–M7，不引入现场采集或新训练。测试现有主体及上述反例、实际M1合成调用继续通过；报告精确Base/HEAD/Tree/diff/CI、反例修复、绑定及时间基剩余前提，停工待独立复审，不自行合并。D7验收后再单独安排候选接线/参考配置与快照绑定及M5前置；12-05采购检查点不变。

**#25 D7 条件合并检查点（历史验收依据，已合并结项，不再派工）**：
- 只修已要求的剩余合同，不重做跨窗、五条定义或已验收公式。① frame_valid 缺参不得等价已验证全有效：必填关键字或独立缺参哨兵，显式None可保留为调用方已验证全有效的候选断言（留痕，合成测试明确传入）；缺证据无中位数或明确拒绝。当前窗和历史前缀同源，min_samples/coverage_min显式注入或记录候选默认与调用方配置，正式集成必须共享规范化配置。② 空行先检查长度再访问row[0]，统一ValueError；前缀所有合法可定位观测身份(track_id,frame_id)检查在质量过滤前（ambiguous与正常行冲突不得被过滤掩盖）；未来可定位坏行仍跳过。prev/later跨界证据只消费帧有效、区域可靠、ts_status=ok且时间顺序可信的观测，坏ts不标observed_cross；保留非ok导致断段。对于实际M1以bad_ts标注的非有限ts，允许明确拒绝或安全排除，不强行插值。truncated框截断与M1段dwell lower_bound不是同一语义；现阶段保守排除/断段，除非有独立可靠位置证据（本批不扩上游），不能仅以截断字段存在就证明在区。空样本只说明无可靠窗末样本，不宣称真实物理空场；末帧无效/无可靠轨迹分别明确质量详情。
- ③ 数值闭包：L226–230 _floor6(x+1e-9)可能越过真实边界（0.9999999995→1.0）、微小正值4e-7→0且乘1e6可溢出。保留未展示舍入的统计值（或明确保守误差合同，不将正值变0），展示另行处理；稳定偶数中位数避免两大有限值相加溢出，必要时结构化拒绝不可信极值。fps/coverage_min/window端点等所有实际转换防OverflowError，空行防IndexError，成功输出有限且allow_nan=False；不新冻结时间误差容差。补独立反例（包含10**400 fps/coverage_min/帧端点、极大有限时间、正微小差、取整越界、坏跨界ts、含ambiguous重复、缺帧状态参数、截断、无可靠末帧），原88项主体和实际M1合成调用保留，修正不符合口径的旧断言。
- 原白名单仅csi_dwell_online.py/test_csi_dwell_online.py（CI已有D7步非必要不改）；不改M1/M2/M4/adapter/dynamic/M3/其他线/签认文档/PROGRESS/handoff。同步最新main，复核实际diff只有3白名单、保留handoff、精确最终HEAD双CI13/13与mergeable，且上述反例通过后条件授权黄合并#25；回读merge SHA/Tree/diff/main CI后报告并停工，不自行开始下一PR。若条件不满足停在Draft，不扩范围。新增报告评论含本轮与最后修正证据即可，不重复提交完整长文。助手不执行合并。
- 候选窗口集成下一批：先核现有adapter与窗口产物/帧状态/ROI、会话、区域、window、fps、输入前缀及配置指纹同源身份，D7正向候选归一化参考显式注入，最终V_score重新门控；真实参考准入及D6单向证据、无跨窗泄漏仍是M5前阻塞。D2/D5保持pending，D7正式评分暂不启用，M5–M7 HOLD；完整前缀重复扫描的性能/状态持久化留后续实板验证，不宣称已实时部署。12-05采购检查点保持，陈夏与Web并行。

**2026-12-15 双线开发授权（黄侧原授权保留，Web侧以其后W0验收/W1限定授权为准）**：
- RQ2 黄：从最新main开独立Draft，建议 rq2/csi-window-integration-v1。先读 #23签认、#24/#25实现、csi_window_adapter/csi_rules/csi_applicability/csi_quality_gate/rq2_joint_consume 与已有接线测试，建立实际M1/动态/占用观测及帧状态同源窗口消费；同一区域/session/window/fps/ROI/标定/输入前缀/统一窗口配置及参考版本，显式身份/指纹绑定，缺失或不一致拒绝/降级，不信任单纯自报字符串。D7完整可靠前缀、真实帧状态及可靠时间基、共享min_samples/coverage_min；正式状态仍关闭，只有明确候选调试入口允许在满足适用/质量条件时将D7纳入候选raw V与V_score，按秒显式L/U正向映射。D2/D5保持pending，D8仅诊断，D4现有未就绪signoff不可绕过，D6真实单向证据仍须验证；最终V_score子集、关键域和最少有效域重新核对，失败保守missing，不输出CSI/level，不降低min_valid_domains。测试真实模块调用的合成两区域两会话跨窗、错绑/旧快照/时间基/ROI/缺参考/低覆盖/未来异常、0与None、D7合格第四域及不合格反例，保留原有D7/M3/M2/M4回归。建议文件白名单 code/scripts/csi_window_adapter.py、code/scripts/csi_inmv.py、新增 code/scripts/csi_window_integration.py、code/tests/test_csi_window_integration.py，若既有测试适配必要可改 code/tests/test_csi_inmv.py 与现有接线测试（先报告确切路径）；CI仅原csi-rules追加一步；需要修改M2/M4/其他上游合同先列出缺口停在设计检查点，不擅自扩大。不得改D7已验收核心、动态/占用生产端、RQ3冻结契约、Web目录、handoff/PROGRESS；不实施M5–M7，不做真实参数标定，不自动合并。提交精确身份、实际diff、绑定/资格/因果反例与CI，停工复审。
- Web 邓：接手夏原Web开发；黄为算法结果及契约对接方。建议独立分支 web/local-dashboard-v1。先开接口修订检查点（建议 v0.3，邓持有文档编辑权，黄审数据语义）；基于现有 docs/CSI本地Web接口.md 与 CSIWeb协作清单-致夏.md，确认查询参数/offset-limit、离线手动刷新与实时轮询区分、视频相对时间轴、多区域独立查询、四态交互及前端技术栈。v0.2 示例仍含D8 trend参与评分、D1 mean而非peak、3域聚合、旧速度/舍入及authorized=formal表述，与签认及现行工程不一致，必须在v0.3纠正；D7字段用可靠在线停留下界中位秒数，正式CSI/level恒null；可保留完全隔离的UI合成展示fixture但不得冒充算法输出，不能硬编码分界/替后端评分。独立人工核查提示与level分离，质量/设备/人群状态分离；0/null、no_data/fault/not_evaluable、过期/离线回放、session/zone/window、双时间基、版本及candidate标记严格透传。双方确认前只做设计/静态界面原型，不实现业务端点；确认后使用本地只读GET stub + 合成fixture，不依赖真实M7、不接真实视频/外网服务。建议 Python stdlib本地HTTP服务或经确认的轻量框架 + Vite/Vue3/TS（亦可React，技术栈由邓确认）；依赖本地打包，局域网访问，无CDN；独立 code/web/（含README、fixtures、schema、测试），接口文档两份仅邓修改；不得改CSI算法、RQ3/历史产物/PROGRESS/handoff，不直接改公共CI，待两线合并协调。交付可本机启动、页面及截图、四态/过期/历史/切换测试、无外网依赖证据，Draft独立复审；正式M7/实板联调另批。
- 联合规则：先快速对齐v0.3数据契约（邓负责修订，黄签认；不要求完成M7才做静态原型），黄不写Web业务UI/服务，邓不写指标计算/归一化/阈值；分支独立、合并前同步最新main；共享文件CI仅黄当前持有，Web新增CI需求单独协调。M5在候选集成通过后独立授权；M6/M7之后，Web原型再切换真实M7输出；真实数据/标定/阈值及板端性能分别验收，仍在阶段I。夏采购确认完成但到货、板型、设备验收不自动视为完成；陈/夏保留台账/硬件验收/授权协作。无新GPU租赁/训练/量化任务。
 
**2026-12-15 Web W0 设计终审 / W1 独立实施授权（当前执行任务）**：
- W0回填确认（2026-12-15）：负责人转交Web Agent报告03/04已回填、05原型规范新增，上传新版15页PPT web-design-review(1).pptx；已实际读取PPT文本/表格，新版三维度、七项澄清、八条W1验收与终审一致；更新的03/04及05正文未上传、未独立查验，随W1 PR入库再核。PPT第6/8页文件存储措辞仍旧、第14页仍列server薄服务骨架为当前可做、第4页实时总览默认措辞需与离线演示对齐，随W1文档回填最小修正，不另启设计轮次。W0结束，W1正式开工，原v3.1授权与边界全部保留；优先完成监测总览与通用组件/数据适配，再扩展其余页面；不开发后端、模拟CSI/等级或提前冻结接口。首页KPI须明确所属会话/区域/窗口、统计口径，禁止跨不同步区域直接加总或以平均代峰值，四态及fault反例不能因示意图只画三卡而遗漏。效果图仅信息架构参考，实际界面以交互/可读性/响应式验收为准。W1完整Draft交付后停工复审，随PR提供05及审查回填文档、页面/测试证据；无需额外提交PPT或等待黄。
- W0 ACCEPT WITH SCOPE：负责人上传本地 web-design-v1/ 的 01-产品设计方案.md、02-技术架构与选型.md、03-接口v0.2差异审查与v0.3待确认清单.md、04-实施计划测试与验收.md、web-design-review.pptx（13页）；设计文件尚未入库，已审完整Markdown及PPT文本/表格，未进行视觉渲染、未访问Agent本地目录。批准RK3588离线只读辅助观察与质量诊断定位、当前研究调试优先、现场观察与研究详情同一应用；六页面保留，监测总览/区域详情/历史回溯/质量诊断P0，设备信息精简、关于次要。默认离线演示/回放，实时入口可示意但不得冒充在线设备或真实监测；无自动控制、告警推送、用户管理或事故预测。
- 架构批准：Vue3+Vite+TS、ECharts按需、三层只读（M7结果→本地GET服务→同源SPA），开发机编译，板端静态托管，全部运行资源本地化；stdlib薄服务仅W2原型候选，部署前另做安全/性能验收。JSON+内存索引仅W2过渡方案，不取消阶段规划明确的阶段五本地数据库与历史查询要求；保留存储抽象，后续SQLite等单一来源或可重建索引方案独立决策，避免无合同双写。<100MB服务内存与gzip<2MB仅设计目标，720窗/区域仅2h且更新步长10s时的估算，步长不等于窗口长度；待实板与实际数据规模验证。W2前记录原子发布/半写文件、重复三元组、排序分页、版本/来源隔离、路径穿越及符号链接、只暴露白名单目录、请求大小/并发、默认localhost与显式授权LAN等验收项；不将http.server原型等同现场生产安全服务。
- v0.3 草案修订获批（尚未签认）：修全8项差异，并补旧D4反向映射/预先舍入及错误的degraded参与语义；D1 peak_per_m2、D3双成分、D4阶段参考偏离、D6单向通道、D7可靠在线下界（独立原始统计已入库但adapter/M3仍pending）、D2/D5 pending、D8独立诊断；csi/level恒null、formal_scoring_permitted=false，原始V与V_score及适用/关键/缺失/诊断分开，raw_gate_state不等于最终可评估。不把degraded当valid或触发机制2/3。来源synthetic/authorized、运行方式replay/live、算法用途debug/正式许可相互独立，具体字段名待黄确认，不混为单一mode；授权不等于正式。保留计算精度仅显示舍入；独立human_review提示不依附level，无已核验证据不提示。四态为服务/评估语义而非人群等级，fault无伪造指标，not_evaluable可展示有独立可靠性依据的原始/单域候选诊断但无CSI/level；历史标明历史，离线不套实时过期；实时新鲜度需区分数据生成时间、实际采集/末次观测及服务连通性，不能因旧数据重新打包就视为新鲜。分页、默认手动刷新/实时候选5s、时间轴、多区域查询、session发现与空态、跨区域异步身份、稳定排序及错误合同留待黄确认。旧docs/CSIWeb协作清单-致夏.md先保留路径并更新标题/责任人，重命名另批同步引用；现有Web两份文档仅邓修改，标明draft/pending黄签认，不冒充冻结M7 schema。
- W1：从最新main开 web/local-dashboard-v1 Draft PR；白名单新增 code/web/（README、docs/内四份设计稿审查回填版、frontend/脚手架/本地样式与图表/测试/本地UI fixture；不提交node_modules/dist缓存或真实视频/敏感数据），以及现有 docs/CSI本地Web接口.md 与 docs/CSIWeb协作清单-致夏.md 的v0.3待签修订（可同PR独立commit）。仅静态可交互原型，不写server业务端点、API stub、生产schema，不接M7/真实数据，不抢黄的CI、算法、RQ3、PROGRESS/handoff。UI使用明确独立的ViewModel+fixture provider，不直接把旧v0.2 JSON做事实源，待签后独立adapter对接；mock不声称M9同源或已完成真实计算。全部演示窗口csi/level=null、formal_scoring_permitted=false，本批不做模拟等级/评分，若演示未来能力另行授权；可示例单域候选INMV（手算与口径相符），不在前端计算任何CSI/INMV/阈值或等级。fixture明确synthetic/debug/离线标识，所有图表、筛选、切换、下钻、展开需真正可操作；未实现按钮不伪装有效。设备/质量/人群独立、0/null/无样本/未就绪/故障/过期/历史分别呈现；无数据的窗口指针不得自动冒充当前值，趋势缺口不补0；图表标注单位、真实数值/示意性质、缺失原因。桌面与手机响应式，状态文字/图标与颜色并用，无仅颜色识别。
- W1验收：固定依赖锁文件、说明Node/npm版本与可复现npm ci/build/typecheck/test，六页面可启动，至少实际浏览器走查关键操作、四态/零值与null/过期及离线不误判/两会话两区域窗口切换不串值/故障不残留旧卡片/候选及来源标注；375/390移动与桌面布局无横向溢出（表格局部滚动可），键盘可达，图表缺失断线。打包后断网运行验证（首次依赖安装可联网，不把开发机缓存等同完全离线安装），检查无运行时外网请求、记录构建体积。交付4份设计文档回填或决策记录、v0.3待签diff、页面截图（桌面4核心页+移动+异常态）、测试实际输出/命令、精确Base/HEAD/Tree/实际diff、既有CI状态及本地测试证据；公共CI不变，绿灯不代表Web测试已接CI。保持Draft停工，独立复审后再合并。W2需黄实际签认v0.3（必要字段/端点/错误与数据绑定先定），M7 schema真实接线另验；W4需硬件。2027-01-15原Web离线原型与板端检查点保留，若黄额度延误W2记录依赖与影响，不虚报完成；黄恢复后按原CSI候选集成授权并确认契约，M5–M7继续HOLD，不另派重复任务。

**2026-12-15 #26 W1 首轮独立复审 ADJUST（历史依据，主体已整改；当前以其后v3.4限定收尾为准）**：
- P0.1 科研语义：types/domain.ts、demoFixtures.ts、detailViewModels.ts、ZonePage.vue把V误写原始值、V_score误写分值列；实际V为M4有效域集合，V_score为M3最终集合，显式独立A/critical/rawValidSet/scoreValidSet及指标状态/原因/原始值/0–100候选域分。当前S1/A |V|=5>|A|=4、D3b冒充域、N_stag=6.666...非整数、D4 raw用偏离率而非person_median_mps且12.5% %重复、D7 pending仍0.61评分、D8误称关键域、keyDims为入口通道而非域ID；改D3双成分一域及0–1成分/0–100域尺度，D4原始m/s及独立候选分，D7仅明确合成独立在线下界示例且score=null不入V_score，D2/D5 pending、D8独立诊断，A与degraded/missing不混淆；适用域完整保留，真实M2限制、D6非适用/单向场景、关键域不可伪造，参考注入示例手算记录，禁止前端算INMV。所有窗口csi/level=null、formal=false，用户不可见“正式许可”purpose枚举，算法用途与许可布尔分开。标定无效B不能显示物理密度0.48或把未知面积当有效标定；可靠原始计数可独立显示。人工核查当前evidenceChecked=false仍被两页面渲染，需统一抑制；质量故障与人群核查提示分开，合成复核单勿冒充真实证明。fault/no_data无数值或伪末次观测，not_evaluable可有独立可靠候选诊断但无CSI/level。
- P0.2 身份与统计：overview buildOverview仅比较windowId、未核session/时间边界/区域重叠/有效性、C/D缺失却把18+6=24标全部区域合计，71%为2/4区域有值均值却无分母，混窗仍给峰值/覆盖；优先单区KPI或明确部分区域可用值、覆盖分母与同窗时间/来源/去重前提，不把区域求和声称独立人数，混窗不作同窗聚合。qualityOf(S2)仍返回S1/B标定/C/D故障及S1时间，质量计数status=ok不等于适用资格；按实际session/zone/window生成质量与门控/排除摘要，显式区别可用区域窗口数与域资格。历史W038/W012生成早于标注窗口起点、S2记录开始前历史、W037缺失等需一致的synthetic时间基与完整缺口表达，当前时间类别轴不可冒充连续等距；所有界面时间与选中三元组绑定，unknown显示null/原因。
- P0.3 核心交互：Overview所有区域链接同to=/zone未传zone，Zone仅latest、History只有折线与区域选择（截图默认选择为空），缺窗口选择/详情、质量原因展开、全局会话选择；实现真实下钻和选中历史三元组、两会话各至少两区域多窗口且能查看快照（含0、null、fault、not_evaluable），明确离线历史与模拟过期示例、三时间语义，不启用真实live；错误/空态/加载状态分离。异步请求代次或取消，迟到响应/切换/离开页面不覆盖当前上下文，失败清空且无未处理promise；加入乱序延迟及失败页面级反例。各图与控件键盘可访问、趋势缺失保持断线，时间/单位清楚；动态标题不要硬编码A。
- P0.4 视觉/工程：8张截图已独立查看，桌面清爽基础保留但侧栏当前页无明显选中（CSS .active与默认router类不匹配），字号偏小/术语和提示堆叠，建议集中常驻来源与评估许可，卡片短标题、技术解释可展开、质量诊断突出；390px两张右边顶栏/横幅/KPI/卡片均裁切，html/body/#app overflow-x:hidden掩盖而非解决布局。修grid/flex min-width与换行、手机导航及卡片自适应，375/390/桌面实测元素边界，不靠全局隐藏，表格局部可滚动且键盘可达；补真实浏览器断言与截图（四核心页、关键异态）。ECharts实际import *非按需，按选型改core+必要模块或如实说明包体积；fmt唯一入口修score.toFixed，Node/npm版本与锁文件可复现。check-offline.mjs只静态正则不是断网运行，使用本地静态HTTP托管dist（不写业务服务），浏览器拦截所有非本地运行时请求，走查全部路由/选择、记录外部请求数/失败/尺寸与命令；file://承诺删除除非实际验证。公共CI保持13 job不改，独立本地Web测试/浏览器脚本证据。禁止添加后端和真实数据。
- P0.5 文档：两根docs只改3行，仍v0.2错误CSI63.22、D8评分、mean、完整dwell、authorized=formal、旧夏角色；按v3.1原授权同路径实质改v0.3 draft/pending黄签认（原历史示例可明确废止归档），修八项与七维、三维/许可、时间、关键域、原始V/V_score、门控与精度、待确认端点/字段/分页/错误合同，不冻结M7 schema、不写stub；01/02/03残留默认实时/候选等级/不引入DB/当前可做GET等同步，04/05保留正确纪律。W2 JSON过渡、阶段五DB不取消。
- 仅原#26白名单code/web/及上述两docs（可加本地浏览器测试脚本/日志/截图，不改公共CI/算法/RQ3/PROGRESS/handoff/历史产物）；同步最新main，报告精确HEAD/Tree/Base/实际增量、反例前后、npm命令/Node版本、浏览器测试与断网证据及更新截图。保持Draft，不自行合并或开W2；黄原候选窗口集成授权不变，无新算法任务，接口仍待其签认。不得因修W1扩大产品范围或再次设计汇报。

**2026-12-15 #26 W1 集中整改复审 / v3.4（历史依据，主体已完成；当前仅v3.5最小补丁）**：
- 已接受：基础工程/六页面/独立provider、D7 INMV=null、D1无标定物理密度缺失、evidenceChecked=false抑制、purpose与正式许可分离、S2质量列表不再串S1、全局会话与历史选择/质量展开骨架、按需ECharts、导航选中态、375/390移动裁切修复、浏览器静态托管+非本地请求拦截证据、v0.3正文实质修订。不要重复UI重构、W0设计、采购、算法或离线框架建设。
- 收尾A（科研合同）：main csi_inmv.py score_d4 为100×clip((mu-v)/mu,0,1)，1.05/1.2应12.5而非25；fixture zoneADomains 二次除0.5错误，v0.3示例/手算同步纠正。D3 n_stag_norm=.33且n_stag=round(.33×20)=7不符该隐含参考；显式可复核合成参考及两成分，按实际M3公式得到值，不在浏览器计算INMV，不在fixture先舍入，建议字面常量+独立测试手算，展示统一format。M2适用集合包含配置未就绪/待决域（D2/D5/D7保留A，D7仅非瓶颈通行entry诊断例外；D6仅非corridor结构不适用），critical D1恒、D3瓶颈true/unconfirmed、D6 corridor，D4非当前关键规则。为fixture声明场景/阶段/用途/瓶颈/方向，按现main M2核对A/critical，不能用有分值域定义A；D8明确diagnostic_only而非not_applicable，D6开放区不适用和corridor未就绪/合成单向示例至少覆盖，D5 resultant_R、D6 reverse_ratio无量纲，D2/D5待映射；分开原始M4资格与M3结果，避免degraded入V/配置未就绪入V，V_score⊆V⊆A且critical⊆A，域ID唯一、已归一化值和集合一致。明确D7独立统计不当adapter原始有效值。窗口数据可用不等于评分资格，qualityReport的status=ok计数仅称当前有数据状态窗口数，不能称适用/评分窗口；局部可靠诊断与正式CSI分离。
- 收尾B（时间/身份）：winTimes generatedAt=start+10s而lastObservedAt=end-5s，W038截图14:40:10早于14:44:55、窗口末14:45；改为windowEnd之后生成，测试窗口起止/末次观测/生成关系（无观测则null），C区no_data仍继承虚假lastObservedAt须修。HistoryPoint保存真实完整起止及来源，snapshotByWindow当前用generatedAt同时作为start/end且复制latest.areaM2（跨窗无证据）；历史只有部分数据就显式缺失/原因，勿借最新值、勿把空集合/无域详情当已评估；所有历史窗口含fault/no_data标历史，S1/C等最新窗口可下钻展示no_data而非永远空。overview同步校验须同时匹配请求session与唯一区域、边界，混窗峰值/覆盖也不得冒充同窗汇总；明确缺失区域、观察范围重叠未经核验而非默认已确认重叠。区分结果生成、末次实际观测及服务连通，回放不判实时过期；模拟过期只明示合成或延期登记真实live判定，不设未授权300s生产阈值。
- 收尾C（交互/异步）：ZonePage resolveZone每次优先旧route.query，点击S1/D后手选A会被D覆盖，切S2会被旧query.session拉回S1，未知zone也直接返回；route与全局上下文单一权威，深链接只按导航应用或同步query，切换时清理无效zone/window，验证未知/数组参数。Zone mainGuard/windowGuard与History guard/detailGuard当前同写snapshot/detail但代次独立，旧请求仍可覆盖；listZones赋值/全局selectZone发生在stale检查前，部分await无catch，Overview quality在stale检查前赋值，trend无catch；同一输出共享失效域，所有await返回先核当前身份与代次、路由离开invalidate，失败清空/可见错误，选择窗口立即清旧数据；去除重复watch加载。真实页面级延迟/拒绝注入断言（现仅测试guard helper），深链接后会话/区域切换、历史窗口快速切换、no_data下钻、质量定位、离页后返回反例，不能只测试banner或URL。保留已有25项浏览器主体与移动/离线脚本，核关键元素实际边界（表格局部滚动允许）；图表点击若未实现则撤销注释承诺，窗口选择器已满足，不额外派工。
- 收尾D（v0.3待签）：示例A含非合法JSON相邻字符串、3个有效域却min=4仍生成candidate_aggregation 49.89、D4=25、D6=resultant_R/m/s且degraded进V及有分值、corridor关键D6缺席、D2/D5用not_applicable掩盖pending、D7误写在线上界、D1=1.85未越U=2却宣称持续超界；删候选综合聚合块（仅数学公式和门控说明，CSI/level恒null），删无可靠证据的核查提示，改可解析自洽示例（显式A/V/V_score/critical和候选未评分原因），D6 reverse_ratio无量纲，D5方向集中度resultant_R无量纲；D7下界、D2/D5 pending保留适用性，degraded按现M4不入V，不提前授权例外。示例B同样明确集合/缺失与质量原因。新鲜度不能只用generated_at，实际观测时间和时间基绑定待黄签认；不把旧数据重打包当新鲜。01/02/03仍有默认实时/候选等级/不引入数据库/当前GET stub等旧句，按原授权最小同步。修正PR描述及README验收说法（不要声称生成晚于观测、图表点击、完整断网或无错误等超证据），v0.3仍draft，字段/端点/分页/绑定待黄签认。
- 同一#26原白名单code/web/与两根docs，禁止CI/算法/RQ3/PROGRESS/handoff等改动。同步最新main、保留原W1代码主体与测试，针对上述四组反例给可复核证据；无需再交PPT或重拍已通过布局全部截图，仅提供修正后详情、历史、异常及必要移动证据，浏览器全套回归及npm ci/typecheck/build/test/check:offline、两套公共CI。保持Draft，停工等待最终增量核验，不自行合并；W2 HOLD，黄原授权不变，正式评分关闭。

**2026-12-16 #26 W1 最终增量核验 / v3.5 最小合并门槛（历史依据，主体通过；以v3.6最终范围裁定为准）**：
- 精确7a35434主体验收通过：D4=12.5、D3=34.0/参考界、当前窗口14:45:30生成晚于末次观测14:44:55及窗末14:45:00，no_data/fault最新末观测null，A/Critical主体纠正、D7 null、S1/C下钻、旧query不再持续拉回，Zone/History统一守卫及7项页面级测试，v0.3两个JSON实际解析成功、综合分值块删除、核查提示关闭、D5/D6字段修正、移动截图及历史断点通过。W1仍仅synthetic/debug/replay，正式CSI/level=null、formal=false。现HEAD尚不能直接合并：只做以下三个有限补丁，完成后不再开展全面审查。
- P0-a 历史资格泄漏：fixtureProvider.snapshotByWindow 仍 ...clone(latest) 后仅清domains，遗留latest.validDims/scoredDims（S1/A/W034零值、W035 no_data都会继承D1/D3/D4三域），ZoneDetail仍输出 |V|=3、|V_score|=3。明确历史明细可用性字段/标志，历史V/V_score不可用（null或空集合+显式unknown且UI隐藏计数），A/Critical若保留须注明仅区域静态配置；不复制最新动态资格；所有历史状态明示历史；S2/C补对应no_data窗口或latest fallback；测试实际区域页选W034/W035、S2/C下钻，不显示继承分值/资格。保留已修时间和面积。
- P0-b 聚合与诊断标签：overviewViewModel.sameSyncWindow仍仅与首快照比较，未校验请求session、zone唯一；maxPeakDensity/avgFrameCoverage仍混窗计算。匹配请求会话、区域唯一、窗口号及起止，混窗/异会话/重复区域三种反例全部同窗汇总null（正常现有2/4口径不变）。D8目前eligibility仍not_applicable，UI显示结构不适用；增加diagnostic_only类型/文案及断言。zoneADomains仍有Math.round和浏览器模块内归一化（非报告所称常量），换已手算字面值不预舍入；D6 doc示例direction仍reverse而正向，修为forward。v0.3示例B补集合不可用/缺失原因、删除只凭generated_at判断实时观测新鲜的冲突句，实际观测时间基待黄确认；01旧默认实时/候选等级句最小同步。不改M2/M3算法或冻结接口。
- P0-c 已有交互框架保留：OverviewPage quality在await后直接赋值再stale检查（v3.4未修），旧会话可覆盖；先存局部再核身份代次后写入、history失败可见，离页失效；ZonePage初始冷启动query在sessions加载前被忽略（S2深链），初始化完成后一次性消费且不拉回；窗口切换清旧值并禁用加载中旧选择，History失败后重试恢复ready。补页面级可控旧S1 quality迟于S2、冷启动S2直链、失败恢复测试；真正迟到反例采用不同延时/可控Promise，不只同延时。保留现有85/29测试主体，避免增加功能。其余非关键技术债（真实HTTP绑定/全面权限/真实时间轴/设备性能）归W2/W3/W4。
- 文件限原#26白名单code/web/与两根docs，禁止算法/CI/RQ3/PROGRESS/handoff/历史产物；同步main保留最新handoff，报告增量与新增针对性断言，npm ci/build/typecheck/test/browser/check:offline、精确HEAD双公共CI全绿，必要历史与混窗证据。此为最后最小补丁门槛，达标即技术上ACCEPT WITH SCOPE，可由负责人明确授权Agent按精确HEAD合并（或负责人自行合并），不需要再完整W1审查；没有负责人合并授权前保持Draft，禁止自行合并，合并后回读main Tree/diff/CI并报结项。W2继续HOLD，v0.3仍待黄实际签认，不开后端；若黄未恢复，邓转受控采集/GT/标定及到货验收准备，不继续无目的迭代W1。

**2026-12-16 #26 W1 最终 ACCEPT WITH SCOPE（历史授权及W2前债务依据；合并已执行，勿重复派工）**：
- 最终审查对象181cbbb3c81834859c31596aeba2436a2e7a4bd0，Tree ea1114ddd42565186b693fb96cd094702af74d44。三个补丁核心行为通过：历史动态V/V_score已清空、明确不可用及静态A/Critical，含历史fault/no_data；S2/C补齐；聚合三反例全KPI空、D8 diagnostic_only、常量、D6 forward、两JSON可解析、示例B集合；Overview质量先暂存核代次、冷启动补消费、切窗清空与历史详情失败局部恢复。W1静态原型技术验收结束，不重启整改。合并不是实际已发生，不声称W2完成或正式接口已签认。
- 明确范围裁定（相对v3.5放宽非阻塞细节，登记W2真实HTTP接入前必验债务）：历史setInfo仍先显示|V|=0/|V_score|=0再注明不可用，后续应完全隐藏数字或使用null/unavailable，区别未知与真实空集合；Overview趋势watch仍无catch/onBeforeUnmount失效，质量guard未显式校验返回身份，异会话/重复区聚合空但卡片仍可能出现外来/重复记录，真实HTTP前补严格返回三元组校验、可见失败/离页失效；新增quality延迟测试仍两会话同60ms而非保证逆序，需用不同延时/可控Promise和失败/离页反例；v0.3部分条款仍以generated_at标“数据过期”，已区分观测新鲜度但需统一结果生成滞后与实际观测陈旧命名/时钟合同，不把生成时间当观测；W1现仅固定可靠synthetic fixture且全局replay，以上不授权真实数据接线。未独立重跑92/29或复查末轮截图，不夸大验证；末次截图实际diff仅3张变化，不将“重截10张”当独立证据。
- 仅负责人明确授权后，Agent按精确已审HEAD合并#26。开工前刷新main/PR；本次v3.6仅handoff更新，须完整保留，不覆盖、不回退。若head仍181cbbb且main仅新增handoff，可普通merge保留双方Tree，业务diff不得超原58文件；若必须同步分支导致HEAD改变，核实相对已审Tree仅合入最新handoff且精确新HEAD双CI各13/13再合并；任何业务漂移/冲突/CI失败停工。不得自行改业务代码、改CI或提前开W2。合并回读merge SHA/Tree/父关系/main业务增量/PR closed merged及main CI，报告后停工，由审查方更新handoff结项。
- W2保持HOLD：黄实际签认v0.3字段/端点/时间及身份合同，并安排上述接入前债务，才开始本地只读服务。黄原候选窗口集成与D7归一化授权保留，M5–M7 HOLD、D2/D5 pending、formal=false。黄未恢复期间，邓将精力转向P1–P6受控采集、GT记录、标定与陈实际设备验收；不重复训练、不为占用Agent反复迭代静态UI。2027-01-15检查点保留，实际依赖阻塞如实记录。

**2026-12-16 #26 W1 正式结项回读（v3.7）**：
- #26 已按负责人授权执行普通merge，merge 8d8e181b35bf8421aae24dcc41485c32443568fa，Tree 792d67ac1157f18f51ffc864fe32cbcc5134f7bf，双父57baae053c4f24bc7853dba0f5837bd481bf6c22和181cbbb3c81834859c31596aeba2436a2e7a4bd0；PR closed/merged，main增量58文件+8420/-186，PR HEAD到merge仅handoff，v3.6 blob一致，main CI 49798468875 13/13 success，v3.6 CI 49792325058 success，open PR=0。ACCEPT WITH SCOPE/CLOSED，仅synthetic/debug/replay静态原型，92/29与0外部请求为此前交付证据，不宣称真实数据、正式评分或板端性能通过；本轮仅回读合并证据，未重跑Web套件、未改业务。
- 当前Web停工，不再安排W1开发。W2 HOLD，必须黄实际签认v0.3字段/端点/时间/身份契约并安排v3.6五类接入前债务（历史资格不可用占位、趋势异常与离页失效、真实返回三元组/重复区校验、真正可控逆序测试、生成滞后与观测陈旧语义）后才开展只读服务；不得把静态原型通过等同阶段I整体退出。黄原候选集成/D7归一化授权保留，M5–M7 HOLD，D2/D5 pending，正式评分关闭。
- 下一优先任务为负责人复用现有已入库受控采集方案V1.0和实验准备材料，完成可执行现场清单、P1–P6场次/分组/时间/记录安排、人工GT模板、标定控制点及独立验证点记录、人员同意与数据授权、开发/独立验证按场次隔离；先做2–3人手机/固定相机小样本试采以检查流程，不宣称正式实验、无需危险拥挤，不重新设计已签算法或重复P0实验。具体场地、人员、设备、采集日期与实际参数仍待负责人确认，不预填为事实。陈核实板卡/相机实际SKU到货并执行A1原授权，夏提供台账/授权与协助；未收到设备验收证据前不宣称已进入实板运行。2027-01-15检查点保留，依赖延误如实记录。此条为准备方向，不自动授权新算法PR、业务后端、正式采集或采购付款。

**2026-12-16 #27 接入前债务独立复审（历史依据，主体整改通过，以v3.9检查点为准）**：
- #26 W1 ACCEPT WITH SCOPE/CLOSED保持。Agent主动提前清偿v3.6五类债务，本次仅评审实际增量，不开启W2。历史V/V_score null占位与真实0双向测试通过；趋势try/catch、局部错误与双guard离页失效通过；Promise门控逆序主体通过（补释放前S1已进入门、S2已落地断言即可，不重写测试架构）；时间生成滞后/观测陈旧/连通分离通过，Unix与相对时间基、null及阈值仍待黄签认，不提前实现live。
- 唯一ADJUST身份校验：buildOverview先filter后sameSyncWindow，导致此前错误会话/重复区整批同窗KPI=null合同被改为可输出18/24/999等；保留首项对同区域冲突无可信依据（交换输入顺序结果变），不可用测试改预期替代方法变更。保持v3.4/v3.5已验收fail-closed：任一错误身份或重复区域，人数/峰值密度/平均覆盖三同窗KPI全null，错误会话卡剔除，同一区域冲突的全部记录隔离（本批不引入去重优先级），其余合法单区仍可查看；identityNote明确原因，正常S1原统计不变。Overview.load按listZones请求逐项核验返回sessionId/zoneId，拒绝错区（即使同会话且无重复）；qualityReport已有sessionId，核验后写入，失败可见且不展示外来质量。趋势选区只来自核验后的合法卡片而非raw snapshots[0]；核history返回session/zone身份，错误拒绝并局部提示，不冻结正式HTTP schema或扩到其他页面。保持现有请求代次、异常/离页机制。补跨会话混入/全部错误、同会话错区、重复冲突及逆序排列、趋势/质量身份反例，验证异常全KPI null、外来/冲突卡不显示；保留已通过混窗及正常2/4例。真实HTTP完整三元组/时间/配置绑定仍属W2/W3合同，不宣称全系统真实接入通过。
- 同#27原7文件范围优先，只修身份校验及相应断言；不改算法、公共CI、RQ3、PROGRESS、handoff，不扩W1设计。同步最新main保留handoff，报告最终HEAD/Tree/Base/diff、针对性反例及typecheck/build/Vitest/browser/check:offline实测、双公共CI各13/13；达标后技术接受，负责人明确授权才合并；当前保持Draft，未授权自动合并。合并后回读main并停工。W2 HOLD、黄原授权不变，优先实验准备，不再主动开额外Web PR。

**2026-12-16 #27 主体终审 / v3.9 单次请求身份合并检查点（历史依据，已通过，以v3.10最终裁定为准）**：
- 接受6d9556f4主体：三同窗KPI在身份异常下null、重复区域全隔离、输入顺序不影响结果、清单外区域排除、质量会话身份拒绝、趋势来自合法卡片并核返回会话/区域、门控释放前S1等待/S2落地断言。其余四类债务保留通过。W1结项不重开。
- 唯一合并前检查点：OverviewPage.load 当前 Promise.all(zones.map(z=>latestSnapshot(sid,z))) 后仅传整份合法zone清单给verifyIdentity，未绑定每次请求z与其返回snapshot.zoneId；若请求A返回标B的记录、请求B返回标A的记录，均属于清单且唯一、会话及窗一致，现代码会接受并显示错配数据，不能以现有A→X测试替代。保留请求身份（按对应Promise结果或显式请求/响应对），校验返回sessionId===sid且zoneId===requestedZone；错配记录拒绝进入卡片/趋势/聚合，保留身份异常标志及请求/返回说明，使三KPI全null，其他可信单区可看；不要简单过滤后丢失异常标记。补A↔B互换的真实页面provider注入反例、明确三KPI null与错配卡不显示；正常与既有所有异常测试保留。不扩展正式schema、全系统HTTP校验或其他页面。
- 仅最小相关Overview/VM及测试，原7文件白名单内，不重新开启全面审查。同步最新main保留handoff；通过typecheck/build/Vitest/browser/check:offline、精确新HEAD双公共CI各13/13，提供新HEAD/Tree/Base/实际diff及上述反例结果，即技术ACCEPT WITH SCOPE，可在负责人明确授权后合并（无授权保持Draft）；合并回读main父/Tree/diff/CI后停工。若任一检查点未满足停工报告，不扩大范围。后续真实HTTP完整绑定/时钟与v0.3正式字段仍待黄实际签认，W2 HOLD；不再主动开其他Web PR，优先实验准备。

**2026-12-16 #27 最终 ACCEPT WITH SCOPE（历史授权依据，已合并结项）**：
- 精确审查HEAD 812c955ca07ae6214d9da64b621c98aa3c4a4b92、Tree 353cbc52014f06d238f1928231a93bce1b8a1c22。Overview将请求zones按位置传入verifyIdentity，Promise.all成功时结果保持请求顺序且等长，A/B互换被隔离、异常门控使三个汇总KPI为null；VM互换/正向与页面provider注入反例均入库。五项债务在当前synthetic/debug/replay范围技术验收通过，不再重复整改。当前requestZones长度不匹配会禁用绑定，只有现有Promise.all等长前提下接受；W2真实HTTP适配若改变批次形状必须显式拒绝长度/身份不符，不允许静默回退；这属于实际接口接入合同，不是新增W1任务。真实时间基/字段/端点及跨页三元组仍待黄签认和接入验收，不能宣称真实接口已验证。
- 负责人明确授权后，刷新main与PR，保持已审HEAD及原7业务文件+363/-39；本次v3.10仅handoff更新，普通merge可保留双方，若必须同步分支则仅合入handoff且精确新HEAD双CI各13/13。任何业务漂移/冲突/失败停工。合并后回读merge SHA/Tree/双父/实际diff/PR closed merged/main CI并报告，审查方登记结项；未授权前保持Draft。不得继续主动开Web债务PR，不启动W2或正式评分。
- W2继续HOLD待黄实际签认v0.3；黄原候选集成授权不变，M5–M7 HOLD、D2/D5 pending、formal=false；硬件采购完成但到货及板端证据待反馈。负责人优先期末复习与必要的受控采集、GT、标定及设备验收准备，不人为增加Web任务。

**2026-12-18 #27 正式结项及黄复工授权（v3.11，历史授权，#28当前按v3.12整改）**：
- #27 merge 4b03140e292f71a3be91599f5e0873bd83b5a9cf，Tree 5e4099c3401be30cf3817c79a3aa5e742b34d25c，双父53e118ac67e3b33d1c9b7d077b846c776e988a45+812c955ca07ae6214d9da64b621c98aa3c4a4b92，main业务7文件+363/-39，HEAD到merge仅handoff，v3.10 blob一致；main CI 49816145434/v3.10 CI 49814791052各13/13，open PR=0。ACCEPT WITH SCOPE/CLOSED。保留真实HTTP批次长度/身份拒绝与实际时间基等W2边界，不声称正式接口已验证；不再开启Web债务PR。
- 黄额度恢复（负责人2026-12-18确认），从最新main开 rq2/csi-window-integration-v1 独立Draft，沿用此前全部候选集成授权/白名单。P0先核实M1/动态/占用/帧状态的真实产物与同源绑定实现路径，再实现D7候选接线和正向归一化，最终V_score资格复核；显式候选debug入口，原调用默认仍保守pending，formal=false、CSI/level=null。绑定同一session/zone/window/fps/ROI/标定/输入前缀/统一窗口配置/参考版本，以实际载荷及指纹核验，不仅自报字符串。D7复用已验收csi_dwell_online.py完整可靠前缀，真实帧状态、共享min_samples/coverage_min；仅合格候选D7才进入raw V及V_score，秒单位、显式L/U、未舍入正向映射，缺失/退化不补0。D2/D5 pending，D8诊断，D4现未签认限制不绕过、D6单向证据须实际核验；V_score⊆V⊆A且关键域/最少有效域门槛复核，只输出候选资格及理由。min_valid_domains=4候选未冻结；不做M5聚合/M6等级/M7真实序列化，不做真实参数标定。
- P0测试必须调用实际模块而非手拼最终字典：两会话两区域多窗、A/B互换/同标签异载荷/旧参考及ROI/标定/时间基不匹配、同前缀不同未来且D7不变、缺参考/错误单位/非法界/低覆盖/样本不足、真实零与None、D7合格第四域及无效后最终门槛重判、关键域缺失不可评分、默认入口D7仍pending、任何入口formal=false且CSI/level=null；保留#22/#24/#25全部回归。白名单csi_window_adapter.py、csi_inmv.py、新csi_window_integration.py、新test_csi_window_integration.py；必要test_csi_inmv.py及已有接线测试先报精确路径，CI仅既有csi-rules加一步；如需改M2/M4/上游/冻结D7核心先停在设计检查点报告，不擅自扩大。不改Web、RQ3、PROGRESS、handoff及历史产物。
- P1并行会签（不阻塞P0编码）：黄本人/Agent对当前docs/CSI本地Web接口.md §七11–19及docs/CSIWeb协作清单-致夏.md逐项提交 ACCEPT/ADJUST/PENDING意见和依据，明确语义/字段/可选null/单位/来源/版本，A/V/V_score/Critical、双资格与质量/四态、D7候选接线后可用与待决区分，三维度及正式许可独立；明确generated_at Unix与视频相对last_valid_ts的时间基/转换/未知/阈值（不可直接相减），三元组、配置与参考版本、请求身份/分页排序/错误合同、历史与最新/多区/刷新。可给草案字段表及可解析合成示例，标明M7待实现，禁止候选综合评分、正式接口已实现或冻结声明。先在报告/PR评论提交会签意见，不直接改Web或两根接口文档，由邓与黄确认后统一修订。P2端点/UI/服务职责由双方确认，W2另行授权。
- 完成P0后交Draft精确Base/HEAD/Tree/实际diff、实际模块与反例证据、完整相关测试/公共CI 13 job、未解决缺口与P1会签表，停工独立复审；不自行合并、不自动启动M5–M7或W2。硬件线及实验准备并行，2027-01-15检查点不变。负责人目前优先期末复习，不为保持进度增加无关任务。

**2026-12-18 #28 候选窗口集成复审 ADJUST（v3.12，历史依据，主体整改已通过，当前仅v3.13限定收尾）**：
- 接受架构、D7已验收核心只读复用、正向归一化纯函数、旧入口默认pending、现有M3/M4及CI框架；五文件白名单、双CI各13/13及新增步骤成功独立确认。以下均为源码推导反例而非本机执行。不得重开已结项#22/#24/#25。
- A 身份/同源：_verify_identity未比较identity.window.index与请求window_index，合法W1身份可消费W2（含负索引/越界/bool请求）；严格校验两者一致、边界类型/范围、动态与占用window实际边界及区域存在/一一对应。verify_loaded_joint_binding仅重新hash路径、跳过不存在/缺项，未绑定已解析loaded对象或joint实际计算结果，identity.input_fingerprints只检查调用方给的子集（单一hash也过），无完整必需清单；旧内存对象+新磁盘、loaded内存tracks/calib/frame_status改动、joint动态/密度payload替换/跨窗交换仍可带原meta通过，D7对账只核目标窗有值的轨迹计数、缺帧/缺区/无效帧跳过且不核窗前完整前缀。优先新integration内部从固定且严格验证的源一次性构造同源loaded/joint（或有可信构造来源的不可变快照+内容指纹/重算校验，不能由调用方同时自报hash与内容当证据）；核必需文件全量、实际解析载荷、原始文件在读/算期间一致性、明确可选标定缺失及兼容分支，禁止allow_defaults伪有效帧；同一次真实M1/M2/动态/占用计算产物直接消费，不能接受任意外部joint同meta换值。D7用同一验证前缀及有效帧全集，若保留外部逐帧对账需核完整0..fe帧/状态/区/缺失/重复，不以人数相等证明身份；不要求完整视频未来hash相同，只要求各自前缀因果。参考版本须与实际配置内容/作用域绑定（同版本改界不能冒充同快照；允许显式新候选配置留痕）。缺失/不一致结构化reject且无分值，输入类型/非法巨大数等不能异常逃逸；不要宽泛except吞程序bug。若需改上游/M2/M4先停设计检查点报告，优先现白名单内可信构造入口。
- B 参考/资格：current_scopes完全由调用方注入，S1循环B仍用D4_SCOPE.space=A，M3只检查两份自报scope相等，须实际区域/阶段/用途/统计口径与可信配置核对，缺证据D4 missing，不得套A参考给B；现M2 signoffs限制不绕过，测试中的合成signoffs明确隔离，不冒充真实会签。_resolve_d6_context仅检查M2适用和主方向非空，不证明单向通行，caller字符串仍能放行；需绑定显式候选单向准入证据到实际session/zone/ROI/方向版本及配置，未知/双向/错绑保守missing；合成证据与真实准入分开，未经采集不开放正式评分。allow_d7_candidate/evaluate_scores开关仅严格True有效、非法类型拒绝；低层adapter只读输入须核已验收统计关键字段/绑定/质量/样本/覆盖/非负有限，不能仅quality_state=ok+finite放行随意字典，保留低层纯函数与受信任调用契约，不宣称能验证任意伪造字典；D7默认pending、D2/D5 pending、D8诊断。min_valid_domains=4候选未冻结但本批集成不得降低（S9c=3恢复资格违反v3.11），低于4拒绝或隔离为纯敏感性测试非当前资格；更严格配置可测，记录完整门控配置/版本及D7/参考快照。顶层raw_state明确原始门控，最终资格单列；若原始computable/partial而归一化后不达标不能称最终可评估。关键缺失/域数不足/质量故障等均无综合资格；所有出口CSI/level=null formal=false。
- C 测试：保留原12组及旧回归；新增合法旧窗身份→另一个合法窗、非法请求索引、缺/部分hash/文件缺失、内存loaded改动及原meta下joint D1/dynamic/占用错窗错区、全帧状态/前缀缺失或错配、同参考版本不同内容、A参考B、D6有主方向但无真实候选准入/错区证据、开关字符串/整数、门槛3不得恢复、原始门控可用但参考失败导致最终无资格等；正常实际模块两会话×两区×多窗口，D7手算2.9s→10、未来因果、样本不足、0/null保持。测试helper避免identity or default/references or default掩盖显式空输入。保留D7核心及旧入口，CI仅原新增步骤。报告精确HEAD/Tree/Base/diff/实际反例和两套CI；同#28原5文件优先，必要额外既有测试先报路径，其他模块变更停检查点；不自行合并。
- P1会签：PR正文意见11–19已收到并独立读；建议邓黄确认四字段data_origin/run_mode/purpose/formal_scoring_permitted（purpose debug/candidate，M2内部mode另行映射，不等同formal）、顶层window_config/rules_config_version、四集合及双资格、config_not_ready、相对窗口轴/四态、多区域独立latest。n_excluded_pairs未生产，PENDING不伪造。15建议同session/zone/配置版本固定快照内按index降序offset/limit，稳定页边界（冻结查询上界或snapshot token、去重；新结果下一轮刷新）；重复index/版本必须有显式结果修订/不可变快照策略。16新窗口增量用index、同index修订须可识别（revision或内容指纹，不能只index>last_seen遗漏更新，也不单凭generated_at）；replay手动、可选5s轮询未冻结。time_basis区分Unix与视频相对秒，live转换需可信同源锚点/时钟及未知null；generated_at生成滞后不等于观测陈旧；窗口级no_data无有效观测时null。错误/故障区分HTTP请求错误与结果status=fault，待双方统一。上述为审查建议非双方正式签认，邓/黄确认后由Web方统一修订两文档，W2另行放行（不依赖#28全部工程整改结束才讨论，但不擅自开后端）；M7未实现，仍不冻结真实结果schema。
- 旧分支rq2/csi-dwell-online-v1未提交276行改动为Agent报告，本地stash@{0}未独立查看。保留，不pop/apply/drop、不带入#28、不清理旧分支；先记录stash实际hash/基线、git stash show --stat及私下导出patch备份（不上传敏感内容），待单独审查决定是否另开任务；不自动恢复或删除。#25已验收内容不受影响。

**2026-12-18 #28 集中整改复审 / v3.13（历史依据，主体收尾已完成，当前仅v3.15最小门槛）**：
- 已接受：实际窗口index绑定/合法请求索引、动态占用窗口对齐、严格加载入口与必需指纹主体、joint内容摘要防意外替换、参考配置digest与旧身份对账、D7前缀帧状态/缺重复帧核验、D4跨区域拒绝、D6显式准入主体、严格布尔、min4、raw_gate_state/最终资格分列、原12组及新增C13–24主体、双13/13及集成步骤。保留受信任进程内调用边界，不要求加密签名或防恶意同进程重写印记。三组残余如下：
- A 实际loaded快照：trusted_consume先rj.load_model_dir再计算pre，加载期间旧解析内容与新文件hash可能错绑；将前置指纹放在实际解析前（明确路径解析/可选calib/必需count_curve按现严格契约），或使用固定副本/可信不可变快照，核前后。当前joint印记仅joint payload，loaded只核文件路径hash与session/fps/n_frames；内存tracks同帧同区域改track_id、可靠性/坐标或有效标定变更仍可能通过，D7逐帧人数相等不证明轨迹身份相同。实际可用反例同区域三人从frame20起改为新track_id（人数不变，连续下界由2.9s变0.9s的理论反例），必须拒绝或消费内部冻结的原始快照，不允许与旧joint混合。优先绑定同次实际解析对象的规范内容指纹（tracks/dets/frame_status/zones/effective calibration/run_meta及所有实际参与计算的meta，含zone_cfgs），或封装可信构造后不可变内部快照；不靠重新对调用方自报数据盖章。完整文件清单须双向一致，登记过的calib/count_curve不得从loaded或identity清单删除绕过；缺失帧状态不得get默认VALID。新增实际tracks保持人数但ID改变、内存标定/ROI及加载期间替换输入反例，保留C16–18。避免全量重复开发上游或要求对抗恶意调用者。
- B 实际作用域：_build_d4_scope现仅将space改实际zone并核M2是否phase_missing，phase/purpose仍从current_scopes自报，实际live的场景可用entry参考，当前用途同样可由两份匹配的错误声明绕过。可信构造内部留存实际传入的zone_cfgs规范快照/摘要，与M2实际输出和参考作用域绑定；阶段必须等于实际activity_phase，用途由显式候选准入配置/证据绑定，无法从M2 region_purpose可靠映射时D4 missing，不擅造映射；caller scope不一致不得静默重写成合法scope。D6准入证据除session/zone/ROI/direction_version外，绑定实际主方向向量或配置内容摘要、明确单向候选证据及来源（合成≠真实），同方向版本不同向量/配置不得复用；本轮仅合成准入，不要求真实场地证据、不改M2/M4。补实际live却注入entry参考、用途错配、同方向版本换向量及正常反例。
- C adapter：_validate_d7_candidate当前仅核zone/session/非空ROI/版本、ratio范围、n非负，未核D7返回window/fs/fe/fps与目标窗口、实际共享min_samples/coverage_min、config_version与统计合同、binding_ok、ok与n/coverage一致；可把同会话同区W1真实结果直接传W2，或ok但n=0/coverage=0仍标valid，M4不再单独核样本。最小扩展候选调用所需绑定及配置参数（旧默认不变），明确统计候选输入与本次目标匹配、ok必须满足样本/覆盖/中位合法；非法则missing，不补0。补真实模块生成旧窗结果错用与质量阈值矛盾反例，保持默认pending及#25核心不动。入口非字典identity当前在_verify_identity拒绝后仍( identity or {} ).get而可能AttributeError，巨大fps math.isfinite可能OverflowError，补明确拒绝，不用宽泛except掩盖程序错误。raw_gate_state与final_qualification已接受，不重开。保留所有回归，原5文件白名单内最小修复；若确需上游变更先报告设计检查点。报告新精确HEAD/Tree/Base/diff、针对性反例和双CI，保持Draft，禁止M5–M7/正式评分。
- P1：黄在#28评论7833427698明确接受v3.12全部补充意见（11–19、time_basis、请求错误/结果fault区分），黄方语义会签已完成。待邓明确确认；建议由邓Web方开独立仅两根接口文档的Draft PR（需负责人授权），将达成一致语义写入v0.3，分页选择固定快照token（若仅上界则还须冻结旧窗修订视图）/index降序+offset/limit，修订用revision或内容指纹但须能判新旧/幂等；查询scope绑定会话区域配置版本，Unix/相对时间转换需可信锚点，未知null，HTTP错误与结果fault分离。未生产字段PENDING、5s参数未冻结、M7真实输出schema/字段级映射仍待实现；不自动冻结真实接口。文档确认及独立审查后单独放行W2；不因#28工程整改延误接口讨论，不并行改同一业务文件。
- stash：评论报告基线84a67ca71cfb2e4ad8d3353fb8cec17756d261cc，两文件+276/-151；仍未给stash实际对象hash，继续保留不pop/apply/drop，不带入#28。因旧基线早于#25最终合并，未来先比较stash差异与已合并D7核心，避免重复恢复已验收修改；不要求立即处理，不自动另开PR。

**2026-12-18 v0.3 双方候选语义会签确认及Web文档收口授权（v3.14）**：
- 黄方依据#28评论7833427698接受v3.12补充意见，邓本轮明确回复“ok 那现在要给web agent发什么”，按上一轮确认上下文登记双方候选语义会签通过，授权Web Agent独立分支 web/interface-v0.3-signoff，Draft PR仅修改 docs/CSI本地Web接口.md 与 docs/CSIWeb协作清单-致夏.md（保留路径）。#28仍按v3.13限定收尾，两个PR文件隔离，不等待#28合并才做文档；本轮不代替Agent修改接口文档或创建PR。
- 文档状态标明候选接口语义双方确认（2026-12-18），引用黄方评论及本handoff，真实M7序列化/真实数据/正式评分均未验收，字段未生产项PENDING。§七11–19逐项结论落入正文及协作清单，保留D2/D5 pending、D7原始统计已验收而候选集成#28待验收，D8诊断，csi/level=null、formal=false；四独立字段data_origin/run_mode/purpose/formal_scoring_permitted，顶层window_config/rules_config_version、A/Critical/V/V_score、local/scoring双资格、config_not_ready、四态及未知null/真实0；n_excluded_pairs不造值，未确认的排除计数与实际M7映射明确PENDING。
- W2建议合同具体化：只读同源GET、现有端点风格和session/zone/配置版本scope，latest逐区、window精确index、series固定查询快照（opaque snapshot token，快照内旧窗修订视图稳定；过期/无效token明确错误并重启分页），index降序+offset/limit、页边界及返回身份；同窗修订优先单调revision，作用域内幂等、重复忽略、迟到旧revision不覆盖，不能仅index或generated_at判增量；revision/token属于本轮文档设计建议非已实现字段，待独立审查。replay手动刷新，可选5s不冻结，窗口相对时间轴不重采样；Unix generated_at与相对last_valid_ts不可直接相减，可信绝对时间锚点及转换前提、未知null、生成滞后/观测陈旧/连接状态分离。HTTP请求错误与有效结果fault区分，明确参数非法/资源不存在/快照失效/服务异常及错误JSON建议（具体代码/边界待审），无数据占位、历史未知资格与最近可用窗口标历史，不回填当前。保留#27批次长度/逐请求身份 fail-closed，W2 JSON过渡不取消阶段五DB；不实现端点、不冻结真实M7 schema，不修改Web源码/算法/CI/PROGRESS/handoff/历史产物。
- 校验两个文档相互一致、所有JSON块标准解析、字段表与示例/门控逻辑自洽（D3双成分、D4阶段参考、D6正向无量纲、D7在线下界、degraded不入V、无综合分值/虚构核查），会签事项对照及剩余PENDING列表；附精确Base/HEAD/Tree/两文件diff及公共双CI，保持Draft待独立审查、不得自行合并或开始W2。W2独立放行后才实现本地只读服务及合成fixture adapter；真实M7消费归W3，板端归W4。

**2026-12-18 #28 第二轮限定增量复审 / v3.15 最小合并门槛（历史依据，两处已通过）**：
- 已接受v3.13主体：解析前后文件哈希、实际loaded轨迹/ROI/生效标定/帧状态等摘要、文件清单双向、完整前缀、D4实际阶段用途、D6方向向量摘要、严格开关/min4、最终资格分列、D7质量阈值及旧入口pending、非法identity/巨大fps，原12+C+FA–FC与双CI实际步骤。受信任单进程、固定输入文件、无并发写入/原地改印记的候选离线构造边界；前后hash并非操作系统不可变快照，不宣称抵抗恶意ABA并发写入或已验板端性能；loaded摘要实际未含dets数组（joint已绑定其消费结果，当前integrate不再消费dets），后续如扩展直接消费需绑定，不另开任务。以下仅两处现有绑定校验遗漏，不全面重审。
- 最小A：trusted_consume存zone_cfgs_snapshot及zone_cfgs_digest，但_verify_trusted_stamp仅核integration_version和_joint_digest，而_joint_digest不含可信印记，_build_d4_scope直接读取snapshot；正常误改快照stage/purpose而未更新摘要会绕过，可能将原live口径改为entry并恢复错误参考资格。消费前严格检查快照为合法字典、摘要存在且重算一致；缺失/不符结构化拒绝，无分值。补实际已构造joint仅更改snapshot（不重算印记），及正常反例。不引入签名/恶意同进程防御，不更改M2/M4。
- 最小B：adapter目前仅对_trusted_window与目标dyn_window，而#25实际统计输出自带window.frame_start/frame_end；同会话同区域旧W1统计若被意外附上W2标记（例如重新包装旧结果），会通过现有标记检查。直接核实际window起止、可信标记及目标窗口三者一致；集成端在附加标记前也可核实际输出窗口。保持现有共享门槛及fps/ROI在集成端核验，不扩大任意字典防伪范围。补真实D7 W1统计+误标W2反例及合法W2回归（现FC1仅旧标记/无标记）。禁止改变既有验收预期。以上源码推导，未本机执行。
- 仅同#28原白名单内最小修改integration/adapter及测试。同步最新main保留handoff，报告新增两反例和现有回归、精确HEAD/Tree/Base/diff、双CI各13/13及集成步骤。达标即ACCEPT WITH SCOPE，负责人明确授权后可合并；无需完整再次审查，未授权保持Draft。合并后回读父/Tree/diff/CI并停工；M5–M7需另行授权，正式评分关闭、D2/D5 pending、D8诊断。真实D4/D6准入、真实参考标定、性能及板端验收仍待后续实验。Web v3.14文档授权不变（尚无新PR），W2 HOLD待文档审查合并及独立放行。
- stash对象hash已由黄在评论7837615025报告：5f7c5c7547495a28d38e614a4162241d01b60a99，基线84a67ca71cfb2e4ad8d3353fb8cec17756d261cc，两文件+276/-151；登记完毕，无需重复提交。保持stash不动，未独立读取本地内容，不恢复/丢弃/带入#28。

**2026-12-18 Web v0.3 文档分支交付预审（v3.16，历史依据，当前仅v3.17收尾）**：
- 独立核验远端web/interface-v0.3-signoff HEAD 6fdbfa7642cf1aed1c95b5451ee1a83b89eb3197、Tree 07d7d2c26a0313e5dd1e1d425aa3c348b0e8e8d7、父2b978988950cce819a5d586077992388459b539b；仅两文档+275/-127，ahead1/behind1，main仅新增handoff。push CI 50279163992实际13/13，3个JSON标准解析通过。open PR仅#28，Web Draft确未创建；工具空操作失败为Agent自报。继续使用原分支，先查是否已有PR，优先用GitHub CLI（若已安装登录）或有效工具创建Draft，失败再手动入口，不反复空调用、不重建分支；本轮审查方未代建PR。
- 合同预审只修既有语义落实，不重开会签：5.1/5.2/5.3 明确实际查询及回显参数绑定session/zone、config_version、rules_config_version、窗口配置身份（可用稳定scope_id映射，不把规则版本当参考版本）；revision作用域同样绑定，快照token绑定查询条件与固定版本视图，不能单靠index上界保护旧窗修订；W2须实现固定快照或等效冻结结果，不能以“尚未实现token”作为弱一致分页放行。明确同revision不同内容冲突及迟到旧revision。固定快照/参数/错误示例自洽，补会话发现或W2可执行会话枚举约定，保留只读GET及逐请求身份校验。5.3 generated_at为Unix生成时刻，生成滞后展示按当前绝对时间与生成时间之差，不等于末观测时间差；观测陈旧仅可信时间转换后可算，回放不判实时过期。
- 统一metrics域级双资格路径（C为eligibility嵌套，A/B缺字段）及实际集合对应；明确raw_gate_state与final_qualification，C因关键D1不入V_score且仅3域而候选不可评估，status按not_evaluable并允许可靠原始值/单域候选分值展示，禁止综合分值；修正§三“无分值”歧义。历史实际存有资格则如实回放，只有缺证据才null/未知；不将W1简化历史fixture限制写成W2/M7永久规则。C降级使用现有partial_exclusion_lower_bound等实际口径，无GT det_coverage保持N/A、不造检测召回；三例按固定fps精确frame/fps、同scope固定window_frames/step_frames/coverage_min/min_samples、index与边界一致，D7在线下界不得超过截至窗末的实际观测时长（当前A 42.5s >13.97s），分值示例保留计算精度、展示舍入；D3增长basis与实际窗口一致。保留D2/D5 pending、D8诊断、D7 #28待验收、CSI/level=null、formal=false，未生产字段不伪造。两文档同步，保留阶段五数据库要求及M7/W3真实接入边界。以上为预审合同修正，非重设计。
- 按v3.14原两文件白名单修订后创建同分支Draft，报告精确Base/HEAD/Tree/diff、11–19对照、3 JSON语义验证及新增分页/修订/配置身份/时间合同例、双CI实际状态。未生成PR编号前不称正式验收；未经授权不合并、不进入W2。#28独立v3.15两处门槛不变，双方会签不重开，后续真实接口待W3。

**2026-12-18 #29 Draft创建及v3.17限定合同收尾（历史依据，主体已通过，当前仅v3.18条件合并）**：
- 原分支web/interface-v0.3-signoff，HEAD fb8f8d50f5886736b9d948eb8e9ba72fe0b14f40、Tree a2884f12aa6271bb48ad8b28ba3e778c3db9c1fb、父6fdbfa7、merge base2b97898；两文件+323/-136，ahead2/behind2，push实际13/13。Agent重复空操作无法创建PR，审查方按原授权查重后代建#29 Draft并补正文，回读open/draft/mergeable/HEAD一致；PR CI 50289742998 queued。不得重复建PR。三个JSON独立解析通过；时间新鲜度、历史资格可回放、C not_evaluable、无GT N/A、D7下界修正、五元组原则、revision冲突原则接受，不重复整改。
- 最小A：恢复已双方会签的metrics域级local_eligible/scoring_eligible两布尔（统一明确路径），不能以自定义域级raw_gate_state/final_qualification替换。raw_gate_state为窗口M4原始门控；final_qualification为窗口M3后候选综合资格，明确候选资格布尔/理由（例A候选满足，B/C不满足）；V是原始有效域，V_score是归一化最终有效域，参考缺失可令V含某域而V_score不含，禁止“仅final_qualification=scoring_eligible可进入V/V_score”合并两层；局部可展示与原始资格/最终归一化资格分离，D7原始统计可展示不自动入V。按真实M4/M3语义修A/B/C及协作清单，补一个V≠V_score可核验例/说明即可。C关键D1降级且不足4，不给综合资格；D1 raw peak本身为可靠下界（标注lower_bound/排除原因），不要另造一个与peak不同的“真实下界”字段当已生产。
- 最小B：删除5.2“未实现token前以index上界约束”弱一致残留，明确W2必须冻结修订视图（token或等效）；端点表给出真实可调用候选五元组参数/稳定scope_id映射与snapshot token传参、返回身份；区分/sessions、/zones、/health等发现端点与结果端点，不暴露实际内部目录路径。明确同index不同配置分开、同revision不同内容冲突及迟到旧revision不覆盖；不扩新功能。例A/B/C补完整共享window_config（window_frames/step_frames/min_samples/coverage_min及fps），时间戳按frame/fps保留计算精度展示才舍入，D3非首窗不写first_window（核实际源码字段或标PENDING）；保留其他已通过内容，不重复设计。仅两文档。真实M7字段映射PENDING，正式评分false，W2不开发。
- 同#29原分支提交限定收尾，保留最新handoff，交精确HEAD/Tree/Base/diff、JSON及语义断言、双CI各13/13后限定复审，未授权不合并，不开始W2。#28原v3.15两处门槛及算法授权不变。

**2026-12-18 #29 限定终审 / v3.18 条件合并（历史依据，两处门槛已通过）**：
- 精确HEAD 8d2e6bbc923eb24247850f491f3e9f2e767a14af / Tree 21ee6d092e01ff4776f78a6daa260b50bee0703f；累计两文档+350/-139，末次+101/-77，双CI各13/13及3 JSON解析通过。接受v3.17主体：双资格与窗口级资格独立、V/V_score分别判定、C降级下界及不可评估、固定修订视图、revision冲突、会话发现、完整窗口配置、时间轴/D3 basis。审查方代发Agent交付补记及终审评论7841369469，创建评论阻塞已解除。无需重复提交评论。
- 仅两处文字/示例门槛：A raw_gate_state既已定义为M4原始输出，须采用实际词表fault/unavailable/partial/computable（M3原样透传），A因非关键域待决为partial；B/C为unavailable（标定无效/关键域缺失），域级degraded保留，final_qualification独立（A candidate_met，B/C不足）；不可将passed/degraded/failed说成实际M4状态。候选Web final_qualification词表明确属于拟议载荷、实际M7映射PENDING。B §5.1 “后四项配置身份”实际只有三项配置，采用明确的scope不透明ID映射config_version/rules_config_version/window_config内容身份，session/zone另传，完整五元组绑定并回显；/sessions返回可选scope、/zones按session/scope发现区域，结果端点核完整身份。首次series不传snapshot，后续原样回传并绑定同查询条件（offset/limit分页控制不属于筛选身份）；非分页端点snapshot可选，若传则校验其适用范围。禁止弱一致分页，保持原已签语义，不扩端点。min_samples=200仅合成示例配置不冻结默认；六位小数为文档示意，实际计算未舍入；不新增整改轮次。
- 仅同#29两文档最小修订、同步最新main保留handoff，三个JSON解析、以上词表/作用域断言及精确新HEAD双CI各13/13通过后即技术ACCEPT WITH SCOPE。负责人明确授权后合并，未授权保持Draft；仅在无其他业务漂移/冲突时执行，回读main/Tree/父/diff/CI并报告。W2须合并后另行授权，不启动真实M7/W3或正式评分。#28 v3.15最小门槛不变。

**2026-12-18 #29 最终 ACCEPT WITH SCOPE（v3.19，历史依据，已合并结项）**：
- 精确HEAD feac35d2363c2d45bd6020bb52bacedeb52bcbcc / Tree 4bbbd4022dc260046a19cd94073f64c97c562316；累计两文档+360/-139，末次+35/-25，双CI各13/13及3 JSON解析通过。v3.18两处合同门槛已完成：M4实际词表及A partial/B C unavailable，final_qualification独立候选字段；scope不透明ID映射三项配置、session/zone另传，首次series不传snapshot、续页原样回传、offset/limit不属筛选身份、非分页可选且核适用范围，合成参数与时间精度声明。按限定收尾验收，不再追加文档整改。真实M7映射、live锚点、未生产字段及正式许可仍PENDING；W2实现时固定修订视图、完整身份回显、旧revision/同revision冲突、原始V与V_score/最终资格分别消费，不能将候选示例当已验证真实结果。
- 负责人明确授权后刷新main及PR，确认已审HEAD未漂移、两文档实际diff不变；普通merge保留最新handoff，必要分支同步仅合入handoff并核精确新HEAD双CI各13/13，业务漂移/冲突/失败停工。合并后报告merge SHA/Tree/双父/实际diff/PR closed merged/main CI；未授权保持Draft。合并回读后由负责人另行放行W2，只读本地服务与合成fixture接入，不消费真实M7、不进入W3、不取消阶段五本地DB。#28仍按v3.15最小门槛执行，M5–M7及正式评分继续HOLD，无其他工作线扩张。

**2026-12-18 #29 正式结项及W2开工授权（v3.20，当前唯一Web实施任务）**：
- #29 merge c7e3f6aac681f9c8751fd4c9b75338367c90f20c，Tree f859653f5281fb21aac967a0cf401d2057b9d1bc，双父5dfc48874e1ccd0303cd3dce292aa38769ae5126+feac35d2363c2d45bd6020bb52bacedeb52bcbcc，main两文档+360/-139，HEAD到merge仅handoff且v3.19 blob一致，merge及v3.19 CI各13/13。ACCEPT WITH SCOPE/CLOSED，不再改根接口文档或主动开W1债务PR。#28仍v3.15，算法及硬件线不变。
- W2从最新main独立分支 web/local-dashboard-w2，独立Draft。前置阅读已合并v0.3两根文档、W0架构02/计划04、W1 provider/types/store/viewmodels及测试。选Python3.11 stdlib薄服务、JSON+内存索引/Repository抽象、Vue3/Vite/TS既有前端；开发机build，服务同源托管dist及GET，Vite开发代理可选。W2仅本地合成数据synthetic/debug或candidate，不读取authorized/真实M7、原始视频、历史算法产物；不评分不归一化、不写数据、不接板端；阶段五DB不取消。范围 code/web/server/、fixtures/、tests/、新增W2说明/evidence/独立子目录及README，frontend/src/providers、types、state、必要pages/viewmodels/components及相应测试/fixture、vite config和测试脚本；保留W1证据，禁止重做UI；依赖默认不增，确需变更先报；根接口文档/算法/RQ3/公共CI/PROGRESS/handoff禁改，不提交dist/node_modules/缓存/临时结果。
- P0.1 Repository与发布：合成fixture至少两session×两zone、多窗/四态/真0与null/降级/历史有资格及未知、同index不同scope、revision更新与冲突；明确synthetic来源、有效帧及配置，未生产字段null/PENDING、不借真实结果；固定严格JSON解析、拒非有限/重复键/非法类型，验证五元组/窗口边界/版本/集合与许可；索引以session/zone/scope/index组织，scope服务端稳定映射三项配置内容身份（不能直接信文件名或路径）；可重建索引、原子发布约定、半写/损坏/冲突隔离及明确故障，不以旧结果假装新结果。读期间一致、同revision同内容幂等、低revision不覆盖、同revision异内容显式冲突；不同scope/来源不混。实现可测的刷新和线程安全不可变发布视图，保留未来DB抽象。
- P0.2 七GET：/sessions,/zones,/result/latest,/result/window,/series,/quality/latest,/health（按v0.3）；无结果latest按no_data，未知资源404，非法参数400，快照失效409（W2选择），服务故障5xx与成功结果fault独立；无外网或写端点，返回完整请求身份/配置/窗口/revision，发现端点不暴露内部路径。series按index降序+offset/limit，首次创建不透明snapshot token并冻结当时具体修订内容及顺序，不只是最大index；续页核session/zone/scope/metric/from/to等筛选身份（offset/limit不是筛选），插入/修订旧窗不改变旧视图，新查询见新值；过期/无效/越作用域按合同拒绝，非分页token可选且核适用范围。给出页长/请求长/文件大小与数量/快照TTL、数量和字节预算/并发上限、清理及超限错误的明确可配置工程值和测试，不无限缓存，不伪称板端指标。默认127.0.0.1，LAN须显式授权开关且非公网；仅白名单目录/安全静态路由，拒绝目录穿越/编码路径/符号链接逃逸/未知路径，禁止目录列表、任意路径参数、任意CORS，错误不泄漏绝对路径。公共CI不改。
- P0.3 HTTP Provider：沿用DataProvider抽象，显式配置fixture/http，默认实际服务部署走HTTP（fixture演示独立且明确标识），失败不回退伪成功；Vite代理可选。按现有domain/viewmodel适配v0.3，不另造算法；会话与scope显式选择/请求参数并参与缓存及generation guard，逐请求核session/zone/scope及三配置身份、index/revision、snapshot绑定，缺失/错配/低revision不能覆盖合法数据；总览身份或同步窗异常三KPI null，合法独立卡片保留，趋势不取异常卡；历史逐页使用同token、处理失效重查、保存资格如实回放而未知null；保留W1所有竞态与离页失效。现W1 qualityReport按session、实际GET按zone，按区域调用并校验，不虚构跨区统计；health只证明服务，设备真实状态/型号缺字段则unknown；headcount/面积/帧数等若v0.3未生产一律null，不拿密度/域分值替代；series可在冻结窗口摘要内保留有依据的原始字段，若需改变已签metric/端点或M7 schema先停设计检查点。明确源/运行/用途/正式许可及原始门控/域双资格/V与V_score/最终资格、D3双成分/D4参考/D6/D7 pending/D8诊断、四态/真0/null、人工核查证据、时间基（生成滞后/观察陈旧/连接三分，replay不判实时陈旧，未知live锚点不算）；不硬编码阈值/计算分值/提供CSI level，formal=false。
- P0.4验收：Python3.11本地测试真实HTTP socket（临时端口）、索引及fixture语义、七端点/参数/404/409/5xx与业务fault、两会话两区两scope同index隔离、原子替换/半写/损坏/重复/低revision/冲突、快照跨页插入与旧窗修订保持完整冻结内容及顺序、过期/篡改/跨scope/查询条件、并发/限额/路径穿越/符号链接/静态路由/不泄漏路径；前端单测及真实浏览器HTTP联调（含冷启动、会话scope切换乱序、错误身份、连接失败无fixture回退、历史翻页、四态及回放、375/390/桌面无溢出），保留W1既有102 Vitest/29浏览器回归，不改旧断言掩盖问题，新增W2证据分开。npm ci/typecheck/test/build/check:offline，服务同源dist断网运行且外部请求0；本机按720窗/区代表性合成规模记录内存/响应耗时/快照上限与gzip（<100MB/<2MB是设计目标，记录设备/规模/测量方法，非RK3588实测）；提供Windows/Linux可复制启动与离线测试命令、数据布局/参数、已实现映射与PENDING清单。保留公共13 job，报告PR/push实际CI；W2测试本地证据不冒充公共CI覆盖。
- P0先确认数据包结构/端点映射及存储边界，再同PR实现服务→HTTP provider→联调；如需扩大白名单、改根合同或算法/正式schema先报告最小方案停设计检查点。交付独立Draft精确Base/HEAD/Tree/diff、测试/浏览器/资源/负例证据及未决项，停工等独立审查，不自行合并。W3真实M7和W4板端另行授权；#28及硬件/实验准备并行，2027-01-15检查点不变。

**2026-12-24 #30 W2限定收尾独立复审 / v3.35（ADJUST WITH PARTIAL ACCEPTANCE；仅关闭v3.27残留阻塞项，不重做架构）**：
- #30 HEAD089bea76c814d3407ed0bd295a5b4536f49575e4 / Tree829f4ea8203f306c22cb03057dac92692b6642ad；实际merge base e24b57374e93c2e8db69fcf3e94560003f0a8315（v3.27），相对当前main d1317763afcd673c3a1b500dec1e50f602fa779f ahead4/behind15，尚未同步M6及v3.34。同步cf5bb37355811bf0b8658ef58bb2366ff8e36a48 / Tree9d084bf54645279e9c94b4ba5f5df37296e46b12 双父bc875ae1383da1c64fee4adbe839040bad55e265+e24b573，仅引入8个主线文件、零Web变动；四棵recursive tree未截断，末次增量66文件+1899/-726、累计84文件+15080/-56全code/web；Open Draft mergeable。Push51513008040/PR51513011138各13/13 success，无Web/npm/Vitest/browser步骤。评论8021177154回读；WSL日志base64读取（混杂WSL提示非UTF8），Ran57 OK、symlink实际ok、无skip；Windows Ran57 OK skip1；HTTP browser24/24、W1 29/29、外部请求0、375/390/1280无溢出均核对归档；Vitest126/typecheck/build/check:offline仅报告，未找到独立stdout，本机未复跑。开发机资源非RK3588，2885文件/2880窗口，启动1549.7ms vs1173（+32%）、latest p50 15.1 vs6.9ms/max26.4 vs16.2ms、series20.4 vs44.1ms、工作集86.1 vs86MB；<100MB开发机参考目标仍满足，不可称全面无回退。接受会话scope记忆、scope区域发现方向、重复参数400、合法fault映射、基础水位/排序、有界文件读、线程前信号量、已有回归证据，不重做架构。
- P0.1残留：identity.py L108–149 revision默认1、帧/时间可缺失跳过、last_valid单边null；L161/239 bool(detail_missing)可被字符串绕过；L205–280仅查双资格类型、不查V/V_score成员实际域资格/INMV/state，允许D8入集合、pending域伪造评分、unavailable+candidate_met及门槛1。严格现有W2身份与明确正式null字段、必要window_id/index/revision/边界/time_basis/generated_at、合法S<=W、last_valid帧时成对；fault/no_data缺观测不填造，not_evaluable可靠局部量仍可展示；严格detail_missing布尔，历史保存资格回放，未知与空区分；A/V/V_score/Critical仅D1–D7，D8诊断，域级状态/双资格与集合/分值一致（V可大于V_score），D2/D5/D7默认pending，门槛>=4、raw/final/status一致，零与缺失区分。生成器与仓储独立校验，不重算真实CSI。scope级zones保留S1/B scopeB已会话登记但无结果200/no_data语义（test_server L990），清单[A]下出现B结果不得悄悄载入/隐藏；跨会话scope仍404。
- P0.2残留：repository.py L289–354仅对成功解析raw建revision水位，无同rev hash/冲突记忆，已知最高文件全部删除/损坏且无低rev候选时键消失、latest回退较老index或no_data；同rev跨刷新替换内容无冲突；高rev冲突后低rev可回落。保留已观察键/最高rev/hash/冲突跨刷新，已知最高全删/损坏显式409/5xx，latest/series不回退，同rev不同hash拒绝，明确高rev纠正策略；未见损坏文件不能凭空识别内部rev，保守显式报告/拒绝受影响范围。reload串行或等效原子世代，水位/视图同锁提交，扫描错误不得静默丢目录，manifest缺失/扫描失败旧视图标陈旧、health失败，manifest有界读取，非普通文件不得阻塞；不扩大W4。app.py L152–156 no_data仅校验triple未核非空冻结视图；L336–361冻结全序列再过滤致被过滤掉窗口仍可用token访问（L209/289）；冻结过滤成员或等效适用校验，非空快照变无数据409、合法空no_data、跨scope/过滤越界409。序列检查与冻结同一发布视图，TTL/byte预算/线程限制保持。补已知高rev全删/损坏、同rev跨刷新、冲突后低rev、高rev恢复、并发reload/扫描失败、过滤token越界/空视图实际反例；仅进程内水位。
- P0.3残留：httpProvider L197–204合法200/no_data仍throw Error，Overview/Zone错误态当fault；显式合法空态（可辨别union或等效，无虚构index/revision），无旧值/fixture回退，业务fault独立。L138–150/L175–216/L270–330只比triple，未核三配置内容、latest index/rev/时间、低rev倒写；offset缺失可过、limit未核、total非严格非负有界整数、index可负、from/to缺失当null。逐端点核manifest已知配置身份、rev水位、分页token/offset/limit/total/points/排序/页界、409一次重试。L344–443 pinnedScope未传listZones，no_data跳过身份，quality身份错误在区域try外，window_status/quality_reason未消费；同scope贯穿区域发现/quality/series，合法空先核身份，局部错误显式且不抹掉他区，不能伪造no_data；health/reload独立于业务质量。httpMapping L119–159丢双资格、L195–231 bool/coerce集合、L62–67允许缺正式字段、L247–260允许authorized/live、L275只抑制fault；严格W2身份/状态/数值/双资格/集合、历史unknown、D3/D4/D6单位；no_data/fault或全局证据不可靠抑制提示，合法局部缺失可靠证据仍可双真展示，不自行推断机制3。appStore L83–107 epoch在await后且provider先写scope；选择开始即失效旧请求，store/provider最终一致，快速scope及S1→S2→S1延迟反例。补真实HTTP/browser已登记无数据/业务fault/服务错误分离、配置回显错配、低rev、分页缺offset/limit/非法total、quality空态错配/单区容错、资格矛盾/提示抑制、延迟切换。保持现有UI及375/390/1280/零外部请求。
- 仅code/web，先同步最新main（含M6、v3.35），同步不计业务diff；不改根CI/算法/根合同/PROGRESS/handoff，不接M7生产字段，不做W3/W4；#30保持Draft。交精确HEAD/Tree/Base/增量累计/双CI各13/13（注明非Web）、Linux server无skip完整日志、Vitest/typecheck/build/check:offline/npm ci实际日志、HTTP/W1浏览器及新增反例、同口径资源数字；完整日志可PR评论或原证据路径；无法执行如实标注。通过后单独授权合并回读。#33当前远端HEAD b9897d0df135ce911f8a2ff0e831025ca2d85537（仅观测，P0.5未审），沿用v3.34独立授权；M6 CLOSED，M7-P1/M8/W3/W4 HOLD，正式评分关闭、D2/D5 pending、D8诊断、RQ3原纪律不变。

**2026-12-23 #33 M7-P0限定复审结项 / v3.34（ACCEPT WITH SCOPE；P0证据检查点通过，授权P0.5上游只读留痕；P1仍HOLD）**：
- #33 HEAD06c078ba902cfc46b2881876f91dbcc3ddbbb255 / Tree6e2ea7c7cd161748897ddf861eaf98cef79472cd / Base8e152855c7094a1fa401379df50ad8ad67afa178，ahead4/behind0，Open Draft mergeable；同步a5759e9e5fc02120c4b8ae544906e7c271af1378双父50f29ebbdf1f3539d0f012e8dfbf034c4db8e2fd+8e152855，仅handoff变化；四棵未截断recursive tree对账末次增量仅原两文件+522/-97、累计2新增+1667/-0（test1118/doc549，blob68073f0fb737c0f27db26c1f113fd0dbaed5525d/ca438d7c316c3595f2c91ade3714259109fe7738）。Push50972917624/PR50972923186各13/13，csi-rules jobs157362425756/157362443515原始八步各106/138/51/156/100/136/82/164 PASS（933/0 FAIL）；前main CI50836012722 13/13。交付评论7937243456实际回读完整P0 stdout（Python3.12.16、HEAD、命令、63 PASS/0 FAIL/exit0），P0未接CI，独立审查未本机复跑，评论日志为Agent运行证据。数值纠正：B D3 N_stag=2→0.2、growth=2→1饱和、D3=60，D1=50/D4=60/D6≈33.3333，M5 base50.833325（未再舍入聚合，源值已有精度），替代v3.33引用旧20/40.8333。A1/A2真实同源局部关键缺失、B pending触发、B2原始V不足、C8五类错配、C9/C9b结构或证据矛盾、D3两界/缺成分、E窗内有效帧闭区间均有实际报告日志与源码；四身份字段、资格三层、当前历史分离等设计接受。P0证据检查点通过，不等于生产M7/schema/Web兼容验收。
- 剩余小项纳入P0.5同轮收口（不单开P0整改）：doc L264称B实际hint存在，源码M4 partial/computable仅fired，B须断言density_hint is None、证据实际D1/可信候选线/全局有限质量及同源匹配；test L599–617无触发对照漏传D6 domain_context，且M5 existing_evidence在正常无触发时可能为含note/空机制键的字典，不能以M6 existing_evidence=null证明普通等级同等可算。保持B同一真实身份/refs/D6准入/门槛/M5配置及新独立tracker，仅改变高密度线，断言两侧均aggregated/evaluated、相同base/adjusted/counter/level、无触发项而非整个existing_evidence为空。C9b顶层V_score删D1为有效结构矛盾反例，但不是原#31 C2 gate拼接本身；另以A1实际gate替换B的gate（只在负例），明确M5对账拒绝、M6非可信证据；不扩大生产范围。A1全局合格/M6 debug不得升格，但可靠源M4仍可独立核验表达；B2保守PENDING。doc L118/315误以adapter快照含local_eligible（实际adapter L210–220只有status/reason/value/scoring_eligible及可选components/unit/samples），不得虚构键；local展示资格映射留P1，adapter_meta实际gating_params不含candidate_test_labeled，完整可信显式配置由调用侧另保留。doc L367–375附加digest不隔离既有scope、L400 D8集合枚举、L492无破坏性结论等，按待会签修正：A/V/V_score/Critical仅D1–D7且D8独立，final V_score来自实际M3，不靠M1密度资格替代；完整静态配置摘要须进入候选config_version身份或后续会签修改scope规则，不能仅附列；M5 config_snapshot动态result须排除，D6方向/准入与D7开关等静态配置纳入身份，schema路径/版本/互操作仍P1待验（v0.3/contract1.2不改）。表中revision正整数非Unix、generated_at独立、window_id及window_config真实路径，补必要metrics/quality/weights/confirmation字段待P1；不宣称已兼容/已冻结。无需重新验证已接受的A/B/C主体。
- **P0.5限定实施授权（同一#33 Draft，不另起重复PR）**：同步最新main保留v3.34，以上述HEAD为业务基线；仅新增/修改范围：既有code/scripts/csi_window_integration.py（本轮唯一生产文件）、原#33 code/tests/test_csi_explain_checkpoint.py及docs/CSIM7输出合同与实施准备.md。仅在正常完成adapter的既有返回添加indicator_states_snapshot=copy.deepcopy(built['indicator_states'])、adapter_meta=copy.deepcopy(built['meta'])（两个独立深拷贝，实际同次执行，不重复adapter/门控/归一化、不新增/推断字段）；包括该路径产生真实fault/unavailable；_reject L179–186及region_config_missing/config_invalid等提前返回两键均显式null，D7绑定拒绝经_reject；保持原ValueError及异常行为，不吞异常/不伪造快照、不改已有字段/版本/算法/可信印记/资格/参数；无第三键，不为补丁重开M1–M6。不增加CI步骤、不改旧测试、不新增文件。原输出含缺键的异常态亦保持原状；若快照本身不安全JSON、需要额外生产字段/版本或改计算，停工报告，不自行扩范围。两键是独立可变副本，非不可篡改凭证；保留同次可信调用/身份/配置绑定，P1不能仅信裸回声或外部字典。
- P0.5验收：实际正常B、A1/A2 unavailable、A1b adapter已运行的M4 fault、C7早期M2 fault、C8身份拒绝、实际缺区域配置及D7拒绝出口（能构造则实际调用，不能如实说明源码覆盖/原因），显式null vs 有快照；D7默认与显式候选接线、D1 degraded/零值、全局低覆盖、D3成分与缺失；用真实adapter执行观测或独立对照核实新键等于同次实际产物、一次执行且非mock成功；深拷贝双向/嵌套隔离（修改新键不污染joint/loaded、原gating/scores/d7_online及下一次消费，反向亦然）；实际基线与补丁同样输入/配置/窗口对照，剔除新增两键后原输出深相等（旧版用独立worktree/可信基线，不手写期望），M5/M6输出与确认结果不变，合法场景严格JSON allow_nan=False；明确未产字段PENDING。保留63主体断言，完成上面小项与新测试，原8步回归实际执行、双CI各13/13（P0/P0.5仍未接CI，独立完整stdout需HEAD/命令/Python/exit及评论），交精确HEAD/Tree/Base/实际增量累计/白名单/对照证据，停工Draft待独立审查，不自行合并。通过后才另行授权P1 csi_explain/schema/test及CI等，Web接入后置。#30仍bc875ae1383da1c64fee4adbe839040bad55e265 Draft，v3.27不变；M6 CLOSED、M7-P1/M8/W3/W4 HOLD，正式csi/level恒null/formal=false、候选参数未冻结、D2/D5 pending、D8诊断、旧stash及RQ3/硬件纪律保持。

**2026-12-21 #33 M7-P0独立复审 / v3.33（历史裁定，当前以v3.34为准）**：
- #33 HEAD50f29ebbdf1f3539d0f012e8dfbf034c4db8e2fd / Tree7ad4d587bb2a4794f0ee6335170134d80b218932 / Base6da51d2b21017cbc13abc0acf6c5aa80fcdf8b04，ahead2/behind0，Open Draft mergeable；完整recursive tree未截断，唯一新增checkpoint test844行（blob8f553f39282d983492e116d9e5b224e2aff1f288）、设计doc398行（blob02b9c20348d83d00a65b3c4c686392b4843524f9），累计+1242/-0。Push50832608210/PR50832721066各13/13，csi-rules jobs156883485491/156883874506原始日志八步106/138/51/156/100/136/82/164条PASS（各933、0 FAIL），前main CI50747813102各13/13。P0未接CI，源码静态48断言（44直接check+4 null_contract），Agent报告48 PASS/0 FAIL，PR正文/文档仅摘要，尚无原始stdout且PR无交付评论；未本机复跑，不能声称独立执行。A1配置层关键D3缺失、A2真实D6样本不足均实际调用trusted_consume→integrate→M5→M6，接受证据路径设计；A1b实际fault边界、B pending及M5手算方向、D多触发及D3单席位设计通过主体审查；不是生产M7输出验收。
- 限定A（doc L210–224,301–319/test L279–339,L365–498）：文档仅允许fired+density_hint发布，错误吞掉B合格pending仅fired的即时提示，与已会签机制3独立于N确认冲突。分列原始mechanism3与原始density_hint（不存在保持null），M7 human_review可在严格核验同源、实际D1可靠、usable严格true/coverage有限达门槛/有效标定、可信显式候选线、无身份/证据/资格矛盾后按已产出fired证据即时表达，不重算触发、不伪造density_hint；A1/A2局部缺失与全局失败分开，B2不足域只fired的发布策略明确为保守暂不发布/PENDING待会签，不能一概把所有无hint都禁掉；empty_valid_set必无可靠D1触发，unmatched分支静态分析标未实测。A1测试L330和doc L224误称全局质量不达标，实际全局合格但M6中断仅debug，改准确。C9 M5单字段篡改不等同#31原始M4 gate拼接；补原#31同构gate/顶层矛盾独立负例，及区域/窗口/参考或配置错配（C8现仅session）；A2/B补严格全局质量/标定/同源D1实际证据断言，B确认普通等级pending但拟可信提示成立，至少一组无触发对照；用P0测试级证据检查明确区分干净M4与矛盾，不写生产模块、不升debug、不重复驱动M6。
- 限定B（doc L235–270,288–348）：纠正已会签四字段为data_origin=synthetic、run_mode=replay、purpose=candidate、formal_scoring_permitted=false，candidate/candidate_only独立附加；不得用data_origin={synthetic,replay}/evidence_class替代。Web v0.3 final_qualification顶层是candidate_met/candidate_not_met/not_evaluable枚举，上游布尔/reasons另存；domain_sets.A/V/V_score/critical、window_config与time_basis等已定路径逐项列映射，候选base/adjusted/等级属于扩展非现有v0.3可直接消费；不宣称无破坏性兼容，列须双方会签/版本迁移及W2保持不消费。local_eligible表示局部可计算展示，不能等同raw V或adapter.scoring_eligible，后者亦不能直接等同最终V_score；明确raw资格与最终归一化资格，未知留PENDING；三层原因分别来源，D2/D5 pending、D7默认与显式区分、D8诊断。候选分值当前发布同时要求M5可信聚合及M6当前有效且同源，rejected/interrupted/not_evaluable/旧窗时即使M5数值存在也不得发布为当前，保留必要debug；denominator/weights空集合与null约定统一。config_version+digest仅附列不能自动隔离现有Web scope，明确综合静态配置身份纳入scope既定三配置身份的版本/内容策略（含ROI/标定/参考digest、门控/M5/M6静态快照，不含每窗结果），提议而非冻结。明确schema草案顶层路径、必填/类型/null/枚举、schema版本候选及结构/语义校验策略；原始字段缺口保留，不写schema生产文件。
- 限定C（test L282–291,429–472,508,752,774–816/doc L86,96,173–181,204,245）：last_valid_frame必须限制于本窗闭区间，缺有效帧null，不能取历史前窗末帧；补末帧missing但仍可用及空观测反例，确保last_valid_ts非end_ts；B2是M4原始|V|门槛，不写|V_score|，实断言V数量而非文案；修正D4注释0.5→1.0、M4越线文字方向、D3/分值等测试中or -1把合法0当缺失的断言，B固定实际手算D3=20、base≈40.8333（用未舍入实际输入的误差口径，不用显示值计算），D3成分两参考界及缺一成分反例可实际调用已验收M3函数或复用其现有真实负例注明范围；区分候选合成测试与真实采集。核实字段来源真实键路径（joint.meta.session_id等、trusted_consume位于integration），对两个拟新增键深拷贝只读快照的适用出口/身份/版本/配置及必要其他字段做清单；早期reject/fault/缺配置出口不能伪造快照，未执行adapter则null/明确缺失，若仍不足列PENDING，不声称现有未实施补丁已过回归。仅提案，生产修改另授权。
- 仅原#33新增的docs/CSIM7输出合同与实施准备.md及code/tests/test_csi_explain_checkpoint.py，禁止新增文件/改CI/旧测试/M1–M6/Web/根合同/PROGRESS/handoff。同步最新main保留v3.33，交精确HEAD/Tree/Base/diff、双CI各13/13、P0实际完整stdout（PR评论代码块或可核验附件，带命令/环境Python版本/exit code/HEAD）、实际新增反例证据及发布交付评论；保留原48主体语义，修正标签与统计。停工待限定复审，不自行合并；通过后单独审查授权最小上游留痕补丁与M7-P1。M6 CLOSED，#30仍bc875ae1383da1c64fee4adbe839040bad55e265 Draft、v3.27授权不变，W3/W4/M8 HOLD；正式评分关闭，D2/D5 pending、D8诊断，候选参数未冻结，旧stash与其他工作线纪律保持。

**2026-12-21 M7独立任务书 / v3.32（原授权保留，#33收尾以v3.33为准）**：
- 基线 main f9168b87d582f3838069d621ec4121d614729779 / Tree 504238e354b7664c8e217a179291b2b22139880b / handoff v3.31；CI50745820062 13/13 success；#32 Merge67a373079443255d8c7cb33bca240601959babea已CLOSED。#30 HEAD bc875ae1383da1c64fee4adbe839040bad55e265 Open Draft，保持v3.27。依据docs/RQ2第三批CSI工程拆分.md L290–303（M7只读组装、e01–e04、缺中间态停工）、docs/CSI指标公式对照.md L219–241/L392–402、docs/CSI本地Web接口.md §一–五与会签补充，及已验收实际模块。先在最新main（含v3.32）开独立分支rq2/csi-explain-v1、单独Draft PR；本阶段仅新增docs/CSIM7输出合同与实施准备.md、code/tests/test_csi_explain_checkpoint.py（stdlib执行式证据测试，可复用现有fixture helper；不改旧测试/CI，不提交临时数据或大日志）。M7-P1 csi_explain.py/schema/test_csi_explain.py及CI追加一步留下一轮明确授权；不提前写生产实现/改上游/改Web合同。P0交付后停工复审，不自行合并。可用同一Draft后续承接P1。所有合成测试须标注synthetic/replay/candidate，非真实采集/正式评分/部署。
- P0.1实际缺口：integrate_window L940–962调用adapter→M4→M3，但L987–1021仅返gating/scores/sets/identity等，未返完整built.indicator_states/meta、M2四轴原因和所有M1原始/窗口质量/last_valid信息；adapter L405–435有window_ok、coverage、usable、calibration、D8等留痕，且window_ok对未知coverage/usable宽容，M7可信提示须严格usable is True、coverage有限且>=共享coverage_min、实际标定/密度资格可靠，未知不放行。M4 L235–301仅首个原始机制2证据，机制3严格>候选线，critical missing等两分支输出density_hint，其余可能只有mechanism3 fired；M5 L584–619透传含不可聚合/矛盾证据，M6 L925–986中断全部debug、普通确认human_review_recommended不同于Web可靠异常提示。不得从M5/M6 debug提升、靠候选分/等级生成Web提示、靠裸echo匹配声称同源。设计可信单次调用/冻结快照交接：实际trusted_consume→integrate_window→aggregate_candidate→LevelTracker（同scope顺序只消费一次，M7只读），实际同源输入/配置/质量/原始证据/版本/窗口一致性可核查；不得重放有状态M6求证或调用方自报gate/floor/资格；必要时从已验证的joint/loaded同窗原始快照直接读取已有值，若必须额外调用adapter仅作为P0只读验证对照并记录，P1生产方案优先保留原执行快照不重算。若现有返回不足以安全绑定，登记最小上游只读留痕补丁提案（字段/文件/理由/反例/影响），不擅改#28/#31/#32。
- P0.2实际同源证据（非手拼结果、非mock/monkeypatch成功、非#31 C2拼接）：使用现有test_csi_window_integration/test_csi_level/test_csi_aggregate helpers，以合成dets/trks/frame_status/标定/zone_cfgs/共享配置构造完整链；优先走D1可靠而瓶颈D3轨迹不足或corridor关键D6无可靠方向等自然缺失，非首窗避免D3增长首窗fault，实际gate unavailable/critical_domain_not_valid、D1∈V、机制3 fired和density_hint真实产生、M5 not_aggregated、M6无当前候选/confirmed（debug），保留源头证据证明独立人工核查可表达而不等N；不得为通过拼接字典，若现有入口无法构成场景如实BLOCKED并定位。另验证全局质量通过且普通等级pending时实际mechanism3 fired（不要求density_hint字段存在），正常M5/M6链与N=3确认不受机制3影响；D1等于线/低于线/未启用、低覆盖/usable=false、标定无效、degraded D1、fault及错会话/区域/窗口/配置/证据矛盾（含原C2）必须禁止可信提示；区分raw gate不足域等分支仅fired证据和正式density_hint，提出覆盖表及保守映射，未经验证不提升。M5实际G11多触发D1/D6候选>=及max floor、非关键不适用、关闭态、不可聚合不声称应用；D3两成分原始值/单位/0–1分值/权重/参考快照与0–100域分数从同一实际M3/M5读取，缺一整域missing、两成分不计两域；M4原始阈值严格不等号与M5归一化>=分列。回归M6 164 PASS及csi-rules原8步；P0测试本机实际stdout/exit code、环境/命令、可复现fixture和每场景实际字段证据；CI未接P0，双CI各13/13仅证明原回归，不冒称P0已CI执行。
- P0.3合同设计交付：逐字段矩阵（目标JSON路径/类型/null条件/实际来源模块+路径/版本身份/转换规则/正反例/READY或PENDING），候选schema兼容v0.3与后续扩展提议，不冻结或改既有根合同。session/zone/window index/frames/FPS/真实last_valid_frame及视频相对ts（无有效观测null）/生成Unix时间/显式revision/参考内容digest与实际门控、M5/M6候选参数完整版本/内容快照；scope由Web服务生成，config_version须区分同版本不同静态配置（提出稳定内容身份与兼容迁移，不更改#30）；generated_at/revision受可信调用/写入方提供，不猜时间、不在M7维护持久修订；数据四字段synthetic/replay/candidate/formal=false。A/V/V_score/Critical分列且严格子集，raw_gate、最终资格candidate_met/candidate_not_met/not_evaluable、M5 aggregate_state、M6 evaluation_state分列；status=ok含partial/pending合格，真实不可评估not_evaluable、实际fault与传输错误分开，no_data由服务无结果时产生、历史未知与空集合区别，拒绝/旧窗不得发布为当前。D1 peak非mean评分、D3两成分、D4阶段参考及速度、D6无量纲、D7已验收候选接线显式开启/默认pending、D2/D5 pending、D8诊断；域级local与scoring资格按实际来源和最终V_score设计明确两层或另列raw资格，避免V\V_score误读；三层原因、raw单位/未舍入INMV/权重Σ/分母、缺失null真零0、未生产n_excluded_pairs/GT N/A等PENDING；候选base/adjusted与instant/confirmed/history/count/required/confirmed_at/expired/降级从M5/M6透传且无当前资格时当前候选null；formal csi/level恒null、formal=false。普通确认人工确认建议和Web human_review异常提示严格分离（evidence_checked/recommended双严格布尔及来源摘要、证据不足false；不生成管理建议）。定义JSON Schema draft及语义校验分工（schema只验证结构，跨字段/集合/有限数/身份需程序校验；P1再选验证依赖/CI方案），e01–e04、错配/污染/四态等验收矩阵、与已会签Web字段映射/冲突及PENDING清单。禁止数据缺口靠假数据填充或根合同历史段落静默覆盖。
- P0裁定门槛：实际同源高密度∧关键缺失及高密度∧pending正链、全局失败/矛盾负链、多触发/D3与字段来源可核查、明确缺口和最小提案；未得到可信证据或需修改已结项生产文件即HOLD相应P1，不通过则报告阻塞而非造证据。交精确HEAD/Tree/Base/实际diff/双CI/原始P0运行日志或精确评论/契约文档路径、逐项PASS/FAIL/BLOCKED；原PR保持Draft不自行合并。M7生产实施P1/M8及W3/W4 HOLD；#30按v3.27继续，仅后续同步最新main，不抢跑M7。旧stash保留，D2/D5 pending、D8 diagnostic_only、正式csi/level恒null/formal=false，候选阈值40/70、N3、min4及任何测试密度线未冻结；RQ3/硬件采集/无新训练量化纪律不变。

**2026-12-21 #32 M6正式合并回读 / v3.31（历史结项，M7后续以v3.32为准）**：
- #32 已普通merge至main，Merge 67a373079443255d8c7cb33bca240601959babea / Tree 982cab9d7de36ce6273a2ed2b33028dadc97b89c；双父030b70f04da8c271fd1a7ad6b93d0a757a6dafb1（v3.30）+66b29482c07dc97c07fd6c93e5fece2d1f3c9c94（已验收HEAD，Tree ef0da12072f5c9bc52d924270a00b2ead5910de9）。PR merged=true/closed，评论7903945345回读。三棵完整recursive tree（均未截断）对账：相对第一父仅3文件+2210/-0（CI2/level1041/test1167）；相对已验收HEAD仅handoff变化；业务blob CI84920e2e2e51ba45ac1852958edb6225849a97cb / level71f0bf3e590d12d674ff5a7ee772113a00647b7e / test66f10af6032cd6470f0297797857af4d9695aead一致，handoff blob0531a2f0e378eaac167e4bce59c787fd6b995c9e与第一父一致，无额外文件变化。main Push CI50743664888绑定Merge、13/13 success，csi-rules job156584420170原始M6日志实际164 PASS/0 FAIL，终审C四断言全过；前main CI50741749001 success。独立远端核验，未本机复跑；本地stash保留为Agent报告，未独立核验。M6正式CLOSED，不重复派工。
- 接受范围沿用v3.30：受信任进程内固定离线合成候选等级及持续确认；正式csi/level恒null、formal=false、candidate_only=true；40/70、N=3、min4等参数未冻结；真实W4仅为门槛对账拒绝与恢复证据，不外推真实质量效能。M7仍HOLD，下一阶段独立任务书须首先核验M4→M5→M6同窗可信机制3即时提示（#31 C2矛盾仅debug，禁止升格）、多触发及D3组件/资格边界、完整输出字段和M7/Web接口映射；先定合同、证据与验收范围，再授权实施，不因M6闭环自动启用正式评分或修改已验收模块。黄停工待专项任务书，不自行开M7。
- #30 W2仍bc875ae1383da1c64fee4adbe839040bad55e265 Open Draft，v3.27授权及整改范围保持；后续同步已合并M6及最新handoff，W2仍以既有合成数据/HTTP合同验收，不提前接入M7正式输出；W3/W4 HOLD。#28/#31 CLOSED；D2/D5 pending、D8 diagnostic_only；RQ3 A1等设备到货证据，A2/A3备用、A4结项；无新训练/量化、无参数冻结，旧stash保留。

**2026-12-21 #32 M6终审单点确认 / v3.30（历史合并授权，已由v3.31结项）**：
- #32 HEAD 66b29482c07dc97c07fd6c93e5fece2d1f3c9c94 / Tree ef0da12072f5c9bc52d924270a00b2ead5910de9 / Base a9ba80e4431abc8fc09d73338d31636881506f66，ahead7/behind0，Open Draft mergeable。同步提交1e8cc03410944055f9d78067fc0ca66db2dc5c9d双父b898451760615777f8e573671aba3baf5633c6db+a9ba80e，四棵完整recursive tree对账仅同步handoff blob990345fd72a99e9ac635108c3888791902bfb00e；末次业务增量2文件+54/-4，累计3文件+2210/-0（CI2/level1041/test1167），最终blob CI84920e2e2e51ba45ac1852958edb6225849a97cb / level71f0bf3e590d12d674ff5a7ee772113a00647b7e / test66f10af6032cd6470f0297797857af4d9695aead。Push50740251294/PR50740257015各13/13，csi-rules156573531005/156573549724实际M6原始日志各164 PASS/0 FAIL；前main CI50733899680 13/13。评论7903435189已回读。末次实际patch在end_s=fe/fps捕获OverflowError并isfinite，非有限观测时间在状态提交前结构化拒绝；evaluated/idempotent_replay均传rollback=snap；安全fallback window_end_s经_finite_or_none。新增完整身份synth_pair(10**307,W=S=10,fps=1e-9)反例4断言实际通过（拒绝/JSON安全/状态无污染/合法首窗恢复）。A/B/C全部通过，原160条及真实多窗合成接线保留，关闭技术整改，不再扩大范围。独立远端源码/patch/tree/CI原始日志核验，未本机复跑。
- 限定验收仅受信任进程内固定离线合成候选；未舍入adjusted、40/70等号归高、N=3同级连续确认、重叠W/S、视频相对时间、同源成对核验与可信显式配置、隔离作用域/水位/恢复/历史过期、机制2静态隔离及机制3可信证据与debug分列、正式csi/level恒null/formal=false/candidate_only=true；阈值/门槛/参数均未冻结，不是真实标定/准入/效能/管理建议。真实W4为受信任调用预期门槛5与上游留痕4的对账拒绝，不宣称同配置全部实际质量失效。机制3真实同源并发缺失提示及完整资格证据仍须M7前独立专项设计，#31 C2矛盾仅debug，不提升。
- 仅授权黄将原#32已审HEAD合并main：先刷新main与PR HEAD、保留最新handoff及其他已合并内容；若main仅此handoff更新，可直接普通merge（不squash/rebase、不force push）以保留已验HEAD为第二父；如有业务基线变化或需新增业务提交，停工回报复核。合并前确认当前PR HEAD仍为66b29482...、Draft可转ready、双CI已通过、累计业务仅上述三文件；合并后回读merge SHA/Tree/双父、相对第一父完整diff三文件+2210/-0且blob与验收HEAD逐一相同，handoff保留第一父；main push CI13/13并实际M6步骤及164条日志核验，归档PR merged/closed和评论；旧stash保留，不另改任何业务文件/handoff/PROGRESS。等待独立合并回读后才标CLOSED；M7保持HOLD，不得自行开工。#31 CLOSED；#30仍bc875ae1383da1c64fee4adbe839040bad55e265 Draft、v3.27授权不变；W3/W4 HOLD，D2/D5 pending、D8诊断，设备/采集及无新训练量化纪律保持。

**2026-12-21 #32 M6限定终审 / v3.29（历史裁定，当前以v3.30为准）**：
- #32 HEAD b898451760615777f8e573671aba3baf5633c6db / Tree 040a28eb349ecfc5b61cf3cb8829ebeb7b9909f6 / Base 02f3abe970192fa696f6802403fa0e9fb5dcf9fe，ahead5/behind0，Open Draft mergeable；同步提交1b6f10041caffbbdf3e8d1a91d93be64765215bc双父93256da461913e5789e6bb9cbe88ade88fc54370+02f3abe，handoff blob a57f998157cd645f191c4edfac4a2d034d210b18一致。末次业务增量2文件+347/-90，实际累计3文件+2160/-0（CI2/level1012/test1146），Agent累计+1903为上一版数字，纠正非业务阻塞。Push50640442078/PR50640446185各13/13，csi-rules156259204754/156259217734原始M6日志各160 PASS/0 FAIL；前main CI50603330101 13/13。评论7888668352、7888931976均实际回读。A水位真实生效/恢复及拒绝提示关闭、B可信显式配置/参与域/权重/既有证据/规则版本/机制2两态对账、C缺键/非法首窗隔离/10**400拒绝及report_event回滚、既有真实合成联调均通过指定反例；不重开A/B。真实W4为受信任调用方预期门槛5与上游留痕4的对账拒绝，不称同一静态配置下真实质量失效；M7仍需独立真实同源证据设计，不扩M6。
- C仅余一个时间数值/提交安全闭环（ADJUST，禁止合并至封闭）：level L665–677只查float(frame)有限；L736直接end_s=fe/fps，无对计算结果isfinite校验；L857–860 evaluated实际未传rollback=snap；L987 safe输出仍保留at_s。即使frame本身可表示（如idx=10**307、W=S=10、fe=10**308+9、fps=1e-9），Python计算fe/fps为inf（仅独立验证算术，未运行该模块反例）；现有测试L865仅10**400被前置拒绝，未覆盖除法溢出。M5允许合法整数窗口身份而不验证FPS换算；因此必须在任何水位/计数/作用域变更前校验实际观测时间有限可表示（捕获OverflowError/拒绝非有限），非法时间不推进状态且安全JSON；正常evaluated调用传rollback=snap或等价明确的原子提交保护，safe fallback不得携带非有限at_s。补一个使用现有synth_pair完整身份、frame可转float但除法inf的反例（JSON allow_nan=False、scope/计数/水位不污染，随后合法首窗正常），另核验已有回滚用例。仅原level/test两个Python文件，CI不改，不扩大测试矩阵/算法/其他合同；同步最新main保留v3.29，交HEAD/Tree/Base/真实增量累计、双CI各13/13及专项日志，原Draft停工待单点确认；A/B保持通过，不再重复派工。受信任固定离线合成候选范围，未本机复跑模块。
- #31 CLOSED、#30仍bc875ae1383da1c64fee4adbe839040bad55e265 Draft、v3.27授权不变；M7/W3/W4 HOLD，正式csi/level恒null、formal=false、D2/D5 pending、D8诊断，旧stash/设备/采集与无新训练量化纪律保持。

**2026-12-20 #32 M6限定复审 / v3.28（历史裁定，当前以v3.29为准）**：
- #32 HEAD 93256da461913e5789e6bb9cbe88ade88fc54370 / Tree 56f5c022514dc2e9f674c2b3115c0b47e665d886 / Base e24b57374e93c2e8db69fcf3e94560003f0a8315，ahead3/behind0，Draft mergeable。同步提交7df1175a2dec75217cc0a6072e4e9c63b53e7c52双父38454eb277865c5b8d48216181d522cda0f7ee46+e24b573，handoff blob2404559fa75adc47bf03460cb214b31afc427089一致；业务增量仅level/test +885/-215，累计3文件+1903/-0（CI2/level932/test969）。Push50602263946/PR50602269474各13/13，csi-rules156139687606/156139705086实际步骤success，独立读两套M6日志各143条PASS；前main CI50597587172 13/13。接受A/B/C主体、原99条及真实合成正反链路、静态floor作用域、阈值0拒绝、历史过期、调试分列；待Agent将交付评论归档。未本机复跑。
- 最小A（level L662–776,L785–806/test L396–429）：已消费index/帧游标与事件水位分离已实现，但consume实际仅比_last_frame_end/index，未将end_s与_last_window_end_s比较。确认W0–2@2.9后timeout@6.0，旧的尚未消费W3–5(3.9/4.9/5.9)仍可累计并确认在6.0之前；同理未来不可聚合打断后该窗可复活、首窗前事件亦须生效。按可信时间水位拒绝end_s<=打断水位（仅未打断且同窗同内容允许幂等），保留正常连续/重叠、同窗冲突、合法未来从1；实际断点后旧未消费窗/同一打断窗/首窗前事件反例。拒绝保持内部状态，不产生当前等级/可信提示；_output L875 human_review_recommended须仅当前已确认的evaluated/idempotent允许，拒绝不能用旧confirmed生成当前提示。
- 最小B（L418–481,L580–600）：已调用实际M5重算，但_diff漏participants、existing_evidence、aggregation_rule_version及机制2关闭态，单改M5 existing_evidence为伪造有限density_hint可经公开consume进入可信证据（非NaN guard问题），同理参与域快照/规则版本可篡改。公开入口用调用方可信显式配置（默认关闭floor/门槛4）重算并以实际结果作为唯一可信输出，成对入口若保留须完整对账含participants/weights/denominator/critical/证据/版本/mech2两态及资格，禁止从待审M5自报配置反向授权（或统一只公开consume_integration，成对测试内部化且不得绕过公开边界）。已有M4 evidence不重算、不修改M5/M4；C2只debug。补实际合法输出单改有限existing_evidence、participants、版本/关闭态及自报floor（无可信显式配置）独立反例、显式合法配置正例；实际w4失败测试明确期望门槛配置来自调用方，配置变化不得冒充同作用域；必要时用同配置真实失效/恢复或显式事件验证，不更改上游。
- 最小C（L401–415,L615–691,L780–783）：缺identity必需键时_scope_of直接索引而异常仅捕获ValueError/TypeError，KeyError未处理；首个无效/错绑输入在完整校验前写入_scope（且拒绝标注unchanged），可能毒化合法后续；禁止未验证身份建立scope或推进可信水位，校验实际嵌套身份/必需键和完整时间数学，再提交，已知同scope合法失效仍打断。超大int合法类型但fe/fps可能OverflowError，须有限可表示的观测时间，公开入口非法配置/身份按既有明确ValueError或结构拒绝边界，不崩溃/不污染。正常evaluated出口未传rollback，补统一提交前安全校验或所有变更出口快照回滚；safe结构不得残留污染。测试删除identity单必需键、首个无效错绑后合法首窗、超大有限整数帧及拒绝已确认无当前人工提示，保持原合格回归。
- 仅原level/test两Python文件，CI不改，原PR32 Draft；同步最新main保留v3.28；新增只针对以上收尾反例，不重构或扩需求，累计业务3白名单，交精确HEAD/Tree/Base/diff、双CI13/13及M6实际日志，发布交付评论并停工等限定终审。不自行合并；M7 HOLD。#31 CLOSED、#30仍bc875ae1383da1c64fee4adbe839040bad55e265 Draft v3.27限定整改不变；W3/W4 HOLD，正式csi/level恒null、formal=false、D2/D5 pending、D8诊断；设备、采集、旧stash、无新训练量化不变。上述反例为源码推导，未独立执行。

**2026-12-20 #30 W2集中复审 / #32 M6首轮复审 / v3.27（#30仍有效，#32以v3.28为准）**：
- main更新前 bf216c10b24aadc5af47a2058409c90e0d88a77e / Tree 3771d121274f2016d62454e3201169029ca55d4f，CI50590363788 13/13。#31 M5 CLOSED不回开。#32 HEAD 38454eb277865c5b8d48216181d522cda0f7ee46 / Tree 1a15551e07dd0a51f687e271f71bc85f33089806 / Base bf216c10，ahead1/behind0，3文件+1233/-0（CI2/level626/test605）；Push50593828047/PR50593856796各13/13，PR csi-rules156113446659实际M6日志99 PASS。评论7882279700回读。映射、未舍入、同级正常确认、重叠步长、相对时间、真实合成调用w1–3 normal@3.9s/w4 M5预期门槛对账拒绝/w5–7 caution@7.9s及正式字段边界部分接受，不重复实现。
- #32 限定A时序（csi_level.py L420–493,L532–555）：校验可信作用域和合法时间身份后再处理不可聚合；旧窗/外区无效输入不得清空当前状态；事件打断保留独立单调水位/已消费身份及内容，不能清游标后复活历史窗或倒退事件时间；打断后同窗重放不得返回旧证据/重新计数，当前合法未来窗口从1；候选变化后再打断时既有last_known也必须expired（L228–242,L503–511），拒绝响应当前分/等级/confirmed皆null，另列历史/内部状态，不覆盖已验状态。明确相等边界/同窗冲突及幂等事件，补确认后timeout再重放旧窗、外区/旧不可聚合、同窗冲突后重放及新窗、候选改变后打断、过期事件回退反例。
- #32 限定B同源（L245–352,L401–409）：优先薄包装从同一实际integrate_window调用已验M5；或调用M5以可信显式配置重算并与成对结果实质核对（不重写算法），核对actual gating/state/资格/参考/版本/结果，不凭相同echo及合法范围分值放行。手拼纯状态机夹具仅测试内部转换、不作为公开真实入口。scope含机制2完整静态线配置（去除每窗触发结果）及预期门槛，深拷贝且严格规范化；同窗内容键含raw gate/base/adjusted/全部有意义的参与域/快照/证据与配置，不能将状态变化当幂等。实际合法M5的adjusted单改、集成资格或gating单改、同版本不同floor、partial变化、双向隔离反例。受信任进程边界，不扩大为外部认证。
- #32 限定C异常/留痕（L146–186,L420–440,L558–626）：拒caution_min=0（0<low<high<=100）、无效/零fps、非法帧/非有限与不可序列化在状态提交前校验；非法事件/窗口不得崩溃/污染水位或计数，安全JSON出口不可只清几个字段，整体输出与状态一致；明确当前窗口/index/start/end/FPS配置快照、确认时间/历史过期/拒绝原因。M4已有可靠证据与C2矛盾debug分列，只读不生成管理建议、不借M6改M4，拒绝/全局故障无可信提示但可保留安全debug；补真实公开入口污染、零FPS、阈值0、scope别名、拒绝已确认及历史快照反例。仅原两个Python文件，CI不再改，保留99项主体和实际多窗链路，双CI13/13与M6实际日志，停Draft待复审，M7 HOLD。
- #30 HEAD bc875ae1383da1c64fee4adbe839040bad55e265 / Tree 7827b43e9e79ad2787742bc8ce9800b69a2cd8e4，上一审HEAD/实际父 f81651d9d9dc98f9624a1230b091a7fc440d4de4，增量71文件+2347/-599，累计83文件+13907/-56均code/web；PR metadata base05bd3a67，实际merge base ccef56468178b2d7905a20fcf28f1434fc2d14df，ahead2/behind20（更新前），尚未同步main。Push50596794834/PR50596799448各13/13，但无Web步骤，push不含#28/#31，PR合成合并运行含两步，Linux symlink通过无法从CI验证。评论7882688744回读；仓库server日志Ran43 OK skipped1（42执行通过），HTTP浏览器24/24、W1 29/29、0外部请求，资源日志1173ms/44.1ms/6.9ms/86MB Windows非板端，Vitest117与check:offline为Agent报告未独立复跑。接受scope三配置规范哈希基本机制、synthetic/replay边界/零值与三域不满足的修复方向、冲突500、0时间/from>to、快照字节预算/TTL/锁与token重查、显式域字段/提示双布尔、scope入口及浏览器/资源证据。
- #30 P0.1收尾：identity.py L47–66,L104–165及repository L97–161,L253–293仍仅全局scope/session集合而非会话登记对应，zone由现存文件推断，S2未登记scopeB可被接受；明确manifest会话/区域/scope登记与known empty，已知区域在合法scope无结果200/no_data，未知组合404，错绑文件隔离。窗口必须明确完整身份（revision/帧/时间，last_valid_frame/ts对应实际末次有效而非末帧，no_data明确null），W/S、生成时刻/time_basis/合法域及双资格、V/V_score/critical/门槛/最终资格/raw_gate/status/真实0与物理量一致在仓储入口核验；D2/D5 pending,D8诊断,D7本W2仍pending。generator L304–347 raw_gate参数未使用且全置partial，三有效域应按M4候选门槛保守不可评估；L369–372 corridor零值改用open适用/critical，须保持区域配置；纠正合成fixture、历史unknown只保留已保存资格不推断。validator不能仅生成器自检，服务端拒绝单项反例（3域candidate_met、假域/非法值、缺帧、错绑scope、错误末次观测、零值矛盾）；不在Web重算真实CSI。
- #30 P0.2收尾：repository L186–251 sorted(items)遇同rev同hash的字典比较异常风险（按revision/hash/path排序），reload全量替换导致删除高rev后低rev复活，保留进程内已知最高revision/冲突水位或显式不可用，不自动回落；全扫描失败/文件上限登记健康，原子发布/并发reload，根/子目录realpath及拒链接/有界read（当前只getsize后read），已知最新损坏不得回退。app L106–111重复参数被丢弃须400；L185–218 no_data提前返回绕过token，L253–264空snapshot max异常、L292–316冻结全集再过滤导致token适用范围不符（过滤后冻结/范围校验、空视图结构化409，合法点与token校验）；series冲突明确不可静默缺点，完整回显配置/窗口/筛选与token；health故障态/旧视图分离，quality/latest如实回显业务状态/配置/原因；并发请求上限须不在无界创建线程后才限额（轻量有界接入，W4不扩安全部署）。保留字节预算和既有回归，实际HTTP正反例覆盖空token、重复query、低rev跨reload、跨scope、坏最新、重复同内容、全扫描失败、并发、符号链接；Linux Web证据单独提供实际命令/日志，禁止改公共CI或宣称已有Web CI。
- #30 P0.3收尾：httpProvider L111–116仍把200业务fault抛Error，L177–189 no_data抛且未核身份，保留四态业务payload与HTTP错误独立，完整配置及指定index/revision核验，禁止低rev覆盖；L243–278分页核验metric/from/to/limit/严格offset/total/整数index/revision/长度，不得缺页/超total/空提前结束，409清空仅一次重查。httpMapping L101–108,L159–208仍丢raw_gate/final_qualification/域双资格/config/scope/revision并钳制正式字段，应严格拒绝非法正式/来源/模式/状态、明确合法单位及值域、未知vs空、保留上述字段且最小可见；证据双布尔保留但不得在全局故障或来源不可靠时提升提示。appStore L72–104 resolveScope只写UI默认不实际选择provider，scopeSticky跨会话可与UI不同，await前代次未失效，selectZone未推进epoch；将会话+区域+scope作为实际请求上下文统一、切换原子/代次保护，拒迟到旧选择/低rev，真实浏览器往返与乱序反例；qualityReport锁定scope贯穿所有请求并分别容错，health独立。只改code/web原白名单，保持原有四态/24+29浏览器和0外联、补上述反例与真实HTTP证据，npm ci/typecheck/test/build/check:offline、资源复测；同步最新main含#28/#31及v3.27，若M6届时已合并须保留；累计diff只code/web，交精确HEAD/Tree/Base/双CI（说明非Web）及独立Web测试，停Draft待复审，不自行合并。
- 两线可并行整改但不跨文件，公共CI仅黄持有；#30/#32均不得合并，M7/W3/W4 HOLD，设备/采集计划不变；正式字段null/false、D2/D5 pending、D8 diagnostic_only，无新训练/量化。独立静态源码/测试片段/日志核读，未本机复跑；上述反例为源码推导，非已运行结果。

**2026-12-20 #31 M5 合并回读 CLOSED / M6 限定开工 / v3.26（历史开工授权，当前以v3.27复审为准）**：
- #31 merged=true/closed，merge 992d9d941e8ee5fbd766880abde8b25b8565aabe / Tree dd9013e9073e111ca3491af372164b716a9b53fd，双父 f345768edbe8f233ef340d816e934c16ce51f481（main）+ ff3d8d7533823ccd3960180ff2d646a6ce554d1c（终审HEAD）。完整树比对仅3业务文件+1506/-0，无删除；CI blob 65942375c0f213ac37de34d0d7d151162915e378、aggregate 9f438cd2f3b1050a1e656348b2c903965e1fddf1、test 368b8adf0ccf21bf033e1df8de0f9abe161ace41 均与终审HEAD一致，handoff v3.25 blob 31caa83571562b8b9ff59dcd88cffaffe9c54761 与第一父一致。main CI50589627998 13/13，csi-rules job156100495306实际M5日志82条PASS；前置handoff CI50582456982 success。M5 ACCEPT WITH SCOPE/CLOSED，不重复派工；旧stash/工作区仅Agent本地报告，远端无法验证；审查方未本机复跑。C2仅拒绝调试留痕，M7另验真实同源提示资格，不宣称端到端同窗并发已证实。
- M6限定开工：从刷新后最新main（含v3.26）开独立分支 rq2/csi-level-v1、独立Draft PR。依据《RQ2第三批CSI工程拆分》L260–288及《CSI指标公式对照》L219–235、L421–423。新增 code/scripts/csi_level.py、code/tests/test_csi_level.py；只在.github/workflows/ci.yml既有csi-rules追加M6 stdlib步骤，保留13 job与全部既有回归；不改M1–M5、#28/#31、D7、Web/RQ3、根合同、PROGRESS/handoff或历史产物。仅受信任进程固定离线合成候选；M5实际输出只读，M6不重新聚合、不修改分值。因M5未单列raw_gate_state，允许薄包装从同一实际integrate_window结果调用aggregate_candidate并读取实际门控，或显式成对验证M5/集成结果，不信任独立自报gate/score；仅aggregated且资格真、身份一致、正式字段null/false、有限0–100且adjusted>=base可映射，其他结构化拒绝。
- M6候选状态机：显式合成候选标注与版本化参数注入，40/70、N=3、W/S为合成测试基线而非正式阈值；候选等级 normal:[0,40)、caution:[40,70)、high:[70,100]（等号归较高等级，为本轮工程测试约定）；仅使用未舍入CSI_adjusted。瞬时level_candidate与confirmed_level_candidate分列，连续N个同级合格窗口确认（升/降均同规则；候选改变重新计数；新候选未确认时当前confirmed=null，最后已知另列），N次窗口结束观测时刻为确认时间，同级持续不刷新原确认时间，明确pending/confirmed/not_evaluable、计数与原因。partial且M5成功可计数并保留降级标记，不将degraded域重新纳入评分。缺失/无效/超时/关键缺失/故障/不聚合打断，当前候选分及等级null、计数清零、历史确认值及时间单列expired=true；恢复从1累计不回溯。冻结恢复/滞回/非对称升级降级仅后续独立候选实验，本轮默认关闭且拒绝未授权启用，不实现实验支路。
- 时序与隔离：从实际identity_echo.identity的session/zone、固定fps时间基、完整window index/frame_start/frame_end及window_config(W/S)、ROI/标定/参考内容摘要、规则与M5/M6参数（含下限配置、预期门槛）绑定独立状态；相同版本不同配置不可沿用计数；固定离线批次输入指纹变化视为新作用域或拒绝，不能跨区/跨会话/配置继承。严格非负整数、有限正fps、0<S<=W及合法帧边界；连续窗口按index+1且frame_start/end各步进S判定，S<W允许重叠（不要求上窗末+1）；确认时间用末帧/fps（video-relative，非generated_at/墙钟），不要将N×W冒充持续时长。重复同一身份且相同内容幂等不计数、不刷新确认时间；同窗冲突显式拒绝并保守打断，旧/乱序输入不得覆盖当前或补计数；跳窗先打断、合法新窗从1累计，明确缺失/超时事件用可信显式观测时钟/帧输入，禁止按系统当前时间推断历史回放，过期事件不得倒写。只做内存/显式状态的确定性状态转换，不新建服务/DB/后台计时器；历史仅最后已知，不伪造。
- M6输出候选分/瞬时及确认等级/确认时间/历史过期/计数/完整时间与配置快照、状态/原因/候选标记、建议人工确认说明（辅助评估，非管理建议/安全保证）；formal csi/level恒null、formal_scoring_permitted恒false、candidate_only=true；拒绝路径无候选分/当前等级。机制1优先；机制2只消费adjusted；机制3不参与普通等级计数/映射，不重算或产生新管理提示，已有证据单列且不因3-out-of-3等待或丢弃；C2矛盾证据仅debug、全局质量失败不得升格为可信提示。完整同源机制3即时提示生产及可信输出留M7前专项检查点（含原始多触发/D3成分线），不得借M6改M4。
- 验收l01–l08按上述限定：阈值0/40/70/100与两侧/未舍入/非法参数及分值；N=1/3、升降、交替、同级稳定时间戳、S=W/S<W实际帧步进及时间手算；重复、旧窗、冲突、跳窗、缺失/invalid/timeout后重新累计、partial有效与不可聚合分别；session/zone/参考同版本异内容/参数与窗口配置隔离；历史过期与不冒充当前、冻结关闭/拒绝启用、机制3既有证据不影响普通等级及C2仅debug、null/false边界、JSON allow_nan=False及状态深拷贝。至少一条实际M1→M2→M4→M3→M5→M6连续多窗合成正链路（调用真实模块，不以手拼分冒称真实接线），加实际失效/恢复反链路；手算状态机可用明确标注fixture。交精确HEAD/Tree/Base/diff、双CI各13/13及M6实际日志、逐窗手算表/时间戳/反例及PENDING；停工等独立复审，不自行合并。若既有接口确实不足，先报告最小设计缺口，不自行扩上游/改合同。
- #30 W2仍f81651d9d9dc98f9624a1230b091a7fc440d4de4 Draft，原v3.22授权有效，Web只code/web；M7/W3/W4 HOLD，正式阈值/真实评分/模型未冻结，D2/D5 pending、D8 diagnostic_only、旧stash保留。陈/夏/板端/实验与检查点不变，无新训练或量化。

**2026-12-20 #31 M5 限定终审 / v3.25（历史裁定，合并回读见v3.26）**：
- #31 精确验收HEAD ff3d8d7533823ccd3960180ff2d646a6ce554d1c / Tree a25411f5d7f03094af60c9d417b9cf4724b57172 / Base 9abdb2a2e3913a7b0890cfe817dd2493a849d396，ahead5/behind0（本次handoff更新前），Open Draft mergeable；本轮业务2文件+200/-8，累计3文件+1506/-0（aggregate707/test797/CI2），同步handoff v3.24 blob 9844dbab27dc0da48a29250868bc034ca2f26637一致。Push/PR 50570938902/50570942589各13/13，M5步骤实际success，独立核读两套日志各82条[PASS]（Agent报78，采用CI日志口径，非阻塞）；原main CI50508072647 13/13；评论7879100078已回读。A及主体保持PASS；B1 M3五字段/domain交叉对账、B2资格布尔/原因、B3 D7 ok/candidate_only及实际门槛5正例、C1 D3.raw双向隔离、C3公开入口NaN拒绝全部PASS。C2 PASS WITH SCOPE：实际M4 evaluate_gating产生m4-12同构提示，再拼接实际集成副本（门控/顶层矛盾）验证拒绝路径只读深拷贝透传；非同一窗口完整真实链路证据，不提升为可靠提示或实际管理建议；M7必须区分有效同源证据与拒绝调试留痕，另验同源并发及提示资格，不据此宣称实采或端到端真实验证。原始多触发/D3成分级原始异常线/机制3完整性仍设计检查点。
- M5在受信任进程内固定候选输入、等权、V_score重归一化、D3一域、机制1优先、机制2仅V_score∩Critical且默认关、明确标注合成候选≥测试与最大下限、正式csi/level恒null/formal恒false/candidate_only=true边界内正式终审通过，不再追加M5整改。仅授权项目负责人确认后合并已验HEAD，不自行合并/不改业务，若main较原Base只增加本次handoff，普通merge保留两边内容，核对精确合并树中3业务blob与已验HEAD一致、handoff为main最新blob，实际业务diff仅3白名单；如有其他变动/冲突/HEAD漂移/CI异常停工。合并后报告merged状态、SHA/Tree/父提交、actual diff、main CI各13/13及M5实际步骤、旧stash保持。项目审查方独立回读后才登记CLOSED并发M6限定开工，不提前实施M6/M7。D2/D5 pending、D8 diagnostic_only、真实准入/参考/权重阈值/等级/正式评分均未冻结，不新训练或量化。
- #28 CLOSED；#30 Web W2独立整改仍为f81651d9d9dc98f9624a1230b091a7fc440d4de4 Draft，v3.22有效；W3/W4 HOLD，陈/夏/设备与实验安排不变。Ripple #109属于另一仓库，不属于本项目Web，不登记为大创进展。独立静态核读及双CI实际日志，未本机复跑；本次只更新handoff，不实际合并业务PR。

**2026-12-19 #31 M5 限定复审 / v3.24（历史裁定，当前以v3.25为准）**：
- #31 ADJUST（最小收尾），Draft不合并。HEAD 54f96e69021902e65f5f74ea4a2b134c0cf42d82 / Tree e75e4265bce4e2074eec264fa4429a410918adeb / Base 78d4492b9abc30a4e6b0593aafa76bc4b2b3948a，ahead3/behind0（更新前），mergeable true；业务增量2文件+459/-47，累计3文件+1314/-0（aggregate669/test643/CI2），同步handoff v3.23 blob 3a9fb42d87df4da76e9ef8fff88023d536d21527一致；push/PR 50503632047/50503635643各13/13，M5步骤success且PR job155832226562实际日志67 PASS，原main CI50464264391 13/13。整改报告7869614034已回读。A关键域限制正式PASS，G10/G11关键域、非关键D4达线排除、等号及多触发max、未达线及G03b五域缺关键剩4仍拒绝均通过；B嵌套身份/参考摘要/M4门控与集合、快照比对/分值对账/预期门槛主体PASS；C逐域快照、D3成分单位、完整下限配置、JSON守卫及不可聚合留痕主体PASS。不得重复A或已验收主体。
- 最小收尾B：aggregate L388–456仍只核M3.V_score，补实际M3.output_state/raw_gate_state/applicable/raw_valid_set/critical与顶层/M4的交叉对账及逐域domain等于键；L490–504仅核reasons为list，补eligible=True必须空原因、False对应非空原因（合法拒绝仍保留原因，不必强制字符串逐字等同）；L457–464 D7证据仅非空quality_state，补实际adapter既有quality_state必须ok、candidate_only严格True，至少非ok及False反例，按已有echo必要字段复核，不改变#28边界。分别用单条件替换及真实正对照；共享预期门槛提高至5正例若可通过既有夹具显式gating_params完成则补，不扩上游。保留已验B其他反例。
- 最小收尾C：aggregate L593–597 raw仍引用上游（D3复合dict），深拷贝raw及必要嵌套输出，补实际D3.raw修改不影响输入及反向独立；L558–565仅复制trigger_evidence，实际gating.density_hint未单列保留，按已有合法M4证据只读深拷贝透传，不新增提示、不重新计算机制3。用真实M4可产生hint的已验收夹具（或真实M4输出接线）验证不可聚合时提示留痕、csi/level仍null，并将污染反例经公开aggregate_candidate而非仅内部helper验证。其余C通过；禁止扩大为任意外部结果认证、改上游/实现原始多触发/D3成分级线/机制3提示完整性。
- 仅改原#31两个Python文件，CI不再改；从54f96e6最小增量、同步最新main保留v3.24（若仅handoff文档增量可直接普通merge的规则待最终授权）、实际业务diff保持3文件。交精确新HEAD/Tree/Base、增量/累计diff、双CI13/13及上述单点反例和实际步骤，停工等待限定终审，不自行合并。#28 CLOSED；M6/M7/W3/W4 HOLD；#30仍f81651d9… Draft，原v3.22整改有效，不追加任务。D2/D5 pending、D8 diagnostic_only、正式许可false、旧stash保留；设备/实验安排与检查点不变。独立静态核读及实际CI日志，未独立本机复跑。

**2026-12-19 #31 M5 首轮复审 / v3.23（历史裁定，当前以v3.24为准）**：
- #31 ADJUST WITH PARTIAL ACCEPTANCE，保持Draft，不合并。精确HEAD c35bf3c47d5efc0d03e296aca26e2481562d4a74 / Tree 39c28fd14dd40ed353aac828d75c149de0f4bcdb / Base d842f346938efd8b9121d6cb47088599c5e29e6e，ahead1/behind0（本次handoff更新前），mergeable true；实际3文件+902/-0（aggregate459/test441/CI2）。push/PR 50460259286/50460735169各13/13，M5步骤实际执行成功，PR csi-rules日志G01–G12已回读，原main CI 50456192289 13/13。接受等权聚合、V_score分母、D3一域、4/5域及D7缺失重归一、0/100、非法分值、候选出口隔离及真实模块合成接线，不重复实现。#28保持CLOSED。
- 限定A 机制2关键性（合并阻塞）：aggregate L436–451只检查V_score参与域，未检查Critical；G10/G11将D4=80触发写成通过，但M2 L149–199 D4不属于Critical（本夹具corridor/bottleneck=false，Critical=D1/D6）。仅V_score∩Critical可触发，非关键配置明确拒绝或标注不适用且不触发；D2/D5/D8禁止配置，默认关闭、合成标注、≥等号、多触发max保留。用实际D1/D6关键域重新构造G10/G11（合法0等号线仅合成反例，或真实正向值），同时保留D4高分/阈值已达到但不触发的反例。机制1优先仍不出分；已有可靠异常证据、机制3证据/实际density_hint原样分列，不自行产生提示，不扩大M4或重做#28；M4原始多触发/D3成分线/机制3完整性仍另行设计检查点。
- 限定B 同源复核（合并阻塞）：aggregate L250–334只核外层zone/index与参考版本，未核identity_echo.identity的session/zone/window完整帧边界/参考digest/配置/timebase；L224–248/L284–334未交叉核实际gating.output_state/applicable/valid_set/critical及M3对应状态/集合、逐域domain/normalization_snapshot与逐域快照及score/normalized一致。单改顶层critical、gating状态、窗口frame_end、ref.digest、有限分值或快照内容可绕过预期拒绝。要求实际v0.4输出中已有重复字段逐项对账，严格非负帧/index、非空身份与参考版本/摘要、D7参与需有该候选路径实际在线证据；最终资格reasons/flag一致。M5保持受信任进程内调用边界，不宣称防任意协调伪造或外部真实性；若共享min_valid_domains仅在final_qualification留痕，明确这一来源限制，不声称独立重算原配置；可用受信任调用侧显式预期门槛/参数对账（在M5内实现，默认与现有4一致，合法提高至5可复现），需要上游新增字段先报告停设计检查点，不改#28。G03用开启D7五域再使关键D1归一化缺失，剩4域且仍拒绝，以隔离关键性而非域数；反例使用单一变化及正对照，至少覆盖顶层critical/Gate fault或集合、nested frame_end/zone/参考摘要、同版本错配快照、合法范围分值改写但normalized未改、D7证据缺失、门槛及资格原因矛盾。保留原测试主体。
- 限定C 输出留痕：aggregate L331–334已构造逐域snapshot但L420–424丢弃，D3复合raw_unit取顶层unit为None（M3成分各自单位）；输出深拷贝逐域快照、D3成分单位与权重，完整独立候选下限配置（含未触发线、版本、合成标记）、参与/关键/资格与窗口/规则版本，避免成功输出别名修改上游；拒绝非法数值或明确不转发污染证据，allow_nan=False序列化正反例。机制1拒绝时保留有效已有证据及下限配置是否启用的真实状态，不误报已经应用约束；不要求重新生成原始异常证据。
- 仅原#31两个Python文件（CI已接线无需改，除非必要且仅M5步骤），不改上游/M6/M7/Web/PROGRESS/handoff、无正式评分/新训练/量化，旧stash保留。同步最新main保留handoff和其他已批准变更，实际业务diff仍3白名单；交新HEAD/Tree/Base/增量与累计diff/双CI各13/13及最小反例，停工限定复审，不自行合并。M6/M7/W3/W4 HOLD。#30远端仍f81651d9d9dc98f9624a1230b091a7fc440d4de4 Draft，v3.22整改授权不变；设备和实验检查点不变。独立静态核读与CI实际日志核验，未在本机重跑。

**2026-12-19 双线复审 / v3.22（#31以v3.23为准，W2授权仍有效）**：
- #28 ACCEPT WITH SCOPE / CLOSED：merge `219273719549bfa8bc02accb719c9447da476f35`，Tree `cda587b065e57310ed66eb2d91b6191ede5826bb`，双父05bd3a676c61307dd04d0d5dd323452888ce9a42 + e2743e5f80eb00efbfac8037141dc716cec76ddc；5白名单文件+2533/-16，五业务blob与已审HEAD一致，handoff v3.21/#29两文档及Web目录原样保留；PR/push/main CI 50319488331/50319480696/50448138007 各13/13，候选集成步骤实际成功。合并报告[7861504772](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/28#issuecomment-7861504772)已回读；API权限受限后本地普通双父merge的结果与授权一致。旧stash继续保留；不重开#28。
- M5批准限定实施：从刷新后的最新main独立分支 `rq2/csi-aggregate-v1` Draft；白名单新增 `code/scripts/csi_aggregate.py`、`code/tests/test_csi_aggregate.py`，仅既有csi-rules job追加M5 stdlib步骤，保留13 job及全部回归。只读消费实际v0.4 integrate_window输出（受信任进程内同源边界），禁止另写M1–M4或绕过身份。复核integration_state、raw_gate_state、final_qualification严格布尔、共享门槛≥4、A/V/V_score/Critical唯一合法域及子集、关键域全部入V_score、M3 scores/normalization_snapshot/参考版本与同一窗口身份；有限0–100实数拒bool/非有限/非法极值，D2/D5 pending、D8 diagnostic_only，D7仅已验显式候选入口。关键缺失/不足/拒绝/故障/矛盾均无候选综合分，结构化原因，不补0。等权候选，分母Σ有效权重（仅V_score），返回参与域、权重/分母、未舍入base/adjusted、规则/配置版本与绑定快照、候选标签；可参数化权重但本轮只验等权，非等权停设计。机制2默认关闭；仅明确合成候选测试标注及独立版本化配置允许归一化可靠关键域触发线/下限，显式等号（≥）、有限范围、多个触发全部记录并取max(base,所有适用下限)，不凭单一原始gate触发冒称完整多证据；原始单位证据与归一化证据分列保留，D3成分级原始证据的全量生产及机制3提示完整性若需修改M4先提交最小设计检查点，本批不默许改门控，不以候选分产生管理提示。机制1优先，机制3仅透传已有可靠证据并保持与等级分离。正式csi/level恒null、formal=false、M6/M7 HOLD；不冻结参数、不接真实M7/真实数据/板端，不改Web、上游、PROGRESS/handoff。验收含4/5域手算与缺非关键权重重归一（仍≥4）、缺关键/不足、raw computable但参考缺失、D7开关、D2/D5/D8注入、0/100、空集合/重复域/错绑/超大int/NaN/布尔/假资格、下限开关/等号/多触发及gate不可评估优先；至少真实调用M1→M2→M4→M3→M5合成正反链路，保留旧全部测试。交精确HEAD/Tree/Base/diff、双CI/步骤和手算反例、PENDING清单，停工待复审，不自行合并。
- #30 W2首轮 ADJUST WITH PARTIAL ACCEPTANCE，保持Draft，暂不合并。HEAD f81651d9d9dc98f9624a1230b091a7fc440d4de4 / Tree 707eb5a74538a7b86f864da190f56da9e5073494，PR登记Base 05bd3a676c61307dd04d0d5dd323452888ce9a42，实际分支父/merge-base ccef56468178b2d7905a20fcf28f1434fc2d14df，相对2192737 ahead1/behind9，mergeable true，76文件+12140/-37全部code/web；PR/push 50345495242/50343801548各13/13但无Web专项。已核服务/映射/provider/store及测试/日志；27服务、111 Vitest、13 HTTP浏览器、29 W1浏览器、0外部请求、86MB及gzip214.64kB是提交证据（未独立本机复跑，非板端实测）。接受stdlib/JSON仓储、七GET、固定分页主体、独立fixture、无回退与设备未知，保留架构。
- W2整改P0.1 仓储/科研语义：repository.py:158–179仅检查少量字段且接受authorized、bool/负index/revision、信自报scope，无真实三配置绑定、许可/集合/时间验证；app.py:108–110原样返回，前端钳制不构成服务强制。严格synthetic/replay（本批仅合成回放；用途debug/candidate）、formal=false、csi/level=null；真实配置快照和scope服务端生成/重算、按session登记核对，拒未登记/错绑/同scope异配置、非法数值/类型/窗口边界、集合矛盾、无证据提示，历史明细未知单独表示。generator:132–184 open三域却candidate_met、0人数与正D1峰值矛盾、counts.peak_density由headcount/area替代且与D1分离；修正候选资格/零值/密度与时间、域级原始值/单位/成分和可复现手算，未生产字段留null。若合成扩展metric不符根合同，采用现有合同内指标/摘要或显式隔离的fixture扩展（不得冒充签认字段，根合同不改）。
- W2整改P0.2 HTTP及资源：app.py:191–204未知资源无404、合法series token非分页恒因_point不匹配被拒且no_data绕过检查；:243–247 start_ts=0被or -1误排、from>to/重复参数须400；最新冲突/坏文件不得静默回退冒充最新，精确冲突5xx，历史其他窗保留、显式缺口/错误语义；repository.py:87–119数据文件及sessions.json未校验realpath/读取上限/manifest结构，app.py:265–282 SPA fallback未重验index.html realpath且未知路由回退，修白名单/符号链接/编码路径及未知资源。snapshots.py:49–50未计实际内容，:78–88插入后不控额，保证TTL/数量/可解释真实序列化字节预算、单快照超限、有限并发/请求超时、刷新发布与失败保留状态；已验旧快照修订冻结不回退弱一致，测试限额与并发。修重复/低revision跨reload语义，低revision不得覆盖已知高revision，声明持久化范围。
- W2整改P0.3 前端：httpProvider.ts:75将HTTP200业务fault当传输失败；:83–96、:134–146不验配置及指定index/revision，:42–60隐式sticky首scope无显式切换；:175–186接受缺失/更换token、未核metric/筛选/分页、无409重查及有界停止；httpMapping.ts:85–88任取首数字/未知状态当不适用、:184–188仅recommended即伪造evidenceChecked=true、:150–191丢弃域双资格/最终资格/来源等并静默钳制非法正式值；修四态、完整五元组、scope显式选择并参与store/cache/guard、index/revision及旧响应保护、固定token/页一致性/409有界重查，严格映射具体域/单位/原因、缺失不冒充空集、证据核验，quality/latest按真实区域质量消费并保留历史分开；health与设备/回放时间独立，不伪造数据。仅改code/web原白名单内必要UI控制/类型/provider/store/测试/evidence，不碰算法、根合同、公共CI或历史证据。
- W2整改验收：原27/111/13/29主体保留并补上述实际负例及合法正对照（200 fault vs 5xx、未知session/zone/scope、错配三配置/正式许可、低rev/冲突最新、0起点、真token/换token/409、scope切换竞态、超限/并发/符号链接、无证据提示、三域不可评估与一致零值）；实际HTTP浏览器覆盖四态、会话scope乱序、失败无fixture回退、历史分页、375/390/桌面无溢出、外部请求0，npm ci/typecheck/test/build/check:offline，资源复测明确本机。同期合入最新main仅同步已批准算法/交接内容、实际Web业务diff仍白名单，保留全部13 job及M5新增步（若已合并）；新HEAD双CI与本地专项证据报告，停工复审，不自动合并。W3/W4继续HOLD，阶段五数据库要求保留，设备及实验准备按原计划。
- 本轮独立静态核读与Git/CI检查，不声称独立本机执行Web/算法或真实实验；正式申报书原件仍待核。2027-01-15检查点不变。无新训练/量化、无跨Agent写入。

**2026-12-18 #28 最终 ACCEPT WITH SCOPE（v3.21，历史授权已执行结项）**：
- 已审精确HEAD e2743e5f80eb00efbfac8037141dc716cec76ddc、Tree 2c23812e3dec9367fa2e5e444f320664312a459d、Base ccef56468178b2d7905a20fcf28f1434fc2d14df，累计5文件+2533/-16，末次父dd124e7c6808595aacba70baca59d7dee226dee2到HEAD仅integration/adapter/test三文件+74/-3。相对17b57ad全量还含main同步的两文档及handoff，核与main blob一致；不得计为额外业务改动。PR/push实际各13/13，csi-rules新增集成步骤及既有回归步骤成功。v0.4新增zone_cfgs结构/摘要重算拒绝、D7实际统计window起止与可信标记及目标窗口三方一致，GA1/GA2/GB1/GB2源码断言符合v3.15；原FC2补window字段使原质量断言可达，语义不变。按限定复审最终ACCEPT WITH SCOPE，不再新增整改。#25核心及其他冻结模块不变；验收仅受信任进程内固定输入候选离线集成，非正式参数、真实场景准入、并发写入或板端性能验收。
- 负责人明确授权后刷新main和PR，保持已审HEAD及5文件+2533/-16业务差异，普通merge保留最新handoff和#29接口文档；必要同步仅合入已批准main更新、复核无业务漂移及精确新HEAD双CI各13/13（如main新增其他工作线文件须保持原样，不得擅改）。冲突或失败停工。合并后报告merge SHA/Tree/双父/实际diff/PR closed merged/main CI；未授权保持Draft。合并后停工，M5候选综合评分另行授权，M6/M7仍需前置验收；D2/D5 pending、D8诊断、CSI/level=null、formal=false，未冻结参考及阈值。旧stash 5f7c5c7547495a28d38e614a4162241d01b60a99 继续保留不恢复不丢弃。W2 v3.20开工授权保持，W3/W4 HOLD。真实D4/D6准入、参考标定、设备及实验准备并行，2027-01-15检查点不变。

**历史整改记录（#22 已完成，仅保留技术依据，不再派工）**

- P0.1 D7 时空因果：csi_window_adapter.reliable_dwell_median 接收全片 v1_track_segments，仅按时间交集与完整段 dwell_status 筛选，没有按 zone 过滤，直接使用完整 r[3]（含窗末以后观测，完整段质量也可能被未来改变）。不能作为在线窗口评分指标。最小安全方案：D7 暂保留适用一般域，输出 missing/scoring_eligible=false、reason=dwell_online_basis_pending，完整段时长仅作为明确离线诊断（按区过滤，不混为实时），待可靠在线前缀口径会签后再实现；不改第二批B核心。若已有可直接复用的因果可靠停留输出，可适配并证明同一区、同窗口、只用截至窗末信息，不能仅 min(end,window_end) 后仍用完整段状态。补两区不同停留及同前缀不同未来延伸/跨区/丢失反例，保证历史窗口不受未来影响；低覆盖及样本不足不得 D7 valid。修 S1 全域有效的旧预期，D7 缺失时关键域全有效且数量达标为 partial（不是故障或全可算）；其余六域原联调数值保留。
- P0.2 候选数值与阈值语义：_components_complete 目前仅检查有限，负密度、负人数、D5/D6超[0,1]仍可入V/触发；校验 D1/D2/D4/D7非负、D5/D6在[0,1]、D3 N_stag非负整数、growth_per_s允许负数；非法输入结构化 fault 或明确不可评分，绝不能触发。mech2_candidate_lines 的 unit 当前仅非空，须和实际域单位/标量字段一致（D1 peak、D6比例等），D3未合成不接受虚构标量线；未会签异常方向仅显式合成候选，默认关闭。候选阈值比较语义记录，不擅自冻结。补负值、比例越界、单位不符、D3非法标量与正确零值反例。保持候选证据标识、CSI/level恒null；M2 formal_scoring_permitted=false 及 topology_pending_signoff 透传最终结果，不能把 computable 当正式许可。无须新增评分实现。
- P0.3 配置/适配一致性：joint_consume 默认 min_samples=3，rules 默认5，测试手工两端传同值并不保证调用者一致。提供一个可复用最小联合调用入口/共享规范化参数，使用同一实际配置驱动 dynamic/adapter/gate，记录实际 W/S、覆盖率、样本数及各区配置版本；禁止仅 meta 留痕却用不同参数。zone_cfgs 提供时与实际 ROI zone_type 对账，缺区域配置明确未就绪/不可评估，未知区域或类型冲突显式拒绝；不让 corridor 被外部 open 配置规避 D6。主方向只对 corridor 生效，拒绝零向量/空白版本（当前只检查非空字符串），明确地面坐标口径。非法 signoffs 或结构异常统一故障入口；低覆盖/不可用窗口不由适配器将任何非可靠值标 valid。D4/D5/D6 使用既有实际样本数门控，不改变第二批B。测试不匹配配置、缺配置、参数默认/显式值一致、非法空白版本；已有8场景回归保留。S6 实际为合成无标定场景，文档改名如实；不要求重新跑 P0 推理/真实CSV。 
- 历史合并纪律已完成：限定修复、反例及13 job保留；最终 HEAD 与 main Tree 一致，冲突已收敛。此前批准合并的条件不再作为待办。

**方法会签及后续**：#23/#24/#25已合并结项；黄候选窗口集成/D7候选归一化授权见上，D2/D5待决，M5/M6/M7 HOLD。0–100、等权候选、质量不入普通评分、关键缺失禁止CSI、高密度独立提示保持。40/70、10s、3-out-of-3、P10/P90、最少有效域数4均未冻结。P1–P6分开发/独立验收，阶段三初校、阶段五独立效度；3–4人盲评Kappa是一致性，非系统效度；P0 GT不可用。Web由邓接手、黄对接v0.3；夏采购已确认完成，实际到货验收待证据。A1等设备、A2/A3备用、A4结项；无新训练/量化。

### 4.3 给 A4 / D

- ACCEPT / CLOSED。3398d4aa 实际只修改来源登记、联合验收记录、契约三文件，授权范围、依据、18 例测试、技术基线和版本区别已同步；10/10 CI。
- 原始样本、manifest、源码未变化。无需追加任务；出现明确板端/CSI 生产端缺陷时再按具体证据恢复，禁止与 A1 重复开发。

### 4.4 给 A1 / A、A2 / B、A3 / C

- A1 当前 HEAD 6ccbe38ff21bc68a809bc26739de13ecb971e291，Tree 1864be699f1d8a2d7816865b788de0027ff0a1c0，Base 3398d4aa；五份板端文档，CI 46145319013 10/10，ACCEPT WITH SCOPE。正式帧状态完整覆盖、稀疏 dets/tracks、B0 实验权限、GT 按真实状态等主要修订已落实。
- 两处待实施前修订，不单独启动本轮提交：板端接口目录树中的 zones.json、条件提供的 calib.json 仍画在根目录，而现有 `rq2_real_consumption_test.py <run_outdir>/e4a` 从模型子目录读取；须放在该处或明确复制/适配步骤。count_curve 正式完整六列表头为 frame_id,timestamp_s,n_dets,n_tracked,n_unassigned,track_det_count_ratio，文档三列不完整。独立校验命令已修正 `python code/scripts/rq3_track_contract_check.py <run_outdir> --model e4a`；两种入口层级不同。
- A1 已回读 main 的 handoff v1.3 并确认两项待办及停工规则，审查助手复核板端 HEAD 仍为 6ccbe38f；本次仅确认交接闭环，不要求新增板端提交或提前修订。下一检查点为 2026-12-05 陈的采购反馈，若设备提前到货则按实际条件恢复。
- A1 停工等待陈实际板卡型号/到货，届时同步最新 main 并修两处文档，保留全部 CI，核验真实模型文件 SHA-256、厂商镜像、NPU 驱动/Runtime；E4-a 1280 FP16 首选，E4-a 640 FP16 轻量备选、E0 1280 FP16 回退、B0 仅对照，960/INT8 不自动部署。官方样例→制品核验→离线回放→契约自检→消费联调→相机专项→30 分钟台架。实时/变帧率时间轴实际采集及单调性、异常帧、预后处理、NPU 时延/端到端 FPS/温度/内存/功耗均待实测；物理标定有效后计算物理量。不得以模拟器数据或名义 FPS 替代。
- A2 保持关闭，独立系统测试待可测对象和授权；A3 保持暂停，#15 已入库，阶段材料/图表/报告待后续放行。

### 4.5 给陈、夏

2026-12-15负责人确认夏负责的硬件采购已OK（成员进度确认，非订单/实物验收证据）。原12-05采购检查点已过，实际下单日期、完整SKU/金额/票据、到货与陈的核心板卡/相机验收状态未独立核验；不再派夏重复选购。硬件到货后按原验收流程启动；软件继续离线推进。

- 核心板 RK3588 完整开发板（候选 8GB，64GB 存储），电源、散热、外壳、启动存储、备用 microSD；优先询价野火鲁班猫5、Orange Pi 5 Plus 或 Radxa ROCK 5B，三选一，最终型号未锁定。
- UVC USB 1080p/30fps 定焦低照度摄像头（如 IMX327/IMX291 候选），匹配镜头、USB 线、支架、云台、转接件、固定托架、配重、收纳、扎带；网线、Wi-Fi/路由器按需、读卡器、HDMI、串口调试器、备用存储；卷尺、标定板、地面标记、胶带、编号牌、工具、按需照度计。
- 移动供电先实测总功耗后按运行时长、转换效率和余量选型，核验持续功率、接口及保护。学校报销和实批经费待确认；已有/可借物品不重复买。参考原硬件预算 3650 元（项目总草案 4550 元），不是实际获批金额。
- 陈：规格与兼容性、真实机位标定、相机读流、板端系统和NPU。夏：采购完成后的发票台账、授权和场地/志愿者、系统测试协助；Web开发交邓。到货48小时内开机、官方样例、读流与30分钟试跑初验；受阻走实验室借用预案。
- Web由邓接手，黄提供数据契约与后续M7输出。#26/#27/#29 ACCEPT WITH SCOPE/CLOSED；W2只读本地服务与合成HTTP联调正式授权，真实M7消费归W3，板端归W4。最终包含区域配置展示、指标/趋势/状态及依据、人工核查建议、设备状态、本地历史查询与缓存。真实数据须获授权，正式接线另验。

## 5. 研究实验与制品冻结

正式数值以 [候选模型登记](code/records/候选模型登记.md)、[五模型主表](code/outputs/exp_e4a_master/master_metrics.csv)、[E4-a 报告](code/records/E4a结果报告.md) 为准。

| 模型 | CH R / occR | COCO R / AP | 决定 |
| --- | --- | --- | --- |
| B0 | .4633 / .3346 | .7427 / .4782 | 原始基线 |
| E0 | .7980 / .7621 | .5936 / .2730 | 密集场景备选 |
| E2 | .8012 / .7649 | .5720 / .2716 | 历史遮挡对照 |
| E1 | .7843 / .7434 | .5758 / .2768 | 历史低光对照 |
| E4-a | .7841 / .7431 | .6191 / .3302 | 首选候选，未最终冻结 |

- B0 遮挡 recall 唯一正式值 1073/3207=.3346；旧 1313/3207=.4094 是允许重复匹配的废弃历史值。匹配规则为项目自定义全体一对一分层指标，与官方 COCOeval/CH 原生榜单分开。
- E0 基础 4000 张 CH，30 epochs、1280、batch8、SGD、相同初始化；“无增强”仅指无专项增强，保留框架基础增强。E2 实际前 20 轮专项增强（close_mosaic 重建链）；E1 修复挂载后正式运行且有断点恢复，复现性局限如实记录。专项增强结果均为当前单种子/开发集未见明确收益，不证明所有方法无效。
- E4-a CH3200+COCO800，同预算，无 E1/E2 专项增强；COCO 占 20% 图像但仅约 4.11% 人员框，不能等同训练梯度。保留 E0 目标域收益约 95.55%–96.8%，COCO Recall 损失收窄 17.1%；仍未达 COCO R≥.7127（允许 B0 下降 .03），遮挡 R≥.55 已达。E4-b 60:40 仅备选，E3 搁置，不主动开训。
- E4-a best SHA-256：`5340c3a92709417aee548d0d683fe054c9cd091efebe765e9e64f6813f2075af`；E0 best：`1d7b94f91880af42db74cd2bab114541951fdb260aaf0ade30a2b3864ab2a6a9`；B0/其他模型完整指纹以正式登记与实际磁盘核验为准。不得使用名称推断实际架构，B0 为 80 类，微调模型单类。
- CH/COCO dev200、低亮度遮挡149 为开发评价；冻结独立 test200 不用于训练、阈值调整、量化校准或候选筛选。低亮度子集不等同真实夜间泛化。正式测试只在模型、阈值、评价协议冻结后执行。
- 使用 COCO crowd/ignore 兼容的辅助评价，原主表保持历史可比口径。群体框一对一匹配零不表示真实个体全部漏检。任何统计区间须写明指标、配对单位、分位点与随机种子局限。

### RQ3 转换证据

Toolkit2 2.3.2 / Ultralytics 8.4.150 是本轮已验证工具链；WSL2 隔离环境版本以 [环境记录](code/records/rq3_rknn_env_record.md) 为准。2.5.0 的失败留档。32 张冻结图像包含 COCO 8、CH16、低光8，独立测试交集为零。

E4-a 1280 FP16：PT↔ONNX 663/663，最大置信度差 .00149、坐标 .109px；PT↔RKNN 663/663，最大置信度差 .06077、坐标 12.466px。高一致性不等同严格等价。640 FP16 轻量备选；960 历史 NMS 边界失败保留，不能据单个案例判定尺寸整体不可用。当前 INT8 拼接输出量化导致 8/8 零检出，限制在已测结构/量化方案；检测头拆分、CPU 解码或混合量化为备选，仅在实板性能确有需求时再申请。

真实上板依赖制品白名单及完整源权重/ONNX/RKNN SHA-256、硬件与 Runtime 兼容性，严禁 FAIL 制品自动加载。先 E4-a 1280 FP16，E4-a 640 FP16/E0 1280 FP16 作为备选；最终输入尺寸由实板精度、时延、FPS、功耗决定。PC 模拟器耗时不得当作 NPU 性能。

## 6. 视频评价、接口与采集方案

P0 火把节视频压力测试：固定 1313 帧，历史 10 采样点保留；负责人实际查看后确认全画面可靠计数不可行，人工 GT=UNAVAILABLE，检测和跟踪人数 MAE=N/A。AI 历史估计仅辅助记录，不作精确真值；局部 ROI 定量可选，前置条件为预先冻结及可靠人工标注。历史任务清单仍有旧状态时，以本决策和已合并的 #15 文档为准，**不再催任何人完成火把节全画面人工计数**。

| 模型 | NMS 后累计检出 | 有效轨迹观测 | 轨迹观测/检出数量比 |
| --- | ---: | ---: | ---: |
| B0 | 5715 | 4142 | .724759 |
| E0 | 18162 | 14434 | .794736 |
| E4-a | 13633 | 10546 | .773564 |

这是 P0 当前正式双数据源统计（累计帧级观测，不是独立人员数，不是准确率）。历史 4272/14436/10551 来自 track 返回框，不能再称纯检测。1313/1313 帧有效记录为数据处理质量，不表示每个人都被检测。轨迹/检测数量比不等同真实召回或严格身份关联率。黄在 v1.1 样本报告中发现区域间比值约 .67–.81；支持双数据源分离，但不等于已知真实人数低估比例。黄已在 #10 §4.7.2 登记 v1.2 正常样本对照，三模型全局计数一致；最终字节哈希、异常消费及修正版 ROI 已由黄在 #17 签认，并经 #16 合并进入 main。manifest SHA-256 为 63ed0eb8b9115e8d17678fb720b1e43d879ba9c26f534a1d7b155bf1fc00cc10，24 个登记文件与 manifest 据双方本地复核一致；最终样本 25 文件 Git blob 与签认时一致。

契约核心：dets 用于区域人数/密度，tracks 用于速度/方向/流量/停留；两套人数分列，frame_status 单独提供有效/缺失/无效，未标定物理量 None。原图像素坐标 image_px_top_left_y_down，落脚点底边中点；同帧身份唯一，负 ID 禁入轨迹，所有异常明确降级。会话、标定版本、分辨率、相机绑定和几何有效域必须一致。当前已正式冻结固定帧率离线接口（契约文档 v1.2.2）；quality_status 删除，以 frame_status 与独立质量信息表达；track_obs_to_det_ratio 仅为数量比。正式双数据源计算路径/CSI 质量门控归第三批，实时与变帧率语义待板端专项验证。

### ROI 边界裁定（2026-11-28）

交付验证 ROI 使用像素下标边界 west x=0–1919、east x=1920–3839、y=0–2159，而原图检测框连续坐标可到 x=3840/y=2160，造成底边、右边及内部 1px 缝隙的归属遗漏。黄在 §4.7.2 报告修正前后检测/轨迹区外比例：B0 5.60%/6.25%→0，E0 29.40%/29.51%→0，E4-a 11.65%/11.08%→0；E0 west/east 数量比由 .778119/.827047 变为 .791550/.802352。为双方记录的复算值，审查助手未独立逐行复算。相同 ROI 不保证两层遗漏比例相同；区外归零仅表示验证区域全幅覆盖，不代表检测准确率提升。

roi_v2.1 已入 main：验证全幅 ROI 使用连续几何坐标 [0,W]×[0,H]；共享边界先声明先赢，x=1920 归 west_open，不重复计数；坐标系标识保持 image_px_top_left_y_down，不使用 continuous 后缀或半开区间。黄用既有 CSV 复算并签认，原样本和 manifest 不变，修正 ROI 独立登记。真正区外仍区外；贴边截断框落脚点不等于真实脚部，不能据此保证物理位置可靠。正式物理 ROI 依赖实测标定与可观测地面范围。

### 正式受控采集

正式采集采用负责人 Word V1.0 与已合并的 #15 对应 Markdown：P1 普通通行，P2 局部聚集，P3 双向通行（正常双向与逆向分开），P4 区域滞留，P5 低照度，P6 安全模拟瓶颈。初步 6–10 名知情同意参与者，候选 8 人、18 段、60–90 秒/段、10 个计数时点/段；预采集后确认，不强制规模。两轮受控采集，按视频或场次预先划分开发/参考状态建立与独立验收；正式相机也可用于开发初校。使用某批数据决定 E4-a/E0 回退或调参，则该批归开发评价。独立验收前冻结模型、权重指纹、推理参数、ROI、标定要求与版本、评价协议、采样时点及真值口径。手机可预采集，正式相机固定安装并真实标定后正式采集；有单独核验的手机数据也可用于独立注明的视觉研究。

真值须区分现场区域人数与画面可辨认人数；人数表支持 MAE，检测 Recall/AP 另需框真值，标准 MOT 另需逐帧身份标注。人员事件、跨线、停留、已知距离/实际用时用于流量和速度验证。安全步行，不模拟危险拥堵或推挤。6–10 人规模不能证明极端高密度性能。

地面标定：相机位置、高度、角度、焦距、分辨率/裁剪、地面几何改变均要重新核验；同机位同平面可共享 H，不按每个区域单独强制标定。建议 6–8 个控制点 + 3–4 个独立核验点，平整地面优先，标定/ROI 绑定与误差阈值由陈和黄共同确认。设备迁移后重新标定并测试旧参数拒绝机制。

## 7. 五阶段开发路线与出口

保持 [阶段规划](docs/阶段规划.md) 的阶段制管理，按证据达成而非自然月；软件、硬件可并行，不因采购延迟停止软件开发。

| 阶段 | 出口与实际位置 |
| --- | --- |
| I 软件固化与硬件采购 | 训练结果、转换证据、动态指标/契约、离线Web原型、采购到货或借用验收；#10/#16/#17固定帧率离线接口已冻结；M1/M2/M4、会签、M3第一批、D7独立统计已入库；候选链路、CSI后续评分、Web原型、实物验收仍缺。#15已合并，A1板端五文档待设备，A4结项；夏采购完成（负责人确认），Web交邓，黄/邓双线推进。 |
| II 板端集成与受控准备 | 官方样例→项目 FP16→相机读流→检测/跟踪→区域指标→本地 Web，独立标定验证、30 分钟台架、断连与缺失降级；板端到货后开始对应工作。INT8 失败作为保留证据，不强制其部署通过。 |
| III 受控验证与真实基准 | 两轮独立受控采集；P0 压力基准与中低密度定量基准并存；CSI 初校、少量经验人员反馈，仍标草案。 |
| IV 中期材料冻结 | 学院通知前 2–3 周倒排；冻结中期权重、参数、指标与证据，报告缺口，不将中期冻结等同最终结项。 |
| V 最终结项验证 | 外观域偏移、独立检测评价、CSI 正式标定和独立效度、M-out-of-N 策略、至少 2h 续航/稳定性、快速部署、断网续存/重连/异常/历史查询；C1/C2/C3 对照申报书逐项验收。 |

里程碑：2026-12-05原采购下单/借用检查点已过，2026-12-15负责人确认夏采购完成（实际日期/到货未核验）；2026-12-31原微调结果检查点（集中训练已提前完成）；2027-01-15原板端30分钟及Web离线原型检查点保持；中期/结项以学院实际通知为准。未达说明影响与借用/离线过渡，不降低验收标准。

## 8. 独立审查固定流程

每轮以远端实际 HEAD 为审查对象。Agent 报告是线索，不是独立证据。

| 维度 | 必查事项 |
| --- | --- |
| Git 身份 | main、PR HEAD/Tree/Base、分支目标、真实 diff/文件白名单、mergeable、是否合并到正确分支；有新提交即刷新 |
| 工程质量 | 输入硬校验、异常/边界/有限数值、无静默默认、失败非零退出、接口兼容、复现入口、日志完整、资源和历史产物保护 |
| 算法/统计 | 原始数据、冻结清单、权重/参数/seed/预算、实际加载数量、GT/匹配/AP 口径、配对与分位点、负结果及可解释局限 |
| 在线指标 | 因果性（相同历史不同未来/截断）、观测与估计、短失/超时/跨界、0 vs None、无标定、区域面积与人员归属一致 |
| 转换/设备 | RGB、letterbox rect、布局/dtype、归一化责任、NMS、坐标回原图、类别数、模型指纹、真实输出与最终检出、模拟器/实板区分 |
| CI/测试 | 查询 exact HEAD 的 workflow 与 jobs/steps，确认新增测试真的执行；CI 全绿只支持其实际覆盖范围；本地 GPU/真实数据专项单列 |
| 数据/权限 | 训练/开发/低光/独立测试隔离、完整 ID 与哈希、跨数据源重复范围、授权台账、团队内与公开共享区分、无秘密及原始受限素材泄露 |
| 协同 | 单一维护者、共享接口双方签认、CI 并集、PROGRESS 保留并集、改动对下游指标/前端/部署及其他分支影响 |
| 交付 | 代码+配置+运行日志+证据同版本；停止点明确；合并后从远端 main 再读关键文件和产物，核验确实进入正式基线 |

裁定含义：ACCEPT 可接受；ACCEPT WITH SCOPE 限定范围认可；ADJUST 需修正；HOLD 阻止指定动作；PENDING 等待真实证据；SUPERSEDED 被后续版本替代。批准训练/合并/上板/最终验收必须区分，不能相互替代。

每次发给 Agent 的指令结构：

```text
# [工作线/阶段] 复审裁定
基线：仓库、PR、HEAD、Tree、Base、CI 链接
结论：已接受 / 必须整改 / 未验证及其原因
本轮任务：P0/P1，实际文件、预期行为、协作依赖
白名单：允许改动的模块、文档、测试及产物
禁区：其他工作线、已冻结实验、独立 test、共享历史、秘密/受限数据
验收：回归用例、真实证据、指标和具体 PASS/FAIL 条件
交付：新 HEAD/Tree/Base、diff、CI、日志、指纹、限制
停工点：明确下一次审批或允许条件式继续的动作
```

工具核验建议：查询 GitHub PR 元数据、commit tree、compare diff、workflow runs、jobs/steps、关键文件的 exact ref；必要时读取逐图 CSV 独立求和或重采样。源码推导的缺陷与本地独立复跑须区分；无法读大型文件时要求实际 blob SHA、可访问摘要及独立本地复核，不编造结果。用户未授权的业务 PR 合并、关闭或历史重写不擅自执行。

## 9. 已积累的开发经验

| 经验 | 对应案例与做法 |
| --- | --- |
| 指标定义先冻结 | B0 遮挡旧口径重复匹配，正式值降至 .3346；汇总脚本多次误读旧目录。建立唯一引用与回归断言，历史口径保留标签。 |
| 数据准备必须验证加载器 | 目录数、ZIP 大小、静态 ID 清单均不足以证明训练就绪；CRC、冻结集合、标签/图像对应、加载器实际 4000/200、无残留或缺失、冒烟均必要。 |
| 真正的单变量实验 | E2 变换链被 close_mosaic 重建，E1 worker/断点日志影响复现；监控实际触发周期、真实对象 API、共享参数、预算和种子。负结果不要求盲目重训。 |
| 结果和解释分开 | 合成增强收益有限、目标域提升伴随 COCO 退化，机制仍待验证。E4-a 改善平衡但未达候选目标，不应包装为已解决。 |
| 统计复算防止误读 | E4-a Bootstrap 25/250 索引错误、E1 遮挡 CI 被当总体 CI。按图像 ID 配对、核验 GT、正确分位点，单种子结论保留局限。 |
| 转换一致性须端到端 | 两端同时用 BGR 可能“错误一致”；rect 动态填充与固定方形不同；NMS 原地写共享缓冲区产生假差异。使用同张量、复制保护、真实图像、最终框与完整指纹。 |
| 失败配置是研究证据 | 960 NMS 边界、INT8 分数坍缩保留。模拟器不能证明真实吞吐；实板性能不足才评估优化成本。 |
| 检测与轨迹不能混用 | track 返回框不等于原始 NMS 检测；无效 ID 会生成伪轨迹。逐模型帧状态、EOF、钩子完整性、独立检测/轨迹双源均须验证。 |
| 可靠性优先于强行出数 | P0 人眼无法可靠计数，改压力测试、GT/MAE 不可用；受控采集提供可核验真值。零值、未知、失效、无标定均独立表达。 |
| 线上因果性用反事实测试 | 相同历史、不同未来与截断对比；无效帧夹具必须实际传入；超时失活不是实际退出，丢失时间不应计为可靠停留。 |
| 多 Agent 文件所有权 | #11/#12/#13 并行修改同一生产端造成版本冲突；统一唯一维护者与契约，选择性迁移测试，禁止多个实现无序合并。 |
| 远端合并后验收 | PR #9 早于整改推送合并，旧 main CI 全绿；#12/#14 补救。每次合并后必须读取 main 关键代码与报告并核对指纹。堆叠 PR 的 merged 不等于 main 已合并。 |
| 软硬件并行但证据独立 | 没有硬件可先做 PC 转换、软件原型和标定练习；不能以模拟器或合成数据替代实板及真实标定。 |
| 数据权限最小化 | 原视频、权重、模型本体与身份信息分离管理。公开仓库并不意味着数据可以公开；日志和公开报告应去标识、保留必要证据。 |
| 最小反例与实际证据 | d23 证明短失也可能虚增可靠停留，S5 证明超时事件不能被未来恢复推迟；用针对性反例收敛，已有通过功能不重复重构。rect 变量作用域错误提醒测试要断言实际值而非仅检查字段存在。 |
| 连续坐标与物理边界 | 像素下标不等于框坐标，1px 缝隙/贴边框可造成大量区外观测；冻结原 ROI，独立复算修正版，真实地面边界与截断质量仍需标定。 |
| 分开验收与资源投入 | 正常样本校验器修复无需重新推理或训练，哈希/CSV/合成用例普通电脑即可。离线接口验收不能代替实时相机、变帧率、CSI 或板端验收。 |

补充经验（第三批 CSI 设计复审）：模块拆分正确不等于方法正确；0–1 与 0–100、风险方向、适用集合与关键缺失、活动阶段与系统模式、窗口长度与更新步长必须在代码前定义清楚。质量信息不自动作为风险维度；独立人工评价不以算法自身分数为真值。文档 CI 只能证明既有回归，不能替代新方法验收。对无实物前置的接口手册小缺陷记录到货前检查点，不为追求形式闭环反复启动无价值提交。

补充经验（M1 初审）：同一物理密度必须对应同一有效空间的分子分母，局部域剔除人员却除全区域面积会给出虚假低密度；合成用例全绿可能固化错误预期。严格输入验证与历史兼容应分离，单数据源计算函数与正式联合消费入口必须分别验收。Web JSON 示例也需要语义一致性手算（标定、参与维度、权重、状态、时间基）；算法状态与服务状态独立，历史等级不可冒充当前等级。

补充经验（M1 再审、M2/M4）：质量阻断原因若只写 meta 而不控制计算参数，测试可因其他门控失败而假通过；每个负向测试应隔离唯一变化并有合法正对照。配置缺失不能被误分类为不适用从而缩小评分集合；独立评分域与母域修正必须有唯一拓扑，规则表中的状态、公式和手算反例同样需要一致性审查。

补充经验（M1 收敛）：负向测试隔离唯一变化并带可测正对照，证明门控实际控制两个物理计算路径；证据范围集合分类须与真实文件路径一致，局部窗口原因不能从全片分子状态直接继承。设计验收后只限定收尾，避免把边界小修变为无休止的全面重审。规则表与手算 fixture 先统一，门控实现与评分实现分别放行。

补充经验（M2/M4 初审）：模块读取质量字段不等于实际门控；先构造 missing 的单元 fixture 不能验证 valid+资格 false 的反例，更不能证明 M1→M2→M4 已接线。适用性、输入质量与约束触发应共享一致有效资格；未会签的指标方向或异量纲阈值不可在纯门控层暗自固化。

补充经验（M2/M4 复审整改）：有效集合资格必须统一为五项判定（适用 ∈ A ∧ 配置就绪 ∧ status=valid ∧ scoring_eligible 严格 true ∧ 原始值有限且成分完整），机制 2/3 复用同一资格；配置缺失保留适用性并记 config_not_ready，不借剔除缩小 A。联调必须真实调用 M1→M2→M4（外部区域配置→M2 适用性→DynamicConfig 主方向实际传入→窗口指标适配→M4 门控），主方向翻转须产生互补的真实逆向比例；fixture 中的移动轨迹要核算贴边/出界排除，否则会固化下界属性假阳性。

补充经验（M2/M4 再审）：完整视频驻留段与在线窗口停留不是同一统计量，时间交集不能替代前缀因果和空间归属；尚无可靠输入时保留适用域并明确缺失，优先避免扩大算法整改。候选参数同样要按实际单位、取值范围与调用链统一。

## 10. 资料导航与维护

- [README.md](README.md)：对外研究介绍及快速验证。
- [PROGRESS.md](PROGRESS.md)：历史进度，存在旧条目时结合最新合并与本文决策。
- [阶段规划](docs/阶段规划.md)、[软件开发流程](docs/开发流程_软件线.md)、[硬件开发流程](docs/开发流程_硬件线.md)。
- [RQ2 任务书](docs/RQ2开发任务书_黄玥.md)、[空间与尺度接口](docs/区域指标v1空间尺度接口.md)、[标定确认材料](docs/标定接口确认材料.md)。
- RQ2 动态指标与接口/CSI：[契约 v1.2.2](docs/RQ2_RQ3轨迹数据接口契约.md)、[CSI 设计](docs/RQ2第三批CSI设计.md)、[动态指标](code/scripts/zone_metrics_dynamic.py)、[双源对照](code/scripts/rq2_dual_source_compare.py)；[第三批工程拆分 PR #18](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/18) 设计已合并，ACCEPT；[工程拆分 v2](https://github.com/Onesummer-D/crowd-vision-state-assessment/blob/fe720efc399661fd5a90f2bd09ae1821965b4002/docs/RQ2第三批CSI工程拆分.md)、[Web 草案](https://github.com/Onesummer-D/crowd-vision-state-assessment/blob/00328b921d1f65aa2faff350fe812d5dc2fad922/docs/CSI本地Web接口.md)、[M1 PR #19](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/19) 已合并；[M2/M4 规则 PR #21](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/21) 已合并，[实现 PR #22](https://github.com/Onesummer-D/crowd-vision-state-assessment/pull/22) 已合并结项。
- [候选模型登记](code/records/候选模型登记.md)、[E4-a 报告](code/records/E4a结果报告.md)、[RQ3 三端记录](code/records/rq3_rknn_三端对照记录.md)、[制品登记](code/records/rq3_制品登记.md)。
- [受控场景实验采集与评价方案 V1.0](docs/受控场景实验采集与评价方案_V1.0.md)：#15 已合并，实际文件名以 main 为准；原 Word 由负责人保存。
- 板端分支 6ccbe38f：[环境准备清单](https://github.com/Onesummer-D/crowd-vision-state-assessment/blob/6ccbe38ff21bc68a809bc26739de13ecb971e291/docs/板端环境准备清单.md)、[最小链路运行手册](https://github.com/Onesummer-D/crowd-vision-state-assessment/blob/6ccbe38ff21bc68a809bc26739de13ecb971e291/docs/板端最小链路运行手册.md)、[接口对齐契约](https://github.com/Onesummer-D/crowd-vision-state-assessment/blob/6ccbe38ff21bc68a809bc26739de13ecb971e291/docs/板端接口对齐契约v1.2.2.md)、[制品白名单](https://github.com/Onesummer-D/crowd-vision-state-assessment/blob/6ccbe38ff21bc68a809bc26739de13ecb971e291/docs/板端制品白名单与SHA256核验清单.md)、[模块与测试入口](https://github.com/Onesummer-D/crowd-vision-state-assessment/blob/6ccbe38ff21bc68a809bc26739de13ecb971e291/docs/板端最小链路模块划分与测试入口.md)；到货后同步并修订两处文档。
- [联合验收记录](docs/RQ2_RQ3联合验收记录_v1.2.md)：双方技术签认及 sample04 公开授权留痕均完成；[roi_v2.1](code/outputs/exp_rq3_video_eval_v1_2_roi_v2/zones.json)、[来源登记](code/records/video_source_registry.json)。
- [数据台账](data/data_registry.csv)、[CI](.github/workflows/ci.yml)。

维护规则（负责人 2026-11-28 明确长期要求）：每次与工作进度有关的复审结束后，审查助手必须在同一轮同步更新仓库 handoff.md，先读取最新 main、只更新本文件、安全提交、远端回读、报告 commit/变更范围/CI。遇并发冲突或权限不足明确说明，不能假报成功。重要裁定、人员/Agent 所有权变更、阶段出口、PR 合并和研究方法冻结均应记录。短周期运行日志留在 PROGRESS 或实验记录，不在 handoff 中复制所有输出。交接时优先给下一对话最新仓库 URL、handoff.md 和刚收到的 Agent 汇报。

**当前主线：#19/#21/#22/#23/#24/#25/#26/#27/#28/#29/#31/#32均已合并；M6 ACCEPT WITH SCOPE · CLOSED，#33 M7-P0 ACCEPT WITH SCOPE（v3.34，P0.5限定留痕授权，P1/M8 HOLD），#30 W2 ADJUST WITH PARTIAL ACCEPTANCE（v3.35限定收尾）；W3/W4 HOLD，D2/D5 pending、D8 diagnostic_only、正式评分禁止；夏采购完成、设备到货验收待证据，A1等设备、A4结项、A2/A3备用。无新训练或量化。**

/**
 * 领域类型定义（W1 静态原型）。
 *
 * 语义约束（源自 W0 设计终审，严禁违反）：
 * - 当前正式 CSI 与 level 不可用：csi / level 恒为 null，formal_scoring_permitted 恒为 false。
 * - 真实零值与缺失值必须区分：人数为 0 是有效观测，null 才是缺失。
 * - 数据质量（quality/gate）、设备故障（fault）、人群状态（level）三者独立表达。
 * - 人工核查提示（human_review）独立于 level，仅在存在已核验证据时出现，不得由候选分数自行产生。
 * - 保留计算精度，仅在展示层舍入（见 viewmodels/format.ts）。
 * - 区分原始值 V（raw value）、最终参与分值 V_score、适用集合 A（applicable domain）
 *   与关键域；|V|/|A| 仅作覆盖信息。
 * - 时间新鲜度三分：结果生成时间 generated_at、末次观测时间 last_observed_at、
 *   服务连接状态 service_status。
 * - 数据来源 / 运行方式 / 算法用途三维独立（终审裁定），不合并为单一 mode。
 */

/** 四态：服务/评估语义，非人群等级。fault 为第四态，不得因示意图只画三卡而遗漏。 */
export type ZoneStatus = 'ok' | 'not_evaluable' | 'no_data' | 'fault'

/** 数据来源维度（终审三维度之一，字段名待黄确认） */
export type DataOrigin = 'synthetic' | 'authorized'

/** 运行方式维度（终审三维度之一） */
export type RunMode = 'replay' | 'live'

/** 算法用途及许可维度（终审三维度之一） */
export type AlgoPurpose = 'debug' | 'candidate' | 'formal_scoring_permitted'

/** 数据新鲜度分级（离线演示/回放语义，不冒充实时） */
export type Freshness = 'current' | 'stale' | 'historical' | 'offline_demo'

export interface TripleId {
  sessionId: string
  zoneId: string
  windowId: string
}

export interface SessionMeta {
  sessionId: string
  label: string
  recordedAt: string
  note: string
}

/** 原始观测计数（真实零值合法；null 表示该窗口无观测） */
export interface RawCounts {
  headcount: number | null
  areaM2: number | null
  framesValid: number | null
  framesTotal: number | null
}

/**
 * 单域候选指标（M3 候选输出口径）。
 * value_raw 为原始 V；value_score 为归一化后 V_score；二者分开。
 * D7：独立在线统计已完成，但 adapter 与 M3 接线仍 pending —— 展示时标注接线状态。
 */
export interface CandidateMetric {
  dimId: string
  label: string
  valueRaw: number | null
  valueScore: number | null
  unit: string
  /** degraded 值可展示，但不自动获得有效评分资格（不进入 V） */
  degraded: boolean
  /** D2 / D5 等 pending 维度在原型中仅占位，不产生任何数值 */
  pendingIntegration: boolean
}

/** 区域窗口快照：一次 (session, zone, window) 三元组的最新结果 */
export interface ZoneWindowSnapshot extends TripleId {
  status: ZoneStatus
  /** 状态原因码（fault / not_evaluable / no_data 的说明） */
  statusReason: string | null
  generatedAt: string
  lastObservedAt: string
  counts: RawCounts
  /** 峰值密度（D1，per m²，保留计算精度） */
  peakDensity: number | null
  /** 有效帧覆盖率 framesValid/framesTotal，0–1；与 0 人、null 三分 */
  frameCoverage: number | null
  metrics: CandidateMetric[]
  /** 适用集合：本窗口参与候选分值的原始维度 id 列表 */
  applicableDims: string[]
  /** 关键域列表（诊断用途，D8） */
  keyDims: string[]
  /** 人工核查：仅当有已核验证据时为非空，独立于 level */
  humanReview: { reason: string; evidenceChecked: boolean } | null
  /** formal_scoring_permitted 恒 false（W1 纪律） */
  formalScoringPermitted: false
  csi: null
  level: null
}

/** 历史序列中的一个窗口点；counts.headcount 为 null 时趋势图留断点 */
export interface HistoryPoint extends TripleId {
  windowStart: string
  generatedAt: string
  status: ZoneStatus
  headcount: number | null
  peakDensity: number | null
}

export interface QualityIssue {
  zoneId: string
  severity: 'info' | 'warning' | 'critical'
  code: string
  message: string
  /** 排除留痕：该窗口被排除出候选分值的原因 */
  exclusionReason: string | null
}

export interface QualityReport extends TripleId {
  generatedAt: string
  issues: QualityIssue[]
  /** 双资格分层：适用窗口 vs 被排除窗口数 */
  applicableWindowCount: number
  excludedWindowCount: number
}

/** 设备信息（精简版）：仅展示与数据来源/链路相关的静态信息，不做设备管理 */
export interface DeviceInfo {
  deviceId: string
  role: string
  model: string
  status: 'online' | 'offline' | 'unknown'
  note: string
}

/** 演示数据来源声明（横幅与关于页使用） */
export interface DemoContext {
  origin: DataOrigin
  runMode: RunMode
  purpose: AlgoPurpose
  serviceStatus: 'local_fixture' | 'connected' | 'disconnected'
  serviceStatusLabel: string
}

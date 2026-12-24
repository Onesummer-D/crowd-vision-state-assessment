/**
 * 领域类型定义（W1 静态原型 · P0.1 整改版）。
 *
 * 集合语义（会签口径，严禁违反）：
 *   A        适用指标域集合（结构上有定义、配置就绪的域）
 *   V        通过 M4 原始质量门控的有效域集合
 *   V_score  通过 M3 归一化后的最终有效域集合（候选 INMV 载体）
 *   必须满足 V_score ⊆ V ⊆ A。
 *   Critical 当前场景关键指标域集合，使用具体域编号（如 D1、D4）。
 *   INMV     单个指标域的归一化分值，0–100 尺度；前端不做归一化计算。
 *
 * 其他纪律（W0 终审 + v3.3 复审）：
 * - 正式 CSI 与 level 不可用：csi / level 恒 null；formal_scoring_permitted 为独立布尔且恒 false。
 * - 真实零值与缺失值必须区分；质量 / 设备故障 / 人群状态独立表达。
 * - 人工核查提示独立于 level，evidenceChecked=false 时必须真正抑制。
 * - 保留计算精度，仅展示层舍入。
 * - 时间新鲜度三分：generated_at / last_observed_at / service_status。
 * - 数据来源 / 运行方式 / 算法用途三维独立；用途枚举不得包含正式许可。
 */

/** 四态：服务/评估语义，非人群等级。fault 为第四态，不得因示意图只画三卡而遗漏。 */
export type ZoneStatus = 'ok' | 'not_evaluable' | 'no_data' | 'fault'

/** 数据来源维度（终审三维度之一，字段名待黄确认） */
export type DataOrigin = 'synthetic' | 'authorized'

/** 运行方式维度（终审三维度之一） */
export type RunMode = 'replay' | 'live'

/** 算法用途维度（独立于正式许可布尔值，不得包含 formal 枚举） */
export type AlgoPurpose = 'debug' | 'candidate'

  /** 域资格状态：有效 / 降级 / 结构不适用 / 缺失 / 配置未就绪 / 独立诊断（D8） */
export type DomainEligibility =
  | 'valid'
  | 'degraded'
  | 'not_applicable'
  | 'missing'
  | 'pending_config'
  | 'config_not_ready'
  | 'diagnostic_only'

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
 * 单域候选记录（一个指标域一条）。
 * - raw_* 为原始指标值（各自物理单位），不构成任何"分值"。
 * - inmv 为候选归一化分值（0–100），null 表示尚无候选分值。
 * - 手算依据在 fixture 注释中给出；前端不做归一化。
 * - D3 特殊：单域双成分（整数 N_stag + 有限 growth_per_s），
 *   成分级 0–1 尺度与域级 0–100 尺度分开，不新增 D3b 评分域。
 */
export interface DomainRecord {
  dimId: string
  label: string
  eligibility: DomainEligibility
  /** 原始值与单位（如 person_median_mps，m/s）；缺失为 null */
  rawValue: number | null
  rawUnit: string | null
  /** 候选域分值 INMV（0–100）；无候选分值为 null */
  inmv: number | null
  /** 域级双资格（v0.3 载荷透传）：原始质量门控资格 / 评分资格；D8 独立诊断域无资格字段 */
  localEligible?: boolean | null
  scoringEligible?: boolean | null
  /** D3 成分结构（仅 D3 使用）；参考界用于手算复核成分 0–1 分值 */
  d3Components?: {
    n_stag: number | null
    growth_per_s: number | null
    /** 成分级 0–1 尺度，与域级 INMV 分开 */
    n_stag_norm: number | null
    growth_norm: number | null
    /** 合成候选参考界（fixture 声明，供手算复核） */
    n_stag_bounds?: [number, number]
    growth_bounds?: [number, number]
  }
  /** D4 派生诊断：阶段参考偏离率 clip((μ−v)/μ, 0, 1)，0–1；与原始速度分开 */
  d4Deviation?: number | null
  /** D7 等接线 pending 域的展示值来源说明 */
  provenanceNote?: string | null
}

/** 区域窗口快照：一次 (session, zone, window) 三元组的结果 */
export interface ZoneWindowSnapshot extends TripleId {
  status: ZoneStatus
  statusReason: string | null
  /** 窗口起止（视频相对时间，字符串直渲） */
  windowStart: string
  windowEnd: string
  generatedAt: string
  lastObservedAt: string | null
  counts: RawCounts
  /** 峰值密度（D1 原始物理量，人/m²，保留计算精度）；无可靠标定依据时为 null */
  peakDensity: number | null
  /** 有效帧覆盖率 framesValid/framesTotal，0–1 */
  frameCoverage: number | null
  domains: DomainRecord[]
  /** 三个独立域集合：必须满足 V_score ⊆ V ⊆ A（fixture 层强制） */
  applicableDims: string[]
  validDims: string[]
  scoredDims: string[]
  /** 关键指标域集合（具体域编号） */
  criticalDims: string[]
  /** 历史回放标记：域明细与 V/V_score 评分资格不回放，不得继承最新窗口结果 */
  historicalReplay?: boolean
  /** M4 原始质量门控（fault/unavailable/partial/computable）；载荷透传 */
  rawGateState?: string | null
  /** 最终候选资格（candidate_met/candidate_not_met/not_evaluable）；载荷透传 */
  finalQualification?: string | null
  /** 人工核查：仅 evidenceChecked=true 才允许展示；独立于 level */
  humanReview: { reason: string; evidenceChecked: boolean } | null
  /** 人工核查被抑制时的说明（如 evidence_checked=false），展示层据此提示 */
  humanReviewSuppressed?: string | null
  /** 数据来源（synthetic/authorized），HTTP 载荷映射；fixture 演示数据可不填 */
  origin?: DataOrigin
  /** 运行方式（replay/live），HTTP 载荷映射；fixture 演示数据可不填 */
  runMode?: RunMode
  /** 算法用途及许可（debug/candidate），HTTP 载荷映射；fixture 演示数据可不填 */
  purpose?: AlgoPurpose
  csi: null
  level: null
  formalScoringPermitted: false
}

/** 历史序列中的一个窗口点；保存真实窗口起止；counts.headcount 为 null 时趋势图留断点 */
export interface HistoryPoint extends TripleId {
  windowStart: string
  windowEnd: string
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
  /** 影响范围说明 */
  impact: string
  /** 排除留痕：该窗口被排除出有效域集合的原因 */
  exclusionReason: string | null
}

export interface QualityReport extends TripleId {
  generatedAt: string
  issues: QualityIssue[]
  /** status=ok 窗口数：仅表示数据状态正常，不等于适用/有效评分窗口数 */
  okWindowCount: number
  /** 非 ok（not_evaluable/no_data/fault）窗口数 */
  otherWindowCount: number
}

export interface DeviceInfo {
  deviceId: string
  role: string
  model: string
  status: 'online' | 'offline' | 'unknown'
  note: string
}

/** 演示数据来源声明（三维独立；正式许可为独立布尔） */
export interface DemoContext {
  origin: DataOrigin
  runMode: RunMode
  purpose: AlgoPurpose
  formalScoringPermitted: false
  serviceStatus: 'local_fixture' | 'connected' | 'disconnected'
  serviceStatusLabel: string
}

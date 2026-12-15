/**
 * 本地合成 fixture（synthetic/debug · P0.2 整改版）。
 *
 * 数据身份纪律：
 * - 会话 / 区域 / 窗口 / 时间严格一致：generated_at = windowStart + 10s，
 *   last_observed_at = windowEnd − 5s；不存在生成时间早于窗口的矛盾记录。
 * - 三个域集合在 fixture 层即满足 V_score ⊆ V ⊆ A，由测试强制校验。
 * - INMV（0–100）手算依据写在各域注释中；前端不做归一化。
 * - qualityOf 由对应会话的真实 fixture 快照生成，禁止跨会话串用。
 * - 全部数据手工编造，与真实采集与算法输出隔离。
 *   csi=null、level=null、formal_scoring_permitted=false 贯穿全部窗口。
 */
import type {
  DomainRecord,
  HistoryPoint,
  QualityReport,
  SessionMeta,
  ZoneWindowSnapshot,
} from '../types/domain'

export const FIXTURE_LABEL = 'synthetic / debug' as const

export const sessions: SessionMeta[] = [
  { sessionId: 'S1', label: '合成会话 S1（受控场景演示）', recordedAt: '2026-12-10T14:00:00+08:00', note: '四区域连续采集（5 分钟窗口），含 0/null/fault/not_evaluable 反例' },
  { sessionId: 'S2', label: '合成会话 S2（多窗口回放）', recordedAt: '2026-12-12T09:00:00+08:00', note: '三区域（C 未布设），10 分钟窗口' },
]

/* ---------- 时间工具：窗口起止与派生时间 ---------- */

function fmtHMS(totalSeconds: number): string {
  const h = Math.floor(totalSeconds / 3600)
  const m = Math.floor((totalSeconds % 3600) / 60)
  const s = totalSeconds % 60
  return [h, m, s].map((v) => String(v).padStart(2, '0')).join(':')
}

function winTimes(date: string, start: string, minutes: number) {
  const [h, m, sec] = start.split(':').map(Number)
  const base = h * 3600 + m * 60 + sec
  return {
    windowStart: `${date}T${fmtHMS(base)}+08:00`,
    windowEnd: `${date}T${fmtHMS(base + minutes * 60)}+08:00`,
    generatedAt: `${date}T${fmtHMS(base + 10)}+08:00`,
    lastObservedAt: `${date}T${fmtHMS(base + minutes * 60 - 5)}+08:00`,
  }
}

/* ---------- 域记录构造 ---------- */

function rec(partial: Partial<DomainRecord> & { dimId: string; label: string }): DomainRecord {
  return {
    eligibility: 'valid',
    rawValue: null,
    rawUnit: null,
    inmv: null,
    provenanceNote: null,
    ...partial,
  }
}

/**
 * 手算依据（合成示例，等权/线性映射仅用于 fixture 编造，前端不计算）：
 * - D1：INMV = peak/2.0 × 100（2.0 人/m² 合成参考上限）
 * - D3：等权成分均值 × 100（成分级 0–1 尺度，与域级 INMV 分开）
 * - D4：INMV = deviation/0.5 × 100（0.5 合成参考上限偏离率）
 */
function zoneADomains(peak: number, medianMps: number, stagNorm: number, growthNorm: number): DomainRecord[] {
  const dev = Math.max(0, Math.min(1, (1.2 - medianMps) / 1.2))
  return [
    rec({ dimId: 'D1', label: '峰值密度（D1）', rawValue: peak, rawUnit: '人/m²', inmv: Math.round((peak / 2.0) * 1000) / 10 }),
    rec({
      dimId: 'D3', label: '滞留增长（D3，单域双成分）',
      rawValue: null, rawUnit: null,
      inmv: Math.round(((stagNorm + growthNorm) / 2) * 1000) / 10,
      d3Components: {
        n_stag: Math.round(stagNorm * 20), // 非负整数滞留人数（合成）
        growth_per_s: Math.round(growthNorm * 0.04 * 10000) / 10000, // 有限增长速率（合成）
        n_stag_norm: stagNorm,
        growth_norm: growthNorm,
      },
    }),
    rec({ dimId: 'D4', label: '速度中位数（D4）', rawValue: medianMps, rawUnit: 'm/s', inmv: Math.round((dev / 0.5) * 1000) / 10, d4Deviation: Math.round(dev * 10000) / 10000 }),
    rec({ dimId: 'D7', label: '在线停留下界（D7）', eligibility: 'pending_config', rawValue: 42.5, rawUnit: 's', inmv: null, provenanceNote: '合成在线下界示例值；adapter / M3 接线 pending，候选分值恒 null，不进入 V_score' }),
    rec({ dimId: 'D2', label: 'D2（待集成）', eligibility: 'pending_config', provenanceNote: '结构已定义，集成未就绪，本窗口无数值' }),
    rec({ dimId: 'D5', label: 'D5（待集成）', eligibility: 'pending_config', provenanceNote: '结构已定义，集成未就绪，本窗口无数值' }),
    rec({ dimId: 'D8', label: '趋势诊断项（D8）', eligibility: 'not_applicable', provenanceNote: '独立趋势诊断，不参与候选评分' }),
  ]
}

/* ---------- 最新窗口快照 ---------- */

export const snapshots: ZoneWindowSnapshot[] = [
  {
    sessionId: 'S1', zoneId: 'A', windowId: 'W038', status: 'ok', statusReason: null,
    ...winTimes('2026-12-10', '14:40:00', 5),
    counts: { headcount: 18, areaM2: 21.0, framesValid: 294, framesTotal: 300 },
    peakDensity: 0.8571428571, frameCoverage: 0.98,
    domains: zoneADomains(0.8571428571, 1.05, 0.33, 0.33),
    applicableDims: ['D1', 'D3', 'D4'],
    validDims: ['D1', 'D3', 'D4'],
    scoredDims: ['D1', 'D3', 'D4'],
    criticalDims: ['D1', 'D4'],
    humanReview: null,
    csi: null, level: null, formalScoringPermitted: false,
  },
  {
    sessionId: 'S1', zoneId: 'B', windowId: 'W038', status: 'not_evaluable',
    statusReason: 'calibration_invalid：本窗口标定无效；人数观测独立可靠，物理密度无可靠标定依据',
    ...winTimes('2026-12-10', '14:40:00', 5),
    counts: { headcount: 6, areaM2: null, framesValid: 132, framesTotal: 300 },
    peakDensity: null, frameCoverage: 0.44,
    domains: [
      rec({ dimId: 'D1', label: '峰值密度（D1）', eligibility: 'degraded', provenanceNote: '标定无效：物理密度缺失，不展示无可靠依据的密度值' }),
      rec({ dimId: 'D3', label: '滞留增长（D3）', eligibility: 'missing' }),
      rec({ dimId: 'D4', label: '速度中位数（D4）', eligibility: 'missing' }),
    ],
    applicableDims: ['D1', 'D3', 'D4'],
    validDims: [],
    scoredDims: [],
    criticalDims: ['D1', 'D3'],
    // evidenceChecked=false：人工核查提示必须被真正抑制（设备/标定质量问题不冒充人群异常证据）
    humanReview: { reason: '候选分数异常提示（合成占位，未经核验）', evidenceChecked: false },
    csi: null, level: null, formalScoringPermitted: false,
  },
  {
    sessionId: 'S1', zoneId: 'C', windowId: 'W038', status: 'no_data',
    statusReason: 'no_window_data：该区域设备尚未布设，本窗口无数据',
    ...winTimes('2026-12-10', '14:40:00', 5),
    counts: { headcount: null, areaM2: null, framesValid: null, framesTotal: null },
    peakDensity: null, frameCoverage: null,
    domains: [
      rec({ dimId: 'D1', label: '峰值密度（D1）', eligibility: 'missing' }),
      rec({ dimId: 'D3', label: '滞留增长（D3）', eligibility: 'missing' }),
      rec({ dimId: 'D4', label: '速度中位数（D4）', eligibility: 'missing' }),
    ],
    applicableDims: [], validDims: [], scoredDims: [], criticalDims: [],
    humanReview: null,
    csi: null, level: null, formalScoringPermitted: false,
  },
  {
    sessionId: 'S1', zoneId: 'D', windowId: 'W038', status: 'fault',
    statusReason: 'device_fault：边缘节点心跳丢失，本窗口无有效上报；不输出伪造指标',
    ...winTimes('2026-12-10', '14:40:00', 5),
    lastObservedAt: null, // fault 不伪造末次观测时间
    counts: { headcount: null, areaM2: null, framesValid: null, framesTotal: null },
    peakDensity: null, frameCoverage: null,
    domains: [],
    applicableDims: [], validDims: [], scoredDims: [], criticalDims: [],
    humanReview: null,
    csi: null, level: null, formalScoringPermitted: false,
  },
  {
    sessionId: 'S2', zoneId: 'A', windowId: 'W012', status: 'ok', statusReason: null,
    ...winTimes('2026-12-12', '09:50:00', 10),
    counts: { headcount: 9, areaM2: 21.0, framesValid: 285, framesTotal: 300 },
    peakDensity: 0.4285714286, frameCoverage: 0.95,
    domains: [
      ...zoneADomains(0.4285714286, 1.1, 0.3, 0.28).filter((d) => ['D1', 'D4', 'D7', 'D2', 'D5', 'D8'].includes(d.dimId)),
    ],
    applicableDims: ['D1', 'D4'],
    validDims: ['D1', 'D4'],
    scoredDims: ['D1', 'D4'],
    criticalDims: ['D1', 'D4'],
    humanReview: null,
    csi: null, level: null, formalScoringPermitted: false,
  },
  {
    sessionId: 'S2', zoneId: 'B', windowId: 'W012', status: 'ok', statusReason: null,
    ...winTimes('2026-12-12', '09:50:00', 10),
    counts: { headcount: 3, areaM2: 12.5, framesValid: 291, framesTotal: 300 },
    peakDensity: 0.24, frameCoverage: 0.97,
    domains: [
      rec({ dimId: 'D1', label: '峰值密度（D1）', rawValue: 0.24, rawUnit: '人/m²', inmv: 12.0 }),
      rec({ dimId: 'D7', label: '在线停留下界（D7）', eligibility: 'pending_config', rawValue: 55.0, rawUnit: 's', inmv: null, provenanceNote: '合成在线下界示例值；adapter / M3 接线 pending' }),
      rec({ dimId: 'D8', label: '趋势诊断项（D8）', eligibility: 'not_applicable', provenanceNote: '独立趋势诊断，不参与候选评分' }),
    ],
    applicableDims: ['D1'],
    validDims: ['D1'],
    scoredDims: ['D1'],
    criticalDims: ['D1'],
    humanReview: null,
    csi: null, level: null, formalScoringPermitted: false,
  },
  {
    sessionId: 'S2', zoneId: 'C', windowId: 'W012', status: 'no_data',
    statusReason: 'no_window_data：该区域设备尚未布设，本窗口无数据',
    ...winTimes('2026-12-12', '09:50:00', 10),
    counts: { headcount: null, areaM2: null, framesValid: null, framesTotal: null },
    peakDensity: null, frameCoverage: null,
    domains: [rec({ dimId: 'D1', label: '峰值密度（D1）', eligibility: 'missing' })],
    applicableDims: [], validDims: [], scoredDims: [], criticalDims: [],
    humanReview: null,
    csi: null, level: null, formalScoringPermitted: false,
  },
]

/* ---------- 历史序列（与快照时间轴一致；缺失留 null） ---------- */

function hp(sessionId: string, zoneId: string, windowId: string, date: string, start: string, minutes: number, status: HistoryPoint['status'], headcount: number | null, peakDensity: number | null): HistoryPoint {
  const t = winTimes(date, start, minutes)
  return { sessionId, zoneId, windowId, windowStart: start, generatedAt: t.generatedAt, status, headcount, peakDensity }
}

const S1A: HistoryPoint[] = [
  hp('S1', 'A', 'W031', '2026-12-10', '14:05:00', 5, 'ok', 4, 0.1904761905),
  hp('S1', 'A', 'W032', '2026-12-10', '14:10:00', 5, 'ok', 7, 0.3333333333),
  hp('S1', 'A', 'W033', '2026-12-10', '14:15:00', 5, 'ok', 12, 0.5714285714),
  hp('S1', 'A', 'W034', '2026-12-10', '14:20:00', 5, 'ok', 0, 0),
  hp('S1', 'A', 'W035', '2026-12-10', '14:25:00', 5, 'no_data', null, null),
  hp('S1', 'A', 'W036', '2026-12-10', '14:30:00', 5, 'ok', 16, 0.7619047619),
  hp('S1', 'A', 'W037', '2026-12-10', '14:35:00', 5, 'ok', 21, 1.0),
  hp('S1', 'A', 'W038', '2026-12-10', '14:40:00', 5, 'ok', 18, 0.8571428571),
]

const S1B: HistoryPoint[] = [
  hp('S1', 'B', 'W033', '2026-12-10', '14:15:00', 5, 'ok', 5, 0.4),
  hp('S1', 'B', 'W034', '2026-12-10', '14:20:00', 5, 'ok', 8, 0.64),
  hp('S1', 'B', 'W035', '2026-12-10', '14:25:00', 5, 'fault', null, null),
  hp('S1', 'B', 'W036', '2026-12-10', '14:30:00', 5, 'ok', 4, 0.32),
  hp('S1', 'B', 'W037', '2026-12-10', '14:35:00', 5, 'not_evaluable', 6, 0.48),
  hp('S1', 'B', 'W038', '2026-12-10', '14:40:00', 5, 'not_evaluable', 6, null),
]

const S1D: HistoryPoint[] = [
  hp('S1', 'D', 'W037', '2026-12-10', '14:35:00', 5, 'fault', null, null),
  hp('S1', 'D', 'W038', '2026-12-10', '14:40:00', 5, 'fault', null, null),
]

const S2A: HistoryPoint[] = [
  hp('S2', 'A', 'W008', '2026-12-12', '09:10:00', 10, 'ok', 2, 0.0952380952),
  hp('S2', 'A', 'W009', '2026-12-12', '09:20:00', 10, 'ok', 5, 0.2380952381),
  hp('S2', 'A', 'W010', '2026-12-12', '09:30:00', 10, 'ok', 0, 0),
  hp('S2', 'A', 'W011', '2026-12-12', '09:40:00', 10, 'ok', 11, 0.5238095238),
  hp('S2', 'A', 'W012', '2026-12-12', '09:50:00', 10, 'ok', 9, 0.4285714286),
]

const S2B: HistoryPoint[] = [
  hp('S2', 'B', 'W010', '2026-12-12', '09:30:00', 10, 'fault', null, null),
  hp('S2', 'B', 'W011', '2026-12-12', '09:40:00', 10, 'ok', 3, 0.24),
  hp('S2', 'B', 'W012', '2026-12-12', '09:50:00', 10, 'ok', 3, 0.24),
]

const HISTORY: Record<string, HistoryPoint[]> = {
  'S1/A': S1A, 'S1/B': S1B, 'S1/D': S1D, 'S2/A': S2A, 'S2/B': S2B,
}

export function historyOf(sessionId: string, zoneId: string): HistoryPoint[] {
  return HISTORY[`${sessionId}/${zoneId}`] ?? []
}

/* ---------- 质量报告：由对应会话快照生成（禁止跨会话串用） ---------- */

export function qualityOf(sessionId: string): QualityReport {
  const zones = snapshots.filter((s) => s.sessionId === sessionId)
  const issues: QualityReport['issues'] = []
  for (const z of zones) {
    if (z.status === 'not_evaluable') {
      issues.push({
        zoneId: z.zoneId, severity: 'critical', code: 'calibration_invalid',
        message: `区域 ${z.zoneId} 本窗口标定无效`,
        impact: '物理密度缺失；人数观测独立可靠；V = ∅，不产生候选分值',
        exclusionReason: '标定无效窗口排除出有效域集合 V',
      })
    }
    if (z.status === 'no_data') {
      issues.push({
        zoneId: z.zoneId, severity: 'warning', code: 'no_window_data',
        message: `区域 ${z.zoneId} 本窗口无数据（设备未布设）`,
        impact: '该窗口不进入任何统计分母',
        exclusionReason: null,
      })
    }
    if (z.status === 'fault') {
      issues.push({
        zoneId: z.zoneId, severity: 'critical', code: 'device_fault',
        message: `区域 ${z.zoneId} 边缘节点心跳丢失（设备故障）`,
        impact: '本窗口无有效上报，不输出伪造指标',
        exclusionReason: null,
      })
    }
    const d7 = z.domains.find((d) => d.dimId === 'D7' && d.eligibility === 'pending_config')
    if (d7 && z.status === 'ok') {
      issues.push({
        zoneId: z.zoneId, severity: 'info', code: 'dwell_adapter_pending',
        message: 'D7 独立在线统计已完成，adapter / M3 接线仍 pending',
        impact: '仅展示合成在线下界示例，候选分值恒 null，不进入 V_score',
        exclusionReason: null,
      })
    }
  }
  const excluded = zones.filter((s) => s.status !== 'ok').length
  const latest = zones.map((z) => z.generatedAt).sort().at(-1) ?? ''
  return {
    sessionId, zoneId: '*', windowId: 'latest',
    generatedAt: latest,
    applicableWindowCount: zones.length - excluded,
    excludedWindowCount: excluded,
    issues,
  }
}

export const devices = [
  { deviceId: 'edge-01', role: '边缘推理节点', model: 'RK3588（规划部署目标）', status: 'unknown' as const, note: 'W1 原型未接入真实设备，状态为占位展示' },
  { deviceId: 'cam-A', role: '区域 A 相机', model: '合成占位', status: 'unknown' as const, note: 'synthetic fixture 来源，非真实设备' },
]

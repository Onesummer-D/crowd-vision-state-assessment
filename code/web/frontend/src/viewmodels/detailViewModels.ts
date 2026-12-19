/**
 * 区域详情 / 历史回溯 / 质量诊断 ViewModel（P0.1/P0.2 整改版）。
 */
import type { DomainEligibility, HistoryPoint, QualityReport, ZoneWindowSnapshot } from '../types/domain'
import { STATUS_LABEL } from './overviewViewModel'

export const ELIGIBILITY_LABEL: Record<DomainEligibility, string> = {
  valid: '有效',
  degraded: '降级',
  not_applicable: '结构不适用',
  missing: '缺失',
  pending_config: '配置未就绪',
  config_not_ready: '配置未就绪',
  diagnostic_only: '独立诊断',
}

export interface DomainRowModel {
  dimId: string
  label: string
  eligibility: DomainEligibility
  eligibilityLabel: string
  rawValue: number | null
  rawUnit: string | null
  /** 候选域分值 INMV（0–100）；null = 无候选分值 */
  inmv: number | null
  d3Components: ZoneWindowSnapshot['domains'][number]['d3Components'] | null
  d4Deviation: number | null
  provenanceNote: string | null
  inA: boolean
  inV: boolean
  inVScore: boolean
}

export interface ZoneDetailModel {
  triple: string
  windowRange: string
  isHistoricalReplay: boolean
  status: ZoneWindowSnapshot['status']
  statusLabel: string
  statusReason: string | null
  headcount: number | null
  areaM2: number | null
  peakDensity: number | null
  frameCoverage: number | null
  generatedAt: string
  lastObservedAt: string | null
  domains: DomainRowModel[]
  setInfo: string
  /** |V| / |V_score|：null = 不可用/未知（历史不回放），与真实空集合（0）区分 */
  validCount: number | null
  scoredCount: number | null
  setViolations: string[]
  criticalDims: string[]
  /** 人工核查：仅 evidenceChecked=true 展示；false 输出抑制说明（不展示提示本体） */
  humanReview: ZoneWindowSnapshot['humanReview']
  humanReviewSuppressed: string | null
}

/** 集合包含校验：V_score ⊆ V ⊆ A；违规列表供测试与 UI 警示 */
export function checkSetInclusion(s: ZoneWindowSnapshot): string[] {
  const violations: string[] = []
  const A = new Set(s.applicableDims)
  const V = new Set(s.validDims)
  for (const d of s.validDims) if (!A.has(d)) violations.push(`V 含不在 A 中的域 ${d}`)
  for (const d of s.scoredDims) {
    if (!A.has(d)) violations.push(`V_score 含不在 A 中的域 ${d}`)
    if (!V.has(d)) violations.push(`V_score 含不在 V 中的域 ${d}`)
  }
  return violations
}

export function buildZoneDetail(s: ZoneWindowSnapshot): ZoneDetailModel {
  const A = new Set(s.applicableDims)
  const V = new Set(s.validDims)
  const VS = new Set(s.scoredDims)
  const domains: DomainRowModel[] = s.domains.map((d) => ({
    dimId: d.dimId,
    label: d.label,
    eligibility: d.eligibility,
    eligibilityLabel: ELIGIBILITY_LABEL[d.eligibility],
    rawValue: d.rawValue,
    rawUnit: d.rawUnit,
    inmv: d.inmv,
    d3Components: d.d3Components ?? null,
    d4Deviation: d.d4Deviation ?? null,
    provenanceNote: d.provenanceNote ?? null,
    inA: A.has(d.dimId),
    inV: V.has(d.dimId),
    inVScore: VS.has(d.dimId),
  }))
  const violations = checkSetInclusion(s)
  const humanReviewSuppressed =
    s.humanReview && !s.humanReview.evidenceChecked
      ? '人工核查提示已抑制：无已核验证据，不得由候选分数或设备/标定质量问题自行产生人群异常提示。'
      : null
  const historical = s.historicalReplay ?? (s.domains.length === 0 && s.status === 'ok')
  // 历史不回放：V/V_score 为未知（不可用占位），禁止显示为 0（0 仅表达真实空集合）
  const setInfo = historical
    ? `|A| = ${A.size}（适用域，区域静态配置） · |V| = —（历史不回放，未知） · |V_score| = —（历史不回放，未知）` +
      ' · A/Critical 为区域静态配置；V/V_score 历史不回放，评分资格不可用（未知区别于真实空集合 0）'
    : `|A| = ${A.size}（适用域） · |V| = ${V.size}（M4 门控有效域） · |V_score| = ${VS.size}（归一化最终有效域） · 满足 V_score ⊆ V ⊆ A`
  return {
    triple: `${s.sessionId} / ${s.zoneId} / ${s.windowId}`,
    windowRange: `${s.windowStart.slice(11, 19)}–${s.windowEnd.slice(11, 19)}`,
    isHistoricalReplay: historical,
    status: s.status,
    statusLabel: STATUS_LABEL[s.status],
    statusReason: s.statusReason,
    headcount: s.counts.headcount,
    areaM2: s.counts.areaM2,
    peakDensity: s.peakDensity,
    frameCoverage: s.frameCoverage,
    generatedAt: s.generatedAt,
    lastObservedAt: s.lastObservedAt,
    domains,
    setInfo,
    validCount: historical ? null : V.size,
    scoredCount: historical ? null : VS.size,
    setViolations: violations,
    criticalDims: s.criticalDims,
    humanReview: s.humanReview?.evidenceChecked ? s.humanReview : null,
    humanReviewSuppressed,
  }
}

export interface TrendModel {
  zoneId: string
  windowIds: string[]
  labels: string[]
  /** headcount 序列：缺失为 null，图表层 connectNulls=false 留断点 */
  headcounts: (number | null)[]
  statuses: HistoryPoint['status'][]
  zeroWindows: number
  gapWindows: number
}

export function buildTrend(points: HistoryPoint[]): TrendModel {
  return {
    zoneId: points[0]?.zoneId ?? '',
    windowIds: points.map((p) => p.windowId),
    labels: points.map((p) => p.windowStart),
    headcounts: points.map((p) => p.headcount),
    statuses: points.map((p) => p.status),
    zeroWindows: points.filter((p) => p.headcount === 0).length,
    gapWindows: points.filter((p) => p.headcount === null).length,
  }
}

export interface QualityViewModel {
  sessionId: string
  generatedAt: string
  /** status=ok 窗口数（仅数据状态语义，不等于适用/有效评分窗口） */
  okWindowCount: number
  otherWindowCount: number
  issues: QualityReport['issues']
  deviceFaults: QualityReport['issues']
  calibrationIssues: QualityReport['issues']
}

export function buildQualityView(r: QualityReport): QualityViewModel {
  return {
    sessionId: r.sessionId,
    generatedAt: r.generatedAt,
    okWindowCount: r.okWindowCount,
    otherWindowCount: r.otherWindowCount,
    issues: r.issues,
    deviceFaults: r.issues.filter((i) => i.code === 'device_fault'),
    calibrationIssues: r.issues.filter((i) => i.code === 'calibration_invalid'),
  }
}

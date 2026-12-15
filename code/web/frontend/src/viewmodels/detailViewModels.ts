/**
 * 区域详情 / 历史回溯 / 质量诊断 ViewModel。
 */
import type { HistoryPoint, QualityReport, ZoneWindowSnapshot } from '../types/domain'
import { STATUS_LABEL } from './overviewViewModel'

export interface MetricRowModel {
  dimId: string
  label: string
  valueRaw: number | null
  valueScore: number | null
  unit: string
  degraded: boolean
  pendingIntegration: boolean
  inApplicableSet: boolean
}

export interface ZoneDetailModel {
  triple: string
  status: ZoneWindowSnapshot['status']
  statusLabel: string
  statusReason: string | null
  headcount: number | null
  areaM2: number | null
  peakDensity: number | null
  frameCoverage: number | null
  generatedAt: string
  lastObservedAt: string
  metrics: MetricRowModel[]
  /** 覆盖信息：|V| / |A|，仅说明候选维度覆盖，不代表任何率 */
  coverageInfo: string
  keyDims: string[]
  humanReview: ZoneWindowSnapshot['humanReview']
  humanReviewNote: string | null
}

export function buildZoneDetail(s: ZoneWindowSnapshot): ZoneDetailModel {
  const applicable = new Set(s.applicableDims)
  const metrics = s.metrics.map((mm) => ({
    ...mm,
    inApplicableSet: applicable.has(mm.dimId),
  }))
  const humanReviewNote =
    s.humanReview && !s.humanReview.evidenceChecked
      ? '提示被抑制：无已核验证据，不得由候选分数自行产生人工核查提示'
      : null
  return {
    triple: `${s.sessionId} / ${s.zoneId} / ${s.windowId}`,
    status: s.status,
    statusLabel: STATUS_LABEL[s.status],
    statusReason: s.statusReason,
    headcount: s.counts.headcount,
    areaM2: s.counts.areaM2,
    peakDensity: s.peakDensity,
    frameCoverage: s.frameCoverage,
    generatedAt: s.generatedAt,
    lastObservedAt: s.lastObservedAt,
    metrics,
    coverageInfo: `|V| = ${s.metrics.filter((mm) => mm.valueRaw !== null).length}（有原始值维度）· |A| = ${s.applicableDims.length}（适用集合，仅覆盖信息）`,
    keyDims: s.keyDims,
    humanReview: s.humanReview,
    humanReviewNote,
  }
}

export interface TrendModel {
  zoneId: string
  windowIds: string[]
  labels: string[]
  /** headcount 序列：缺失为 null，图表层 connectNulls=false 留断点 */
  headcounts: (number | null)[]
  /** 各点状态，用于断点/异态标注说明 */
  statuses: HistoryPoint['status'][]
  /** 真实 0 值窗口数（与缺失区分的关键反例） */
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
  applicableWindowCount: number
  excludedWindowCount: number
  issues: QualityReport['issues']
  /** 故障类问题单独列出：设备故障与数据质量、人群状态相互独立 */
  deviceFaults: QualityReport['issues']
}

export function buildQualityView(r: QualityReport): QualityViewModel {
  return {
    sessionId: r.sessionId,
    generatedAt: r.generatedAt,
    applicableWindowCount: r.applicableWindowCount,
    excludedWindowCount: r.excludedWindowCount,
    issues: r.issues,
    deviceFaults: r.issues.filter((i) => i.code === 'device_fault'),
  }
}

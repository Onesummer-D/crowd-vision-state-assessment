/**
 * 监测总览 ViewModel（P0.2 整改版）。
 *
 * KPI 口径纪律：
 * - 标题与口径明确部分统计：已观测区域 / 有效区域 / 可用区域，注明分母与未覆盖区域；
 * - 禁止跨不同步窗口加总；同步判定 = 同会话 + 同 windowId + 同窗口起止；
 * - 峰值密度取有效区域最大值，非平均；
 * - 区域未去重时，人数之和不得称为独立人员总数；
 * - 评分资格不由 status=ok 推导：域资格分层（V/V_score）与窗口质量计数相互独立。
 */
import type { ZoneWindowSnapshot } from '../types/domain'

export interface ZoneCardModel {
  zoneId: string
  status: ZoneWindowSnapshot['status']
  statusLabel: string
  statusReason: string | null
  headcount: number | null
  frameCoverage: number | null
  /** 人工核查（仅 evidenceChecked=true 传入；false 已在 build 层抑制） */
  humanReview: ZoneWindowSnapshot['humanReview']
  /** 域资格分层：|A| / |V| / |V_score| */
  setSizes: { a: number; v: number; vs: number }
}

export interface OverviewModel {
  sessionId: string
  windowId: string | null
  zoneCards: ZoneCardModel[]
  observedZones: number
  uncoveredZones: string[]
  kpi: {
    observedHeadcount: { value: number | null; caliber: string }
    maxPeakDensity: { value: number | null; caliber: string }
    csi: { value: null; caliber: string }
    avgFrameCoverage: { value: number | null; caliber: string }
  }
  syncNote: string
  /** 区域未去重声明 */
  overlapNote: string | null
  /** 数据身份异常说明（null = 全部合法） */
  identityNote: string | null
  /** 存在身份异常（错误会话/错误区域/重复冲突）时三个同窗汇总 KPI 一律置空 */
  identityAnomaly: boolean
}

export const STATUS_LABEL: Record<ZoneWindowSnapshot['status'], string> = {
  ok: '数据可用',
  not_evaluable: '不可评估',
  no_data: '暂无数据',
  fault: '设备故障',
}

export function buildZoneCard(s: ZoneWindowSnapshot): ZoneCardModel {
  return {
    zoneId: s.zoneId,
    status: s.status,
    statusLabel: STATUS_LABEL[s.status],
    statusReason: s.statusReason,
    headcount: s.counts.headcount,
    frameCoverage: s.frameCoverage,
    humanReview: s.humanReview?.evidenceChecked ? s.humanReview : null,
    setSizes: {
      a: s.applicableDims.length,
      v: s.validDims.length,
      vs: s.scoredDims.length,
    },
  }
}

/** 同步窗口判定：同请求会话 + 区域唯一 + 同窗口号 + 同窗口起止时间。
 *  任一不满足（混窗 / 错误会话 / 重复区域）即判定不同步，同窗汇总 KPI 一律置空。 */
function sameSyncWindow(sessionId: string, snapshots: ZoneWindowSnapshot[]): boolean {
  if (snapshots.length === 0) return false
  const zoneIds = new Set(snapshots.map((s) => s.zoneId))
  if (zoneIds.size !== snapshots.length) return false
  const first = snapshots[0]
  return snapshots.every(
    (s) =>
      s.sessionId === sessionId &&
      s.sessionId === first.sessionId &&
      s.windowId === first.windowId &&
      s.windowStart === first.windowStart &&
      s.windowEnd === first.windowEnd,
  )
}

/**
 * 数据身份校验（fail-closed 保守合同）：
 * - 逐请求绑定（requestZones 与 snapshots 按位置对应）：第 i 条响应必须
 *   与该次请求的 sessionId、zoneId 完全一致，防止合法区域间响应互换
 *   （A/B 均属于合法清单时仅查清单无法识别互换）；
 * - 错误会话记录：剔除；
 * - 同会话但不在合法区域清单（legalZones）：拒绝；
 * - 同区域重复冲突：该区域全部记录隔离（不采用保留首项的任意选择，
 *   交换输入顺序不得改变结果）；
 * - 存在任一身份异常：三个同窗汇总 KPI 一律置空；其他合法区域仍可单独查看。
 */
export interface IdentityVerdict {
  legal: ZoneWindowSnapshot[]
  anomaly: boolean
  note: string | null
}

export function verifyIdentity(
  sessionId: string,
  snapshots: ZoneWindowSnapshot[],
  legalZones?: string[],
  requestZones?: string[],
): IdentityVerdict {
  const seen = new Set<string>()
  const conflictZones = new Set<string>()
  const wrongSession: string[] = []
  const wrongZone: string[] = []
  const mismatched: string[] = []
  const valid: ZoneWindowSnapshot[] = []
  // 逐请求绑定仅在清单与响应一一对应时生效
  const hasBinding = requestZones != null && requestZones.length === snapshots.length
  snapshots.forEach((s, i) => {
    if (hasBinding && (s.sessionId !== sessionId || s.zoneId !== requestZones[i])) {
      mismatched.push(`${s.sessionId}/${s.zoneId}（请求 ${sessionId}/${requestZones[i]}）`)
      return
    }
    if (s.sessionId !== sessionId) {
      wrongSession.push(`${s.sessionId}/${s.zoneId}`)
      return
    }
    if (legalZones && !legalZones.includes(s.zoneId)) {
      wrongZone.push(`${s.sessionId}/${s.zoneId}`)
      return
    }
    if (seen.has(s.zoneId)) {
      conflictZones.add(s.zoneId) // 冲突区域全部记录隔离
      return
    }
    seen.add(s.zoneId)
    valid.push(s)
  })
  const legal = valid.filter((s) => !conflictZones.has(s.zoneId))
  const parts: string[] = []
  if (mismatched.length > 0) parts.push(`已隔离响应与请求不符的记录：${mismatched.join('、')}`)
  if (wrongSession.length > 0) parts.push(`已剔除错误会话记录：${wrongSession.join('、')}`)
  if (wrongZone.length > 0) parts.push(`已拒绝同会话错误区域：${wrongZone.join('、')}`)
  if (conflictZones.size > 0) parts.push(`已隔离同区域冲突记录：${[...conflictZones].join('、')}`)
  const anomaly = parts.length > 0
  return {
    legal,
    anomaly,
    note: anomaly
      ? `${parts.join('；')}。存在数据身份异常，同窗汇总 KPI 已置空；合法区域仍可单独查看`
      : null,
  }
}

/** 已知合法区域但结果不可用（如服务端显式拒绝：序列冲突/服务错误） */
export interface UnavailableZone {
  zoneId: string
  reason: string
}

/** 合法无数据区域（200/no_data 联合结果）：合法业务空结果，非故障、非身份异常 */
export interface NoDataZone {
  zoneId: string
  scopeId?: string
}

export function buildOverview(
  sessionId: string,
  snapshots: ZoneWindowSnapshot[],
  legalZones?: string[],
  requestZones?: string[],
  unavailableZones: UnavailableZone[] = [],
  noDataZones: NoDataZone[] = [],
): OverviewModel {
  // 数据身份校验：fail-closed，异常时汇总置空，防止污染（含互换/输入顺序交换反例）
  const verdict = verifyIdentity(sessionId, snapshots, legalZones, requestZones)
  snapshots = verdict.legal
  // 结果不可用区域：以 fault 卡展示实际原因（如 latest 序列冲突显式 500），
  // 且阻断同窗汇总（该区域的当前真实状态未知，禁止用其余区域冒充完整口径）
  const unavailableCards = unavailableZones.map((u) =>
    buildZoneCard({
      sessionId, zoneId: u.zoneId, windowId: '—',
      status: 'fault', statusReason: u.reason,
      windowStart: '—', windowEnd: '—', generatedAt: '—', lastObservedAt: null,
      counts: { headcount: null, areaM2: null, framesValid: null, framesTotal: null },
      peakDensity: null, frameCoverage: null,
      domains: [], applicableDims: [], validDims: [], scoredDims: [], criticalDims: [],
      humanReview: null, csi: null, level: null, formalScoringPermitted: false,
    }),
  )
  // no_data 合法空结果：独立第四态展示（不进入错误清单、不构成身份异常、不阻断同步）；
  // 全部指标留空 + 明确原因说明，不伪造任何数值
  const noDataCards = noDataZones.map((n) =>
    buildZoneCard({
      sessionId, zoneId: n.zoneId, windowId: '—',
      status: 'no_data',
      statusReason: `当前配置身份${n.scopeId ? `（${n.scopeId}）` : ''}下无结果窗口（合法空结果，非故障）`,
      windowStart: '—', windowEnd: '—', generatedAt: '—', lastObservedAt: null,
      counts: { headcount: null, areaM2: null, framesValid: null, framesTotal: null },
      peakDensity: null, frameCoverage: null,
      domains: [], applicableDims: [], validDims: [], scoredDims: [], criticalDims: [],
      humanReview: null, csi: null, level: null, formalScoringPermitted: false,
    }),
  )
  const zoneCards = [...snapshots.map(buildZoneCard), ...unavailableCards, ...noDataCards]
  const observed = snapshots.filter((s) => s.counts.headcount !== null)
  const uncovered = [
    ...snapshots.filter((s) => s.counts.headcount === null).map((s) => s.zoneId),
    ...unavailableZones.map((u) => u.zoneId),
    ...noDataZones.map((n) => n.zoneId),
  ]
  // 保守聚合合同：存在身份异常或区域结果不可用时强制置空
  const synced =
    unavailableZones.length === 0 && !verdict.anomaly && sameSyncWindow(sessionId, snapshots)
  const windowId = synced ? snapshots[0].windowId : null

  // 同窗汇总 KPI：仅在同步窗口且身份核验通过时计算；异常/混窗一律置空
  const observedHeadcount =
    synced && observed.length > 0
      ? observed.reduce((acc, s) => acc + (s.counts.headcount ?? 0), 0)
      : null

  const densities = synced
    ? snapshots.map((s) => s.peakDensity).filter((v): v is number => v !== null)
    : []
  const maxPeakDensity = densities.length > 0 ? Math.max(...densities) : null
  const validZones = densities.length

  const coverages = synced
    ? snapshots.map((s) => s.frameCoverage).filter((v): v is number => v !== null)
    : []
  const avgFrameCoverage = coverages.length > 0
    ? coverages.reduce((a, b) => a + b, 0) / coverages.length
    : null
  const coverageZones = coverages.length

  const unavailableNote =
    unavailableZones.length > 0
      ? `区域结果不可用（服务显式拒绝）：${unavailableZones.map((u) => `${u.zoneId}（${u.reason}）`).join('、')}。同窗汇总 KPI 已置空`
      : null
  const base = `会话 ${sessionId}${windowId ? ` · 窗口 ${windowId}（${snapshots[0].windowStart.slice(11, 19)}–${snapshots[0].windowEnd.slice(11, 19)}）` : ' · 各区域窗口不同步'}`
  const total = snapshots.length + unavailableZones.length + noDataZones.length
  return {
    sessionId,
    windowId,
    zoneCards,
    observedZones: observed.length,
    uncoveredZones: uncovered,
    kpi: {
      observedHeadcount: {
        value: observedHeadcount,
        caliber: `${base} · 已观测 ${observed.length}/${total} 区域求和（仅同步窗口且身份核验通过）· 区域未去重，非独立人员总数`,
      },
      maxPeakDensity: {
        value: maxPeakDensity,
        caliber: `${base} · ${validZones}/${total} 区域有可靠密度值，取最大值（非平均，仅同步窗口且身份核验通过）`,
      },
      csi: {
        value: null,
        caliber: '正式 CSI 未启用（M5/M6/M7 HOLD），本原型不提供模拟值',
      },
      avgFrameCoverage: {
        value: avgFrameCoverage,
        caliber: `${base} · ${coverageZones}/${total} 区域有覆盖统计，算术平均（仅同步窗口且身份核验通过）`,
      },
    },
    syncNote: synced
      ? '本窗口各区域时间同步，已观测区域人数求和有效；禁止跨不同步窗口加总。'
      : '各区域窗口不同步，禁止跨窗口加总；请逐区域查看。',
    overlapNote:
      observed.length > 1
        ? '各区域人数独立统计，未做跨区域去重核验；人数之和仅表示区域人次合计，非独立人员总数。'
        : null,
    identityNote: [verdict.note, unavailableNote].filter(Boolean).join('；') || null,
    identityAnomaly: verdict.anomaly || unavailableZones.length > 0,
  }
}

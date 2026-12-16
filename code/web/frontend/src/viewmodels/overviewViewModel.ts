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
  /** 数据身份校验：被剔除的错误会话/重复区域说明（null = 全部合法） */
  identityNote: string | null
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

export function buildOverview(sessionId: string, snapshots: ZoneWindowSnapshot[]): OverviewModel {
  // 数据身份校验：剔除请求会话不符与区域重复的数据，防止污染卡片与汇总 KPI
  // （真实接口接入前严格校验返回数据身份；被剔除项在 identityNote 可见）
  const seen = new Set<string>()
  const dropped: string[] = []
  snapshots = snapshots.filter((s) => {
    if (s.sessionId !== sessionId || seen.has(s.zoneId)) {
      dropped.push(`${s.sessionId}/${s.zoneId}`)
      return false
    }
    seen.add(s.zoneId)
    return true
  })
  const zoneCards = snapshots.map(buildZoneCard)
  const observed = snapshots.filter((s) => s.counts.headcount !== null)
  const uncovered = snapshots.filter((s) => s.counts.headcount === null).map((s) => s.zoneId)
  const synced = sameSyncWindow(sessionId, snapshots)
  const windowId = synced ? snapshots[0].windowId : null

  // 同窗汇总 KPI：仅在同步窗口下计算；混窗 / 错误会话 / 重复区域一律置空，避免误导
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

  const base = `会话 ${sessionId}${windowId ? ` · 窗口 ${windowId}（${snapshots[0].windowStart.slice(11, 19)}–${snapshots[0].windowEnd.slice(11, 19)}）` : ' · 各区域窗口不同步'}`
  const total = snapshots.length
  return {
    sessionId,
    windowId,
    zoneCards,
    observedZones: observed.length,
    uncoveredZones: uncovered,
    kpi: {
      observedHeadcount: {
        value: observedHeadcount,
        caliber: `${base} · 已观测 ${observed.length}/${total} 区域求和（仅同步窗口）· 区域未去重，非独立人员总数`,
      },
      maxPeakDensity: {
        value: maxPeakDensity,
        caliber: `${base} · ${validZones}/${total} 区域有可靠密度值，取最大值（非平均，仅同步窗口）`,
      },
      csi: {
        value: null,
        caliber: '正式 CSI 未启用（M5/M6/M7 HOLD），本原型不提供模拟值',
      },
      avgFrameCoverage: {
        value: avgFrameCoverage,
        caliber: `${base} · ${coverageZones}/${total} 区域有覆盖统计，算术平均（仅同步窗口）`,
      },
    },
    syncNote: synced
      ? '本窗口各区域时间同步，已观测区域人数求和有效；禁止跨不同步窗口加总。'
      : '各区域窗口不同步，禁止跨窗口加总；请逐区域查看。',
    overlapNote:
      observed.length > 1
        ? '各区域人数独立统计，未做跨区域去重核验；人数之和仅表示区域人次合计，非独立人员总数。'
        : null,
    identityNote:
      dropped.length > 0
        ? `已剔除身份不符或重复的区域数据：${dropped.join('、')}（真实接口接入前严格校验返回数据身份）`
        : null,
  }
}

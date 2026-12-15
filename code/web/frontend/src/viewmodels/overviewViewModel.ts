/**
 * 监测总览 ViewModel。
 *
 * KPI 口径纪律（handoff v3.2）：
 * - 首页 KPI 必须明确所属会话/窗口与统计口径；
 * - 禁止跨不同步区域直接加总，禁止以平均代峰值；
 * - 本 fixture 中各区域窗口同属一会话、窗口号一致（同步窗口），人数才可求和；
 * - 峰值密度取各区域窗口峰值的最大值，不是平均。
 * - CSI 恒显示占位符（正式指标未启用），有效帧覆盖为各区域覆盖率的均值并注明口径。
 */
import type { ZoneWindowSnapshot } from '../types/domain'

export interface ZoneCardModel {
  zoneId: string
  status: ZoneWindowSnapshot['status']
  statusLabel: string
  statusReason: string | null
  headcount: number | null
  frameCoverage: number | null
  humanReview: ZoneWindowSnapshot['humanReview']
  applicableCount: number
  keyDims: string[]
}

export interface OverviewModel {
  sessionId: string
  windowId: string | null
  zoneCards: ZoneCardModel[]
  kpi: {
    totalHeadcount: { value: number | null; caliber: string }
    peakDensity: { value: number | null; caliber: string }
    csi: { value: null; caliber: string }
    frameCoverage: { value: number | null; caliber: string }
  }
  syncNote: string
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
    humanReview: s.humanReview,
    applicableCount: s.applicableDims.length,
    keyDims: s.keyDims,
  }
}

export function buildOverview(sessionId: string, snapshots: ZoneWindowSnapshot[]): OverviewModel {
  const zoneCards = snapshots.map(buildZoneCard)
  const windowIds = [...new Set(snapshots.map((s) => s.windowId))]
  const sameWindow = windowIds.length === 1
  const windowId = sameWindow ? windowIds[0] : null

  const countable = sameWindow
    ? snapshots.filter((s) => s.counts.headcount !== null)
    : []
  const totalHeadcount =
    sameWindow && countable.length > 0
      ? countable.reduce((acc, s) => acc + (s.counts.headcount ?? 0), 0)
      : null

  const densities = snapshots.map((s) => s.peakDensity).filter((v): v is number => v !== null)
  const peakDensity = densities.length > 0 ? Math.max(...densities) : null

  const coverages = snapshots.map((s) => s.frameCoverage).filter((v): v is number => v !== null)
  const frameCoverage = coverages.length > 0
    ? coverages.reduce((a, b) => a + b, 0) / coverages.length
    : null

  const caliberBase = `会话 ${sessionId}${windowId ? ` · 窗口 ${windowId}` : ' · 多窗口'}`
  return {
    sessionId,
    windowId,
    zoneCards,
    kpi: {
      totalHeadcount: {
        value: totalHeadcount,
        caliber: sameWindow
          ? `${caliberBase} · 各区域同时刻窗口人数求和（仅同步窗口）`
          : `${caliberBase} · 各区域窗口不同步，禁止加总，请逐区域查看`,
      },
      peakDensity: {
        value: peakDensity,
        caliber: `${caliberBase} · 取各区域窗口峰值的最大值（非平均）`,
      },
      csi: {
        value: null,
        caliber: '正式 CSI 未启用（M5/M6/M7 HOLD），本原型不提供模拟值',
      },
      frameCoverage: {
        value: frameCoverage,
        caliber: `${caliberBase} · 各区域有效帧覆盖率的算术平均`,
      },
    },
    syncNote: sameWindow
      ? '本窗口各区域时间同步，人数求和有效；禁止跨不同步窗口加总。'
      : '各区域窗口不同步，禁止跨窗口加总人数；上图仅逐区域展示。',
  }
}

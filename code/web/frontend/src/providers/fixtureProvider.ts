/**
 * Fixture provider：本地合成数据的唯一来源实现（synthetic/debug）。
 * 异步形状与未来的 HTTP provider 一致，切换时不改 ViewModel。
 */
import { devices, historyOf, qualityOf, sessions, snapshots } from '../fixtures/demoFixtures'
import type { DataProvider } from './types'

function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v)) as T
}

export const fixtureProvider: DataProvider = {
  kind: 'fixture',
  async listSessions() {
    return clone(sessions)
  },
  async listZones(sessionId: string) {
    return [...new Set(snapshots.filter((s) => s.sessionId === sessionId).map((s) => s.zoneId))]
  },
  async latestSnapshot(sessionId: string, zoneId: string) {
    const found = snapshots.find((s) => s.sessionId === sessionId && s.zoneId === zoneId)
    if (!found) throw new Error(`no fixture snapshot for ${sessionId}/${zoneId}`)
    return clone(found)
  },
  async listWindows(sessionId: string, zoneId: string) {
    return clone(historyOf(sessionId, zoneId))
  },
  async snapshotByWindow(sessionId: string, zoneId: string, windowId: string) {
    const latest = snapshots.find((s) => s.sessionId === sessionId && s.zoneId === zoneId)
    if (!latest) throw new Error(`no fixture snapshot for ${sessionId}/${zoneId}`)
    if (latest.windowId === windowId) return clone(latest)
    // 历史窗口：仅有基础观测信息；域明细不回放，避免伪造历史候选指标
    const point = historyOf(sessionId, zoneId).find((p) => p.windowId === windowId)
    if (!point) throw new Error(`no fixture window ${sessionId}/${zoneId}/${windowId}`)
    return {
      ...clone(latest),
      windowId: point.windowId,
      windowStart: point.generatedAt.slice(0, 19) + '+08:00',
      windowEnd: point.generatedAt.slice(0, 19) + '+08:00',
      generatedAt: point.generatedAt,
      status: point.status,
      statusReason: point.status === 'ok' ? null : `历史窗口状态：${point.status}（回放）`,
      lastObservedAt: null,
      counts: {
        headcount: point.headcount,
        areaM2: latest.counts.areaM2,
        framesValid: null,
        framesTotal: null,
      },
      peakDensity: point.peakDensity,
      frameCoverage: null,
      domains: [],
      applicableDims: [], validDims: [], scoredDims: [], criticalDims: [],
      humanReview: null,
    }
  },
  async history(sessionId: string, zoneId: string) {
    return clone(historyOf(sessionId, zoneId))
  },
  async qualityReport(sessionId: string) {
    return clone(qualityOf(sessionId))
  },
  async devices() {
    return clone(devices)
  },
}

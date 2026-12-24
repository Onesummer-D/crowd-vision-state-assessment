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
    return { kind: 'ok' as const, snapshot: clone(found) }
  },
  async listWindows(sessionId: string, zoneId: string) {
    return clone(historyOf(sessionId, zoneId))
  },
  async snapshotByWindow(sessionId: string, zoneId: string, windowId: string) {
    const latest = snapshots.find((s) => s.sessionId === sessionId && s.zoneId === zoneId)
    if (!latest) throw new Error(`no fixture snapshot for ${sessionId}/${zoneId}`)
    if (latest.windowId === windowId) return { kind: 'ok' as const, snapshot: clone(latest) }
    // 历史窗口：仅保留窗口级基础观测（人数/峰值密度，来自历史序列记录）；
    // 面积/帧统计/域明细不回放、不回填最新窗口属性，缺失原因明确标注。
    const point = historyOf(sessionId, zoneId).find((p) => p.windowId === windowId)
    if (!point) throw new Error(`no fixture window ${sessionId}/${zoneId}/${windowId}`)
    return {
      kind: 'ok' as const,
      snapshot: {
        ...clone(latest),
        windowId: point.windowId,
        windowStart: point.windowStart,
        windowEnd: point.windowEnd,
        generatedAt: point.generatedAt,
        status: point.status,
        historicalReplay: true, // 历史回放：域明细与评分资格不回放（含 fault/no_data）
        statusReason:
          point.status === 'ok'
            ? '历史回放：仅保留窗口级基础观测（人数/峰值密度）；面积、帧统计、域明细与评分资格不回放'
            : `历史窗口状态：${point.status}（回放）`,
        lastObservedAt: null,
        counts: {
          headcount: point.headcount,
          areaM2: null, // 不回填最新窗口面积
          framesValid: null,
          framesTotal: null,
        },
        peakDensity: point.peakDensity,
        frameCoverage: null,
        // A/Critical 为区域静态配置予以保留并标注；V/V_score 为窗口级评分资格，
        // 历史窗口不回放，禁止继承最新窗口结果（历史资格泄漏修复）
        validDims: [],
        scoredDims: [],
        domains: [], // 历史域明细不可用：不回放，不冒充已完成评估的空集合
        humanReview: null,
      },
    }
  },
  async history(sessionId: string, zoneId: string) {
    return clone(historyOf(sessionId, zoneId))
  },
  async qualityReport(sessionId: string, _zoneId?: string) {
    return clone(qualityOf(sessionId))
  },
  async devices() {
    return clone(devices)
  },
  // fixture 为单一合成配置身份：列表恒为单一伪 scope，选择仅校验归属
  async listScopes(sessionId: string) {
    if (!sessions.some((s) => s.sessionId === sessionId)) {
      throw new Error(`未知会话：${sessionId}`)
    }
    return ['fixture-synthetic-debug']
  },
  async selectScope(sessionId: string, scopeId: string) {
    const scopes = await this.listScopes(sessionId)
    if (!scopes.includes(scopeId)) {
      throw new Error(`配置身份 ${scopeId} 不属于会话 ${sessionId}`)
    }
  },
}

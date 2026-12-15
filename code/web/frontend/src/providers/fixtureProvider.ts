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
    if (!found) {
      throw new Error(`no fixture snapshot for ${sessionId}/${zoneId}`)
    }
    return clone(found)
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

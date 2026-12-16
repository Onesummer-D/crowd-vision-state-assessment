/**
 * 全局上下文状态（W1 · P0.3 整改版）。
 *
 * - 切换会话/区域时清空旧数据再加载，禁止残留。
 * - 请求代次守卫：防止迟到响应覆盖当前选择（验收反例：延迟旧请求返回）。
 * - 全局只有一个数据提供者（fixture provider）；W2 替换为 HTTP 实现时
 *   本文件是唯一改动点。
 */
import { reactive, readonly } from 'vue'
import { fixtureProvider } from '../providers/fixtureProvider'
import type { DataProvider } from '../providers/types'
import type { DemoContext, SessionMeta } from '../types/domain'

interface AppState {
  providerKind: 'fixture' | 'http'
  sessions: SessionMeta[]
  currentSessionId: string | null
  currentZoneId: string | null
  loading: boolean
  error: string | null
  demo: DemoContext
}

const provider: DataProvider = fixtureProvider

const state = reactive<AppState>({
  providerKind: provider.kind,
  sessions: [],
  currentSessionId: null,
  currentZoneId: null,
  loading: false,
  error: null,
  demo: {
    origin: 'synthetic',
    runMode: 'replay',
    purpose: 'debug',
    formalScoringPermitted: false,
    serviceStatus: 'local_fixture',
    serviceStatusLabel: '本地合成数据（fixture provider，无后端服务）',
  },
})

async function init(): Promise<void> {
  state.loading = true
  state.error = null
  try {
    state.sessions = await provider.listSessions()
    state.currentSessionId = state.sessions[0]?.sessionId ?? null
  } catch (e) {
    state.error = e instanceof Error ? e.message : String(e)
  } finally {
    state.loading = false
  }
}

/** 选择会话：清空区域选择，避免跨会话残留 */
async function selectSession(sessionId: string): Promise<void> {
  if (state.currentSessionId === sessionId) return
  state.currentSessionId = sessionId
  state.currentZoneId = null
}

function selectZone(zoneId: string | null): void {
  state.currentZoneId = zoneId
}

/**
 * 请求代次守卫：返回当前代次；异步结果落地前用 isStale(gen) 判定是否丢弃。
 * 反例：S1 慢请求未回时切到 S2，S1 的迟到响应不得覆盖 S2 数据。
 *
 * 每个独立数据流（页面/侦听器）必须持有自己的守卫实例，
 * 禁止跨流共享代次（否则并发侦听相互误杀）。
 */
export interface RequestGuard {
  begin(): number
  isStale(gen: number): boolean
}

export function createRequestGuard(): RequestGuard {
  let gen = 0
  return {
    begin() {
      gen += 1
      return gen
    },
    isStale(g: number) {
      return g !== gen
    },
  }
}

/**
 * 时间新鲜度（离线演示语义）：
 * 区分结果生成时间、末次观测时间与服务连接状态，不伪造实时性。
 */
function freshnessOf(generatedAt: string, now: Date = new Date()): 'current' | 'stale' | 'historical' {
  const gen = new Date(generatedAt).getTime()
  if (Number.isNaN(gen)) return 'historical'
  if (state.demo.runMode === 'replay') return 'historical'
  return (now.getTime() - gen) / 1000 > 300 ? 'stale' : 'current'
}

export const appStore = {
  state: readonly(state),
  provider,
  init,
  selectSession,
  selectZone,
  createRequestGuard,
  freshnessOf,
}

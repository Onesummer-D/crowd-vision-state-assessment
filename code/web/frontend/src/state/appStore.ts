/**
 * 全局上下文状态（W2 · HTTP/fixture 双模式）。
 *
 * - 切换会话/区域时清空旧数据再加载，禁止残留。
 * - 请求代次守卫：防止迟到响应覆盖当前选择（验收反例：延迟旧请求返回）。
 * - provider 由工厂按 ?mode= / localStorage 选择（默认 http）；
 *   HTTP 失败不回退 fixture，页面必须可见报错。
 */
import { reactive, readonly } from 'vue'
import { createProvider, resolveMode } from '../providers'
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

const mode = resolveMode()
const provider: DataProvider = createProvider(mode)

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
    purpose: mode === 'fixture' ? 'debug' : 'candidate',
    formalScoringPermitted: false,
    serviceStatus: mode === 'fixture' ? 'local_fixture' : 'disconnected',
    serviceStatusLabel: mode === 'fixture'
      ? '本地合成数据（fixture provider，无后端服务）'
      : '本地只读服务（未连接，synthetic/debug）',
  },
})

async function init(): Promise<void> {
  state.loading = true
  state.error = null
  try {
    state.sessions = await provider.listSessions()
    state.currentSessionId = state.sessions[0]?.sessionId ?? null
    if (provider.kind === 'http') {
      state.demo.serviceStatus = 'connected'
      state.demo.serviceStatusLabel = '本地只读服务已连接（v0.3，synthetic/debug）'
    }
  } catch (e) {
    state.error = e instanceof Error ? e.message : String(e)
    if (provider.kind === 'http') {
      state.demo.serviceStatus = 'disconnected'
      state.demo.serviceStatusLabel = '本地服务未连接（synthetic/debug；启动服务或改用 ?mode=fixture）'
    }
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

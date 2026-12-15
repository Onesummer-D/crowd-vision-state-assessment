/**
 * 全局上下文状态（W1）：数据提供者、会话/区域选择、加载与错误态。
 *
 * 纪律：
 * - 切换会话/区域时必须清空旧数据再加载，禁止残留（验收 8 条）。
 * - 全局只有一个数据提供者（fixture provider）；W2 替换为 HTTP 实现时
 *   本文件是唯一改动点。
 */
import { reactive, readonly } from 'vue'
import { fixtureProvider } from '../providers/fixtureProvider'
import type { DataProvider } from '../providers/types'
import type { DemoContext, Freshness, SessionMeta } from '../types/domain'

interface AppState {
  providerKind: 'fixture' | 'http'
  sessions: SessionMeta[]
  currentSessionId: string | null
  /** 当前选择的区域（总览为 null，表示看全部区域卡） */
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
 * 新鲜度判定（离线演示语义）：
 * 区分结果生成时间、末次观测时间与服务连接状态，不伪造实时性。
 */
function freshnessOf(generatedAt: string, now: Date = new Date()): Freshness {
  const gen = new Date(generatedAt).getTime()
  if (Number.isNaN(gen)) return 'historical'
  const ageSec = (now.getTime() - gen) / 1000
  if (state.demo.runMode === 'replay') {
    // 回放模式：数据天然是历史，不套实时过期标准
    return 'historical'
  }
  if (ageSec > 300) return 'stale'
  return 'current'
}

export const appStore = {
  state: readonly(state),
  provider,
  init,
  selectSession,
  selectZone,
  freshnessOf,
}

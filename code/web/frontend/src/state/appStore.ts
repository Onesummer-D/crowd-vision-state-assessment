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
  /** 当前配置身份（scope）；null = 尚未解析 */
  currentScopeId: string | null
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
  currentScopeId: null,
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
    if (state.currentSessionId) await resolveScope(state.currentSessionId)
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

/** 选择会话：清空区域选择，避免跨会话残留；同时使在途/排队的 scope 选择作废 */
async function selectSession(sessionId: string): Promise<void> {
  if (state.currentSessionId === sessionId) return
  state.currentSessionId = sessionId
  state.currentZoneId = null
  state.currentScopeId = null
  scopeSelectSeq += 1
  epoch += 1
  await resolveScope(sessionId)
}

/** 解析并固定会话的默认配置身份（失败保留 null，页面照常展示错误）。
 *  代次守卫：解析发起时记录 epoch，落地（成功或失败）时仅当代次未推进且
 *  会话仍是当前会话才允许写入——往返切换期间迟到的解析成功不得倒写旧身份、
 *  失败也不得把已解析身份清空。 */
async function resolveScope(sessionId: string): Promise<void> {
  const gen = epoch
  try {
    const scopes = await provider.listScopes(sessionId)
    if (state.currentSessionId !== sessionId || gen !== epoch) return
    state.currentScopeId = provider.currentScope?.(sessionId) ?? scopes[0] ?? null
  } catch {
    if (state.currentSessionId === sessionId && gen === epoch) {
      state.currentScopeId = null
    }
  }
}

/** 配置身份选择序号：迟到/排队的选择不得覆盖更新的选择 */
let scopeSelectSeq = 0
/** 切换串行链：并发切换按发起序排队，串行执行“重断言→失效→唯一提交”，
 *  杜绝多段异步写入交错与补偿写层次（验证失败不产生任何副作用） */
let scopeSwitchChain: Promise<void> = Promise.resolve()

/** 显式切换配置身份：请求代次随之失效，由各页面的守卫自行丢弃迟到响应。
 *  并发切换安全（串行守卫 + 调用即失效）：
 *  - epoch 在调用瞬间同步前移（P0.3 已验收合同：切换发起即在途请求失效，
 *    不存在等待 provider 的落地窗口）；
 *  - provider 写入经串行链按发起序排队，每次提交前重断言自己仍是当前选择
 *    （序号 + 会话一致），迟到切换在锁内直接作废，杜绝多段异步写入交错
 *    与补偿写层次，不可能把 provider 或全局状态写回旧 scope。 */
async function selectScope(scopeId: string): Promise<void> {
  const sid = state.currentSessionId
  if (!sid) throw new Error('尚未选择会话，无法切换配置身份')
  const seq = ++scopeSelectSeq
  epoch += 1
  const run = scopeSwitchChain.then(() => selectScopeSerial(sid, scopeId, seq))
  // 链本身绝不因单次失败断裂：后续切换仍按序执行
  scopeSwitchChain = run.then(() => undefined, () => undefined)
  return run
}

async function selectScopeSerial(
  sid: string, scopeId: string, seq: number,
): Promise<void> {
  // 锁内重断言：排队期间已有更新选择或会话已切换 → 本切换作废（无副作用）
  if (seq !== scopeSelectSeq || state.currentSessionId !== sid) return
  // 无副作用验证：记录提交前身份，供作废判定后单次恢复（唯一恢复路径，
  // 非分层补偿）
  const before = provider.currentScope?.(sid) ?? null
  // 唯一提交（provider.selectScope 内部含成员资格校验）
  await provider.selectScope(sid, scopeId)
  // 提交后重断言：await 期间会话/选择再变化时，本次写入已作废——
  // provider 侧身份必须单次恢复为提交前身份（后续排队切换将再覆盖），
  // 否则迟到写入会污染该会话的持久选择；状态侧不倒写
  if (seq !== scopeSelectSeq || state.currentSessionId !== sid) {
    if (before !== null) {
      try {
        await provider.selectScope(sid, before)
      } catch {
        /* 恢复失败不掩盖原始结果：保留 provider 现状 */
      }
    }
    return
  }
  // 提交时再次失效：切换窗口内启动的半旧请求（新代次但 provider 仍是旧
  // scope）在提交完成后一并作废，不得携带旧身份落地
  epoch += 1
  if (state.currentScopeId === scopeId) return
  state.currentScopeId = scopeId
  state.currentZoneId = null
}

/** 选择区域：及时失效旧代次，防止区域页迟到响应跨区域残留 */
function selectZone(zoneId: string | null): void {
  if (state.currentZoneId === zoneId) return
  state.currentZoneId = zoneId
  epoch += 1
}

/**
 * 请求代次守卫：返回当前代次；异步结果落地前用 isStale(gen) 判定是否丢弃。
 * 反例：S1 慢请求未回时切到 S2，S1 的迟到响应不得覆盖 S2 数据。
 *
 * 每个独立数据流（页面/侦听器）必须持有自己的守卫实例，
 * 禁止跨流共享代次（否则并发侦听相互误杀）。
 * 会话/配置身份切换会推进全局 epoch，使所有在途请求失效。
 */
export interface RequestGuard {
  begin(): number
  isStale(gen: number): boolean
}

/** 全局失效 epoch：选择会话/区域/配置身份时推进 */
let epoch = 0

export function createRequestGuard(): RequestGuard {
  let gen = 0
  let genEpoch = 0
  return {
    begin() {
      gen += 1
      genEpoch = epoch
      return gen
    },
    isStale(g: number) {
      // 代次不符，或该代次启动后全局 epoch 已推进（会话/区域/配置身份切换）
      return g !== gen || genEpoch !== epoch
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
  selectScope,
  createRequestGuard,
  freshnessOf,
}

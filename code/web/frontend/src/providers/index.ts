/**
 * Provider 工厂（W2）：按运行环境选择数据来源。
 *
 * - 默认 http：连接本地只读服务（同源，W2 交付主路径）；
 * - `?mode=fixture` 或 localStorage `provider-mode=fixture`：W1 独立演示模式，
 *   无后端服务也可运行；HTTP 失败绝不静默回退 fixture（任务书合同）。
 */
import { fixtureProvider } from './fixtureProvider'
import { HttpProvider } from './httpProvider'
import type { DataProvider } from './types'

export type ProviderMode = 'fixture' | 'http'

export function resolveMode(): ProviderMode {
  try {
    const q = new URLSearchParams(window.location.search).get('mode')
    if (q === 'fixture' || q === 'http') return q
    const stored = window.localStorage.getItem('provider-mode')
    if (stored === 'fixture' || stored === 'http') return stored
  } catch {
    /* SSR/受限环境：按默认 */
  }
  return 'http'
}

export function createProvider(mode: ProviderMode = resolveMode()): DataProvider {
  return mode === 'fixture' ? fixtureProvider : new HttpProvider()
}

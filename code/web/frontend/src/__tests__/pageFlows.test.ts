/**
 * 页面级流程反例测试（限定收尾 C）：真实路由 + 真实组件 + 可控延迟/失败 provider。
 * 覆盖复审清单：下钻后切换区域/会话、历史窗口快速切换、延迟旧请求覆盖、
 * 请求失败无残留、no_data 区域下钻与质量问题定位、非法 query 回退。
 */
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from '../App.vue'
import { fixtureProvider } from '../providers/fixtureProvider'
import type { DataProvider } from '../providers/types'
import { appStore } from '../state/appStore'
import type { ZoneWindowSnapshot } from '../types/domain'

const routes = [
  { path: '/', name: 'overview', component: () => import('../pages/OverviewPage.vue') },
  { path: '/zone', name: 'zone', component: () => import('../pages/ZonePage.vue') },
  { path: '/history', name: 'history', component: () => import('../pages/HistoryPage.vue') },
  { path: '/quality', name: 'quality', component: () => import('../pages/QualityPage.vue') },
  { path: '/device', name: 'device', component: () => import('../pages/DevicePage.vue') },
  { path: '/about', name: 'about', component: () => import('../pages/AboutPage.vue') },
]

function makeRouter(initial: string) {
  const router = createRouter({ history: createMemoryHistory(), routes })
  return router.push(initial).then(() => router)
}

async function mountAt(url: string) {
  const router = await makeRouter(url)
  const wrapper = mount(App, {
    global: {
      plugins: [router],
      stubs: { TrendChart: true }, // jsdom 无 canvas，图表渲染不在本测试范围
    },
  })
  await flushPromises()
  return { wrapper, router }
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

function swapProvider(p: DataProvider) {
  ;(appStore as unknown as { provider: DataProvider }).provider = p
}

/** 包装 provider：snapshotByWindow 注入可控延迟（其余方法直通 fixture） */
function delayedSnapshotProvider(ms: number): DataProvider {
  return {
    ...fixtureProvider,
    async snapshotByWindow(sessionId: string, zoneId: string, windowId: string): Promise<ZoneWindowSnapshot> {
      await sleep(ms)
      return fixtureProvider.snapshotByWindow(sessionId, zoneId, windowId)
    },
  }
}

const originalProvider = appStore.provider

beforeEach(async () => {
  swapProvider(originalProvider)
  await appStore.init()
  appStore.selectZone('A')
})

afterEach(() => {
  swapProvider(originalProvider)
})

describe('区域详情：下钻后的连续操作（旧 query 不得强制恢复旧选择）', { timeout: 20000 }, () => {
  it('下钻 S1/D 后选择区域 A，停留在 A（不被 ?zone=D 拉回）', async () => {
    const { wrapper } = await mountAt('/zone?session=S1&zone=D')
    expect(wrapper.text()).toContain('三元组：S1 / D / W038')
    await wrapper.find('#zone-select').setValue('A')
    await flushPromises()
    expect(wrapper.text()).toContain('三元组：S1 / A / W038')
    expect(wrapper.text()).not.toContain('三元组：S1 / D /')
  })

  it('下钻 S1/D 后切换会话 S2，内容切换到 S2（不被旧路由拉回 S1）', async () => {
    const { wrapper } = await mountAt('/zone?session=S1&zone=D')
    expect(wrapper.text()).toContain('三元组：S1 / D / W038')
    await appStore.selectSession('S2')
    await flushPromises()
    // S2 无 D 区域：回退到 S2 首区域 A；三元组会话必须为 S2
    expect(wrapper.text()).toContain('三元组：S2 / A / W012')
    expect(wrapper.text()).not.toContain('三元组：S1 /')
  })

  it('非法 session/zone query 安全回退（不崩溃、不残留）', async () => {
    const { wrapper } = await mountAt('/zone?session=XX&zone=99&window=W999')
    await flushPromises()
    // 非法会话被忽略（保持当前会话 S1）；非法区域回退首区域；非法窗口回退最新窗口
    expect(wrapper.text()).toContain('三元组：S1 / A / W038')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })
})

describe('区域详情：异步竞争反例', { timeout: 20000 }, () => {
  it('可控延迟旧窗口请求不得覆盖当前窗口结果', async () => {
    swapProvider(delayedSnapshotProvider(60))
    const { wrapper } = await mountAt('/zone?session=S1&zone=A')
    await sleep(80) // 等待初始慢加载完成
    await flushPromises()
    expect(wrapper.text()).toContain('三元组：S1 / A / W038')
    // 快速连续切换：W034（慢）→ W038（快），最终必须停在 W038
    await wrapper.find('#window-select').setValue('W034')
    await wrapper.find('#window-select').setValue('W038')
    await sleep(120)
    await flushPromises()
    expect(wrapper.text()).toContain('三元组：S1 / A / W038')
    expect(wrapper.text()).not.toContain('三元组：S1 / A / W034')
  })

  it('请求失败：可见错误状态且无残留旧数据', async () => {
    swapProvider({
      ...fixtureProvider,
      async listZones() {
        throw new Error('network down（合成故障注入）')
      },
    })
    const { wrapper } = await mountAt('/zone?session=S1&zone=A')
    await flushPromises()
    const alert = wrapper.find('[role="alert"]')
    expect(alert.exists()).toBe(true)
    expect(alert.text()).toContain('network down')
    expect(wrapper.text()).not.toContain('三元组：S1 / A /')
  })
})

describe('历史回溯：窗口快速切换与 no_data 下钻', { timeout: 20000 }, () => {
  it('历史窗口快速切换后详情与最终选择一致', async () => {
    const { wrapper } = await mountAt('/history')
    await flushPromises()
    expect(wrapper.text()).toContain('窗口详情：S1 / A / W038')
    await wrapper.find('#hist-window-select').setValue('W034')
    await wrapper.find('#hist-window-select').setValue('W031')
    await flushPromises()
    expect(wrapper.text()).toContain('窗口详情：S1 / A / W031')
    // 历史回放不回放域明细、不回填面积
    expect(wrapper.text()).toContain('历史回放 · 域明细不回放')
  })

  it('no_data 区域 C 可下钻并展示 no_data 窗口（质量页可定位）', async () => {
    const { wrapper } = await mountAt('/zone?session=S1&zone=C')
    await flushPromises()
    expect(wrapper.text()).toContain('三元组：S1 / C / W038')
    expect(wrapper.text()).toContain('no_window_data')

    const quality = await mountAt('/quality')
    for (const btn of quality.wrapper.findAll('button.btn')) await btn.trigger('click') // 展开全部问题行
    await flushPromises()
    const link = quality.wrapper.find('a[href*="/zone?session=S1&zone=C"]')
    expect(link.exists()).toBe(true)
  })
})

<script setup lang="ts">
/**
 * 应用骨架：顶栏（系统名 + 全局会话切换 + 配置身份切换 + 上下文）+ 左侧导航 + 原型横幅。
 * - 会话切换入口全局可用（P0.3）；
 * - 配置身份（scope）在多身份可用时展示下拉，切换后全局限迟到请求失效；
 * - 导航选中态使用 router-link-active；
 * - 每页重复的说明收敛到横幅与来源行。
 */
import { onMounted, ref, watch } from 'vue'
import SourceTag from './SourceTag.vue'
import { appStore } from '../state/appStore'

const state = appStore.state
const scopes = ref<string[]>([])
const scopeError = ref<string | null>(null)
const navItems = [
  { to: '/', label: '监测总览' },
  { to: '/zone', label: '区域详情' },
  { to: '/history', label: '历史回溯' },
  { to: '/quality', label: '质量诊断' },
  { to: '/device', label: '设备信息' },
  { to: '/about', label: '关于' },
]

async function refreshScopes(sessionId: string | null) {
  scopeError.value = null
  scopes.value = []
  if (!sessionId) return
  try {
    scopes.value = await appStore.provider.listScopes(sessionId)
  } catch (e) {
    scopeError.value = e instanceof Error ? e.message : String(e)
  }
}

watch(() => state.currentSessionId, refreshScopes, { immediate: true })

onMounted(() => {
  void appStore.init()
})
</script>

<template>
  <div class="shell">
    <nav class="sidenav" aria-label="主导航">
      <div class="sidenav-brand">人群状态评估 · 本地工作台</div>
      <router-link v-for="item in navItems" :key="item.to" :to="item.to">{{
        item.label
      }}</router-link>
    </nav>
    <div class="shell-main">
      <header class="topbar">
        <span class="topbar-title">面向快速部署场景的人群视觉感知与状态评估系统</span>
        <div class="topbar-context">
          <label class="sr-only" for="global-session">会话</label>
          <select
            id="global-session"
            :value="state.currentSessionId ?? ''"
            @change="appStore.selectSession(($event.target as HTMLSelectElement).value)"
          >
            <option v-for="s in state.sessions" :key="s.sessionId" :value="s.sessionId">
              {{ s.sessionId }} · {{ s.label }}
            </option>
          </select>
          <template v-if="scopes.length > 1">
            <label class="sr-only" for="global-scope">配置身份</label>
            <select
              id="global-scope"
              :value="state.currentScopeId ?? ''"
              @change="appStore.selectScope(($event.target as HTMLSelectElement).value)"
            >
              <option v-for="sc in scopes" :key="sc" :value="sc">
                {{ sc }}
              </option>
            </select>
          </template>
          <span class="topbar-meta">
            <template v-if="state.loading">加载中…</template>
            <template v-else-if="state.error">上下文错误：{{ state.error }}</template>
            <template v-else-if="scopeError">配置身份错误：{{ scopeError }}</template>
            <template v-else>回放演示 · 无实时设备</template>
          </span>
        </div>
      </header>
      <main class="shell-content">
        <div class="prototype-banner" role="note">
          <strong>研究原型 · 正式 CSI 尚未启用</strong>
          <span>全部数据为本地合成（synthetic/debug）；CSI 与等级一律"—"，不提供模拟评分。</span>
        </div>
        <p class="source-line">
          <SourceTag />
        </p>
        <router-view />
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
/**
 * 应用骨架：顶栏（系统名 + 数据上下文）+ 左侧五入口导航 + 原型横幅。
 * 导航使用 router-link，键盘可达；移动端侧导航转为顶排横滚。
 */
import { onMounted } from 'vue'
import SourceTag from './SourceTag.vue'
import { appStore } from '../state/appStore'

const state = appStore.state
const navItems = [
  { to: '/', label: '监测总览' },
  { to: '/zone', label: '区域详情' },
  { to: '/history', label: '历史回溯' },
  { to: '/quality', label: '质量诊断' },
  { to: '/device', label: '设备信息' },
  { to: '/about', label: '关于' },
]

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
        <span class="topbar-meta">
          <template v-if="state.currentSessionId">当前会话：{{ state.currentSessionId }}</template>
          <template v-if="state.loading"> · 加载中…</template>
        </span>
      </header>
      <main class="shell-content">
        <div class="prototype-banner" role="note">
          <strong>当前为研究原型 · 正式 CSI 尚未启用</strong>
          <span>所有数据为本地合成演示（synthetic/debug）；CSI 与人群等级一律显示"—"，不提供模拟评分。</span>
        </div>
        <p style="margin: 0 0 16px">
          <SourceTag />
        </p>
        <router-view />
      </main>
    </div>
  </div>
</template>

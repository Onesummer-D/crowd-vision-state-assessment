<script setup lang="ts">
/**
 * 历史回溯页（P0）：指定会话 × 区域的历史窗口序列。
 * 时间轴用窗口起止时间直渲，不重采样；缺失留断点；历史数据标注"历史"。
 */
import { ref, watch } from 'vue'
import TrendChart from '../components/TrendChart.vue'
import { appStore } from '../state/appStore'
import { buildTrend } from '../viewmodels/detailViewModels'

const state = appStore.state
const zones = ref<string[]>([])
const trendModel = ref<ReturnType<typeof buildTrend> | null>(null)
const hasData = ref(true)

async function load() {
  trendModel.value = null // 先清空
  const sid = state.currentSessionId
  if (!sid) return
  zones.value = await appStore.provider.listZones(sid)
  const zid = state.currentZoneId ?? zones.value[0] ?? null
  if (!zid) {
    hasData.value = false
    return
  }
  const points = await appStore.provider.history(sid, zid)
  hasData.value = points.length > 0
  trendModel.value = points.length > 0 ? buildTrend(points) : null
}

watch(() => [state.currentSessionId, state.currentZoneId] as const, load, { immediate: true })
</script>

<template>
  <h1 class="page-title">历史回溯</h1>
  <p class="page-sub">
    历史数据回放 · 时间轴为窗口起止时间直渲 · 历史数据不套实时过期标准
  </p>

  <div class="toolbar">
    <label for="hist-zone-select">区域</label>
    <select
      id="hist-zone-select"
      :value="state.currentZoneId ?? ''"
      @change="appStore.selectZone(($event.target as HTMLSelectElement).value)"
    >
      <option v-for="z in zones" :key="z" :value="z">区域 {{ z }}</option>
    </select>
    <span class="note">会话：{{ state.currentSessionId ?? '—' }}</span>
  </div>

  <div v-if="!hasData" class="empty-state">
    该会话/区域暂无历史窗口（no_data 空态）
  </div>
  <div v-else-if="trendModel" class="card">
    <TrendChart
      :trend="trendModel"
      :title="`人数历史 · 会话 ${state.currentSessionId} · 区域 ${trendModel.zoneId}（历史回放）`"
    />
  </div>
  <div v-else class="empty-state">正在加载…</div>
</template>

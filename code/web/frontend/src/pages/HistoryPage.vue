<script setup lang="ts">
/**
 * 历史回溯页（P0.3 整改版）。
 * - 默认区域 = 该区域实际首个（修复空默认）；标题使用实际区域号；
 * - 窗口选择器 + 图表点击均可选定窗口，下方展示对应窗口详情（非只有折线）；
 * - 请求代次守卫；历史数据标"历史回放"。
 */
import { computed, ref, watch } from 'vue'
import TrendChart from '../components/TrendChart.vue'
import StatusBadge from '../components/StatusBadge.vue'
import { appStore } from '../state/appStore'
import { buildTrend, buildZoneDetail } from '../viewmodels/detailViewModels'
import { fmtCount, fmtDensity } from '../viewmodels/format'
import type { HistoryPoint, ZoneWindowSnapshot } from '../types/domain'

const state = appStore.state
const guard = appStore.createRequestGuard()
const detailGuard = appStore.createRequestGuard()
const zones = ref<string[]>([])
const points = ref<HistoryPoint[]>([])
const selectedWindowId = ref<string>('')
const detail = ref<ZoneWindowSnapshot | null>(null)
const loadState = ref<'loading' | 'ready' | 'error' | 'empty'>('loading')
const loadError = ref<string | null>(null)

const currentZone = computed(() => state.currentZoneId ?? zones.value[0] ?? '')

async function load() {
  const gen = guard.begin()
  points.value = []
  detail.value = null
  loadError.value = null
  loadState.value = 'loading'
  const sid = state.currentSessionId
  if (!sid) {
    loadState.value = 'empty'
    return
  }
  zones.value = await appStore.provider.listZones(sid)
  const zid = state.currentZoneId && zones.value.includes(state.currentZoneId) ? state.currentZoneId : zones.value[0]
  if (!zid) {
    loadState.value = 'empty'
    return
  }
  if (zid !== state.currentZoneId) appStore.selectZone(zid)
  const list = await appStore.provider.history(sid, zid)
  if (guard.isStale(gen)) return
  points.value = list
  selectedWindowId.value = list.at(-1)?.windowId ?? ''
  loadState.value = list.length > 0 ? 'ready' : 'empty'
  await loadDetail(gen, guard.isStale)
}

async function loadDetail(gen: number, isStale: (g: number) => boolean) {
  detail.value = null
  const sid = state.currentSessionId
  const zid = currentZone.value
  if (!sid || !zid || !selectedWindowId.value) return
  try {
    const snap = await appStore.provider.snapshotByWindow(sid, zid, selectedWindowId.value)
    if (isStale(gen)) return
    detail.value = snap
  } catch (e) {
    if (isStale(gen)) return
    loadError.value = e instanceof Error ? e.message : String(e)
  }
}

watch(() => state.currentSessionId, load, { immediate: true })

watch(
  () => [state.currentZoneId, state.currentSessionId] as const,
  () => void load(),
)

watch(selectedWindowId, () => void loadDetail(detailGuard.begin(), detailGuard.isStale))

const trendModel = computed(() => (points.value.length > 0 ? buildTrend(points.value) : null))
const detailModel = computed(() => (detail.value ? buildZoneDetail(detail.value) : null))
</script>

<template>
  <h1 class="page-title">历史回溯</h1>
  <p class="page-sub">历史数据回放 · 时间轴为窗口起止直渲 · 历史不套实时过期标准</p>

  <div class="toolbar">
    <label for="hist-zone-select">区域</label>
    <select
      id="hist-zone-select"
      :value="currentZone"
      @change="appStore.selectZone(($event.target as HTMLSelectElement).value)"
    >
      <option v-for="z in zones" :key="z" :value="z">区域 {{ z }}</option>
    </select>
    <label for="hist-window-select">窗口</label>
    <select id="hist-window-select" v-model="selectedWindowId">
      <option v-for="p in points" :key="p.windowId" :value="p.windowId">
        {{ p.windowId }} · {{ p.windowStart.slice(0, 5) }}（{{ p.status }}）
      </option>
    </select>
    <span class="note">会话：{{ state.currentSessionId ?? '—' }}</span>
  </div>

  <div v-if="loadState === 'error'" class="empty-state" role="alert">加载失败：{{ loadError }}</div>
  <div v-else-if="loadState === 'loading'" class="empty-state">正在加载…</div>
  <div v-else-if="loadState === 'empty'" class="empty-state">该会话/区域暂无历史窗口（no_data 空态）</div>

  <template v-else>
    <div class="card" v-if="trendModel" style="margin-bottom: 12px">
      <TrendChart
        :trend="trendModel"
        :title="`人数历史 · 会话 ${state.currentSessionId} · 区域 ${trendModel.zoneId}（历史回放）`"
      />
    </div>

    <div v-if="detailModel" class="card">
      <div style="display: flex; gap: 10px; align-items: center; flex-wrap: wrap">
        <span class="card-title" style="margin: 0">窗口详情：{{ detailModel.triple }}</span>
        <StatusBadge :status="detailModel.status" />
        <span v-if="detailModel.isHistoricalReplay" class="badge no_data">历史回放 · 域明细不回放</span>
      </div>
      <p class="note" style="margin: 8px 0 0">
        人数 {{ fmtCount(detailModel.headcount) }} · 峰值密度 {{ fmtDensity(detailModel.peakDensity) }} ·
        生成时间 {{ detailModel.generatedAt }}
      </p>
      <p v-if="detailModel.statusReason" class="note" style="margin: 4px 0 0">{{ detailModel.statusReason }}</p>
      <p v-if="detailModel.setViolations.length" class="hint-warn" style="margin: 8px 0 0">
        {{ detailModel.setViolations.join('；') }}
      </p>
    </div>
  </template>
</template>

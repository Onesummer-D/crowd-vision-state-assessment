<script setup lang="ts">
/**
 * 历史回溯页（限定收尾整改版）。
 * - 单一 load 入口：watch [会话, 区域]（去重 watcher，不重复加载）；store 为唯一权威；
 * - HistoryPoint 保存真实窗口起止；历史快照不回填最新窗口属性（见 provider）；
 * - 窗口选择显式触发详情加载；所有异步返回先核验代次再写入；
 * - 请求失败无残留、可见错误；路由离开使旧请求失效。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import TrendChart from '../components/TrendChart.vue'
import StatusBadge from '../components/StatusBadge.vue'
import { appStore } from '../state/appStore'
import { buildTrend, buildZoneDetail } from '../viewmodels/detailViewModels'
import { fmtCount, fmtDensity } from '../viewmodels/format'
import type { HistoryPoint, ZoneWindowSnapshot } from '../types/domain'

const state = appStore.state
const guard = appStore.createRequestGuard()

const zones = ref<string[]>([])
const points = ref<HistoryPoint[]>([])
const selectedWindowId = ref<string>('')
const detail = ref<ZoneWindowSnapshot | null>(null)
const loadState = ref<'loading' | 'ready' | 'error' | 'empty'>('loading')
const loadError = ref<string | null>(null)
/** 详情局部错误：失败仅作用于详情区，不摧毁趋势列表，允许重新选择恢复 */
const detailError = ref<string | null>(null)
/** 200/no_data 合法空结果：第四态独立提示，不进入错误路径 */
const detailNoData = ref<string | null>(null)

const currentZone = computed(() => state.currentZoneId ?? zones.value[0] ?? '')

async function loadDetail() {
  const gen = guard.begin()
  detail.value = null // 切窗先清空旧快照，避免展示过期选择
  detailError.value = null
  detailNoData.value = null
  const sid = state.currentSessionId
  const zid = currentZone.value
  if (!sid || !zid || !selectedWindowId.value) return
  try {
    const res = await appStore.provider.snapshotByWindow(sid, zid, selectedWindowId.value)
    if (guard.isStale(gen)) return
    if (res.kind === 'no_data') {
      // 合法业务空结果：第四态提示，绝不落入错误处理路径
      detailNoData.value = `窗口 ${selectedWindowId.value}：当前配置身份（${res.scopeId}）下无结果（no_data 合法空结果，非故障）`
      return
    }
    detail.value = res.snapshot
  } catch (e) {
    if (guard.isStale(gen)) return
    detail.value = null
    detailError.value = e instanceof Error ? e.message : String(e)
  }
}

async function load() {
  const gen = guard.begin()
  points.value = []
  detail.value = null
  loadError.value = null
  detailError.value = null
  detailNoData.value = null
  loadState.value = 'loading'
  const sid = state.currentSessionId
  if (!sid) {
    loadState.value = 'empty'
    return
  }
  let zlist: string[]
  try {
    zlist = await appStore.provider.listZones(sid)
  } catch (e) {
    if (guard.isStale(gen)) return
    loadError.value = e instanceof Error ? e.message : String(e)
    loadState.value = 'error'
    return
  }
  if (guard.isStale(gen)) return
  zones.value = zlist
  const zid = state.currentZoneId && zlist.includes(state.currentZoneId) ? state.currentZoneId : zlist[0]
  if (!zid) {
    loadState.value = 'empty'
    return
  }
  if (zid !== state.currentZoneId) appStore.selectZone(zid)
  let list: HistoryPoint[]
  try {
    list = await appStore.provider.history(sid, zid)
  } catch (e) {
    if (guard.isStale(gen)) return
    loadError.value = e instanceof Error ? e.message : String(e)
    loadState.value = 'error'
    return
  }
  if (guard.isStale(gen)) return
  points.value = list
  selectedWindowId.value = list.at(-1)?.windowId ?? ''
  loadState.value = list.length > 0 ? 'ready' : 'empty'
  await loadDetail()
}

/** 单一入口：[会话, 区域] 任一变化（含初始化）只触发一次 load */
watch(() => [state.currentSessionId, state.currentZoneId, state.currentScopeId] as const, () => void load(), { immediate: true })

/** 路由离开：使未完成的旧请求失效 */
onBeforeUnmount(() => {
  guard.begin()
})

function onZoneChange(zid: string) {
  appStore.selectZone(zid) // 由 store 变化统一触发 load
}

function onWindowChange(wid: string) {
  selectedWindowId.value = wid
  void loadDetail()
}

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
      @change="onZoneChange(($event.target as HTMLSelectElement).value)"
    >
      <option v-for="z in zones" :key="z" :value="z">区域 {{ z }}</option>
    </select>
    <label for="hist-window-select">窗口</label>
    <select id="hist-window-select" :value="selectedWindowId" @change="onWindowChange(($event.target as HTMLSelectElement).value)">
      <option v-for="p in points" :key="p.windowId" :value="p.windowId">
        {{ p.windowId }} · {{ p.windowStart.slice(11, 16) }}（{{ p.status }}）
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
    <div v-else-if="detailNoData" class="empty-state" role="note">
      {{ detailNoData }}（合法空结果；历史趋势仍可用，可重新选择窗口）
    </div>
    <div v-else-if="detailError" class="empty-state" role="alert">
      窗口详情加载失败：{{ detailError }}（错误仅作用于详情区，历史趋势仍可用；可重新选择窗口恢复）
    </div>
    <div v-else class="empty-state">正在加载窗口详情…</div>
  </template>
</template>

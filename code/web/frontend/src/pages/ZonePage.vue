<script setup lang="ts">
/**
 * 区域详情页（P0.1/P0.3 整改版）。
 * - 支持 query 下钻（session/zone），窗口选择器切换实际 fixture 窗口；
 * - 集合三层 A ⊇ V ⊇ V_score 展示与校验；D3 单域双成分；D4 原始速度 + 偏离率分列；
 * - D7 合成示例标注、候选分值恒 null；D8 独立诊断；人工核查 evidenceChecked=false 真正抑制；
 * - 请求代次守卫；加载/空/错误三态。
 */
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import StatusBadge from '../components/StatusBadge.vue'
import { appStore } from '../state/appStore'
import { buildZoneDetail } from '../viewmodels/detailViewModels'
import {
  fmtCount,
  fmtCoverage,
  fmtDensity,
  fmtInmv,
  fmtPercent,
  fmtSpeed,
  NULL_PLACEHOLDER,
} from '../viewmodels/format'
import type { HistoryPoint, ZoneWindowSnapshot } from '../types/domain'

const route = useRoute()
const state = appStore.state
const mainGuard = appStore.createRequestGuard()
const windowGuard = appStore.createRequestGuard()

const zones = ref<string[]>([])
const windows = ref<HistoryPoint[]>([])
const snapshot = ref<ZoneWindowSnapshot | null>(null)
const selectedWindow = ref<string>('')
const loadState = ref<'loading' | 'ready' | 'error' | 'empty'>('loading')
const loadError = ref<string | null>(null)

/** query 下钻优先：/zone?session=S1&zone=D */
function resolveZone(fallbackZones: string[]): string | null {
  const qSession = route.query.session as string | undefined
  const qZone = route.query.zone as string | undefined
  if (qSession && qSession !== state.currentSessionId) {
    void appStore.selectSession(qSession)
  }
  if (qZone && fallbackZones.includes(qZone)) return qZone
  if (qZone) return qZone
  return state.currentZoneId ?? fallbackZones[0] ?? null
}

async function load() {
  const gen = mainGuard.begin()
  snapshot.value = null
  windows.value = []
  loadError.value = null
  loadState.value = 'loading'
  const sid = state.currentSessionId
  if (!sid) {
    loadState.value = 'empty'
    return
  }
  const zlist = await appStore.provider.listZones(sid)
  zones.value = zlist
  const zid = resolveZone(zlist)
  if (!zid) {
    loadState.value = 'empty'
    return
  }
  appStore.selectZone(zid)
  const wins = await appStore.provider.listWindows(sid, zid)
  if (mainGuard.isStale(gen)) return
  windows.value = wins
  const latest = wins.at(-1)
  selectedWindow.value = (route.query.window as string | undefined) ?? latest?.windowId ?? ''
  await loadWindow(sid, zid, selectedWindow.value, mainGuard.isStale, gen)
}

async function loadWindow(sid: string, zid: string, windowId: string, isStale: (gen: number) => boolean, gen: number) {
  if (!windowId) {
    snapshot.value = null
    loadState.value = 'empty'
    return
  }
  try {
    const snap = await appStore.provider.snapshotByWindow(sid, zid, windowId)
    if (isStale(gen)) return
    snapshot.value = snap
    loadState.value = 'ready'
  } catch (e) {
    if (isStale(gen)) return
    snapshot.value = null
    loadError.value = e instanceof Error ? e.message : String(e)
    loadState.value = 'error'
  }
}

watch(() => [state.currentSessionId, route.query.zone, route.query.session] as const, load, {
  immediate: true,
})

watch(selectedWindow, (w) => {
  const sid = state.currentSessionId
  const zid = state.currentZoneId
  if (sid && zid) void loadWindow(sid, zid, w, windowGuard.isStale, windowGuard.begin())
})

const model = computed(() => (snapshot.value ? buildZoneDetail(snapshot.value) : null))

function onZoneChange(zid: string) {
  appStore.selectZone(zid)
  void load()
}
</script>

<template>
  <h1 class="page-title">区域详情</h1>
  <p class="page-sub">单区域窗口明细 · 候选指标仅展示，不构成任何综合评分</p>

  <div class="toolbar">
    <label for="zone-select">区域</label>
    <select id="zone-select" :value="state.currentZoneId ?? ''" @change="onZoneChange(($event.target as HTMLSelectElement).value)">
      <option v-for="z in zones" :key="z" :value="z">区域 {{ z }}</option>
    </select>
    <label for="window-select">窗口</label>
    <select id="window-select" v-model="selectedWindow">
      <option v-for="w in windows" :key="w.windowId" :value="w.windowId">
        {{ w.windowId }} · {{ w.windowStart.slice(0, 5) }}（{{ w.status }}）
      </option>
    </select>
  </div>

  <div v-if="loadState === 'error'" class="empty-state" role="alert">
    加载失败：{{ loadError }}（无残留旧数据）
  </div>
  <div v-else-if="loadState === 'loading'" class="empty-state">正在加载…</div>
  <div v-else-if="loadState === 'empty'" class="empty-state">该区域暂无可展示窗口</div>

  <template v-else-if="model">
    <div class="card" style="margin-bottom: 12px">
      <div style="display: flex; gap: 12px; align-items: center; flex-wrap: wrap">
        <span class="card-title" style="margin: 0">三元组：{{ model.triple }}</span>
        <StatusBadge :status="model.status" />
        <span v-if="model.isHistoricalReplay" class="badge no_data">历史回放 · 域明细不回放</span>
      </div>
      <p v-if="model.statusReason" class="note" style="margin: 8px 0 0">{{ model.statusReason }}</p>
      <p class="note" style="margin: 8px 0 0">
        窗口：{{ model.windowRange }} · 结果生成时间：{{ model.generatedAt }} · 末次观测时间：{{
          model.lastObservedAt ?? '—（fault/no_data 不伪造）'
        }} · 服务连接：{{ state.demo.serviceStatusLabel }}
      </p>
      <div class="grid grid-kpi" style="margin-top: 12px">
        <div>
          <div class="kpi-label">人数（独立可靠观测）</div>
          <div class="kpi-value mono">{{ fmtCount(model.headcount) }}</div>
        </div>
        <div>
          <div class="kpi-label">区域面积（m²）</div>
          <div class="kpi-value mono">{{ fmtCount(model.areaM2) }}</div>
        </div>
        <div>
          <div class="kpi-label">峰值密度（D1 原始量）</div>
          <div class="kpi-value mono">{{ fmtDensity(model.peakDensity) }}</div>
        </div>
        <div>
          <div class="kpi-label">有效帧覆盖</div>
          <div class="kpi-value mono">{{ fmtCoverage(model.frameCoverage) }}</div>
        </div>
      </div>
    </div>

    <div v-if="model.setViolations.length" class="hint-warn" role="alert" style="margin-bottom: 12px">
      集合包含关系违规：{{ model.setViolations.join('；') }}
    </div>

    <div class="card" style="margin-bottom: 12px">
      <div class="card-title">指标域明细（A ⊇ V ⊇ V_score，候选分值 INMV 0–100 尺度）</div>
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>域</th>
              <th>资格状态</th>
              <th>原始值</th>
              <th>INMV</th>
              <th>成分 / 派生诊断</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="d in model.domains" :key="d.dimId">
              <td>
                {{ d.label }}
                <div class="note" style="margin-top: 2px">
                  <span v-if="d.inVScore" class="badge ok" style="margin-right: 4px">V_score</span>
                  <span v-else-if="d.inV" class="badge ok" style="margin-right: 4px">V</span>
                  <span v-else-if="d.inA" class="badge no_data" style="margin-right: 4px">A</span>
                  <span v-else class="badge no_data" style="margin-right: 4px">域外</span>
                </div>
              </td>
              <td>
                <span
                  class="badge"
                  :class="d.eligibility === 'valid' ? 'ok' : d.eligibility === 'degraded' ? 'not_evaluable' : 'no_data'"
                  >{{ d.eligibilityLabel }}</span
                >
              </td>
              <td class="mono">
                <template v-if="d.d3Components">
                  N_stag = {{ fmtCount(d.d3Components.n_stag) }} 人 · growth = {{
                    d.d3Components.growth_per_s === null ? NULL_PLACEHOLDER : d.d3Components.growth_per_s.toFixed(4)
                  }} 人/s
                </template>
                <template v-else>
                  {{ d.rawValue === null ? NULL_PLACEHOLDER : fmtSpeed(d.rawValue) }}{{ d.rawUnit ? ' ' + d.rawUnit : '' }}
                </template>
              </td>
              <td class="mono">{{ fmtInmv(d.inmv) }}</td>
              <td class="note">
                <template v-if="d.d4Deviation !== null">
                  阶段参考偏离率 {{ fmtPercent(d.d4Deviation) }}（与原始速度分列，不重复百分号）
                </template>
                <template v-else-if="d.d3Components">
                  成分级 0–1 尺度：滞留 {{ d.d3Components.n_stag_norm?.toFixed(2) ?? '—' }} · 增长
                  {{ d.d3Components.growth_norm?.toFixed(2) ?? '—' }}（与域级 INMV 分开）
                </template>
                <template v-if="d.provenanceNote"> {{ d.provenanceNote }}</template>
                <template v-if="!d.provenanceNote && d.d4Deviation === null && !d.d3Components && d.inmv !== null">
                  候选归一化分值（0–100），非正式评分。
                </template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="note" style="margin: 10px 0 0">{{ model.setInfo }}</p>
      <p v-if="model.criticalDims.length" class="note" style="margin: 4px 0 0">
        关键指标域（Critical，具体域编号）：{{ model.criticalDims.join('、') }}
      </p>
    </div>

    <p v-if="model.humanReview" class="human-review" role="note">
      人工核查提示（独立于等级）：{{ model.humanReview.reason }}
    </p>
    <p v-else-if="model.humanReviewSuppressed" class="note" role="note">
      {{ model.humanReviewSuppressed }}
    </p>
    <p v-else class="note" role="note">无人工核查提示：无已核验证据时不产生提示（独立于 level）。</p>
  </template>
</template>

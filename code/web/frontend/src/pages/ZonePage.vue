<script setup lang="ts">
/**
 * 区域详情页（限定收尾整改版）。
 * - 上下文权威：全局 store（currentSessionId/currentZoneId）为唯一权威；
 *   路由 query 仅作为"一次性下钻意图"在显式变化时消费，此后不再反复强制恢复旧选择；
 * - 窗口选择显式触发（无重复 watcher）；所有异步返回先核验代次再写入；
 * - 集合三层 A ⊇ V ⊇ V_score 展示与校验；D3 单域双成分（含参考界，可手算）；
 *   D4 原始速度 + 阶段参考偏离率分列（M3 公式，不再额外除以 0.5）；
 * - D7 合成在线下界示例、候选分值恒 null；D2/D5 保留适用性（pending）；D8 独立诊断；
 * - 加载/空/错误三态；路由离开使旧请求失效。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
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
/** 统一请求守卫：本页所有数据写操作共用，迟到响应一律丢弃 */
const guard = appStore.createRequestGuard()

const zones = ref<string[]>([])
const windows = ref<HistoryPoint[]>([])
const snapshot = ref<ZoneWindowSnapshot | null>(null)
const selectedWindow = ref<string>('')
/** query 指定的初始窗口（一次性意图，加载时校验有效性） */
const pendingWindow = ref<string | null>(null)
const loadState = ref<'loading' | 'ready' | 'error' | 'empty'>('loading')
const loadError = ref<string | null>(null)
/** 200/no_data 合法空结果：第四态独立提示，不进入错误路径 */
const noDataNotice = ref<string | null>(null)

/** 下钻意图（一次性消费）：非法会话忽略；区域/窗口有效性在 load 中校验 */
function applyRouteIntent() {
  const qSession = route.query.session
  const qZone = route.query.zone
  const qWindow = route.query.window
  if (typeof qSession === 'string' && state.sessions.some((s) => s.sessionId === qSession)) {
    if (qSession !== state.currentSessionId) void appStore.selectSession(qSession)
  }
  if (typeof qZone === 'string') appStore.selectZone(qZone)
  if (typeof qWindow === 'string') pendingWindow.value = qWindow
}

async function loadWindow() {
  const gen = guard.begin()
  snapshot.value = null // 切换窗口先清空旧快照，避免展示过期选择
  loadError.value = null
  noDataNotice.value = null
  const sid = state.currentSessionId
  const zid = state.currentZoneId
  const wid = selectedWindow.value
  if (!sid || !zid || !wid) {
    loadState.value = 'empty'
    return
  }
  loadState.value = 'loading'
  try {
    const res = await appStore.provider.snapshotByWindow(sid, zid, wid)
    if (guard.isStale(gen)) return
    if (res.kind === 'no_data') {
      // 合法业务空结果：第四态提示，绝不落入错误处理路径
      noDataNotice.value = `区域 ${res.sessionId}/${res.zoneId} 在当前配置身份（${res.scopeId}）下无结果窗口：no_data 合法空结果，非故障`
      loadState.value = 'ready'
      return
    }
    snapshot.value = res.snapshot
    loadState.value = 'ready'
  } catch (e) {
    if (guard.isStale(gen)) return
    snapshot.value = null
    loadError.value = e instanceof Error ? e.message : String(e)
    loadState.value = 'error'
  }
}

async function load() {
  const gen = guard.begin()
  snapshot.value = null
  windows.value = []
  loadError.value = null
  noDataNotice.value = null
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
  // 区域权威在 store；仅当 store 值对该会话无效时回退到首区域
  let zid = state.currentZoneId
  if (!zid || !zlist.includes(zid)) {
    zid = zlist[0] ?? null
    if (zid) appStore.selectZone(zid)
  }
  if (!zid) {
    loadState.value = 'empty'
    return
  }
  let wins: HistoryPoint[]
  try {
    wins = await appStore.provider.listWindows(sid, zid)
  } catch (e) {
    if (guard.isStale(gen)) return
    loadError.value = e instanceof Error ? e.message : String(e)
    loadState.value = 'error'
    return
  }
  if (guard.isStale(gen)) return
  windows.value = wins
  const initial =
    pendingWindow.value && wins.some((w) => w.windowId === pendingWindow.value)
      ? pendingWindow.value
      : (wins.at(-1)?.windowId ?? '')
  pendingWindow.value = null
  selectedWindow.value = initial
  if (!initial) {
    loadState.value = 'empty'
    return
  }
  await loadWindow()
}

/** query 显式变化 = 新下钻意图；此后 store 是唯一权威（load 不读 query，不会拉回旧选择） */
watch(() => [route.query.session, route.query.zone, route.query.window] as const, applyRouteIntent, {
  immediate: true,
})
watch(() => [state.currentSessionId, state.currentZoneId, state.currentScopeId] as const, () => void load(), { immediate: true })

/** 冷启动深链接：会话初始化完成（loading 结束且会话列表就绪）后补消费一次性路由意图。
 * 仅消费一次：旧存活组件不得在后续 loading 波动时重放历史路由意图，
 * 把用户已切换的会话/区域强行拉回（store 是唯一权威）。 */
let coldStartIntentConsumed = false
watch(
  () => state.loading,
  (loading) => {
    if (coldStartIntentConsumed) return
    if (!loading && state.sessions.length > 0) {
      coldStartIntentConsumed = true
      applyRouteIntent()
    }
  },
)

/** 路由离开：使未完成的旧请求失效，禁止写入已卸载页面 */
onBeforeUnmount(() => {
  guard.begin()
})

const model = computed(() => (snapshot.value ? buildZoneDetail(snapshot.value) : null))

function onZoneChange(zid: string) {
  appStore.selectZone(zid) // 由 store 变化统一触发 load
}

function onWindowChange(wid: string) {
  selectedWindow.value = wid
  void loadWindow()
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
    <select id="window-select" :value="selectedWindow" @change="onWindowChange(($event.target as HTMLSelectElement).value)">
      <option v-for="w in windows" :key="w.windowId" :value="w.windowId">
        {{ w.windowId }} · {{ w.windowStart.slice(11, 16) }}（{{ w.status }}）
      </option>
    </select>
  </div>

  <div v-if="loadState === 'error'" class="empty-state" role="alert">
    加载失败：{{ loadError }}（无残留旧数据）
  </div>
  <div v-else-if="loadState === 'loading'" class="empty-state">正在加载…</div>
  <div v-else-if="loadState === 'empty'" class="empty-state">该区域暂无可展示窗口</div>
  <div v-else-if="noDataNotice" class="empty-state" role="note">{{ noDataNotice }}（可切换其他窗口）</div>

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
                  :class="d.eligibility === 'valid' ? 'ok' : d.eligibility === 'degraded' ? 'not_evaluable' : d.eligibility === 'diagnostic_only' ? 'ok' : 'no_data'"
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

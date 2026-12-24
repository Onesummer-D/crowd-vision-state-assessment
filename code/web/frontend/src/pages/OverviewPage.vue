<script setup lang="ts">
/**
 * 监测总览页（P0.2/P0.3 整改版）。
 * - KPI：已观测区域人数 / 有效区域最大峰值密度 / 可用区域平均帧覆盖率，口径入卡；
 * - 区域卡点击下钻对应会话+区域（query 传参）；请求代次守卫防迟到覆盖；
 * - 加载 / 空 / 错误三态分明，失败不残留旧数据。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import KpiCard from '../components/KpiCard.vue'
import StatusBadge from '../components/StatusBadge.vue'
import TrendChart from '../components/TrendChart.vue'
import { appStore } from '../state/appStore'
import { buildOverview } from '../viewmodels/overviewViewModel'
import { buildTrend } from '../viewmodels/detailViewModels'
import { fmtCount, fmtCoverage, fmtDensity, NULL_PLACEHOLDER } from '../viewmodels/format'
import type { ZoneWindowSnapshot } from '../types/domain'

const state = appStore.state
const guard = appStore.createRequestGuard()
const trendGuard = appStore.createRequestGuard()
const snapshots = ref<ZoneWindowSnapshot[]>([])
const zoneIds = ref<string[]>([]) // 请求返回的合法区域清单（身份校验依据）
const quality = ref<{ issues: { zoneId: string; severity: string; code: string; message: string }[] } | null>(null)
/** 已知合法区域但服务显式拒绝（如序列冲突）：fault 卡 + 汇总置空 */
const unavailableZones = ref<{ zoneId: string; reason: string }[]>([])
/** 200/no_data 合法空结果区域：第四态独立展示，不进入错误清单 */
const noDataZones = ref<{ zoneId: string; scopeId: string }[]>([])
/** 质量报告身份核验失败：局部提示，不写入质量摘要 */
const qualityIdentityError = ref<string | null>(null)
const loadState = ref<'loading' | 'ready' | 'error' | 'empty'>('loading')
const loadError = ref<string | null>(null)

async function load() {
  // 先清空 + 提升代次：迟到响应不得覆盖新会话数据（P0.3 反例）
  const gen = guard.begin()
  snapshots.value = []
  zoneIds.value = []
  unavailableZones.value = []
  noDataZones.value = []
  quality.value = null
  qualityIdentityError.value = null
  loadError.value = null
  loadState.value = 'loading'
  const sid = state.currentSessionId
  if (!sid) {
    loadState.value = 'empty'
    return
  }
  try {
    const zones = await appStore.provider.listZones(sid)
    // 逐区域容错：单区域服务显式拒绝（如 latest 序列冲突 500）不得摧毁整页；
    // 失败区域记入不可用清单，汇总 KPI 由聚合层保守置空
    const settled = await Promise.all(zones.map((z) =>
      appStore.provider.latestSnapshot(sid, z).then(
        (res) => ({ ok: true as const, res }),
        (e) => ({ ok: false as const, zoneId: z, reason: e instanceof Error ? e.message : String(e) }),
      ),
    ))
    if (guard.isStale(gen)) return // 丢弃迟到响应
    zoneIds.value = zones
    const okSnaps: ZoneWindowSnapshot[] = []
    const noData: { zoneId: string; scopeId: string }[] = []
    for (const r of settled) {
      if (!r.ok) continue
      if (r.res.kind === 'ok') okSnaps.push(r.res.snapshot)
      else noData.push({ zoneId: r.res.zoneId, scopeId: r.res.scopeId }) // 合法空结果，独立第四态
    }
    snapshots.value = okSnaps
    noDataZones.value = noData
    unavailableZones.value = settled.filter((r) => !r.ok).map((r) => ({
      zoneId: r.zoneId,
      reason: r.reason,
    }))
    // 先暂存异步质量结果，核验请求代次与身份后再写入页面状态（防迟到覆盖）
    const q = await appStore.provider.qualityReport(sid)
    if (guard.isStale(gen)) return
    if (q.sessionId !== sid) {
      // 身份核验失败：拒绝写入，局部提示
      qualityIdentityError.value = `质量报告身份不符：请求会话 ${sid}，返回 ${q.sessionId}；已拒绝展示`
    } else {
      quality.value = q
    }
    loadState.value = (snapshots.value.length > 0 || noDataZones.value.length > 0 ||
      unavailableZones.value.length > 0) ? 'ready' : 'empty'
  } catch (e) {
    if (guard.isStale(gen)) return
    snapshots.value = [] // 失败不残留
    zoneIds.value = []
    unavailableZones.value = []
    noDataZones.value = []
    loadError.value = e instanceof Error ? e.message : String(e)
    loadState.value = 'error'
  }
}

watch(() => [state.currentSessionId, state.currentScopeId] as const, () => void load(), { immediate: true })

const model = computed(() =>
  state.currentSessionId &&
    (snapshots.value.length > 0 || noDataZones.value.length > 0 || unavailableZones.value.length > 0)
    ? // 逐请求绑定：zoneIds 既是合法清单也是按位置的请求清单（请求 A 必须返回 A）
      buildOverview(state.currentSessionId, snapshots.value, zoneIds.value, zoneIds.value,
        unavailableZones.value, noDataZones.value)
    : null,
)

const trendModel = ref<ReturnType<typeof buildTrend> | null>(null)
/** 趋势请求失败/身份不符：可见提示，不摧毁已加载的总览数据 */
const trendError = ref<string | null>(null)
// 趋势区域来自已核验合法卡片（model.zoneCards），禁止用未过滤的 snapshots[0]
watch(
  () => [state.currentSessionId, model.value?.zoneCards[0]?.zoneId ?? null] as const,
  async ([sid, zid]) => {
    const gen = trendGuard.begin()
    trendModel.value = null // 先清空
    trendError.value = null
    if (!sid || !zid) return
    try {
      const points = await appStore.provider.history(sid, zid)
      if (trendGuard.isStale(gen)) return
      // 历史返回身份不符：拒绝展示并局部提示
      if (points.some((p) => p.sessionId !== sid || p.zoneId !== zid)) {
        trendError.value = `历史返回身份不符（请求 ${sid}/${zid}），已拒绝展示`
        return
      }
      trendModel.value = points.length > 0 ? buildTrend(points) : null
    } catch (e) {
      if (trendGuard.isStale(gen)) return
      trendError.value = e instanceof Error ? e.message : String(e)
    }
  },
  { immediate: true },
)

/** 路由离开：使未完成的旧请求（总览 + 趋势两流）失效，禁止写入已卸载页面 */
onBeforeUnmount(() => {
  guard.begin()
  trendGuard.begin()
})

function zoneQualityIssues(zoneId: string) {
  return quality.value?.issues.filter((i) => i.zoneId === zoneId) ?? []
}
</script>

<template>
  <h1 class="page-title">监测总览</h1>
  <p class="page-sub">只读观察视图 · 无控制/告警/预测功能 · 各卡口径见卡内说明</p>

  <div v-if="loadState === 'error'" class="empty-state" role="alert">
    数据加载失败：{{ loadError }}（fault 语义展示，未伪造任何指标，无残留旧数据）
  </div>
  <div v-else-if="loadState === 'loading'" class="empty-state">正在加载…</div>
  <div v-else-if="loadState === 'empty'" class="empty-state">当前会话无区域数据</div>

  <template v-else-if="model">
    <div class="grid grid-kpi">
      <KpiCard
        label="已观测区域人数"
        :value="fmtCount(model.kpi.observedHeadcount.value)"
        :is-null="model.kpi.observedHeadcount.value === null"
        :caliber="model.kpi.observedHeadcount.caliber"
      />
      <KpiCard
        label="有效区域最大峰值密度"
        :value="fmtDensity(model.kpi.maxPeakDensity.value)"
        :is-null="model.kpi.maxPeakDensity.value === null"
        :caliber="model.kpi.maxPeakDensity.caliber"
      />
      <KpiCard
        label="CSI（正式指标）"
        :value="NULL_PLACEHOLDER"
        is-null
        :caliber="model.kpi.csi.caliber"
      />
      <KpiCard
        label="可用区域平均帧覆盖率"
        :value="fmtCoverage(model.kpi.avgFrameCoverage.value)"
        :is-null="model.kpi.avgFrameCoverage.value === null"
        :caliber="model.kpi.avgFrameCoverage.caliber"
      />
    </div>

    <p class="note" style="margin: 10px 0 4px">{{ model.syncNote }}</p>
    <p v-if="model.identityNote" class="hint-warn" style="margin: 0 0 4px" role="note">{{ model.identityNote }}</p>
    <p v-if="model.overlapNote" class="note" style="margin: 0 0 16px">⚠ {{ model.overlapNote }}</p>

    <div class="grid grid-zones" style="margin-bottom: 16px">
      <router-link
        v-for="card in model.zoneCards"
        :key="card.zoneId"
        class="card zone-card"
        :to="`/zone?session=${model.sessionId}&zone=${card.zoneId}`"
      >
        <div style="display: flex; justify-content: space-between; align-items: center; gap: 8px">
          <span class="card-title" style="margin: 0">区域 {{ card.zoneId }}</span>
          <StatusBadge :status="card.status" />
        </div>
        <p style="margin: 10px 0 4px; font-size: 22px; font-weight: 700" class="mono">
          {{ fmtCount(card.headcount) }}
          <span style="font-size: 12px; font-weight: 400; color: var(--sub)">人</span>
        </p>
        <p class="note" v-if="card.statusReason">{{ card.statusReason }}</p>
        <p class="note" v-else>
          有效帧覆盖 {{ fmtCoverage(card.frameCoverage) }} · |A| {{ card.setSizes.a }} · |V|
          {{ card.setSizes.v }} · |V_score| {{ card.setSizes.vs }}
        </p>
        <p v-if="card.humanReview" class="human-review">
          人工核查：{{ card.humanReview.reason }}
        </p>
        <p v-for="q in zoneQualityIssues(card.zoneId)" :key="q.code" class="note">
          · {{ q.message }}
        </p>
        <p class="card-cta">查看区域详情 ›</p>
      </router-link>
    </div>

    <div class="grid grid-2">
      <div class="card" v-if="trendModel">
        <TrendChart :trend="trendModel" :title="`人数历史趋势（区域 ${trendModel.zoneId} · 断点不填零）`" />
      </div>
      <div class="card" v-else-if="trendError">
        <div class="card-title">人数历史趋势</div>
        <div class="empty-state" role="alert">
          趋势加载失败：{{ trendError }}（仅趋势区受影响，总览数据不受影响）
        </div>
      </div>
      <div class="card" v-else>
        <div class="card-title">人数历史趋势</div>
        <div class="empty-state">该区域暂无可回放的历史窗口</div>
      </div>
      <div class="card">
        <div class="card-title">数据质量摘要</div>
        <div v-if="qualityIdentityError" class="empty-state" role="alert" style="margin: 8px 0">
          {{ qualityIdentityError }}
        </div>
        <template v-if="quality && quality.issues.length > 0">
          <p v-for="i in quality.issues" :key="i.code + i.zoneId" style="margin: 6px 0; font-size: 13px">
            <span
              class="badge"
              :class="i.severity === 'critical' ? 'fault' : i.severity === 'warning' ? 'not_evaluable' : 'no_data'"
              style="margin-right: 6px"
              >{{ i.zoneId }}</span
            >
            {{ i.message }}
          </p>
        </template>
        <p v-else-if="quality" class="note">本窗口无质量问题记录。</p>
        <p style="margin: 12px 0 0">
          <router-link to="/quality">查看质量诊断 ›</router-link>
        </p>
      </div>
    </div>
  </template>
</template>

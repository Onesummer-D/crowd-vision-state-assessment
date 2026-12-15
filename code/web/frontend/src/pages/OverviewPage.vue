<script setup lang="ts">
/**
 * 监测总览页（P0）。
 * 布局按 W0 终审效果图：KPI 四卡 + 区域卡（四态，含 fault）+ 趋势 + 质量摘要。
 * 会话切换先清空再加载，不残留旧数据。
 */
import { computed, ref, watch } from 'vue'
import KpiCard from '../components/KpiCard.vue'
import StatusBadge from '../components/StatusBadge.vue'
import TrendChart from '../components/TrendChart.vue'
import { appStore } from '../state/appStore'
import { buildOverview } from '../viewmodels/overviewViewModel'
import { buildTrend } from '../viewmodels/detailViewModels'
import { fmtCount, fmtCoverage, fmtDensity, NULL_PLACEHOLDER } from '../viewmodels/format'
import type { ZoneWindowSnapshot } from '../types/domain'

const state = appStore.state
const snapshots = ref<ZoneWindowSnapshot[]>([])
const quality = ref<{ issues: { zoneId: string; severity: string; code: string; message: string }[] } | null>(null)
const loadError = ref<string | null>(null)

async function load() {
  // 先清空，杜绝切换残留（验收 8 条）
  snapshots.value = []
  quality.value = null
  loadError.value = null
  const sid = state.currentSessionId
  if (!sid) return
  try {
    const zones = await appStore.provider.listZones(sid)
    snapshots.value = await Promise.all(
      zones.map((z) => appStore.provider.latestSnapshot(sid, z)),
    )
    quality.value = await appStore.provider.qualityReport(sid)
  } catch (e) {
    loadError.value = e instanceof Error ? e.message : String(e)
  }
}

watch(() => state.currentSessionId, load, { immediate: true })

const model = computed(() =>
  state.currentSessionId && snapshots.value.length > 0
    ? buildOverview(state.currentSessionId, snapshots.value)
    : null,
)

async function buildTrendFrom(sessionId: string, zoneId: string) {
  const points = await appStore.provider.history(sessionId, zoneId)
  return buildTrend(points)
}

// 趋势为异步派生：用独立 ref 承载
const trendModel = ref<ReturnType<typeof buildTrend> | null>(null)
watch(
  () => [state.currentSessionId, snapshots.value[0]?.zoneId] as const,
  async ([sid, zid]) => {
    trendModel.value = null // 先清空
    if (!sid || !zid) return
    trendModel.value = await buildTrendFrom(sid, zid)
  },
  { immediate: true },
)

function zoneQualityIssues(zoneId: string) {
  return quality.value?.issues.filter((i) => i.zoneId === zoneId) ?? []
}
</script>

<template>
  <h1 class="page-title">监测总览</h1>
  <p class="page-sub">
    只读观察视图 · 无控制/告警/预测功能 · 各卡口径见卡内说明
  </p>

  <div class="toolbar">
    <label for="session-select">会话</label>
    <select
      id="session-select"
      :value="state.currentSessionId ?? ''"
      @change="
        appStore.selectSession(($event.target as HTMLSelectElement).value)
      "
    >
      <option v-for="s in state.sessions" :key="s.sessionId" :value="s.sessionId">
        {{ s.label }}
      </option>
    </select>
  </div>

  <div v-if="loadError" class="empty-state" role="alert">
    数据加载失败：{{ loadError }}（fault 语义展示，未伪造任何指标）
  </div>
  <div v-else-if="!model" class="empty-state">正在加载…</div>

  <template v-else>
    <div class="grid grid-kpi">
      <KpiCard
        label="区域人数合计"
        :value="fmtCount(model.kpi.totalHeadcount.value)"
        :is-null="model.kpi.totalHeadcount.value === null"
        :caliber="model.kpi.totalHeadcount.caliber"
      />
      <KpiCard
        label="峰值密度（最大）"
        :value="fmtDensity(model.kpi.peakDensity.value)"
        :is-null="model.kpi.peakDensity.value === null"
        :caliber="model.kpi.peakDensity.caliber"
      />
      <KpiCard
        label="CSI（正式指标）"
        :value="NULL_PLACEHOLDER"
        is-null
        :caliber="model.kpi.csi.caliber"
      />
      <KpiCard
        label="有效帧覆盖（平均）"
        :value="fmtCoverage(model.kpi.frameCoverage.value)"
        :is-null="model.kpi.frameCoverage.value === null"
        :caliber="model.kpi.frameCoverage.caliber"
      />
    </div>

    <p class="note" style="margin: 10px 0 16px">{{ model.syncNote }}</p>

    <div class="grid grid-zones" style="margin-bottom: 16px">
      <div v-for="card in model.zoneCards" :key="card.zoneId" class="card">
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
          有效帧覆盖 {{ fmtCoverage(card.frameCoverage) }} · 候选维度覆盖
          {{ card.applicableCount }} 项
        </p>
        <p v-if="card.humanReview" class="human-review">
          人工核查：{{ card.humanReview.reason }}
        </p>
        <p v-for="q in zoneQualityIssues(card.zoneId)" :key="q.code" class="note">
          · {{ q.message }}
        </p>
        <p style="margin: 10px 0 0">
          <router-link to="/zone">查看区域详情 ›</router-link>
        </p>
      </div>
    </div>

    <div class="grid grid-2">
      <div class="card" v-if="trendModel">
        <TrendChart :trend="trendModel" title="人数历史趋势（区域 A · 断点不填零）" />
      </div>
      <div class="card" v-else>
        <div class="card-title">人数历史趋势</div>
        <div class="empty-state">该会话暂无可回放的历史窗口</div>
      </div>
      <div class="card">
        <div class="card-title">数据质量摘要</div>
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
        <p v-else class="note">本窗口无质量问题记录。</p>
        <p style="margin: 12px 0 0">
          <router-link to="/quality">查看质量诊断 ›</router-link>
        </p>
      </div>
    </div>
  </template>
</template>

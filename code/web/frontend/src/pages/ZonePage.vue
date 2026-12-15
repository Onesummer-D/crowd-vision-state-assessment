<script setup lang="ts">
/**
 * 区域详情页（P0）：单区域三元组最新结果 + 候选指标表。
 * 区分原始 V 与 V_score、适用集合与关键域；degraded 标注；
 * D7 展示接线 pending；D2/D5 占位不产生数值。
 */
import { computed, ref, watch } from 'vue'
import StatusBadge from '../components/StatusBadge.vue'
import { appStore } from '../state/appStore'
import { buildZoneDetail } from '../viewmodels/detailViewModels'
import {
  fmtCount,
  fmtCoverage,
  fmtDensity,
  fmtMetric,
  fmtPercent,
  NULL_PLACEHOLDER,
} from '../viewmodels/format'
import type { ZoneWindowSnapshot } from '../types/domain'

const state = appStore.state
const zones = ref<string[]>([])
const snapshot = ref<ZoneWindowSnapshot | null>(null)

async function load() {
  snapshot.value = null // 先清空，不残留
  zones.value = []
  const sid = state.currentSessionId
  if (!sid) return
  zones.value = await appStore.provider.listZones(sid)
  const zid = state.currentZoneId ?? zones.value[0] ?? null
  if (zid) {
    snapshot.value = await appStore.provider.latestSnapshot(sid, zid)
    appStore.selectZone(zid)
  }
}

watch(() => [state.currentSessionId, state.currentZoneId] as const, load, { immediate: true })

const model = computed(() => (snapshot.value ? buildZoneDetail(snapshot.value) : null))

function fmtByDim(dimId: string, raw: number | null): string {
  if (raw === null) return NULL_PLACEHOLDER
  if (dimId === 'D4') return fmtPercent(raw)
  return fmtMetric(raw)
}
</script>

<template>
  <h1 class="page-title">区域详情</h1>
  <p class="page-sub">单区域最新窗口 · 候选指标仅展示，不构成任何综合评分</p>

  <div class="toolbar">
    <label for="zone-select">区域</label>
    <select
      id="zone-select"
      :value="state.currentZoneId ?? ''"
      @change="appStore.selectZone(($event.target as HTMLSelectElement).value)"
    >
      <option v-for="z in zones" :key="z" :value="z">区域 {{ z }}</option>
    </select>
  </div>

  <div v-if="!model" class="empty-state">正在加载…</div>

  <template v-else>
    <div class="card" style="margin-bottom: 12px">
      <div style="display: flex; gap: 12px; align-items: center; flex-wrap: wrap">
        <span class="card-title" style="margin: 0">三元组：{{ model.triple }}</span>
        <StatusBadge :status="model.status" />
      </div>
      <p v-if="model.statusReason" class="note" style="margin: 8px 0 0">{{ model.statusReason }}</p>
      <p class="note" style="margin: 8px 0 0">
        结果生成时间：{{ model.generatedAt }} · 末次观测时间：{{ model.lastObservedAt }} ·
        服务连接：{{ state.demo.serviceStatusLabel }}
      </p>
      <div class="grid grid-kpi" style="margin-top: 12px">
        <div>
          <div class="kpi-label">人数</div>
          <div class="kpi-value mono">{{ fmtCount(model.headcount) }}</div>
        </div>
        <div>
          <div class="kpi-label">区域面积（m²）</div>
          <div class="kpi-value mono">{{ fmtCount(model.areaM2) }}</div>
        </div>
        <div>
          <div class="kpi-label">峰值密度（D1）</div>
          <div class="kpi-value mono">{{ fmtDensity(model.peakDensity) }}</div>
        </div>
        <div>
          <div class="kpi-label">有效帧覆盖</div>
          <div class="kpi-value mono">{{ fmtCoverage(model.frameCoverage) }}</div>
        </div>
      </div>
    </div>

    <div class="card" style="margin-bottom: 12px">
      <div class="card-title">候选指标（原始值 V / 参与分值 V_score 分列）</div>
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>维度</th>
              <th>原始值 V</th>
              <th>V_score</th>
              <th>说明</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="mm in model.metrics" :key="mm.dimId">
              <td>
                {{ mm.label }}
                <span v-if="mm.inApplicableSet" class="badge ok" style="margin-left: 6px">适用集合 A</span>
                <span v-if="mm.degraded" class="badge not_evaluable" style="margin-left: 6px">degraded</span>
                <span v-if="mm.pendingIntegration" class="badge no_data" style="margin-left: 6px">接线 pending</span>
              </td>
              <td class="mono">{{ fmtByDim(mm.dimId, mm.valueRaw) }}{{ mm.unit ? ' ' + mm.unit : '' }}</td>
              <td class="mono">{{ mm.valueScore === null ? NULL_PLACEHOLDER : mm.valueScore.toFixed(3) }}</td>
              <td class="note">
                <template v-if="mm.pendingIntegration && mm.valueRaw === null">待集成占位：adapter / M3 接线完成后才会有数值，本原型不产生任何值。</template>
                <template v-else-if="mm.pendingIntegration">展示值来自独立离线统计产物，adapter / M3 接线 pending。</template>
                <template v-else-if="mm.degraded">降级值仅展示，不自动获得有效评分资格（不进入 V）。</template>
                <template v-else-if="mm.valueScore !== null">候选归一化分值，非正式评分。</template>
                <template v-else>诊断用途，不参与候选分值。</template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="note" style="margin: 10px 0 0">{{ model.coverageInfo }}</p>
      <p v-if="model.keyDims.length" class="note" style="margin: 4px 0 0">
        关键域（D8 诊断）：{{ model.keyDims.join('、') }}
      </p>
    </div>

    <p v-if="model.humanReview" class="human-review" role="note">
      人工核查提示（独立于等级）：{{ model.humanReview.reason }}
    </p>
    <p v-else-if="model.humanReviewNote" class="note" role="note">{{ model.humanReviewNote }}</p>
    <p v-else class="note" role="note">
      无人工核查提示：无已核验证据时不产生提示（提示独立于 level，不得由候选分数自行触发）。
    </p>
  </template>
</template>

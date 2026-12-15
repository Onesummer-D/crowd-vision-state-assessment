<script setup lang="ts">
/**
 * 质量诊断页（P0）：数据质量、设备故障、排除留痕与双资格分层。
 * 质量 / 设备故障 / 人群状态三者独立表达；not_evaluable 不渲染为正常 0 分。
 */
import { computed, ref, watch } from 'vue'
import { appStore } from '../state/appStore'
import { buildQualityView } from '../viewmodels/detailViewModels'
import type { QualityReport } from '../types/domain'

const state = appStore.state
const report = ref<QualityReport | null>(null)

async function load() {
  report.value = null
  const sid = state.currentSessionId
  if (!sid) return
  report.value = await appStore.provider.qualityReport(sid)
}

watch(() => state.currentSessionId, load, { immediate: true })

const model = computed(() => (report.value ? buildQualityView(report.value) : null))

const SEVERITY_LABEL: Record<string, string> = {
  critical: '严重',
  warning: '警告',
  info: '提示',
}
</script>

<template>
  <h1 class="page-title">质量诊断</h1>
  <p class="page-sub">
    数据质量与设备故障独立展示 · 排除窗口留痕 · 与任何人群状态评级无关
  </p>

  <div v-if="!model" class="empty-state">正在加载…</div>

  <template v-else>
    <div class="grid grid-2" style="margin-bottom: 12px">
      <div class="card">
        <div class="card-title">双资格分层（会话 {{ model.sessionId }}）</div>
        <p style="margin: 4px 0; font-size: 15px">
          适用窗口 <strong class="mono">{{ model.applicableWindowCount }}</strong> ·
          被排除窗口 <strong class="mono">{{ model.excludedWindowCount }}</strong>
        </p>
        <p class="note">
          被排除窗口仅留痕展示，不参与候选分值；分层为质量语义，非人群等级。
        </p>
      </div>
      <div class="card">
        <div class="card-title">设备故障（独立类别）</div>
        <p v-if="model.deviceFaults.length === 0" class="note">本窗口无设备故障记录。</p>
        <p v-for="f in model.deviceFaults" :key="f.code + f.zoneId" style="margin: 6px 0">
          <span class="badge fault" style="margin-right: 6px">区域 {{ f.zoneId }}</span>
          {{ f.message }}
        </p>
      </div>
    </div>

    <div class="card">
      <div class="card-title">质量问题清单（生成时间 {{ model.generatedAt }}）</div>
      <div class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th>区域</th>
              <th>级别</th>
              <th>问题</th>
              <th>排除留痕</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="i in model.issues" :key="i.code + i.zoneId">
              <td>{{ i.zoneId }}</td>
              <td>
                <span
                  class="badge"
                  :class="i.severity === 'critical' ? 'fault' : i.severity === 'warning' ? 'not_evaluable' : 'no_data'"
                  >{{ SEVERITY_LABEL[i.severity] }}</span
                >
              </td>
              <td>
                {{ i.message }}
                <div class="note" style="margin-top: 2px">code: {{ i.code }}</div>
              </td>
              <td class="note">{{ i.exclusionReason ?? '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="note" style="margin: 10px 0 0">
        说明：not_evaluable / no_data / fault 窗口的原始观测（如有）可展示，但不产生候选分值，更不渲染为正常 0 分。
      </p>
    </div>
  </template>
</template>

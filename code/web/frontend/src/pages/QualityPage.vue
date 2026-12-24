<script setup lang="ts">
/**
 * 质量诊断页（P0.3 整改版）：问题行可展开（原因/影响/排除留痕），支持定位到区域；
 * 设备故障 / 标定质量 / 接线信息分独立类别，均不冒充人群异常证据。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { appStore } from '../state/appStore'
import { buildQualityView } from '../viewmodels/detailViewModels'
import type { QualityReport } from '../types/domain'

const state = appStore.state
const guard = appStore.createRequestGuard()
const report = ref<QualityReport | null>(null)
const loadState = ref<'loading' | 'ready' | 'error'>('loading')
const loadError = ref<string | null>(null)
const expanded = ref<Set<string>>(new Set())

async function load() {
  const gen = guard.begin()
  report.value = null
  loadError.value = null
  loadState.value = 'loading'
  const sid = state.currentSessionId
  if (!sid) {
    loadState.value = 'ready'
    return
  }
  try {
    const r = await appStore.provider.qualityReport(sid)
    if (guard.isStale(gen)) return
    report.value = r
    loadState.value = 'ready'
  } catch (e) {
    if (guard.isStale(gen)) return
    loadError.value = e instanceof Error ? e.message : String(e)
    loadState.value = 'error'
  }
}

watch(() => [state.currentSessionId, state.currentScopeId] as const, () => void load(), { immediate: true })

/** 路由离开：使未完成的旧请求失效 */
onBeforeUnmount(() => {
  guard.begin()
})

const model = computed(() => (report.value ? buildQualityView(report.value) : null))

const SEVERITY_LABEL: Record<string, string> = {
  critical: '严重',
  warning: '警告',
  info: '提示',
}

function toggle(code: string, zoneId: string) {
  const key = `${zoneId}/${code}`
  const next = new Set(expanded.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expanded.value = next
}

function isExpanded(code: string, zoneId: string) {
  return expanded.value.has(`${zoneId}/${code}`)
}
</script>

<template>
  <h1 class="page-title">质量诊断</h1>
  <p class="page-sub">数据质量与设备故障独立展示 · 排除窗口留痕 · 与人群状态评级无关</p>

  <div v-if="loadState === 'error'" class="empty-state" role="alert">加载失败：{{ loadError }}</div>
  <div v-else-if="loadState === 'loading'" class="empty-state">正在加载…</div>

  <template v-else-if="model">
    <div class="grid grid-3" style="margin-bottom: 12px">
      <div class="card">
        <div class="card-title">窗口数据状态分层（会话 {{ model.sessionId }}）</div>
        <p style="margin: 4px 0; font-size: 15px">
          status=ok <strong class="mono">{{ model.okWindowCount }}</strong> · 其他状态
          <strong class="mono">{{ model.otherWindowCount }}</strong>
        </p>
        <p class="note">status=ok 仅表示数据状态正常窗口数，不等于适用窗口或有效评分窗口；分层为质量语义，非人群等级。</p>
      </div>
      <div class="card">
        <div class="card-title">设备故障（独立类别）</div>
        <p v-if="model.deviceFaults.length === 0" class="note">本窗口无设备故障记录。</p>
        <p v-for="f in model.deviceFaults" :key="f.code + f.zoneId" style="margin: 6px 0">
          <span class="badge fault" style="margin-right: 6px">区域 {{ f.zoneId }}</span>
          {{ f.message }}
        </p>
      </div>
      <div class="card">
        <div class="card-title">标定质量（独立类别）</div>
        <p v-if="model.calibrationIssues.length === 0" class="note">本窗口无标定问题。</p>
        <p v-for="f in model.calibrationIssues" :key="f.code + f.zoneId" style="margin: 6px 0">
          <span class="badge not_evaluable" style="margin-right: 6px">区域 {{ f.zoneId }}</span>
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
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="i in model.issues" :key="i.code + i.zoneId">
              <tr>
                <td>{{ i.zoneId }}</td>
                <td>
                  <span
                    class="badge"
                    :class="i.severity === 'critical' ? 'fault' : i.severity === 'warning' ? 'not_evaluable' : 'no_data'"
                    >{{ SEVERITY_LABEL[i.severity] }}</span
                  >
                </td>
                <td>{{ i.message }}</td>
                <td>
                  <button class="btn" type="button" @click="toggle(i.code, i.zoneId)">
                    {{ isExpanded(i.code, i.zoneId) ? '收起' : '展开' }}
                  </button>
                </td>
              </tr>
              <tr v-if="isExpanded(i.code, i.zoneId)">
                <td colspan="4" class="note" style="background: var(--gray-bg)">
                  <p style="margin: 2px 0">code：{{ i.code }}</p>
                  <p style="margin: 2px 0">影响范围：{{ i.impact }}</p>
                  <p style="margin: 2px 0">排除留痕：{{ i.exclusionReason ?? '—（不进入候选分值集合的说明见影响范围）' }}</p>
                  <p style="margin: 2px 0">
                    <router-link :to="`/zone?session=${model.sessionId}&zone=${i.zoneId}`">
                      定位到区域 {{ i.zoneId }} ›
                    </router-link>
                  </p>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <p class="note" style="margin: 10px 0 0">
        说明：质量问题与人群状态相互独立，不构成任何人群异常证据；not_evaluable / no_data / fault
        窗口的独立可靠原始观测可展示，但不产生候选分值，更不渲染为正常 0 分。
      </p>
    </div>
  </template>
</template>

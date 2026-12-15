<script setup lang="ts">
/**
 * 人数历史趋势图（ECharts）。
 * 纪律：缺失窗口（null）留断点（connectNulls=false），禁止填零；
 * 真实 0 值照常落点。图表仅在客户端渲染，无外部资源。
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import type { TrendModel } from '../viewmodels/detailViewModels'

const props = defineProps<{ trend: TrendModel; title: string }>()

const el = ref<HTMLDivElement | null>(null)
let chart: echarts.ECharts | null = null

function render() {
  if (!el.value) return
  if (!chart) chart = echarts.init(el.value)
  chart.setOption({
    animation: false,
    grid: { left: 44, right: 16, top: 30, bottom: 28 },
    tooltip: {
      trigger: 'axis',
      formatter: (params: unknown) => {
        const arr = params as Array<{ dataIndex: number }>
        const i = arr[0]?.dataIndex ?? 0
        const v = props.trend.headcounts[i]
        const gap = v === null ? `（${props.trend.statuses[i] === 'no_data' ? '无数据' : props.trend.statuses[i] === 'fault' ? '故障' : '缺失'}，留断点）` : ''
        return `${props.trend.labels[i]} · 窗口 ${props.trend.windowIds[i]}<br/>人数：${v === null ? '—' : v}${gap}`
      },
    },
    xAxis: {
      type: 'category',
      data: props.trend.labels,
      axisLabel: { fontSize: 11 },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      axisLabel: { fontSize: 11 },
      name: '人数',
    },
    series: [
      {
        name: '人数',
        type: 'line',
        data: props.trend.headcounts,
        connectNulls: false,
        showSymbol: true,
        symbolSize: 6,
        lineStyle: { width: 2, color: '#2b5fc7' },
        itemStyle: { color: '#2b5fc7' },
      },
    ],
  })
}

function onResize() {
  chart?.resize()
}

onMounted(() => {
  render()
  window.addEventListener('resize', onResize)
})

watch(() => props.trend, render, { deep: true })

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  chart?.dispose()
  chart = null
})
</script>

<template>
  <div>
    <div class="card-title">{{ title }}</div>
    <div ref="el" style="width: 100%; height: 240px" role="img" :aria-label="title"></div>
    <p class="note">
      断点 = 缺失/无数据/故障窗口（未填零）；0 为真实观测值。断点 {{ trend.gapWindows }} 个，真实零值窗口 {{ trend.zeroWindows }} 个。
    </p>
  </div>
</template>

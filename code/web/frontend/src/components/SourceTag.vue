<script setup lang="ts">
/**
 * 来源标注：全页面统一的数据来源/运行方式/许可三维标注。
 * 三维度相互独立展示，不合并为单一 mode（终审裁定）。
 */
import { appStore } from '../state/appStore'

const demo = appStore.state.demo
const originLabel = { synthetic: '合成数据 synthetic', authorized: '获授权真实数据 authorized' } as const
const runLabel = { replay: '回放 replay', live: '实时 live' } as const
const purposeLabel = {
  debug: '调试 debug',
  candidate: '候选 candidate',
} as const
</script>

<template>
  <span class="note">
    来源：{{ originLabel[demo.origin] }} · 运行：{{ runLabel[demo.runMode] }} · 用途：{{
      purposeLabel[demo.purpose]
    }}
    · 正式评分许可：{{ demo.formalScoringPermitted ? '已授权' : '未授权' }} ·
    {{ demo.serviceStatusLabel }}
  </span>
</template>

<script setup lang="ts">
/**
 * KPI 卡：数值 + 口径说明。
 * value 为 null 时渲染占位符（如 CSI "—"），绝不渲染 0。
 */
defineProps<{
  label: string
  value: string
  isNull?: boolean
  caliber: string
}>()
</script>

<template>
  <div class="card">
    <div class="kpi-label">{{ label }}</div>
    <div class="kpi-value" :class="{ null: isNull }">{{ value }}</div>
    <div class="kpi-caliber">{{ caliber }}</div>
  </div>
</template>

<script setup lang="ts">
/**
 * 状态徽章：四态（ok / not_evaluable / no_data / fault）颜色 + 文字双编码。
 * fault 为强制第四态；缺省不渲染，调用方必须显式传状态。
 */
import { STATUS_LABEL } from '../viewmodels/overviewViewModel'
import type { ZoneStatus } from '../types/domain'

defineProps<{ status: ZoneStatus }>()
</script>

<template>
  <span class="badge" :class="status" :data-status="status">{{ STATUS_LABEL[status] }}</span>
</template>

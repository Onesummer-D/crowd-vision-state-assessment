<script setup lang="ts">
/**
 * 设备信息页（精简版）：仅静态展示数据来源相关设备信息。
 * W1 无设备管理功能：无控制、无配置、无告警推送。
 */
import { onMounted, ref } from 'vue'
import { appStore } from '../state/appStore'
import type { DeviceInfo } from '../types/domain'

const devices = ref<DeviceInfo[]>([])

onMounted(async () => {
  devices.value = await appStore.provider.devices()
})

const STATUS_LABEL: Record<DeviceInfo['status'], string> = {
  online: '在线',
  offline: '离线',
  unknown: '未知（W1 占位）',
}
</script>

<template>
  <h1 class="page-title">设备信息</h1>
  <p class="page-sub">精简只读视图 · 无设备管理功能 · v0.3 无设备信息来源，列表为空/未知，不凭服务可连接宣称设备正常</p>

  <div class="card">
    <div class="table-wrap">
      <table class="data">
        <thead>
          <tr>
            <th>设备</th>
            <th>角色</th>
            <th>型号</th>
            <th>状态</th>
            <th>说明</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="devices.length === 0">
            <td colspan="5" class="note">无设备信息来源（v0.3 未定义设备端点）：显示为空，不代表设备离线或正常</td>
          </tr>
          <tr v-for="d in devices" :key="d.deviceId">
            <td class="mono">{{ d.deviceId }}</td>
            <td>{{ d.role }}</td>
            <td>{{ d.model }}</td>
            <td>
              <span
                class="badge"
                :class="d.status === 'online' ? 'ok' : d.status === 'offline' ? 'fault' : 'no_data'"
                >{{ STATUS_LABEL[d.status] }}</span
              >
            </td>
            <td class="note">{{ d.note }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="note" style="margin: 10px 0 0">
      RK3588 为规划部署目标；实时设备接入属 W2+ 范围，本页仅说明数据链路与部署规划。
    </p>
  </div>
</template>

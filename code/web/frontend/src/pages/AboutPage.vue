<script setup lang="ts">
/**
 * 关于页：原型边界、数据来源三维声明、语义纪律说明。
 */
import { appStore } from '../state/appStore'

const state = appStore.state
</script>

<template>
  <h1 class="page-title">关于本原型</h1>
  <p class="page-sub">研究原型边界与数据语义声明</p>

  <div class="grid grid-2">
    <div class="card">
      <div class="card-title">原型定位</div>
      <p style="font-size: 13px; margin: 6px 0">
        本应用是《面向快速部署场景的人群视觉感知与状态评估系统》的本地监测工作台静态原型（W1），
        用于研究观察、中期答辩与结项演示的界面走查。
      </p>
      <p style="font-size: 13px; margin: 6px 0">
        当前正式 CSI 与人群等级未启用：所有窗口 csi=null、level=null、
        formal_scoring_permitted=false，界面不提供任何模拟综合评分或等级。
      </p>
      <p style="font-size: 13px; margin: 6px 0">
        无自动控制、告警推送、用户管理或事故预测功能；只读观察与质量诊断定位。
      </p>
    </div>
    <div class="card">
      <div class="card-title">数据来源三维声明（相互独立）</div>
      <table class="data">
        <tbody>
          <tr>
            <th>数据来源</th>
            <td>{{ state.demo.origin === 'synthetic' ? '合成数据（synthetic）' : '获授权真实数据' }}</td>
          </tr>
          <tr>
            <th>运行方式</th>
            <td>{{ state.demo.runMode === 'replay' ? '回放（replay）' : '实时（live）' }}</td>
          </tr>
          <tr>
            <th>算法用途及许可</th>
            <td>
              {{
                state.demo.purpose === 'debug'
                  ? '调试（debug）'
                  : state.demo.purpose === 'candidate'
                    ? '候选（candidate）'
                    : '正式评分许可'
              }}
            </td>
          </tr>
          <tr>
            <th>服务状态</th>
            <td>{{ state.demo.serviceStatusLabel }}</td>
          </tr>
        </tbody>
      </table>
      <p class="note" style="margin: 8px 0 0">
        三维独立表达（终审裁定）：例如获授权真实数据可以离线回放，但不等于具备正式评分许可。
      </p>
    </div>
  </div>

  <div class="card" style="margin-top: 12px">
    <div class="card-title">语义纪律</div>
    <ul style="font-size: 13px; margin: 6px 0; padding-left: 20px; line-height: 1.8">
      <li>真实零值与缺失值区分：0 是有效观测，"—" 是缺失。</li>
      <li>数据质量、设备故障、人群状态三者独立表达。</li>
      <li>人工核查提示独立于等级，无已核验证据不出现。</li>
      <li>保留计算精度，仅在展示层控制小数位数。</li>
      <li>区分原始值 V、参与分值 V_score、适用集合 A 与关键域。</li>
      <li>时间新鲜度区分结果生成时间、末次观测时间与服务连接状态。</li>
      <li>四态（可用 / 不可评估 / 暂无数据 / 故障）为服务与评估语义，非人群等级。</li>
    </ul>
  </div>
</template>

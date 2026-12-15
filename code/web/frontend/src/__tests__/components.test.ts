import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import StatusBadge from '../components/StatusBadge.vue'
import KpiCard from '../components/KpiCard.vue'
import type { ZoneStatus } from '../types/domain'

describe('StatusBadge 四态渲染（颜色 + 文字双编码）', () => {
  const cases: Array<[ZoneStatus, string]> = [
    ['ok', '数据可用'],
    ['not_evaluable', '不可评估'],
    ['no_data', '暂无数据'],
    ['fault', '设备故障'],
  ]

  it.each(cases)('status=%s 渲染文字与 data-status', (status, label) => {
    const wrapper = mount(StatusBadge, { props: { status } })
    expect(wrapper.text()).toContain(label)
    expect(wrapper.attributes('data-status')).toBe(status)
    expect(wrapper.classes()).toContain(status)
  })
})

describe('KpiCard null 与 0 渲染', () => {
  it('null 值渲染占位符并标记 null 样式', () => {
    const wrapper = mount(KpiCard, {
      props: { label: 'CSI', value: '—', isNull: true, caliber: '未启用' },
    })
    expect(wrapper.find('.kpi-value').text()).toBe('—')
    expect(wrapper.find('.kpi-value').classes()).toContain('null')
    expect(wrapper.find('.kpi-caliber').text()).toBe('未启用')
  })

  it('真实 0 不套 null 样式', () => {
    const wrapper = mount(KpiCard, {
      props: { label: '人数', value: '0', isNull: false, caliber: '真实零值窗口' },
    })
    expect(wrapper.find('.kpi-value').text()).toBe('0')
    expect(wrapper.find('.kpi-value').classes()).not.toContain('null')
  })
})

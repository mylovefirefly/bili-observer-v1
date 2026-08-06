<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  metric: { type: Object, required: true }, // { key, label, color }
  samples: { type: Array, required: true }
})

const el = ref(null)
let chart = null
let ro = null

function hexToRgba(hex, alpha) {
  const h = hex.replace('#', '')
  const r = parseInt(h.slice(0, 2), 16)
  const g = parseInt(h.slice(2, 4), 16)
  const b = parseInt(h.slice(4, 6), 16)
  return `rgba(${r},${g},${b},${alpha})`
}

function buildOption() {
  const data = props.samples.map((s) => [
    new Date(s.ts).getTime(),
    s[props.metric.key] === null || s[props.metric.key] === undefined ? null : Number(s[props.metric.key])
  ])
  return {
    animation: false,
    backgroundColor: 'transparent',
    grid: { left: 8, right: 8, top: 8, bottom: 22 },
    xAxis: {
      type: 'time',
      axisLine: { lineStyle: { color: '#2a3f4d' } },
      axisTick: { show: false },
      axisLabel: { show: false },
      splitLine: { show: false }
    },
    yAxis: {
      type: 'value',
      axisLabel: { show: false },
      splitLine: { show: false }
    },
    series: [{
      type: 'line',
      data,
      showSymbol: false,
      smooth: true,
      connectNulls: false,
      lineStyle: { width: 2, color: props.metric.color },
      itemStyle: { color: props.metric.color },
      areaStyle: { color: hexToRgba(props.metric.color, 0.14) }
    }]
  }
}

function render() {
  if (!el.value) return
  if (!chart) chart = echarts.init(el.value)
  if (!props.samples.length) {
    chart.clear()
    return
  }
  chart.setOption(buildOption(), true)
}

watch(() => props.samples, render)
watch(() => props.samples.length, render)

onMounted(() => {
  render()
  ro = new ResizeObserver(() => chart && chart.resize())
  ro.observe(el.value)
})

onBeforeUnmount(() => {
  if (ro) ro.disconnect()
  if (chart) { chart.dispose(); chart = null }
})
</script>

<template>
  <div ref="el" class="mini-chart"></div>
</template>

<style scoped>
.mini-chart { width: 100%; height: 120px; }
</style>
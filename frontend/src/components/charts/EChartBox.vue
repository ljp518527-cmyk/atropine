<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import type { EChartsOption } from 'echarts'
import { useSystemStore } from '@/stores/systemStore'

const props = withDefaults(
  defineProps<{
    option: EChartsOption
    height?: string
  }>(),
  {
    height: '260px'
  }
)

const sys = useSystemStore()
const containerRef = ref<HTMLDivElement | null>(null)
let chart: echarts.ECharts | null = null
let ro: ResizeObserver | null = null

function renderChart() {
  if (!containerRef.value) return
  if (!chart) {
    chart = echarts.init(containerRef.value)
  }
  const isDark = sys.theme === 'dark'
  const textColor = isDark ? '#94a3b8' : '#475569'
  const borderColor = isDark ? '#232a36' : '#e2e8f0'
  const bgTooltip = isDark ? '#1b202b' : '#ffffff'
  const fgTooltip = isDark ? '#eef2f6' : '#0f172a'

  const baseTheme: EChartsOption = {
    backgroundColor: 'transparent',
    textStyle: {
      color: textColor,
      fontFamily: 'Inter, -apple-system, BlinkMacSystemFont, "SF Mono", sans-serif',
      fontSize: 11
    },
    tooltip: {
      backgroundColor: bgTooltip,
      borderColor,
      textStyle: { color: fgTooltip, fontSize: 12 }
    },
    legend: {
      textStyle: { color: textColor, fontSize: 11 }
    }
  }

  chart.setOption({ ...baseTheme, ...props.option }, { notMerge: true, lazyUpdate: true })
}

onMounted(() => {
  renderChart()
  if (containerRef.value && typeof ResizeObserver !== 'undefined') {
    ro = new ResizeObserver(() => {
      chart?.resize()
    })
    ro.observe(containerRef.value)
  }
})

watch(
  () => [props.option, sys.theme],
  () => {
    renderChart()
  },
  { deep: true }
)

onBeforeUnmount(() => {
  ro?.disconnect()
  chart?.dispose()
  chart = null
})
</script>

<template>
  <div ref="containerRef" :style="{ width: '100%', height: props.height }"></div>
</template>

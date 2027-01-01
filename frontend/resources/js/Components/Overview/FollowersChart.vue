<script setup>
import { computed, onBeforeUnmount, onMounted, ref, toRaw, watch } from 'vue'
import { BarController, BarElement, CategoryScale, Chart, LinearScale, Tooltip } from 'chart.js'
import useTheme from '@/Composables/useTheme'
import useAppearance from '@/Composables/useAppearance'
import { SERIES_COLORS, day, signed } from './format'

Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip)

const props = defineProps({
  chart: { type: Object, required: true }
})

const canvas = ref(null)
const instance = ref(null)
const theme = useTheme()
const { appearance } = useAppearance()

const series = computed(() =>
  props.chart.series.map((item, index) => ({ ...item, color: SERIES_COLORS[index % SERIES_COLORS.length] }))
)

const draw = (animate = true) => {
  const existing = toRaw(instance.value)
  if (existing) existing.destroy()
  if (!canvas.value) return

  const chrome = theme.getChartChromeColors()
  const tooltipBg = getComputedStyle(document.documentElement).getPropertyValue('--color-primary-800').trim()

  instance.value = new Chart(canvas.value.getContext('2d'), {
    type: 'bar',
    data: {
      labels: props.chart.days.map(day),
      datasets: series.value.map((item) => ({
        label: item.account.name,
        data: item.values,
        backgroundColor: item.color,
        borderRadius: 3,
        borderSkipped: false,
        maxBarThickness: 22
      }))
    },
    options: {
      animation: animate ? undefined : false,
      maintainAspectRatio: false,
      responsive: true,
      interaction: { intersect: false, mode: 'index' },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: tooltipBg,
          padding: 12,
          boxPadding: 4,
          bodySpacing: 6,
          titleMarginBottom: 8,
          footerMarginTop: 8,
          usePointStyle: true,
          filter: (item) => item.raw !== null,
          callbacks: {
            label: (item) => ` ${item.dataset.label}: ${signed(item.raw)}`,
            footer: (items) => {
              const known = items.filter((item) => item.raw !== null)
              return known.length ? `Total: ${signed(known.reduce((sum, item) => sum + item.raw, 0))}` : 'Not counted yet'
            }
          }
        }
      },
      scales: {
        x: {
          stacked: true,
          grid: { display: false },
          ticks: { color: chrome.label, autoSkip: true, maxRotation: 0, maxTicksLimit: 8 }
        },
        y: {
          stacked: true,
          grid: { color: chrome.grid },
          border: { display: false },
          ticks: { color: chrome.label, precision: 0, maxTicksLimit: 5 }
        }
      }
    }
  })
}

onMounted(() => draw(!window.__staleNav))
watch(() => props.chart, () => draw(false), { deep: true })
watch(appearance, () => draw(false))
onBeforeUnmount(() => toRaw(instance.value)?.destroy())
</script>
<template>
  <div>
    <div class="relative h-56">
      <canvas ref="canvas" aria-label="New followers per day, last 30 days" role="img"></canvas>
    </div>
    <div class="mt-s flex flex-wrap gap-xs">
      <span
        v-for="item in series"
        :key="item.account.id"
        class="inline-flex items-center gap-xs rounded-full border border-border px-s py-xxs text-xs"
      >
        <span class="size-2 rounded-full" :style="{ backgroundColor: item.color }"></span>
        {{ item.account.name }}
      </span>
    </div>
  </div>
</template>

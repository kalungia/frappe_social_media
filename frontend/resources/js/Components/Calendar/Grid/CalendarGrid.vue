<script setup>
import { computed, inject } from 'vue'
import { format, getMonth, parseISO } from 'date-fns'
import chunk from 'lodash/chunk'
import CalendarDayCell from '@/Components/Calendar/Grid/CalendarDayCell.vue'
import { viewDays, viewOf, weekdayName } from '@/Components/Calendar/calendarTime'

const props = defineProps({
  type: { type: String, required: true },
  start: { type: String, required: true },
  posts: { type: Array, default: () => [] },
  postingTimes: { type: Object, default: () => ({}) },
  weekStartsOn: { type: Number, default: 1 }
})

const context = inject('calendarContext')
const { dragOver, dragLeave, drop } = inject('calendarDragDrop')

const view = computed(() => viewOf(props.type))
const isMonth = computed(() => props.type === 'month')

const LIMITS = { month: 3, '2weeks': 4 }

const postsByDate = computed(() => {
  const byDate = new Map()

  props.posts.forEach(post => {
    if (!post.scheduled_at?.date) return
    if (!byDate.has(post.scheduled_at.date)) byDate.set(post.scheduled_at.date, [])
    byDate.get(post.scheduled_at.date).push(post)
  })

  byDate.forEach(list => list.sort((a, b) => (a.scheduled_at.time || '').localeCompare(b.scheduled_at.time || '')))

  return byDate
})

const days = computed(() => {
  const month = getMonth(parseISO(props.start))

  return viewDays(props.type, props.start, props.weekStartsOn).map(date => {
    const parsed = parseISO(date)

    return {
      date,
      dayOfMonth: parsed.getDate(),
      isToday: date === context.today.value,
      isOutside: isMonth.value && getMonth(parsed) !== month
    }
  })
})

const rows = computed(() => chunk(days.value, view.value.columns))

const headers = computed(() =>
  rows.value[0].map(day => ({ key: day.date, short: format(parseISO(day.date), 'EEE'), long: format(parseISO(day.date), 'EEEE') }))
)

const timesOf = date => props.postingTimes[weekdayName(date)] || []

const NO_POSTS = []
</script>
<template>
  <div class="flex-1 min-h-0 flex flex-col bg-canvas">
    <div
      class="shrink-0 grid border-b border-border bg-container-neutral/50"
      :style="{ gridTemplateColumns: `repeat(${view.columns}, minmax(0, 1fr))` }"
    >
      <div
        v-for="header in headers"
        :key="header.key"
        class="px-s py-xs text-xs font-semibold uppercase tracking-wide text-fg-neutral-secondary border-e border-border last:border-e-0"
      >
        <span class="hidden lg:inline">{{ type === '4days' ? header.long : header.short }}</span>
        <span class="lg:hidden">{{ header.short }}</span>
      </div>
    </div>

    <div
      class="flex-1 min-h-0 flex flex-col overflow-y-auto scroll-style-thin"
      scroll-region
      data-calendar-grid
      @dragover="dragOver"
      @dragleave="dragLeave"
      @drop="drop"
    >
      <div
        v-for="row in rows"
        :key="row[0].date"
        class="grid flex-[1_0_auto]"
        :class="isMonth ? 'min-h-28' : type === '2weeks' ? 'min-h-56' : 'min-h-full'"
        :style="{ gridTemplateColumns: `repeat(${view.columns}, minmax(0, 1fr))` }"
      >
        <CalendarDayCell
          v-for="day in row"
          :key="day.date"
          :day="day"
          :posts="postsByDate.get(day.date) || NO_POSTS"
          :times="timesOf(day.date)"
          :limit="LIMITS[type] || null"
          :compact="isMonth"
          :wide="type === '4days'"
          :show-published="isMonth"
        />
      </div>
    </div>
  </div>
</template>

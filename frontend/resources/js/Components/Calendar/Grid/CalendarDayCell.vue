<script setup>
import { computed, inject, ref } from 'vue'
import { router } from '@inertiajs/vue3'
import { format, parseISO } from 'date-fns'
import CalendarChip from '@/Components/Calendar/CalendarChip.vue'
import { compactTime, takenSlots, toMinutes } from '@/Components/Calendar/calendarTime'
import CheckIcon from '@/Icons/CheckMini.vue'
import PlusIcon from '@/Icons/PlusMini.vue'

const props = defineProps({
  day: { type: Object, required: true },
  posts: { type: Array, default: () => [] },
  times: { type: Array, default: () => [] },
  limit: { type: Number, default: null },
  compact: { type: Boolean, default: false },
  wide: { type: Boolean, default: false },
  showNumber: { type: Boolean, default: true },
  showPublished: { type: Boolean, default: false }
})

const context = inject('calendarContext')
const { activeSlot, isActiveSlot, isActiveExact, isRefusedSlot } = inject('calendarDragDrop')

const expanded = ref(false)

const isFuture = computed(() => props.day.date >= context.today.value)
const nowTime = computed(() => (props.day.isToday ? context.nowTime.value : null))

const openSlots = computed(() => {
  if (!isFuture.value) return []
  const taken = takenSlots(props.times, props.posts)
  return props.times.filter(time => !taken.has(time) && (!nowTime.value || time > nowTime.value))
})

const published = computed(() => props.posts.filter(post => post.status === 'PUBLISHED').length)

const items = computed(() => {
  const list = [
    ...props.posts.map(post => ({ kind: 'post', time: post.scheduled_at.time, order: 1, post })),
    ...openSlots.value.map(time => ({ kind: 'slot', time, order: 2 }))
  ]

  if (nowTime.value) list.push({ kind: 'now', time: nowTime.value, order: 0 })

  list.sort((a, b) => toMinutes(a.time) - toMinutes(b.time) || a.order - b.order)

  const rows = []
  list.forEach(item => {
    const last = rows[rows.length - 1]
    if (item.kind === 'slot' && last?.kind === 'slots') {
      last.times.push(item.time)
      return
    }
    rows.push(item.kind === 'slot' ? { kind: 'slots', key: `s${item.time}`, times: [item.time] } : { ...item, key: item.kind === 'post' ? item.post.id : 'now' })
  })

  return rows
})

const hiddenCount = computed(() => {
  if (!props.limit || expanded.value) return 0
  return Math.max(0, props.posts.length - props.limit)
})

const visibleItems = computed(() => {
  if (!hiddenCount.value) return items.value
  const visible = []
  let posts = 0
  for (const item of items.value) {
    if (item.kind === 'post') {
      if (posts === props.limit) break
      posts++
    }
    visible.push(item)
  }
  return visible
})

const isDropTarget = computed(() => isActiveSlot(props.day.date) && !activeSlot.value?.exact)
const isRefused = computed(() => isRefusedSlot(props.day.date))

const create = time => {
  router.visit(route('social.posts.create', { schedule_at: `${props.day.date} ${time}` }))
}

const add = () => {
  if (!isFuture.value) return
  const time = openSlots.value[0] || (props.day.isToday ? context.nowTime.value : props.times[0] || '09:00')
  create(time)
}

const numberLabel = computed(() => {
  if (props.compact && props.day.dayOfMonth === 1) return format(parseISO(props.day.date), 'MMM d')
  return props.day.dayOfMonth
})
</script>
<template>
  <div
    :data-drop-date="day.date"
    :data-day="day.date"
    :class="[day.isOutside ? 'bg-container-neutral/60' : 'bg-canvas', { 'cursor-pointer': isFuture }]"
    class="group/day relative flex min-w-0 flex-col border-e border-b border-border"
    @click.self="add"
  >
    <div
      v-if="isDropTarget"
      class="pointer-events-none absolute inset-0 z-10 bg-primary-50/60 outline-2 -outline-offset-2 outline-primary-500"
    />
    <div
      v-else-if="isRefused"
      class="pointer-events-none absolute inset-0 z-10 flex items-end justify-center pb-s bg-container-danger/40 outline-2 -outline-offset-2 outline-border-alert-danger"
    >
      <span class="rounded-full bg-surface px-xs text-xs text-fg-danger shadow-card">In the past</span>
    </div>

    <div v-if="showNumber" class="pointer-events-none flex items-center justify-between px-xs pt-xs">
      <span
        :class="{
          'bg-primary-500 text-primary-context font-semibold': day.isToday,
          'text-fg-neutral-secondary': !day.isToday && (day.isOutside || !isFuture),
          'text-fg-neutral-primary font-medium': !day.isToday && !day.isOutside && isFuture
        }"
        class="inline-flex h-7 min-w-7 items-center justify-center rounded-full px-1.5 text-sm"
        >{{ numberLabel }}</span
      >
      <span
        v-if="showPublished && published && !isFuture"
        class="inline-flex items-center gap-0.5 text-xs font-medium text-fg-success"
        :aria-label="`${published} published`"
      >
        <CheckIcon class="size-3.5!" />{{ published }}
      </span>
      <PlusIcon
        v-else-if="isFuture"
        class="size-4! text-fg-neutral-secondary opacity-0 group-hover/day:opacity-100 transition-opacity"
      />
    </div>

    <div class="relative flex min-h-0 flex-1 flex-col gap-1 p-1" :class="compact ? '' : 'pb-s'" @click.self="add">
      <template v-for="item in visibleItems" :key="item.key">
        <CalendarChip v-if="item.kind === 'post'" :item="item.post" :wide="wide" />

        <div v-else-if="item.kind === 'slots'" class="flex flex-wrap gap-1">
          <button
            v-for="time in item.times"
            :key="time"
            type="button"
            :data-drop-date="day.date"
            :data-drop-time="time"
            data-drop-exact
            data-slot
            :aria-label="`New post, ${day.date} ${time}`"
            :class="
              isActiveExact(day.date, time)
                ? 'border-primary-500 bg-primary-50 text-primary-500 border-solid'
                : 'border-border-medium-neutral text-fg-neutral-secondary hover:border-primary-500 hover:text-primary-500 hover:bg-primary-50/50'
            "
            class="h-6 min-w-11 flex-1 max-w-24 rounded-lg border border-dashed px-1.5 text-xs font-medium tabular-nums transition-colors"
            @click.stop="create(time)"
          >
            {{ compactTime(time, context.timeFormat) }}
          </button>
        </div>

        <div v-else-if="item.kind === 'now'" class="pointer-events-none relative flex items-center py-0.5" data-now-line>
          <span class="-ms-1 size-2 shrink-0 rounded-full bg-marker-now" />
          <span class="h-px flex-1 bg-marker-now" />
          <span class="ms-1 rounded-full bg-marker-now px-1.5 text-[10px] font-semibold leading-4 text-white">Now</span>
        </div>
      </template>

      <button
        v-if="hiddenCount"
        type="button"
        class="self-start rounded-md px-1.5 py-0.5 text-xs font-medium text-fg-neutral-secondary hover:bg-container-neutral hover:text-fg-neutral-primary"
        @click.stop="expanded = true"
      >
        +{{ hiddenCount }} more
      </button>
      <button
        v-else-if="expanded"
        type="button"
        class="self-start rounded-md px-1.5 py-0.5 text-xs font-medium text-fg-neutral-secondary hover:bg-container-neutral"
        @click.stop="expanded = false"
      >
        Show less
      </button>
    </div>
  </div>
</template>

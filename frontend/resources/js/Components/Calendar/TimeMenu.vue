<script setup>
import { computed, ref } from 'vue'
import { Dropdown as VDropdown } from 'floating-vue'
import '@css/overrideVDropdown.css'
import { Link } from '@inertiajs/vue3'
import { dayLabel, longTime, whenLabel } from '@/Components/Calendar/calendarTime'
import ChevronDownIcon from '@/Icons/ChevronDownMini.vue'
import CheckIcon from '@/Icons/CheckMini.vue'
import CalendarIcon from '@/Icons/CalendarMini.vue'

const props = defineProps({
  post: { type: Object, required: true },
  today: { type: String, required: true },
  timeFormat: { type: Number, default: 12 },
  disabled: { type: Boolean, default: false }
})

const emit = defineEmits(['pick', 'pickCustom'])

const shown = ref(false)
const loading = ref(false)
const slots = ref([])
const nextOpen = ref(null)
const abbr = ref('')

const current = computed(() => props.post.scheduled_at || {})

const label = computed(() => whenLabel(current.value.date, current.value.time, props.today, props.timeFormat))

const isCurrent = slot => slot.date === current.value.date && slot.time === current.value.time

const load = () => {
  loading.value = true
  axios
    .get(route('social.calendar.slots'), { params: { count: 9 } })
    .then(({ data }) => {
      slots.value = data.slots
      nextOpen.value = data.next_open
      abbr.value = data.abbr
    })
    .catch(() => (slots.value = []))
    .finally(() => (loading.value = false))
}

const groups = computed(() => {
  const byDay = new Map()

  slots.value.forEach(slot => {
    if (!byDay.has(slot.date)) byDay.set(slot.date, [])
    byDay.get(slot.date).push(slot)
  })

  return [...byDay.entries()].map(([date, items]) => ({ date, label: dayLabel(date, props.today), items }))
})

const currentIsSlot = computed(() => slots.value.some(isCurrent))

const isNextOpen = slot => nextOpen.value && slot.date === nextOpen.value.date && slot.time === nextOpen.value.time

const pick = (slot, hide) => {
  hide()
  if (isCurrent(slot)) return
  emit('pick', { date: slot.date, time: slot.time })
}

const pickCustom = hide => {
  hide()
  emit('pickCustom')
}
</script>
<template>
  <VDropdown
    v-model:shown="shown"
    placement="bottom-start"
    :distance="4"
    :disabled="disabled"
    :overflow-padding="8"
    @apply-show="load"
  >
    <button
      type="button"
      :disabled="disabled"
      class="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2.5 py-1 text-sm font-medium text-fg-neutral-primary hover:bg-container-neutral disabled:cursor-default disabled:hover:bg-surface focus-visible:outline-2 focus-visible:outline-primary-500 transition-colors"
      data-time-chip
    >
      {{ label }}
      <ChevronDownIcon v-if="!disabled" class="size-4! text-fg-neutral-secondary" />
    </button>

    <template #popper="{ hide }">
      <div class="w-64 py-xs text-sm" role="menu" data-time-menu>
        <div class="px-s pb-xxs pt-xxs text-xs font-medium text-fg-neutral-secondary">When</div>

        <button
          v-if="current.date && !currentIsSlot"
          type="button"
          role="menuitem"
          class="w-full flex items-center justify-between px-s py-1.5 text-left hover:bg-container-neutral"
          @click="hide()"
        >
          <span>{{ whenLabel(current.date, current.time, today, timeFormat) }}</span>
          <CheckIcon class="size-4! text-primary-500" />
        </button>

        <div v-if="loading && !slots.length" class="px-s py-s text-fg-neutral-secondary">Loading times…</div>

        <div v-for="group in groups" :key="group.date" class="mt-xxs">
          <div class="px-s pt-xs pb-xxs text-xs font-semibold text-fg-neutral-primary">{{ group.label }}</div>
          <button
            v-for="slot in group.items"
            :key="slot.time"
            type="button"
            role="menuitem"
            :data-slot="`${slot.date} ${slot.time}`"
            class="w-full flex items-center justify-between gap-s px-s py-1.5 text-left hover:bg-container-neutral focus-visible:bg-container-neutral focus:outline-hidden"
            :class="{ 'text-fg-neutral-secondary': slot.taken && !isCurrent(slot) }"
            @click="pick(slot, hide)"
          >
            <span>{{ longTime(slot.time, timeFormat) }}</span>
            <CheckIcon v-if="isCurrent(slot)" class="size-4! text-primary-500" />
            <span v-else-if="isNextOpen(slot)" class="text-xs font-medium text-primary-500">Next open time</span>
            <span v-else-if="slot.taken" class="text-xs">Has a post</span>
          </button>
        </div>

        <div class="my-xs border-t border-border" />

        <button
          type="button"
          role="menuitem"
          class="w-full flex items-center gap-xs px-s py-1.5 text-left hover:bg-container-neutral"
          @click="pickCustom(hide)"
        >
          <CalendarIcon class="size-4! text-fg-neutral-secondary" />
          Pick a time…
        </button>

        <div class="mt-xs border-t border-border px-s pt-xs text-xs text-fg-neutral-secondary">
          Times are {{ abbr || $page.props.social.settings.timezone }} ·
          <Link :href="`${route('social.settings.index')}#posting-times`" class="text-primary-500 hover:underline">Change</Link>
        </div>
      </div>
    </template>
  </VDropdown>
</template>

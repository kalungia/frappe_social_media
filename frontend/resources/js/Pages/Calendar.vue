<script setup>
import { computed, onMounted, provide, ref, watch } from 'vue'
import { Head, router } from '@inertiajs/vue3'
import { format } from 'date-fns'
import { cloneDeep, pickBy, throttle } from 'lodash'
import { Dropdown as VDropdown } from 'floating-vue'
import '@css/overrideVDropdown.css'
import useSettings from '@/Composables/useSettings'
import useCalendarDragDrop from '@/Composables/useCalendarDragDrop'
import useCalendarToday from '@/Composables/useCalendarToday'
import CalendarGrid from '@/Components/Calendar/Grid/CalendarGrid.vue'
import DraftsPanel from '@/Components/Calendar/DraftsPanel.vue'
import PostsFilter from '@/Components/Post/PostsFilter.vue'
import PostsViewTabs from '@/Components/Post/PostsViewTabs.vue'
import PageHeader from '@/Components/DataDisplay/PageHeader.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import { VIEWS, rangeLabel, shiftStart, viewDays, viewOf } from '@/Components/Calendar/calendarTime'
import ChevronLeftIcon from '@/Icons/ChevronLeftMini.vue'
import ChevronRightIcon from '@/Icons/ChevronRightMini.vue'
import ChevronDownIcon from '@/Icons/ChevronDownMini.vue'
import CheckIcon from '@/Icons/CheckMini.vue'
import PlusIcon from '@/Icons/PlusMini.vue'

const props = defineProps({
  posts: { required: true, type: Object },
  type: { required: true, type: String },
  selected_date: { required: true, type: [String, Date] },
  filter: { type: Object, default: () => ({}) },
  posting_times: { type: Object, default: () => ({}) },
  drafts_count: { type: Number, default: 0 },
  drafts: { type: Object, default: null }
})

const STORAGE_KEY = 'social-calendar-view'

const { timeZone, timeFormat, weekStartsOn } = useSettings()
const { now, today } = useCalendarToday(() => timeZone)

const type = ref(viewOf(props.type).value)
const start = ref(String(props.selected_date))

const filter = ref({
  keyword: props.filter.keyword,
  status: props.filter.status,
  tags: props.filter.tags,
  accounts: props.filter.accounts
})

provide('calendarType', type)
provide('calendarFilter', filter)
provide('calendarDragDrop', useCalendarDragDrop(timeZone))
provide('calendarContext', {
  today,
  nowTime: computed(() => format(now.value, 'HH:mm')),
  timeFormat: Number(timeFormat) || 12
})

const label = computed(() => rangeLabel(type.value, start.value, today.value))
const showsToday = computed(() => viewDays(type.value, start.value, weekStartsOn).includes(today.value))

const fetchPosts = () => {
  const url = route('social.calendar', { date: start.value, type: type.value, ...pickBy(filter.value) })

  router.get(url, {}, {
    preserveState: true,
    preserveScroll: true,
    only: ['posts', 'drafts_count'],
    onSuccess: () => window.history.replaceState(window.history.state, '', url)
  })
}

const fetchThrottled = throttle(fetchPosts, 300)

const go = direction => {
  start.value = shiftStart(type.value, start.value, direction)
  fetchThrottled()
}

const goToday = () => {
  start.value = today.value
  fetchPosts()
}

const choose = (value, hide) => {
  hide?.()
  if (value === type.value) return
  if (value !== 'month' && showsToday.value) start.value = today.value
  type.value = value
  localStorage.setItem(STORAGE_KEY, value)
  fetchPosts()
}

watch(
  () => cloneDeep(filter.value),
  throttle(fetchPosts, 300)
)

onMounted(() => {
  const segments = window.location.pathname.split('/').filter(Boolean)
  const saved = localStorage.getItem(STORAGE_KEY)

  if (!VIEWS.some(view => segments.includes(view.value)) && saved && saved !== type.value && VIEWS.some(view => view.value === saved)) {
    choose(saved)
  } else {
    localStorage.setItem(STORAGE_KEY, type.value)
  }
})
</script>
<template>
  <Head title="Calendar" />

  <PageHeader title="Posts">
    <template #afterTitle>
      <PostsViewTabs active="calendar" />
    </template>
  </PageHeader>

  <div class="flex-1 min-h-0 flex flex-col bg-canvas">
    <div
      class="shrink-0 px-base min-h-nav py-xs flex flex-wrap items-center justify-between gap-s bg-container-neutral border-b border-border inset-shadow-highlight"
    >
      <div class="min-w-0 flex items-center gap-xs">
        <div class="flex items-center">
          <button
            type="button"
            aria-label="Previous"
            class="inline-flex size-8 items-center justify-center rounded-full text-fg-neutral-secondary hover:bg-surface hover:text-fg-neutral-primary"
            data-nav="prev"
            @click="go(-1)"
          >
            <ChevronLeftIcon />
          </button>
          <button
            type="button"
            aria-label="Next"
            class="inline-flex size-8 items-center justify-center rounded-full text-fg-neutral-secondary hover:bg-surface hover:text-fg-neutral-primary"
            data-nav="next"
            @click="go(1)"
          >
            <ChevronRightIcon />
          </button>
        </div>
        <h2 class="truncate text-base font-semibold text-fg-neutral-primary" data-range-label>{{ label }}</h2>
        <button
          v-if="!showsToday"
          type="button"
          class="ms-xs rounded-full border border-border bg-surface px-2.5 py-0.5 text-xs font-medium text-fg-neutral-primary hover:bg-container-neutral"
          @click="goToday"
        >
          Today
        </button>
      </div>

      <div class="min-w-0 flex items-center gap-xs">
        <PostsFilter v-model="filter" />

        <VDropdown placement="bottom-end" :distance="6">
          <button
            type="button"
            class="inline-flex h-8 items-center gap-1 rounded-lg border border-border bg-surface px-2.5 text-sm font-medium text-fg-neutral-primary hover:bg-container-neutral focus-visible:outline-2 focus-visible:outline-primary-500"
            data-view-button
          >
            {{ viewOf(type).label }}
            <ChevronDownIcon class="size-4! text-fg-neutral-secondary" />
          </button>
          <template #popper="{ hide }">
            <div class="w-40 py-xs" role="menu" data-view-menu>
              <button
                v-for="view in VIEWS"
                :key="view.value"
                type="button"
                role="menuitemradio"
                :aria-checked="view.value === type"
                class="w-full flex items-center justify-between px-s py-1.5 text-left text-sm hover:bg-container-neutral"
                @click="choose(view.value, hide)"
              >
                {{ view.label }}
                <CheckIcon v-if="view.value === type" class="size-4! text-primary-500" />
              </button>
            </div>
          </template>
        </VDropdown>

        <DraftsPanel :count="drafts_count" :drafts="drafts" :today="today" :time-format="Number(timeFormat) || 12" />

        <PrimaryButton size="sm" :href="route('social.posts.create')">
          <template #icon><PlusIcon /></template>
          New
        </PrimaryButton>
      </div>
    </div>

    <CalendarGrid
      :type="type"
      :start="start"
      :posts="posts.data"
      :posting-times="posting_times"
      :week-starts-on="weekStartsOn"
    />
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { Head, router } from '@inertiajs/vue3'
import { cloneDeep, pickBy, throttle } from 'lodash'
import { format, parseISO } from 'date-fns'
import PageHeader from '@/Components/DataDisplay/PageHeader.vue'
import PostsViewTabs from '@/Components/Post/PostsViewTabs.vue'
import PostsFilter from '@/Components/Post/PostsFilter.vue'
import PostItem from '@/Components/Post/PostItem.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import NoResult from '@/Components/Util/NoResult.vue'
import { dayLabel } from '@/Components/Calendar/calendarTime'
import PlusIcon from '@/Icons/PlusMini.vue'

const props = defineProps({
  posts: { type: Object, required: true },
  filter: { type: Object, default: () => ({}) },
  today: { type: String, required: true }
})

const filter = ref({
  keyword: props.filter.keyword,
  status: props.filter.status,
  tags: props.filter.tags,
  accounts: props.filter.accounts
})

watch(
  () => cloneDeep(filter.value),
  throttle(() => {
    router.get(route('social.posts.timeline'), pickBy(filter.value), { preserveState: true, only: ['posts', 'filter'] })
  }, 300)
)

const days = computed(() => {
  const byDay = new Map()

  props.posts.data.forEach(post => {
    const date = post.scheduled_at?.date
    if (!date) return
    if (!byDay.has(date)) byDay.set(date, [])
    byDay.get(date).push(post)
  })

  return [...byDay.entries()].map(([date, posts]) => ({
    date,
    label: dayLabel(date, props.today),
    full: format(parseISO(date), 'EEEE, MMMM d'),
    posts,
    isPast: date < props.today
  }))
})

const firstUpcoming = computed(() => days.value.find(day => !day.isPast)?.date || null)

const list = ref(null)

onMounted(async () => {
  await nextTick()
  const marker = list.value?.querySelector('[data-timeline-now]')
  if (marker) list.value.scrollTop = Math.max(0, marker.offsetTop - 16)
})

const openPost = item => router.visit(route('social.posts.edit', { post: item.id }))
</script>
<template>
  <Head title="Timeline" />

  <div class="flex flex-col flex-1 min-h-0">
    <PageHeader title="Posts">
      <template #afterTitle>
        <PostsViewTabs active="timeline" />
      </template>
    </PageHeader>

    <div
      class="relative shrink-0 px-base h-nav flex items-center justify-between gap-s bg-container-neutral border-b border-border inset-shadow-highlight"
    >
      <h2 class="truncate text-base font-semibold">Recent and upcoming</h2>
      <div class="flex items-center gap-xs">
        <PostsFilter v-model="filter" />
        <PrimaryButton size="sm" :href="route('social.posts.create')">
          <template #icon><PlusIcon /></template>
          New
        </PrimaryButton>
      </div>
    </div>

    <div ref="list" class="relative flex-1 min-h-0 overflow-auto bg-canvas">
      <template v-for="day in days" :key="day.date">
        <div
          v-if="day.date === firstUpcoming"
          data-timeline-now
          class="sticky start-0 flex items-center gap-xs px-base py-xs"
        >
          <span class="size-2 rounded-full bg-marker-now" />
          <span class="h-px flex-1 bg-marker-now" />
          <span class="rounded-full bg-marker-now px-2 text-[11px] font-semibold leading-5 text-white">Now</span>
        </div>

        <section :data-timeline-day="day.date">
          <h3
            class="sticky top-0 z-30 w-full flex items-baseline gap-xs px-base py-xs bg-container-neutral-solid border-y border-border text-sm"
          >
            <span class="font-semibold" :class="day.isPast ? 'text-fg-neutral-secondary' : 'text-fg-neutral-primary'">{{ day.label }}</span>
            <span v-if="day.label !== day.full" class="text-xs text-fg-neutral-secondary">{{ day.full }}</span>
            <span class="ms-auto text-xs text-fg-neutral-secondary">{{ day.posts.length }} post{{ day.posts.length > 1 ? 's' : '' }}</span>
          </h3>
          <ul role="list" class="divide-y divide-border">
            <PostItem v-for="item in day.posts" :key="item.id" :item="item" :filter="posts.filter" @open="openPost(item)" />
          </ul>
        </section>
      </template>

      <div
        v-if="days.length && !firstUpcoming"
        data-timeline-now
        class="flex items-center gap-xs px-base py-s"
      >
        <span class="size-2 rounded-full bg-marker-now" />
        <span class="h-px flex-1 bg-marker-now" />
        <span class="rounded-full bg-marker-now px-2 text-[11px] font-semibold leading-5 text-white">Now</span>
      </div>

      <NoResult v-if="!days.length" :with-padding="true">No posts in the last two weeks or the next two months.</NoResult>
    </div>
  </div>
</template>

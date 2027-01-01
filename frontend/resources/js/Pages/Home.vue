<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Deferred, Head, router, usePage } from '@inertiajs/vue3'
import { initSocket } from '../../../src/socket'
import PageHeader from '@/Components/DataDisplay/PageHeader.vue'
import AttentionBar from '@/Components/Widgets/AttentionBar.vue'
import ContentRunway from '@/Components/Widgets/ContentRunway.vue'
import ScheduleTimeline from '@/Components/Widgets/ScheduleTimeline.vue'
import WidgetSkeleton from '@/Components/Widgets/WidgetSkeleton.vue'
import ConsistencySection from '@/Components/Overview/ConsistencySection.vue'
import AiSetupHint from '@/Components/AI/AiSetupHint.vue'
import AskBar from '@/Components/AI/AskBar.vue'
import FollowersSection from '@/Components/Overview/FollowersSection.vue'
import ReachSection from '@/Components/Overview/ReachSection.vue'
import PostsTable from '@/Components/Overview/PostsTable.vue'
import ArrowPathIcon from '@/Icons/ArrowPathMini.vue'
import useNotifications from '@/Composables/useNotifications'

const props = defineProps({
  overview: { type: Object, default: null },
  posts: { type: Object, default: null },
  updating: { type: Boolean, default: false },
  attention: { type: Object, default: null },
  timeline: { type: Object, default: null },
  runway: { type: Object, default: null },
  consistency: { type: Object, default: null }
})

const page = usePage()
const { notify } = useNotifications()

const greeting = computed(() => {
  const hour = new Date().getHours()
  const part = hour < 5 ? 'evening' : hour < 12 ? 'morning' : hour < 18 ? 'afternoon' : 'evening'
  const first = (page.props.auth?.user?.name || '').trim().split(/\s+/)[0]
  return `Good ${part}${first ? `, ${first}` : ''}`
})

const busy = ref(props.updating)
watch(() => props.updating, (value) => (busy.value = value))

const update = () => {
  busy.value = true
  axios.post(route('social.overview.update')).catch(() => {
    busy.value = false
    notify('error', 'The update could not start.')
  })
}

const refresh = () => {
  router.reload({ only: ['overview', 'posts', 'updating', 'attention', 'consistency'], onFinish: () => (busy.value = false) })
}

let socket = null
onMounted(() => {
  socket = initSocket()
  socket?.on('social_media_overview_updated', refresh)
})
onBeforeUnmount(() => socket?.off('social_media_overview_updated', refresh))
</script>
<template>
  <Head title="Overview" />

  <div class="w-full mx-auto flex min-h-full flex-col">
    <PageHeader title="Overview">
      <button
        type="button"
        :disabled="busy"
        class="inline-flex h-8 items-center gap-xs rounded-default px-s text-sm text-fg-neutral-secondary hover:bg-container-neutral hover:text-fg-neutral-primary disabled:cursor-default disabled:hover:bg-transparent"
        :aria-label="busy ? 'Updating' : 'Update the numbers now'"
        @click="update"
      >
        <ArrowPathIcon class="size-4" :class="{ 'animate-spin': busy }" />
        {{ busy ? 'Updating…' : 'Update' }}
      </button>
    </PageHeader>

    <div class="w-full max-w-6xl mx-auto row-px row-py flex flex-col gap-l">
      <div class="flex flex-col gap-s">
        <h2 class="text-2xl font-semibold tracking-tight">{{ greeting }}</h2>

        <AiSetupHint v-if="!$page.props.ai.enabled" :ai="$page.props.ai" />

        <Deferred data="attention">
          <template #fallback><span /></template>
          <AttentionBar v-if="attention" :attention="attention" />
        </Deferred>
      </div>

      <Deferred data="overview">
        <template #fallback>
          <div class="flex flex-col gap-s">
            <div class="grid grid-cols-2 lg:grid-cols-4 gap-s">
              <WidgetSkeleton v-for="n in 4" :key="n" :lines="1" />
            </div>
            <WidgetSkeleton :lines="5" />
          </div>
        </template>

        <template v-if="overview">
          <FollowersSection :followers="overview.followers" :day-progress="overview.day_progress" />
          <ReachSection :reach="overview.reach" />
        </template>
      </Deferred>

      <Deferred data="posts">
        <template #fallback>
          <WidgetSkeleton :lines="5" />
        </template>
        <PostsTable v-if="posts" :initial="posts" />
      </Deferred>

      <Deferred data="consistency">
        <template #fallback>
          <WidgetSkeleton :lines="2" />
        </template>
        <ConsistencySection v-if="consistency" :consistency="consistency" />
      </Deferred>

      <section class="flex flex-col gap-s" aria-labelledby="planning-title">
        <h2 id="planning-title" class="text-lg font-semibold">Coming up</h2>
        <div class="grid grid-cols-1 gap-base lg:grid-cols-3">
          <div class="min-w-0 lg:col-span-2 flex flex-col">
            <Deferred data="runway">
              <template #fallback><WidgetSkeleton /></template>
              <ContentRunway v-if="runway" :runway="runway" />
            </Deferred>
          </div>
          <div class="min-w-0 flex flex-col">
            <Deferred data="timeline">
              <template #fallback><WidgetSkeleton :lines="4" /></template>
              <ScheduleTimeline v-if="timeline" :timeline="timeline" />
            </Deferred>
          </div>
        </div>
      </section>
    </div>

    <AskBar page="home" />
  </div>
</template>

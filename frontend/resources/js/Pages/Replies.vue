<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Head, Link, router } from '@inertiajs/vue3'
import useNotifications from '@/Composables/useNotifications'
import PageHeader from '@/Components/DataDisplay/PageHeader.vue'
import PageEmptyState from '@/Components/DataDisplay/PageEmptyState.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import PureButton from '@/Components/Button/PureButton.vue'
import Select from '@/Components/Form/Select.vue'
import Switch from '@/Components/Form/Switch.vue'
import Dropdown from '@/Components/Dropdown/Dropdown.vue'
import ReplyPostCard from '@/Components/Replies/ReplyPostCard.vue'
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import ArrowPathIcon from '@/Icons/ArrowPathMini.vue'
import EllipsisHorizontalIcon from '@/Icons/EllipsisHorizontalMini.vue'
import ChatBubbleIcon from '@/Icons/ChatBubbleLeftRight.vue'
import ExclamationTriangleIcon from '@/Icons/ExclamationTriangle.vue'
import { shortRelativeTime } from '@/Components/Replies/relativeTime'

const props = defineProps({
  range: { type: String, required: true },
  tab: { type: String, required: true },
  groups: { type: Array, required: true },
  counts: { type: Object, required: true },
  status: { type: Object, required: true },
  drafting: { type: Object, required: true }
})

const { notify } = useNotifications()

const RANGES = [
  { value: '24h', label: 'Last 24 hours' },
  { value: '48h', label: 'Last 48 hours' },
  { value: '7d', label: 'Last 7 days' },
  { value: '30d', label: 'Last 30 days' }
]

const TABS = [
  { value: 'to_answer', label: 'To answer' },
  { value: 'answered', label: 'Answered' },
  { value: 'skipped', label: 'Skipped' }
]

const groups = ref(props.groups)
const counts = ref({ ...props.counts })
watch(
  () => props.groups,
  value => (groups.value = value)
)
watch(
  () => props.counts,
  value => (counts.value = { ...value })
)

const now = ref(Date.now())
let ticker = null
let poller = null

const fetching = ref(props.status.fetching)
const loading = ref(false)

const visit = (params, options = {}) =>
  router.get(
    route('social.replies.index'),
    { range: props.range, tab: props.tab, ...params },
    {
      preserveState: true,
      preserveScroll: true,
      only: ['range', 'tab', 'groups', 'counts', 'status'],
      onStart: () => (loading.value = true),
      onFinish: () => (loading.value = false),
      ...options
    }
  )

const selectedRange = ref(props.range)
watch(selectedRange, value => visit({ range: value }))

const reload = () => router.reload({ only: ['groups', 'counts', 'status'] })

const watchFetch = () => {
  clearInterval(poller)
  poller = setInterval(() => {
    router.reload({
      only: ['status', 'groups', 'counts'],
      onSuccess: page => {
        if (!page.props.status.fetching) {
          clearInterval(poller)
        }
      }
    })
  }, 4000)
}

watch(
  () => props.status.fetching,
  value => {
    fetching.value = value
    if (!value) {
      clearInterval(poller)
    }
  }
)

const update = () => {
  fetching.value = true
  axios
    .post(route('social.replies.update'))
    .then(() => watchFetch())
    .catch(() => {
      fetching.value = false
      notify('error', "Couldn't start the update. Try again.")
    })
}

const autoDraft = ref(props.drafting.auto)
const setAutoDraft = value => {
  autoDraft.value = !!value
  axios.put(route('social.replies.settings'), { auto: autoDraft.value }).catch(() => {
    autoDraft.value = !autoDraft.value
    notify('error', "Couldn't save the setting. Try again.")
  })
}

const updatedText = computed(() => {
  if (fetching.value) {
    return 'Updating…'
  }
  if (!props.status.updated_at) {
    return 'Not updated yet'
  }
  return `Updated ${shortRelativeTime(props.status.updated_at, now.value)}`
})

const removeReply = reply => {
  groups.value = groups.value
    .map(group => ({ ...group, replies: group.replies.filter(r => r.id !== reply.id) }))
    .filter(group => group.replies.length)
}

const onPosted = () => {
  counts.value.to_answer = Math.max(0, counts.value.to_answer - 1)
  counts.value.answered += 1
}

const onSkipped = reply => {
  removeReply(reply)
  counts.value.to_answer = Math.max(0, counts.value.to_answer - 1)
  counts.value.skipped += 1
}

const onRestored = reply => {
  removeReply(reply)
  counts.value.skipped = Math.max(0, counts.value.skipped - 1)
  counts.value.to_answer += 1
}

const emptyText = computed(
  () =>
    ({
      to_answer: 'Nothing waiting in this range.',
      answered: 'No answered replies in this range.',
      skipped: 'No skipped replies in this range.'
    })[props.tab]
)

onMounted(() => {
  ticker = setInterval(() => (now.value = Date.now()), 30000)
  if (fetching.value) {
    watchFetch()
  }
})

onBeforeUnmount(() => {
  clearInterval(ticker)
  clearInterval(poller)
})
</script>
<template>
  <Head title="Replies" />

  <PageHeader
    title="Replies"
    description="Comments people left on your posts, each with an answer drafted in your brand's voice. Edit it, then post it. Nothing is posted on its own."
  >
    <div class="flex items-center gap-xs">
      <Select v-model="selectedRange" size="sm" aria-label="Range" class="w-32! sm:w-40!">
        <option v-for="option in RANGES" :key="option.value" :value="option.value">{{ option.label }}</option>
      </Select>
      <span class="hidden sm:inline text-xs text-fg-neutral-secondary whitespace-nowrap" aria-live="polite">{{ updatedText }}</span>
      <SecondaryButton size="sm" :is-loading="fetching" :disabled="fetching" hidden-text-on-small-screen aria-label="Update" @click="update">
        <template #icon><ArrowPathIcon /></template>
        Update
      </SecondaryButton>
      <Dropdown placement="bottom-end" width-classes="w-72" :closeable-on-content="false">
        <template #trigger>
          <PureButton aria-label="Reply settings" class="p-1! rounded-square!">
            <template #icon><EllipsisHorizontalIcon /></template>
          </PureButton>
        </template>
        <template #content>
          <div class="p-s">
            <div class="flex items-start justify-between gap-s">
              <div>
                <p class="text-sm font-medium">Draft answers automatically</p>
                <p class="mt-xxs text-xs text-fg-neutral-secondary">
                  {{ drafting.enabled ? 'Off: each comment gets a Draft answer button instead.' : 'Turn on AI in Frappe first.' }}
                </p>
              </div>
              <Switch :model-value="autoDraft" :disabled="!drafting.enabled" @update:model-value="setAutoDraft" />
            </div>
          </div>
        </template>
      </Dropdown>
    </div>
  </PageHeader>

  <div class="w-full max-w-(--container-5xl) mx-auto row-px row-py flex flex-col gap-base">
    <div class="flex flex-wrap items-center gap-xs" role="tablist" aria-label="Reply status">
      <button
        v-for="item in TABS"
        :key="item.value"
        type="button"
        role="tab"
        :aria-selected="tab === item.value"
        class="inline-flex items-center gap-xs rounded-full px-base py-xs text-sm font-medium transition-colors"
        :class="
          tab === item.value
            ? 'bg-primary-500 text-white shadow-card'
            : 'bg-surface border border-border text-fg-neutral-primary hover:bg-container-neutral'
        "
        @click="visit({ tab: item.value })"
      >
        {{ item.label }}
        <span
          class="rounded-full px-1.5 text-xs"
          :class="tab === item.value ? 'bg-white/20' : 'bg-container-neutral-strong text-fg-neutral-secondary'"
        >{{ counts[item.value] }}</span>
      </button>
      <span v-if="loading" class="text-xs text-fg-neutral-secondary">Loading…</span>
    </div>

    <div v-if="status.notices.length" class="flex flex-col gap-xs">
      <div
        v-for="notice in status.notices"
        :key="notice.message"
        class="flex items-center gap-s rounded-default border px-base py-s text-sm"
        :class="notice.kind === 'reconnect' ? 'border-border bg-container-warning/60' : 'border-border bg-container-error/50'"
        role="alert"
      >
        <ExclamationTriangleIcon class="size-5 shrink-0" :class="notice.kind === 'reconnect' ? 'text-fg-warning' : 'text-fg-error'" />
        <span class="flex-1">{{ notice.message }}</span>
        <Link
          v-if="notice.kind === 'reconnect'"
          :href="route('social.accounts.index')"
          class="shrink-0 font-medium text-primary-500 hover:underline underline-offset-4"
        >Reconnect</Link>
        <button v-else type="button" class="shrink-0 font-medium text-primary-500 hover:underline underline-offset-4" @click="update">
          Retry
        </button>
      </div>
    </div>

    <template v-if="groups.length">
      <ReplyPostCard
        v-for="group in groups"
        :key="group.key"
        :group="group"
        :drafting="drafting"
        :now="now"
        @posted="onPosted"
        @skipped="onSkipped"
        @restored="onRestored"
      />
    </template>

    <PageEmptyState
      v-else
      :title="status.has_accounts ? emptyText : 'Connect an account to see replies'"
      :description="
        status.has_accounts
          ? fetching
            ? 'Reading the latest comments from your accounts…'
            : 'Comments on your posts from the last 30 days show here, with an answer ready to post.'
          : 'Replies come from Facebook, Instagram, Threads, Mastodon, Pixelfed, Bluesky, YouTube and Google Business Profile.'
      "
    >
      <template #icon><ChatBubbleIcon /></template>
      <div class="mt-base flex gap-xs">
        <SecondaryButton v-if="status.has_accounts" size="sm" :is-loading="fetching" :disabled="fetching" @click="update">
          <template #icon><ArrowPathIcon /></template>
          Check now
        </SecondaryButton>
        <SecondaryButton v-else size="sm" :href="route('social.accounts.index')">Connect an account</SecondaryButton>
        <SecondaryButton v-if="range !== '30d'" size="sm" @click="visit({ range: '30d' })">
          Show the last 30 days
        </SecondaryButton>
      </div>
    </PageEmptyState>

    <ul v-if="status.unavailable.length" class="flex flex-col gap-xxs text-xs text-fg-neutral-secondary">
      <li v-for="item in status.unavailable" :key="item.provider" class="flex items-center gap-xs">
        <ProviderIcon :provider="item.provider" class="size-3.5" />
        {{ item.message }}
      </li>
    </ul>
  </div>
</template>

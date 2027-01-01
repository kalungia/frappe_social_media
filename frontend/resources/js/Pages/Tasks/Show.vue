<script setup>
import { computed } from 'vue'
import { Head, Link, router } from '@inertiajs/vue3'
import PageHeader from '@/Components/DataDisplay/PageHeader.vue'
import Panel from '@/Components/Surface/Panel.vue'
import Badge from '@/Components/DataDisplay/Badge.vue'
import Switch from '@/Components/Form/Switch.vue'
import Alert from '@/Components/Util/Alert.vue'
import ClipboardCard from '@/Components/Util/ClipboardCard.vue'
import NoResult from '@/Components/Util/NoResult.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import GhostButton from '@/Components/Button/GhostButton.vue'
import Account from '@/Components/Account/Account.vue'
import TaskMenu from '@/Components/Tasks/TaskMenu.vue'
import { outputSentence, runStatusVariant, triggerSentence } from '@/Composables/useTaskSummary'
import PencilSquareIcon from '@/Icons/PencilSquareMini.vue'
import PlayIcon from '@/Icons/PlayMini.vue'
import ArrowTopRightIcon from '@/Icons/ArrowTopRightOnSquareMini.vue'
import ChevronLeftIcon from '@/Icons/ChevronLeftMini.vue'
import ChevronRightIcon from '@/Icons/ChevronRightMini.vue'

const props = defineProps({
  task: { type: Object, required: true },
  webhook: { type: [Object, null], default: null },
  runs: { type: Array, required: true },
  filter: { type: Object, required: true },
  counts: { type: Object, required: true },
  page: { type: Number, required: true },
  pages: { type: Number, required: true },
  total: { type: Number, required: true },
  accounts: { type: Array, required: true },
  ai_enabled: { type: Boolean, default: false }
})

const STATUSES = ['Drafted', 'Scheduled', 'Posted', 'Queued', 'Skipped', 'Failed']

const allCount = computed(() => Object.values(props.counts).reduce((sum, n) => sum + n, 0))

const taskAccounts = computed(() => props.accounts.filter(account => props.task.accounts.includes(account.id)))

const visit = (params) =>
  router.get(route('social.tasks.show', { task: props.task.id }), { status: props.filter.status || undefined, page: 1, ...params }, { preserveScroll: true, preserveState: true })

const toggle = () => router.post(route('social.tasks.toggle', { task: props.task.id }), {}, { preserveScroll: true })
const runNow = () => router.post(route('social.tasks.run', { task: props.task.id }), {}, { preserveScroll: true })
const newToken = () => router.post(route('social.tasks.token', { task: props.task.id }), {}, { preserveScroll: true })

const source = run => {
  if (run.ref_name) {
    return { text: run.item_title && run.item_title !== run.ref_name ? `${run.ref_doctype} · ${run.item_title}` : `${run.ref_doctype} ${run.ref_name}`, url: run.record_url }
  }

  if (run.item_title) {
    return { text: run.item_title, url: run.item_link }
  }

  return { text: run.trigger_type === 'Schedule' ? 'Scheduled run' : run.trigger_type, url: null }
}
</script>
<template>
  <Head :title="task.task_name" />

  <PageHeader :title="task.task_name">
    <template #beforeTitle>
      <Link :href="route('social.tasks.index')" class="text-fg-neutral-secondary hover:text-fg-neutral-primary" aria-label="All tasks">
        <ChevronLeftIcon />
      </Link>
    </template>
    <div class="flex items-center gap-xs">
      <Switch :model-value="task.enabled" :aria-label="task.enabled ? 'Pause the task' : 'Turn the task on'" @update:model-value="toggle" />
      <SecondaryButton :href="route('social.tasks.edit', { task: task.id })" size="sm">
        <template #icon>
          <PencilSquareIcon />
        </template>
        Edit
      </SecondaryButton>
      <TaskMenu :task="task" />
    </div>
  </PageHeader>

  <div class="w-full max-w-5xl mx-auto row-px row-py flex flex-col gap-base">
    <Alert v-if="task.paused_reason" variant="error" :closeable="false">
      {{ task.paused_reason }} Fix the cause, then turn the task back on.
    </Alert>

    <Panel>
      <div class="flex flex-col gap-s">
        <p class="text-base">
          <span class="font-medium">{{ triggerSentence(task, task.field_labels) }}</span>
          <span class="text-fg-neutral-secondary"> → </span>
          {{ task.use_ai && ai_enabled ? 'AI writes a post' : 'the template fills a post' }}
          <span class="text-fg-neutral-secondary"> → </span>
          <span class="font-medium">{{ outputSentence(task, task.field_labels) }}</span>
        </p>
        <div class="flex flex-wrap items-center gap-x-l gap-y-s text-sm">
          <div class="flex items-center gap-xs">
            <span class="text-fg-neutral-secondary">Accounts</span>
            <div v-if="taskAccounts.length" class="flex -space-x-1.5">
              <Account v-for="account in taskAccounts" :key="account.id" v-tooltip="account.name" :img-url="account.image" :provider="account.provider" :name="account.name" />
            </div>
            <span v-else>none</span>
          </div>
          <div><span class="text-fg-neutral-secondary">Posts made</span> <span class="font-medium tabular-nums">{{ task.posts_count }}</span></div>
          <div v-if="task.last_run_at">
            <span class="text-fg-neutral-secondary">Last run</span> {{ task.last_run_at }}
            <Badge :variant="runStatusVariant(task.last_status)" size="sm" class="ms-xxs">{{ task.last_status }}</Badge>
          </div>
          <div v-if="task.next_run_at"><span class="text-fg-neutral-secondary">Next run</span> {{ task.next_run_at }}</div>
          <div><span class="text-fg-neutral-secondary">Limits</span> {{ task.daily_cap || 'no' }} a day · {{ task.cooldown_days ? `${task.cooldown_days} days per record` : 'no cooldown' }}</div>
        </div>
        <div v-if="task.enabled && task.trigger_type !== 'Webhook'" class="-ms-s">
          <GhostButton size="sm" @click="runNow">
            <template #icon>
              <PlayIcon />
            </template>
            Run now
          </GhostButton>
        </div>
      </div>
    </Panel>

    <Panel v-if="webhook">
      <template #title>Webhook</template>
      <template #description>Other systems send a POST with a JSON body here, with the token in an <code>X-Task-Token</code> header.</template>
      <div class="flex flex-col gap-xs">
        <ClipboardCard full-width>{{ webhook.url }}</ClipboardCard>
        <ClipboardCard full-width>{{ webhook.token }}</ClipboardCard>
        <div class="-ms-s">
          <GhostButton size="sm" @click="newToken">Make a new token</GhostButton>
        </div>
      </div>
    </Panel>

    <Panel :with-padding="false">
      <template #title>
        <span>Run history</span>
        <span class="ms-xs text-sm font-normal text-fg-neutral-secondary">{{ allCount }}</span>
      </template>

      <div class="flex flex-wrap gap-xs px-base pb-s" role="tablist" aria-label="Filter runs">
        <button
          type="button"
          class="h-7 rounded-full border px-s text-sm"
          :class="!filter.status ? 'border-primary-500 bg-primary-500 text-white' : 'border-border hover:border-border-hover-neutral'"
          @click="visit({ status: undefined })"
        >
          All
        </button>
        <template v-for="status in STATUSES" :key="status">
          <button
            v-if="counts[status]"
            type="button"
            class="h-7 rounded-full border px-s text-sm"
            :class="filter.status === status ? 'border-primary-500 bg-primary-500 text-white' : 'border-border hover:border-border-hover-neutral'"
            @click="visit({ status })"
          >
            {{ status }} <span class="tabular-nums opacity-70">{{ counts[status] }}</span>
          </button>
        </template>
      </div>

      <div v-if="runs.length" class="overflow-x-auto border-t border-border">
        <table class="w-full text-sm" data-runs>
          <thead class="text-left text-fg-neutral-secondary">
            <tr>
              <th class="px-base py-xs font-medium">When</th>
              <th class="px-base py-xs font-medium">Status</th>
              <th class="px-base py-xs font-medium">From</th>
              <th class="px-base py-xs font-medium">Result</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-for="run in runs" :key="run.id" class="align-top hover:bg-container-neutral/40">
              <td class="px-base py-s whitespace-nowrap">
                <span v-tooltip="run.at">{{ run.when }}</span>
              </td>
              <td class="px-base py-s">
                <Badge :variant="runStatusVariant(run.status)" size="sm">{{ run.status }}</Badge>
              </td>
              <td class="px-base py-s max-w-64">
                <a v-if="source(run).url" :href="source(run).url" target="_blank" rel="noopener" class="inline-flex items-center gap-xxs hover:underline break-all">
                  {{ source(run).text }}
                  <ArrowTopRightIcon class="size-3.5! shrink-0 text-fg-neutral-secondary" />
                </a>
                <span v-else>{{ source(run).text }}</span>
              </td>
              <td class="px-base py-s">
                <Link v-if="run.post" :href="route('social.posts.edit', { post: run.post })" class="font-medium text-primary-500 hover:underline">Open post</Link>
                <p v-if="run.reason" :class="run.status === 'Failed' ? 'text-fg-error' : 'text-fg-neutral-secondary'">{{ run.reason }}</p>
                <p v-if="run.ai_calls" class="text-xs text-fg-neutral-secondary">
                  {{ run.ai_calls }} AI call{{ run.ai_calls === 1 ? '' : 's' }}<template v-if="run.tokens"> · {{ run.tokens.toLocaleString() }} tokens</template>
                </p>
                <span v-if="!run.post && !run.reason" class="text-fg-neutral-secondary">{{ run.status === 'Queued' ? 'Writing…' : '—' }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <NoResult v-else with-padding class="border-t border-border">
        {{ filter.status ? `No ${filter.status.toLowerCase()} runs.` : 'No runs yet. They appear here as soon as the task fires.' }}
      </NoResult>

      <div v-if="pages > 1" class="flex items-center justify-end gap-xs border-t border-border px-base py-xs text-sm">
        <span class="text-fg-neutral-secondary">Page {{ page }} of {{ pages }}</span>
        <GhostButton size="sm" :disabled="page <= 1" aria-label="Previous page" @click="visit({ status: filter.status || undefined, page: page - 1 })">
          <ChevronLeftIcon />
        </GhostButton>
        <GhostButton size="sm" :disabled="page >= pages" aria-label="Next page" @click="visit({ status: filter.status || undefined, page: page + 1 })">
          <ChevronRightIcon />
        </GhostButton>
      </div>
    </Panel>
  </div>
</template>

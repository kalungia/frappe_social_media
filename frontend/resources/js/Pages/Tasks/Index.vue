<script setup>
import { computed } from 'vue'
import { Head, Link, router } from '@inertiajs/vue3'
import PageHeader from '@/Components/DataDisplay/PageHeader.vue'
import PageEmptyState from '@/Components/DataDisplay/PageEmptyState.vue'
import Panel from '@/Components/Surface/Panel.vue'
import Badge from '@/Components/DataDisplay/Badge.vue'
import Switch from '@/Components/Form/Switch.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import Account from '@/Components/Account/Account.vue'
import TaskMenu from '@/Components/Tasks/TaskMenu.vue'
import { outputSentence, runStatusVariant, triggerSentence } from '@/Composables/useTaskSummary'
import PlusIcon from '@/Icons/PlusMini.vue'
import BoltIcon from '@/Icons/SparklesMini.vue'
import ArrowPathIcon from '@/Icons/ArrowPathMini.vue'
import SparklesIcon from '@/Icons/SparklesMini.vue'
import CalendarIcon from '@/Icons/CalendarMini.vue'
import QueueListIcon from '@/Icons/QueueListMini.vue'
import ClockIcon from '@/Icons/ClockMini.vue'
import LinkIcon from '@/Icons/LinkMini.vue'
import ExclamationIcon from '@/Icons/ExclamationCircleMini.vue'

const props = defineProps({
  tasks: { type: Array, required: true },
  starters: { type: Array, required: true },
  accounts: { type: Array, required: true },
  ai_enabled: { type: Boolean, default: false }
})

const ICONS = { back_in_stock: ArrowPathIcon, new_product: SparklesIcon, weekly_tip: CalendarIcon, rss: QueueListIcon, event_reminder: ClockIcon, webhook: LinkIcon }

const accountsById = computed(() => Object.fromEntries(props.accounts.map(account => [account.id, account])))

const taskAccounts = task => task.accounts.map(id => accountsById.value[id]).filter(Boolean)

const toggle = task => router.post(route('social.tasks.toggle', { task: task.id }), {}, { preserveScroll: true })

const postsLabel = count => (count === 1 ? '1 post' : `${count} posts`)
</script>
<template>
  <Head title="Tasks" />

  <PageHeader title="Tasks" description="Live automations: when something happens, a post is written in your brand's voice and drafted, scheduled or posted.">
    <PrimaryButton v-if="tasks.length" :href="route('social.tasks.create')" size="sm">
      <template #icon>
        <PlusIcon />
      </template>
      New task
    </PrimaryButton>
  </PageHeader>

  <div class="w-full max-w-5xl mx-auto row-px row-py flex flex-col gap-base">
    <template v-if="!tasks.length">
      <PageEmptyState
        title="Turn what happens into posts"
        description="A task watches your records, a schedule, a feed or another system. When it fires, AI writes the post from the fields you choose, and it waits for approval, gets scheduled, or goes out."
      >
        <template #icon>
          <BoltIcon class="size-6!" />
        </template>
        <div class="mt-base">
          <SecondaryButton :href="route('social.tasks.create')">Start from scratch</SecondaryButton>
        </div>
      </PageEmptyState>
    </template>

    <Panel v-else :with-padding="false">
      <template #title>
        <span>Your tasks</span>
        <span class="ms-xs text-sm font-normal text-fg-neutral-secondary">{{ tasks.length }}</span>
      </template>

      <ul class="divide-y divide-border border-t border-border">
        <li
          v-for="task in tasks"
          :key="task.id"
          class="flex flex-col sm:flex-row sm:items-center gap-s px-base py-s hover:bg-container-neutral/50 transition-colors"
          data-task-row
        >
          <Switch
            :model-value="task.enabled"
            :aria-label="task.enabled ? `Pause ${task.task_name}` : `Turn on ${task.task_name}`"
            class="shrink-0"
            @update:model-value="toggle(task)"
          />

          <div class="flex-1 min-w-0">
            <div class="flex flex-wrap items-center gap-xs">
              <Link :href="route('social.tasks.show', { task: task.id })" class="font-medium hover:underline truncate">
                {{ task.task_name }}
              </Link>
              <Badge v-if="task.paused_reason" variant="error" size="sm">Paused</Badge>
              <Badge v-else-if="!task.enabled" variant="neutral" size="sm">Off</Badge>
            </div>
            <p class="text-sm text-fg-neutral-secondary line-clamp-2">{{ triggerSentence(task, task.field_labels) }}</p>
            <p class="mt-xxs text-sm">
              <span class="text-fg-neutral-secondary">→</span> {{ outputSentence(task, task.field_labels) }}
              <span v-if="task.use_ai && ai_enabled" class="text-fg-neutral-secondary">· AI writes it</span>
              <span v-else class="text-fg-neutral-secondary">· from a template</span>
            </p>
            <p v-if="task.paused_reason" class="mt-xxs flex items-start gap-xxs text-sm text-fg-error">
              <ExclamationIcon class="mt-0.5 size-4! shrink-0" />
              {{ task.paused_reason }}
            </p>
          </div>

          <div class="flex items-center -space-x-1.5 shrink-0">
            <Account
              v-for="account in taskAccounts(task).slice(0, 4)"
              :key="account.id"
              v-tooltip="account.name"
              :img-url="account.image"
              :provider="account.provider"
              :name="account.name"
            />
            <span v-if="taskAccounts(task).length > 4" class="ps-s text-xs text-fg-neutral-secondary">+{{ taskAccounts(task).length - 4 }}</span>
            <span v-if="!task.accounts.length" class="text-xs text-fg-neutral-secondary">No accounts</span>
          </div>

          <div class="sm:w-48 shrink-0 text-sm">
            <div v-if="task.last_run_at" class="flex items-center gap-xs">
              <Badge :variant="runStatusVariant(task.last_status)" size="sm">{{ task.last_status }}</Badge>
              <span class="text-fg-neutral-secondary truncate">{{ task.last_run_at }}</span>
            </div>
            <div v-else class="text-fg-neutral-secondary">Not run yet</div>
            <Link
              v-if="task.posts_count"
              :href="route('social.tasks.show', { task: task.id })"
              class="text-fg-neutral-secondary hover:text-primary-500 tabular-nums"
            >{{ postsLabel(task.posts_count) }}</Link>
          </div>

          <TaskMenu :task="task" />
        </li>
      </ul>
    </Panel>

    <section aria-labelledby="starters-title">
      <h2 id="starters-title" class="mb-s font-medium" :class="{ 'text-center': !tasks.length }">
        {{ tasks.length ? 'Start from a template' : 'Or start from a template' }}
      </h2>
      <div class="grid gap-s sm:grid-cols-2 lg:grid-cols-3">
        <Link
          v-for="starter in starters"
          :key="starter.key"
          :href="route('social.tasks.create', { starter: starter.key })"
          class="group flex flex-col gap-xs rounded-default border border-border bg-surface p-base hover:border-primary-500 hover:shadow-sm transition"
          :data-starter="starter.key"
        >
          <span class="inline-flex size-9 items-center justify-center rounded-square bg-container-accent text-fg-accent">
            <component :is="ICONS[starter.key] || SparklesIcon" />
          </span>
          <span class="font-medium group-hover:text-primary-500">{{ starter.title }}</span>
          <span class="text-sm text-fg-neutral-secondary">{{ starter.description }}</span>
        </Link>
      </div>
    </section>
  </div>
</template>

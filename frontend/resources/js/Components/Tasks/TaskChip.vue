<script setup>
import { Link } from '@inertiajs/vue3'
import QueueListIcon from '@/Icons/QueueListMini.vue'

defineProps({
  task: {
    type: Object,
    required: true
  }
})
</script>
<template>
  <Link
    :href="route('social.tasks.show', { task: task.id })"
    class="inline-flex min-w-0 items-center gap-xxs rounded-chip border border-border bg-surface px-xs py-px text-xs font-medium text-fg-neutral-secondary hover:border-primary-500 hover:text-primary-500"
    :title="`Written by the task ${task.name}`"
    data-task-chip
    @click.stop
  >
    <QueueListIcon class="size-3.5! shrink-0" />
    <span class="truncate">Task: {{ task.name }}</span>
  </Link>
</template>

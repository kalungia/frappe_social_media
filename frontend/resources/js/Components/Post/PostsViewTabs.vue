<script setup>
import { Link } from '@inertiajs/vue3'

defineProps({
  active: { type: String, required: true }
})

const tabs = [
  { value: 'calendar', label: 'Calendar', route: 'social.calendar' },
  { value: 'table', label: 'Table', route: 'social.posts.index' },
  { value: 'timeline', label: 'Timeline', route: 'social.posts.timeline' }
]
</script>
<template>
  <nav
    class="ms-s inline-flex items-center gap-0.5 rounded-lg bg-container-neutral p-0.5 inset-ring-1 inset-ring-border"
    aria-label="Post views"
  >
    <Link
      v-for="tab in tabs"
      :key="tab.value"
      :href="route(tab.route)"
      :aria-current="active === tab.value ? 'page' : undefined"
      :class="
        active === tab.value
          ? 'bg-surface text-fg-neutral-primary shadow-card'
          : 'text-fg-neutral-secondary hover:text-fg-neutral-primary'
      "
      class="rounded-md px-2.5 py-1 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-primary-500"
      >{{ tab.label }}</Link
    >
  </nav>
</template>

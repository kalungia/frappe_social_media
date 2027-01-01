<script setup>
import { computed } from 'vue'

const props = defineProps({
  rating: { type: String, default: null },
  ratio: { type: Number, default: null }
})

const RATINGS = {
  too_early: { label: 'Too early', class: 'bg-container-neutral-strong text-fg-neutral-secondary', tip: 'Less than 48 hours old: give it time.' },
  strong: { label: 'Strong', class: 'bg-container-success text-fg-success' },
  normal: { label: 'Normal', class: 'bg-container-info text-fg-info' },
  weak: { label: 'Weak', class: 'bg-container-warning text-fg-warning' }
}

const shown = computed(() => RATINGS[props.rating] || null)
const tip = computed(() => {
  if (!shown.value) return 'No numbers from this network yet'
  if (shown.value.tip) return shown.value.tip
  return props.ratio !== null ? `${props.ratio}× this account's typical post (median of its last 30)` : 'Compared with its last 30 posts'
})
</script>
<template>
  <span
    v-if="shown"
    v-tooltip="tip"
    :class="shown.class"
    class="inline-flex items-center rounded-full px-s py-xxs text-xs font-medium whitespace-nowrap"
  >
    {{ shown.label }}
  </span>
  <span v-else v-tooltip="tip" class="text-fg-neutral-secondary">—</span>
</template>

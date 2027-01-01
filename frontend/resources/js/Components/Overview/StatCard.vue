<script setup>
import { computed } from 'vue'
import { day, fmt, signed, toneOf } from './format'

const props = defineProps({
  label: { type: String, required: true },
  stat: { type: Object, default: null },
  signedValue: { type: Boolean, default: true },
  hint: { type: String, default: '' },
  emptyHint: { type: String, default: 'Not measured yet' }
})

const value = computed(() => props.stat?.value ?? null)
const shown = computed(() => (props.signedValue ? signed(value.value) : fmt(value.value)))
const tone = computed(() => (props.signedValue ? toneOf(value.value) : 'flat'))
</script>
<template>
  <div class="min-w-0 rounded-default border border-border bg-surface px-base py-s shadow-xs">
    <div class="text-sm text-fg-neutral-secondary truncate">{{ label }}</div>
    <div
      class="mt-xs text-2xl font-semibold tabular-nums leading-tight"
      :class="{ 'text-fg-success': tone === 'up', 'text-fg-error': tone === 'down', 'text-fg-neutral-secondary': value === null }"
    >
      {{ shown }}
    </div>
    <div class="mt-xxs min-h-5 text-xs text-fg-neutral-secondary truncate">
      <template v-if="value === null && stat?.ready">Ready {{ day(stat.ready) }}</template>
      <template v-else-if="value === null">{{ emptyHint }}</template>
      <template v-else-if="hint">{{ hint }}</template>
      <template v-else-if="stat?.previous !== null && stat?.previous !== undefined">
        vs {{ signedValue ? signed(stat.previous) : fmt(stat.previous) }}
      </template>
    </div>
  </div>
</template>

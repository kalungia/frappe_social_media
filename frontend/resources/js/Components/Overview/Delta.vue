<script setup>
import { computed } from 'vue'
import { day, fmt, signed, toneOf } from './format'

const props = defineProps({
  window: { type: Object, default: null },
  signedValue: { type: Boolean, default: true }
})

const value = computed(() => props.window?.value ?? null)
const tone = computed(() => (props.signedValue ? toneOf(value.value) : 'flat'))
const format = (v) => (props.signedValue ? signed(v) : fmt(v))
</script>
<template>
  <div class="text-right tabular-nums">
    <template v-if="value !== null">
      <div :class="{ 'text-fg-success': tone === 'up', 'text-fg-error': tone === 'down' }">{{ format(value) }}</div>
      <div v-if="window.previous !== null && window.previous !== undefined" class="text-xs text-fg-neutral-secondary">
        vs {{ format(window.previous) }}
      </div>
    </template>
    <div
      v-else-if="window?.ready"
      v-tooltip="'Not enough history for this period yet'"
      class="text-xs text-fg-neutral-secondary whitespace-nowrap"
    >
      Ready {{ day(window.ready) }}
    </div>
    <div v-else class="text-fg-neutral-secondary">—</div>
  </div>
</template>

<script setup>
defineProps({
  value: {
    type: [String, Number],
    default: null
  },
  wrapsControl: {
    type: Boolean,
    default: false
  }
})
</script>

<template>
  <label
    v-if="wrapsControl"
    class="flex items-center gap-xs text-sm text-fg-neutral-primary cursor-pointer"
  >
    <span v-if="value">{{ value }}</span>
    <slot v-else />
  </label>

  <label v-else class="block text-sm font-medium text-fg-neutral-primary">
    <span v-if="value">{{ value }}</span>
    <span v-else><slot /></span>
  </label>
</template>

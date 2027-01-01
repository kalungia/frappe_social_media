<script setup>
defineProps({
  color: {
    type: Object,
    required: true
  }
})
</script>
<template>
  <div class="inline-flex items-center gap-xs rounded-full border border-border bg-surface py-xxs pl-xxs pr-s">
    <span class="size-7 shrink-0 rounded-full ring-1 ring-inset ring-black/10" :style="{ backgroundColor: color.hex }" />
    <span class="min-w-0 leading-tight">
      <span class="block text-sm font-medium">{{ color.name || color.hex }}</span>
      <span class="block text-xs text-fg-neutral-secondary">
        {{ color.hex }}<template v-if="color.role"> · {{ color.role }}</template>
      </span>
    </span>
  </div>
</template>

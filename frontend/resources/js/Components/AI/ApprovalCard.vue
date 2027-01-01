<script setup>
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import { stepLabel } from '@/Components/AI/chatTurns'

defineProps({
  call: {
    type: Object,
    required: true
  },
  disabled: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['answer'])
</script>
<template>
  <div class="rounded-default border border-border bg-surface shadow-card p-s flex flex-col gap-s">
    <div>
      <div class="font-medium text-fg-neutral-primary">Can the writer go ahead?</div>
      <div class="text-fg-neutral-secondary whitespace-pre-wrap break-words">{{ call.prompt || stepLabel(call.name, call.args, true) }}</div>
    </div>
    <div class="flex items-center justify-end gap-xs">
      <SecondaryButton size="sm" :disabled="disabled" @click="emit('answer', false)">No</SecondaryButton>
      <PrimaryButton size="sm" :disabled="disabled" @click="emit('answer', true)">Yes, go ahead</PrimaryButton>
    </div>
  </div>
</template>

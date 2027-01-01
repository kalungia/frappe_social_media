<script setup>
import Panel from '@/Components/Surface/Panel.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import SparklesIcon from '@/Icons/Sparkles.vue'

defineProps({
  ai: {
    type: Object,
    required: true
  }
})
</script>
<template>
  <Panel v-if="!ai.enabled && ai.can_configure">
    <div class="flex flex-col sm:flex-row sm:items-center gap-s">
      <span class="shrink-0 inline-flex size-10 items-center justify-center rounded-full bg-primary-50 text-primary-500">
        <SparklesIcon />
      </span>
      <div class="grow min-w-0">
        <div class="font-medium">Turn on AI in Frappe</div>
        <div class="text-sm text-fg-neutral-secondary">Connect an AI model in Frappe and you can draft posts here from a short prompt.</div>
      </div>
      <a :href="ai.settings_url" target="_blank" rel="noopener" class="shrink-0">
        <SecondaryButton>Set up AI</SecondaryButton>
      </a>
    </div>
  </Panel>
</template>

<script setup>
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import { day } from './format'

defineProps({
  account: { type: Object, required: true },
  since: { type: String, default: null }
})
</script>
<template>
  <div class="flex items-center gap-s min-w-0">
    <span class="shrink-0 inline-flex size-8 items-center justify-center rounded-full bg-container-neutral [&>svg]:size-4">
      <ProviderIcon :provider="account.provider" />
    </span>
    <div class="min-w-0">
      <div class="font-medium truncate">{{ account.provider_name }}</div>
      <div class="text-xs text-fg-neutral-secondary truncate">
        {{ account.name }}<template v-if="since"> · Counting since {{ day(since) }}</template>
      </div>
    </div>
  </div>
</template>

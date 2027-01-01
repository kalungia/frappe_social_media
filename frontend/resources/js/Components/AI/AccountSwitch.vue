<script setup>
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import XMarkMini from '@/Icons/XMarkMini.vue'

defineProps({
  accounts: {
    type: Array,
    required: true
  },
  modelValue: {
    type: [Number, String],
    default: null
  },
  removable: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['update:modelValue', 'remove'])
</script>
<template>
  <div class="flex flex-wrap items-center gap-xs" role="radiogroup" aria-label="View as">
    <span v-for="account in accounts" :key="account.id" class="group relative inline-flex">
      <button
        type="button"
        role="radio"
        :aria-checked="account.id === modelValue"
        :class="[
          account.id === modelValue ? 'border-primary-500 bg-primary-50 text-primary-700' : 'border-border bg-surface hover:border-border-hover-neutral',
          { 'pe-l': removable }
        ]"
        class="inline-flex items-center gap-xxs rounded-full border px-s py-xxs text-sm transition-colors [&_svg]:size-4"
        @click="emit('update:modelValue', account.id)"
      >
        <ProviderIcon :provider="account.provider" />
        {{ account.name }}
      </button>
      <span
        v-if="removable"
        v-tooltip="accounts.length > 1 ? `Don’t post to ${account.name}` : 'A draft needs at least one account'"
        class="absolute inset-y-0 end-0 inline-flex opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity"
      >
        <button
          type="button"
          :aria-label="`Remove ${account.name}`"
          :disabled="accounts.length <= 1"
          class="inline-flex items-center pe-xs ps-xxs rounded-e-full text-fg-neutral-secondary enabled:hover:text-fg-danger disabled:cursor-not-allowed disabled:opacity-40 [&_svg]:size-4"
          @click="emit('remove', account.id)"
        >
          <XMarkMini />
        </button>
      </span>
    </span>
    <slot />
  </div>
</template>

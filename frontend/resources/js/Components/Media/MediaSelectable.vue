<script setup>
import CheckIcon from '@/Icons/CheckMini.vue'

defineProps({
  active: {
    type: Boolean,
    default: false
  },
  hasSelection: {
    type: Boolean,
    default: false
  }
})

defineEmits(['click'])
</script>
<template>
  <div
    role="checkbox"
    tabindex="0"
    :aria-checked="active ? 'true' : 'false'"
    class="group relative w-full box-border cursor-pointer focus:outline-hidden focus-visible:shadow-focus"
    :class="{ 'ring-2 ring-primary-500': active }"
    @click="$emit('click', $event)"
    @keydown.space.prevent="$emit('click', $event)"
    @keydown.enter.prevent="$emit('click', $event)"
  >
    <slot />

    <span
      class="absolute top-m start-m w-6 h-6 flex items-center justify-center rounded-full border border-white"
      :class="[
        active ? 'bg-primary-500' : 'bg-black/40',
        { 'group-visible': !active && !hasSelection }
      ]"
    >
      <CheckIcon v-if="active" class="!w-4 !h-4 text-primary-context" />
    </span>
  </div>
</template>

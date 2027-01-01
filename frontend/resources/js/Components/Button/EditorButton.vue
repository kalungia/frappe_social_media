<script setup>
defineProps({
  active: {
    type: Boolean,
    default: false
  },
  toggle: {
    type: Boolean,
    default: false
  }
})
</script>
<template>
  <button
    type="button"
    :aria-pressed="toggle ? active : null"
    class="flex items-center justify-center min-w-7 h-7 hover:text-primary-500 hover:bg-container-neutral-stronger px-xs rounded-default focus:outline-hidden focus-visible:shadow-focus transition-colors ease-in-out duration-200"
    :class="{ 'text-fg-neutral-primary': !active, 'text-primary-500': active }"
  >
    <slot />
  </button>
</template>

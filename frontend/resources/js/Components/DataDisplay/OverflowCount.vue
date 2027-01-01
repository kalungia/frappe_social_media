<script setup>
import PureButton from '@/Components/Button/PureButton.vue'

defineProps({
  count: {
    type: Number,
    required: true
  },
  size: {
    type: String,
    default: ''
  }
})
</script>

<template>
  <PureButton :size="size" class="font-normal!">+{{ count }}</PureButton>
</template>

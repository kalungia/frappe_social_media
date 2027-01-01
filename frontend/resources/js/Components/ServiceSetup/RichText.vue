<script setup>
import { computed } from 'vue'

const props = defineProps({
  text: {
    type: String,
    required: true
  }
})

const parts = computed(() => props.text.split('**'))
</script>
<template>
  <span>
    <template v-for="(part, index) in parts" :key="index">
      <strong v-if="index % 2" class="font-semibold text-fg-neutral-primary">{{ part }}</strong>
      <template v-else>{{ part }}</template>
    </template>
  </span>
</template>

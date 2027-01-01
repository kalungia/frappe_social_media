<script setup>
import { computed } from 'vue'
import renderMarkdown from '@/Components/AI/markdown'

const props = defineProps({
  text: {
    type: String,
    required: true
  }
})

const html = computed(() => renderMarkdown(props.text))
</script>
<template>
  <div
    class="break-words flex flex-col gap-xs [&_ul]:list-disc [&_ol]:list-decimal [&_ul]:pl-m [&_ol]:pl-m [&_li]:my-0.5 [&_a]:text-link [&_a]:underline [&_code]:rounded-sm [&_code]:bg-container-neutral [&_code]:px-1 [&_code]:text-[0.9em] [&_pre]:rounded-default [&_pre]:bg-container-neutral [&_pre]:p-s [&_pre]:overflow-x-auto [&_pre_code]:bg-transparent [&_pre_code]:p-0"
    v-html="html"
  />
</template>

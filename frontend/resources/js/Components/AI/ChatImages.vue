<script setup>
import { computed, watch } from 'vue'
import useChatMedia from '@/Composables/useChatMedia'
import useLightbox from '@/Composables/useLightbox'

const props = defineProps({
  ids: {
    type: Array,
    required: true
  }
})

const { itemsFor, load } = useChatMedia()
const { open } = useLightbox()

watch(() => props.ids, (ids) => load(ids), { immediate: true })

const items = computed(() => itemsFor(props.ids))
</script>
<template>
  <div v-if="items.length" class="flex flex-wrap gap-xs">
    <button
      v-for="(item, index) in items"
      :key="item.id"
      type="button"
      class="size-28 cursor-zoom-in"
      :aria-label="`View ${item.name}`"
      @click="open(items, index)"
    >
      <img :src="item.thumb_url || item.url" :alt="item.name" class="size-full rounded-default object-cover bg-container-neutral ring-1 ring-inset ring-border" />
    </button>
  </div>
</template>

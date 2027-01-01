<script setup>
import useLightbox from '@/Composables/useLightbox'
import MediaPreview from '@/Components/Media/MediaPreview.vue'

const { lightbox, close } = useLightbox()
</script>
<template>
  <MediaPreview :show="lightbox.show" :items="lightbox.items" :start-index="lightbox.index" @close="close" />
</template>

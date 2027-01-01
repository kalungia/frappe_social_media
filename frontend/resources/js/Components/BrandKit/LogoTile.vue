<script setup>
import AddMedia from '@/Components/Media/AddMedia.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import TertiaryButton from '@/Components/Button/TertiaryButton.vue'
import useLightbox from '@/Composables/useLightbox'

defineProps({
  label: {
    type: String,
    required: true
  },
  logo: {
    type: Object,
    default: null
  },
  dark: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['pick', 'remove'])

const { open } = useLightbox()
</script>
<template>
  <div class="flex flex-col gap-xs">
    <div
      :class="dark ? 'bg-container-inverted text-fg-inverted' : 'bg-container-neutral text-fg-neutral-secondary'"
      class="aspect-[2/1] rounded-default border border-border flex items-center justify-center p-base"
    >
      <button v-if="logo" type="button" class="h-full max-w-full flex items-center justify-center cursor-zoom-in" :aria-label="`View ${label}`" @click="open({ ...logo, alt_text: label })">
        <img :src="logo.url" :alt="label" class="max-h-full max-w-full object-contain" />
      </button>
      <span v-else class="text-sm">No logo yet</span>
    </div>
    <div class="flex items-center justify-between gap-xs">
      <span class="text-sm font-medium">{{ label }}</span>
      <div class="flex gap-xxs">
        <TertiaryButton v-if="logo" size="sm" @click="emit('remove')">Remove</TertiaryButton>
        <AddMedia @insert="emit('pick', $event[0])">
          <SecondaryButton size="sm">{{ logo ? 'Change' : 'Upload' }}</SecondaryButton>
        </AddMedia>
      </div>
    </div>
  </div>
</template>

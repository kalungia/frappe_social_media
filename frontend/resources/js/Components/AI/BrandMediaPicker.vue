<script setup>
import { computed, ref, watch } from 'vue'
import { router } from '@inertiajs/vue3'
import DialogModal from '@/Components/Modal/DialogModal.vue'
import MediaSelectable from '@/Components/Media/MediaSelectable.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import TertiaryButton from '@/Components/Button/TertiaryButton.vue'

const props = defineProps({
  show: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['close', 'insert'])

const items = ref([])
const loading = ref(false)
const selected = ref([])

watch(
  () => props.show,
  (show) => {
    if (!show) return
    selected.value = []
    loading.value = true
    axios
      .get(route('social.ai.brandMedia'))
      .then((response) => (items.value = response.data.media))
      .finally(() => (loading.value = false))
  }
)

const toggle = (item) => {
  selected.value = selected.value.includes(item) ? selected.value.filter((other) => other !== item) : [...selected.value, item]
}

const roleLabel = (role) => (role ? role.charAt(0).toUpperCase() + role.slice(1) : '')

const insert = () => {
  emit('insert', selected.value)
  emit('close')
}

const empty = computed(() => !loading.value && !items.value.length)
</script>
<template>
  <DialogModal :show="show" max-width="3xl" :scrollable-body="true" z-index-class="z-40" @close="emit('close')">
    <template #header>From your brand kit</template>
    <template #body>
      <div v-if="loading" class="py-l text-center text-fg-neutral-secondary">Loading…</div>
      <div v-else-if="empty" class="py-l text-center text-fg-neutral-secondary">
        Your brand kit has no images yet.
        <button type="button" class="text-link underline" @click="router.visit(route('social.brandKit.index'))">Add logos and backgrounds</button>
      </div>
      <div v-else class="grid grid-cols-3 sm:grid-cols-4 gap-s">
        <MediaSelectable
          v-for="item in items"
          :key="item.id"
          :active="selected.includes(item)"
          :has-selection="selected.length > 0"
          @click="toggle(item)"
        >
          <img :src="item.thumb_url || item.url" :alt="item.name" class="aspect-square w-full rounded-default object-cover bg-container-neutral" />
          <span class="mt-xxs block truncate text-xs text-fg-neutral-secondary">{{ roleLabel(item.role) }}</span>
        </MediaSelectable>
      </div>
    </template>
    <template #footer>
      <TertiaryButton @click="emit('close')">Cancel</TertiaryButton>
      <PrimaryButton :disabled="!selected.length" @click="insert">Add {{ selected.length || '' }}</PrimaryButton>
    </template>
  </DialogModal>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import DialogModal from '@/Components/Modal/DialogModal.vue'
import PostPreviewProviders from '@/Components/Post/PostPreviewProviders.vue'
import AccountSwitch from '@/Components/AI/AccountSwitch.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'

const props = defineProps({
  show: {
    type: Boolean,
    default: false
  },
  post: {
    type: Object,
    default: null
  }
})

const emit = defineEmits(['close'])

const accounts = computed(() => props.post?.accounts || [])
const selected = ref(null)

watch(
  () => [props.show, accounts.value],
  () => {
    if (!accounts.value.some((account) => account.id === selected.value)) selected.value = accounts.value[0]?.id ?? null
  },
  { immediate: true }
)

const shown = computed(() => accounts.value.filter((account) => account.id === selected.value))
</script>
<template>
  <DialogModal :show="show" max-width="lg" :scrollable-body="true" z-index-class="z-40" @close="emit('close')">
    <template #header>Preview</template>
    <template #body>
      <div v-if="post" class="flex flex-col gap-m">
        <div v-if="accounts.length > 1" class="flex flex-col gap-xs">
          <div class="text-xs font-medium text-fg-neutral-secondary">View as</div>
          <AccountSwitch v-model="selected" :accounts="accounts" />
        </div>
        <PostPreviewProviders :accounts="shown" :versions="post.versions" />
      </div>
    </template>
    <template #footer>
      <SecondaryButton @click="emit('close')">Close</SecondaryButton>
    </template>
  </DialogModal>
</template>

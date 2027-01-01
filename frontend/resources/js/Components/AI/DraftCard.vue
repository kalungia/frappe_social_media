<script setup>
import { computed, ref, watch } from 'vue'
import { router } from '@inertiajs/vue3'
import useChatDrafts from '@/Composables/useChatDrafts'
import useLightbox from '@/Composables/useLightbox'
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import { providerAppearance } from '@/Constants/ProviderAppearance'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import TertiaryButton from '@/Components/Button/TertiaryButton.vue'
import DraftPreviewModal from '@/Components/AI/DraftPreviewModal.vue'
import EyeMini from '@/Icons/EyeMini.vue'
import PencilSquareMini from '@/Icons/PencilSquareMini.vue'

const props = defineProps({
  post: {
    type: String,
    required: true
  },
  version: {
    type: Number,
    default: 0
  },
  current: {
    type: String,
    default: null
  }
})

const { drafts, load } = useChatDrafts()
const { open } = useLightbox()

watch(() => [props.post, props.version], () => load(props.post, props.version), { immediate: true })

const draft = computed(() => drafts[props.post]?.post || null)
const missing = computed(() => drafts[props.post]?.missing)
const original = computed(() => draft.value?.versions.find((version) => version.is_original) || draft.value?.versions[0])

const text = computed(() => {
  const html = (original.value?.content || []).map((item) => item.body || '').join('')
  const box = document.createElement('div')
  box.innerHTML = html.replace(/<\/div>/g, '</div>\n')
  return box.textContent.trim()
})

const media = computed(() => original.value?.content.flatMap((item) => item.media || []) || [])

const previewing = ref(false)
</script>
<template>
  <div class="rounded-default border border-border bg-surface shadow-card p-s flex flex-col gap-s">
    <div v-if="missing" class="text-fg-neutral-secondary">This draft was deleted.</div>
    <template v-else-if="draft">
      <div class="flex items-center justify-between gap-s">
        <div class="flex items-center gap-xs min-w-0">
          <span class="text-xs font-medium text-fg-neutral-secondary shrink-0">Draft</span>
          <div class="flex flex-wrap gap-xxs">
            <span
              v-for="account in draft.accounts.slice(0, 6)"
              :key="account.id"
              v-tooltip="`${account.name} · ${account.provider_name || account.provider}`"
              :aria-label="`${account.name} on ${account.provider_name || account.provider}`"
              :class="providerAppearance(account.provider).badge"
              class="inline-flex size-6 items-center justify-center rounded-full p-1 text-white [&>svg]:size-full"
            >
              <ProviderIcon :provider="account.provider" inherit-color />
            </span>
          </div>
          <span v-if="draft.accounts.length > 6" class="text-xs text-fg-neutral-secondary">+{{ draft.accounts.length - 6 }}</span>
        </div>
      </div>

      <p class="line-clamp-4 whitespace-pre-line break-words text-fg-neutral-primary">{{ text || 'No text yet.' }}</p>

      <div v-if="media.length" class="flex flex-wrap gap-xs">
        <button
          v-for="(item, index) in media"
          :key="item.id"
          type="button"
          class="size-14 cursor-zoom-in"
          :aria-label="`View ${item.name}`"
          @click="open(media, index)"
        >
          <img :src="item.thumb_url || item.url" :alt="item.name" class="size-full rounded-square object-cover bg-container-neutral ring-1 ring-inset ring-border" />
        </button>
      </div>

      <div class="flex items-center justify-end gap-xs">
        <TertiaryButton size="sm" @click="previewing = true">
          <template #icon><EyeMini /></template>
          Preview
        </TertiaryButton>
        <SecondaryButton v-if="post !== current" size="sm" @click="router.visit(`${route('social.posts.edit', { post })}?chat=1`)">
          <template #icon><PencilSquareMini /></template>
          Open
        </SecondaryButton>
      </div>

      <DraftPreviewModal :show="previewing" :post="draft" @close="previewing = false" />
    </template>
    <div v-else class="flex flex-col gap-xs animate-pulse" aria-label="Loading the draft">
      <div class="h-3 w-1/3 rounded-sm bg-container-neutral-strong" />
      <div class="h-3 w-full rounded-sm bg-container-neutral-strong" />
      <div class="h-3 w-2/3 rounded-sm bg-container-neutral-strong" />
    </div>
  </div>
</template>

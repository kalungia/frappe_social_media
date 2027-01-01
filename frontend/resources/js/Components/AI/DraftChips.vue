<script setup>
import { computed, watch } from 'vue'
import useChatDrafts from '@/Composables/useChatDrafts'
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import { providerAppearance } from '@/Constants/ProviderAppearance'

const props = defineProps({
  items: {
    type: Array,
    required: true
  },
  drafts: {
    type: Array,
    default: () => []
  },
  selected: {
    type: String,
    default: null
  }
})

const emit = defineEmits(['select'])

const { drafts: cache, load } = useChatDrafts()

watch(() => props.items, (items) => items.forEach((item) => load(item.post, item.version)), { immediate: true, deep: true })

const chips = computed(() =>
  props.items.map(({ post }) => {
    const draft = cache[post]?.post
    const account = draft?.accounts?.[0]
    const number = props.drafts.indexOf(post) + 1 || null
    const network = account ? account.provider_name || account.provider : 'Draft'
    return {
      post,
      account,
      missing: cache[post]?.missing,
      label: `${network}${number ? ` · post ${number}` : ''}${draft?.accounts?.length > 1 ? ` +${draft.accounts.length - 1}` : ''}`
    }
  })
)
</script>
<template>
  <div class="flex flex-wrap gap-xs">
    <button
      v-for="chip in chips"
      :key="chip.post"
      type="button"
      :disabled="chip.missing"
      :aria-pressed="chip.post === selected"
      :class="chip.post === selected ? 'border-primary-500 bg-primary-50 text-primary-700' : 'border-border bg-surface hover:border-border-hover-neutral'"
      class="inline-flex items-center gap-xs rounded-full border py-xxs ps-xxs pe-s text-sm transition-colors disabled:opacity-60 disabled:line-through"
      @click="emit('select', chip.post)"
    >
      <span
        v-if="chip.account"
        :class="providerAppearance(chip.account.provider).badge"
        class="inline-flex size-5 items-center justify-center rounded-full p-[3px] text-white [&>svg]:size-full"
      >
        <ProviderIcon :provider="chip.account.provider" inherit-color />
      </span>
      <span v-else class="size-5 rounded-full bg-container-neutral" />
      {{ chip.label }}
    </button>
  </div>
</template>

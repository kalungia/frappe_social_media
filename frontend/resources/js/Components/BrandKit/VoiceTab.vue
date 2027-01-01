<script setup>
import { nextTick, ref, watch } from 'vue'
import { router } from '@inertiajs/vue3'
import useBrandKit from '@/Composables/useBrandKit'
import useNotifications from '@/Composables/useNotifications'
import Panel from '@/Components/Surface/Panel.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import PureButton from '@/Components/Button/PureButton.vue'
import Textarea from '@/Components/Form/Textarea.vue'
import Error from '@/Components/Form/Error.vue'
import StyleModal from '@/Components/BrandKit/StyleModal.vue'
import PencilSquareMini from '@/Icons/PencilSquareMini.vue'
import ChevronRightMini from '@/Icons/ChevronRightMini.vue'

const props = defineProps({
  kit: {
    type: Object,
    required: true
  }
})

const FIELDS = [
  { name: 'business_name', label: 'Business name', placeholder: 'Acme Bakery' },
  { name: 'tagline', label: 'Tagline', placeholder: 'Bread worth getting up for' },
  { name: 'what_you_do', label: 'What you do', placeholder: 'Sourdough and pastries, baked every morning in Leeds' },
  { name: 'audience', label: 'Who it’s for', placeholder: 'Locals and office workers nearby' },
  { name: 'tone', label: 'Tone', placeholder: 'Warm, playful, short' },
  { name: 'dos', label: 'Words you use', placeholder: 'Fresh today, proper, crust. Mention what is fresh today.' },
  { name: 'donts', label: 'Words to avoid', placeholder: 'No discount talk. Avoid “artisan”.' },
  { name: 'language', label: 'Spelling', placeholder: 'British English' },
  { name: 'hashtags', label: 'Hashtags', placeholder: '#AcmeBakery #Sourdough' },
  { name: 'website', label: 'Website', placeholder: 'https://acmebakery.com' },
  { name: 'call_to_action', label: 'Default call to action', placeholder: 'Order ahead on our website' }
]

const CHANNELS = [
  { key: 'posts', field: 'post_style', title: 'Posts', subtitle: 'Learns from your posts' },
  { key: 'replies', field: 'reply_style', title: 'Replies', subtitle: 'Learns from your replies' }
]

const { save, saving, errors } = useBrandKit()
const { notify } = useNotifications()
const editing = ref(false)
const draft = ref({})

const edit = () => {
  draft.value = Object.fromEntries(FIELDS.map((field) => [field.name, props.kit[field.name] || '']))
  errors.value = {}
  editing.value = true
  nextTick(() => document.getElementById(FIELDS[0].name)?.focus())
}

const cancel = () => {
  editing.value = false
  errors.value = {}
}

const submit = () => save('voice', draft.value, { onSuccess: () => (editing.value = false) })

const grow = (event) => {
  const el = event?.target || event
  if (!el?.style) return
  el.style.height = 'auto'
  el.style.height = `${el.scrollHeight + 2}px`
}
watch(editing, (on) => on && nextTick(() => document.querySelectorAll('[data-voice-field]').forEach(grow)))

const undoing = ref(null)
const undo = (field) => {
  undoing.value = field
  router.post(route('social.brandKit.undo'), { field }, {
    preserveScroll: true,
    preserveState: true,
    onSuccess: () => notify('success', 'Put back'),
    onError: (result) => notify('error', Object.values(result)[0] || 'Could not undo'),
    onFinish: () => (undoing.value = null)
  })
}

const channel = ref(null)
const subtitle = (item) => (props.kit[item.field] ? props.kit[item.field].split('\n')[0].replace(/^-\s*/, '') : item.subtitle)
</script>
<template>
  <div class="flex flex-col gap-base">
    <Panel>
      <template #title>How you sound</template>
      <template #description>The AI writer follows this every time it drafts.</template>
      <template #action>
        <div v-if="editing" class="flex gap-xs">
          <SecondaryButton size="sm" :disabled="saving" @click="cancel">Cancel</SecondaryButton>
          <PrimaryButton size="sm" :is-loading="saving" @click="submit">Save</PrimaryButton>
        </div>
        <SecondaryButton v-else size="sm" @click="edit">
          <template #icon><PencilSquareMini /></template>
          Edit
        </SecondaryButton>
      </template>

      <form class="divide-y divide-border border-t border-border text-sm" @submit.prevent="submit" @keydown.esc="editing && cancel()">
        <div v-for="field in FIELDS" :key="field.name" class="grid grid-cols-1 sm:grid-cols-3 gap-x-base gap-y-xxs py-s" :data-voice-row="field.name">
          <label :for="field.name" class="text-fg-neutral-secondary sm:pt-1.5" :class="{ 'sm:pt-0!': !editing }">{{ field.label }}</label>
          <div class="sm:col-span-2 min-w-0">
            <template v-if="editing">
              <Textarea
                :id="field.name"
                v-model="draft[field.name]"
                data-voice-field
                rows="1"
                :placeholder="field.placeholder"
                :error="!!errors[field.name]"
                class="resize-none overflow-hidden leading-relaxed"
                @input="grow"
              />
              <Error :message="errors[field.name]" />
            </template>
            <template v-else>
              <div v-if="kit[field.name]" class="whitespace-pre-wrap break-words leading-relaxed">{{ kit[field.name] }}</div>
              <div v-else class="text-fg-neutral-secondary">Not set</div>
              <div v-if="kit.changes?.[field.name] !== undefined" class="mt-xxs flex items-center gap-xs text-xs text-fg-neutral-secondary">
                <span>From your chats<template v-if="kit.changes[field.name]"> · {{ kit.changes[field.name] }}</template></span>
                <PureButton link-style size="sm" :disabled="undoing === field.name" class="text-xs!" @click="undo(field.name)">Undo</PureButton>
              </div>
            </template>
          </div>
        </div>
        <button type="submit" class="hidden" />
      </form>
    </Panel>

    <Panel>
      <template #title>How you write</template>
      <template #description>What the writers learned about each place you write. Open one to see or change it.</template>
      <div class="divide-y divide-border border-t border-border">
        <button
          v-for="item in CHANNELS"
          :key="item.key"
          type="button"
          class="w-full flex items-center gap-s py-s text-left text-sm group/row"
          @click="channel = item"
        >
          <span class="grow min-w-0">
            <span class="block font-medium text-fg-neutral-primary">{{ item.title }}</span>
            <span class="block truncate text-fg-neutral-secondary">{{ subtitle(item) }}</span>
          </span>
          <ChevronRightMini class="size-4 shrink-0 text-fg-neutral-secondary group-hover/row:text-fg-neutral-primary transition-colors" />
        </button>
      </div>
    </Panel>

    <StyleModal :channel="channel" :kit="kit" @close="channel = null" />
  </div>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue'
import { Link } from '@inertiajs/vue3'
import Panel from '@/Components/Surface/Panel.vue'
import IdeaRow from './IdeaRow.vue'
import PlusIcon from '@/Icons/PlusMini.vue'

const props = defineProps({
  section: { type: Object, required: true },
  networks: { type: Array, default: () => [] },
  updating: { type: Boolean, default: false },
  aiEnabled: { type: Boolean, default: false },
  busy: { type: String, default: null }
})

const emit = defineEmits(['draft', 'status', 'add'])

const adding = ref(false)
const angle = ref('')
const input = ref(null)

const link = computed(() => {
  if (props.section.kind === 'brand') return { href: route('social.brandKit.index', { tab: 'voice' }), label: 'Edit in Brand kit →' }
  if (props.section.kind === 'memory') return { href: route('social.brandKit.index', { tab: 'memory' }), label: 'See your Memory →' }
  if (props.section.kind === 'post') return { href: route('social.posts.index', { status: 'published' }), label: 'See your posts →' }
  return null
})

const open = async () => {
  adding.value = true
  await nextTick()
  input.value?.focus()
}

const submit = () => {
  const text = angle.value.trim()
  if (!text) return
  emit('add', { hook: text, source_type: props.section.type, source_ref: props.section.ref, source_text: props.section.text })
  angle.value = ''
  adding.value = false
}
</script>
<template>
  <Panel :with-padding="false">
    <div class="grid grid-cols-1 md:grid-cols-5">
      <div class="md:col-span-2 border-b md:border-b-0 md:border-r border-border p-base flex flex-col gap-s">
        <span class="self-start rounded-full bg-container-secondary px-s py-xxs text-xs font-medium text-primary-500">
          {{ section.label }}
        </span>
        <blockquote class="border-l-2 border-primary-200 pl-s text-fg-neutral-primary leading-relaxed line-clamp-6">
          “{{ section.text }}”
        </blockquote>
        <div v-if="section.meta" class="text-xs text-fg-neutral-secondary">{{ section.meta }}</div>
        <Link v-if="link" :href="link.href" class="mt-auto text-sm text-primary-500 hover:underline">{{ link.label }}</Link>
      </div>

      <div class="md:col-span-3 p-base">
        <div class="text-xs font-medium uppercase tracking-wide text-fg-neutral-secondary">Ideas from this</div>

        <div v-if="section.ideas.length" class="divide-y divide-border-light-neutral">
          <IdeaRow
            v-for="idea in section.ideas"
            :key="idea.id"
            :idea="idea"
            :networks="networks"
            :busy="busy === idea.id"
            @draft="(provider) => emit('draft', idea, provider)"
            @status="(status) => emit('status', idea, status)"
          />
        </div>
        <div v-else-if="updating" class="flex flex-col gap-s py-s">
          <div v-for="n in 3" :key="n" class="flex flex-col gap-xs">
            <div class="h-3 w-24 rounded-default bg-container-neutral animate-pulse"></div>
            <div class="h-4 rounded-default bg-container-neutral animate-pulse" :style="{ width: `${90 - n * 10}%` }"></div>
          </div>
        </div>
        <div v-else class="py-s text-sm text-fg-neutral-secondary">
          {{ aiEnabled ? 'No ideas from this yet. Press Update for some.' : 'Add your own angle on this below.' }}
        </div>

        <form v-if="adding" class="mt-s flex gap-xs" @submit.prevent="submit">
          <input
            ref="input"
            v-model="angle"
            type="text"
            maxlength="500"
            placeholder="Your angle on this, in a line"
            aria-label="Your own angle"
            class="h-9 min-w-0 grow rounded-default border border-border bg-surface px-s text-sm focus:border-primary-500 focus:outline-hidden"
            @keydown.esc="adding = false"
          />
          <button type="submit" :disabled="!angle.trim()" class="h-9 rounded-default bg-primary-500 px-base text-sm font-medium text-white disabled:opacity-50">Add</button>
          <button type="button" class="h-9 rounded-default px-s text-sm text-fg-neutral-secondary hover:bg-container-neutral" @click="adding = false">Cancel</button>
        </form>
        <button
          v-else
          type="button"
          class="mt-s inline-flex items-center gap-xxs text-sm text-fg-neutral-secondary hover:text-primary-500"
          @click="open"
        >
          <PlusIcon class="size-4" />
          I have my own angle
        </button>
      </div>
    </div>
  </Panel>
</template>

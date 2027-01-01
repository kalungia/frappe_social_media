<script setup>
import { computed, ref } from 'vue'
import { router } from '@inertiajs/vue3'
import useNotifications from '@/Composables/useNotifications'
import BrandSection from '@/Components/BrandKit/BrandSection.vue'
import RuleForm from '@/Components/BrandKit/RuleForm.vue'
import PureButton from '@/Components/Button/PureButton.vue'
import PencilSquareMini from '@/Icons/PencilSquareMini.vue'
import TrashMini from '@/Icons/TrashMini.vue'
import PlusMini from '@/Icons/PlusMini.vue'

const props = defineProps({
  kit: {
    type: Object,
    required: true
  }
})

const { notify } = useNotifications()

const groups = computed(() =>
  props.kit.categories
    .map((name) => ({ name, rules: props.kit.memory.filter((rule) => rule.category === name) }))
    .filter((group) => group.rules.length)
)

const editing = ref(null)
const busy = ref(false)
const error = ref('')

const open = (id) => {
  editing.value = id
  error.value = ''
}

const save = (values) => {
  busy.value = true
  const options = {
    preserveScroll: true,
    preserveState: true,
    onSuccess: () => (editing.value = null),
    onError: (errors) => (error.value = errors.fact || Object.values(errors)[0]),
    onFinish: () => (busy.value = false)
  }
  if (editing.value === 'new') {
    router.post(route('social.brandKit.memory.store'), values, options)
  } else {
    router.put(route('social.brandKit.memory.update', { fact: editing.value }), values, options)
  }
}

const remove = (rule) => {
  router.delete(route('social.brandKit.memory.delete', { fact: rule.id }), {
    preserveScroll: true,
    preserveState: true,
    onSuccess: () => notify('success', 'Rule deleted')
  })
}
</script>
<template>
  <BrandSection title="Memory" description="Rules the AI writer always follows. It adds some itself when you tell it something worth keeping.">
    <p v-if="!groups.length && editing !== 'new'" class="text-sm text-fg-neutral-secondary">No rules yet.</p>

    <section v-for="group in groups" :key="group.name" class="mb-base">
      <h3 class="text-sm font-semibold text-fg-neutral-primary mb-xxs">{{ group.name }}</h3>
      <ul class="flex flex-col divide-y divide-border">
        <li v-for="rule in group.rules" :key="rule.id" class="group/rule">
          <RuleForm
            v-if="editing === rule.id"
            :fact="rule.fact"
            :category="rule.category"
            :categories="kit.categories"
            :busy="busy"
            :error="error"
            @submit="save"
            @cancel="editing = null"
          />
          <div v-else class="flex items-start gap-s py-s">
            <p class="grow min-w-0 text-sm leading-relaxed break-words" :title="`${rule.source === 'AI' ? 'Added by the AI' : 'Added by you'} · ${rule.added}`">
              {{ rule.fact }}
            </p>
            <div class="flex shrink-0 gap-xxs opacity-0 group-hover/rule:opacity-100 focus-within:opacity-100 pointer-coarse:opacity-100 transition-opacity">
              <PureButton v-tooltip="'Edit'" :aria-label="`Edit: ${rule.fact}`" class="p-1! rounded-square!" @click="open(rule.id)">
                <template #icon><PencilSquareMini class="size-4" /></template>
              </PureButton>
              <PureButton v-tooltip="'Delete'" :aria-label="`Delete: ${rule.fact}`" destructive-on-hover class="p-1! rounded-square!" @click="remove(rule)">
                <template #icon><TrashMini class="size-4" /></template>
              </PureButton>
            </div>
          </div>
        </li>
      </ul>
    </section>

    <RuleForm
      v-if="editing === 'new'"
      :categories="kit.categories"
      submit-text="Add rule"
      :busy="busy"
      :error="error"
      @submit="save"
      @cancel="editing = null"
    />
    <button
      v-else
      type="button"
      class="inline-flex items-center gap-xxs text-sm font-medium text-link hover:underline"
      @click="open('new')"
    >
      <PlusMini class="size-4" />
      Add new rule
    </button>
  </BrandSection>
</template>

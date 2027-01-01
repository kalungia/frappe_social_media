<script setup>
import { ref } from 'vue'
import Input from '@/Components/Form/Input.vue'
import Select from '@/Components/Form/Select.vue'
import Error from '@/Components/Form/Error.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'

const props = defineProps({
  fact: { type: String, default: '' },
  category: { type: String, default: 'Other' },
  categories: { type: Array, required: true },
  submitText: { type: String, default: 'Save' },
  busy: { type: Boolean, default: false },
  error: { type: String, default: '' }
})

const emit = defineEmits(['submit', 'cancel'])

const LIMIT = 600

const text = ref(props.fact)
const group = ref(props.category)

const submit = () => {
  if (text.value.trim()) emit('submit', { fact: text.value.trim(), category: group.value })
}
</script>
<template>
  <form class="flex flex-col gap-xs py-xs" @submit.prevent="submit" @keydown.esc.prevent="emit('cancel')">
    <Input
      v-model="text"
      :maxlength="LIMIT"
      placeholder='A rule, like "no exclamation marks"'
      aria-label="Rule"
      :error="!!error"
      autofocus
    />
    <Error :message="error" />
    <div class="flex flex-wrap items-center gap-xs">
      <div class="w-56">
        <Select v-model="group" size="sm" aria-label="Category">
          <option v-for="name in categories" :key="name" :value="name">{{ name }}</option>
        </Select>
      </div>
      <div class="ms-auto flex gap-xs">
        <SecondaryButton size="sm" @click="emit('cancel')">Cancel</SecondaryButton>
        <PrimaryButton type="submit" size="sm" :is-loading="busy" :disabled="!text.trim()">{{ submitText }}</PrimaryButton>
      </div>
    </div>
  </form>
</template>

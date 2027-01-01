<script setup>
import { router } from '@inertiajs/vue3'
import { ref } from 'vue'
import useNotifications from '@/Composables/useNotifications'
import Panel from '@/Components/Surface/Panel.vue'
import Input from '@/Components/Form/Input.vue'
import InputHidden from '@/Components/Form/InputHidden.vue'
import Select from '@/Components/Form/Select.vue'
import Checkbox from '@/Components/Form/Checkbox.vue'
import Label from '@/Components/Form/Label.vue'
import LabelSuffix from '@/Components/Form/LabelSuffix.vue'
import Error from '@/Components/Form/Error.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import HorizontalGroup from '@/Components/Layout/HorizontalGroup.vue'
import ClipboardCard from '@/Components/Util/ClipboardCard.vue'

const props = defineProps({
  service: {
    type: String,
    required: true
  },
  name: {
    type: String,
    required: true
  },
  icon: {
    type: Object,
    required: true
  },
  iconClass: {
    type: String,
    default: ''
  },
  form: {
    type: Object,
    required: true
  },
  fields: {
    type: Array,
    required: true
  },
  appUrl: {
    type: String,
    required: true
  },
  appLabel: {
    type: String,
    required: true
  },
  notes: {
    type: Array,
    default: () => []
  },
  callbacks: {
    type: Array,
    required: true
  },
  showCallbacks: {
    type: Boolean,
    default: true
  }
})

const { notify } = useNotifications()
const errors = ref({})

const save = () => {
  errors.value = {}

  router.put(route('social.services.update', { service: props.service }), props.form, {
    preserveScroll: true,
    onSuccess() {
      notify('success', `${props.name} service has been saved`)
    },
    onError: err => {
      errors.value = err
    }
  })
}
</script>
<template>
  <Panel>
    <template #title>
      <div class="flex items-center">
        <span class="mr-xs"><component :is="icon" :class="iconClass" /></span>
        <span>{{ name }}</span>
      </div>
    </template>

    <template #description>
      <p>
        <a :href="appUrl" class="link" target="_blank" rel="noopener">{{ appLabel }}</a>.
      </p>
      <p v-for="note in notes" :key="note" class="mt-xs">{{ note }}</p>
    </template>

    <HorizontalGroup
      v-for="(field, index) in fields"
      :key="field.key"
      :class="{ 'mt-base': index > 0 }"
    >
      <template #title>
        <Label :for="`${service}-${field.key}`">
          {{ field.label }}
          <LabelSuffix danger>*</LabelSuffix>
        </Label>
      </template>

      <Select
        v-if="field.type === 'select'"
        :id="`${service}-${field.key}`"
        v-model="form.configuration[field.key]"
        :error="errors[`configuration.${field.key}`] !== undefined"
      >
        <option v-for="choice in field.choices" :key="choice.value" :value="choice.value">
          {{ choice.label }}
        </option>
      </Select>

      <InputHidden
        v-else-if="field.type === 'secret'"
        :id="`${service}-${field.key}`"
        v-model="form.configuration[field.key]"
        :error="errors[`configuration.${field.key}`] !== undefined"
        autocomplete="new-password"
      />

      <Input
        v-else
        :id="`${service}-${field.key}`"
        v-model="form.configuration[field.key]"
        :error="errors[`configuration.${field.key}`] !== undefined"
        type="text"
        autocomplete="off"
      />

      <template #footer>
        <p v-if="field.help" class="text-xs text-fg-neutral-secondary">{{ field.help }}</p>
        <Error :message="errors[`configuration.${field.key}`]" />
      </template>
    </HorizontalGroup>

    <HorizontalGroup class="mt-base">
      <template #title>Status</template>

      <Label wraps-control>
        <Checkbox v-model:checked="form.active" />
        Active
      </Label>

      <template #footer>
        <Error :message="errors.active" />
      </template>
    </HorizontalGroup>

    <PrimaryButton class="mt-base" @click="save">Save</PrimaryButton>
  </Panel>

  <Panel v-if="showCallbacks" class="mt-base">
    <template #title>{{ callbacks.length > 1 ? 'Callback URLs' : 'Callback URL' }}</template>
    <template #description>Add {{ callbacks.length > 1 ? 'these addresses' : 'this address' }} to the app's allowed redirect URLs.</template>

    <div class="flex flex-col gap-s">
      <div v-for="callback in callbacks" :key="callback.provider">
        <div v-if="callbacks.length > 1" class="mb-xs text-sm font-medium">{{ callback.label }}</div>
        <ClipboardCard full-width>
          {{ route('social.callbackSocialProvider', { provider: callback.provider }) }}
        </ClipboardCard>
      </div>
    </div>
  </Panel>
</template>

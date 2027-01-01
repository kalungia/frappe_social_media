<script setup>
import { computed } from 'vue'
import Input from '@/Components/Form/Input.vue'
import InputHidden from '@/Components/Form/InputHidden.vue'
import Select from '@/Components/Form/Select.vue'
import Label from '@/Components/Form/Label.vue'
import Error from '@/Components/Form/Error.vue'
import Alert from '@/Components/Util/Alert.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import { SERVICE_SETUP_APPS } from '@/Constants/ServiceSetup'

const props = defineProps({
  app: {
    type: String,
    required: true
  },
  form: {
    type: Object,
    required: true
  },
  labels: {
    type: Array,
    required: true
  },
  errors: {
    type: Object,
    default: () => ({})
  },
  check: {
    type: Object,
    default: null
  },
  isChecking: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['check'])

const config = computed(() => SERVICE_SETUP_APPS[props.app])

const checkVariant = computed(() => {
  return { valid: 'success', invalid: 'error', unverified: 'warning' }[props.check?.status] || 'info'
})

const canCheck = computed(() => Boolean(props.form.client_id && props.form.client_secret))
</script>
<template>
  <div class="flex flex-col gap-s rounded-default border border-border bg-surface p-m">
    <div>
      <Label :for="`${app}-client-id`" class="mb-xxs">{{ labels[0] }}</Label>
      <Input
        :id="`${app}-client-id`"
        v-model="form.client_id"
        :error="errors.client_id !== undefined"
        autocomplete="off"
        spellcheck="false"
      />
      <Error :message="errors.client_id" class="mt-xxs" />
    </div>

    <div>
      <Label :for="`${app}-client-secret`" class="mb-xxs">{{ labels[1] }}</Label>
      <InputHidden
        :id="`${app}-client-secret`"
        v-model="form.client_secret"
        :error="errors.client_secret !== undefined"
        autocomplete="new-password"
      />
      <Error :message="errors.client_secret" class="mt-xxs" />
    </div>

    <div v-for="field in config.extra || []" :key="field.key">
      <Label :for="`${app}-${field.key}`" class="mb-xxs">{{ field.label }}</Label>
      <Select
        :id="`${app}-${field.key}`"
        v-model="form.extra[field.key]"
        :error="errors[field.key] !== undefined"
      >
        <option v-for="choice in field.choices" :key="choice.value" :value="choice.value">
          {{ choice.label }}
        </option>
      </Select>
      <Error :message="errors[field.key]" class="mt-xxs" />
    </div>

    <div class="flex flex-col items-start gap-s">
      <SecondaryButton size="sm" :disabled="!canCheck" :is-loading="isChecking" @click="emit('check')">
        Check keys
      </SecondaryButton>

      <Alert v-if="check" :variant="checkVariant" :closeable="false" class="w-full" role="status">
        {{ check.message }}
      </Alert>
    </div>
  </div>
</template>

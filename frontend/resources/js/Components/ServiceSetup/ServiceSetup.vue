<script setup>
import { computed, reactive, ref, watch } from 'vue'
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import TertiaryButton from '@/Components/Button/TertiaryButton.vue'
import Alert from '@/Components/Util/Alert.vue'
import SetupGuide from '@/Components/ServiceSetup/SetupGuide.vue'
import SetupKeys from '@/Components/ServiceSetup/SetupKeys.vue'
import ChevronDownIcon from '@/Icons/ChevronDownMini.vue'
import {
  OPTIONAL_SETUP_APPS,
  PROVIDER_SETUP_APP,
  SERVICE_SETUP_APPS
} from '@/Constants/ServiceSetup'

const props = defineProps({
  provider: {
    type: String,
    required: true
  },
  info: {
    type: Object,
    required: true
  },
  isConnecting: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['back', 'connect'])

const app = computed(() => PROVIDER_SETUP_APP[props.provider])
const config = computed(() => SERVICE_SETUP_APPS[app.value])

const optionalApps = computed(() => {
  return (OPTIONAL_SETUP_APPS[app.value] || []).filter(item => !props.info.apps[item]?.ready)
})

const newForm = name => {
  const extra = {}

  for (const field of SERVICE_SETUP_APPS[name].extra || []) {
    extra[field.key] = props.info.apps[name]?.extra?.[field.key] || field.default
  }

  return { client_id: props.info.apps[name]?.client_id || '', client_secret: '', extra }
}

const forms = reactive({})
const errors = reactive({})
const checks = reactive({})
const checking = reactive({})
const expanded = reactive({})

for (const name of [app.value, ...optionalApps.value]) {
  forms[name] = newForm(name)
  errors[name] = {}
  checks[name] = null
  checking[name] = false

  watch(
    () => [forms[name].client_id, forms[name].client_secret],
    () => {
      checks[name] = null
    }
  )
}

const isSaving = ref(false)
const saveError = ref('')

const payload = name => ({
  client_id: forms[name].client_id.trim(),
  client_secret: forms[name].client_secret.trim(),
  extra: forms[name].extra
})

const firstErrors = data => {
  return Object.fromEntries(
    Object.entries(data?.errors || {}).map(([key, value]) => [
      key,
      Array.isArray(value) ? value[0] : value
    ])
  )
}

const check = name => {
  checking[name] = true
  errors[name] = {}

  axios
    .post(route('social.services.setup.check', { app: name }), payload(name))
    .then(response => {
      errors[name] = response.data.errors || {}
      checks[name] = response.data.errors ? null : response.data
    })
    .catch(() => {
      checks[name] = {
        status: 'unverified',
        message: 'We couldn’t check the keys right now. You can still continue.'
      }
    })
    .finally(() => {
      checking[name] = false
    })
}

const store = name => {
  return axios
    .post(route('social.services.setup.store', { app: name }), payload(name))
    .then(() => true)
    .catch(error => {
      errors[name] = firstErrors(error.response?.data)

      if (!Object.keys(errors[name]).length) {
        saveError.value = error.response?.data?.message || 'The keys could not be saved. Try again.'
      }

      return false
    })
}

const isFilled = name => Boolean(forms[name].client_id.trim() || forms[name].client_secret.trim())

const saveAndConnect = async () => {
  isSaving.value = true
  saveError.value = ''

  for (const name of Object.keys(errors)) {
    errors[name] = {}
  }

  const names = [...optionalApps.value.filter(name => expanded[name] && isFilled(name)), app.value]

  for (const name of names) {
    if (!(await store(name))) {
      expanded[name] = true
      isSaving.value = false

      return
    }
  }

  isSaving.value = false
  emit('connect', props.provider)
}

const canSave = computed(() => {
  return Boolean(forms[app.value].client_id.trim() && forms[app.value].client_secret.trim())
})
</script>
<template>
  <div>
    <div class="flex items-start gap-s">
      <span
        class="flex size-11 shrink-0 items-center justify-center rounded-default bg-container-neutral [&>svg]:size-6"
      >
        <ProviderIcon :provider="provider" />
      </span>

      <div class="min-w-0">
        <h3 class="text-base font-semibold text-fg-neutral-primary">{{ config.title }}</h3>
        <p class="mt-xxs text-sm text-fg-neutral-secondary">{{ config.intro }}</p>
      </div>
    </div>

    <SetupGuide :app="app" :info="info" class="mt-base">
      <template #keys>
        <SetupKeys
          :app="app"
          :form="forms[app]"
          :labels="info.apps[app].labels"
          :errors="errors[app]"
          :check="checks[app]"
          :is-checking="checking[app]"
          @check="check(app)"
        />
      </template>
    </SetupGuide>

    <div
      v-for="name in optionalApps"
      :key="name"
      class="mt-m rounded-default border border-border"
    >
      <button
        type="button"
        class="flex w-full items-center gap-s rounded-default p-m text-left hover:bg-container-neutral focus-visible:shadow-focus outline-hidden transition-colors"
        :aria-expanded="expanded[name] ? 'true' : 'false'"
        @click="expanded[name] = !expanded[name]"
      >
        <span class="[&>svg]:size-5"><ProviderIcon :provider="SERVICE_SETUP_APPS[name].icon" /></span>
        <span class="min-w-0 grow">
          <span class="block text-sm font-medium text-fg-neutral-primary">
            {{ SERVICE_SETUP_APPS[name].optionalTitle }}
            <span class="font-normal text-fg-neutral-secondary">(optional)</span>
          </span>
          <span class="block text-xs text-fg-neutral-secondary">
            {{ SERVICE_SETUP_APPS[name].optionalText }}
          </span>
        </span>
        <ChevronDownIcon
          class="shrink-0 text-fg-neutral-secondary transition-transform"
          :class="{ 'rotate-180': expanded[name] }"
        />
      </button>

      <div v-if="expanded[name]" class="border-t border-border p-m">
        <SetupGuide :app="name" :info="info">
          <template #keys>
            <SetupKeys
              :app="name"
              :form="forms[name]"
              :labels="info.apps[name].labels"
              :errors="errors[name]"
              :check="checks[name]"
              :is-checking="checking[name]"
              @check="check(name)"
            />
          </template>
        </SetupGuide>
      </div>
    </div>

    <Alert v-if="saveError" variant="error" :closeable="false" class="mt-m" role="alert">
      {{ saveError }}
    </Alert>

    <div class="mt-base flex items-center justify-between gap-xs border-t border-border pt-m">
      <TertiaryButton :disabled="isSaving || isConnecting" @click="emit('back')">Back</TertiaryButton>

      <PrimaryButton
        :disabled="!canSave || isSaving || isConnecting"
        :is-loading="isSaving || isConnecting"
        @click="saveAndConnect"
      >
        Save and connect
      </PrimaryButton>
    </div>
  </div>
</template>

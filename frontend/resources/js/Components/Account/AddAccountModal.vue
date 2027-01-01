<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { router, usePage } from '@inertiajs/vue3'
import useNotifications from '@/Composables/useNotifications'
import DialogModal from '@/Components/Modal/DialogModal.vue'
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import Input from '@/Components/Form/Input.vue'
import Radio from '@/Components/Form/Radio.vue'
import HorizontalGroup from '@/Components/Layout/HorizontalGroup.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import TertiaryButton from '@/Components/Button/TertiaryButton.vue'
import GhostButton from '@/Components/Button/GhostButton.vue'
import Preloader from '@/Components/Util/Preloader.vue'
import mastodonLogo from '@img/servers/mastodon.png'
import indiewebLogo from '@img/servers/indieweb.png'
import fosstodonLogo from '@img/servers/fosstodon.png'
import pixelfedLogo from '@img/servers/pixelfed.png'
import blueskyLogo from '@img/servers/bluesky.png'
import ServiceSetup from '@/Components/ServiceSetup/ServiceSetup.vue'
import KeyIcon from '@/Icons/KeyMini.vue'
import { PROVIDER_SETUP_APP } from '@/Constants/ServiceSetup'

const props = defineProps({
  show: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['close'])

const page = usePage()

const { notify } = useNotifications()

const catalogue = [
  {
    provider: 'facebook_page',
    name: 'Facebook',
    entity: 'Page',
    service: 'facebook'
  },
  {
    provider: 'instagram',
    name: 'Instagram',
    entity: 'Professional account',
    service: 'instagram'
  },
  {
    provider: 'threads',
    name: 'Threads',
    entity: 'Profile',
    service: 'threads'
  },
  {
    provider: 'linkedin',
    name: 'LinkedIn',
    entity: 'Profile',
    service: 'linkedin'
  },
  {
    provider: 'linkedin_page',
    name: 'LinkedIn',
    entity: 'Company page',
    service: 'linkedin_page'
  },
  {
    provider: 'tiktok',
    name: 'TikTok',
    entity: 'Profile',
    service: 'tiktok'
  },
  {
    provider: 'youtube',
    name: 'YouTube',
    entity: 'Channel',
    service: 'google'
  },
  {
    provider: 'gbp',
    name: 'Google Business',
    entity: 'Location',
    service: 'google'
  },
  {
    provider: 'mastodon',
    name: 'Mastodon',
    entity: 'Profile',
    createAppRoute: 'social.services.createMastodonApp',
    servers: [
      { host: 'mastodon.social', label: 'mastodon.social', logo: mastodonLogo },
      { host: 'mstdn.social', label: 'mstdn.social', logo: mastodonLogo },
      { host: 'indieweb.social', label: 'indieweb.social', logo: indiewebLogo },
      { host: 'fosstodon.org', label: 'fosstodon.org', logo: fosstodonLogo }
    ]
  },
  {
    provider: 'pixelfed',
    name: 'Pixelfed',
    entity: 'Profile',
    createAppRoute: 'social.services.createPixelfedApp',
    servers: [
      { host: 'pixelfed.social', label: 'pixelfed.social', logo: pixelfedLogo },
      { host: 'gram.social', label: 'gram.social', logo: pixelfedLogo },
      { host: 'pixelfed.art', label: 'pixelfed.art', logo: pixelfedLogo }
    ]
  },
  {
    provider: 'bluesky',
    name: 'Bluesky',
    entity: 'Profile',
    service: 'bluesky',
    customServerUrl: true,
    servers: [{ host: 'bsky.social', label: 'Bluesky', logo: blueskyLogo }]
  },
  {
    provider: 'twitter',
    name: 'X',
    entity: 'Profile',
    service: 'twitter'
  }
]

const isServiceReady = item => {
  return Boolean(
    page.props.is_service_active?.[item.service] && page.props.is_configured_service?.[item.service]
  )
}

const isReady = item => !item.service || !PROVIDER_SETUP_APP[item.provider] || isServiceReady(item)

const providers = computed(() => {
  return catalogue.filter(
    item => !item.service || PROVIDER_SETUP_APP[item.provider] || page.props.is_service_active?.[item.service]
  )
})

const canSetUpServices = computed(() => Boolean(page.props.can_set_up_services))

const setupProvider = ref(null)
const setupInfo = ref(null)
const isLoadingSetup = ref(false)

const selectedProvider = ref(null)
const serverChoice = ref('')
const customServer = ref('')
const isConnecting = ref(false)

const isCustomServer = computed(() => serverChoice.value === 'custom')

const resolvedServer = computed(() => {
  if (!isCustomServer.value) {
    return serverChoice.value
  }

  if (selectedProvider.value?.customServerUrl) {
    return customServer.value.trim()
  }

  return customServer.value
    .trim()
    .replace(/^https?:\/\//i, '')
    .replace(/\/.*$/, '')
})

const stopConnecting = () => {
  isConnecting.value = false
}

const handlePageShow = event => {
  if (event.persisted) {
    stopConnecting()
  }
}

onMounted(() => window.addEventListener('pageshow', handlePageShow))
onBeforeUnmount(() => window.removeEventListener('pageshow', handlePageShow))

const canSubmit = computed(() => Boolean(resolvedServer.value) && !isConnecting.value)

const openSetup = item => {
  setupProvider.value = item

  if (!canSetUpServices.value) {
    return
  }

  isLoadingSetup.value = true

  axios
    .get(route('social.services.setup.index'))
    .then(response => {
      setupInfo.value = response.data
    })
    .catch(() => {
      setupProvider.value = null
      notify('error', 'The setup could not be opened. Try again!')
    })
    .finally(() => {
      isLoadingSetup.value = false
    })
}

const connectAfterSetup = () => {
  isConnecting.value = true

  redirectToProvider(setupProvider.value.provider, {})
}

const selectProvider = item => {
  if (!isReady(item)) {
    openSetup(item)

    return
  }

  if (item.servers) {
    selectedProvider.value = item
    serverChoice.value = item.servers[0].host

    return
  }

  isConnecting.value = true

  redirectToProvider(item.provider, {})
}

const redirectToProvider = (provider, data) => {
  router.post(route('social.accounts.add', { provider }), data, {
    onSuccess: stopConnecting,
    onError: errors => {
      stopConnecting()
      notify('error', Object.values(errors)[0])
    },
    onCancel: stopConnecting
  })
}

const back = () => {
  selectedProvider.value = null
  setupProvider.value = null
  setupInfo.value = null
  serverChoice.value = ''
  customServer.value = ''
  isConnecting.value = false
}

const connect = () => {
  if (!canSubmit.value) {
    return
  }

  isConnecting.value = true

  const server = resolvedServer.value
  const provider = selectedProvider.value.provider

  if (!selectedProvider.value.createAppRoute) {
    redirectToProvider(
      provider,
      isCustomServer.value ? { service: 'custom', server } : { service: provider }
    )

    return
  }

  axios
    .post(route(selectedProvider.value.createAppRoute), { server })
    .then(() => {
      redirectToProvider(provider, { server })
    })
    .catch(error => {
      stopConnecting()
      notify('error', error.response?.data?.errors?.server?.[0] || 'The server could not be reached. Try again!')
    })
}

watch(
  () => props.show,
  value => {
    if (!value) {
      back()
    }
  }
)
</script>
<template>
  <DialogModal :show="show" max-width="2xl" :closeable="true" @close="emit('close')">
    <template #header>Connect account</template>

    <template #body>
      <Preloader v-if="isConnecting" size="lg" :opacity="75" :rounded="true" />

      <template v-if="setupProvider">
        <Preloader v-if="isLoadingSetup" size="lg" :opacity="75" :rounded="true" />

        <ServiceSetup
          v-if="canSetUpServices && setupInfo"
          :provider="setupProvider.provider"
          :info="setupInfo"
          :is-connecting="isConnecting"
          @back="back"
          @connect="connectAfterSetup"
        />

        <div v-else-if="!canSetUpServices" class="flex flex-col items-center px-base py-l text-center">
          <span
            class="flex size-12 items-center justify-center rounded-full bg-container-neutral [&>svg]:size-6"
          >
            <ProviderIcon :provider="setupProvider.provider" />
          </span>
          <h3 class="mt-m text-base font-semibold text-fg-neutral-primary">
            {{ setupProvider.name }} isn’t set up yet
          </h3>
          <p class="mt-xs max-w-sm text-sm text-fg-neutral-secondary">
            Ask a site admin to set up {{ setupProvider.name }}. It takes them a few minutes, and
            after that you can connect your account in one click.
          </p>
          <TertiaryButton class="mt-base" @click="back">Back</TertiaryButton>
        </div>

        <div v-else class="min-h-64" />
      </template>

      <template v-else-if="!selectedProvider">
        <div class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-s">
          <GhostButton
            v-for="item in providers"
            :key="item.provider"
            class="justify-center items-start! px-s! py-s!"
            @click="selectProvider(item)"
          >
            <span class="flex flex-col items-center gap-xxs">
              <span class="[&>svg]:size-8">
                <ProviderIcon :provider="item.provider" />
              </span>
              <span class="mt-xxs text-sm font-medium text-fg-neutral-primary text-center">
                {{ item.name }}
              </span>
              <span class="text-xs font-normal text-fg-neutral-secondary text-center">
                {{ item.entity }}
              </span>
              <span
                v-if="!isReady(item)"
                class="mt-xxs inline-flex items-center gap-1 rounded-full bg-container-neutral px-xs py-px text-[11px] font-medium text-fg-neutral-secondary"
              >
                <KeyIcon class="size-3!" aria-hidden="true" />
                {{ canSetUpServices ? 'Set up' : 'Not set up' }}
              </span>
            </span>
          </GhostButton>
        </div>

      </template>

      <template v-else>
        <div class="flex items-center gap-s p-s rounded-default bg-container-neutral">
          <span class="[&>svg]:size-8">
            <ProviderIcon :provider="selectedProvider.provider" />
          </span>
          <span class="flex flex-col">
            <span class="text-sm font-semibold">{{ selectedProvider.name }}</span>
            <span class="text-xs text-fg-neutral-secondary">{{ selectedProvider.entity }}</span>
          </span>
        </div>

        <div class="mt-base">
          <div class="text-sm font-medium">Choose your server</div>

          <div class="mt-xs grid grid-cols-1 sm:grid-cols-3 gap-xs">
            <label
              v-for="server in selectedProvider.servers"
              :key="server.host"
              class="grid grid-cols-[7fr_3fr] gap-s p-s rounded-default border cursor-pointer transition ease-in-out duration-200"
              :class="
                serverChoice === server.host
                  ? 'border-primary-500 bg-container-accent'
                  : 'border-border hover:bg-container-neutral'
              "
              @keydown.enter.prevent="serverChoice = server.host"
            >
              <span class="flex flex-col items-start gap-xs">
                <Radio v-model:checked="serverChoice" :value="server.host" />
                <span class="w-full text-sm font-medium text-left truncate">
                  {{ server.label }}
                </span>
              </span>

              <span class="flex items-center justify-center">
                <img :src="server.logo" alt="" class="size-12" />
              </span>
            </label>

            <label
              class="grid grid-cols-[7fr_3fr] gap-s p-s rounded-default border cursor-pointer transition ease-in-out duration-200"
              :class="
                isCustomServer
                  ? 'border-primary-500 bg-container-accent'
                  : 'border-border hover:bg-container-neutral'
              "
              @keydown.enter.prevent="serverChoice = 'custom'"
            >
              <span class="flex flex-col items-start gap-xs">
                <Radio v-model:checked="serverChoice" value="custom" />
                <span class="w-full text-sm font-medium text-left truncate">Custom</span>
              </span>
            </label>
          </div>
        </div>

        <HorizontalGroup v-if="isCustomServer" class="mt-base">
          <template #title>Enter your {{ selectedProvider.name }} server</template>
          <Input
            v-model="customServer"
            :type="selectedProvider.customServerUrl ? 'url' : 'text'"
            :placeholder="selectedProvider.customServerUrl ? 'https://example.com' : 'example.server'"
            :autofocus="true"
            @keyup.enter="connect"
          />
        </HorizontalGroup>

        <div class="mt-base flex justify-between gap-xs">
          <TertiaryButton :disabled="isConnecting" @click="back">Back</TertiaryButton>

          <PrimaryButton :disabled="!canSubmit" :is-loading="isConnecting" @click="connect">
            Next
          </PrimaryButton>
        </div>
      </template>
    </template>
  </DialogModal>
</template>

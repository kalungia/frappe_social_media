<script setup>
import AdminLayout from '@/Layouts/Admin.vue'
import { ref, markRaw, defineAsyncComponent, onMounted } from 'vue'
import { Head, useForm } from '@inertiajs/vue3'
import SidebarContent from '@/Layouts/Child/SidebarContent.vue'
import PageHeader from '@/Components/DataDisplay/PageHeader.vue'
import MenuItem from '@/Components/Sidebar/MenuItem.vue'
import MenuGroupHeader from '@/Components/Sidebar/MenuGroupHeader.vue'
import MenuGroupBody from '@/Components/Sidebar/MenuGroupBody.vue'
import FacebookIcon from '@/Icons/Facebook.vue'
import TwitterIcon from '@/Icons/Twitter.vue'
import UnsplashIcon from '@/Icons/Unsplash.vue'
import GiphyIcon from '@/Icons/Giphy.vue'
import BlueskyIcon from '@/Icons/Bluesky.vue'
import MastodonIcon from '@/Icons/Mastodon.vue'
import PixelfedIcon from '@/Icons/Pixelfed.vue'
import InstagramIcon from '@/Icons/Instagram.vue'
import ThreadsIcon from '@/Icons/Threads.vue'
import LinkedinIcon from '@/Icons/Linkedin.vue'
import TikTokIcon from '@/Icons/TikTok.vue'
import GoogleIcon from '@/Icons/Google.vue'
import Panel from '@/Components/Surface/Panel.vue'
import SetupGuide from '@/Components/ServiceSetup/SetupGuide.vue'
import { SERVICE_SETUP_APP, SERVICE_SETUP_APPS } from '@/Constants/ServiceSetup'

defineOptions({ layout: AdminLayout })

const TwitterServiceForm = defineAsyncComponent(
  () => import('@/Components/ServiceForm/TwitterServiceForm.vue')
)
const FacebookServiceForm = defineAsyncComponent(
  () => import('@/Components/ServiceForm/FacebookServiceForm.vue')
)
const BlueskyServiceForm = defineAsyncComponent(
  () => import('@/Components/ServiceForm/BlueskyServiceForm.vue')
)
const OAuthServiceForm = defineAsyncComponent(
  () => import('@/Components/ServiceForm/OAuthServiceForm.vue')
)
const ServerAppsManager = defineAsyncComponent(
  () => import('@/Components/ServiceForm/ServerAppsManager.vue')
)
const UnsplashServiceForm = defineAsyncComponent(
  () => import('@/Components/ServiceForm/UnsplashServiceForm.vue')
)
const GiphyServiceForm = defineAsyncComponent(
  () => import('@/Components/ServiceForm/GiphyServiceForm.vue')
)

const pageTitle = 'Third Party Services'

const props = defineProps(['services', 'mastodonServers', 'pixelfedServers'])

const form = useForm(props.services)

const tab = ref('facebook')

const setupInfo = ref(null)

onMounted(() => {
  axios.get(route('social.services.setup.index')).then(response => {
    setupInfo.value = response.data
  })
})

const secret = (key, label) => ({ key, label, type: 'secret' })
const text = (key, label, help) => ({ key, label, type: 'text', help })

const oauthServices = {
  instagram: {
    name: 'Instagram',
    icon: markRaw(InstagramIcon),
    iconClass: 'text-instagram',
    appUrl: 'https://developers.facebook.com/apps',
    appLabel: 'Create a Meta app with the Instagram product',
    notes: [
      'Instagram Login connects professional accounts directly: use the Instagram app ID and secret shown under Instagram > API setup with Instagram login.',
      'Facebook Login connects the Instagram accounts linked to your Facebook Pages: use the Meta App ID and secret.',
      'Instagram downloads the media from this site, so the site must be reachable over https.'
    ],
    fields: [
      {
        key: 'login',
        label: 'Sign in with',
        type: 'select',
        choices: [
          { value: 'instagram', label: 'Instagram Login' },
          { value: 'facebook', label: 'Facebook Login (Pages)' }
        ]
      },
      text('client_id', 'App ID'),
      secret('client_secret', 'App secret')
    ],
    callbacks: [{ provider: 'instagram', label: 'Instagram' }]
  },
  threads: {
    name: 'Threads',
    icon: markRaw(ThreadsIcon),
    iconClass: 'text-fg-neutral-primary',
    appUrl: 'https://developers.facebook.com/apps',
    appLabel: 'Create a Meta app with the Threads use case',
    notes: ['Threads downloads the media from this site, so the site must be reachable over https.'],
    fields: [text('client_id', 'Threads App ID'), secret('client_secret', 'Threads App secret')],
    callbacks: [{ provider: 'threads', label: 'Threads' }]
  },
  linkedin: {
    name: 'LinkedIn',
    icon: markRaw(LinkedinIcon),
    iconClass: 'text-linkedin',
    appUrl: 'https://www.linkedin.com/developers/apps',
    appLabel: 'Create an app on LinkedIn',
    notes: [
      'Profiles: an app with the "Share on LinkedIn" and "Sign In with LinkedIn using OpenID Connect" products. Company pages use a second app, under LinkedIn Pages.'
    ],
    fields: [text('client_id', 'Client ID'), secret('client_secret', 'Client secret')],
    callbacks: [{ provider: 'linkedin', label: 'Profiles' }]
  },
  linkedin_page: {
    name: 'LinkedIn Pages',
    icon: markRaw(LinkedinIcon),
    iconClass: 'text-linkedin',
    appUrl: 'https://www.linkedin.com/developers/apps',
    appLabel: 'Create a second app on LinkedIn',
    notes: [
      'Company pages: a separate app whose only product is the "Community Management API". LinkedIn reviews the request; pages connect once it is approved.',
      'Until these are saved, company pages sign in with the LinkedIn app.'
    ],
    fields: [text('client_id', 'Client ID'), secret('client_secret', 'Client secret')],
    callbacks: [{ provider: 'linkedin_page', label: 'Company pages' }]
  },
  tiktok: {
    name: 'TikTok',
    icon: markRaw(TikTokIcon),
    iconClass: 'text-fg-neutral-primary',
    appUrl: 'https://developers.tiktok.com/apps',
    appLabel: 'Create an app on TikTok for Developers',
    notes: [
      'Add Login Kit and the Content Posting API with Direct Post. Until TikTok audits the app, posts can only be private (Only me).',
      'Photo posts are pulled from this site: verify its domain in the app.'
    ],
    fields: [text('client_id', 'Client key'), secret('client_secret', 'Client secret')],
    callbacks: [{ provider: 'tiktok', label: 'TikTok' }]
  },
  google: {
    name: 'Google',
    icon: markRaw(GoogleIcon),
    iconClass: '',
    appUrl: 'https://console.cloud.google.com/apis/credentials',
    appLabel: 'Create an OAuth client (Web application) in Google Cloud',
    notes: [
      'One client signs in YouTube channels and Google Business Profile locations. Enable the YouTube Data API v3, and for Business Profile the My Business Account Management, Business Information and My Business APIs (access is granted by Google on request).'
    ],
    fields: [text('client_id', 'Client ID'), secret('client_secret', 'Client secret')],
    callbacks: [
      { provider: 'youtube', label: 'YouTube' },
      { provider: 'gbp', label: 'Google Business Profile' }
    ]
  }
}

const tabGroups = [
  {
    label: 'Social platforms',
    items: [
      {
        key: 'facebook',
        label: 'Facebook',
        icon: markRaw(FacebookIcon),
        iconClass: 'text-facebook'
      },
      ...Object.entries(oauthServices).map(([key, item]) => ({
        key,
        label: item.name,
        icon: item.icon,
        iconClass: item.iconClass
      })),
      {
        key: 'twitter',
        label: 'X',
        icon: markRaw(TwitterIcon),
        iconClass: 'text-fg-neutral-primary'
      },
      {
        key: 'bluesky',
        label: 'Bluesky',
        icon: markRaw(BlueskyIcon),
        iconClass: 'text-bluesky'
      },
      {
        key: 'mastodon',
        label: 'Mastodon',
        icon: markRaw(MastodonIcon),
        iconClass: 'text-mastodon'
      },
      {
        key: 'pixelfed',
        label: 'Pixelfed',
        icon: markRaw(PixelfedIcon),
        iconClass: 'text-pixelfed'
      }
    ]
  },
  {
    label: 'Media',
    items: [
      {
        key: 'unsplash',
        label: 'Unsplash',
        icon: markRaw(UnsplashIcon),
        iconClass: 'text-fg-neutral-primary'
      },
      { key: 'giphy', label: 'Giphy', icon: markRaw(GiphyIcon), iconClass: '' }
    ]
  }
]
</script>
<template>
  <Head :title="pageTitle" />

  <SidebarContent>
    <template #sidebar>
      <div v-for="group in tabGroups" :key="group.label">
        <MenuGroupHeader class="mb-s">{{ group.label }}</MenuGroupHeader>

        <MenuGroupBody>
          <MenuItem
            v-for="item in group.items"
            :key="item.key"
            :active="tab === item.key"
            role="tab"
            :aria-selected="tab === item.key ? 'true' : 'false'"
            @click="tab = item.key"
          >
            <template #icon>
              <component :is="item.icon" :class="item.iconClass" />
            </template>
            {{ item.label }}
          </MenuItem>
        </MenuGroupBody>
      </div>
    </template>

    <PageHeader
      :title="pageTitle"
      description="This page is for storing the credentials for third party services."
    />

    <template v-if="tab === 'facebook'">
      <FacebookServiceForm :form="form.facebook" :show-callbacks="!setupInfo" />
    </template>

    <template v-if="oauthServices[tab]">
      <OAuthServiceForm
        :key="tab"
        :service="tab"
        :form="form[tab]"
        v-bind="oauthServices[tab]"
        :show-callbacks="!(setupInfo && SERVICE_SETUP_APP[tab])"
      />
    </template>

    <template v-if="tab === 'twitter'">
      <TwitterServiceForm :form="form.twitter" :show-callbacks="!setupInfo" />
    </template>

    <template v-if="tab === 'bluesky'">
      <BlueskyServiceForm :form="form.bluesky" />
    </template>

    <template v-if="tab === 'mastodon'">
      <ServerAppsManager
        provider="mastodon"
        name="Mastodon"
        :servers="mastodonServers"
        delete-route="social.services.deleteMastodonService"
        recreate-route="social.services.recreateMastodonService"
      />
    </template>

    <template v-if="tab === 'pixelfed'">
      <ServerAppsManager
        provider="pixelfed"
        name="Pixelfed"
        :servers="pixelfedServers"
        delete-route="social.services.deletePixelfedService"
        recreate-route="social.services.recreatePixelfedService"
      />
    </template>

    <Panel v-if="setupInfo && SERVICE_SETUP_APP[tab]" :key="`guide-${tab}`" class="mt-base">
      <template #title>How to get the keys</template>
      <template #description>{{ SERVICE_SETUP_APPS[SERVICE_SETUP_APP[tab]].intro }}</template>

      <SetupGuide :app="SERVICE_SETUP_APP[tab]" :info="setupInfo" keys-hint="and paste them into the form above." />
    </Panel>

    <template v-if="tab === 'unsplash'">
      <UnsplashServiceForm :form="form.unsplash" />
    </template>

    <template v-if="tab === 'giphy'">
      <GiphyServiceForm :form="form.giphy" />
    </template>
  </SidebarContent>
</template>

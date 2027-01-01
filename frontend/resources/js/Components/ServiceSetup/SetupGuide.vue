<script setup>
import { computed } from 'vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import ClipboardCard from '@/Components/Util/ClipboardCard.vue'
import RichText from '@/Components/ServiceSetup/RichText.vue'
import ArrowTopRightOnSquareIcon from '@/Icons/ArrowTopRightOnSquareMini.vue'
import InformationCircleIcon from '@/Icons/InformationCircle.vue'
import { SERVICE_SETUP_APPS } from '@/Constants/ServiceSetup'

const props = defineProps({
  app: {
    type: String,
    required: true
  },
  info: {
    type: Object,
    required: true
  },
  showTips: {
    type: Boolean,
    default: true
  },
  keysHint: {
    type: String,
    default: 'and paste them here.'
  }
})

const config = computed(() => SERVICE_SETUP_APPS[props.app])
const appInfo = computed(() => props.info.apps?.[props.app] || {})

const valueGroups = step => {
  return (step.values || []).flatMap(name => {
    if (name === 'redirect_uris') {
      const uris = appInfo.value.redirect_uris || []

      return uris.map(uri => ({
        key: uri.provider,
        label: uris.length > 1 ? uri.label : 'Redirect address',
        value: uri.url
      }))
    }

    if (name === 'site_url') {
      return [{ key: name, label: 'Website address', value: props.info.site_url }]
    }

    if (name === 'domain') {
      return [{ key: name, label: 'Domain', value: props.info.domain }]
    }

    return []
  })
}
</script>
<template>
  <div>
    <ol class="flex flex-col">
      <li
        v-for="(step, index) in config.steps"
        :key="index"
        class="relative flex gap-s pb-m last:pb-0"
      >
        <span
          v-if="index < config.steps.length - 1"
          class="absolute left-3 top-7 -bottom-0 w-px bg-border"
          aria-hidden="true"
        />

        <span
          class="relative z-1 flex size-6 shrink-0 items-center justify-center rounded-full bg-container-secondary text-xs font-semibold text-primary-500"
        >
          {{ index + 1 }}
        </span>

        <div class="min-w-0 grow pt-0.5">
          <p class="text-sm text-fg-neutral-secondary">
            <RichText :text="step.keys ? `${step.text} ${keysHint}` : step.text" />
          </p>

          <SecondaryButton
            v-if="index === 0"
            :href="config.console.url"
            native
            target="_blank"
            rel="noopener"
            size="sm"
            class="mt-s"
          >
            <template #icon><ArrowTopRightOnSquareIcon /></template>
            {{ config.console.label }}
          </SecondaryButton>

          <ul v-if="step.values?.includes('scopes')" class="mt-s flex flex-wrap gap-xxs">
            <li
              v-for="scope in appInfo.scopes || []"
              :key="scope"
              class="rounded-default border border-border bg-container-neutral px-xs py-px font-mono text-xs text-fg-neutral-primary"
            >
              {{ scope }}
            </li>
          </ul>

          <div v-if="valueGroups(step).length" class="mt-s flex flex-col gap-xs">
            <div v-for="item in valueGroups(step)" :key="item.key">
              <div class="mb-xxs text-xs font-medium text-fg-neutral-secondary">{{ item.label }}</div>
              <ClipboardCard full-width>{{ item.value }}</ClipboardCard>
            </div>
          </div>

          <div v-if="step.keys && $slots.keys" class="mt-s">
            <slot name="keys" />
          </div>
        </div>
      </li>
    </ol>

    <ul
      v-if="showTips && config.tips?.length"
      class="mt-m flex flex-col gap-xs rounded-default bg-container-neutral px-m py-s"
    >
      <li
        v-for="tip in config.tips"
        :key="tip"
        class="flex items-start gap-xs text-xs text-fg-neutral-secondary"
      >
        <InformationCircleIcon class="mt-px size-4! shrink-0 text-fg-neutral-secondary" />
        <RichText :text="tip" />
      </li>
    </ul>
  </div>
</template>

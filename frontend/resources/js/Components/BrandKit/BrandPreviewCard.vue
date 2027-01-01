<script setup>
import { computed } from 'vue'
import Panel from '@/Components/Surface/Panel.vue'

const props = defineProps({
  kit: {
    type: Object,
    required: true
  }
})

const primary = computed(() => props.kit.colors[0]?.hex || '#4F46E5')
const background = computed(() => props.kit.backgrounds[0] || null)
const name = computed(() => props.kit.business_name || 'Your business')
const handle = computed(() => name.value.toLowerCase().replace(/[^a-z0-9]+/g, ''))
const headingFont = computed(() => (props.kit.heading_font ? { fontFamily: `'${props.kit.heading_font}', sans-serif` } : {}))
const bodyFont = computed(() => (props.kit.body_font ? { fontFamily: `'${props.kit.body_font}', sans-serif` } : {}))
</script>
<template>
  <Panel minified class="overflow-hidden text-sm" :with-padding="false">
    <header class="flex items-center gap-xs px-s py-xs">
      <span class="size-8 shrink-0 rounded-full overflow-hidden ring-2 ring-instagram ring-offset-1 bg-white flex items-center justify-center">
        <img v-if="kit.logo_primary" :src="kit.logo_primary.url" alt="" class="size-full object-contain p-0.5" />
      </span>
      <span class="font-semibold text-xs">{{ handle }}</span>
    </header>

    <div class="relative aspect-square overflow-hidden" :style="{ backgroundColor: primary }">
      <img v-if="background" :src="background.url" alt="" class="absolute inset-0 size-full object-cover" />
      <div class="absolute inset-x-0 bottom-0 p-base flex flex-col gap-xs bg-gradient-to-t from-black/60 to-transparent">
        <img v-if="kit.logo_reversed || kit.logo_primary" :src="(kit.logo_reversed || kit.logo_primary).url" alt="" class="h-8 w-auto self-start object-contain" />
        <div class="text-white text-xl font-semibold leading-tight" :style="headingFont">{{ kit.what_you_do ? kit.what_you_do.split('.')[0] : 'Your headline here' }}</div>
        <span class="self-start rounded-full px-s py-xxs text-xs font-medium text-white" :style="{ backgroundColor: primary }">
          {{ kit.call_to_action || 'Learn more' }}
        </span>
      </div>
    </div>

    <div class="px-s py-s text-xs" :style="bodyFont">
      <span class="font-semibold">{{ handle }}</span>
      {{ kit.tone ? `A ${kit.tone.toLowerCase()} post from ${name}.` : `A post from ${name}.` }}
      <span v-if="kit.hashtags" class="text-link">{{ kit.hashtags.split(/[\s,]+/).filter(Boolean).slice(0, 3).map(tag => tag.startsWith('#') ? tag : `#${tag}`).join(' ') }}</span>
    </div>
  </Panel>
</template>

<script setup>
import { ref } from 'vue'
import { Head } from '@inertiajs/vue3'
import PageHeader from '@/Components/DataDisplay/PageHeader.vue'
import Tabs from '@/Components/Navigation/Tabs.vue'
import Tab from '@/Components/Navigation/Tab.vue'
import LookTab from '@/Components/BrandKit/LookTab.vue'
import VoiceTab from '@/Components/BrandKit/VoiceTab.vue'
import MemoryTab from '@/Components/BrandKit/MemoryTab.vue'
import AskBar from '@/Components/AI/AskBar.vue'

const props = defineProps({
  kit: {
    type: Object,
    required: true
  },
  tab: {
    type: String,
    default: 'look'
  }
})

const TABS = { look: ['Look', LookTab], voice: ['Voice', VoiceTab], memory: ['Memory', MemoryTab] }

const active = ref(TABS[props.tab] ? props.tab : 'look')

const select = (key) => {
  active.value = key
  const url = new URL(window.location.href)
  url.searchParams.set('tab', key)
  window.history.replaceState(window.history.state, '', url)
}
</script>
<template>
  <Head title="Brand kit" />

  <PageHeader title="Brand kit" description="How your business looks and sounds. The AI writer uses it for every draft." />

  <div class="w-full mx-auto row-px row-py flex flex-col gap-base">
    <Tabs>
      <Tab v-for="(item, key) in TABS" :key="key" :active="active === key" @click="select(key)">{{ item[0] }}</Tab>
    </Tabs>

    <component :is="TABS[active][1]" :kit="kit" />
  </div>

  <AskBar page="brand-kit" />
</template>

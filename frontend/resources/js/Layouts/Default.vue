<script setup>
import { onUnmounted, provide, reactive } from 'vue'
import { router } from '@inertiajs/vue3'
import Notifications from '@/Components/Util/Notifications.vue'
import Lightbox from '@/Components/Media/Lightbox.vue'
import useSidebarRail from '@/Composables/useSidebarRail'
import Preloader from '@/Components/Util/Preloader.vue'

const context = reactive({
  showAside: false,
  preloader: false
})

provide('appCtx', context)

const { sidebar } = useSidebarRail()

const removeStartEventListener = router.on('start', () => {
  context.showAside = false
})

onUnmounted(() => {
  removeStartEventListener()
})
</script>
<template>
  <div class="flex flex-row h-screen min-h-full surface-navigation">
    <template v-if="context.preloader">
      <Preloader :opacity="75" class="!z-20" />
    </template>

    <aside
      v-if="$slots.sidebar"
      :class="{
        'translate-x-0': context.showAside,
        '-translate-x-full xl:translate-x-0 rtl:translate-x-full xl:rtl:translate-x-0':
          !context.showAside
      }"
      class="default-sidebar aside surface-navigation fixed xl:relative h-full z-40 xl:z-10 transition-[transform,width] ease-in-out duration-200"
      :data-rail="sidebar.rail ? '' : null"
    >
      <slot name="sidebar" />
    </aside>

    <main
      class="w-full flex flex-col overflow-hidden"
      :class="{ 'xl:main': $slots.sidebar && !sidebar.rail, 'xl:w-[calc(100%-4rem)]': $slots.sidebar && sidebar.rail }"
    >
      <slot name="navigation" />

      <div
        class="isolate flex-1 min-h-0 flex flex-col overflow-y-auto bg-canvas xl:me-xs xl:mb-xs xl:rounded-[14px] xl:border xl:border-border xl:shadow-workspace"
        scroll-region
      >
        <slot />
      </div>

      <slot name="bottomNavigation" />
    </main>

    <transition
      enter-active-class="ease-out duration-300"
      enter-from-class="opacity-0"
      enter-to-class="opacity-100"
      leave-active-class="ease-in duration-200"
      leave-from-class="opacity-100"
      leave-to-class="opacity-0"
    >
      <div
        v-if="$slots.sidebar"
        v-show="context.showAside"
        class="fixed inset-0 z-35 transform transition-all"
        @click="context.showAside = false"
      >
        <div class="absolute inset-0 bg-black/60" />
      </div>
    </transition>

    <Notifications />
    <Lightbox />
  </div>
</template>

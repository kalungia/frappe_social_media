<script setup>
import { inject } from 'vue'
import MenuIcon from '@/Icons/Bars3Mini.vue'
import UserMenu from '@/Components/Navigation/UserMenu.vue'

const appCtx = inject('appCtx')

defineProps({
  menuButton: {
    type: Boolean,
    default: true
  }
})

const toggleAside = () => {
  appCtx.showAside = !appCtx.showAside
}
</script>
<template>
  <nav
    class="shrink-0 flex items-center gap-s h-nav px-base surface-navigation border-b border-border xl:border-b-0"
  >
    <button
      v-if="menuButton"
      aria-label="Menu"
      class="xl:hidden shrink-0 outline-hidden"
      @click="toggleAside"
    >
      <MenuIcon />
    </button>

    <slot name="start" />

    <div id="pageNav" class="flex-1 min-w-0 flex items-center" />

    <div id="navRightButton" class="shrink-0 flex items-center gap-xs" />

    <UserMenu class="shrink-0" />
  </nav>
</template>

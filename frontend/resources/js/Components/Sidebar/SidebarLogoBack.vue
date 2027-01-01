<script setup>
import Logo from '@/Components/DataDisplay/Logo.vue'
import GhostButtonLink from '@/Components/Button/GhostButtonLink.vue'
import ArrowLeft from '@/Icons/ArrowLeftMini.vue'
</script>
<template>
  <div class="group/logo relative shrink-0 flex items-center">
    <span
      class="flex transition-opacity ease-in-out duration-200 group-hover/sidebar:opacity-0 group-focus-within/logo:opacity-0 pointer-coarse:opacity-0"
    >
      <Logo classes="h-8" mark />
    </span>

    <GhostButtonLink
      v-tooltip.bottom="'Back to home'"
      :href="route('social.dashboard')"
      size="xs"
      class="absolute! inset-0 justify-center opacity-0 group-hover/sidebar:opacity-100 group-focus-within/logo:opacity-100 pointer-coarse:opacity-100"
    >
      <template #icon>
        <ArrowLeft class="size-4!" />
      </template>
    </GhostButtonLink>
  </div>
</template>

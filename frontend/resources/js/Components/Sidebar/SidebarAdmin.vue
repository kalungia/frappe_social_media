<script setup>
import SidebarLogoBack from '@/Components/Sidebar/SidebarLogoBack.vue'
import MenuItem from '@/Components/Sidebar/MenuItem.vue'
import MenuGroupHeader from '@/Components/Sidebar/MenuGroupHeader.vue'
import MenuGroupBody from '@/Components/Sidebar/MenuGroupBody.vue'
import Slash from '@/Icons/Slash.vue'
import ServerStackIcon from '@/Icons/ServerStack.vue'
import CogIcon from '@/Icons/Cog.vue'
import InformationCircleIcon from '@/Icons/InformationCircle.vue'
</script>
<template>
  <div class="group/sidebar w-full h-full flex flex-col border-r border-border xl:border-r-0">
    <div class="w-full h-nav shrink-0 flex items-center gap-xs px-base border-b border-border xl:border-b-0">
      <SidebarLogoBack />

      <Slash class="size-4! shrink-0 text-fg-neutral-secondary" />

      <span class="min-w-0 truncate font-semibold text-xs">Admin Console</span>
    </div>

    <div class="flex-1 min-h-0 flex flex-col overflow-y-auto px-base py-xs">
      <MenuGroupHeader class="mt-xs mb-s">Configuration</MenuGroupHeader>
      <MenuGroupBody>
        <MenuItem :url="route('social.services.index')" :active="$page.component === 'Services'">
          <template #icon>
            <ServerStackIcon />
          </template>
          Services
        </MenuItem>
        <MenuItem :url="route('social.settings.index')" :active="$page.component === 'Settings'">
          <template #icon>
            <CogIcon />
          </template>
          Settings
        </MenuItem>
      </MenuGroupBody>

      <MenuGroupHeader class="mt-base mb-s">System</MenuGroupHeader>
      <MenuGroupBody>
        <MenuItem
          :url="route('social.system.status')"
          :active="$page.component === 'System/Status'"
        >
          <template #icon>
            <InformationCircleIcon />
          </template>
          Status
        </MenuItem>
      </MenuGroupBody>
    </div>
  </div>
</template>

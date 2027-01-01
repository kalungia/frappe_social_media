<script setup>
import { Link } from '@inertiajs/vue3'
import Logo from '@/Components/DataDisplay/Logo.vue'
import MenuItem from '@/Components/Sidebar/MenuItem.vue'
import MenuGroupHeader from '@/Components/Sidebar/MenuGroupHeader.vue'
import MenuGroupBody from '@/Components/Sidebar/MenuGroupBody.vue'
import PrimaryButton from '@/Components/Button/PrimaryButton.vue'
import PlusIcon from '@/Icons/PlusMini.vue'
import HomeIcon from '@/Icons/Home.vue'
import ChartBarIcon from '@/Icons/ChartBar.vue'
import DocumentTextIcon from '@/Icons/DocumentText.vue'
import CalendarIcon from '@/Icons/Calendar.vue'
import PhotoIcon from '@/Icons/Photo.vue'
import ShareIcon from '@/Icons/Share.vue'
import SwatchIcon from '@/Icons/Swatch.vue'
import TagIcon from '@/Icons/Tag.vue'
import ChatBubbleLeftRightIcon from '@/Icons/ChatBubbleLeftRight.vue'
import LightBulbIcon from '@/Icons/LightBulb.vue'
import QueueListIcon from '@/Icons/QueueList.vue'
import ChevronDoubleRightMini from '@/Icons/ChevronDoubleRightMini.vue'
import ChatsMenu from '@/Components/Sidebar/ChatsMenu.vue'
import useSidebarRail from '@/Composables/useSidebarRail'

const { sidebar, expand } = useSidebarRail()
</script>
<template>
  <div class="w-full h-full flex gap-xs flex-col border-r border-border xl:border-r-0">
    <div class="w-full h-nav shrink-0 flex items-center px-base border-b border-border xl:border-b-0" :class="{ 'xl:px-0 xl:justify-center': sidebar.rail }">
      <Link :href="route('social.dashboard')" class="shrink-0 flex items-center">
        <Logo classes="h-8" :class="{ 'xl:hidden': sidebar.rail }" />
        <Logo v-if="sidebar.rail" mark classes="h-8" class="hidden xl:block" />
      </Link>
    </div>

    <div class="flex px-m py-xs" :class="{ 'xl:px-xs xl:justify-center': sidebar.rail }">
      <PrimaryButton
        v-tooltip.right="sidebar.rail ? 'New post' : null"
        :href="route('social.posts.create')"
        :aria-label="sidebar.rail ? 'New post' : null"
        class="w-full justify-center"
        :class="{ 'xl:w-auto xl:px-xs!': sidebar.rail }"
      >
        <template #icon>
          <PlusIcon />
        </template>

        <span :class="{ 'xl:sr-only': sidebar.rail }">New post</span>
      </PrimaryButton>
    </div>

    <div class="flex-1 min-h-0 flex flex-col overflow-y-auto px-base" :class="{ 'xl:px-s': sidebar.rail }">
      <MenuGroupBody>
        <MenuItem :url="route('social.dashboard')" :active="$page.component === 'Home'" label="Overview">
          <template #icon>
            <HomeIcon />
          </template>
          Overview
        </MenuItem>
        <MenuItem :url="route('social.analytics')" :active="$page.component === 'Analytics'" label="Analytics">
          <template #icon>
            <ChartBarIcon />
          </template>
          Analytics
        </MenuItem>
      </MenuGroupBody>

      <template v-if="$page.props.ai?.enabled">
        <MenuGroupHeader class="mt-base mb-s" :class="{ 'xl:sr-only': sidebar.rail }">Create</MenuGroupHeader>
        <MenuGroupBody>
          <ChatsMenu />
        </MenuGroupBody>
      </template>

      <MenuGroupHeader class="mt-base mb-s" :class="{ 'xl:sr-only': sidebar.rail }">Content</MenuGroupHeader>
      <MenuGroupBody>
        <MenuItem :url="route('social.ideas.index')" :active="$page.component === 'Ideas'" label="Ideas">
          <template #icon>
            <LightBulbIcon />
          </template>
          Ideas
        </MenuItem>
        <MenuItem :url="route('social.tasks.index')" :active="$page.component.startsWith('Tasks/')" label="Tasks">
          <template #icon>
            <QueueListIcon />
          </template>
          <span class="flex items-center gap-xs">
            Tasks
            <span
              v-if="$page.props.tasks?.attention"
              v-tooltip="'Paused after failures'"
              class="ms-auto min-w-5 rounded-full bg-red-500 px-1.5 text-center text-xs font-semibold leading-5 text-white"
              :aria-label="`${$page.props.tasks.attention} paused after failures`"
            >{{ $page.props.tasks.attention }}</span>
          </span>
        </MenuItem>
        <MenuItem :url="route('social.posts.index')" :active="$page.component === 'Posts/Index'" label="Posts">
          <template #icon>
            <DocumentTextIcon />
          </template>
          Posts
        </MenuItem>
        <MenuItem :url="route('social.replies.index')" :active="$page.component === 'Replies'" label="Replies">
          <template #icon>
            <ChatBubbleLeftRightIcon />
          </template>
          <span class="flex items-center gap-xs">
            Replies
            <span
              v-if="$page.props.replies?.to_answer"
              class="ms-auto min-w-5 rounded-full bg-primary-500 px-1.5 text-center text-xs font-semibold leading-5 text-white"
              :aria-label="`${$page.props.replies.to_answer} to answer`"
            >{{ $page.props.replies.to_answer > 99 ? '99+' : $page.props.replies.to_answer }}</span>
          </span>
        </MenuItem>
        <MenuItem :url="route('social.calendar')" :active="$page.component === 'Calendar'" label="Calendar">
          <template #icon>
            <CalendarIcon />
          </template>
          Calendar
        </MenuItem>
        <MenuItem :url="route('social.media.index')" :active="$page.component === 'Media'" label="Media Library">
          <template #icon>
            <PhotoIcon />
          </template>
          Media Library
        </MenuItem>
        <MenuItem :url="route('social.brandKit.index')" :active="$page.component === 'BrandKit'" label="Brand kit">
          <template #icon>
            <SwatchIcon />
          </template>
          Brand kit
        </MenuItem>
        <MenuItem :url="route('social.tags.index')" :active="$page.component === 'Labels'" label="Labels">
          <template #icon>
            <TagIcon />
          </template>
          Labels
        </MenuItem>
      </MenuGroupBody>

      <MenuGroupHeader class="mt-base mb-s" :class="{ 'xl:sr-only': sidebar.rail }">Configuration</MenuGroupHeader>
      <MenuGroupBody>
        <MenuItem
          :url="route('social.accounts.index')"
          :active="$page.component === 'Accounts/Accounts'"
          label="Accounts"
        >
          <template #icon>
            <ShareIcon />
          </template>
          Accounts
        </MenuItem>
      </MenuGroupBody>
    </div>

    <div v-if="sidebar.rail" class="hidden xl:flex justify-center pb-s">
      <button
        v-tooltip.right="'Expand the sidebar'"
        type="button"
        aria-label="Expand the sidebar"
        class="inline-flex size-9 items-center justify-center rounded-default text-fg-neutral-secondary hover:bg-container-neutral hover:text-fg-neutral-primary"
        @click="expand"
      >
        <ChevronDoubleRightMini />
      </button>
    </div>
  </div>
</template>

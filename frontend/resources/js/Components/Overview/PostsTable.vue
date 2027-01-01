<script setup>
import { computed, ref, watch } from 'vue'
import { Link } from '@inertiajs/vue3'
import { debounce } from 'lodash'
import Panel from '@/Components/Surface/Panel.vue'
import Dropdown from '@/Components/Dropdown/Dropdown.vue'
import DropdownGroupTitle from '@/Components/Dropdown/DropdownGroupTitle.vue'
import ProviderIcon from '@/Components/Account/ProviderIcon.vue'
import MagnifyingGlassIcon from '@/Icons/MagnifyingGlassMini.vue'
import ChevronDownIcon from '@/Icons/ChevronDownMini.vue'
import ChevronRightIcon from '@/Icons/ChevronRightMini.vue'
import CheckIcon from '@/Icons/CheckMini.vue'
import XIcon from '@/Icons/XMarkMini.vue'
import ArrowTopRightIcon from '@/Icons/ArrowTopRightOnSquareMini.vue'
import RatingBadge from './RatingBadge.vue'
import { dayTime, fmt } from './format'

const props = defineProps({
  initial: { type: Object, required: true }
})

const posts = ref(props.initial)
watch(() => props.initial, (value) => (posts.value = value))

const query = ref('')
const searching = ref(false)
const sort = ref('recent')
const network = ref('')
const loading = ref(false)
const expanded = ref(new Set())
const searchInput = ref(null)

const SORTS = [
  { key: 'recent', label: 'Recent' },
  { key: 'views', label: 'Most viewed' },
  { key: 'likes', label: 'Most liked' }
]

const filterLabel = computed(() => {
  const sortLabel = SORTS.find((s) => s.key === sort.value).label
  const networkLabel = network.value ? posts.value.networks.find((n) => n.provider === network.value)?.name : 'All networks'
  return `${sortLabel} · ${networkLabel}`
})

let request = 0
const load = () => {
  const mine = ++request
  loading.value = true
  axios
    .get(route('social.overview.posts'), { params: { query: query.value, sort: sort.value, network: network.value } })
    .then((response) => {
      if (mine === request) posts.value = response.data
    })
    .finally(() => {
      if (mine === request) loading.value = false
    })
}
const loadSoon = debounce(load, 300)

watch(query, loadSoon)
watch([sort, network], load)

const toggle = (id) => {
  const next = new Set(expanded.value)
  next.has(id) ? next.delete(id) : next.add(id)
  expanded.value = next
}

const openSearch = () => {
  searching.value = true
  requestAnimationFrame(() => searchInput.value?.focus())
}

const closeSearch = () => {
  query.value = ''
  searching.value = false
}

const providers = (post) => [...new Set(post.accounts.map((a) => a.account.provider))]
const many = (post) => post.accounts.length > 1
const metric = (value) => fmt(value)
const metricTip = (row, key) => {
  if (row[key] !== null && row[key] !== undefined) return null
  if (key === 'views' && row.has_views === false) return `${row.account.provider_name} doesn't share views`
  if (key === 'likes' && row.has_likes === false) return `Likes from ${row.account.provider_name} aren't imported yet`
  return 'Not imported yet: numbers arrive every two hours'
}
</script>
<template>
  <section class="flex flex-col gap-s" aria-labelledby="posts-title">
    <div class="flex items-center justify-between gap-s">
      <h2 id="posts-title" class="text-lg font-semibold">Posts</h2>
      <div class="flex items-center gap-xs">
        <div v-if="searching" class="relative">
          <input
            ref="searchInput"
            v-model="query"
            type="search"
            placeholder="Search posts"
            aria-label="Search posts"
            class="h-8 w-56 rounded-default border border-border bg-surface pl-8 pr-8 text-sm focus:border-primary-500 focus:outline-hidden"
            @keydown.esc="closeSearch"
          />
          <MagnifyingGlassIcon class="absolute left-2 top-1/2 -translate-y-1/2 size-4 text-fg-neutral-secondary" />
          <button type="button" aria-label="Close search" class="absolute right-2 top-1/2 -translate-y-1/2 text-fg-neutral-secondary hover:text-fg-neutral-primary" @click="closeSearch">
            <XIcon class="size-4" />
          </button>
        </div>
        <button
          v-else
          v-tooltip="'Search posts'"
          type="button"
          aria-label="Search posts"
          class="inline-flex size-8 items-center justify-center rounded-default text-fg-neutral-secondary hover:bg-container-neutral hover:text-fg-neutral-primary"
          @click="openSearch"
        >
          <MagnifyingGlassIcon class="size-4" />
        </button>

        <Dropdown placement="bottom-end" width-classes="w-56">
          <template #trigger>
            <button
              type="button"
              class="inline-flex h-8 items-center gap-xs rounded-default border border-border bg-surface px-s text-sm hover:bg-container-neutral"
            >
              {{ filterLabel }}
              <ChevronDownIcon class="size-4 text-fg-neutral-secondary" />
            </button>
          </template>
          <template #content>
            <DropdownGroupTitle>Sort</DropdownGroupTitle>
            <button
              v-for="item in SORTS"
              :key="item.key"
              type="button"
              class="flex w-full items-center justify-between px-s py-xs text-sm hover:bg-container-neutral"
              @click="sort = item.key"
            >
              {{ item.label }}
              <CheckIcon v-if="sort === item.key" class="size-4 text-primary-500" />
            </button>
            <DropdownGroupTitle>Network</DropdownGroupTitle>
            <button
              type="button"
              class="flex w-full items-center justify-between px-s py-xs text-sm hover:bg-container-neutral"
              @click="network = ''"
            >
              All networks
              <CheckIcon v-if="!network" class="size-4 text-primary-500" />
            </button>
            <button
              v-for="item in posts.networks"
              :key="item.provider"
              type="button"
              class="flex w-full items-center justify-between px-s py-xs text-sm hover:bg-container-neutral"
              @click="network = item.provider"
            >
              <span class="inline-flex items-center gap-xs [&>svg]:size-4"><ProviderIcon :provider="item.provider" />{{ item.name }}</span>
              <CheckIcon v-if="network === item.provider" class="size-4 text-primary-500" />
            </button>
          </template>
        </Dropdown>
      </div>
    </div>

    <Panel :with-padding="false" :class="{ 'opacity-60 transition-opacity': loading }">
      <div class="overflow-x-auto">
        <table class="min-w-full text-sm">
          <thead class="text-xs text-fg-neutral-secondary">
            <tr class="border-b border-border">
              <th scope="col" class="px-base py-xs text-left font-medium">Posted</th>
              <th scope="col" class="px-s py-xs text-left font-medium">Network</th>
              <th scope="col" class="px-s py-xs text-left font-medium w-full">Post</th>
              <th scope="col" class="px-s py-xs text-right font-medium">Views</th>
              <th scope="col" class="px-s py-xs text-right font-medium">Likes</th>
              <th scope="col" class="px-base py-xs text-left font-medium whitespace-nowrap">How it did</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="post in posts.data" :key="post.id">
              <tr class="border-b border-border-light-neutral align-top hover:bg-container-neutral" :class="{ 'bg-container-neutral': expanded.has(post.id) }">
                <td class="px-base py-s whitespace-nowrap text-fg-neutral-secondary">{{ dayTime(post.published_at) }}</td>
                <td class="px-s py-s">
                  <div class="flex items-center gap-xxs [&_svg]:size-4">
                    <span v-for="provider in providers(post)" :key="provider" class="inline-flex size-6 items-center justify-center rounded-full bg-container-neutral-strong">
                      <ProviderIcon :provider="provider" />
                    </span>
                  </div>
                </td>
                <td class="px-s py-s min-w-72">
                  <div class="flex items-start gap-xs">
                    <button
                      v-if="many(post)"
                      type="button"
                      :aria-expanded="expanded.has(post.id)"
                      :aria-label="expanded.has(post.id) ? 'Hide each network' : 'Show each network'"
                      class="mt-px flex w-4 shrink-0 justify-center rounded text-fg-neutral-secondary hover:text-fg-neutral-primary"
                      @click="toggle(post.id)"
                    >
                      <ChevronRightIcon class="size-4 transition-transform" :class="{ 'rotate-90': expanded.has(post.id) }" />
                    </button>
                    <span v-else class="w-4 shrink-0" aria-hidden="true"></span>
                    <Link :href="route('social.posts.edit', { post: post.id })" class="line-clamp-2 hover:text-primary-500">
                      {{ post.text || 'No text' }}
                    </Link>
                  </div>
                </td>
                <td class="px-s py-s text-right tabular-nums"><span v-tooltip="many(post) ? null : metricTip(post.accounts[0], 'views')">{{ metric(post.views) }}</span></td>
                <td class="px-s py-s text-right tabular-nums"><span v-tooltip="many(post) ? null : metricTip(post.accounts[0], 'likes')">{{ metric(post.likes) }}</span></td>
                <td class="px-base py-s"><RatingBadge :rating="post.rating" :ratio="post.ratio" /></td>
              </tr>
              <template v-if="many(post) && expanded.has(post.id)">
                <tr v-for="row in post.accounts" :key="`${post.id}-${row.account.id}`" class="border-b border-border-light-neutral align-top bg-container-neutral-faded">
                  <td class="px-base py-xs"></td>
                  <td class="px-s py-xs">
                    <span class="inline-flex size-6 items-center justify-center rounded-full bg-surface [&>svg]:size-4"><ProviderIcon :provider="row.account.provider" /></span>
                  </td>
                  <td class="px-s py-xs">
                    <div class="flex items-center gap-xs pl-6 text-fg-neutral-secondary">
                      <span class="truncate">{{ row.account.name }}</span>
                      <a v-if="row.url" :href="row.url" target="_blank" rel="noopener" class="shrink-0 hover:text-primary-500" :aria-label="`Open on ${row.account.provider_name}`">
                        <ArrowTopRightIcon class="size-4" />
                      </a>
                    </div>
                  </td>
                  <td class="px-s py-xs text-right tabular-nums"><span v-tooltip="metricTip(row, 'views')">{{ metric(row.views) }}</span></td>
                  <td class="px-s py-xs text-right tabular-nums"><span v-tooltip="metricTip(row, 'likes')">{{ metric(row.likes) }}</span></td>
                  <td class="px-base py-xs"><RatingBadge :rating="row.rating" :ratio="row.ratio" /></td>
                </tr>
              </template>
            </template>
            <tr v-if="!posts.data.length">
              <td colspan="6" class="px-base py-l text-center text-fg-neutral-secondary">
                {{ query || network ? 'No posts match.' : 'Nothing published yet. Posts show here once they go out.' }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="posts.total" class="flex justify-end border-t border-border px-base py-s">
        <Link :href="route('social.posts.index', { status: 'published' })" class="text-sm font-medium text-primary-500 hover:underline">
          Show all {{ fmt(posts.total) }} →
        </Link>
      </div>
    </Panel>
  </section>
</template>

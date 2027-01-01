import { onBeforeUnmount, onMounted, reactive } from 'vue'

const sidebar = reactive({ rail: false })

export default function useSidebarRail() {
  return { sidebar, expand: () => (sidebar.rail = false), collapse: () => (sidebar.rail = true) }
}

export function useRailWhileMounted() {
  onMounted(() => (sidebar.rail = true))
  onBeforeUnmount(() => (sidebar.rail = false))
}

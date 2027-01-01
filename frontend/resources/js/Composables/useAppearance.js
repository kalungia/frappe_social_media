import { readonly, ref } from 'vue'

const STORAGE_KEY = 'social-appearance'

const root = document.documentElement

const appearance = ref(root.getAttribute('data-appearance') || 'light')

new MutationObserver(() => {
  appearance.value = root.getAttribute('data-appearance') || 'light'
}).observe(root, { attributes: true, attributeFilter: ['data-appearance'] })

const systemPrefersDark = () => window.matchMedia('(prefers-color-scheme: dark)').matches

const setPreference = preference => {
  root.setAttribute('data-appearance-preference', preference)

  const resolved = preference === 'system' ? (systemPrefersDark() ? 'dark' : 'light') : preference

  root.setAttribute('data-appearance', resolved)

  try {
    localStorage.setItem(STORAGE_KEY, preference)
  } catch {
  }
}

const useAppearance = () => {
  return {
    appearance: readonly(appearance),
    setPreference
  }
}

export default useAppearance

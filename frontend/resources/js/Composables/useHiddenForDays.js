import { ref } from 'vue'

const useHiddenForDays = (storageKey, days) => {
  const read = () => {
    try {
      return Number(window.localStorage.getItem(storageKey)) > Date.now()
    } catch {
      return false
    }
  }

  const isHidden = ref(read())

  const hide = () => {
    try {
      window.localStorage.setItem(storageKey, String(Date.now() + days * 24 * 60 * 60 * 1000))
    } catch {
    }

    isHidden.value = true
  }

  return { isHidden, hide }
}

export default useHiddenForDays

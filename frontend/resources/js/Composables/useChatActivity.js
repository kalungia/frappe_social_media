import { reactive } from 'vue'

const working = reactive({})

export default function useChatActivity() {
  return { working }
}

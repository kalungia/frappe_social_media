<script setup>
import { computed } from 'vue'
import { usePage } from '@inertiajs/vue3'

const props = defineProps({
  classes: {
    type: String,
    default: 'h-12'
  },
  mark: {
    type: Boolean,
    default: false
  }
})

const source = computed(() => {
  const theme = usePage().props.social.theme ?? {}

  if (props.mark) {
    return theme.logo_symbol || theme.logo
  }

  return theme.logo
})
</script>
<template>
  <div v-if="!source">
    <svg
      :class="classes"
      :viewBox="mark ? '0 0 50 50' : '0 0 280 50'"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label="Frappe Social Media"
    >
      <path
        d="M35.7143 0H14.2857C6.39593 0 0 6.39593 0 14.2857V35.7143C0 43.6041 6.39593 50 14.2857 50H35.7143C43.6041 50 50 43.6041 50 35.7143V14.2857C50 6.39593 43.6041 0 35.7143 0Z"
        fill="#7B808A"
      />
      <path
        d="M25 10.7141L12.625 17.8569V19.9284L16.1964 21.9819L23.2143 26.0176V34.1249L16.1964 30.0712V26.6248L12.625 24.5177V32.1249L25 39.2677L37.375 32.1249V17.8391L25 10.6963V10.7141ZM17.9821 18.8927L25 14.8391L32.0178 18.8927L25 22.9463L17.9821 18.8927ZM33.8035 30.0891L26.7857 34.1427V26.0355L33.8035 21.9819V30.0891Z"
        fill="white"
      />
      <text
        v-if="!mark"
        x="62"
        y="33"
        font-size="22"
        font-weight="600"
        fill="currentColor"
        class="font-sans text-[#4B5563] [:root[data-appearance='dark']_&]:text-fg-neutral-primary"
      >
        Frappe Social Media
      </text>
    </svg>
  </div>
  <div v-else :class="mark ? 'shrink-0' : 'w-full'">
    <img
      :src="source"
      alt="Logo"
      :class="
        mark ? 'max-h-7 max-w-24 w-auto object-contain object-left' : 'max-h-9 w-auto mx-auto'
      "
    />
  </div>
</template>

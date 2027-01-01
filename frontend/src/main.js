import { setConfig, frappeRequest } from 'frappe-ui'
import './inertia/ziggy'
import './inertia/axios-adapter'
import './socket'

setConfig('resourceFetcher', frappeRequest)

async function boot() {
  if (import.meta.env.DEV) {
    const boot = await frappeRequest({ url: '/api/method/frappe_social_media.www.social.get_context_for_dev' })
    Object.assign(window, boot)
  }
  if (!window.Ziggy) window.Ziggy = window.ziggy
  applyAppearance(window.appearance)
  await import('../resources/js/app.js')
}

boot()

function applyAppearance(preference) {
  if (!['light', 'dark', 'system'].includes(preference)) return
  try {
    localStorage.setItem('social-appearance', preference)
  } catch {
  }
  document.documentElement.setAttribute('data-appearance-preference', preference)
  window.__applyAppearance?.()
}

import { io } from 'socket.io-client'

let socket = null

export function initSocket() {
  if (socket || !window.site_name) return socket
  const port = window.location.port ? `:${window.socketio_port || 9000}` : ''
  const protocol = port ? 'http' : 'https'
  socket = io(`${protocol}://${window.location.hostname}${port}/${window.site_name}`, {
    withCredentials: true,
    reconnectionDelay: 2000,
    reconnectionDelayMax: 30000,
  })
  socket.on('social_media_refetch', async () => {
    const { router } = await import('./inertia/router')
    router.reload({ async: true })
  })
  return socket
}

document.addEventListener('inertia:navigate', () => initSocket(), { once: true })

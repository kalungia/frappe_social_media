import { call } from 'frappe-ui'

export const DISPATCH_METHOD = 'frappe_social_media.inertia.dispatch'

function toPlain(data) {
  if (!data) return {}
  return JSON.parse(JSON.stringify(data))
}

function hasFiles(data) {
  if (!data || typeof data !== 'object') return false
  if (data instanceof FormData) return true
  return Object.values(data).some((v) => v instanceof File || v instanceof Blob)
}

function toFormData(data) {
  if (data instanceof FormData) return data
  const form = new FormData()
  for (const [key, value] of Object.entries(data)) {
    if (value === undefined || value === null) continue
    if (value instanceof File || value instanceof Blob) form.append(key, value)
    else if (typeof value === 'object') form.append(key, JSON.stringify(value))
    else form.append(key, value)
  }
  return form
}

export async function dispatch({ method = 'get', url, data = {}, only = [], partialComponent = null, headers = {} }) {
  const envelope = {
    method: method.toUpperCase(),
    url,
    referer: window.location.pathname + window.location.search,
    only,
    partial_component: partialComponent,
    inertia: headers['X-Inertia'] !== false,
  }

  if (hasFiles(data)) {
    const form = toFormData(data)
    for (const [key, value] of Object.entries(envelope)) {
      form.append(`_${key}`, typeof value === 'object' ? JSON.stringify(value) : value)
    }
    const response = await fetch(`/api/method/${DISPATCH_METHOD}`, {
      method: 'POST',
      body: form,
      headers: { 'X-Frappe-CSRF-Token': window.csrf_token, Accept: 'application/json' },
      credentials: 'include',
    })
    const body = await response.json().catch(() => ({}))
    if (!response.ok) {
      return { status: response.status, type: 'json', data: { message: serverMessage(body) } }
    }
    return body.message
  }

  try {
    return await call(DISPATCH_METHOD, { request: { ...envelope, data: toPlain(data) } })
  } catch (error) {
    return {
      status: error?.exc_type === 'PermissionError' ? 403 : error?.exc_type === 'DoesNotExistError' ? 404 : 500,
      type: 'json',
      data: { message: error?.messages?.[0] || error?.message || 'Server error' },
    }
  }
}

function serverMessage(body) {
  try {
    if (body._server_messages) {
      const messages = JSON.parse(body._server_messages)
      return JSON.parse(messages[0]).message
    }
  } catch {
  }
  return body.exception || 'Server error'
}

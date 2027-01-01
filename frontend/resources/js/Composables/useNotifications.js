import emitter from '@/Services/emitter'

const errorsToString = errors =>
  Object.values(errors)
    .map(messages => (Array.isArray(messages) ? messages.join('\n') : messages))
    .join('\n')

const useNotifications = () => {
  const notify = (variant, message, button, { group = null } = {}) => {
    if (typeof message !== 'object' || message === null) {
      emitter.emit('notify', { variant, message, button, group })
      return
    }

    if (axios.isAxiosError(message)) {
      if (message.response?.status === 422) {
        emitter.emit('notify', {
          variant,
          message: errorsToString(message.response.data.errors),
          button
        })
      }

      if (message.response?.status === 500) {
        emitter.emit('notify', { variant, message: message.message, button })
      }

      return
    }

    emitter.emit('notify', { variant, message: errorsToString(message), button, group })
  }

  return {
    notify
  }
}

export default useNotifications

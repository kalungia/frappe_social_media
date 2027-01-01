import mitt from 'mitt'

window.__socialEmitter ??= mitt()

export default window.__socialEmitter

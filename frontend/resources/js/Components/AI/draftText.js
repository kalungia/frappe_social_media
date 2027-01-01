export function htmlToText(html) {
  const box = document.createElement('div')
  box.innerHTML = String(html || '').replace(/<\/(div|p)>/g, '</$1>\n').replace(/<br\s*\/?>/g, '\n')
  return box.textContent.replace(/\n$/, '')
}

const escape = (text) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

export function textToHtml(text) {
  return String(text || '')
    .split('\n')
    .map((line) => (line.trim() ? `<div>${escape(line)}</div>` : '<div></div>'))
    .join('')
}

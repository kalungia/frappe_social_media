const ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }

const escape = (text) => text.replace(/[&<>"']/g, (char) => ESCAPES[char])

const link = (href, label) => `<a href="${href}" target="_blank" rel="noopener noreferrer">${label}</a>`

function inline(text) {
  const codes = []
  let html = escape(text).replace(/`([^`\n]+)`/g, (_, code) => {
    codes.push(`<code>${code}</code>`)
    return `\u0000${codes.length - 1}\u0000`
  })
  html = html
    .replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, label, href) => link(href, label))
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+[^\s<).,;:!?'"])/g, (_, before, href) => before + link(href, href))
    .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*\w])\*([^*\n]+)\*(?!\w)/g, '$1<em>$2</em>')
    .replace(/(^|[^_\w])_([^_\n]+)_(?!\w)/g, '$1<em>$2</em>')
  return html.replace(/\u0000(\d+)\u0000/g, (_, index) => codes[index])
}

const LIST_ITEM = /^\s*([-*•]|\d+[.)])\s+(.*)$/

export default function renderMarkdown(source) {
  const lines = String(source || '').replace(/\r\n/g, '\n').split('\n')
  const blocks = []
  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    if (!line.trim()) {
      i++
      continue
    }
    if (line.trim().startsWith('```')) {
      const code = []
      i++
      while (i < lines.length && !lines[i].trim().startsWith('```')) code.push(lines[i++])
      i++
      blocks.push(`<pre><code>${escape(code.join('\n'))}</code></pre>`)
      continue
    }
    const heading = line.match(/^#{1,6}\s+(.*)$/)
    if (heading) {
      blocks.push(`<p><strong>${inline(heading[1])}</strong></p>`)
      i++
      continue
    }
    if (LIST_ITEM.test(line)) {
      const ordered = /^\s*\d/.test(line)
      const items = []
      while (i < lines.length && LIST_ITEM.test(lines[i])) items.push(`<li>${inline(lines[i++].match(LIST_ITEM)[2])}</li>`)
      blocks.push(`<${ordered ? 'ol' : 'ul'}>${items.join('')}</${ordered ? 'ol' : 'ul'}>`)
      continue
    }
    const paragraph = []
    while (i < lines.length && lines[i].trim() && !LIST_ITEM.test(lines[i]) && !lines[i].trim().startsWith('```')) {
      paragraph.push(inline(lines[i++]))
    }
    blocks.push(`<p>${paragraph.join('<br>')}</p>`)
  }
  return blocks.join('')
}

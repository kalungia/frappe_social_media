import usePostVersions from '@/Composables/usePostVersions'

const { getOriginalVersion, getAccountVersion } = usePostVersions()

export const bodyText = html => {
  if (!html) return ''
  const markup = String(html).replace(/<\/(div|p)>/g, '</$1>\n').replace(/<br\s*\/?>/g, '\n')
  const text = new DOMParser().parseFromString(markup, 'text/html').body.textContent || ''

  return text.replace(/\n{3,}/g, '\n\n').trim()
}

export const postContent = (post, filterAccounts = []) => {
  const versions = post.versions || []

  if (!versions.length) {
    return { account: post.accounts[0] || null, excerpt: '', body: '', media: [] }
  }

  const account =
    post.accounts.find(item => filterAccounts.includes(item.id)) || post.accounts[0] || null
  const version =
    (account && filterAccounts.length && getAccountVersion(versions, account.id)) ||
    getOriginalVersion(versions) ||
    versions[0]
  const record = version.content?.[0] || {}

  return {
    account,
    excerpt: (record.excerpt || '').trim(),
    body: bodyText(record.body) || (record.excerpt || '').trim(),
    media: record.media || []
  }
}

import BlueskyIcon from '@/Icons/Bluesky.vue'
import FacebookIcon from '@/Icons/Facebook.vue'
import GoogleBusinessIcon from '@/Icons/GBP.vue'
import InstagramIcon from '@/Icons/Instagram.vue'
import LinkedinIcon from '@/Icons/Linkedin.vue'
import LinkIcon from '@/Icons/Link.vue'
import MastodonIcon from '@/Icons/Mastodon.vue'
import PixelfedIcon from '@/Icons/Pixelfed.vue'
import ThreadsIcon from '@/Icons/Threads.vue'
import TikTokIcon from '@/Icons/TikTok.vue'
import TwitterIcon from '@/Icons/Twitter.vue'
import YoutubeIcon from '@/Icons/Youtube.vue'

const facebook = { icon: FacebookIcon, text: 'text-facebook', badge: 'bg-facebook' }
const linkedin = { icon: LinkedinIcon, text: 'text-linkedin', badge: 'bg-linkedin' }

const PROVIDER_APPEARANCE = {
  facebook,
  facebook_page: facebook,
  twitter: { icon: TwitterIcon, text: 'text-fg-neutral-primary', badge: 'bg-provider-mono' },
  mastodon: { icon: MastodonIcon, text: 'text-mastodon', badge: 'bg-mastodon' },
  pixelfed: { icon: PixelfedIcon, text: 'text-pixelfed', badge: 'bg-pixelfed' },
  bluesky: { icon: BlueskyIcon, text: 'text-bluesky', badge: 'bg-bluesky' },
  instagram: { icon: InstagramIcon, text: 'text-instagram', badge: 'bg-instagram' },
  threads: { icon: ThreadsIcon, text: 'text-fg-neutral-primary', badge: 'bg-provider-mono' },
  linkedin,
  linkedin_page: linkedin,
  tiktok: { icon: TikTokIcon, text: 'text-fg-neutral-primary', badge: 'bg-provider-mono' },
  youtube: { icon: YoutubeIcon, text: 'text-youtube', badge: 'bg-youtube' },
  gbp: { icon: GoogleBusinessIcon, text: '', badge: 'bg-white', ring: 'inset-ring-border' }
}

const FALLBACK_APPEARANCE = {
  icon: LinkIcon,
  text: 'text-fg-neutral-secondary',
  badge: 'bg-fg-neutral-secondary'
}

export const providerAppearance = provider => PROVIDER_APPEARANCE[provider] || FALLBACK_APPEARANCE

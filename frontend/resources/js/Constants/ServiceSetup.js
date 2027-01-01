export const SERVICE_SETUP_APPS = {
  meta: {
    name: 'Facebook',
    title: 'Set up Facebook and Instagram',
    icon: 'facebook_page',
    intro:
      'Facebook needs a free app of your own before this site can post for you. It takes about 5 minutes, and you only do it once. The same app also connects Instagram.',
    console: { label: 'Open Meta for Developers', url: 'https://developers.facebook.com/apps/creation/' },
    steps: [
      {
        text: 'Create an app and give it a name. Under **Use cases**, tick **Manage everything on your Page**, **Manage messaging & content on Instagram** and **Authenticate and request data from users with Facebook Login**. Leave Threads unticked, it needs its own app. On **Business**, pick your business portfolio or skip it, then click **Create app**.'
      },
      {
        text: 'In your app, open **Use cases** and click **Customize** on each one. Add these permissions: on the Page one **pages_show_list**, **pages_manage_posts**, **pages_read_engagement**, **pages_manage_engagement**, **pages_read_user_content**, **read_insights** and **business_management**; on the Instagram one **instagram_basic**, **instagram_content_publish**, **instagram_manage_insights** and **instagram_manage_comments** (with Instagram login: **instagram_business_basic**, **instagram_business_content_publish**, **instagram_business_manage_insights** and **instagram_business_manage_comments**). The comment permissions let Replies read and answer comments.'
      },
      {
        text: 'Open the **Facebook Login** settings, paste these addresses into **Valid OAuth Redirect URIs** and save.',
        values: ['redirect_uris']
      },
      {
        text: 'Go to **App settings › Basic** and add this under **App domains**.',
        values: ['domain']
      },
      {
        text: 'On the same page, copy the **App ID** and **App secret**',
        keys: true
      }
    ],
    tips: [
      'Keep the app in development mode. That works for your own Pages, with no App Review.',
      'Instagram accounts must be professional accounts linked to a Facebook Page.',
      'You only need a privacy policy and data deletion link if you switch the app to Live. Use the privacy policy page of your website.'
    ]
  },
  threads: {
    name: 'Threads',
    title: 'Set up Threads',
    icon: 'threads',
    intro:
      'Threads needs its own free app on Meta for Developers. It takes about 5 minutes, and you only do it once.',
    optionalTitle: 'Also set up Threads',
    optionalText: 'Threads uses a separate app. You can skip this and do it later.',
    console: { label: 'Open Meta for Developers', url: 'https://developers.facebook.com/apps/creation/' },
    steps: [
      {
        text: 'Create a new app and choose the **Access the Threads API** use case.'
      },
      {
        text: 'Open **Use cases › Customize › Settings**. Paste this address into **Redirect callback URLs**. For the **Uninstall** and **Delete** callback URLs, use your site address.',
        values: ['redirect_uris', 'site_url']
      },
      {
        text: 'In **Use cases › Customize › Permissions**, add **threads_read_replies** and **threads_manage_replies** next to the ones already there, so Replies can read and answer replies.'
      },
      {
        text: 'Under **App roles › Roles**, add your Threads profile as a **Threads tester**, then accept the invite in the Threads app (**Settings › Account › Website permissions**).'
      },
      {
        text: 'Back in **Use cases › Customize › Settings**, copy the **Threads app ID** and **Threads app secret**',
        keys: true
      }
    ],
    tips: ['Development mode is fine for your own profile. No App Review needed.']
  },
  twitter: {
    name: 'X',
    title: 'Set up X',
    icon: 'twitter',
    intro:
      'X needs a free developer app before this site can post for you. It takes about 5 minutes, and you only do it once.',
    console: { label: 'Open the X developer portal', url: 'https://developer.x.com/en/portal/dashboard' },
    steps: [
      {
        text: 'Sign in and sign up for a developer account. X creates a project and an app for you.'
      },
      {
        text: 'Open the app and, under **User authentication settings**, click **Set up**.'
      },
      {
        text: 'Choose **Read and write** and **Web App**. Paste the redirect address and your website address, then save.',
        values: ['redirect_uris', 'site_url']
      },
      {
        text: 'Copy the **OAuth 2.0 Client ID** and **Client Secret** X shows you',
        keys: true
      }
    ],
    tips: [
      'Use the OAuth 2.0 Client ID and Client Secret, not the API key.',
      'The free plan has a monthly post limit.'
    ],
    extra: [
      {
        key: 'tier',
        label: 'Your X plan',
        choices: [
          { value: 'free', label: 'Free' },
          { value: 'basic', label: 'Basic' },
          { value: 'pay_as_you_go', label: 'Pay per use' }
        ],
        default: 'pay_as_you_go'
      }
    ]
  },
  linkedin: {
    name: 'LinkedIn',
    title: 'Set up LinkedIn profiles',
    icon: 'linkedin',
    intro:
      'LinkedIn needs a free developer app before this site can post to your profile. It takes about 5 minutes, and you only do it once. Company pages use a second app (LinkedIn Pages).',
    console: { label: 'Open LinkedIn Developers', url: 'https://www.linkedin.com/developers/apps/new' },
    steps: [
      {
        text: 'Create an app. LinkedIn asks for a **LinkedIn Page** to associate it with: pick your company page, then ask a page admin to **Verify** the app from the **Settings** tab.'
      },
      {
        text: 'On the **Products** tab, add **Share on LinkedIn** and **Sign In with LinkedIn using OpenID Connect**. Both are approved right away.'
      },
      {
        text: 'On the **Auth** tab, add this address under **Authorized redirect URLs for your app**.',
        values: ['redirect_uris']
      },
      {
        text: 'On the same tab, copy the **Client ID** and **Primary Client Secret**',
        keys: true
      }
    ],
    tips: [
      'Don’t request the **Community Management API** on this app: LinkedIn only offers it on an app with no other products. Set up **LinkedIn Pages** for company pages.'
    ]
  },
  linkedin_page: {
    name: 'LinkedIn Pages',
    title: 'Set up LinkedIn company pages',
    icon: 'linkedin_page',
    optionalTitle: 'Also set up company pages',
    optionalText: 'Company pages use a second LinkedIn app. You can skip this and do it later.',
    intro:
      'Company pages need a second LinkedIn app, separate from the one for profiles: LinkedIn only grants the Community Management API to an app with no other products. LinkedIn reviews the request before pages can connect.',
    console: { label: 'Open LinkedIn Developers', url: 'https://www.linkedin.com/developers/apps/new' },
    steps: [
      {
        text: 'Create a **second** app and associate it with the same company page. Ask a page admin to **Verify** it from the **Settings** tab.'
      },
      {
        text: 'On the **Products** tab, request the **Community Management API** and nothing else: it must be the only product on the app. Start with the **Development** tier and fill in the access request form.'
      },
      {
        text: 'On the **Auth** tab, add this address under **Authorized redirect URLs for your app**.',
        values: ['redirect_uris']
      },
      {
        text: 'Check that the **OAuth 2.0 scopes** on the Auth tab include these. They appear once LinkedIn approves the request.',
        values: ['scopes']
      },
      {
        text: 'On the same tab, copy the **Client ID** and **Primary Client Secret**',
        keys: true
      }
    ],
    tips: [
      'Until LinkedIn approves the Community Management API, connecting a company page won’t work. You can save the keys now and connect once it’s approved.',
      'Only admins of a page can connect it.',
      'If an older app of yours already has the Community Management API next to the other products, you can paste its keys here too.'
    ]
  },
  tiktok: {
    name: 'TikTok',
    title: 'Set up TikTok',
    icon: 'tiktok',
    intro:
      'TikTok needs a free developer app before this site can post for you. It takes about 10 minutes, and you only do it once.',
    console: { label: 'Open TikTok for Developers', url: 'https://developers.tiktok.com/apps/' },
    steps: [
      {
        text: 'Click **Connect an app**, then fill in the app details. Use your website address where TikTok asks for one.',
        values: ['site_url']
      },
      {
        text: 'Add **Login Kit** and paste this address under **Redirect URI**.',
        values: ['redirect_uris']
      },
      {
        text: 'Add **Content Posting API** and turn on **Direct Post**. Under **Scopes**, make sure these are added.',
        values: ['scopes']
      },
      {
        text: 'Copy the **Client key** and **Client secret** from the top of the app page',
        keys: true
      }
    ],
    tips: [
      'Until TikTok reviews your app, posts can only be private (visible to you only).',
      'To post photos, verify your site domain under **URL properties**.'
    ]
  },
  google: {
    name: 'Google',
    title: 'Set up YouTube and Google Business Profile',
    icon: 'youtube',
    intro:
      'Google needs a free app of your own before this site can post for you. It takes about 10 minutes, and you only do it once. The same app connects YouTube and Business Profile.',
    console: {
      label: 'Open Google Cloud',
      url: 'https://console.cloud.google.com/apis/library/youtube.googleapis.com'
    },
    steps: [
      {
        text: 'Create a project, then enable the **YouTube Data API v3**.'
      },
      {
        text: 'Open **Google Auth Platform** and click **Get started**. Choose **External**, then add your Google account under **Audience › Test users**.'
      },
      {
        text: 'Go to **Clients › Create client**, choose **Web application**, and add these addresses under **Authorized redirect URIs**.',
        values: ['redirect_uris']
      },
      {
        text: 'Copy the **Client ID** and **Client secret** Google shows you',
        keys: true
      }
    ],
    tips: [
      'While the app is in testing mode, logins expire every 7 days. Publish the app to stay connected.',
      'Answering YouTube comments from Replies uses the **youtube.force-ssl** scope. If you list scopes under **Data Access**, add it there too.',
      'For Business Profile, Google has to approve API access for your project first.'
    ]
  }
}

export const PROVIDER_SETUP_APP = {
  facebook_page: 'meta',
  instagram: 'meta',
  threads: 'threads',
  twitter: 'twitter',
  linkedin: 'linkedin',
  linkedin_page: 'linkedin_page',
  tiktok: 'tiktok',
  youtube: 'google',
  gbp: 'google'
}

export const OPTIONAL_SETUP_APPS = {
  meta: ['threads'],
  linkedin: ['linkedin_page']
}

export const SERVICE_SETUP_APP = {
  facebook: 'meta',
  threads: 'threads',
  twitter: 'twitter',
  linkedin: 'linkedin',
  linkedin_page: 'linkedin_page',
  tiktok: 'tiktok',
  google: 'google'
}

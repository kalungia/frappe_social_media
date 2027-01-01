<script setup>
import {computed, provide, reactive, ref, watch} from "vue";
import {Head, useForm} from '@inertiajs/vue3';
import {router} from "@inertiajs/vue3";
import {cloneDeep, debounce} from "lodash";
import useMounted from "@/Composables/useMounted";
import usePost from "@/Composables/usePost";
import usePostVersions from "@/Composables/usePostVersions";
import useNotifications from "@/Composables/useNotifications";
import PageHeader from "@/Components/DataDisplay/PageHeader.vue";
import PostForm from "@/Components/Post/PostForm.vue";
import PostActions from "@/Components/Post/PostActions.vue";
import PostPreviewProviders from "@/Components/Post/PostPreviewProviders.vue"
import PostDeliveryList from "@/Components/Post/PostDeliveryList.vue"
import PaperAirplaneIcon from "@/Icons/PaperAirplane.vue"
import TertiaryButton from "@/Components/Button/TertiaryButton.vue"
import StatusDot from "@/Components/DataDisplay/StatusDot.vue"
import PostTags from "@/Components/Post/PostTags.vue"
import TagIcon from "@/Icons/Tag.vue"
import PostStatus from "@/Components/Post/PostStatus.vue";
import TaskChip from "@/Components/Tasks/TaskChip.vue";
import Alert from "@/Components/Util/Alert.vue";
import PostErrors from "@/Components/Post/PostErrors.vue";
import EyeIcon from "@/Icons/Eye.vue"
import Tabs from "../../Components/Navigation/Tabs.vue";
import Tab from "../../Components/Navigation/Tab.vue";
import SidebarIcon from "@/Icons/Sidebar.vue";
import SparklesIcon from "@/Icons/Sparkles.vue";
import ChatPanel from "@/Components/AI/ChatPanel.vue";
import AiSetupHint from "@/Components/AI/AiSetupHint.vue";
import {usePage} from "@inertiajs/vue3";

const props = defineProps(['post', 'schedule_at', 'accounts', 'prefill', 'ai_session']);

const post = props.post ? cloneDeep(props.post) : null;

const context = reactive({
    errors: {},
});

provide('postCtx', context);

const {isMounted} = useMounted();
const showPreview = ref(false);
const isLoading = ref(false);
const triedToSave = ref(false);
const hasError = ref(false);

const hasSettledAccounts = computed(() => {
    if (!props.post) {
        return false;
    }

    return props.post.accounts.some(account => account.external_url || (account.errors && Object.keys(account.errors).length));
});

const hasFailedAccounts = computed(() => {
    if (!props.post) {
        return false;
    }

    return props.post.accounts.some(account => !account.external_url && account.errors && Object.keys(account.errors).length);
});

const aiEnabled = computed(() => !!usePage().props.ai?.enabled);
const aiTab = computed(() => aiEnabled.value || !!usePage().props.ai?.can_configure);

const aiSession = ref(props.ai_session || null);

const openChat = (session = aiSession.value) => {
    router.visit(`${route('social.chats.show', {session})}${props.post ? `?post=${props.post.id}` : ''}`);
}

if (aiEnabled.value && aiSession.value && new URLSearchParams(window.location.search).get('chat') === '1') {
    openChat();
}

const selectChat = (chat) => {
    if (!chat) {
        aiSession.value = null;
        return;
    }

    if (chat.post && chat.post !== props.post?.id) {
        openChat(chat.id);
        return;
    }

    aiSession.value = chat.id;
}

const tab = ref(hasSettledAccounts.value ? 'delivery' : (aiTab.value ? 'ai' : 'preview'));

const setTab = (id) => {
    tab.value = id;
    sectionScrollProgress.value = 0;
}

const tabTitles = {
    ai: 'Write with AI',
    delivery: 'Delivery',
    preview: 'Preview',
    tags: 'Labels',
};

const SECTION_FADE_HEIGHT = 40;

const sectionScrollProgress = ref(0);

const onSectionScroll = (event) => {
    sectionScrollProgress.value = Math.min(event.target.scrollTop / SECTION_FADE_HEIGHT, 1);
}

const {isInHistory, isScheduleProcessing, editAllowed} = usePost();
const {versionObject} = usePostVersions();
const {notify} = useNotifications();

const form = useForm({
    accounts: post ? post.accounts.map(account => account.id) : [],
    versions: post ? post.versions : [versionObject(0, true, props.prefill.body)],
    tags: post ? post.tags : [],
    date: post ? post.scheduled_at.date : props.schedule_at.date,
    time: post ? post.scheduled_at.time : props.schedule_at.time,
});

const postAccounts = computed(() => {
    if (isInHistory.value) {
        return props.post.accounts;
    }

    return props.accounts.filter(account => form.accounts.includes(account.id));
});

const deliveryItem = computed(() => {
    const delivered = new Map(props.post.accounts.map(account => [account.id, account]));

    return {
        ...props.post,
        accounts: postAccounts.value.map(account => delivered.get(account.id) || account),
    };
});

watch(isScheduleProcessing, (publishing) => {
    if (publishing) {
        setTab('delivery');
    }
});

const store = (data) => {
    router.post(route('social.posts.store'), data, {
        onSuccess() {
            triedToSave.value = true;
            watchTags();
        }
    });
}

const update = (data) => {
    isLoading.value = true;

    axios.put(route('social.posts.update', {post: props.post.id}), data)
        .then(() => {
            hasError.value = false;
        }).catch((error) => {
        if (error.response.status !== 422) {
            notify('error', error.response.data.message);
            hasError.value = true;
            return;
        }

        const validationErrors = error.response.data.errors;

        const mustRefreshPage = validationErrors.hasOwnProperty('in_history') || validationErrors.hasOwnProperty('publishing');

        if (!mustRefreshPage) {
            notify('error', validationErrors);
            hasError.value = true;
        }

        if (mustRefreshPage) {
            router.visit(route('social.posts.edit', {post: props.post.id}));
        }
    }).finally(() => {
        triedToSave.value = true;
        isLoading.value = false;
    });
}

const save = () => {
    const data = {
        accounts: form.accounts.slice(0),
        versions: form.versions.map((version) => {
            return {
                account_id: version.account_id,
                is_original: version.is_original,
                options: version.options || {},
                content: version.content.map((item) => {
                    return {
                        body: item.body,
                        media: item.media.map(itemMedia => itemMedia.id)
                    }
                })
            }
        }),
        tags: form.tags.map(tag => tag.id),
        date: form.date,
        time: form.time
    }

    if (!props.post) {
        store(data);
    }

    if (props.post) {
        update(data);
    }
}

const watchTags = () => {
    watch(() => props.post?.tags, (val) => {
        if (val) {
            form.tags = val;
        }
    })
}

if (props.post) {
    watchTags();
}

const onDraftSaved = () => {
    if (!props.post) {
        axios.get(route('social.ai.sessionPost', {session: aiSession.value})).then((response) => {
            if (response.data.post) {
                router.visit(route('social.posts.edit', {post: response.data.post}));
            }
        });
        return;
    }

    router.reload({
        only: ['post'],
        onSuccess(page) {
            form.accounts = page.props.post.accounts.map(account => account.id);
            form.versions = cloneDeep(page.props.post.versions);
        }
    });
}

watch(form, debounce(() => {
    if (editAllowed.value) {
        save();
    }
}, 300))
</script>
<template>
  <Head title="Your post" />

  <div class="flex flex-col grow h-full overflow-y-auto">
    <div class="flex flex-row h-full overflow-y-auto">
      <div class="w-full h-full flex flex-col overflow-x-hidden overflow-y-auto">
        <div class="flex flex-col h-full">
          <PostErrors />

          <div class="grow min-h-0 overflow-y-auto">
            <PageHeader title="Your post">
              <template #afterTitle>
                <div v-if="$page.props.post" class="flex items-center">
                  <PostStatus :value="$page.props.post.status" />
                  <TaskChip v-if="$page.props.post.task" :task="$page.props.post.task" class="ml-s" />
                  <div
                    class="flex items-center text-sm font-medium"
                    :class="{ 'ml-s': triedToSave || hasError }"
                  >
                    <StatusDot
                      :variant="hasError ? 'error' : 'success'"
                      :class="{ hidden: !triedToSave, 'animate-ping': isLoading }"
                      class="mr-xxs"
                    />
                    <div v-if="!hasError && triedToSave">Saved</div>
                    <div v-if="hasError">Error on saving</div>
                  </div>
                </div>
              </template>
            </PageHeader>

            <div class="w-full m-container mx-auto row-px row-py">
              <Alert v-if="isInHistory" :closeable="false" class="mb-base">
                Posts in history cannot be edited.
              </Alert>

              <Alert v-if="isScheduleProcessing" :closeable="false" variant="warning" class="mb-base">
                This post is being published, check back shortly!
              </Alert>

              <PostForm :form="form" :accounts="$page.props.accounts" />
            </div>
          </div>

          <PostActions :form="form" class="shrink-0" />
        </div>
      </div>
      <div
        :class="{
          'translate-x-0': showPreview,
          'translate-x-full lg:translate-x-0': !showPreview
        }"
        class="fixed lg:relative w-full lg:w-[490px] lg:max-w-[50%] lg:shrink-0 h-full overflow-hidden flex flex-col border-l border-border bg-surface transition-transform ease-in-out duration-200"
      >
        <Teleport v-if="isMounted && (form.accounts.length || aiTab)" to="#navRightButton">
          <TertiaryButton
            aria-label="Preview"
            :aria-pressed="showPreview"
            size="sm"
            class="lg:hidden"
            @click="showPreview = !showPreview"
          >
            <template #icon>
              <SidebarIcon />
            </template>
          </TertiaryButton>
        </Teleport>

        <div class="flex flex-row h-full min-h-0">
          <div class="shrink-0 flex flex-col px-m py-s">
            <Tabs vertical>
              <Tab v-if="aiTab" v-tooltip="'Write with AI'" :active="tab === 'ai'" @click="setTab('ai')">
                <template #icon>
                  <SparklesIcon />
                </template>
              </Tab>
              <Tab
                v-tooltip="'Delivery'"
                :active="tab === 'delivery'"
                :disabled="$page.props.post === null"
                @click="setTab('delivery')"
              >
                <template #icon>
                  <span class="relative inline-flex">
                    <PaperAirplaneIcon />
                    <span
                      v-if="hasFailedAccounts"
                      class="absolute -top-1 -right-1 w-2 h-2 rounded-full bg-fg-error"
                    />
                  </span>
                </template>
              </Tab>
              <Tab v-tooltip="'Preview'" :active="tab === 'preview'" @click="setTab('preview')">
                <template #icon>
                  <EyeIcon />
                </template>
              </Tab>
              <Tab v-tooltip="'Labels'" :active="tab === 'tags'" @click="setTab('tags')">
                <template #icon>
                  <TagIcon />
                </template>
              </Tab>
            </Tabs>
          </div>

          <div class="grow min-w-0 flex flex-col min-h-0">
            <div class="shrink-0 px-m pt-m pl-0 flex items-start justify-between gap-s">
              <div
                class="inline-flex items-center gap-xs text-xs leading-5 font-medium text-fg-neutral-secondary"
              >
                {{ tabTitles[tab] }}
              </div>
            </div>

            <div
              class="relative grow min-h-0 flex flex-col"
              :style="{ '--scroll-progress': sectionScrollProgress }"
              @scroll.capture="onSectionScroll"
            >
              <div
                class="pointer-events-none absolute inset-x-0 top-0 z-10 h-l scroll-blur-fade-b"
              />

              <div class="grow min-h-0 flex flex-col overflow-y-auto scroll-fade-t">
                <template v-if="tab === 'ai' && aiEnabled">
                  <ChatPanel
                    :session="aiSession"
                    :post="$page.props.post ? $page.props.post.id : null"
                    :accounts="form.accounts"
                    class="p-m pl-0 grow min-h-0"
                    @started="aiSession = $event"
                    @saved="onDraftSaved"
                    @select="selectChat"
                  >
                    <template #actions>
                      <TertiaryButton v-if="aiSession" size="sm" @click="openChat()">Full view</TertiaryButton>
                    </template>
                  </ChatPanel>
                </template>
                <template v-else-if="tab === 'ai'">
                  <AiSetupHint :ai="$page.props.ai" class="mr-m mt-m" />
                </template>

                <template v-if="tab === 'delivery' && $page.props.post !== null">
                  <PostDeliveryList :item="deliveryItem" class="p-m pl-0" />
                </template>

                <template v-if="tab === 'preview'">
                  <PostPreviewProviders
                    :accounts="postAccounts"
                    :versions="form.versions"
                    class="p-m pl-0"
                  />
                </template>

                <template v-if="tab === 'tags'">
                  <PostTags :items="form.tags" class="p-m pl-0" @update="form.tags = $event" />
                </template>

              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

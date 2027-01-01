<script setup>
import { ref } from 'vue'
import { cloneDeep } from 'lodash'
import useBrandKit from '@/Composables/useBrandKit'
import BrandSection from '@/Components/BrandKit/BrandSection.vue'
import ColorSwatch from '@/Components/BrandKit/ColorSwatch.vue'
import LogoTile from '@/Components/BrandKit/LogoTile.vue'
import BrandPreviewCard from '@/Components/BrandKit/BrandPreviewCard.vue'
import ImageGrid from '@/Components/Media/ImageGrid.vue'
import Input from '@/Components/Form/Input.vue'
import Select from '@/Components/Form/Select.vue'
import Label from '@/Components/Form/Label.vue'
import TertiaryButton from '@/Components/Button/TertiaryButton.vue'
import SecondaryButton from '@/Components/Button/SecondaryButton.vue'
import PlusMini from '@/Icons/PlusMini.vue'
import TrashMini from '@/Icons/TrashMini.vue'

const props = defineProps({
  kit: {
    type: Object,
    required: true
  }
})

const { save, saving } = useBrandKit()

const editing = ref(null)
const draft = ref({})

const edit = (section, fields) => {
  editing.value = section
  draft.value = cloneDeep(fields)
}

const saveSection = (section) => save(section, draft.value, { onSuccess: () => (editing.value = null) })

const setLogo = (field, media) => save('logos', {
  logo_primary: props.kit.logo_primary?.id || null,
  logo_reversed: props.kit.logo_reversed?.id || null,
  [field]: media?.id || null
})

const setImages = (table, items) => save(table, { [table]: items.map((item) => item.id) })
</script>
<template>
  <div class="grid grid-cols-1 lg:grid-cols-3 gap-base items-start">
    <div class="lg:col-span-2 flex flex-col gap-base min-w-0">
      <BrandSection title="Logos" description="Your main mark for light backgrounds and a reversed one for dark.">
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-base">
          <LogoTile label="Primary mark" :logo="kit.logo_primary" @pick="setLogo('logo_primary', $event)" @remove="setLogo('logo_primary', null)" />
          <LogoTile label="Reversed mark" :logo="kit.logo_reversed" dark @pick="setLogo('logo_reversed', $event)" @remove="setLogo('logo_reversed', null)" />
        </div>
      </BrandSection>

      <BrandSection
        title="Colors"
        description="The colors your posts use, and what each one is for."
        :editing="editing === 'colors'"
        :saving="saving"
        @edit="edit('colors', { colors: kit.colors.length ? kit.colors : [{ name: '', hex: '#4F46E5', role: '' }] })"
        @save="saveSection('colors')"
        @cancel="editing = null"
      >
        <div v-if="kit.colors.length" class="flex flex-wrap gap-xs">
          <ColorSwatch v-for="(color, index) in kit.colors" :key="index" :color="color" />
        </div>
        <p v-else class="text-sm text-fg-neutral-secondary">No colors yet.</p>

        <template #edit>
          <div class="flex flex-col gap-xs">
            <div v-for="(color, index) in draft.colors" :key="index" class="flex items-center gap-xs">
              <input v-model="color.hex" type="color" :aria-label="`Color ${index + 1}`" class="h-9 w-11 shrink-0 cursor-pointer rounded-default border border-border bg-surface p-0.5" />
              <Input v-model="color.hex" class="!w-28" aria-label="Hex" />
              <Input v-model="color.name" placeholder="Name, like Indigo" aria-label="Name" />
              <Input v-model="color.role" placeholder="Used for, like buttons and links" aria-label="Used for" />
              <TertiaryButton aria-label="Remove color" @click="draft.colors.splice(index, 1)">
                <template #icon><TrashMini /></template>
              </TertiaryButton>
            </div>
            <SecondaryButton class="self-start" size="sm" @click="draft.colors.push({ name: '', hex: '#000000', role: '' })">
              <template #icon><PlusMini /></template>
              Add color
            </SecondaryButton>
          </div>
        </template>
      </BrandSection>

      <BrandSection
        title="Fonts"
        :editing="editing === 'fonts'"
        :saving="saving"
        @edit="edit('fonts', { heading_font: kit.heading_font, body_font: kit.body_font, font_note: kit.font_note })"
        @save="saveSection('fonts')"
        @cancel="editing = null"
      >
        <dl class="grid grid-cols-1 sm:grid-cols-2 gap-s text-sm">
          <div>
            <dt class="text-fg-neutral-secondary">Headings</dt>
            <dd class="text-lg font-semibold" :style="kit.heading_font ? { fontFamily: kit.heading_font } : {}">{{ kit.heading_font || 'Not set' }}</dd>
          </div>
          <div>
            <dt class="text-fg-neutral-secondary">Body</dt>
            <dd class="text-lg" :style="kit.body_font ? { fontFamily: kit.body_font } : {}">{{ kit.body_font || 'Not set' }}</dd>
          </div>
          <p v-if="kit.font_note" class="sm:col-span-2 text-fg-neutral-secondary">{{ kit.font_note }}</p>
        </dl>

        <template #edit>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-s">
            <div><Label for="heading_font">Headings font</Label><Input id="heading_font" v-model="draft.heading_font" placeholder="Poppins" /></div>
            <div><Label for="body_font">Body font</Label><Input id="body_font" v-model="draft.body_font" placeholder="Inter" /></div>
            <div class="sm:col-span-2"><Label for="font_note">Why these fonts</Label><Input id="font_note" v-model="draft.font_note" placeholder="Friendly and easy to read on a phone" /></div>
          </div>
        </template>
      </BrandSection>

      <BrandSection
        title="Photos and logo"
        :editing="editing === 'photos'"
        :saving="saving"
        @edit="edit('photos', { photo_source: kit.photo_source || kit.choices.photo_source[1], logo_on_posts: kit.logo_on_posts || kit.choices.logo_on_posts[1] })"
        @save="saveSection('photos')"
        @cancel="editing = null"
      >
        <dl class="grid grid-cols-1 sm:grid-cols-2 gap-s text-sm">
          <div><dt class="text-fg-neutral-secondary">Photos</dt><dd>{{ kit.photo_source || 'Not set' }}</dd></div>
          <div><dt class="text-fg-neutral-secondary">Logo on posts</dt><dd>{{ kit.logo_on_posts || 'Not set' }}</dd></div>
        </dl>

        <template #edit>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-s">
            <div>
              <Label for="photo_source">Photos</Label>
              <Select id="photo_source" v-model="draft.photo_source">
                <option v-for="option in kit.choices.photo_source" :key="option" :value="option">{{ option }}</option>
              </Select>
            </div>
            <div>
              <Label for="logo_on_posts">Logo on posts</Label>
              <Select id="logo_on_posts" v-model="draft.logo_on_posts">
                <option v-for="option in kit.choices.logo_on_posts" :key="option" :value="option">{{ option }}</option>
              </Select>
            </div>
          </div>
        </template>
      </BrandSection>

      <BrandSection title="Backgrounds" description="Images to put text on.">
        <ImageGrid :items="kit.backgrounds" size="size-24" add-label="Add backgrounds" @add="setImages('backgrounds', [...kit.backgrounds, ...$event])" @remove="setImages('backgrounds', kit.backgrounds.filter(item => item.id !== $event.id))" />
      </BrandSection>

      <BrandSection title="Posts you love" description="Posts whose look you would like to follow.">
        <ImageGrid :items="kit.inspirations" size="size-24" add-label="Add posts" @add="setImages('inspirations', [...kit.inspirations, ...$event])" @remove="setImages('inspirations', kit.inspirations.filter(item => item.id !== $event.id))" />
      </BrandSection>
    </div>

    <div class="lg:sticky lg:top-base flex flex-col gap-xs">
      <div class="text-xs font-medium text-fg-neutral-secondary">Preview</div>
      <BrandPreviewCard :kit="kit" />
    </div>
  </div>
</template>

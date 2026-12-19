<template>
  <div
    v-if="isEnabled && watermarkText"
    aria-hidden="true"
    class="pointer-events-none fixed inset-0 z-50 select-none overflow-hidden"
    :style="overlayStyle"
  />
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useAppStore } from '@/stores/app'
import { useSiteStore } from '@/stores/site'
import { useUserStore } from '@/stores/user'

const props = withDefaults(
  defineProps<{
    enabled?: boolean
    text?: string
    opacity?: number
    tileWidth?: number
    tileHeight?: number
  }>(),
  {
    enabled: undefined,
    text: '',
    opacity: 0.14,
    tileWidth: 260,
    tileHeight: 160,
  },
)

const appStore = useAppStore()
const siteStore = useSiteStore()
const userStore = useUserStore()
const backgroundImageUrl = ref('')

const isEnabled = computed(() =>
  props.enabled !== undefined ? props.enabled : siteStore.siteConfig.watermarkEnabled,
)

const watermarkText = computed(() => {
  if (props.text) return props.text
  const template = siteStore.siteConfig.watermarkTemplate.trim()
  if (template) {
    const rendered = template
      .replaceAll('{username}', userStore.name)
      .replaceAll('{alias}', userStore.nickname || userStore.name)
      .replaceAll('{site_name}', siteStore.siteConfig.name || siteStore.siteConfig.shortName)
      .replace(/\s+/g, ' ')
      .trim()
    if (rendered) return rendered
  }
  if (userStore.nickname && userStore.name) {
    return `${userStore.nickname} (${userStore.name})`
  }
  return userStore.name || siteStore.siteConfig.shortName || ''
})

function renderWatermarkTile(): void {
  if (typeof document === 'undefined' || !isEnabled.value || !watermarkText.value) {
    backgroundImageUrl.value = ''
    return
  }

  const canvas = document.createElement('canvas')
  canvas.width = props.tileWidth
  canvas.height = props.tileHeight
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  const computedColor = getComputedStyle(document.documentElement)
    .getPropertyValue('--app-text-muted')
    .trim()

  ctx.clearRect(0, 0, canvas.width, canvas.height)
  ctx.save()
  ctx.translate(canvas.width / 2, canvas.height / 2)
  ctx.rotate((-22 * Math.PI) / 180)
  ctx.globalAlpha = props.opacity
  ctx.fillStyle = computedColor || 'currentColor'
  ctx.font = '500 13px sans-serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillText(watermarkText.value, 0, 0)
  ctx.restore()

  backgroundImageUrl.value = canvas.toDataURL('image/png')
}

const overlayStyle = computed(() => ({
  backgroundImage: backgroundImageUrl.value ? `url("${backgroundImageUrl.value}")` : 'none',
  backgroundRepeat: 'repeat',
}))

watch(
  [isEnabled, watermarkText, () => appStore.isDark, () => props.opacity],
  () => {
    renderWatermarkTile()
  },
  { flush: 'post' },
)

onMounted(() => {
  renderWatermarkTile()
})
</script>

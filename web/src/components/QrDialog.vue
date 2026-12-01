<script setup>
import { computed, ref, watch, nextTick } from 'vue'
import { qrMatrix, qrSvgPath } from '../qr.js'
import { t } from '../i18n.js'
import NavIcon from './NavIcon.vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  title: { type: String, default: '' },
  url: { type: String, default: '' },
})
const emit = defineEmits(['close'])
const dialog = ref(null)
const copied = ref(false)

watch(() => props.open, async val => {
  await nextTick()
  const el = dialog.value
  if (!el || typeof el.showModal !== 'function') return
  if (val && !el.open) el.showModal()
  else if (!val && el.open) el.close()
})

const qr = computed(() => {
  if (!props.open || !props.url) return null
  try {
    const matrix = qrMatrix(props.url)
    return { size: matrix.length, path: qrSvgPath(matrix) }
  } catch {
    return null
  }
})

async function copyUrl() {
  if (!props.url) return
  try {
    if (globalThis.navigator?.clipboard?.writeText) {
      await globalThis.navigator.clipboard.writeText(props.url)
    } else if (globalThis.document) {
      const ta = globalThis.document.createElement('textarea')
      ta.value = props.url
      ta.style.position = 'fixed'
      ta.style.opacity = '0'
      globalThis.document.body.appendChild(ta)
      ta.select()
      globalThis.document.execCommand('copy')
      ta.remove()
    }
    copied.value = true
    setTimeout(() => { copied.value = false }, 1800)
  } catch {}
}
</script>
<template>
  <dialog ref="dialog" @cancel="emit('close')" @close="emit('close')">
    <div v-if="open" class="qr-dialog">
      <div class="panel-head">
        <h2>{{ title || t('Client link') }}</h2>
        <button type="button" class="btn sm ghost" :aria-label="t('Cancel')" @click="emit('close')"><NavIcon name="close" :size="14" /></button>
      </div>
      <div v-if="qr" class="qr-box">
        <svg :viewBox="`-3 -3 ${qr.size + 6} ${qr.size + 6}`" width="220" height="220" shape-rendering="crispEdges">
          <rect :x="-3" :y="-3" :width="qr.size + 6" :height="qr.size + 6" fill="#ffffff" />
          <path :d="qr.path" fill="#000000" />
        </svg>
      </div>
      <p class="break mono field-note" style="margin: 10px 0">{{ url }}</p>
      <div class="actions" style="margin: 0">
        <button type="button" class="btn sm primary" @click="copyUrl">
          <NavIcon :name="copied ? 'check' : 'copy'" :size="13" />
          <span>{{ copied ? t('Copied') : t('Copy link') }}</span>
        </button>
        <button type="button" class="btn sm" @click="emit('close')">{{ t('Close') }}</button>
      </div>
    </div>
  </dialog>
</template>
<style scoped>
.qr-box {
  display: flex;
  justify-content: center;
  padding: 12px;
  background: #ffffff;
  border-radius: var(--radius);
  border: 1px solid var(--line);
}
</style>

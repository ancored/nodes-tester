import { ref } from 'vue'

export const THEMES = ['auto', 'dark', 'light']
const KEY = 'nt_theme'

function initial() {
  try {
    const saved = globalThis.localStorage?.getItem(KEY)
    if (THEMES.includes(saved)) return saved
  } catch {}
  return 'auto'
}

export const theme = ref(initial())

export function applyTheme(mode = theme.value) {
  const doc = globalThis.document?.documentElement
  if (!doc) return
  if (mode === 'dark' || mode === 'light') doc.dataset.theme = mode
  else delete doc.dataset.theme
}

export function setTheme(mode) {
  if (!THEMES.includes(mode)) return
  theme.value = mode
  try { globalThis.localStorage?.setItem(KEY, mode) } catch {}
  applyTheme(mode)
}

applyTheme(theme.value)

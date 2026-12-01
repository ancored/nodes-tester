<script setup>
import { computed, ref, onMounted, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { sections, nodeSections, helpTopic } from './router.js'
import { useSnapshot, refresh } from './store.js'
import { auth, login, requestLogout, initSession } from './api.js'
import { BOX_DASHBOARD, provisionBoxDashboard } from './boxdash.js'
import { t, lang, setLang, LANGS, locale } from './i18n.js'
import { theme, setTheme } from './theme.js'
import HelpButton from './components/HelpButton.vue'
import HelpPanel from './components/HelpPanel.vue'
import NavIcon from './components/NavIcon.vue'

const s = useSnapshot(), route = useRoute()
const SOURCE_URL = 'https://github.com/ancored/nodes-tester'
const token = ref(''), remember = ref(false), showLogin = ref(false), menuOpen = ref(false)
const loginDialog = ref(null)

const isNodeList = computed(() => nodeSections.some(x => x.path === route.path))
const isNodesSection = computed(() => isNodeList.value || route.path.startsWith('/nodes/'))

const NAV_GROUPS = computed(() => [
  { key: 'monitor', label: t('Monitoring'), items: sections.filter(x => x.group === 'monitor') },
  { key: 'manage', label: t('Management'), items: sections.filter(x => x.group === 'manage') },
  { key: 'system', label: t('System'), items: sections.filter(x => x.group === 'system') },
])

const runnerRunning = computed(() => !!s.data.runner?.running)
const THEME_OPTIONS = computed(() => [
  { id: 'auto', icon: 'auto', label: t('Auto theme') },
  { id: 'dark', icon: 'moon', label: t('Dark theme') },
  { id: 'light', icon: 'sun', label: t('Light theme') },
])

async function enter() {
  await login(token.value, remember.value)
  token.value = ''
  if (auth.verified) showLogin.value = false
}

watch(showLogin, async open => {
  await nextTick()
  const el = loginDialog.value
  if (!el || typeof el.showModal !== 'function') return
  if (open && !el.open) el.showModal()
  else if (!open && el.open) el.close()
})

onMounted(initSession)
// Секрет API sing-box подставляется в Dashboard только администратору; без входа она спросит его сама.
watch(() => auth.verified, v => { if (v) provisionBoxDashboard().catch(() => {}) }, { immediate: true })
watch(() => [route.name, lang.value], () => {
  if (globalThis.document && route.name) document.title = t(route.name) + ' · nodes-tester'
}, { immediate: true })
</script>
<template>
  <div class="layout">
    <aside class="sidebar">
      <div class="brand">
        <span class="brand-identity">
          <img class="project-icon" src="/nodes-tester-icon.svg" width="28" height="28" alt="" />
          <span>nodes-tester</span>
          <span v-if="auth.capabilities.version" class="brand-ver">{{ auth.capabilities.version }}</span>
        </span>
        <button class="btn sm mobile-menu" @click="menuOpen = !menuOpen" :aria-expanded="menuOpen">
          <NavIcon :name="menuOpen ? 'close' : 'menu'" :size="15" />{{ t('Menu') }}
        </button>
      </div>
      <nav class="nav" :class="{ expanded: menuOpen }" :aria-label="t('Main sections')">
        <div v-for="grp in NAV_GROUPS" :key="grp.key" class="nav-group">
          <div class="nav-group-label">{{ grp.label }}</div>
          <RouterLink
            v-for="item in grp.items"
            :key="item.path"
            :to="item.path"
            @click="menuOpen = false"
            :class="{ selected: item.path === '/nodes' && isNodesSection }"
          >
            <NavIcon :name="item.icon" :size="15" />
            <span>{{ t(item.name) }}</span>
          </RouterLink>
        </div>
        <a :href="BOX_DASHBOARD" target="_blank" rel="noopener" class="external" :title="t('The official panel of the sing-box API service')">
          <NavIcon name="external" :size="15" />
          <span>sing-box dashboard</span>
        </a>
      </nav>
      <div class="sidebar-foot" :class="{ expanded: menuOpen }">
        <div class="foot-row">
          <label class="lang-switch">
            <span>{{ t('Language') }}</span>
            <select :value="lang" @change="setLang($event.target.value)">
              <option v-for="l in LANGS" :key="l.code" :value="l.code" :lang="l.code">{{ l.name }}</option>
            </select>
          </label>
          <div class="theme-switch" role="group" :aria-label="t('Color theme')">
            <button
              v-for="opt in THEME_OPTIONS"
              :key="opt.id"
              type="button"
              :class="{ on: theme === opt.id }"
              :title="opt.label"
              :aria-label="opt.label"
              :aria-pressed="theme === opt.id"
              @click="setTheme(opt.id)"
            >
              <NavIcon :name="opt.icon" :size="14" />
            </button>
          </div>
        </div>
        <a :href="auth.capabilities.source_url || SOURCE_URL" target="_blank" rel="noopener" class="source-link" :title="t('nodes-tester {version}, AGPL-3.0 licence', { version: auth.capabilities.version || '' })">
          <span>{{ t('Source code') }}</span>
          <NavIcon name="external" :size="12" />
        </a>
      </div>
    </aside>
    <div class="content">
      <header class="topbar">
        <div class="topbar-title">
          <h1>{{ t($route.name || '') }}</h1>
          <HelpButton v-if="helpTopic($route) && $route.path !== '/help'" :topic="helpTopic($route)" />
        </div>
        <div class="spacer"></div>
        <div class="topbar-meta">
          <span class="pill" :class="s.error ? 'pill-bad' : runnerRunning ? 'pill-good' : 'pill-mut'">
            <span class="status-dot" :class="{ pulse: runnerRunning && !s.error }"></span>
            {{ s.error ? t('No fresh data') : s.generated ? t('Snapshot {time}', { time: s.generated }) : t('Loading…') }}
          </span>
          <button class="btn sm" @click="refresh" :aria-label="t('Refresh data')">
            <NavIcon name="refresh" :size="14" />
            <span>{{ t('Refresh') }}</span>
          </button>
          <template v-if="auth.verified">
            <span class="pill pill-accent"><NavIcon name="lock" :size="12" />{{ t('Admin') }}</span>
            <button class="btn sm ghost" @click="requestLogout">
              <NavIcon name="logout" :size="14" />
              <span>{{ t('Log out') }}</span>
            </button>
          </template>
          <button v-else class="btn sm primary" @click="showLogin = true">
            <NavIcon name="lock" :size="14" />
            <span>{{ t('Log in to manage') }}</span>
          </button>
        </div>
      </header>
      <main class="main">
        <p v-if="auth.error" class="notice bad" role="alert">{{ auth.error }}</p>
        <p v-if="auth.capabilities.mode === 'standalone'" class="notice">{{ t('The admin panel runs on its own: tester control, the log and live selectors are unavailable.') }}</p>
        <p v-if="s.error" class="notice bad" role="alert">{{ s.error }}<template v-if="s.ready">. {{ t('Showing a stale snapshot received at {time}.', { time: new Date(s.received).toLocaleString(locale()) }) }}</template></p>
        <p v-if="s.data.source && s.data.source.state !== 'ok'" class="notice">{{ s.data.source.message }}. {{ t('Check the database path (storage.path) in the settings. Empty lists do not prove that there are no nodes.') }}</p>
        <nav v-if="isNodeList" class="tabs" :aria-label="t('Node details')">
          <RouterLink v-for="item in nodeSections" :key="item.path" class="tab" :to="item.path">{{ t(item.name) }}</RouterLink>
        </nav>
        <RouterView :key="$route.path + '|' + lang" />
      </main>
    </div>
    <dialog ref="loginDialog" @cancel="showLogin = false" @close="showLogin = false">
      <form v-if="showLogin && !auth.verified" @submit.prevent="enter">
        <div class="panel-head">
          <h2>{{ t('Administrator access') }}<HelpButton topic="access#login" /></h2>
          <button type="button" class="btn sm ghost" :aria-label="t('Cancel')" @click="showLogin = false"><NavIcon name="close" :size="14" /></button>
        </div>
        <p v-if="auth.capabilities.auth_configured === false" class="notice">{{ t('No token is configured on the server. Set admin.token over SSH and restart the admin panel.') }}</p>
        <p v-if="auth.error" class="notice bad" role="alert">{{ auth.error }}</p>
        <div class="form-grid">
          <label>{{ t('Token') }} <input v-model="token" type="password" autocomplete="off" required autofocus /></label>
        </div>
        <label class="check"><input v-model="remember" type="checkbox" /> {{ t('Remember on this device (localStorage)') }}</label>
        <div class="actions">
          <button type="submit" class="btn primary" :disabled="auth.checking">{{ t('Check and log in') }}</button>
          <button type="button" class="btn" @click="showLogin = false">{{ t('Cancel') }}</button>
        </div>
      </form>
    </dialog>
    <HelpPanel />
  </div>
</template>

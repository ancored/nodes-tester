<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRoute, onBeforeRouteLeave } from 'vue-router'
import { api, auth, can } from '../api.js'
import { getPath, setPath, changedPaths, schemaDefaults, defaultText } from '../ux.js'
import { bytes, dateTime } from '../format.js'
import { t } from '../i18n.js'
import JsonField from '../components/JsonField.vue'
import NodeGroups from '../components/NodeGroups.vue'
import Msg from '../components/Msg.vue'
import VacuumPanel from '../components/VacuumPanel.vue'
import HelpButton from '../components/HelpButton.vue'
import NavIcon from '../components/NavIcon.vue'
import QrDialog from '../components/QrDialog.vue'

const route = useRoute(), subscriptions = computed(() => route.path === '/subscriptions')
const selected = ref('providers'), branch = ref('router'), options = ref({ user_agents: [], happ_headers: {} }), jsonValid = ref({}), customAgents = ref(new WeakSet())
const recipe = computed(() => subscriptions.value && selected.value === 'build')
const clientsPage = computed(() => subscriptions.value && selected.value === 'clients')
const SECTIONS = [['providers', t('Subscription sources')], ['build', t('Build and groups')], ['clients', t('Clients')]]
const document = ref(null), original = ref(null), text = ref(''), advanced = ref(false)
const path = ref(''), revision = ref(''), busy = ref(false), message = ref(''), error = ref('')
const preview = ref(false), showSecrets = ref(false), restart = ref(false), conflict = ref(false)
const expandedSubs = ref(new Set()), copiedClient = ref(-1), qrTarget = ref({ open: false, title: '', url: '' })

const defaults = ref({}), defaultsError = ref('')
const endpoint = '/config'
const BRANCHES = { router: t('Router'), clients: t('Clients') }, SUB_BRANCHES = { router: t('Router'), clients: t('Clients'), both: t('Both branches') }
const candidate = computed(() => {
  if (!advanced.value) return Object.values(jsonValid.value).every(Boolean) ? document.value : null
  try { return JSON.parse(text.value) } catch { return null }
})
const changed = computed(() => changedPaths(original.value, candidate.value))
const dirty = computed(() => document.value !== null && (advanced.value ? text.value !== JSON.stringify(original.value, null, 2) : changed.value.length > 0 || !candidate.value))
watch(dirty, v => { auth.dirty = v })
function discardOK() { return !dirty.value || window.confirm(t('There are unsaved changes. Discard them?')) }
onBeforeRouteLeave(() => discardOK())
function beforeUnload(e) { if (dirty.value) { e.preventDefault(); e.returnValue = '' } }
onMounted(() => { window.addEventListener('beforeunload', beforeUnload); if (can('edit_config')) load() })
onUnmounted(() => { window.removeEventListener('beforeunload', beforeUnload); auth.dirty = false })
watch(() => auth.verified, verified => {
  if (verified) load()
  else { document.value = null; original.value = null; text.value = ''; preview.value = false; showSecrets.value = false }
})

async function loadDefaults() {
  try { defaults.value = schemaDefaults(await api.get('/config/schema')); defaultsError.value = '' }
  catch (e) { defaults.value = {}; defaultsError.value = e.message }
}
async function load() {
  if (!can('edit_config') || !discardOK()) return
  const epoch = auth.epoch; busy.value = true; error.value = ''; message.value = ''
  try {
    const data = await api.get(endpoint)
    if (epoch !== auth.epoch) return
    document.value = data.data; original.value = JSON.parse(JSON.stringify(data.data))
    text.value = JSON.stringify(data.data, null, 2); path.value = data.path; revision.value = data.revision
    restart.value = !!data.restart_required; preview.value = false; conflict.value = false
    jsonValid.value = {}; expandedSubs.value = new Set()
    await loadDefaults()
    if (subscriptions.value) { const opts = await api.get('/config/subscription-options'); if (epoch === auth.epoch) options.value = opts }
  } catch (e) { error.value = e.message }
  finally { busy.value = false }
}

function selectDocument(kind, set = branch.value) { selected.value = kind; branch.value = set }
function switchEditor() {
  if (!advanced.value && !candidate.value) { error.value = t('Fix the JSON in the form fields before switching the editor'); return }
  if (advanced.value) {
    try {
      const parsed = JSON.parse(text.value)
      if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') throw new Error(t('A JSON object is required'))
      document.value = parsed; advanced.value = false; error.value = ''
    } catch (e) { error.value = e.message }
  } else {
    text.value = JSON.stringify(document.value, null, 2); advanced.value = true; showSecrets.value = false
  }
  preview.value = false
}
function value(field) { return getPath(document.value, field) }
function placeholder(field) { return defaultText(defaults.value[field]) }
function checked(field) { return value(field) ?? defaults.value[field] ?? false }
function update(field, event, type = 'text') {
  let v = type === 'checkbox' ? event.target.checked : type === 'number' ? (event.target.value === '' ? undefined : Number(event.target.value)) : event.target.value
  if (type === 'list') { v = v.split(',').map(x => x.trim()).filter(Boolean); if (!v.length) v = undefined }
  if (['text', 'duration', 'password'].includes(type)) v = v.trim() || undefined
  setPath(document.value, field, v); preview.value = false
}

async function waitRestart(epoch, suffix) {
  const pause = ms => new Promise(r => setTimeout(r, ms))
  for (let i = 0; i < 30; i++) {
    await pause(2000)
    try { if ((await api.get(endpoint)).restart_required) continue } catch { continue }
    if (epoch === auth.epoch) { message.value = t('The tester restarted; the new settings are in effect.') + suffix; restart.value = false }
    return
  }
  if (epoch === auth.epoch) error.value = t('The tester did not restart within a minute: the file is saved, but the new settings are not in effect yet. Log: logread -e nodes-tester')
}

async function save() {
  if (!can('edit_config') || !candidate.value) { error.value = t('Check the JSON: a valid object is required'); return }
  busy.value = true; error.value = ''; const epoch = auth.epoch
  const data = JSON.parse(JSON.stringify(candidate.value))
  try {
    const secs = [...new Set(changed.value.map(p => p.split('.')[0]))]
    const result = advanced.value ? await api.put(endpoint, data, { 'If-Match': revision.value })
      : await api.post('/config/sections', {
        base: Object.fromEntries(secs.map(k => [k, original.value[k] ?? null])),
        set: Object.fromEntries(secs.map(k => [k, data[k] ?? null])),
      })
    if (epoch !== auth.epoch) return
    const saved = advanced.value ? { data, revision: result.revision } : await api.get(endpoint)
    if (epoch !== auth.epoch) return
    document.value = saved.data; original.value = JSON.parse(JSON.stringify(saved.data)); text.value = JSON.stringify(saved.data, null, 2)
    revision.value = saved.revision; restart.value = !!result.restart_required; preview.value = false
    const sb = subscriptions.value ? ' ' + t('Fetching subscriptions, building and applying to sing-box were not started.') : ''
    message.value = result.restarting ? t('config.json saved. The tester is restarting…') + sb : t('config.json saved; {note}.', { note: result.restart_note || t('restart the tester') }) + sb
    if (result.restarting) waitRestart(epoch, sb)
  } catch (e) { error.value = e.message; if (e.status === 409) conflict.value = true }
  finally { busy.value = false }
}

const groups = [
  {
    title: t('Connection to sing-box'), help: 'settings#connection',
    fields: [
      ['api.url', t('sing-box API address'), 'text'],
      ['api.secret', t('sing-box API secret'), 'password'],
      ['api.timeout', t('API timeout'), 'duration'],
      ['tester.socks', t('Tester SOCKS (socks5h://host:port)'), 'text'],
      ['tester.selector', t('Test selector'), 'text'],
    ],
  },
  {
    title: t('Tester passes'), help: 'settings#tester',
    fields: [
      ['tester.host_gap', t('Gap between requests to one host'), 'duration'],
      ['tester.request_timeout', t('Check timeout'), 'duration'],
      ['selection.reserve', t('Reserve candidates per group'), 'number'],
    ],
  },
  {
    title: t('Switching and monitoring'), help: 'settings#switching',
    fields: [
      ['selection.rotation.interval', t('Rotation interval'), 'duration'],
      ['selection.rotation.min_dwell', t('Minimum time on a node'), 'duration'],
      ['monitor.interval', t('Active node monitor tick'), 'duration'],
      ['selection.quarantine.duration', t('Quarantine duration'), 'duration'],
      ['selection.quarantine.after_skips', t('Quarantine after skipped connection periods'), 'number'],
      ['selection.rotation.enabled', t('Rotation'), 'checkbox'],
    ],
  },
  {
    title: t('Admin panel and storage'), help: 'settings#admin-storage',
    fields: [
      ['admin.listen', t('Listen address'), 'text'],
      ['admin.port', t('Admin panel port'), 'number'],
      ['admin.token', t('Administrator token'), 'password'],
      ['storage.path', t('SQLite file (relative to the data directory)'), 'text'],
      ['storage.retention', t('Keep history for'), 'duration'],
      ['storage.vacuum.every', t('Database VACUUM every (0s: manually only)'), 'duration'],
      ['storage.vacuum.at', t('VACUUM time, HH:MM'), 'text'],
      ['admin.enabled', t('Embedded admin panel'), 'checkbox'],
      ['admin.public_read', t('Viewing without a token'), 'checkbox'],
      ['storage.traffic.enabled', t('Collect user traffic'), 'checkbox'],
    ],
  },
  {
    id: 'notify', title: t('Notifications'), help: 'settings#notifications',
    fields: [
      ['notify.name', t('Router signature in the message'), 'text'],
      ['notify.telegram.token', t('Telegram bot token'), 'password'],
      ['notify.telegram.chat_id', t('Recipient Telegram chat_id'), 'text'],
      ['notify.webhook.url', t('Webhook URL (POST JSON)'), 'text'],
      ['notify.proxy', t('Proxy for sending (empty: direct)'), 'text'],
      ['notify.expiry_warning', t('Warn about the subscription end in advance by'), 'duration'],
      ['notify.enabled', t('Send notifications'), 'checkbox'],
    ],
  },
  {
    title: t('Exit IP type'), help: 'settings#ip-type',
    fields: [
      ['checks.ip_type.ttl', t('Refresh the data every'), 'duration'],
      ['checks.ip_type.via_tester', t('Request through the tester'), 'checkbox'],
    ],
  },
]
const textFields = g => g.fields.filter(([, , type]) => type !== 'checkbox')
const checkFields = g => g.fields.filter(([, , type]) => type === 'checkbox')

const NOTIFY_EVENTS = { switch: t('Node switch'), failsafe: t('Fallback group'), rollback: t('sing-box config rollback'), pipeline: t('Pipeline error'), subscription: t('Subscription failure'), expiry: t('Subscription and traffic end'), singbox: t('sing-box stop and failure'), outage: t('General outage') }
const SWITCH_REASONS = { emergency: t('emergency'), 'emergency-stuck': t('emergency without replacement'), rotation: t('rotation'), quality: t('quality'), manual: t('manually'), init: t('first choice') }
const defaultList = field => defaults.value[field] || []
function toggleList(field, item, on) {
  const cur = [...(value(field) ?? defaultList(field))]
  const next = on ? [...new Set([...cur, item])] : cur.filter(x => x !== item)
  setPath(document.value, field, next); preview.value = false
}
const notifyBusy = ref(false), notifyResult = ref('')
async function notifyTest() {
  notifyBusy.value = true; notifyResult.value = ''
  try {
    const r = await api.post('/notify/test', {})
    notifyResult.value = r.ok ? t('Sent. Check Telegram/webhook.') : t('Not sent: {error}', { error: r.error || t('error') })
  } catch (e) { notifyResult.value = e.message }
  finally { notifyBusy.value = false }
}

function subState(sub) { return (options.value.sources || {})[sub.tag] || null }
function subMeta(sub) { return subState(sub)?.meta || {} }
function daysLeft(m) { return m.expire ? Math.ceil((m.expire * 1000 - Date.now()) / 86400000) : null }
function trafficLine(m) {
  if (m.download == null && m.total == null) return ''
  const used = (m.upload || 0) + (m.download || 0)
  return m.total ? t('{used} of {total}', { used: bytes(used), total: bytes(m.total) }) : t('{used}, no limit', { used: bytes(used) })
}
function trafficPct(m) {
  if (!m.total) return 0
  const used = (m.upload || 0) + (m.download || 0)
  return Math.min(100, Math.round((used / m.total) * 100))
}
function lastOk(st) { return st?.last_ok_at ? dateTime(Date.parse(st.last_ok_at) / 1000) : t('none') }
function isSubExpanded(sub, idx) { return expandedSubs.value.has(idx) || !sub.tag }
function toggleSubExpand(idx) {
  const next = new Set(expandedSubs.value)
  if (next.has(idx)) next.delete(idx)
  else next.add(idx)
  expandedSubs.value = next
}

function setHappKeys(v) {
  v = v.trim()
  setPath(document.value, 'pipeline.fetch.happ_keys_url', v && v !== options.value.happ_keys?.default_url ? v : undefined)
  preview.value = false
}
function sourceKind(sub) { return ['folder', 'inline', 'amnezia'].includes(sub.type) ? sub.type : sub.file != null ? 'file' : String(sub.url || '').trim().startsWith('happ://crypt') ? 'happ' : 'url' }
function changeKind(sub, kind) {
  delete sub.url; delete sub.file; delete sub.type; delete sub.path; delete sub.outbounds
  for (const key of ['gateway_key', 'gateways', 'relay', 'proxy', 'slots', 'min_rating', 'exclude_countries']) delete sub[key]
  if (kind === 'amnezia') { sub.type = 'amnezia'; sub.url = ''; sub.path = ''; sub.gateway_key = '' }
  else if (kind === 'folder') { sub.type = 'folder'; sub.path = ''; if (!sub.format) sub.format = 'awg' }
  else if (kind === 'inline') { sub.type = 'inline'; sub.outbounds = [] }
  else if (kind === 'happ') sub.url = 'happ://crypt/'
  else sub[kind] = ''
  preview.value = false
}
function setBranch(sub, v) { if (v === 'router') delete sub.branch; else sub.branch = v; preview.value = false }
function setNumber(sub, key, v) { if (v === '') delete sub[key]; else sub[key] = Number(v); preview.value = false }
function setText(sub, key, v) { v = v.trim(); if (v) sub[key] = v; else delete sub[key]; preview.value = false }
function setList(sub, key, v) { const list = v.split(',').map(x => x.trim()).filter(Boolean); if (list.length) sub[key] = list; else delete sub[key]; preview.value = false }
function addSub() {
  const list = (document.value.subscriptions ||= [])
  list.push({ tag: '', url: '' })
  const next = new Set(expandedSubs.value)
  next.add(list.length - 1)
  expandedSubs.value = next
}

function clientState(c) { return (options.value.clients || []).find(s => s.name === c.name) || null }
function newToken(c) {
  if (c.token && !window.confirm(t('Issue a new token? The old link stops working after the next client build.'))) return
  const arr = crypto.getRandomValues(new Uint8Array(24))
  c.token = btoa(String.fromCharCode(...arr)).replace(/\+/g, '-').replace(/\//g, '_'); preview.value = false
}
function addClient() { const c = { name: '', token: '' }; newToken(c); (document.value.clients ||= []).push(c); preview.value = false }
function removeClient(i) {
  if (window.confirm(t('Delete client {name}? Its link stops working after the next client build.', { name: document.value.clients[i].name || i + 1 }))) {
    document.value.clients.splice(i, 1); preview.value = false
  }
}
function setClientEnabled(c, on) { if (on) delete c.enabled; else c.enabled = false; preview.value = false }
function fullClientLink(c) { const base = value('pipeline.clients.url'); return base && c.token ? base + c.token : '' }
function clientLink(c) { const base = value('pipeline.clients.url'); return base && c.token ? base + (showSecrets.value ? c.token : '••••••••') : '' }
async function copyClientUrl(c, index) {
  const url = fullClientLink(c)
  if (!url) return
  try {
    if (globalThis.navigator?.clipboard?.writeText) {
      await globalThis.navigator.clipboard.writeText(url)
    } else if (globalThis.document) {
      const ta = globalThis.document.createElement('textarea')
      ta.value = url; ta.style.position = 'fixed'; ta.style.opacity = '0'
      globalThis.document.body.appendChild(ta); ta.select(); globalThis.document.execCommand('copy'); ta.remove()
    }
    copiedClient.value = index
    setTimeout(() => { if (copiedClient.value === index) copiedClient.value = -1 }, 1800)
  } catch {}
}
function openQr(c) {
  const url = fullClientLink(c)
  if (url) qrTarget.value = { open: true, title: c.name || t('Client link'), url }
}

function clientSource(c) {
  const st = clientState(c)
  if (!st) return t('not saved yet')
  if (st.source === 'base') return t('built from {file} with the client nodes and presets', { file: `base_${c.name}.json` })
  if (st.source === 'file') return t('published as is from {file}', { file: `publish/${c.name}.json` })
  return t('neither {base} nor {file}: the config is not built', { base: `base_${c.name}.json`, file: `publish/${c.name}.json` })
}
function clientPublished(c) {
  const st = clientState(c)
  if (c.enabled === false) return t('disabled: the link does not work')
  if (!st) return ''
  return st.published ? t('published {time}', { time: dateTime(st.published) }) : t('not published by this token yet')
}
const NAME_RE = /^[A-Za-z0-9_-]+$/, TOKEN_RE = /^[A-Za-z0-9_-]{16,}$/
function userAgent(sub) { return sub.user_agent ?? '' }
function uaChoice(sub) { const v = userAgent(sub); return customAgents.value.has(sub) ? '__custom' : options.value.user_agents.some(o => o.value === v) ? v : '__custom' }
function setUA(sub, v, selection = false) {
  if (v === '__custom' && selection) { customAgents.value.add(sub); return }
  if (selection) customAgents.value.delete(sub)
  sub.user_agent = v; preview.value = false
}
function happFields(sub) { return [...new Set([...Object.keys(options.value.happ_headers), ...Object.keys(sub.happ_headers || {})])] }
function setHeader(sub, key, v) { (sub.happ_headers ||= {})[key] = v; preview.value = false }
function removeHeader(sub, key) { if (sub.happ_headers) delete sub.happ_headers[key]; preview.value = false }
function addHeader(sub) { const key = window.prompt(t('Name of the additional HTTP header')); if (key?.trim()) setHeader(sub, key.trim(), '') }

const URLTEST_FIELDS = [
  ['urltest.url', t('Check URL'), 'text'],
  ['urltest.interval', t('Interval'), 'duration'],
  ['urltest.tolerance', t('Latency tolerance, ms'), 'number'],
  ['urltest.idle_timeout', t('Idle timeout'), 'duration'],
  ['urltest.interrupt_exist_connections', t('Interrupt existing connections'), 'checkbox'],
]
const recipeGroups = computed(() => [
  {
    title: t('Schedule and filters'), help: 'subscriptions#schedule-filters',
    fields: [
      ['at', t('Start time, HH:MM (comma-separated)'), 'list'],
      ['exclude_types', t('Exclude outbound types (comma-separated)'), 'list'],
      ['exclude_protocols', t('Exclude protocols / transports (comma-separated)'), 'list'],
      ['domain_resolver', t('Node DNS resolver tag'), 'text'],
      ['enabled', t('Branch enabled (scheduled build)'), 'checkbox'],
    ],
  },
  ...(branch.value === 'clients' ? [
    { title: t('global-auto-out group (selector)'), help: 'subscriptions#client-groups', fields: [['selector.interrupt_exist_connections', t('Interrupt existing connections when the group changes'), 'checkbox']] },
    { title: t('Client groups (urltest)'), help: 'subscriptions#client-groups', fields: URLTEST_FIELDS },
  ] : [
    { title: t('Selector groups'), help: 'subscriptions#selector', fields: [['selector.interrupt_exist_connections', t('Interrupt existing connections when the node changes'), 'checkbox']] },
    { title: t('failsafe-out group (urltest)'), help: 'subscriptions#failsafe', fields: URLTEST_FIELDS },
  ]),
])
const recipePath = field => `pipeline.${branch.value}.${field}`
function recipeValue(field) { return value(recipePath(field)) }
function recipeUpdate(field, event, type) { update(recipePath(field), event, type) }
function recipePlaceholder(field) { return placeholder(recipePath(field)) || (/^(selector|urltest)\./.test(field) ? t('sing-box default') : '') }
function removeSub(index) {
  if (window.confirm(t('Remove this subscription from the file? The running sing-box changes after the pipeline runs.'))) document.value.subscriptions.splice(index, 1)
}
const SUB_HELP = { happ: 'subscriptions#happ-keys', amnezia: 'subscriptions#amnezia' }
const SOURCE_KINDS = [
  ['url', t('URL / link')],
  ['happ', t('Happ · encrypted link (crypt–crypt5)')],
  ['file', t('File')],
  ['folder', t('AWG folder')],
  ['amnezia', t('Amnezia Premium · vpn:// link')],
  ['inline', t('Own nodes (sing-box outbounds)')],
]
const FETCH_FIELDS = [
  ['pipeline.fetch.timeout', t('Download timeout'), 'duration'],
  ['pipeline.fetch.min_ratio', t('Minimum share of remaining nodes (0–1)'), 'number', { min: 0, max: 1, step: 0.05 }],
  ['pipeline.fetch.retries', t('HTTP retries'), 'number', { min: 0 }],
  ['pipeline.fetch.keep_stale', t('Keep previous nodes on failure'), 'duration'],
  ['pipeline.fetch.every', t('Poll subscriptions every (0s: only when building)'), 'duration'],
  ['pipeline.fetch.proxy', t('Download proxy (empty: direct)'), 'text'],
]
</script>
<template>
  <p v-if="!can('edit_config')" class="notice">{{ t('The editor requires a verified administrator token. Log in with the button in the header.') }}</p>
  <template v-else>
    <nav v-if="subscriptions" class="tabs" :aria-label="t('Subscription and build sections')">
      <button v-for="[kind, label] in SECTIONS" :key="kind" type="button" class="tab" :class="{ on: selected === kind }" :disabled="busy" @click="selectDocument(kind)">{{ label }}</button>
    </nav>
    <nav v-if="recipe && (options.branches || []).length > 1" class="chips" :aria-label="t('Pipeline branch')">
      <button v-for="set in options.branches" :key="set" type="button" class="chip" :class="{ on: branch === set }" :disabled="busy" @click="selectDocument(selected, set)">{{ BRANCHES[set] || set }}</button>
    </nav>

    <div class="toolbar" style="margin-top: 0">
      <button type="button" class="btn sm" :disabled="busy" @click="load">{{ t('Reload file') }}</button>
      <button type="button" class="btn sm" :disabled="busy || !document" @click="switchEditor">{{ advanced ? t('To the form') : t('Advanced JSON') }}</button>
      <label v-if="!advanced" class="check" style="margin-left: 4px"><input v-model="showSecrets" type="checkbox" class="toggle" /> {{ t('Show secrets and subscription URLs') }}</label>
      <span class="mut field-note" style="margin-left: auto">{{ t('File: {path}', { path: path || t('Loading…') }) }}</span>
    </div>

    <p v-if="restart" class="notice warn">{{ t('The settings file differs from the one loaded when the admin panel started. A tester restart is required; applying to the current process is not confirmed.') }}</p>
    <p v-if="defaultsError" class="notice">{{ t('Defaults are not shown: the config schema is unavailable ({error}).', { error: defaultsError }) }}</p>
    <p v-if="message" class="notice" role="status">{{ message }}</p>
    <p v-if="error" class="notice bad" role="alert">{{ error }}</p>

    <section v-if="preview" class="panel" style="border-color: var(--accent)">
      <div class="panel-head">
        <h2>{{ t('Changed fields') }} ({{ changed.length }})</h2>
        <HelpButton topic="subscriptions#saving" />
      </div>
      <p class="break mono" style="font-size: 12px">{{ changed.join(', ') }}</p>
      <div class="actions" style="margin-bottom: 0">
        <button type="button" class="btn primary" :disabled="busy || !dirty || conflict" @click="save">{{ t('Confirm and save the file') }}</button>
        <button type="button" class="btn sm" @click="preview = false">{{ t('Cancel') }}</button>
      </div>
      <p v-if="conflict" class="mut" style="margin-top: 8px">{{ t('Saving is blocked: reload the file. Unsaved edits will have to be made again.') }}</p>
    </section>

    <template v-if="document">
      <fieldset :disabled="busy" class="config-fields">
        <template v-if="advanced">
          <p class="notice warn">{{ t('The JSON contains secrets and full subscription URLs. Do not publish it or send screenshots.') }}</p>
          <textarea v-model="text" class="cfg-editor" :aria-label="t('Advanced configuration JSON')" spellcheck="false" />
        </template>
        <template v-else>
          <template v-if="recipe">
            <section v-for="group in recipeGroups" :key="group.title" class="panel">
              <div class="panel-head">
                <h2>{{ group.title }}</h2>
                <HelpButton :topic="group.help" />
              </div>
              <div v-if="textFields(group).length" class="form-grid">
                <label v-for="[field, label, type] in textFields(group)" :key="field">
                  {{ label }}
                  <input :type="type === 'number' ? 'number' : 'text'" :value="type === 'list' ? (recipeValue(field) || []).join(', ') : recipeValue(field)" :placeholder="recipePlaceholder(field)" @input="recipeUpdate(field, $event, type)" />
                </label>
              </div>
              <div v-if="checkFields(group).length" class="check-strip">
                <label v-for="[field, label, type] in checkFields(group)" :key="field" class="check">
                  <input type="checkbox" class="toggle" :checked="checked(recipePath(field))" @change="recipeUpdate(field, $event, type)" />
                  {{ label }}
                </label>
              </div>
            </section>
            <NodeGroups v-if="branch === 'router'" :doc="document" :checks="options.checks || []" :ip-kinds="options.ip_kinds || []" :builtin="options.builtin_regions || {}" :reserve-default="value('selection.reserve') ?? defaults['selection.reserve']" @changed="preview = false" @valid="jsonValid.regions = $event" />
            <NodeGroups v-else branch="clients" :doc="document" :checks="options.client_checks || []" :ip-kinds="options.ip_kinds || []" :client-live="options.client_groups" @changed="preview = false" />
          </template>

          <template v-else-if="clientsPage">
            <section class="panel">
              <div class="panel-head">
                <h2>{{ t('Publishing') }}</h2>
                <HelpButton topic="subscriptions#clients" />
              </div>
              <div class="form-grid">
                <label>{{ t('Distribution address with / at the end (link = address + token)') }}<input :value="value('pipeline.clients.url')" placeholder="https://router.example:8443/" @input="update('pipeline.clients.url', $event)" /></label>
                <label>{{ t('Publishing folder') }}<input :value="value('pipeline.clients.output')" :placeholder="placeholder('pipeline.clients.output')" @input="update('pipeline.clients.output', $event)" /></label>
              </div>
              <p class="field-note" style="margin: 0">{{ t('The web server serves the by-token/ subfolder of the publishing folder: the file name is the token. The configs and links change after the client build (“Pipeline” or “Rules” → “Clients”).') }}</p>
            </section>
            <section v-for="(c, index) in document.clients || []" :key="index" class="panel">
              <div class="panel-head">
                <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap">
                  <h2 style="margin: 0">{{ c.name || t('New client') }}</h2>
                  <span v-if="c.enabled === false" class="pill pill-mut">{{ t('disabled') }}</span>
                  <span v-else class="pill pill-good">{{ t('Build and publish the config') }}</span>
                </div>
                <label class="check">
                  <input type="checkbox" class="toggle" :checked="c.enabled !== false" @change="setClientEnabled(c, $event.target.checked)" />
                </label>
              </div>
              <div class="form-grid">
                <label>
                  {{ t('Name: base_<name>.json or publish/<name>.json') }}
                  <input :value="c.name" @input="c.name = $event.target.value.trim(); preview = false" />
                  <small v-if="c.name && !NAME_RE.test(c.name)" class="bad">{{ t('Latin letters, digits, _ and -') }}</small>
                </label>
                <label>
                  {{ t('Link token') }}
                  <input :value="c.token" :type="showSecrets ? 'text' : 'password'" autocomplete="off" @input="c.token = $event.target.value.trim(); preview = false" />
                  <small v-if="!TOKEN_RE.test(c.token || '')" class="bad">{{ t('At least 16 Latin letters, digits, _ and -') }}</small>
                </label>
              </div>
              <p class="field-note" style="margin: 0 0 8px">{{ [clientSource(c), clientPublished(c)].filter(Boolean).join(' · ') }}</p>
              <div v-if="clientLink(c) && c.enabled !== false" class="client-link-row">
                <label style="flex: 1; min-width: 220px">{{ t('Client link') }}<input readonly :value="clientLink(c)" @focus="$event.target.select()" /></label>
                <button type="button" class="btn sm" @click="copyClientUrl(c, index)">
                  <NavIcon :name="copiedClient === index ? 'check' : 'copy'" :size="13" />
                  <span>{{ copiedClient === index ? t('Copied') : t('Copy link') }}</span>
                </button>
                <button type="button" class="btn sm" @click="openQr(c)">
                  <NavIcon name="qr" :size="13" />
                  <span>QR</span>
                </button>
              </div>
              <div class="toolbar" style="margin-bottom: 0">
                <button type="button" class="btn sm" @click="newToken(c)">{{ t('New token') }}</button>
                <button type="button" class="btn sm danger" @click="removeClient(index)">{{ t('Delete client') }}</button>
              </div>
            </section>
            <p v-if="!(document.clients || []).length" class="notice">{{ t('No clients: the client build has nothing to publish.') }}</p>
            <button type="button" class="btn" @click="addClient">{{ t('Add client') }}</button>
          </template>

          <template v-else-if="subscriptions">
            <section v-for="(sub, index) in document.subscriptions || []" :key="index" class="panel sub-card">
              <div class="sub-head">
                <button type="button" class="btn sm ghost sub-toggle" :aria-expanded="isSubExpanded(sub, index)" @click="toggleSubExpand(index)">
                  <span class="sub-chevron" :class="{ open: isSubExpanded(sub, index) }"><NavIcon name="chevron" :size="14" /></span>
                  <b>{{ sub.tag || t('Subscription {n}', { n: index + 1 }) + ' · ' + t('new') }}</b>
                </button>
                <span v-if="(sub.branch || 'router') !== 'router'" class="pill pill-accent">{{ SUB_BRANCHES[sub.branch] || sub.branch }}</span>
                <span v-if="sub.enabled === false" class="pill pill-mut">{{ t('disabled') }}</span>
                <template v-if="subState(sub)">
                  <span class="pill" :class="subState(sub).ok ? 'pill-good' : subState(sub).stale ? 'pill-warn' : 'pill-bad'">
                    <span class="status-dot"></span>
                    {{ subState(sub).ok ? t('Fetched') : (subState(sub).stale ? t('Failure: previous nodes are in use') : t('Failure: no nodes')) }} · {{ t('nodes {n}', { n: subState(sub).count }) }}
                  </span>
                </template>
                <span v-if="daysLeft(subMeta(sub)) !== null" class="pill" :class="daysLeft(subMeta(sub)) <= 3 ? 'pill-bad' : 'pill-mut'">
                  {{ t('{n} days left', { n: daysLeft(subMeta(sub)) }) }}
                </span>
                <span class="spacer"></span>
                <div v-if="trafficLine(subMeta(sub)) && subMeta(sub).total" class="sub-quota" :title="trafficLine(subMeta(sub))">
                  <span class="cell-note" style="margin: 0">{{ trafficLine(subMeta(sub)) }}</span>
                  <div class="progress-track"><div class="progress-fill" :class="trafficPct(subMeta(sub)) > 85 ? 'bad' : ''" :style="{ width: trafficPct(subMeta(sub)) + '%' }"></div></div>
                </div>
                <RouterLink v-if="sub.tag" :to="'/providers/' + encodeURIComponent(sub.tag)" class="btn sm">{{ t('Provider card') }}</RouterLink>
                <input type="checkbox" class="toggle" :checked="sub.enabled !== false" :aria-label="t('Use the subscription')" @change="sub.enabled = $event.target.checked" />
                <HelpButton :topic="SUB_HELP[sourceKind(sub)] || 'subscriptions#sources'" />
              </div>

              <div v-if="isSubExpanded(sub, index)" class="sub-body">
                <div class="form-grid">
                  <label>{{ t('Provider name (unique tag)') }}<input v-model="sub.tag" /></label>
                  <label>{{ t('Branch') }} <select :value="sub.branch || 'router'" @change="setBranch(sub, $event.target.value)"><option v-for="(name, b) in SUB_BRANCHES" :key="b" :value="b">{{ name }}</option></select></label>
                  <label>{{ t('Source') }} <select :value="sourceKind(sub)" @change="changeKind(sub, $event.target.value)"><option v-for="[kind, label] in SOURCE_KINDS" :key="kind" :value="kind">{{ label }}</option></select></label>
                  <label>{{ t('Exclude nodes by a name substring (comma-separated)') }}<input :value="(sub.exclude_names || []).join(', ')" @change="setList(sub, 'exclude_names', $event.target.value)" /></label>
                  <label v-if="['url', 'happ'].includes(sourceKind(sub))">{{ sourceKind(sub) === 'happ' ? t('happ://crypt… link') : t('Subscription URL / share link') }} <input v-model="sub.url" :type="showSecrets ? 'text' : 'password'" autocomplete="off" /></label>
                  <template v-else-if="sourceKind(sub) === 'amnezia'">
                    <label>{{ t('vpn:// link') }} <input v-model="sub.url" :type="showSecrets ? 'text' : 'password'" autocomplete="off" /></label>
                    <label>{{ t('Folder for country files') }} <input v-model="sub.path" placeholder="amnezia" /></label>
                    <label>{{ t('Gateway key file (PEM)') }} <input v-model="sub.gateway_key" placeholder="amnezia-gateway.pem" /></label>
                    <label>{{ t('Gateway addresses (comma-separated)') }} <input :value="(sub.gateways || []).join(', ')" placeholder="http://gw.amnezia.org/" @change="setList(sub, 'gateways', $event.target.value)" /></label>
                    <label>{{ t('Gateway proxy') }} <input :value="sub.proxy ?? ''" :placeholder="document.pipeline?.fetch?.proxy || t('direct')" @change="setText(sub, 'proxy', $event.target.value)" /></label>
                    <label>{{ t('Country files to keep') }} <input type="number" min="1" :value="sub.slots ?? ''" :placeholder="t('all slots')" @change="setNumber(sub, 'slots', $event.target.value)" /></label>
                    <label>{{ t('Replace a country rated below') }} <input type="number" min="0" max="100" :value="sub.min_rating ?? ''" placeholder="40" @change="setNumber(sub, 'min_rating', $event.target.value)" /></label>
                    <label>{{ t('Do not issue countries (comma-separated)') }} <input :value="(sub.exclude_countries || []).join(', ')" placeholder="ru" @change="setList(sub, 'exclude_countries', $event.target.value)" /></label>
                  </template>
                  <label v-else-if="sourceKind(sub) === 'file'">{{ t('File') }} <input v-model="sub.file" /></label>
                  <template v-else-if="sourceKind(sub) === 'folder'">
                    <label>{{ t('Folder') }} <input v-model="sub.path" /></label>
                    <label>{{ t('Format') }} <input v-model="sub.format" /></label>
                    <label>{{ t('File extension') }} <input v-model="sub.ext" placeholder=".conf" /></label>
                  </template>
                  <template v-if="sourceKind(sub) === 'url'">
                    <label>User-Agent<select :value="uaChoice(sub)" @change="setUA(sub, $event.target.value, true)"><option v-for="o in options.user_agents" :key="o.value" :value="o.value">{{ o.label }}</option><option value="__custom">{{ t('Custom User-Agent') }}</option></select></label>
                    <label v-if="uaChoice(sub) === '__custom'">{{ t('Custom User-Agent') }}<input :value="userAgent(sub)" @input="setUA(sub, $event.target.value)" /></label>
                  </template>
                </div>

                <JsonField v-if="sourceKind(sub) === 'inline'" array :label="t('Outbounds')" :note="t('A list of sing-box outbounds. Tags are set by the build: the provider is the subscription tag.')" :model-value="sub.outbounds || []" @update:model-value="sub.outbounds = $event; preview = false" @valid="jsonValid['inline' + index] = $event" />

                <div class="check-strip">
                  <label class="check"><input type="checkbox" class="toggle" :checked="sub.enabled !== false" @change="sub.enabled = $event.target.checked" /> {{ t('Use the subscription') }}</label>
                  <label v-if="sourceKind(sub) === 'url'" class="check"><input type="checkbox" class="toggle" :checked="!!sub.send_device" @change="sub.send_device = $event.target.checked || undefined; preview = false" /> {{ t('Send the HWID and device description (for panels with a device limit)') }}</label>
                  <label v-if="sourceKind(sub) === 'amnezia'" class="check"><input type="checkbox" class="toggle" :checked="sub.relay !== false" @change="sub.relay = $event.target.checked ? undefined : false; preview = false" /> {{ t('Relay configs only') }}</label>
                </div>

                <details v-if="sourceKind(sub) === 'url' && !userAgent(sub)" style="margin: 6px 0"><summary class="mut">{{ t('Default User-Agent') }}</summary><p class="break field-note">{{ options.user_agents[0]?.effective }}</p></details>

                <div v-if="subState(sub)" class="sub-state panel-subtle" style="margin: 8px 0">
                  <p><span :class="subState(sub).ok ? '' : 'bad'">{{ subState(sub).ok ? t('Fetched') : (subState(sub).stale ? t('Failure: previous nodes are in use') : t('Failure: no nodes')) }}</span> · {{ t('nodes {n}', { n: subState(sub).count }) }} · {{ t('last successful fetch: {time}', { time: lastOk(subState(sub)) }) }}<template v-if="subMeta(sub).title"> · {{ subMeta(sub).title }}</template></p>
                  <p v-if="subState(sub).diff">{{ t('Nodes in the active config: {in_config}, by the last poll: {in_poll}', { in_config: subState(sub).diff.in_config, in_poll: subState(sub).diff.in_poll }) }}<template v-if="subState(sub).diff.new || subState(sub).diff.gone"> {{ t('({new} new, {gone} gone: they reach sing-box with the next build)', { new: subState(sub).diff.new, gone: subState(sub).diff.gone }) }}</template></p>
                  <p v-if="!subState(sub).ok && subState(sub).error" class="mut break">{{ subState(sub).error }}</p>
                  <p v-if="trafficLine(subMeta(sub)) || daysLeft(subMeta(sub)) !== null">{{ t('Traffic') }}: {{ trafficLine(subMeta(sub)) || '—' }}<template v-if="daysLeft(subMeta(sub)) !== null"> · {{ t('valid until {date}', { date: dateTime(subMeta(sub).expire).split(',')[0] }) }} <span :class="daysLeft(subMeta(sub)) <= 3 ? 'bad' : ''">({{ t('{n} days left', { n: daysLeft(subMeta(sub)) }) }})</span></template></p>
                  <details v-if="subMeta(sub).announce"><summary>{{ t('Provider message') }}</summary><p class="pre">{{ subMeta(sub).announce }}</p></details>
                </div>

                <details v-if="sourceKind(sub) === 'happ'" style="margin: 8px 0">
                  <summary>{{ t('Happ HTTP headers') }}</summary>
                  <div class="form-grid" style="margin-top: 8px">
                    <label v-for="key in happFields(sub)" :key="key">
                      {{ key }}
                      <input type="text" :value="sub.happ_headers?.[key] ?? options.happ_headers[key]" @input="setHeader(sub, key, $event.target.value)" />
                      <span class="mut">{{ Object.hasOwn(sub.happ_headers || {}, key) ? t('Overridden') : t('Default') }}</span>
                      <button v-if="Object.hasOwn(sub.happ_headers || {}, key)" type="button" class="btn sm" @click="removeHeader(sub, key)">{{ Object.hasOwn(options.happ_headers, key) ? t('Restore default') : t('Delete header') }}</button>
                    </label>
                  </div>
                  <div class="actions">
                    <button type="button" class="btn sm" @click="addHeader(sub)">{{ t('Add header') }}</button>
                    <button type="button" class="btn sm" @click="delete sub.happ_headers">{{ t('Restore the whole default Happ set') }}</button>
                  </div>
                </details>

                <div class="actions" style="margin-bottom: 0">
                  <button type="button" class="btn sm danger" @click="removeSub(index)">{{ t('Delete subscription') }}</button>
                </div>
              </div>
            </section>

            <div class="toolbar">
              <button type="button" class="btn" @click="addSub">{{ t('Add subscription') }}</button>
              <span v-if="options.device?.hwid" class="mut" style="margin-left: auto">
                <Msg :text="t('Router HWID: {hwid}')"><template #hwid><code>{{ options.device.hwid }}</code></template></Msg>
                <HelpButton topic="subscriptions#hwid" />
              </span>
            </div>

            <section v-if="(document.subscriptions || []).some(s => sourceKind(s) === 'happ')" class="panel">
              <div class="panel-head">
                <h2>{{ t('Happ keys') }}</h2>
                <HelpButton topic="subscriptions#happ-keys" />
              </div>
              <div class="form-grid">
                <label>{{ t('Key source') }}<input :value="value('pipeline.fetch.happ_keys_url') ?? options.happ_keys?.default_url" @input="setHappKeys($event.target.value)" /><span class="mut">{{ value('pipeline.fetch.happ_keys_url') ? t('Overridden') : t('Default') }}</span><button v-if="value('pipeline.fetch.happ_keys_url')" type="button" class="btn sm" @click="setHappKeys('')">{{ t('Restore default') }}</button></label>
              </div>
            </section>

            <section class="panel">
              <div class="panel-head">
                <h2>{{ t('Download protection') }}</h2>
                <HelpButton topic="subscriptions#fetch" />
              </div>
              <div class="form-grid">
                <label v-for="[field, label, type, attrs] in FETCH_FIELDS" :key="field">{{ label }}<input :type="type === 'number' ? 'number' : 'text'" v-bind="attrs" :value="value(field)" :placeholder="placeholder(field)" @input="update(field, $event, type)" /></label>
              </div>
            </section>
          </template>

          <template v-if="!subscriptions">
            <section v-for="group in groups" :key="group.title" class="panel">
              <div class="panel-head">
                <h2>{{ group.title }}</h2>
                <HelpButton :topic="group.help" />
              </div>
              <div v-if="textFields(group).length" class="form-grid">
                <label v-for="[field, label, type] in textFields(group)" :key="field">
                  {{ label }}
                  <input :type="type === 'password' && showSecrets ? 'text' : type === 'duration' ? 'text' : type" :value="value(field)" :placeholder="type === 'password' ? null : placeholder(field)" autocomplete="off" @input="update(field, $event, type)" />
                </label>
              </div>
              <div v-if="checkFields(group).length" class="check-strip">
                <label v-for="[field, label, type] in checkFields(group)" :key="field" class="check">
                  <input type="checkbox" class="toggle" :checked="checked(field)" @change="update(field, $event, type)" />
                  {{ label }}
                </label>
              </div>
              <template v-if="group.id === 'notify'">
                <p class="mut" style="margin: 10px 0 4px">{{ t('Events:') }}</p>
                <div class="toolbar" style="margin-top: 4px"><label v-for="(name, ev) in NOTIFY_EVENTS" :key="ev" class="check"><input type="checkbox" :checked="(value('notify.events') ?? defaultList('notify.events')).includes(ev)" @change="toggleList('notify.events', ev, $event.target.checked)" /> {{ name }}</label></div>
                <p class="mut" style="margin: 10px 0 4px">{{ t('Node switches: reasons') }}</p>
                <div class="toolbar" style="margin-top: 4px"><label v-for="(name, r) in SWITCH_REASONS" :key="r" class="check"><input type="checkbox" :checked="(value('notify.switch_reasons') ?? defaultList('notify.switch_reasons')).includes(r)" @change="toggleList('notify.switch_reasons', r, $event.target.checked)" /> {{ name }}</label></div>
                <div v-if="can('notify')" class="actions" style="margin-bottom: 0"><button type="button" class="btn sm" :disabled="notifyBusy" @click="notifyTest">{{ t('Send a test message') }}</button> <span v-if="notifyResult" class="mut">{{ notifyResult }}</span></div>
              </template>
            </section>
            <VacuumPanel v-if="can('vacuum')" />
          </template>
        </template>
      </fieldset>
    </template>

    <div v-if="dirty && !preview" class="sticky-save">
      <div style="display: flex; align-items: center; gap: 8px">
        <span class="pill pill-warn">{{ t('There are unsaved changes') }}</span>
        <span class="mut" style="font-size: 12px">{{ t('{n} changed', { n: changed.length }) }}</span>
      </div>
      <div class="actions" style="margin: 0">
        <button type="button" class="btn sm" :disabled="busy" @click="load">{{ t('Reload file') }}</button>
        <button type="button" class="btn sm primary" :disabled="busy || !candidate" @click="preview = true">{{ t('Review changes') }}</button>
      </div>
    </div>

    <QrDialog :open="qrTarget.open" :title="qrTarget.title" :url="qrTarget.url" @close="qrTarget.open = false" />
  </template>
</template>

<style scoped>
.sub-card { padding: 12px 14px; }
.sub-head { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.sub-head .spacer { flex: 1; }
.sub-toggle { padding: 3px 6px; }
.sub-chevron { display: inline-flex; transition: transform 0.15s; }
.sub-chevron.open { transform: rotate(90deg); }
.sub-quota { min-width: 140px; display: flex; flex-direction: column; gap: 3px; }
.sub-body { margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--line-subtle); }
.sub-state p { margin: .2rem 0; }
.sub-state .pre { white-space: pre-wrap; }
.client-link-row { display: flex; flex-wrap: wrap; align-items: end; gap: 8px; margin: 8px 0; }
.client-link-row input { width: 100%; }
</style>

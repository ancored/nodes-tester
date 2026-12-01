<script setup>
import { computed, ref, watch, onMounted, onUnmounted } from 'vue'
import { useSnapshot } from '../store.js'
import { api, auth } from '../api.js'
import { PHASES, checkNames, crcOf } from '../ux.js'
import { bytes, dateTime, scoreClass } from '../format.js'
import { t } from '../i18n.js'
import HelpButton from '../components/HelpButton.vue'
import ChainCell from '../components/ChainCell.vue'

const s = useSnapshot(), nodes = computed(() => s.data.nodes || []), runner = computed(() => s.data.runner)
// sing-box: остановка/запуск и killswitch (только встроенная админка на OpenWrt).
const box = ref(null), boxBusy = ref(false), boxError = ref('')
const boxAvailable = computed(() => !!auth.capabilities.singbox_control)
async function loadBox() {
  if (!boxAvailable.value) return
  try { box.value = await api.get('/singbox/control'); boxError.value = '' } catch (e) { boxError.value = e.message }
}
// Группы из config.json и их живое состояние (активная нода или запасной выход, кандидаты, резерв).
const groups = ref([]), groupsError = ref('')
async function loadGroups() {
  try { groups.value = (await api.get('/groups')).groups; groupsError.value = '' } catch (e) { groupsError.value = e.message }
}
let boxTimer
onMounted(() => { loadBox(); loadGroups(); boxTimer = setInterval(() => { loadBox(); loadGroups() }, 10000) })
onUnmounted(() => clearInterval(boxTimer))
watch(boxAvailable, v => { if (v) loadBox() })

async function boxAction(kind) {
  const ks = box.value?.killswitch?.active
  const ask = kind === 'stop'
    ? (ks ? t('Stop sing-box? The killswitch is loaded: the devices it protects stay without internet until sing-box is started again. Applying a config by the pipeline will be postponed. The admin panel and SSH stay available.')
      : t('Stop sing-box? The killswitch is not loaded: LAN devices go to the internet directly through the provider, without a proxy, until sing-box is started again. Applying a config by the pipeline will be postponed. The admin panel and SSH stay available.'))
    : t('Start sing-box?')
  if (!window.confirm(ask)) return
  boxBusy.value = true
  try { box.value = await api.post('/singbox/' + kind, {}); boxError.value = '' }
  catch (e) { boxError.value = e.message }
  finally { boxBusy.value = false }
}
async function setKillswitch(on) {
  boxBusy.value = true
  try { box.value = await api.put('/singbox/killswitch', { enabled: on }); boxError.value = '' }
  catch (e) { boxError.value = e.message; await loadBox() }
  finally { boxBusy.value = false }
}

const boxState = computed(() => !box.value ? '—' : box.value.running ? t('running') : box.value.stopped_by_admin ? t('stopped from the admin panel') : t('not running'))
const nodeByCrc = computed(() => new Map(nodes.value.map(n => [String(n.crc || '').toLowerCase(), n])))
const activeNodeObj = tag => {
  const crc = crcOf({ node: tag })
  return crc ? nodeByCrc.value.get(crc.toLowerCase()) || null : null
}
const currentNodeCrc = computed(() => crcOf({ node: runner.value?.progress?.node || '' }))

const okSource = computed(() => s.data.source?.state === 'ok')
const kpis = computed(() => [
  { label: t('In the tester list'), value: nodes.value.filter(n => +n.present === 1).length, to: '/nodes', tone: 'kpi-accent' },
  { label: t('With rating measurements'), value: nodes.value.filter(n => n.score != null && +n.present === 1).length, to: '/rating', tone: '' },
  { label: t('Group candidates'), value: nodes.value.filter(n => n.can_activate).length, to: '/nodes', tone: 'kpi-good' },
  { label: t('With restrictions'), value: nodes.value.filter(n => n.banned || n.gstate).length, to: '/lifecycle', tone: 'kpi-warn' },
])
const directions = computed(() => [['down', t('Incoming')], ['up', t('Outgoing')], ['total', t('Total')]])
const userTotal = computed(() => s.data.traffic_user_totals?.total || 0)
const testerTotal = computed(() => s.data.traffic_tester_totals?.total || 0)
const testerShare = computed(() => {
  const sum = userTotal.value + testerTotal.value
  return sum > 0 ? Math.round((testerTotal.value / sum) * 100) : 0
})

function groupTone(g) {
  if (!g.live) return ''
  if (g.active) return 'group-ok'
  if (g.fallback === 'failsafe-out') return 'group-warn'
  return 'group-bad'
}
</script>
<template>
  <div :class="boxAvailable ? 'grid2' : ''">
    <section v-if="boxAvailable" class="panel">
      <div class="panel-head">
        <h2>sing-box</h2>
        <div class="head-right">
          <span class="pill" :class="!box ? 'pill-mut' : box.running ? 'pill-good' : 'pill-bad'">
            <span class="status-dot" :class="{ pulse: box?.running }"></span>
            {{ boxState }}
          </span>
          <HelpButton topic="overview#singbox" />
        </div>
      </div>
      <dl class="facts">
        <dt>Killswitch</dt>
        <dd>
          <span v-if="!box?.killswitch?.installed" class="pill pill-warn">{{ t('the service is not installed: without sing-box LAN traffic goes directly') }}</span>
          <span v-else-if="box.killswitch.active" class="pill pill-good">{{ t('rules loaded · packets blocked: {n}', { n: box.killswitch.blocked ?? '—' }) }}</span>
          <span v-else class="pill pill-bad">{{ t('rules not loaded') }}</span>
          <span v-if="box?.killswitch?.installed && !box.killswitch.active" class="cell-note">{{ t('without sing-box LAN traffic goes directly') }}</span>
          <span v-if="box?.killswitch?.installed && box.killswitch.active && !box.killswitch.enabled" class="pill pill-warn" style="margin-left: 6px">{{ t('autostart disabled') }}</span>
        </dd>
      </dl>
      <div v-if="auth.verified" class="actions" style="margin-top: 12px">
        <button v-if="box?.running" class="btn sm danger" :disabled="boxBusy" @click="boxAction('stop')">{{ t('Stop sing-box') }}</button>
        <button v-else class="btn sm primary" :disabled="boxBusy" @click="boxAction('start')">{{ t('Start sing-box') }}</button>
        <label v-if="box?.killswitch?.installed" class="check">
          <input type="checkbox" class="toggle" :checked="box.killswitch.active" :disabled="boxBusy" @change="setKillswitch($event.target.checked)" />
          <span>{{ t('Killswitch (router service): do not let LAN bypass sing-box') }}</span>
        </label>
      </div>
      <p v-else class="mut field-note" style="margin-top: 10px">{{ t('Log in with the token to control sing-box.') }}</p>
      <p v-if="boxError || box?.error" class="notice bad" style="margin-top: 10px">{{ boxError || box.error }}</p>
    </section>

    <section class="panel">
      <div class="panel-head">
        <h2>{{ t('System state') }}</h2>
        <div class="head-right">
          <span class="pill" :class="runner ? (runner.running ? 'pill-accent' : 'pill-bad') : 'pill-mut'">
            <span class="status-dot" :class="{ pulse: runner?.running }"></span>
            {{ runner ? (runner.running ? PHASES[runner.progress?.phase] || t('Process running') : t('Stopped')) : t('Live state is unavailable in the standalone admin panel') }}
          </span>
          <HelpButton topic="overview#system-state" />
        </div>
      </div>
      <dl class="facts">
        <template v-if="runner?.running && runner.progress?.node">
          <dt>{{ t('Current node') }}</dt>
          <dd class="break">
            <RouterLink v-if="currentNodeCrc" :to="'/nodes/' + currentNodeCrc">{{ runner.progress.node }}</RouterLink>
            <template v-else>{{ runner.progress.node }}</template>
          </dd>
        </template>
        <dt>{{ t('Last measurement in the database') }}</dt>
        <dd>{{ dateTime(s.data.source?.last_measurement) }}</dd>
        <dt>{{ t('Settings and control') }}</dt>
        <dd>
          <span class="pill" :class="auth.verified ? 'pill-good' : 'pill-mut'">
            {{ auth.verified ? t('Token verified') : t('Viewing is available; log in for actions') }}
          </span>
        </dd>
      </dl>
      <p v-if="s.error || !okSource" class="notice bad" style="margin-top: 10px">{{ s.error || s.data.source?.message || t('Fetching data…') }}</p>
      <p v-if="runner?.request_queued" class="notice" style="margin-top: 10px">{{ t('On-demand testing is running: {n} nodes left.', { n: runner.forced_left }) }}</p>
    </section>
  </div>

  <section class="panel">
    <div class="panel-head">
      <h2>{{ t('Groups') }}</h2>
      <HelpButton topic="overview#groups" />
    </div>
    <p v-if="groupsError" class="notice bad">{{ groupsError }}</p>
    <p v-else-if="!runner" class="mut">{{ t('Unavailable: no Runner connected. History and rating may contain old values.') }}</p>
    <div v-if="groups.length" class="grid3">
      <div v-for="g in groups" :key="g.tag" class="group-card" :class="groupTone(g)">
        <div class="group-card-head">
          <span class="group-tag">{{ g.tag }}</span>
          <span class="pill pill-mut">{{ g.strict ? t('strict') : t('non-strict') }}</span>
          <span v-if="g.direct_fallback" class="pill pill-mut">{{ t('direct-out allowed') }}</span>
          <span v-if="!g.in_global" class="pill pill-mut">{{ t('outside global-auto-out') }}</span>
        </div>
        <template v-if="g.live">
          <div class="group-active break">
            <template v-if="g.active">
              <span v-if="activeNodeObj(g.active)" class="group-flag"><ChainCell :row="activeNodeObj(g.active)" /></span>
              <RouterLink :to="'/nodes/' + (crcOf({ node: g.active }) || g.active.slice(g.active.lastIndexOf('[') + 1, -1))">{{ g.active }}</RouterLink>
              <span v-if="activeNodeObj(g.active)?.score != null" class="pill" :class="'pill-' + (scoreClass(activeNodeObj(g.active).score) === 'good' ? 'good' : scoreClass(activeNodeObj(g.active).score) === 'bad' ? 'bad' : 'accent')">
                {{ Number(activeNodeObj(g.active).score).toFixed(1) }}
              </span>
            </template>
            <span v-else-if="g.fallback" class="pill" :class="g.fallback === 'failsafe-out' ? 'pill-warn' : 'pill-bad'">
              {{ t('No candidates: the group is on {outbound}', { outbound: g.fallback }) }}
            </span>
            <span v-else class="pill pill-bad">{{ t('No node selected') }}</span>
          </div>
          <p class="cell-note">{{ t('Nodes {members} · candidates {candidates} · reserve {reserve}', { members: g.members, candidates: g.candidates, reserve: g.reserve.length }) }}</p>
          <p v-if="g.require.length || g.prefer.length" class="cell-note">
            <template v-if="g.require.length">{{ t('required') }}: {{ checkNames(g.require) }}</template>
            <template v-if="g.require.length && g.prefer.length"> · </template>
            <template v-if="g.prefer.length">{{ t('preferred') }}: {{ checkNames(g.prefer) }}</template>
          </p>
        </template>
      </div>
    </div>
  </section>

  <h2 class="section-kicker">{{ t('Nodes: count and state') }}<HelpButton topic="overview#nodes" /></h2>
  <div class="kpis">
    <RouterLink v-for="k in kpis" :key="k.label" :to="k.to" class="kpi" :class="k.tone">
      <span class="label">{{ k.label }}</span>
      <span class="value">{{ okSource ? k.value : '—' }}</span>
    </RouterLink>
  </div>

  <section class="panel">
    <div class="panel-head">
      <h2>{{ t('Traffic over the stored period') }}</h2>
      <div class="head-right">
        <RouterLink to="/traffic" class="btn sm">{{ t('User traffic details') }}</RouterLink>
        <HelpButton topic="overview#traffic" />
      </div>
    </div>
    <p v-if="!okSource" class="mut">{{ t('Traffic data is unavailable.') }}</p>
    <template v-else>
      <p v-if="s.data.traffic_range?.start" class="field-note" style="margin: 0 0 10px">{{ t('User measurements: {start} — {end}', { start: dateTime(s.data.traffic_range.start), end: dateTime(s.data.traffic_range.end) }) }}</p>
      <p v-else class="mut">{{ t('There are no user measurements for the stored period.') }}</p>
      <div class="grid2">
        <div class="panel-subtle" style="margin-bottom: 0">
          <h3>{{ t('User traffic') }}</h3>
          <div class="traffic-mini">
            <div v-for="[key, label] in directions" :key="key">
              <div class="label mut" style="font-size: 11px">{{ label }}</div>
              <div class="traffic-val">{{ bytes(s.data.traffic_user_totals?.[key] || 0) }}</div>
            </div>
          </div>
        </div>
        <div class="panel-subtle" style="margin-bottom: 0">
          <h3>{{ t('Tester traffic') }}</h3>
          <div class="traffic-mini">
            <div v-for="[key, label] in directions" :key="key">
              <div class="label mut" style="font-size: 11px">{{ label }}</div>
              <div class="traffic-val">{{ bytes(s.data.traffic_tester_totals?.[key] || 0) }}</div>
            </div>
          </div>
          <p class="cell-note" style="margin-top: 8px">
            {{ t('Downloaded by tests in 24 hours:') }} <b>{{ bytes(s.data.traffic_test_download_24h?.down || 0) }}</b>{{ ' ' }}<span class="mut">({{ t('{n} measurements; response bodies without network overhead', { n: s.data.traffic_test_download_24h?.tests || 0 }) }})</span>
          </p>
        </div>
      </div>
      <div v-if="userTotal + testerTotal > 0" class="ratio-bar">
        <div class="progress-track">
          <div class="progress-fill" :style="{ width: Math.max(2, 100 - testerShare) + '%' }"></div>
        </div>
        <span class="cell-note">{{ t('Tester traffic') }}: {{ testerShare }}%</span>
      </div>
    </template>
  </section>
</template>

<style scoped>
.head-right { display: inline-flex; align-items: center; gap: 8px; }
.group-card {
  background: var(--surface-2);
  border: 1px solid var(--line-subtle);
  border-left: 3px solid var(--line);
  border-radius: var(--radius);
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.group-card.group-ok { border-left-color: var(--good); }
.group-card.group-warn { border-left-color: var(--warn); }
.group-card.group-bad { border-left-color: var(--bad); }
.group-card-head { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.group-tag { font-weight: 700; font-size: 14px; color: var(--text); margin-right: 2px; }
.group-active { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: 13px; font-weight: 500; }
.group-flag { font-size: 14px; line-height: 1; }
.traffic-mini { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.traffic-val { font-size: 18px; font-weight: 700; font-variant-numeric: tabular-nums; color: var(--text); }
.ratio-bar { margin-top: 10px; display: flex; flex-direction: column; gap: 4px; }
</style>

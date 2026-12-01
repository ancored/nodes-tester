<script setup>
import { computed, ref, watch, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { useSnapshot } from '../store.js'
import { nodeFlags, nodeJsonLines, testTitle, CHECK_NAMES, FAILURE_CAUSES, verdictMark, verdictClass } from '../ux.js'
import { dateTime, bytes, dur, scoreClass, flag } from '../format.js'
import { useQuery } from '../query.js'
import NodeActions from '../components/NodeActions.vue'
import NodeKey from '../components/NodeKey.vue'
import ChainCell from '../components/ChainCell.vue'
import Sparkline from '../components/Sparkline.vue'
import DataTable from '../components/DataTable.vue'
import { api, auth, can } from '../api.js'
import { t } from '../i18n.js'
import HelpButton from '../components/HelpButton.vue'
import IpTypeIcon from '../components/IpTypeIcon.vue'

const s = useSnapshot(), route = useRoute(), tab = useQuery('tab', 'state')
const crc = computed(() => String(route.params.crc).toLowerCase())
const card = ref(null), cardLoading = ref(false), detail = ref(null), history = ref([]), detailError = ref(''), historyError = ref('')
// Ушедшая из подписок нода есть только на сервере: карточка подгружает её через /score-history.
const node = computed(() => (s.data.nodes || []).find(n => n.crc.toLowerCase() === crc.value) || card.value?.node || null)
const result = computed(() => s.data.results?.rows?.find(r => r.crc.toLowerCase() === crc.value) || card.value?.result || null)
const spark = computed(() => s.data.score_spark?.[crc.value] || history.value.slice(0, 24).reverse().map(x => x.score))
const events = computed(() => card.value?.events || (s.data.node_events || []).filter(e => e.crc.toLowerCase() === crc.value))
const switches = computed(() => card.value?.switches || (s.data.history || []).filter(e => e.crc?.toLowerCase() === crc.value))
const traffic = computed(() => (s.data.node_traffic || []).find(n => n.crc === crc.value) || card.value?.traffic || null)
const historyFrom = ref(''), historyTo = ref('')
const filteredHistory = computed(() => history.value.filter(item => {
  const from = historyFrom.value ? new Date(historyFrom.value).getTime() / 1000 : -Infinity
  const to = historyTo.value ? new Date(historyTo.value).getTime() / 1000 + 60 : Infinity
  return item.ts >= from && item.ts < to
}))
function clearHistoryRange() { historyFrom.value = ''; historyTo.value = '' }

// Проверки групп для ноды: входит ли, кандидат ли, вердикты с возрастом результата.
const nodeGroups = ref(null), nodeGroupsError = ref('')
async function loadNodeGroups() {
  const selected = crc.value
  try {
    const data = await api.get('/nodes/' + selected + '/groups')
    if (selected === crc.value) { nodeGroups.value = data; nodeGroupsError.value = '' }
  } catch (e) { nodeGroupsError.value = e.message }
}
watch([crc, tab], () => { if (tab.value === 'groups') loadNodeGroups() }, { immediate: true })
function groupStatus(g) { return g.active ? t('active (group)') : g.reserve ? t('in reserve') : g.candidate ? t('candidate') : g.member ? t('not a candidate') : t('not a member') }
function age(ts) { return ts ? t('{time} ago', { time: dur(Date.now() / 1000 - ts) }) : t('no result') }

let requestId = 0
async function loadDetails() {
  const id = ++requestId, epoch = auth.epoch, selected = crc.value
  card.value = null; detail.value = null; history.value = []; detailError.value = ''; historyError.value = ''; clearHistoryRange(); cardLoading.value = true
  await Promise.all([
    api.get('/nodes/' + selected + '/score-history').then(data => { if (id === requestId && epoch === auth.epoch) { card.value = data; history.value = data.score_history || [] } }).catch(e => { if (id === requestId && epoch === auth.epoch) historyError.value = e.message }).finally(() => { if (id === requestId && epoch === auth.epoch) cardLoading.value = false }),
    can('edit_config') ? api.get('/nodes/' + selected + '/details').then(data => { if (id === requestId && epoch === auth.epoch) detail.value = data }).catch(e => { if (id === requestId && epoch === auth.epoch) detailError.value = e.message }) : Promise.resolve(),
  ])
}
watch([crc, () => auth.epoch, () => auth.verified], loadDetails, { immediate: true })
onUnmounted(() => { requestId++ })
watch(() => s.data.generated, async () => {
  const id = requestId, epoch = auth.epoch, selected = crc.value
  try {
    const data = await api.get('/nodes/' + selected + '/score-history')
    if (id === requestId && epoch === auth.epoch) { card.value = data; history.value = data.score_history || []; historyError.value = '' }
  } catch (e) { if (id === requestId && epoch === auth.epoch) historyError.value = e.message }
})

const jsonLines = computed(() => detail.value?.fragment ? nodeJsonLines(detail.value.fragment, detail.value.crc_fields, detail.value.cred_paths) : [])
const historyColumns = [{ key: 'ts', title: t('Date / time'), fmt: dateTime, l: true }, { key: 'score', title: t('Rating'), fmt: v => v == null ? '—' : Number(v).toFixed(1) }]
const eventNames = { added: t('Added'), removed: t('Disappeared from the list'), backoff: t('Pause'), garbage: t('Quarantined'), recovered: t('Recovered'), ban: t('Excluded'), unban: t('Exclusion removed'), restriction_cleared: t('Restriction lifted') }
const IP_KINDS = { residential: t('residential'), mobile: t('mobile'), hosting: t('data centre'), proxy: t('proxy') }
const TABS = [['state', t('State')], ['groups', t('Groups')], ['results', t('Results')], ['traffic', t('Traffic')], ['events', t('Events')], ['actions', t('Actions')]]
const AI_SUMMARY = computed(() => ['gemini', 'openai', 'anthropic']
  .map(k => ({ key: k, name: CHECK_NAMES[k], cell: result.value?.cells?.[k] }))
  .filter(x => x.cell))
</script>
<template>
  <p style="margin: 0 0 10px"><RouterLink :to="{ path: '/nodes', query: { q: crc } }">← {{ t('To the node list') }}</RouterLink></p>
  <p v-if="!node && cardLoading">{{ t('Loading…') }}</p>
  <p v-else-if="!node && historyError" class="notice bad">{{ historyError }} <button class="btn sm" @click="loadDetails">{{ t('Retry loading') }}</button></p>
  <p v-else-if="!node" class="notice">{{ t('The node is not found in the current snapshot. Check the database or refresh the data.') }}</p>
  <template v-else>
    <section class="panel">
      <div class="panel-head">
        <h2 class="break"><NodeKey :text="node.node" /></h2>
        <HelpButton topic="node-card#header" />
      </div>
      <p class="break" style="margin: 0 0 6px">{{ t('Name in the subscription') }}: <b>{{ node.title || '—' }}</b></p>
      <p v-if="node.chain" class="break field-note" style="margin: 0 0 8px">
        {{ t('Chain') }}: <ChainCell :row="node" /> · {{ t('entry') }} <span class="mono">{{ node.entry_ip }}</span> <span class="mut">{{ node.entry_as }}</span> → {{ t('exit') }} <span class="mono">{{ node.exit_ip }}</span> <span class="mut">{{ node.exit_as }}</span><template v-if="node.warp"> · Cloudflare WARP</template>
      </p>
      <p v-else-if="node.entry_ip" class="break field-note" style="margin: 0 0 8px">
        {{ t('Direct node: entry and exit {ip}', { ip: node.exit_ip }) }} <span class="mut">{{ node.exit_as }}</span>
      </p>
      <div class="chips" style="margin-bottom: 10px">
        <span v-if="node.groups?.length" class="pill pill-accent">{{ t('Groups') }}: {{ node.groups.join(', ') }}</span>
        <span v-if="node.client_groups?.length" class="pill pill-mut">{{ t('Client groups') }}: {{ node.client_groups.join(', ') }}</span>
        <span v-for="flagItem in nodeFlags(node)" :key="flagItem" class="badge">{{ flagItem }}</span>
      </div>
      <p v-if="node.guntil" class="notice warn" style="margin-bottom: 10px">
        {{ t(node.gstate === 'backoff' ? 'Paused until {time}, then the node is checked again.' : 'Quarantined until {time}, then the node is checked again.', { time: dateTime(node.guntil) }) }}
      </p>

      <div class="grid4" style="margin-top: 8px">
        <div class="panel-subtle" style="margin: 0">
          <div class="label mut" style="font-size: 11px; text-transform: uppercase">{{ t('Rating') }}</div>
          <div style="display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 4px">
            <span class="summary-val" :class="scoreClass(node.score)">{{ node.score != null ? Number(node.score).toFixed(1) : '—' }}</span>
            <Sparkline :vals="spark" :width="84" :height="22" />
          </div>
        </div>
        <div class="panel-subtle" style="margin: 0">
          <div class="label mut" style="font-size: 11px; text-transform: uppercase">{{ t('Latency') }} / {{ t('speed') }}</div>
          <div class="summary-val" style="margin-top: 4px">
            {{ result?.cells?.latency?.v ?? '—' }}<span v-if="result?.cells?.latency?.v != null" class="mut" style="font-size: 12px"> {{ t('ms') }}</span>
            <span class="mut"> · </span>
            {{ result?.cells?.download?.v ?? '—' }}<span v-if="result?.cells?.download?.v != null" class="mut" style="font-size: 12px"> {{ t('Mbit/s') }}</span>
          </div>
        </div>
        <div class="panel-subtle" style="margin: 0">
          <div class="label mut" style="font-size: 11px; text-transform: uppercase">{{ t('IP type') }}</div>
          <div style="margin-top: 4px; font-size: 13px; display: flex; align-items: center; gap: 6px; flex-wrap: wrap">
            <template v-if="result?.ip_kind">
              <IpTypeIcon :kind="result.ip_kind" /><IpTypeIcon v-if="result.ip_proxy" kind="proxy" />
              <span>{{ IP_KINDS[result.ip_kind] || result.ip_kind }}</span>
              <span v-if="result.ip_db_cc" class="pill pill-bad">{{ flag(result.ip_db_cc) }}</span>
            </template>
            <span v-else class="mut">{{ node.exit_ip || '—' }}</span>
          </div>
        </div>
        <div class="panel-subtle" style="margin: 0">
          <div class="label mut" style="font-size: 11px; text-transform: uppercase">{{ t('AI services') }}</div>
          <div style="margin-top: 4px; display: flex; flex-wrap: wrap; gap: 4px">
            <template v-if="AI_SUMMARY.length">
              <span
                v-for="ai in AI_SUMMARY"
                :key="ai.key"
                class="pill"
                :class="ai.cell.unk ? 'pill-mut' : ai.cell.ok ? 'pill-good' : 'pill-bad'"
              >
                {{ ai.cell.unk ? '?' : ai.cell.ok ? '✓' : '✗' }} {{ ai.name.replace(' AI', '') }}
                <template v-if="ai.cell.cc"> {{ flag(ai.cell.cc) }}</template>
              </span>
            </template>
            <span v-else class="mut">—</span>
          </div>
        </div>
      </div>
    </section>

    <nav class="tabs" :aria-label="t('Node card')">
      <button v-for="[v, label] in TABS" type="button" class="tab" :class="{ on: tab === v }" @click="tab = v" :key="v">{{ label }}</button>
    </nav>

    <section v-if="tab === 'state'" class="panel">
      <div class="panel-head">
        <h2>{{ t('Rating change') }}</h2>
        <HelpButton topic="node-card#state" />
      </div>
      <div class="panel-subtle">
        <Sparkline :vals="spark" :width="900" :height="96" area />
      </div>
      <p v-if="historyError" class="notice bad">{{ historyError }} <button class="btn sm" @click="loadDetails">{{ t('Retry loading') }}</button></p>
      <details class="rating-history" style="margin-bottom: 10px">
        <summary>{{ t('Rating measurements') }} · {{ history.length }}</summary>
        <div class="toolbar">
          <label>{{ t('From date and time') }}<input v-model="historyFrom" type="datetime-local" :max="historyTo || undefined" /></label>
          <label>{{ t('To date and time') }}<input v-model="historyTo" type="datetime-local" :min="historyFrom || undefined" /></label>
          <button v-if="historyFrom || historyTo" class="btn sm" @click="clearHistoryRange">{{ t('Reset period') }}</button>
        </div>
        <DataTable :rows="filteredHistory" :columns="historyColumns" :page-size="15" query-key="score_" :show-search="false" :show-sort="false" :empty="t('No measurements for the selected period.')" />
      </details>
      <details>
        <summary>{{ t('Technical details') }}</summary>
        <p v-if="!can('edit_config')" class="mut" style="margin-top: 8px">{{ t('Log in with the administrator token to see the node JSON.') }}</p>
        <p v-if="detailError" class="notice bad" style="margin-top: 8px">{{ detailError }} <button class="btn sm" @click="loadDetails">{{ t('Retry loading') }}</button></p>
        <template v-if="detail?.fragment">
          <pre class="node-json" style="margin-top: 8px"><code><span v-for="(line, i) in jsonLines" :key="i" class="json-line" :class="line.kind ? 'crc-' + line.kind : ''">{{ line.text }}{{ '\n' }}</span></code></pre>
          <p v-if="detail.fragment_source !== 'nodes_file'" class="mut field-note">{{ t('The fragment is restored from SQLite; fields excluded from the CRC, except tag, are not stored in the database.') }}</p>
          <p>{{ t('Key check') }}: <b :class="detail.calculated_crc === crc ? 'good' : 'bad'">{{ detail.calculated_crc === crc ? '✓ OK' : '✕ ' + t('Does not match') }}</b><span v-if="detail.calculated_crc !== crc"> — {{ t('recalculated') }} <NodeKey :text="detail.calculated_crc" /></span></p>
          <details>
            <summary>{{ t('CRC32 input strings: exactly what is hashed') }}</summary>
            <p class="crc-node">{{ t('Server settings') }}</p><pre class="node-json crc-node">{{ detail.node_payload }}</pre>
            <p class="crc-cred">{{ t('Credentials') }}</p><pre class="node-json crc-cred">{{ detail.cred_payload }}</pre>
          </details>
          <p class="mut break">{{ t('Restriction reason: {reason}; consecutive failures: {n}.', { reason: node.gstate || t('none'), n: node.gstreak || 0 }) }}</p>
        </template>
        <p v-else-if="detail" class="mut" style="margin-top: 8px">{{ t('The JSON of this node is not saved.') }}</p>
      </details>
    </section>

    <section v-if="tab === 'results'" class="panel">
      <div class="panel-head">
        <h2>{{ t('Results') }}</h2>
        <HelpButton topic="node-card#results" />
      </div>
      <p v-if="!result">{{ t('No saved results. This does not mean a failed check.') }}</p>
      <template v-else>
        <dl class="facts">
          <template v-for="(cell, test) in result.cells" :key="test">
            <dt>{{ testTitle(test) }}</dt>
            <dd>
              {{ cell.v }}<span v-if="cell.cause" class="bad"> · {{ FAILURE_CAUSES[cell.cause] || cell.cause }}</span>
              <small class="cell-note">{{ dateTime(cell.ts) }}</small>
              <details v-if="!cell.ok && cell.title" class="failure-detail"><summary>{{ t('Details') }}</summary><pre>{{ cell.title }}</pre></details>
            </dd>
          </template>
          <template v-if="result.ip_kind">
            <dt>{{ CHECK_NAMES.ip_type }}</dt>
            <dd>
              <IpTypeIcon :kind="result.ip_kind" /><IpTypeIcon v-if="result.ip_proxy" kind="proxy" />
              {{ [IP_KINDS[result.ip_kind], result.ip_proxy ? IP_KINDS.proxy : '', result.ip_asn].filter(Boolean).join(' · ') }}
              <small class="cell-note">{{ dateTime(result.ip_ts) }}</small>
            </dd>
            <dt>{{ CHECK_NAMES.geo_consistent }}</dt>
            <dd :class="{ bad: result.ip_db_cc }">
              {{ result.ip_db_cc ? t('the databases give {cc}, not the measured country', { cc: String(result.ip_db_cc).toUpperCase() }) : t('matches the measured country') }}
              <small class="cell-note">{{ dateTime(result.ip_ts) }}</small>
            </dd>
          </template>
        </dl>
      </template>
    </section>

    <section v-if="tab === 'traffic'" class="panel">
      <div class="panel-head">
        <h2>{{ t('Traffic') }}</h2>
        <HelpButton topic="node-card#traffic" />
      </div>
      <p v-if="traffic">{{ t('Incoming {down}, outgoing {up} over the stored period {start} — {end}.', { down: bytes(traffic.down), up: bytes(traffic.up), start: dateTime(s.data.traffic_range?.start), end: dateTime(s.data.traffic_range?.end) }) }}</p>
      <p v-else>{{ t('There is no saved user traffic for this node. This does not prove it was not used: check the collection and the retention period.') }}</p>
      <RouterLink to="/traffic">{{ t('All traffic aggregates and the retention period') }}</RouterLink>
    </section>

    <section v-if="tab === 'events'" class="panel">
      <div class="panel-head">
        <h2>{{ t('Restrictions and presence') }}</h2>
        <HelpButton topic="node-card#events" />
      </div>
      <p v-for="(e, i) in events" :key="e.ts + ':' + i">{{ dateTime(e.ts) }} · <b>{{ eventNames[e.event] || e.event }}</b> · {{ e.reason === 'manual' ? t('manually by the administrator') : e.reason || t('automatically') }}</p>
      <p v-if="!events.length" class="mut">{{ t('No events in the available window.') }}</p>
      <h2 style="margin-top: 14px">{{ t('Switches') }}</h2>
      <p v-for="(e, i) in switches" :key="e.ts + ':' + i">{{ dateTime(e.ts) }} · <b>{{ e.region }}</b> · {{ e.reason }}</p>
      <p v-if="!switches.length" class="mut">{{ t('No records in the last 200 switches.') }}</p>
    </section>

    <section v-if="tab === 'groups'" class="panel">
      <div class="panel-head">
        <h2>{{ t('Group checks') }}</h2>
        <HelpButton topic="node-card#groups" />
      </div>
      <p v-if="nodeGroupsError" class="notice bad">{{ nodeGroupsError }}</p>
      <p v-else-if="!nodeGroups">{{ t('Loading…') }}</p>
      <p v-else-if="!nodeGroups.live">{{ t('No tester connected: the group state is unavailable.') }}</p>
      <p v-else-if="!nodeGroups.groups.length">{{ t('The tester does not know this node yet: it appears after the first measurement.') }}</p>
      <table v-else class="node-checks">
        <thead><tr><th class="l">{{ t('Group') }}</th><th class="l">{{ t('State') }}</th><th class="l">{{ t('Checks: ✓ passed, ✗ failed, ? no fresh result') }}</th></tr></thead>
        <tbody>
          <tr v-for="g in nodeGroups.groups" :key="g.group">
            <td class="l"><b>{{ g.group }}</b></td>
            <td class="l"><span class="pill" :class="g.active ? 'pill-good' : g.candidate ? 'pill-accent' : 'pill-mut'">{{ groupStatus(g) }}</span></td>
            <td class="l">
              <span v-if="!g.checks.length" class="mut">{{ t('no checks: any working node fits') }}</span>
              <span v-for="c in g.checks" :key="c.check" class="check-chip" :title="age(c.ts)">
                <b :class="verdictClass(c.verdict)">{{ verdictMark(c.verdict) }}</b> {{ CHECK_NAMES[c.check] || c.check }}<span class="mut">{{ c.part === 'prefer' ? ' (' + t('preferred check') + ')' : '' }} · {{ age(c.ts) }}</span>
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <section v-if="tab === 'actions'" class="panel">
      <div class="panel-head">
        <h2>{{ t('Actions') }}</h2>
        <HelpButton topic="node-card#actions" />
      </div>
      <NodeActions :node="node" />
    </section>
  </template>
</template>

<style scoped>
.summary-val { font-size: 17px; font-weight: 700; font-variant-numeric: tabular-nums; }
.node-checks { width: 100%; border-collapse: collapse; }
.node-checks td, .node-checks th { padding: 7px 8px 7px 0; vertical-align: top; border-top: 1px solid var(--line-subtle); }
.node-checks td:last-child, .node-checks th:last-child { width: 100%; white-space: normal; }
.check-chip { display: inline-block; margin: 0 12px 4px 0; white-space: nowrap; }
</style>

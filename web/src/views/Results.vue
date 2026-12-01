<script setup>
import { computed } from 'vue'
import { useSnapshot } from '../store.js'
import { testTitle, nodeColumns, chainTitle } from '../ux.js'
import { flag } from '../format.js'
import { t, locale } from '../i18n.js'
import DataTable from '../components/DataTable.vue'
import IpTypeIcon from '../components/IpTypeIcon.vue'

// Компактное время: ячейки тестов должны помещаться в ширину страницы.
const short = ts => ts ? new Date(ts * 1000).toLocaleString(locale(), { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '—'
const s = useSnapshot()
const tests = computed(() => s.data.results?.tests || [])
const rows = computed(() => (s.data.results?.rows || []).filter(r => !r.removed))
// AI-тесты — узкие колонки: галка, крест или «?» (сеть, вердикт прежний); у Google AI — флаг страны.
const AI = { gemini: 1, openai: 1, anthropic: 1, upstream: 1, connectivity: 1, whitelist: 1, google_country: 1 }
const HEADS = { connectivity: t('Link'), whitelist: t('Whitelist'), reachability: t('Sites'), download: t('Speed, Mbit/s'), google_country: t('Google country') }
const MARK_WIDTH = '4.5rem'

function staleCountry(cols) {
  const route = cols[3]
  route.cls = (_, r) => r.country_stale ? 'stale-flag' : ''
  route.cellTitle = r => !r.country && !r.chain ? null : chainTitle(r)
    + (r.country_stale ? (r.country_ts ? ' — ' + t('measured {time}', { time: short(r.country_ts) }) : '') + '; ' + t('the last connection failed') : '')
  return cols
}
const aiMark = c => c.unk ? '?' : c.ok ? '✓' : '✗'
const aiTitle = c => [c.v, c.title].filter(Boolean).join('\n')
const columns = computed(() => [
  ...staleCountry(nodeColumns({ route: true })),
  { key: 'ip_type', title: t('IP type'), head: 'IP', slot: true, narrow: true },
  ...tests.value.map(k => k in AI
    ? { key: k, title: testTitle(k), head: HEADS[k], slot: true, narrow: true, width: k === 'connectivity' ? undefined : MARK_WIDTH }
    : { key: k, title: testTitle(k), head: HEADS[k], slot: true, l: true }),
])
</script>
<template>
  <DataTable :rows="rows" :columns="columns" :empty="t('No saved results. Check the tester log.')">
    <template #cell-ip_type="{ row }">
      <details v-if="row.ip_kind && row.ip_title" class="cell-pop">
        <summary :title="row.ip_title">
          <span class="ip-type">
            <span><IpTypeIcon :kind="row.ip_kind" /><IpTypeIcon v-if="row.ip_proxy" kind="proxy" /></span>
            <span v-if="row.ip_db_cc" class="bad">{{ flag(row.ip_db_cc) }}</span>
          </span>
        </summary>
        <div class="cell-pop-body">{{ row.ip_title }}</div>
      </details>
      <span v-else-if="row.ip_kind" class="ip-type">
        <span><IpTypeIcon :kind="row.ip_kind" /><IpTypeIcon v-if="row.ip_proxy" kind="proxy" /></span>
        <span v-if="row.ip_db_cc" class="bad">{{ flag(row.ip_db_cc) }}</span>
      </span>
      <span v-else class="mut">—</span>
    </template>
    <template v-for="test in tests" :key="test" #[`cell-${test}`]="{ row }">
      <template v-if="row.cells[test]?.ai">
        <details v-if="aiTitle(row.cells[test])" class="cell-pop">
          <summary :title="aiTitle(row.cells[test])">
            <span class="ai-cell">
              <b :class="row.cells[test].unk ? 'mut' : row.cells[test].ok ? 'good' : 'bad'">{{ aiMark(row.cells[test]) }}</b>
              <span v-if="row.cells[test].cc">{{ flag(row.cells[test].cc) }}</span>
            </span>
          </summary>
          <div class="cell-pop-body" style="white-space: pre-line">{{ aiTitle(row.cells[test]) }}</div>
        </details>
        <span v-else class="ai-cell">
          <b :class="row.cells[test].unk ? 'mut' : row.cells[test].ok ? 'good' : 'bad'">{{ aiMark(row.cells[test]) }}</b>
          <span v-if="row.cells[test].cc">{{ flag(row.cells[test].cc) }}</span>
        </span>
      </template>
      <template v-else-if="row.cells[test]">
        <details v-if="!row.cells[test].ok && row.cells[test].title" class="failure-detail">
          <summary><span class="bad">{{ row.cells[test].v }}</span></summary>
          <pre>{{ row.cells[test].title }}</pre>
        </details>
        <span v-else :class="row.cells[test].ok ? 'good' : 'bad'" :title="row.cells[test].title || null">{{ row.cells[test].v }}</span>
      </template>
      <span v-else class="mut" :title="t('Not measured')">—</span>
    </template>
  </DataTable>
</template>
<style scoped>
.ip-type, .ai-cell { display: inline-flex; flex-direction: column; align-items: center; gap: 2px; line-height: 1.2; }
.ip-type > span:first-child { display: inline-flex; gap: 2px; }
:deep(td.stale-flag) { opacity: .35; }
</style>

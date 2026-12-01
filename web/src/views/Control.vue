<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSnapshot } from '../store.js'
import { nodeColumns } from '../ux.js'
import { scoreClass } from '../format.js'
import { t } from '../i18n.js'
import DataTable from '../components/DataTable.vue'

const s = useSnapshot(), route = useRoute(), router = useRouter()
const all = computed(() => s.data.nodes || [])
// Состояния пересекаются: нода попадает в каждое подходящее.
const states = n => [
  +n.active === 1 && t('active'),
  n.score == null && t('no measurements'),
  n.gstate === 'backoff' && t('paused'),
  n.gstate === 'garbage' && t('quarantine'),
  +n.banned === 1 && t('excluded'),
].filter(Boolean)

const quickStates = computed(() => [
  { value: '', label: t('All'), count: all.value.length },
  { value: t('active'), label: t('active'), count: all.value.filter(n => +n.active === 1).length },
  { value: t('paused'), label: t('paused'), count: all.value.filter(n => n.gstate === 'backoff').length },
  { value: t('quarantine'), label: t('quarantine'), count: all.value.filter(n => n.gstate === 'garbage').length },
  { value: t('excluded'), label: t('excluded'), count: all.value.filter(n => +n.banned === 1).length },
])
const activeQuickState = computed(() => String(route.query.f_state || ''))
function setQuickState(val) {
  router.replace({ query: { ...route.query, f_state: val || undefined, page: undefined } })
}

// Клиентские группы — по собранному whnodes.json: какие ноды получили клиенты.
const extraFilters = [
  { key: 'state', title: t('State'), get: states },
  { key: 'client_groups', title: t('Client groups'), get: n => n.client_groups || [] },
]

const columns = [
  ...nodeColumns({ route: true }),
  { key: 'title', title: t('Name in the subscription'), l: true, fmt: v => v || '—' },
  { key: 'score', title: t('Rating'), slot: true },
  { key: 'reserve', title: t('Reserve'), l: true, fmt: v => v || '—' },
  { key: 'flags', title: t('State'), l: true, slot: true },
]
const rowClass = n => (+n.active === 1 ? 'active' : '')
</script>
<template>
  <div class="chips" role="group" :aria-label="t('State')">
    <button
      v-for="q in quickStates"
      :key="q.value"
      type="button"
      class="chip"
      :class="{ on: activeQuickState === q.value }"
      @click="setQuickState(q.value)"
    >
      <span>{{ q.label }}</span>
      <span class="mut" style="font-size: 11px">{{ q.count }}</span>
    </button>
  </div>
  <DataTable
    :rows="all"
    :extra-filters="extraFilters"
    :columns="columns"
    :row-class="rowClass"
    :page-size="20"
    :empty="t('No nodes match these conditions. Reset the filters or check the database state on the overview.')"
  >
    <template #cell-score="{ row }">
      <div v-if="row.score != null" class="score-cell">
        <b :class="scoreClass(row.score)">{{ Number(row.score).toFixed(1) }}</b>
        <span class="score-bar"><span class="score-fill" :class="scoreClass(row.score)" :style="{ width: Math.max(4, Math.min(100, +row.score)) + '%' }"></span></span>
      </div>
      <span v-else class="mut">{{ t('No measurements') }}</span>
    </template>
    <template #cell-flags="{ row }">
      <div class="flag-pills">
        <span v-if="+row.active === 1" class="pill pill-good"><span class="status-dot"></span>{{ t('Selected by the switcher') }}</span>
        <span v-if="row.gstate === 'garbage'" class="pill pill-bad">{{ t('Quarantined') }}</span>
        <span v-else-if="row.gstate === 'backoff'" class="pill pill-warn">{{ t('Checks paused') }}</span>
        <span v-if="+row.banned === 1" class="pill pill-bad">{{ t('Excluded manually') }}</span>
        <span v-if="row.present === 0" class="pill pill-mut">{{ t('Not in the current list') }}</span>
        <span v-if="!+row.active && !row.gstate && !+row.banned && row.present !== 0" class="pill pill-mut">{{ t('In the tester list') }}</span>
      </div>
    </template>
  </DataTable>
</template>
<style scoped>
.score-cell { display: inline-flex; align-items: center; gap: 6px; justify-content: flex-end; }
.score-bar { width: 34px; height: 5px; border-radius: 999px; background: var(--surface-3); overflow: hidden; display: inline-block; }
.score-fill { display: block; height: 100%; background: var(--accent); border-radius: 999px; }
.score-fill.good { background: var(--good); }
.score-fill.bad { background: var(--bad); }
.flag-pills { display: inline-flex; flex-wrap: wrap; gap: 4px; }
</style>

<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { crcOf, rowKeys, STANDARD_FILTERS } from '../ux.js'
import { useTableFilters } from '../filters.js'
import { flag } from '../format.js'
import { t, locale } from '../i18n.js'
import FilterBar from './FilterBar.vue'
import NodeKey from './NodeKey.vue'
import ChainCell from './ChainCell.vue'
import NavIcon from './NavIcon.vue'

const props = defineProps({
  rows: { type: Array, default: () => [] },
  columns: { type: Array, required: true },
  pageSize: { type: Number, default: 15 },
  rowClass: { type: Function, default: null },
  empty: { type: String, default: '' },
  queryKey: { type: String, default: '' },
  total: { type: Number, default: null },
  showSearch: { type: Boolean, default: true },
  showSort: { type: Boolean, default: true },
  filters: { type: Array, default: null },
  extraFilters: { type: Array, default: () => [] },
})

const route = useRoute(), router = useRouter()
const filtersOpen = ref(false)
const key = n => props.queryKey + n
function param(name, fallback = '') { return String(route.query[key(name)] ?? fallback) }
function update(name, value) {
  router.replace({ query: { ...route.query, [key(name)]: value || undefined, [key('page')]: undefined } })
}

const query = computed({ get: () => param('q'), set: v => update('q', v) })
const sort = computed(() => param('sort'))
const sortable = computed(() => props.columns.filter(c => props.rows.some(r => r[c.key] != null && typeof r[c.key] !== 'object')))
const sortModel = computed({ get: () => sort.value, set: v => update('sort', v) })

const filterState = useTableFilters(
  computed(() => props.rows),
  computed(() => props.filters === null && !props.extraFilters.length ? null : [...(props.filters ?? STANDARD_FILTERS), ...props.extraFilters]),
  props.queryKey,
)
const anyFilter = filterState.any
const activeFilterCount = computed(() => filterState.filters.value.filter(f => filterState.value(f)).length)
const anyResettable = computed(() => anyFilter.value || !!query.value || !!sort.value)

function resetAll() {
  const patch = Object.fromEntries(filterState.filters.value.map(f => [props.queryKey + 'f_' + f.key, undefined]))
  router.replace({
    query: {
      ...route.query,
      ...patch,
      [key('q')]: undefined,
      [key('sort')]: undefined,
      [key('page')]: undefined,
    },
  })
}

const filtered = computed(() => {
  const text = props.showSearch ? query.value.toLowerCase().trim() : ''
  let rows = filterState.apply(props.rows)
  rows = text ? rows.filter(r => Object.entries(r).filter(([, v]) => typeof v !== 'object').some(([, v]) => String(v ?? '').toLowerCase().includes(text))) : [...rows]
  if (props.showSort && sort.value) {
    const descending = sort.value.startsWith('-'), field = sort.value.replace(/^-/, '')
    rows = [...rows].sort((a, b) => {
      const x = a[field], y = b[field]
      const cmp = x == null ? (y == null ? 0 : 1) : y == null ? -1 :
        typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), locale(), { numeric: true })
      return descending ? -cmp : cmp
    })
  }
  return rows
})

const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / props.pageSize)))
const page = computed({
  get: () => Math.max(0, Math.min(pages.value - 1, (Number(param('page', '1')) || 1) - 1)),
  set: v => router.replace({ query: { ...route.query, [key('page')]: String(v + 1) } }),
})
const slice = computed(() => filtered.value.slice(page.value * props.pageSize, (page.value + 1) * props.pageSize))

const isCountry = c => !c.fmt && !c.slot && ['country', 'cc'].includes(c.key)
const isProtocol = c => !c.fmt && !c.slot && c.key === 'protocol'
function cellText(c, r) { return c.fmt ? c.fmt(r[c.key], r) : isCountry(c) ? flag(r[c.key]) : r[c.key] ?? '—' }
const keys = computed(() => rowKeys(props.rows))
function order(c) { update('sort', sort.value === c.key ? '-' + c.key : sort.value === '-' + c.key ? '' : c.key) }
</script>
<template>
  <div>
    <div v-if="showSearch || showSort || filterState.filters.value.length" class="table-toolbar">
      <label v-if="showSearch">
        <span>{{ t('Search') }}</span>
        <span class="search-wrap">
          <input v-model="query" type="search" :placeholder="t('Name, provider, country, CRC…')" />
          <button v-if="query" type="button" class="search-clear" :aria-label="t('Reset filters')" @click="query = ''">
            <NavIcon name="close" :size="13" />
          </button>
        </span>
      </label>
      <button
        v-if="filterState.filters.value.length || showSort"
        type="button"
        class="btn sm mobile-only"
        :aria-expanded="filtersOpen"
        @click="filtersOpen = !filtersOpen"
      >
        <NavIcon name="filter" :size="13" />
        <span>{{ t('Filters') }}</span>
        <span v-if="activeFilterCount" class="pill pill-accent">{{ activeFilterCount }}</span>
      </button>
      <div class="table-filters-box" :class="{ open: filtersOpen }" style="display: flex; flex-wrap: wrap; align-items: end; gap: 8px 10px">
        <FilterBar :state="filterState" :show-reset="false" />
        <label v-if="showSort" class="mobile-only">
          <span>{{ t('Sort') }}</span>
          <select v-model="sortModel">
            <option value="">{{ t('Original order') }}</option>
            <template v-for="c in sortable" :key="c.key">
              <option :value="c.key">{{ c.title }} ↑</option>
              <option :value="'-' + c.key">{{ c.title }} ↓</option>
            </template>
          </select>
        </label>
      </div>
      <button v-if="anyResettable" type="button" class="btn sm ghost" @click="resetAll">
        <NavIcon name="close" :size="13" />
        <span>{{ t('Reset filters') }}</span>
      </button>
      <span class="table-count">{{ t('Shown {n} of {total}', { n: filtered.length, total: total ?? rows.length }) }}</span>
    </div>
    <div class="wrap">
      <table class="responsive-table">
        <thead>
          <tr>
            <th
              v-for="c in columns"
              :key="c.key"
              :class="{ l: c.l, nowrap: c.nowrap, narrow: c.narrow }"
              :style="c.width ? { width: c.width, minWidth: c.width } : null"
              :aria-sort="sort.replace(/^-/, '') === c.key ? sort.startsWith('-') ? 'descending' : 'ascending' : 'none'"
            >
              <button v-if="showSort && sortable.includes(c)" class="sort-button" @click="order(c)">
                <span>{{ c.head ?? c.title }}</span>
                <span v-if="sort === c.key">↑</span>
                <span v-else-if="sort === '-' + c.key">↓</span>
              </button>
              <template v-else>{{ c.head ?? c.title }}</template>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in slice" :key="keys.get(row)" :class="rowClass?.(row)">
            <td
              v-for="c in columns"
              :key="c.key"
              :data-label="c.title"
              :class="[c.l ? 'l' : '', c.nowrap ? 'nowrap' : '', c.narrow ? 'narrow' : '', c.cls?.(row[c.key], row)]"
              :title="c.cellTitle ? c.cellTitle(row) : isCountry(c) && row[c.key] ? String(row[c.key]).toUpperCase() : null"
            >
              <slot v-if="c.slot" :name="'cell-' + c.key" :row="row" :value="row[c.key]" />
              <ChainCell v-else-if="c.chain" :row="row" />
              <RouterLink v-else-if="['crc', 'id', 'node'].includes(c.key) && crcOf(row)" :to="'/nodes/' + crcOf(row)" class="break">
                <NodeKey :text="cellText(c, row)" stacked />
              </RouterLink>
              <span v-else-if="isProtocol(c)" class="proto">
                <span v-for="p in String(row[c.key] || '—').split('|')" :key="p">{{ p }}</span>
              </span>
              <b v-else-if="c.strong">{{ cellText(c, row) }}</b>
              <template v-else>{{ cellText(c, row) }}</template>
            </td>
          </tr>
          <tr v-if="!filtered.length">
            <td class="l empty" :colspan="columns.length">
              {{ query || anyFilter ? t('Nothing found. Change the query or filters.') : empty || t('No data in this snapshot.') }}
            </td>
          </tr>
        </tbody>
      </table>
      <div v-if="pages > 1" class="pager">
        <button class="btn" :aria-label="t('Previous page')" :disabled="page === 0" @click="page--">‹</button>
        <span>{{ page + 1 }} / {{ pages }}</span>
        <button class="btn" :aria-label="t('Next page')" :disabled="page >= pages - 1" @click="page++">›</button>
      </div>
    </div>
  </div>
</template>
<style scoped>
@media (max-width: 860px) {
  .table-filters-box { display: none !important; }
  .table-filters-box.open { display: flex !important; }
}
</style>

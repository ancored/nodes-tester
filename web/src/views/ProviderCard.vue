<script setup>
import { computed, ref, watch, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { useSnapshot } from '../store.js'
import { FAILURE_CAUSES, TEST_NAMES } from '../ux.js'
import { dateTime, bytes, dur } from '../format.js'
import { api, auth } from '../api.js'
import { t, tn } from '../i18n.js'
import HelpButton from '../components/HelpButton.vue'
import BarList from '../components/BarList.vue'

const s = useSnapshot(), route = useRoute()
const tag = computed(() => String(route.params.tag))
const card = ref(null), error = ref('')
let requestId = 0
async function load() {
  const id = ++requestId, epoch = auth.epoch
  try {
    const data = await api.get('/providers/' + encodeURIComponent(tag.value))
    if (id === requestId && epoch === auth.epoch) { card.value = data; error.value = '' }
  } catch (e) { if (id === requestId && epoch === auth.epoch) error.value = e.message }
}
watch([tag, () => auth.epoch, () => s.data.generated], load, { immediate: true })
onUnmounted(() => { requestId++ })

const src = computed(() => card.value?.source)
const meta = computed(() => src.value?.meta || {})
const nodes = computed(() => card.value?.nodes || {})
const pct = (part, total) => total ? Math.round(100 * part / total) + '%' : '—'
const pctNum = (part, total) => total ? Math.min(100, Math.round(100 * part / total)) : 0
const epoch = iso => iso ? Date.parse(iso) / 1000 : 0
const daysLeft = computed(() => meta.value.expire ? Math.ceil((meta.value.expire - Date.now() / 1000) / 86400) : null)
const used = computed(() => (meta.value.upload || 0) + (meta.value.download || 0))
const causes = computed(() => Object.entries(card.value?.causes || {}).sort((a, b) => b[1] - a[1]))
const causeBars = computed(() => causes.value.map(([code, n]) => ({ name: FAILURE_CAUSES[code] || code, value: n })))
const windowDays = computed(() => Math.round((card.value?.window || 0) / 86400))
</script>
<template>
  <p style="margin: 0 0 10px"><RouterLink to="/subscriptions">← {{ t('To the subscriptions') }}</RouterLink></p>
  <p v-if="error" class="notice bad">{{ error }} <button class="btn sm" @click="load">{{ t('Retry loading') }}</button></p>
  <p v-else-if="!card">{{ t('Loading…') }}</p>
  <template v-else>
    <section class="panel">
      <div class="panel-head">
        <div>
          <h2 class="break" style="margin: 0">{{ card.tag }}</h2>
          <p v-if="meta.title" class="mut" style="margin: 4px 0 0">{{ meta.title }}</p>
        </div>
        <div class="head-right">
          <a v-if="meta.web_page_url" :href="meta.web_page_url" target="_blank" rel="noopener noreferrer" class="btn sm">{{ t('Provider site') }} ↗</a>
          <a v-if="meta.support_url" :href="meta.support_url" target="_blank" rel="noopener noreferrer" class="btn sm">{{ t('Support') }} ↗</a>
          <HelpButton topic="subscriptions#provider-card" />
        </div>
      </div>
      <div class="kpis" style="margin-bottom: 0">
        <div class="kpi kpi-accent">
          <span class="label">{{ t('In the subscription now') }}</span>
          <span class="value">{{ nodes.total ?? 0 }}</span>
        </div>
        <div class="kpi kpi-good">
          <span class="label">{{ t('Working (rating above zero)') }}</span>
          <span class="value">{{ nodes.live ?? 0 }} <small class="mut" style="font-size: 13px">{{ pct(nodes.live, nodes.total) }}</small></span>
        </div>
        <div class="kpi kpi-warn">
          <span class="label">{{ t('Paused or quarantined') }}</span>
          <span class="value">{{ nodes.restricted ?? 0 }}</span>
        </div>
        <div class="kpi">
          <span class="label">{{ t('In reserve') }}</span>
          <span class="value">{{ nodes.reserve ?? 0 }}</span>
        </div>
      </div>
    </section>

    <div class="grid2">
      <section class="panel">
        <div class="panel-head">
          <h2>{{ t('Subscription') }}</h2>
          <HelpButton topic="subscriptions#provider-card" />
        </div>
        <p v-if="!src" class="mut">{{ t('The router has not fetched this subscription yet, or it is not in the router build.') }}</p>
        <dl v-else class="facts">
          <dt>{{ t('Last fetch') }}</dt>
          <dd>
            <span class="pill" :class="src.ok === false ? (src.stale ? 'pill-warn' : 'pill-bad') : 'pill-good'">
              {{ src.ok === false ? (src.stale ? t('failed, the previous nodes work') : t('failed')) : t('loaded') }}
            </span>
            <div class="cell-note">{{ dateTime(epoch(src.fetched_at)) }} · {{ tn(src.count ?? 0, '{n} node', '{n} nodes') }}</div>
          </dd>
          <dt>{{ t('Paid until') }}</dt>
          <dd :class="daysLeft !== null && daysLeft <= 3 ? 'bad' : ''">
            {{ meta.expire ? dateTime(meta.expire) + ' · ' + (daysLeft > 0 ? t('{n} days left', { n: daysLeft }) : t('expired')) : t('no term given by the provider') }}
          </dd>
          <dt>{{ t('Plan traffic') }}</dt>
          <dd>
            <template v-if="meta.total">
              <div>{{ t('{used} of {total} used ({pct})', { used: bytes(used), total: bytes(meta.total), pct: pct(used, meta.total) }) }}</div>
              <div class="progress-track" style="margin-top: 6px">
                <div class="progress-fill" :class="pctNum(used, meta.total) > 85 ? 'bad' : ''" :style="{ width: pctNum(used, meta.total) + '%' }"></div>
              </div>
            </template>
            <span v-else class="mut">{{ t('no limit given by the provider') }}</span>
          </dd>
        </dl>
      </section>

      <section class="panel">
        <div class="panel-head">
          <h2>{{ t('Nodes') }} &amp; {{ t('User traffic over {n} days', { n: windowDays }) }}</h2>
        </div>
        <dl class="facts">
          <dt>{{ t('Active now in groups') }}</dt>
          <dd>{{ nodes.active?.length ? nodes.active.join(', ') : '—' }}</dd>
          <dt>{{ t('User traffic over {n} days', { n: windowDays }) }}</dt>
          <dd>{{ t('Incoming {down}, outgoing {up}.', { down: bytes(card.traffic.down), up: bytes(card.traffic.up) }) }}</dd>
        </dl>
        <p style="margin: 12px 0 0"><RouterLink :to="{ path: '/nodes', query: { q: card.tag } }" class="btn sm">{{ t('The nodes of this subscription') }} →</RouterLink></p>
      </section>
    </div>

    <div class="grid2">
      <section class="panel">
        <h2>{{ t('AI services') }}</h2>
        <p v-if="!Object.keys(card.ai).length" class="mut">{{ t('AI checks did not run on the nodes of this subscription.') }}</p>
        <dl v-else class="facts">
          <template v-for="(a, test) in card.ai" :key="test">
            <dt>{{ TEST_NAMES[test] || test }}</dt>
            <dd>{{ t('{ok} of {total} checked nodes pass', a) }}</dd>
          </template>
        </dl>
      </section>

      <section class="panel">
        <div class="panel-head">
          <h2>{{ t('Why nodes fail') }}</h2>
          <HelpButton topic="node-card#results" />
        </div>
        <p v-if="!causes.length" class="mut">{{ t('No failed checks in the latest results.') }}</p>
        <BarList v-else :items="causeBars" :fmt="v => tn(v, '{n} node', '{n} nodes')" tone="bad" />
      </section>
    </div>

    <section class="panel">
      <h2>{{ t('Active node over {n} days', { n: windowDays }) }}</h2>
      <p v-if="!card.activity.length" class="mut">{{ t('Nodes of this subscription were not active in any group over the period.') }}</p>
      <div v-else class="wrap" style="box-shadow: none">
        <table class="responsive-table">
          <thead><tr><th class="l">{{ t('Group') }}</th><th>{{ t('Share of time') }}</th><th>{{ t('Time') }}</th><th>{{ t('Activations') }}</th><th>{{ t('Emergency replacements') }}</th></tr></thead>
          <tbody>
            <tr v-for="a in card.activity" :key="a.group">
              <td class="l" :data-label="t('Group')"><b>{{ a.group }}</b></td>
              <td :data-label="t('Share of time')">{{ Math.round(a.share * 100) }}%</td>
              <td :data-label="t('Time')">{{ dur(a.seconds) }}</td>
              <td :data-label="t('Activations')">{{ a.activations }}</td>
              <td :data-label="t('Emergency replacements')" :class="a.emergencies ? 'bad' : ''">{{ a.emergencies }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </template>
</template>
<style scoped>
.head-right { display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap; }
</style>

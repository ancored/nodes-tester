<script setup>
// Спарклайн истории рейтинга. vals — массив [0..100].
import { computed } from 'vue'

const props = defineProps({
  vals: { type: Array, default: () => [] },
  width: { type: Number, default: 76 },
  height: { type: Number, default: 18 },
  area: { type: Boolean, default: false },
})

const d = computed(() => {
  const vals = props.vals
  if (!vals || vals.length < 2) return null
  const w = props.width, h = props.height, n = vals.length
  const padY = props.area ? 4 : 1
  const usableH = h - padY * 2
  const coords = vals.map((v, i) => [
    +(i * (w / (n - 1))).toFixed(1),
    +(padY + usableH * (1 - Math.max(0, Math.min(1, v / 100)))).toFixed(1),
  ])
  const pts = coords.map(([x, y]) => `${x},${y}`).join(' ')
  const areaPts = props.area ? `0,${h - padY} ${pts} ${w},${h - padY}` : ''
  const lastCoord = coords[n - 1]
  const last = vals[n - 1]
  const col = last >= 70 ? '--good' : last <= 20 ? '--bad' : '--accent'
  return { w, h, padY, midY: +(h / 2).toFixed(1), pts, areaPts, lastCoord, col }
})
</script>

<template>
  <svg
    v-if="d"
    :width="d.w"
    :height="d.h"
    :viewBox="`0 0 ${d.w} ${d.h}`"
    :style="area ? 'width: 100%; height: auto; display: block;' : null"
  >
    <template v-if="area">
      <line x1="0" :y1="d.padY" :x2="d.w" :y2="d.padY" stroke="var(--line-subtle)" stroke-dasharray="2 3" />
      <line x1="0" :y1="d.midY" :x2="d.w" :y2="d.midY" stroke="var(--line-subtle)" stroke-dasharray="2 3" />
      <line x1="0" :y1="d.h - d.padY" :x2="d.w" :y2="d.h - d.padY" stroke="var(--line-subtle)" />
      <polygon :points="d.areaPts" :fill="`var(${d.col})`" opacity="0.16" />
    </template>
    <polyline :points="d.pts" fill="none" :stroke="`var(${d.col})`" :stroke-width="area ? 2 : 1.5" stroke-linejoin="round" stroke-linecap="round" />
    <circle v-if="area" :cx="d.lastCoord[0]" :cy="d.lastCoord[1]" r="3" :fill="`var(${d.col})`" />
  </svg>
  <span v-else class="mut">–</span>
</template>

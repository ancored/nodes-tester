<script setup>
defineProps({
  name: { type: String, required: true },
  size: { type: [Number, String], default: 16 },
})
</script>
<template>
  <svg
    class="nav-icon"
    :width="size"
    :height="size"
    viewBox="0 0 16 16"
    fill="none"
    stroke="currentColor"
    stroke-width="1.5"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <template v-if="name === 'overview'">
      <rect x="2" y="2" width="5" height="5" rx="1" />
      <rect x="9" y="2" width="5" height="5" rx="1" />
      <rect x="2" y="9" width="5" height="5" rx="1" />
      <rect x="9" y="9" width="5" height="5" rx="1" />
    </template>
    <template v-else-if="name === 'nodes'">
      <circle cx="8" cy="3.5" r="1.8" />
      <circle cx="3.2" cy="12" r="1.8" />
      <circle cx="12.8" cy="12" r="1.8" />
      <path d="M6.8 5 4.2 10.4M9.2 5l2.6 5.4M5 12h6" />
    </template>
    <template v-else-if="name === 'subscriptions'">
      <rect x="2.2" y="3" width="11.6" height="3.6" rx="1" />
      <rect x="2.2" y="9.4" width="11.6" height="3.6" rx="1" />
      <path d="M5 4.8h.01M5 11.2h.01" stroke-width="2" />
    </template>
    <template v-else-if="name === 'pipeline'">
      <circle cx="3.2" cy="8" r="1.6" />
      <circle cx="8" cy="8" r="1.6" />
      <circle cx="12.8" cy="8" r="1.6" />
      <path d="M4.8 8h1.6M9.6 8h1.6" />
    </template>
    <template v-else-if="name === 'rules'">
      <path d="M8 1.8 13.2 4v3.8c0 3.3-2.2 5.4-5.2 6.4-3-1-5.2-3.1-5.2-6.4V4z" />
      <path d="M6 8l1.4 1.4L10.3 6.5" />
    </template>
    <template v-else-if="name === 'files'">
      <path d="M3.5 2h6l3 3v9h-9z" />
      <path d="M9.5 2v3h3M5.8 8.5h4.4M5.8 11h3" />
    </template>
    <template v-else-if="name === 'runs'">
      <path d="M2 8.5h2.5l1.6-4.5 2.4 7.5 1.8-4.5 1.2 1.5H14" />
    </template>
    <template v-else-if="name === 'switches'">
      <path d="M3 5h10M10.5 2.5 13 5l-2.5 2.5M13 11H3M5.5 8.5 3 11l2.5 2.5" />
    </template>
    <template v-else-if="name === 'traffic'">
      <path d="M3 13V9M6.5 13V5.5M10 13V7.5M13.5 13V3" />
    </template>
    <template v-else-if="name === 'settings'">
      <circle cx="8" cy="8" r="2.3" />
      <path d="M8 1.8v1.4M8 12.8v1.4M1.8 8h1.4M12.8 8h1.4M3.6 3.6l1 1M11.4 11.4l1 1M12.4 3.6l-1 1M4.6 11.4l-1 1" />
    </template>
    <template v-else-if="name === 'help'">
      <circle cx="8" cy="8" r="6" />
      <path d="M6.3 6.2a1.8 1.8 0 0 1 3.4.7c0 1.2-1.7 1.5-1.7 2.6M8 11.8h.01" />
    </template>
    <template v-else-if="name === 'external'">
      <path d="M6.5 3.5H3.5v9h9v-3M9.5 2.5h4v4M8 8l5.5-5.5" />
    </template>
    <template v-else-if="name === 'refresh'">
      <path d="M13.5 8a5.5 5.5 0 1 1-1.3-3.6M13.5 2.5v2.8h-2.8" />
    </template>
    <template v-else-if="name === 'sun'">
      <circle cx="8" cy="8" r="2.8" />
      <path d="M8 1.8v1.4M8 12.8v1.4M1.8 8h1.4M12.8 8h1.4M3.6 3.6l1 1M11.4 11.4l1 1M12.4 3.6l-1 1M4.6 11.4l-1 1" />
    </template>
    <template v-else-if="name === 'moon'">
      <path d="M13 9.5A5.4 5.4 0 0 1 6.5 3a5.5 5.5 0 1 0 6.5 6.5z" />
    </template>
    <template v-else-if="name === 'auto'">
      <circle cx="8" cy="8" r="5.5" />
      <path d="M8 2.5v11M8 5l3 3-3 3" />
    </template>
    <template v-else-if="name === 'copy'">
      <rect x="5.5" y="5.5" width="7.5" height="8" rx="1" />
      <path d="M3 10.5V3.5a1 1 0 0 1 1-1h6.5" />
    </template>
    <template v-else-if="name === 'check'">
      <path d="M3.2 8.2 6.5 11.5 12.8 4.8" />
    </template>
    <template v-else-if="name === 'qr'">
      <rect x="2.5" y="2.5" width="4.2" height="4.2" rx=".5" />
      <rect x="9.3" y="2.5" width="4.2" height="4.2" rx=".5" />
      <rect x="2.5" y="9.3" width="4.2" height="4.2" rx=".5" />
      <path d="M9.5 9.5h1.5v1.5H9.5zM12 11.5h1.5v2H12zM9.5 13h1.5" />
    </template>
    <template v-else-if="name === 'chevron'">
      <path d="M6 4l4 4-4 4" />
    </template>
    <template v-else-if="name === 'filter'">
      <path d="M2.5 3.5h11l-4.2 5v4l-2.6 1.2V8.5z" />
    </template>
    <template v-else-if="name === 'menu'">
      <path d="M2.5 4.5h11M2.5 8h11M2.5 11.5h11" />
    </template>
    <template v-else-if="name === 'lock'">
      <rect x="3.5" y="7" width="9" height="6.5" rx="1.2" />
      <path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" />
    </template>
    <template v-else-if="name === 'logout'">
      <path d="M6 2.8H3.5v10.4H6M10.5 5.2 13.5 8l-3 2.8M6 8h7.5" />
    </template>
    <template v-else-if="name === 'close'">
      <path d="M4 4l8 8M12 4l-8 8" />
    </template>
  </svg>
</template>
<style scoped>
.nav-icon { display: block; flex-shrink: 0; }
</style>

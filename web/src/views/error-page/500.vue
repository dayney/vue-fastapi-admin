<template>
  <ErrorPageView
    status-code="500"
    icon="custom:server-error"
    title-key="views.errors.title500"
    desc-key="views.errors.desc500"
  />
</template>

<script setup lang="ts">
import ErrorPageView from './ErrorPageView.vue'
</script>

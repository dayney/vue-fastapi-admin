<template>
  <ErrorPageView
    status-code="404"
    icon="custom:not-found"
    title-key="views.errors.title404"
    desc-key="views.errors.desc404"
  />
</template>

<script setup lang="ts">
import ErrorPageView from './ErrorPageView.vue'
</script>

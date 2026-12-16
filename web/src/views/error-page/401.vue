<template>
  <ErrorPageView
    status-code="401"
    icon="custom:unauthorized"
    title-key="views.errors.title401"
    desc-key="views.errors.desc401"
  />
</template>

<script setup lang="ts">
import ErrorPageView from './ErrorPageView.vue'
</script>

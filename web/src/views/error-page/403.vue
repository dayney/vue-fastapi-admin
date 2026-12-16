<template>
  <ErrorPageView
    status-code="403"
    icon="custom:forbidden"
    title-key="views.errors.title403"
    desc-key="views.errors.desc403"
  />
</template>

<script setup lang="ts">
import ErrorPageView from './ErrorPageView.vue'
</script>

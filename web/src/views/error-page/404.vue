<template>
  <ErrorPageView
    status-code="404"
    icon="custom:not-found"
    title-key="页面不存在"
    desc-key="抱歉，您访问的页面不存在或已被移除。"
  />
</template>

<script setup lang="ts">
import ErrorPageView from './ErrorPageView.vue'
</script>

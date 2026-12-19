<template>
  <ErrorPageView
    status-code="401"
    icon="custom:unauthorized"
    title-key="未授权访问"
    desc-key="当前会话凭证无效或已过期，请重新登录后再试。"
  />
</template>

<script setup lang="ts">
import ErrorPageView from './ErrorPageView.vue'
</script>

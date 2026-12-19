<template>
  <ErrorPageView
    status-code="500"
    icon="custom:server-error"
    title-key="服务器错误"
    desc-key="服务端处理请求时发生异常，请稍后再试。"
  />
</template>

<script setup lang="ts">
import ErrorPageView from './ErrorPageView.vue'
</script>

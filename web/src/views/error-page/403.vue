<template>
  <ErrorPageView
    status-code="403"
    icon="custom:forbidden"
    title-key="无权访问"
    desc-key="抱歉，您没有访问该页面的权限，请联系管理员分配角色权限。"
  />
</template>

<script setup lang="ts">
import ErrorPageView from './ErrorPageView.vue'
</script>

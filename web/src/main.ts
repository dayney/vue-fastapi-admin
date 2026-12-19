import '@/styles/main.css'
// ⚠️ [Bug Fix] 显式引入手动调用的 Element Plus 函数式组件样式
// 原因：feedback.ts / CrudTable.vue 等通过 `from 'element-plus'` 手动导入 ElMessage/ElMessageBox/ElNotification/ElLoading，
// 绕过了 unplugin-auto-import 的样式自动注入，导致生产/开发环境中这些元素缺失 CSS 并被 `body { overflow: hidden }` 裁出视口，用户完全看不到 Toast 与弹窗反馈
// 修复：在入口处统一引入对应样式，确保全站提示与 Loading 蒙层正常渲染
import 'element-plus/es/components/loading/style/css'
import 'element-plus/es/components/message/style/css'
import 'element-plus/es/components/message-box/style/css'
import 'element-plus/es/components/notification/style/css'

import { createApp } from 'vue'
import { registerUnauthorizedHandler } from '@/api/request'
import { setupDirectives } from '@/directives/permission'
import { i18n } from '@/i18n'
import { setupRouter } from '@/router'
import { setupStore, useUserStore } from '@/stores'
import { cleanupLegacyStorage } from '@/utils/storage'
import App from './App.vue'

async function bootstrap(): Promise<void> {
  cleanupLegacyStorage()

  const app = createApp(App)
  setupStore(app)

  const userStore = useUserStore()
  registerUnauthorizedHandler(() => userStore.logout())

  app.use(i18n)
  setupDirectives(app)
  await setupRouter(app)

  app.mount('#app')
}

void bootstrap()

import '@/styles/main.css'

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

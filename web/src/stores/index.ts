import type { App } from 'vue'
import { createPinia } from 'pinia'

export const pinia = createPinia()

export function setupStore(app: App): void {
  app.use(pinia)
}

export * from './app'
export * from './user'
export * from './permission'
export * from './tags'
export * from './dict'
export * from './site'

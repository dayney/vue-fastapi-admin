import type { Directive } from 'vue'

declare module 'vue' {
  export interface GlobalDirectives {
    vPermission: Directive<HTMLElement, string | string[]>
  }
}

export {}

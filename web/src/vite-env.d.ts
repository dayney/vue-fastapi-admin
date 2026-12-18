/// <reference types="vite/client" />
/// <reference types="unplugin-icons/types/vue" />

interface ImportMetaEnv {
  readonly VITE_TITLE: string
  readonly VITE_PORT: string
  readonly VITE_PUBLIC_PATH: string
  readonly VITE_USE_PROXY: string
  readonly VITE_BASE_API: string
  readonly VITE_USE_HASH?: string
  readonly VITE_ANALYZE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

declare const __APP_BUILD_VERSION__: string

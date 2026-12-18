import { fileURLToPath, URL } from 'node:url'
import { defineConfig, loadEnv, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'
import AutoImport from 'unplugin-auto-import/vite'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
import Icons from 'unplugin-icons/vite'
import IconsResolver from 'unplugin-icons/resolver'
import { FileSystemIconLoader } from 'unplugin-icons/loaders'
import { visualizer } from 'rollup-plugin-visualizer'

function createVersionManifestPlugin(version: string, buildTime: string): Plugin {
  return {
    name: 'app-version-manifest',
    apply: 'build',
    generateBundle() {
      this.emitFile({
        type: 'asset',
        fileName: 'version.json',
        source: JSON.stringify({ version, buildTime }, null, 2),
      })
    },
  }
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const srcDir = fileURLToPath(new URL('./src', import.meta.url))
  const customSvgDir = fileURLToPath(new URL('./src/assets/svg', import.meta.url))
  const port = Number(env.VITE_PORT) || 3100
  const baseApi = env.VITE_BASE_API || '/api/v1'
  const useProxy = env.VITE_USE_PROXY === 'true'
  const analyze = env.VITE_ANALYZE === 'true'
  const buildTime = new Date().toISOString()
  const buildVersion = String(Date.now())

  return {
    base: env.VITE_PUBLIC_PATH || '/',
    define: {
      __APP_BUILD_VERSION__: JSON.stringify(buildVersion),
    },
    resolve: {
      alias: {
        '@': srcDir,
      },
    },
    optimizeDeps: {
      include: [
        'axios',
        'dayjs',
        'nprogress',
        '@iconify/vue',
        '@vueuse/core',
        'element-plus/es',
        'element-plus/es/locale/lang/zh-cn',
        'element-plus/es/locale/lang/en',
        'element-plus/es/components/avatar/style/css',
        'element-plus/es/components/breadcrumb/style/css',
        'element-plus/es/components/breadcrumb-item/style/css',
        'element-plus/es/components/button/style/css',
        'element-plus/es/components/checkbox/style/css',
        'element-plus/es/components/checkbox-group/style/css',
        'element-plus/es/components/config-provider/style/css',
        'element-plus/es/components/date-picker/style/css',
        'element-plus/es/components/dialog/style/css',
        'element-plus/es/components/drawer/style/css',
        'element-plus/es/components/dropdown/style/css',
        'element-plus/es/components/dropdown-item/style/css',
        'element-plus/es/components/dropdown-menu/style/css',
        'element-plus/es/components/empty/style/css',
        'element-plus/es/components/form/style/css',
        'element-plus/es/components/form-item/style/css',
        'element-plus/es/components/input/style/css',
        'element-plus/es/components/input-number/style/css',
        'element-plus/es/components/loading/style/css',
        'element-plus/es/components/menu/style/css',
        'element-plus/es/components/menu-item/style/css',
        'element-plus/es/components/message/style/css',
        'element-plus/es/components/message-box/style/css',
        'element-plus/es/components/notification/style/css',
        'element-plus/es/components/option/style/css',
        'element-plus/es/components/pagination/style/css',
        'element-plus/es/components/popconfirm/style/css',
        'element-plus/es/components/popover/style/css',
        'element-plus/es/components/radio/style/css',
        'element-plus/es/components/radio-group/style/css',
        'element-plus/es/components/scrollbar/style/css',
        'element-plus/es/components/select/style/css',
        'element-plus/es/components/sub-menu/style/css',
        'element-plus/es/components/switch/style/css',
        'element-plus/es/components/tab-pane/style/css',
        'element-plus/es/components/table/style/css',
        'element-plus/es/components/table-column/style/css',
        'element-plus/es/components/tabs/style/css',
        'element-plus/es/components/tag/style/css',
        'element-plus/es/components/tooltip/style/css',
        'element-plus/es/components/tree/style/css',
        'element-plus/es/components/tree-select/style/css',
      ],
    },
    plugins: [
      vue(),
      tailwindcss(),
      AutoImport({
        imports: ['vue', 'vue-router', 'pinia', 'vue-i18n'],
        resolvers: [ElementPlusResolver()],
        dts: 'src/types/auto-imports.d.ts',
      }),
      Components({
        resolvers: [
          ElementPlusResolver({ importStyle: 'css' }),
          IconsResolver({
            customCollections: ['custom'],
            prefix: 'icon',
          }),
        ],
        dts: 'src/types/components.d.ts',
      }),
      Icons({
        compiler: 'vue3',
        customCollections: {
          custom: FileSystemIconLoader(customSvgDir),
        },
        scale: 1,
        defaultClass: 'inline-block',
      }),
      createVersionManifestPlugin(buildVersion, buildTime),
      ...(analyze
        ? [
            visualizer({
              open: false,
              gzipSize: true,
              brotliSize: true,
            }),
          ]
        : []),
    ],
    server: {
      host: '0.0.0.0',
      port,
      open: false,
      proxy: useProxy
        ? {
            [baseApi]: {
              target: 'http://127.0.0.1:9999',
              changeOrigin: true,
            },
          }
        : undefined,
    },
    build: {
      target: 'es2022',
      outDir: 'dist',
      reportCompressedSize: false,
      chunkSizeWarningLimit: 1024,
    },
  }
})

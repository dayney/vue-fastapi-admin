import { defineConfigWithVueTs, vueTsConfigs } from '@vue/eslint-config-typescript'
import pluginVue from 'eslint-plugin-vue'

const FORBIDDEN_GLOBAL_IMPORTS = [
  {
    name: '@element-plus/icons-vue',
    message: '项目图标统一通过 @/components/icon/AppIcon.vue 与 @iconify/vue 渲染，禁止引入 @element-plus/icons-vue。',
  },
]

const FORBIDDEN_FEEDBACK_IMPORT = {
  name: 'element-plus',
  importNames: ['ElMessage', 'ElMessageBox', 'ElNotification'],
  message: '业务层禁止直接导入 Element Plus 反馈 API，请统一使用 @/utils/feedback。',
}

export default defineConfigWithVueTs(
  {
    name: 'app/files-to-lint',
    files: ['**/*.{ts,mts,tsx,vue}'],
  },
  {
    name: 'app/files-to-ignore',
    ignores: ['**/dist/**', '**/node_modules/**', 'src/types/auto-imports.d.ts', 'src/types/components.d.ts'],
  },
  pluginVue.configs['flat/recommended'],
  vueTsConfigs.recommended,
  {
    name: 'app/base-rules',
    rules: {
      'vue/multi-word-component-names': 'off',
      'vue/max-attributes-per-line': 'off',
      'vue/singleline-html-element-content-newline': 'off',
      'vue/html-self-closing': 'off',
      'vue/block-lang': [
        'error',
        {
          script: { lang: 'ts' },
          style: { allowNoLang: true },
        },
      ],
      '@typescript-eslint/no-unused-vars': [
        'error',
        { argsIgnorePattern: '^_', varsIgnorePattern: '^_' },
      ],
      'no-restricted-imports': ['error', { paths: FORBIDDEN_GLOBAL_IMPORTS }],
      'no-restricted-syntax': [
        'error',
        {
          selector: 'MemberExpression[object.name="window"][property.name=/^\\$(message|dialog|notification|loadingBar)$/]',
          message: '禁止访问全局 window.$* 反馈挂载，请统一使用 @/utils/feedback。',
        },
      ],
    },
  },
  {
    name: 'app/business-feedback-guard',
    files: ['src/layout/**/*.{ts,vue}', 'src/composables/**/*.{ts,vue}'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          paths: [...FORBIDDEN_GLOBAL_IMPORTS, FORBIDDEN_FEEDBACK_IMPORT],
        },
      ],
    },
  },
  {
    name: 'app/views-import-guard',
    files: ['src/views/**/*.{ts,vue}'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          paths: [
            ...FORBIDDEN_GLOBAL_IMPORTS,
            FORBIDDEN_FEEDBACK_IMPORT,
            {
              name: 'axios',
              message: '业务视图禁止直接导入 axios，请统一调用 @/api 下封装的接口模块。',
            },
          ],
        },
      ],
    },
  },
  {
    name: 'app/layout-template-guard',
    files: ['src/layout/**/*.vue'],
    rules: {
      'vue/no-restricted-html-elements': [
        'error',
        {
          element: ['el-tree-select', 'ElTreeSelect'],
          message: '布局组件禁止直接使用 el-tree-select（strictTemplates 类型缺失），请使用 @/components/form/AppTreeSelect.vue。',
        },
      ],
    },
  },
  {
    name: 'app/views-template-guard',
    files: ['src/views/**/*.vue'],
    rules: {
      'vue/no-restricted-html-elements': [
        'error',
        {
          element: ['el-tree-select', 'ElTreeSelect'],
          message: '业务页面禁止直接使用 el-tree-select（strictTemplates 类型缺失），请使用 @/components/form/AppTreeSelect.vue。',
        },
        {
          element: 'table',
          message: '业务页面禁止手写原生 <table>，请使用 @/components/crud/CrudTable.vue 或 Element Plus <el-table>。',
        },
        {
          element: 'input',
          message: '业务页面禁止手写原生 <input>，请使用 Element Plus <el-input> / <el-input-number> / <el-upload>。',
        },
        {
          element: 'select',
          message: '业务页面禁止手写原生 <select>，请使用 Element Plus <el-select> 或 @/components/form/AppTreeSelect.vue。',
        },
        {
          element: 'textarea',
          message: '业务页面禁止手写原生 <textarea>，请使用 <el-input type="textarea" />。',
        },
        {
          element: 'dialog',
          message: '业务页面禁止手写原生 <dialog>，请使用 @/components/crud/CrudDialog.vue 或 Element Plus <el-dialog>。',
        },
      ],
    },
  },
)

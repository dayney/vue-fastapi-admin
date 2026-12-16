<template>
  <div
    class="relative flex min-h-full w-full items-center justify-center bg-canvas bg-cover bg-center p-4"
    :style="{ backgroundImage: `url(${loginBg})` }"
  >
    <!-- 背景暗化蒙层，使用语义阴影变量保证明暗模式下对比度清晰 -->
    <div class="pointer-events-none absolute inset-0 bg-canvas/70 backdrop-blur-sm" />

    <!-- 右上角主题与语言快捷切换 -->
    <div class="absolute top-4 right-4 z-10 flex items-center gap-2">
      <el-dropdown trigger="click" @command="handleLocaleChange">
        <button
          type="button"
          class="flex h-9 items-center gap-1.5 rounded-lg border border-default bg-surface/90 px-3 text-caption font-medium text-fg shadow-card backdrop-blur transition-colors hover:bg-subtle"
        >
          <AppIcon icon="mdi:translate" size="sm" />
          <span>{{ appStore.locale === 'zh-CN' ? '中文' : 'EN' }}</span>
        </button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item
              v-for="item in LOCALE_OPTIONS"
              :key="item.value"
              :command="item.value"
            >
              {{ t(item.labelKey) }}
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>

      <button
        type="button"
        class="flex h-9 w-9 items-center justify-center rounded-lg border border-default bg-surface/90 text-fg shadow-card backdrop-blur transition-colors hover:bg-subtle"
        :title="t('layout.toggleTheme')"
        @click="appStore.toggleDark()"
      >
        <AppIcon
          :icon="appStore.isDark ? 'mdi:white-balance-sunny' : 'mdi:moon-waning-crescent'"
          size="md"
        />
      </button>
    </div>

    <!-- 登录主卡片 -->
    <div class="relative z-10 grid w-full max-w-4xl overflow-hidden rounded-2xl border border-default bg-surface shadow-elevated md:grid-cols-2">
      <!-- 左侧视觉区 -->
      <div class="hidden flex-col justify-between border-r border-default bg-primary-soft p-8 md:flex">
        <div class="flex items-center gap-3">
          <AppIcon icon="custom:logo" size="xl" class="text-primary" />
          <span class="text-heading font-bold text-fg">{{ appTitle }}</span>
        </div>

        <div class="my-6 flex items-center justify-center">
          <AppIcon icon="custom:front-page" size="illustration" class="h-64 w-64 text-primary" />
        </div>

        <p class="text-body leading-relaxed text-fg-secondary">
          {{ t('views.login.subtitle') }}
        </p>
      </div>

      <!-- 右侧表单区 -->
      <div class="flex flex-col justify-center p-8 sm:p-10">
        <div class="mb-6 flex items-center gap-3 md:hidden">
          <AppIcon icon="custom:logo" size="xl" class="text-primary" />
          <span class="text-heading font-bold text-fg">{{ appTitle }}</span>
        </div>

        <h1 class="text-display font-bold text-fg">{{ t('views.login.loginBtn') }}</h1>
        <p class="mt-1.5 text-body text-fg-secondary">{{ t('views.login.welcomeBack') }}</p>

        <div @keyup.enter="handleLogin">
          <el-form
            ref="formRef"
            :model="formModel"
            :rules="rules"
            size="large"
            class="mt-7 space-y-5"
          >
            <el-form-item prop="username">
              <el-input
                v-model="formModel.username"
                :placeholder="t('views.login.usernamePlaceholder')"
                maxlength="32"
                clearable
              >
                <template #prefix>
                  <AppIcon icon="mdi:account-outline" size="md" class="text-fg-muted" />
                </template>
              </el-input>
            </el-form-item>

            <el-form-item prop="password">
              <el-input
                v-model="formModel.password"
                type="password"
                show-password
                :placeholder="t('views.login.passwordPlaceholder')"
                maxlength="32"
              >
                <template #prefix>
                  <AppIcon icon="mdi:lock-outline" size="md" class="text-fg-muted" />
                </template>
              </el-input>
            </el-form-item>

            <el-button
              type="primary"
              :loading="loading"
              class="mt-2 w-full"
              @click="handleLogin"
            >
              {{ t('views.login.loginBtn') }}
            </el-button>
          </el-form>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { FormInstance, FormRules } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { authApi } from '@/api'
import loginBg from '@/assets/images/login_bg.webp'
import AppIcon from '@/components/icon/AppIcon.vue'
import { LOCALE_OPTIONS, type SupportedLocale } from '@/i18n'
import { addDynamicRoutes } from '@/router'
import { useAppStore } from '@/stores'
import { setRefreshToken, setToken } from '@/utils/auth'
import { feedback } from '@/utils/feedback'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const appStore = useAppStore()
const appTitle = import.meta.env.VITE_TITLE || 'Vue FastAPI Admin'

const formRef = ref<FormInstance | null>(null)
const loading = ref(false)
const formModel = reactive({
  username: '',
  password: '',
})

const rules = computed<FormRules>(() => ({
  username: [{ required: true, message: t('views.login.usernameRequired'), trigger: 'blur' }],
  password: [{ required: true, message: t('views.login.passwordRequired'), trigger: 'blur' }],
}))

function handleLocaleChange(val: SupportedLocale): void {
  appStore.setLocale(val)
}

async function handleLogin(): Promise<void> {
  const formEl = formRef.value
  if (!formEl) return
  const valid = await formEl
    .validate()
    .then(() => true)
    .catch(() => false)
  if (!valid) return

  loading.value = true
  try {
    const res = await authApi.login({
      username: formModel.username.trim(),
      password: formModel.password,
    })
    setToken(res.data.access_token)
    setRefreshToken(res.data.refresh_token)
    await addDynamicRoutes()
    feedback.message.success(res.msg || t('views.login.loginSuccess'))

    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
    if (redirect && redirect !== '/login') {
      const restQuery = { ...route.query }
      delete restQuery.redirect
      await router.replace({ path: redirect, query: restQuery })
    } else {
      await router.replace('/')
    }
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div
    class="relative flex min-h-full w-full items-center justify-center bg-canvas bg-cover bg-center p-4"
    :style="{ backgroundImage: `url(${backgroundImageUrl})` }"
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
    <div class="relative z-10 flex w-full max-w-4xl flex-col">
      <div class="grid w-full overflow-hidden rounded-2xl border border-default bg-surface shadow-elevated md:grid-cols-2">
        <!-- 左侧视觉区 -->
        <div class="hidden flex-col justify-between border-r border-default bg-primary-soft p-8 md:flex">
          <div class="flex items-center gap-3">
            <img
              v-if="activeLogo"
              :src="activeLogo"
              :alt="siteConfig.name"
              class="h-9 w-9 rounded-lg object-contain"
            />
            <AppIcon v-else icon="custom:logo" size="xl" class="text-primary" />
            <span class="text-heading font-bold text-fg">{{ siteConfig.name }}</span>
          </div>

          <div class="my-6 flex items-center justify-center">
            <AppIcon icon="custom:front-page" size="illustration" class="h-64 w-64 text-primary" />
          </div>

          <p class="text-body leading-relaxed text-fg-secondary">
            {{ siteConfig.slogan || t('views.login.subtitle') }}
          </p>
        </div>

        <!-- 右侧表单区 -->
        <div class="flex flex-col justify-center p-8 sm:p-10">
          <div class="mb-6 flex items-center gap-3 md:hidden">
            <img
              v-if="activeLogo"
              :src="activeLogo"
              :alt="siteConfig.name"
              class="h-8 w-8 rounded-lg object-contain"
            />
            <AppIcon v-else icon="custom:logo" size="xl" class="text-primary" />
            <span class="text-heading font-bold text-fg">{{ siteConfig.name }}</span>
          </div>

          <h1 class="text-display font-bold text-fg">{{ t('views.login.loginBtn') }}</h1>
          <p class="mt-1.5 text-body text-fg-secondary">
            {{ siteConfig.loginWelcome || t('views.login.welcomeBack') }}
          </p>

          <el-alert
            v-if="siteConfig.maintenanceMode"
            type="warning"
            :closable="false"
            show-icon
            :title="t('views.login.maintenanceTip')"
            class="mt-4"
          />

          <div @keyup.enter="handleLogin">
            <el-form
              ref="formRef"
              :model="formModel"
              :rules="rules"
              size="large"
              class="mt-6 space-y-5"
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

              <el-form-item v-if="captchaRequired" prop="captcha_code">
                <div class="flex w-full items-center gap-3">
                  <el-input
                    v-model="formModel.captcha_code"
                    :placeholder="t('views.login.captchaPlaceholder')"
                    maxlength="8"
                    clearable
                    class="flex-1"
                  >
                    <template #prefix>
                      <AppIcon icon="mdi:shield-check-outline" size="md" class="text-fg-muted" />
                    </template>
                  </el-input>
                  <button
                    type="button"
                    class="flex h-10 w-32 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-default bg-subtle transition-opacity hover:opacity-85"
                    :title="t('views.login.captchaRefreshTip')"
                    @click="loadCaptcha"
                  >
                    <img
                      v-if="captchaSvg"
                      :src="captchaSvg"
                      :alt="t('views.login.captchaPlaceholder')"
                      class="h-full w-full object-contain"
                    />
                    <AppIcon v-else icon="svg-spinners:ring-resize" size="md" class="text-fg-muted" />
                  </button>
                </div>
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

      <div
        v-if="footerMetaItems.length > 0 || siteConfig.userAgreement || siteConfig.privacyPolicy"
        class="mt-4 flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-center text-caption text-fg-muted"
      >
        <span v-for="(item, idx) in footerMetaItems" :key="idx">{{ item }}</span>
        <button
          v-if="siteConfig.userAgreement"
          type="button"
          class="text-caption text-fg-secondary transition-colors hover:text-primary hover:underline"
          @click="openLegalDialog('agreement')"
        >
          {{ t('views.login.userAgreement') }}
        </button>
        <button
          v-if="siteConfig.privacyPolicy"
          type="button"
          class="text-caption text-fg-secondary transition-colors hover:text-primary hover:underline"
          @click="openLegalDialog('privacy')"
        >
          {{ t('views.login.privacyPolicy') }}
        </button>
      </div>
    </div>

    <!-- 用户协议 / 隐私政策查看弹窗 -->
    <el-dialog
      v-model="legalDialogVisible"
      :title="legalDialogTitle"
      width="620px"
      align-center
    >
      <div class="app-scroll max-h-96 rounded-xl border border-default bg-subtle p-4 text-body leading-relaxed whitespace-pre-wrap text-fg">
        {{ legalDialogContent }}
      </div>
      <template #footer>
        <el-button type="primary" @click="legalDialogVisible = false">
          {{ t('common.close') }}
        </el-button>
      </template>
    </el-dialog>

    <!-- 首次登录强制改密弹窗 -->
    <el-dialog
      v-model="forcePwdVisible"
      :title="t('views.login.forceChangePwdTitle')"
      width="460px"
      :close-on-click-modal="false"
      :close-on-press-escape="false"
      :show-close="false"
      align-center
    >
      <el-alert
        type="warning"
        :closable="false"
        show-icon
        :title="t('views.login.forceChangePwdTip')"
        class="mb-4"
      />

      <el-form
        ref="forcePwdFormRef"
        :model="forcePwdForm"
        :rules="forcePwdRules"
        label-width="110px"
      >
        <el-form-item :label="t('views.login.oldPassword')" prop="old_password">
          <el-input
            v-model="forcePwdForm.old_password"
            type="password"
            show-password
            :placeholder="t('views.login.oldPasswordPlaceholder')"
          />
        </el-form-item>

        <el-form-item :label="t('views.login.newPassword')" prop="new_password">
          <el-input
            v-model="forcePwdForm.new_password"
            type="password"
            show-password
            :placeholder="t('views.login.newPasswordPlaceholder')"
          />
        </el-form-item>

        <el-form-item :label="t('views.login.confirmPassword')" prop="confirm_password">
          <el-input
            v-model="forcePwdForm.confirm_password"
            type="password"
            show-password
            :placeholder="t('views.login.confirmPasswordPlaceholder')"
          />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button
          type="primary"
          :loading="forcePwdLoading"
          class="w-full"
          @click="handleForceChangePassword"
        >
          {{ t('views.login.forceChangePwdSubmit') }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { FormInstance, FormRules } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { authApi } from '@/api/auth'
import defaultLoginBg from '@/assets/images/login_bg.webp'
import AppIcon from '@/components/icon/AppIcon.vue'
import { LOCALE_OPTIONS, type SupportedLocale } from '@/i18n'
import { addDynamicRoutes } from '@/router'
import { useAppStore } from '@/stores'
import { useDictStore } from '@/stores/dict'
import { useSiteStore } from '@/stores/site'
import { setRefreshToken, setToken } from '@/utils/auth'
import { feedback } from '@/utils/feedback'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const appStore = useAppStore()
const siteStore = useSiteStore()
const dictStore = useDictStore()

const siteConfig = computed(() => siteStore.siteConfig)
const backgroundImageUrl = computed(() => siteConfig.value.loginBg || defaultLoginBg)
const activeLogo = computed(() =>
  appStore.isDark ? siteConfig.value.logoDark || siteConfig.value.logo : siteConfig.value.logo,
)
const footerMetaItems = computed(() =>
  [
    siteConfig.value.copyright,
    siteConfig.value.icpNumber,
    siteConfig.value.policeNumber,
    siteConfig.value.supportContact,
  ].filter(Boolean),
)

type LegalDocType = 'agreement' | 'privacy'
const legalDialogVisible = ref(false)
const legalDialogType = ref<LegalDocType>('agreement')

const legalDialogTitle = computed(() =>
  legalDialogType.value === 'agreement'
    ? t('views.login.agreementDialogTitle')
    : t('views.login.privacyDialogTitle'),
)

const legalDialogContent = computed(() =>
  legalDialogType.value === 'agreement'
    ? siteConfig.value.userAgreement
    : siteConfig.value.privacyPolicy,
)

function openLegalDialog(type: LegalDocType): void {
  legalDialogType.value = type
  legalDialogVisible.value = true
}

const formRef = ref<FormInstance | null>(null)
const loading = ref(false)
const captchaEnabledByApi = ref(false)
const captchaId = ref('')
const captchaSvg = ref('')

const captchaRequired = computed(
  () => siteConfig.value.captchaEnabled || captchaEnabledByApi.value,
)

const formModel = reactive({
  username: '',
  password: '',
  captcha_code: '',
})

const rules = computed<FormRules>(() => ({
  username: [{ required: true, message: t('views.login.usernameRequired'), trigger: 'blur' }],
  password: [{ required: true, message: t('views.login.passwordRequired'), trigger: 'blur' }],
  captcha_code: captchaRequired.value
    ? [{ required: true, message: t('views.login.captchaRequired'), trigger: 'blur' }]
    : [],
}))

const forcePwdVisible = ref(false)
const forcePwdLoading = ref(false)
const forcePwdFormRef = ref<FormInstance | null>(null)
const forcePwdForm = reactive({
  old_password: '',
  new_password: '',
  confirm_password: '',
})

const forcePwdRules = computed<FormRules>(() => ({
  old_password: [{ required: true, message: t('views.login.oldPasswordRequired'), trigger: 'blur' }],
  new_password: [{ required: true, message: t('views.login.newPasswordRequired'), trigger: 'blur' }],
  confirm_password: [
    { required: true, message: t('views.login.confirmPasswordRequired'), trigger: 'blur' },
    {
      trigger: ['blur', 'change'],
      validator: (_rule, value: string, callback) => {
        if (value !== forcePwdForm.new_password) {
          callback(new Error(t('views.login.passwordMismatch')))
          return
        }
        callback()
      },
    },
  ],
}))

function handleLocaleChange(val: SupportedLocale): void {
  appStore.setLocale(val)
}

async function loadCaptcha(): Promise<void> {
  try {
    const res = await authApi.getCaptcha()
    captchaEnabledByApi.value = res.data.enabled
    captchaId.value = res.data.captcha_id
    captchaSvg.value = res.data.svg
  } catch {
    captchaId.value = ''
    captchaSvg.value = ''
  }
}

async function enterSystem(): Promise<void> {
  await addDynamicRoutes()
  void dictStore.loadAllDicts().catch(() => undefined)
  const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
  if (redirect && redirect !== '/login') {
    const restQuery = { ...route.query }
    delete restQuery.redirect
    await router.replace({ path: redirect, query: restQuery })
  } else {
    await router.replace('/')
  }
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
      captcha_id: captchaRequired.value ? captchaId.value : undefined,
      captcha_code: captchaRequired.value ? formModel.captcha_code.trim() : undefined,
    })
    setToken(res.data.access_token)
    setRefreshToken(res.data.refresh_token)

    if (res.data.must_change_password === true) {
      forcePwdForm.old_password = formModel.password
      forcePwdForm.new_password = ''
      forcePwdForm.confirm_password = ''
      forcePwdVisible.value = true
      return
    }

    feedback.message.success(res.msg || t('views.login.loginSuccess'))
    await enterSystem()
  } catch {
    if (captchaRequired.value) {
      formModel.captcha_code = ''
      await loadCaptcha()
    }
  } finally {
    loading.value = false
  }
}

async function handleForceChangePassword(): Promise<void> {
  const formEl = forcePwdFormRef.value
  if (!formEl) return
  const valid = await formEl
    .validate()
    .then(() => true)
    .catch(() => false)
  if (!valid) return

  forcePwdLoading.value = true
  try {
    await authApi.forceChangePassword({
      old_password: forcePwdForm.old_password,
      new_password: forcePwdForm.new_password,
    })
    feedback.message.success(t('views.login.forceChangePwdSuccess'))
    forcePwdVisible.value = false
    await enterSystem()
  } finally {
    forcePwdLoading.value = false
  }
}

onMounted(async () => {
  await siteStore.loadPublicSiteConfig().catch(() => undefined)
  await loadCaptcha()
})
</script>

<template>
  <PageContainer :title="t('views.site.title')">
    <template #action>
      <el-button :loading="loading" @click="loadSiteConfigs">
        <AppIcon icon="material-symbols:refresh" size="sm" class="mr-1.5" />
        {{ t('views.site.reloadBtn') }}
      </el-button>
      <el-button
        v-permission="'system:site:update'"
        type="primary"
        :loading="saving"
        :disabled="loading"
        @click="handleSave"
      >
        <AppIcon icon="material-symbols:save-outline" size="sm" class="mr-1.5" />
        {{ t('views.site.saveBtn') }}
      </el-button>
    </template>

    <div v-loading="loading" class="app-scroll h-full pb-6">
      <el-form
        ref="formRef"
        :model="siteForm"
        :rules="formRules"
        label-width="140px"
        :disabled="!canUpdate"
        class="mx-auto flex max-w-5xl flex-col gap-5"
      >
        <section
          v-for="section in SITE_SECTIONS"
          :key="section.key"
          class="rounded-xl border border-default bg-surface p-6 shadow-card"
        >
          <div class="mb-5 flex items-start gap-3 border-b border-border-subtle pb-4">
            <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-primary-soft text-primary">
              <AppIcon :icon="section.icon" size="lg" />
            </div>
            <div>
              <h2 class="text-subtitle font-semibold text-fg">{{ t(section.titleKey) }}</h2>
              <p class="mt-0.5 text-caption text-fg-secondary">{{ t(section.descKey) }}</p>
            </div>
          </div>

          <template v-if="section.key === 'brand'">
            <div class="grid grid-cols-1 gap-x-6 md:grid-cols-2">
              <el-form-item :label="t('views.site.siteName')" prop="name">
                <el-input
                  v-model="siteForm.name"
                  clearable
                  :placeholder="t('views.site.siteNamePlaceholder')"
                />
              </el-form-item>
              <el-form-item :label="t('views.site.shortName')" prop="shortName">
                <el-input
                  v-model="siteForm.shortName"
                  clearable
                  :placeholder="t('views.site.shortNamePlaceholder')"
                />
              </el-form-item>
            </div>

            <el-form-item :label="t('views.site.slogan')" prop="slogan">
              <el-input
                v-model="siteForm.slogan"
                clearable
                :placeholder="t('views.site.sloganPlaceholder')"
              />
            </el-form-item>

            <el-form-item :label="t('views.site.description')" prop="description">
              <el-input
                v-model="siteForm.description"
                type="textarea"
                :rows="3"
                :placeholder="t('views.site.descriptionPlaceholder')"
              />
            </el-form-item>

            <el-form-item :label="t('views.site.copyright')" prop="copyright">
              <el-input
                v-model="siteForm.copyright"
                clearable
                :placeholder="t('views.site.copyrightPlaceholder')"
              />
            </el-form-item>

            <div class="grid grid-cols-1 gap-x-6 md:grid-cols-2">
              <el-form-item :label="t('views.site.loginWelcome')" prop="loginWelcome">
                <el-input
                  v-model="siteForm.loginWelcome"
                  clearable
                  :placeholder="t('views.site.loginWelcomePlaceholder')"
                />
              </el-form-item>
              <el-form-item :label="t('views.site.supportContact')" prop="supportContact">
                <el-input
                  v-model="siteForm.supportContact"
                  clearable
                  :placeholder="t('views.site.supportContactPlaceholder')"
                />
              </el-form-item>
            </div>

            <div class="grid grid-cols-1 gap-x-6 md:grid-cols-2">
              <el-form-item :label="t('views.site.defaultLocale')" prop="defaultLocale">
                <el-select v-model="siteForm.defaultLocale" class="w-full">
                  <el-option
                    v-for="item in LOCALE_OPTIONS"
                    :key="item.value"
                    :label="t(item.labelKey)"
                    :value="item.value"
                  />
                </el-select>
              </el-form-item>
              <el-form-item :label="t('views.site.defaultDark')" prop="defaultDark">
                <div class="flex flex-wrap items-center gap-3">
                  <el-switch
                    :model-value="siteForm.defaultDark"
                    @change="(val) => (siteForm.defaultDark = Boolean(val))"
                  />
                  <span class="text-caption text-fg-secondary">{{ t('views.site.defaultDarkTip') }}</span>
                </div>
              </el-form-item>
            </div>

            <div class="grid grid-cols-1 gap-x-6 md:grid-cols-2">
              <el-form-item
                v-for="imgField in BRAND_IMAGE_FIELDS"
                :key="imgField.prop"
                :label="t(imgField.labelKey)"
                :prop="imgField.prop"
              >
                <div class="flex flex-col gap-1.5">
                  <ImageUpload
                    :model-value="siteForm[imgField.prop]"
                    biz-type="site"
                    :is-public="true"
                    value-mode="url"
                    accept="image/jpeg,image/png,image/gif,image/webp,image/svg+xml"
                    :disabled="!canUpdate"
                    @update:model-value="(val) => (siteForm[imgField.prop] = typeof val === 'string' ? val : '')"
                  />
                  <p class="text-caption text-fg-muted">{{ t(imgField.tipKey) }}</p>
                </div>
              </el-form-item>
            </div>

            <div class="grid grid-cols-1 gap-x-6 md:grid-cols-2">
              <el-form-item :label="t('views.site.icpNumber')" prop="icpNumber">
                <el-input
                  v-model="siteForm.icpNumber"
                  clearable
                  :placeholder="t('views.site.icpNumberPlaceholder')"
                />
              </el-form-item>
              <el-form-item :label="t('views.site.policeNumber')" prop="policeNumber">
                <el-input
                  v-model="siteForm.policeNumber"
                  clearable
                  :placeholder="t('views.site.policeNumberPlaceholder')"
                />
              </el-form-item>
            </div>

            <el-form-item :label="t('views.site.userAgreement')" prop="userAgreement">
              <el-input
                v-model="siteForm.userAgreement"
                type="textarea"
                :rows="4"
                :placeholder="t('views.site.userAgreementPlaceholder')"
              />
            </el-form-item>

            <el-form-item :label="t('views.site.privacyPolicy')" prop="privacyPolicy">
              <el-input
                v-model="siteForm.privacyPolicy"
                type="textarea"
                :rows="4"
                :placeholder="t('views.site.privacyPolicyPlaceholder')"
              />
            </el-form-item>
          </template>

          <template v-else>
            <el-form-item :label="t('views.site.announcementBanner')" prop="announcementBanner">
              <el-input
                v-model="siteForm.announcementBanner"
                type="textarea"
                :rows="2"
                :placeholder="t('views.site.announcementPlaceholder')"
              />
            </el-form-item>

            <el-form-item :label="t('views.site.watermarkEnabled')" prop="watermarkEnabled">
              <div class="flex flex-wrap items-center gap-3">
                <el-switch
                  :model-value="siteForm.watermarkEnabled"
                  @change="(val) => (siteForm.watermarkEnabled = Boolean(val))"
                />
                <span class="text-caption text-fg-secondary">{{ t('views.site.watermarkTip') }}</span>
              </div>
            </el-form-item>

            <el-form-item :label="t('views.site.watermarkTemplate')" prop="watermarkTemplate">
              <div class="flex w-full flex-col gap-1.5">
                <el-input
                  v-model="siteForm.watermarkTemplate"
                  clearable
                  :placeholder="t('views.site.watermarkTemplatePlaceholder')"
                />
                <p class="text-caption text-fg-muted">{{ t('views.site.watermarkTemplateTip') }}</p>
              </div>
            </el-form-item>

            <el-form-item :label="t('views.site.maintenanceMode')" prop="maintenanceMode">
              <div class="flex w-full flex-col gap-3">
                <el-switch
                  :model-value="siteForm.maintenanceMode"
                  @change="(val) => (siteForm.maintenanceMode = Boolean(val))"
                />
                <el-alert
                  :title="t('views.site.maintenanceAlertTitle')"
                  :description="
                    siteForm.maintenanceMode
                      ? t('views.site.maintenanceActiveDesc')
                      : t('views.site.maintenanceAlertDesc')
                  "
                  :type="siteForm.maintenanceMode ? 'error' : 'warning'"
                  :closable="false"
                  show-icon
                />
              </div>
            </el-form-item>
          </template>
        </section>
      </el-form>
    </div>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElLoading, type FormInstance, type FormRules } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { siteApi, type SiteConfigItem, type SiteConfigUpdateEntry } from '@/api/site'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import ImageUpload from '@/components/upload/ImageUpload.vue'
import { usePermission } from '@/composables/usePermission'
import { LOCALE_OPTIONS } from '@/i18n'
import { useSiteStore } from '@/stores/site'
import { feedback } from '@/utils/feedback'

defineOptions({ name: 'SystemSite' })

const vLoading = ElLoading.directive

type SectionKey = 'brand' | 'security'

const SITE_SECTIONS: ReadonlyArray<{
  key: SectionKey
  icon: string
  titleKey: string
  descKey: string
}> = [
  {
    key: 'brand',
    icon: 'carbon:application-web',
    titleKey: 'views.site.brandSectionTitle',
    descKey: 'views.site.brandSectionDesc',
  },
  {
    key: 'security',
    icon: 'carbon:security',
    titleKey: 'views.site.securitySectionTitle',
    descKey: 'views.site.securitySectionDesc',
  },
]

type ImageFieldKey = 'logo' | 'logoDark' | 'favicon' | 'loginBg'

const BRAND_IMAGE_FIELDS: ReadonlyArray<{
  prop: ImageFieldKey
  labelKey: string
  tipKey: string
}> = [
  { prop: 'logo', labelKey: 'views.site.logo', tipKey: 'views.site.logoTip' },
  { prop: 'logoDark', labelKey: 'views.site.logoDark', tipKey: 'views.site.logoDarkTip' },
  { prop: 'favicon', labelKey: 'views.site.favicon', tipKey: 'views.site.faviconTip' },
  { prop: 'loginBg', labelKey: 'views.site.loginBg', tipKey: 'views.site.loginBgTip' },
]

interface SiteFormModel {
  name: string
  shortName: string
  slogan: string
  description: string
  copyright: string
  logo: string
  logoDark: string
  favicon: string
  loginBg: string
  icpNumber: string
  policeNumber: string
  userAgreement: string
  privacyPolicy: string
  loginWelcome: string
  supportContact: string
  watermarkTemplate: string
  defaultLocale: string
  defaultDark: boolean
  watermarkEnabled: boolean
  maintenanceMode: boolean
  announcementBanner: string
}

const SITE_KEY_TO_FIELD: Record<string, keyof SiteFormModel> = {
  'site.name': 'name',
  'site.short_name': 'shortName',
  'site.slogan': 'slogan',
  'site.description': 'description',
  'site.copyright': 'copyright',
  'site.logo': 'logo',
  'site.logo_dark': 'logoDark',
  'site.favicon': 'favicon',
  'site.login_bg': 'loginBg',
  'site.icp_number': 'icpNumber',
  'site.police_number': 'policeNumber',
  'site.user_agreement': 'userAgreement',
  'site.privacy_policy': 'privacyPolicy',
  'site.login_welcome': 'loginWelcome',
  'site.support_contact': 'supportContact',
  'site.watermark_template': 'watermarkTemplate',
  'site.default_locale': 'defaultLocale',
  'site.default_dark': 'defaultDark',
  'site.watermark_enabled': 'watermarkEnabled',
  'site.maintenance_mode': 'maintenanceMode',
  'site.announcement_banner': 'announcementBanner',
}

const { t } = useI18n()
const { hasPerm } = usePermission()
const siteStore = useSiteStore()

const canUpdate = computed(() => hasPerm('system:site:update'))
const formRef = ref<FormInstance | null>(null)
const loading = ref(false)
const saving = ref(false)
const loadedKeys = ref<string[]>([])

const siteForm = reactive<SiteFormModel>({
  name: '',
  shortName: '',
  slogan: '',
  description: '',
  copyright: '',
  logo: '',
  logoDark: '',
  favicon: '',
  loginBg: '',
  icpNumber: '',
  policeNumber: '',
  userAgreement: '',
  privacyPolicy: '',
  loginWelcome: '',
  supportContact: '',
  watermarkTemplate: '',
  defaultLocale: 'zh-CN',
  defaultDark: false,
  watermarkEnabled: false,
  maintenanceMode: false,
  announcementBanner: '',
})

const formRules = computed<FormRules>(() => ({
  name: [{ required: true, message: t('views.site.siteNameRequired'), trigger: 'blur' }],
  shortName: [{ required: true, message: t('views.site.shortNameRequired'), trigger: 'blur' }],
}))

function applyFetchedConfigs(items: SiteConfigItem[]): void {
  loadedKeys.value = items.map((item) => item.config_key)
  for (const item of items) {
    const field = SITE_KEY_TO_FIELD[item.config_key]
    if (!field) continue
    if (field === 'watermarkEnabled' || field === 'maintenanceMode' || field === 'defaultDark') {
      siteForm[field] = item.value.trim().toLowerCase() === 'true'
    } else {
      siteForm[field] = item.value
    }
  }
}

async function loadSiteConfigs(): Promise<void> {
  loading.value = true
  try {
    const res = await siteApi.getConfigs()
    applyFetchedConfigs(res.data)
  } finally {
    loading.value = false
  }
}

function buildUpdateItems(): SiteConfigUpdateEntry[] {
  const keys = loadedKeys.value.length > 0 ? loadedKeys.value : Object.keys(SITE_KEY_TO_FIELD)
  const items: SiteConfigUpdateEntry[] = []
  for (const configKey of keys) {
    const field = SITE_KEY_TO_FIELD[configKey]
    if (!field) continue
    items.push({
      config_key: configKey,
      value: siteForm[field],
    })
  }
  return items
}

async function handleSave(): Promise<void> {
  const formEl = formRef.value
  if (!formEl) return
  const valid = await formEl
    .validate()
    .then(() => true)
    .catch(() => false)
  if (!valid) return

  saving.value = true
  try {
    const res = await siteApi.saveConfigs({ items: buildUpdateItems() })
    applyFetchedConfigs(res.data)
    await siteStore.loadPublicSiteConfig(true)
    feedback.message.success(res.msg || t('views.site.saveSuccess'))
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  void loadSiteConfigs()
})
</script>

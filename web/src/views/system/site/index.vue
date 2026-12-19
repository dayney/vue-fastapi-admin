<template>
  <PageContainer title="站点配置">
    <template #action>
      <el-button :loading="loading" @click="loadSiteConfigs">
        <AppIcon icon="material-symbols:refresh" size="sm" class="mr-1.5" />
        重新加载
      </el-button>
      <el-button
        v-permission="'system:site:update'"
        type="primary"
        :loading="saving"
        :disabled="loading"
        @click="handleSave"
      >
        <AppIcon icon="material-symbols:save-outline" size="sm" class="mr-1.5" />
        保存站点配置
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
              <h2 class="text-subtitle font-semibold text-fg">{{ section.titleKey }}</h2>
              <p class="mt-0.5 text-caption text-fg-secondary">{{ section.descKey }}</p>
            </div>
          </div>

          <template v-if="section.key === 'brand'">
            <div class="grid grid-cols-1 gap-x-6 md:grid-cols-2">
              <el-form-item label="站点名称" prop="name">
                <el-input
                  v-model="siteForm.name"
                  clearable
                  placeholder="请输入站点名称"
                />
              </el-form-item>
              <el-form-item label="站点简称" prop="shortName">
                <el-input
                  v-model="siteForm.shortName"
                  clearable
                  placeholder="请输入站点简称，如 VFA"
                />
              </el-form-item>
            </div>

            <el-form-item label="站点标语" prop="slogan">
              <el-input
                v-model="siteForm.slogan"
                clearable
                placeholder="请输入站点标语（Slogan）"
              />
            </el-form-item>

            <el-form-item label="站点描述" prop="description">
              <el-input
                v-model="siteForm.description"
                type="textarea"
                :rows="3"
                placeholder="请输入站点简介描述"
              />
            </el-form-item>

            <el-form-item label="版权信息" prop="copyright">
              <el-input
                v-model="siteForm.copyright"
                clearable
                placeholder="请输入底部版权信息"
              />
            </el-form-item>

            <div class="grid grid-cols-1 gap-x-6 md:grid-cols-2">
              <el-form-item label="登录页欢迎语" prop="loginWelcome">
                <el-input
                  v-model="siteForm.loginWelcome"
                  clearable
                  placeholder="请输入登录页欢迎语（留空使用系统默认文案）"
                />
              </el-form-item>
              <el-form-item label="技术支持联系方式" prop="supportContact">
                <el-input
                  v-model="siteForm.supportContact"
                  clearable
                  placeholder="如：support{'@'}example.com / 分机 8888"
                />
              </el-form-item>
            </div>

            <div class="grid grid-cols-1 gap-x-6 md:grid-cols-2">
              <el-form-item label="默认暗色模式" prop="defaultDark">
                <div class="flex flex-wrap items-center gap-3">
                  <el-switch
                    :model-value="siteForm.defaultDark"
                    @change="(val) => (siteForm.defaultDark = Boolean(val))"
                  />
                  <span class="text-caption text-fg-secondary">仅对未手动切换过主题的新访客生效</span>
                </div>
              </el-form-item>
            </div>

            <div class="grid grid-cols-1 gap-x-6 md:grid-cols-2">
              <el-form-item
                v-for="imgField in BRAND_IMAGE_FIELDS"
                :key="imgField.prop"
                :label="imgField.labelKey"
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
                  <p class="text-caption text-fg-muted">{{ imgField.tipKey }}</p>
                </div>
              </el-form-item>
            </div>

            <div class="grid grid-cols-1 gap-x-6 md:grid-cols-2">
              <el-form-item label="ICP 备案号" prop="icpNumber">
                <el-input
                  v-model="siteForm.icpNumber"
                  clearable
                  placeholder="请输入 ICP 备案号，如 京ICP备XXXXXXXX号"
                />
              </el-form-item>
              <el-form-item label="公安备案号" prop="policeNumber">
                <el-input
                  v-model="siteForm.policeNumber"
                  clearable
                  placeholder="请输入公安备案号，如 京公网安备 XXXXXXXXXXXXXX号"
                />
              </el-form-item>
            </div>

            <el-form-item label="用户协议" prop="userAgreement">
              <el-input
                v-model="siteForm.userAgreement"
                type="textarea"
                :rows="4"
                placeholder="请输入用户协议正文内容（留空则登录页不展示）"
              />
            </el-form-item>

            <el-form-item label="隐私政策" prop="privacyPolicy">
              <el-input
                v-model="siteForm.privacyPolicy"
                type="textarea"
                :rows="4"
                placeholder="请输入隐私政策正文内容（留空则登录页不展示）"
              />
            </el-form-item>
          </template>

          <template v-else>
            <el-form-item label="全站公告横幅" prop="announcementBanner">
              <el-input
                v-model="siteForm.announcementBanner"
                type="textarea"
                :rows="2"
                placeholder="留空则不展示全站顶部公告横幅"
              />
            </el-form-item>

            <el-form-item label="全站水印开关" prop="watermarkEnabled">
              <div class="flex flex-wrap items-center gap-3">
                <el-switch
                  :model-value="siteForm.watermarkEnabled"
                  @change="(val) => (siteForm.watermarkEnabled = Boolean(val))"
                />
                <span class="text-caption text-fg-secondary">开启后将在业务内容区域叠加当前登录用户水印</span>
              </div>
            </el-form-item>

            <el-form-item label="水印内容模板" prop="watermarkTemplate">
              <div class="flex w-full flex-col gap-1.5">
                <el-input
                  v-model="siteForm.watermarkTemplate"
                  clearable
                  placeholder="如：{username} · {site_name}"
                />
                <p class="text-caption text-fg-muted">支持占位符：{username}（账号）、{alias}（昵称）、{site_name}（站点名称）</p>
              </div>
            </el-form-item>

            <el-form-item label="系统维护模式" prop="maintenanceMode">
              <div class="flex w-full flex-col gap-3">
                <el-switch
                  :model-value="siteForm.maintenanceMode"
                  @change="(val) => (siteForm.maintenanceMode = Boolean(val))"
                />
                <el-alert
                  title="高风险运行开关提示"
                  :description="
                    siteForm.maintenanceMode
                      ? '当前系统已处于维护模式！仅超级管理员可正常访问后台，普通用户访问将受限。'
                      : '开启维护模式后，除超级管理员外的所有普通用户将被拦截并展示系统维护页面，请谨慎操作。'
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
import { siteApi, type SiteConfigItem, type SiteConfigUpdateEntry } from '@/api/site'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import ImageUpload from '@/components/upload/ImageUpload.vue'
import { usePermission } from '@/composables/usePermission'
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
    titleKey: '品牌与外观',
    descKey: '配置系统名称、标语、版权声明以及站点 Logo 与 Favicon 图标',
  },
  {
    key: 'security',
    icon: 'carbon:security',
    titleKey: '安全与运行状态',
    descKey: '配置全站公告横幅、水印开关及系统维护模式状态',
  },
]

type ImageFieldKey = 'logo' | 'logoDark' | 'favicon' | 'loginBg'

const BRAND_IMAGE_FIELDS: ReadonlyArray<{
  prop: ImageFieldKey
  labelKey: string
  tipKey: string
}> = [
  { prop: 'logo', labelKey: '站点 Logo', tipKey: '上传后将自动设为公开图片并更新系统侧边栏与登录页品牌图标' },
  { prop: 'logoDark', labelKey: '暗色模式 Logo', tipKey: '在暗黑主题下优先展示该 Logo，留空则回退站点 Logo' },
  { prop: 'favicon', labelKey: '站点 Favicon', tipKey: '保存后将立即刷新浏览器标签页图标' },
  { prop: 'loginBg', labelKey: '登录页背景图', tipKey: '上传后将替换登录页默认背景图，建议尺寸 1920×1080' },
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
  'site.default_dark': 'defaultDark',
  'site.watermark_enabled': 'watermarkEnabled',
  'site.maintenance_mode': 'maintenanceMode',
  'site.announcement_banner': 'announcementBanner',
}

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
  defaultDark: false,
  watermarkEnabled: false,
  maintenanceMode: false,
  announcementBanner: '',
})

const formRules = computed<FormRules>(() => ({
  name: [{ required: true, message: '请输入站点名称', trigger: 'blur' }],
  shortName: [{ required: true, message: '请输入站点简称', trigger: 'blur' }],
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
    feedback.message.success(res.msg || '站点配置已保存并刷新生效')
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  void loadSiteConfigs()
})
</script>

<template>
  <PageContainer :show-header="false">
    <div class="space-y-5">
      <!-- 欢迎横幅 -->
      <section class="flex flex-col justify-between gap-4 rounded-xl border border-default bg-surface p-6 shadow-card sm:flex-row sm:items-center">
        <div class="flex items-center gap-4">
          <el-avatar :size="56" :src="userStore.avatar" class="shrink-0">
            {{ userStore.name.slice(0, 1).toUpperCase() }}
          </el-avatar>
          <div>
            <h1 class="text-title font-semibold text-fg">
              {{ t('views.workbench.greeting', { name: userStore.name }) }}
            </h1>
            <p class="mt-1 text-body text-fg-secondary">
              {{ t('views.workbench.subtitle') }}
            </p>
          </div>
        </div>
        <el-tag type="primary" effect="light" size="large" class="self-start sm:self-center">
          {{ appTitle }}
        </el-tag>
      </section>

      <!-- 核心架构指标卡 -->
      <section>
        <h2 class="mb-3 text-subtitle font-semibold text-fg">
          {{ t('views.workbench.todayOverview') }}
        </h2>
        <div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <div
            v-for="item in OVERVIEW_CARDS"
            :key="item.titleKey"
            class="rounded-xl border border-default bg-surface p-5 shadow-card transition-colors hover:border-primary"
          >
            <div class="flex items-center justify-between">
              <span class="text-caption font-medium text-fg-secondary">{{ t(item.titleKey) }}</span>
              <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-primary-soft text-primary">
                <AppIcon :icon="item.icon" size="md" />
              </span>
            </div>
            <p class="mt-3 text-title font-bold text-fg">{{ t(item.valueKey) }}</p>
            <p class="mt-1 text-caption text-fg-muted">{{ t(item.descKey) }}</p>
          </div>
        </div>
      </section>

      <!-- 快捷导航入口 -->
      <section>
        <h2 class="mb-3 text-subtitle font-semibold text-fg">
          {{ t('views.workbench.quickActions') }}
        </h2>
        <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <button
            v-for="entry in QUICK_ENTRIES"
            :key="entry.path"
            type="button"
            class="group flex flex-col items-start rounded-xl border border-default bg-surface p-5 text-left shadow-card transition-all hover:border-primary"
            @click="router.push(entry.path)"
          >
            <div class="flex h-10 w-10 items-center justify-center rounded-lg bg-subtle text-fg-secondary transition-colors group-hover:bg-primary-soft group-hover:text-primary">
              <AppIcon :icon="entry.icon" size="lg" />
            </div>
            <span class="mt-3 text-subtitle font-semibold text-fg group-hover:text-primary">
              {{ t(entry.titleKey) }}
            </span>
            <span class="mt-1 text-caption text-fg-secondary">
              {{ t(entry.descKey) }}
            </span>
          </button>
        </div>
      </section>
    </div>
  </PageContainer>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { useUserStore } from '@/stores'

defineOptions({ name: 'Workbench' })

const OVERVIEW_CARDS = [
  {
    icon: 'mdi:vuejs',
    titleKey: 'views.workbench.statArchitecture',
    valueKey: 'views.workbench.statArchitectureVal',
    descKey: 'views.workbench.statArchitectureDesc',
  },
  {
    icon: 'mdi:palette-outline',
    titleKey: 'views.workbench.statDesign',
    valueKey: 'views.workbench.statDesignVal',
    descKey: 'views.workbench.statDesignDesc',
  },
  {
    icon: 'mdi:shield-lock-outline',
    titleKey: 'views.workbench.statSecurity',
    valueKey: 'views.workbench.statSecurityVal',
    descKey: 'views.workbench.statSecurityDesc',
  },
  {
    icon: 'mdi:key-chain-variant',
    titleKey: 'views.workbench.statAuth',
    valueKey: 'views.workbench.statAuthVal',
    descKey: 'views.workbench.statAuthDesc',
  },
] as const

const QUICK_ENTRIES = [
  {
    path: '/system/user',
    icon: 'material-symbols:person-outline-rounded',
    titleKey: 'views.workbench.quickUser',
    descKey: 'views.workbench.quickUserDesc',
  },
  {
    path: '/system/role',
    icon: 'carbon:user-role',
    titleKey: 'views.workbench.quickRole',
    descKey: 'views.workbench.quickRoleDesc',
  },
  {
    path: '/system/menu',
    icon: 'material-symbols:list-alt-outline',
    titleKey: 'views.workbench.quickMenu',
    descKey: 'views.workbench.quickMenuDesc',
  },
  {
    path: '/system/auditlog',
    icon: 'ph:clipboard-text-bold',
    titleKey: 'views.workbench.quickAudit',
    descKey: 'views.workbench.quickAuditDesc',
  },
] as const

const { t } = useI18n()
const router = useRouter()
const userStore = useUserStore()
const appTitle = import.meta.env.VITE_TITLE || 'Vue FastAPI Admin'
</script>

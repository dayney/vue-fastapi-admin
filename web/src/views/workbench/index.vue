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
              {{ siteStore.siteConfig.slogan || t('views.workbench.subtitle') }}
            </p>
          </div>
        </div>
        <el-tag type="primary" effect="light" size="large" class="self-start sm:self-center">
          {{ siteStore.siteConfig.name }}
        </el-tag>
      </section>

      <!-- 实时运行指标卡片 -->
      <section>
        <div class="mb-3 flex items-center justify-between">
          <h2 class="text-subtitle font-semibold text-fg">
            {{ t('views.workbench.metricsTitle') }}
          </h2>
          <el-button size="small" :loading="loading" @click="fetchDashboard">
            <AppIcon icon="material-symbols:refresh" size="xs" class="mr-1" />
            {{ t('common.refresh') }}
          </el-button>
        </div>

        <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          <div
            v-for="card in metricCards"
            :key="card.key"
            class="rounded-xl border border-default bg-surface p-4 shadow-card transition-colors hover:border-primary"
          >
            <div class="flex items-center justify-between">
              <span class="text-caption font-medium text-fg-secondary">{{ card.label }}</span>
              <span class="flex h-8 w-8 items-center justify-center rounded-lg" :class="card.iconClass">
                <AppIcon :icon="card.icon" size="sm" />
              </span>
            </div>
            <p class="mt-2.5 text-title font-bold text-fg">{{ card.value }}</p>
            <p class="mt-1 truncate text-caption text-fg-muted">{{ card.desc }}</p>
          </div>
        </div>
      </section>

      <!-- 7 天登录趋势与最近操作记录 -->
      <div class="grid gap-4 lg:grid-cols-2">
        <!-- 7 天登录趋势 -->
        <section class="rounded-xl border border-default bg-surface p-5 shadow-card">
          <div class="mb-4 flex items-center justify-between">
            <h2 class="text-subtitle font-semibold text-fg">
              {{ t('views.workbench.loginTrendTitle') }}
            </h2>
            <div class="flex items-center gap-3 text-caption text-fg-secondary">
              <span class="inline-flex items-center gap-1">
                <span class="h-2.5 w-2.5 rounded-full bg-success" />
                {{ t('views.workbench.loginTrendSuccess') }}
              </span>
              <span class="inline-flex items-center gap-1">
                <span class="h-2.5 w-2.5 rounded-full bg-danger" />
                {{ t('views.workbench.loginTrendFail') }}
              </span>
            </div>
          </div>

          <div v-if="trendPoints.length > 0" class="space-y-3">
            <div
              v-for="point in trendPoints"
              :key="point.date"
              class="space-y-1.5"
            >
              <div class="flex items-center justify-between text-caption">
                <span class="font-medium text-fg">{{ point.date }}</span>
                <span class="text-fg-secondary">
                  {{ point.success_count }} / {{ point.fail_count }}
                  <span class="ml-1 text-fg-muted">({{ t('views.workbench.loginTrendTotal', { count: point.total_count }) }})</span>
                </span>
              </div>
              <div class="flex h-2.5 w-full overflow-hidden rounded-full bg-subtle">
                <div
                  class="h-full bg-success transition-all"
                  :style="{ width: `${point.successPercent}%` }"
                />
                <div
                  class="h-full bg-danger transition-all"
                  :style="{ width: `${point.failPercent}%` }"
                />
              </div>
            </div>
          </div>
          <el-empty v-else :description="t('common.noData')" :image-size="64" />
        </section>

        <!-- 最近操作记录 -->
        <section class="rounded-xl border border-default bg-surface p-5 shadow-card">
          <div class="mb-4 flex items-center justify-between">
            <h2 class="text-subtitle font-semibold text-fg">
              {{ t('views.workbench.recentOperateTitle') }}
            </h2>
            <el-button type="primary" link @click="router.push('/system/operatelog')">
              {{ t('views.workbench.viewAll') }}
            </el-button>
          </div>

          <div v-if="recentLogs.length > 0" class="space-y-2.5">
            <div
              v-for="log in recentLogs"
              :key="log.id"
              class="flex items-start justify-between gap-3 rounded-lg border border-border-subtle bg-subtle px-3.5 py-2.5"
            >
              <div class="min-w-0 flex-1">
                <div class="flex items-center gap-2">
                  <el-tag :type="log.success ? 'success' : 'danger'" size="small" effect="light">
                    {{ log.type }}
                  </el-tag>
                  <span class="truncate text-body font-medium text-fg">{{ log.action }}</span>
                </div>
                <p class="mt-1 text-caption text-fg-muted">
                  {{ log.username || '-' }} · {{ log.user_ip || '-' }}
                </p>
              </div>
              <span class="shrink-0 text-caption text-fg-muted">
                {{ formatDateTime(log.created_at, 'MM-DD HH:mm') }}
              </span>
            </div>
          </div>
          <el-empty v-else :description="t('views.workbench.emptyLogs')" :image-size="64" />
        </section>
      </div>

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
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { monitorApi, type DashboardSummary } from '@/api/monitor'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { useUserStore } from '@/stores'
import { useSiteStore } from '@/stores/site'
import { formatDateTime } from '@/utils/format'

defineOptions({ name: 'Workbench' })

const QUICK_ENTRIES = [
  {
    path: '/system/online',
    icon: 'carbon:user-online',
    titleKey: 'views.workbench.quickOnline',
    descKey: 'views.workbench.quickOnlineDesc',
  },
  {
    path: '/system/monitor',
    icon: 'carbon:activity',
    titleKey: 'views.workbench.quickMonitor',
    descKey: 'views.workbench.quickMonitorDesc',
  },
  {
    path: '/system/operatelog',
    icon: 'carbon:catalog',
    titleKey: 'views.workbench.quickOperateLog',
    descKey: 'views.workbench.quickOperateLogDesc',
  },
  {
    path: '/system/errorlog',
    icon: 'carbon:warning-alt',
    titleKey: 'views.workbench.quickErrorLog',
    descKey: 'views.workbench.quickErrorLogDesc',
  },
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
const siteStore = useSiteStore()

const loading = ref(false)
const summary = ref<DashboardSummary | null>(null)

function resolveBackupStatusText(status: number | undefined): string {
  if (status === 1) return t('views.workbench.backupSuccess')
  if (status === 2) return t('views.workbench.backupFailed')
  if (status === 0) return t('views.workbench.backupRunning')
  return t('views.workbench.backupNone')
}

const metricCards = computed(() => {
  const data = summary.value
  const backup = data?.latest_backup
  return [
    {
      key: 'activeUsers',
      label: t('views.workbench.activeUsers'),
      value: data ? String(data.active_user_count) : '-',
      desc: t('views.workbench.activeUsersDesc', { total: data?.total_user_count ?? 0 }),
      icon: 'mdi:account-check-outline',
      iconClass: 'bg-primary-soft text-primary',
    },
    {
      key: 'onlineSessions',
      label: t('views.workbench.onlineSessions'),
      value: data ? String(data.online_session_count) : '-',
      desc: t('views.workbench.onlineSessionsDesc'),
      icon: 'carbon:user-online',
      iconClass: 'bg-success-soft text-success',
    },
    {
      key: 'todayLogins',
      label: t('views.workbench.todayLogins'),
      value: data ? String(data.today_login_count) : '-',
      desc: t('views.workbench.todayLoginsDesc'),
      icon: 'carbon:login',
      iconClass: 'bg-info-soft text-info',
    },
    {
      key: 'unprocessedErrors',
      label: t('views.workbench.unprocessedErrors'),
      value: data ? String(data.unprocessed_error_count) : '-',
      desc: t('views.workbench.unprocessedErrorsDesc'),
      icon: 'carbon:warning-alt',
      iconClass:
        (data?.unprocessed_error_count ?? 0) > 0
          ? 'bg-danger-soft text-danger'
          : 'bg-success-soft text-success',
    },
    {
      key: 'unreadMessages',
      label: t('views.workbench.unreadMessages'),
      value: data ? String(data.unread_notify_count) : '-',
      desc: t('views.workbench.unreadMessagesDesc'),
      icon: 'mdi:bell-outline',
      iconClass: 'bg-warning-soft text-warning',
    },
    {
      key: 'latestBackup',
      label: t('views.workbench.latestBackup'),
      value: backup ? resolveBackupStatusText(backup.status) : t('views.workbench.backupNone'),
      desc: backup
        ? t('views.workbench.backupTimeDesc', { time: formatDateTime(backup.created_at, 'MM-DD HH:mm') })
        : t('views.workbench.backupNone'),
      icon: 'carbon:data-backup',
      iconClass:
        backup?.status === 2
          ? 'bg-danger-soft text-danger'
          : 'bg-primary-soft text-primary',
    },
  ]
})

const trendPoints = computed(() => {
  const raw = summary.value?.login_trend_7d ?? []
  const maxTotal = Math.max(1, ...raw.map((item) => item.total_count))
  return raw.map((item) => ({
    ...item,
    successPercent: Math.round((item.success_count / maxTotal) * 100),
    failPercent: Math.round((item.fail_count / maxTotal) * 100),
  }))
})

const recentLogs = computed(() => summary.value?.recent_operate_logs ?? [])

async function fetchDashboard(): Promise<void> {
  loading.value = true
  try {
    const res = await monitorApi.getDashboard()
    summary.value = res.data
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void fetchDashboard()
})
</script>

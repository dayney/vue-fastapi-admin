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
              {{ `你好，${userStore.name}，祝你工作愉快` }}
            </h1>
            <p class="mt-1 text-body text-fg-secondary">
              {{ siteStore.siteConfig.slogan || '基于 Vue 3.5 + TypeScript + Element Plus + Tailwind CSS v4 构建的企业级 RBAC 后台管理系统' }}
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
            系统运行实时指标
          </h2>
          <el-button size="small" :loading="loading" @click="fetchDashboard">
            <AppIcon icon="material-symbols:refresh" size="xs" class="mr-1" />
            刷新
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
              近 7 天登录趋势
            </h2>
            <div class="flex items-center gap-3 text-caption text-fg-secondary">
              <span class="inline-flex items-center gap-1">
                <span class="h-2.5 w-2.5 rounded-full bg-success" />
                成功
              </span>
              <span class="inline-flex items-center gap-1">
                <span class="h-2.5 w-2.5 rounded-full bg-danger" />
                失败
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
                  <span class="ml-1 text-fg-muted">({{ `总计 ${point.total_count}` }})</span>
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
          <el-empty v-else description="暂无数据" :image-size="64" />
        </section>

        <!-- 最近操作记录 -->
        <section class="rounded-xl border border-default bg-surface p-5 shadow-card">
          <div class="mb-4 flex items-center justify-between">
            <h2 class="text-subtitle font-semibold text-fg">
              最近操作记录
            </h2>
            <el-button type="primary" link @click="router.push('/system/operatelog')">
              查看全部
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
          <el-empty v-else description="暂无操作记录" :image-size="64" />
        </section>
      </div>

      <!-- 快捷导航入口 -->
      <section>
        <h2 class="mb-3 text-subtitle font-semibold text-fg">
          快捷管理入口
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
              {{ entry.titleKey }}
            </span>
            <span class="mt-1 text-caption text-fg-secondary">
              {{ entry.descKey }}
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
    titleKey: '在线用户',
    descKey: '监控活跃会话并支持强制下线',
  },
  {
    path: '/system/monitor',
    icon: 'carbon:activity',
    titleKey: '服务监控',
    descKey: '查看服务器 CPU、内存、磁盘与数据库状态',
  },
  {
    path: '/system/operatelog',
    icon: 'carbon:catalog',
    titleKey: '操作日志',
    descKey: '追溯业务操作记录与变更差异明细',
  },
  {
    path: '/system/errorlog',
    icon: 'carbon:warning-alt',
    titleKey: '异常日志',
    descKey: '排查未捕获异常堆栈并标记处理状态',
  },
  {
    path: '/system/user',
    icon: 'material-symbols:person-outline-rounded',
    titleKey: '用户管理',
    descKey: '维护组织成员、部门归属与角色分配',
  },
  {
    path: '/system/role',
    icon: 'carbon:user-role',
    titleKey: '角色授权',
    descKey: '配置菜单可见性、控件权限与后端接口',
  },
  {
    path: '/system/menu',
    icon: 'material-symbols:list-alt-outline',
    titleKey: '菜单与控件',
    descKey: '编排动态路由树及页面内按钮/页签权限',
  },
  {
    path: '/system/auditlog',
    icon: 'ph:clipboard-text-bold',
    titleKey: '审计日志',
    descKey: '检索系统操作轨迹与请求响应报文',
  },
] as const

const router = useRouter()
const userStore = useUserStore()
const siteStore = useSiteStore()

const loading = ref(false)
const summary = ref<DashboardSummary | null>(null)

function resolveBackupStatusText(status: number | undefined): string {
  if (status === 1) return '备份成功'
  if (status === 2) return '备份失败'
  if (status === 0) return '备份中'
  return '暂无备份'
}

const metricCards = computed(() => {
  const data = summary.value
  const backup = data?.latest_backup
  return [
    {
      key: 'activeUsers',
      label: '活跃用户',
      value: data ? String(data.active_user_count) : '-',
      desc: `总账号数 ${data?.total_user_count ?? 0}`,
      icon: 'mdi:account-check-outline',
      iconClass: 'bg-primary-soft text-primary',
    },
    {
      key: 'onlineSessions',
      label: '在线会话',
      value: data ? String(data.online_session_count) : '-',
      desc: '当前有效登录设备',
      icon: 'carbon:user-online',
      iconClass: 'bg-success-soft text-success',
    },
    {
      key: 'todayLogins',
      label: '今日登录',
      value: data ? String(data.today_login_count) : '-',
      desc: '今日累计登录次数',
      icon: 'carbon:login',
      iconClass: 'bg-info-soft text-info',
    },
    {
      key: 'unprocessedErrors',
      label: '未处理异常',
      value: data ? String(data.unprocessed_error_count) : '-',
      desc: '需及时排查的异常日志',
      icon: 'carbon:warning-alt',
      iconClass:
        (data?.unprocessed_error_count ?? 0) > 0
          ? 'bg-danger-soft text-danger'
          : 'bg-success-soft text-success',
    },
    {
      key: 'unreadMessages',
      label: '未读消息',
      value: data ? String(data.unread_notify_count) : '-',
      desc: '当前账号未读站内信',
      icon: 'mdi:bell-outline',
      iconClass: 'bg-warning-soft text-warning',
    },
    {
      key: 'latestBackup',
      label: '最近备份状态',
      value: backup ? resolveBackupStatusText(backup.status) : '暂无备份',
      desc: backup
        ? `最近：${formatDateTime(backup.created_at, 'MM-DD HH:mm')}`
        : '暂无备份',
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

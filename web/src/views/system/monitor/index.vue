<template>
  <PageContainer title="服务监控">
    <template #subtitle>
      <span v-if="lastUpdated" class="text-caption text-fg-muted">
        {{ `最近采集：${lastUpdated}` }}
      </span>
    </template>

    <template #action>
      <el-button
        v-permission="'system:monitor:query'"
        type="primary"
        :loading="loading"
        @click="fetchMonitor"
      >
        <AppIcon icon="material-symbols:refresh" size="sm" class="mr-1.5" />
        刷新数据
      </el-button>
    </template>

    <div v-if="info" class="space-y-4">
      <!-- 磁盘空间使用率（重点突出） -->
      <section class="rounded-xl border border-primary/40 bg-surface p-5 shadow-card">
        <div class="mb-4 flex items-center justify-between">
          <div class="flex items-center gap-2.5">
            <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-primary-soft text-primary">
              <AppIcon icon="mdi:harddisk" size="md" />
            </span>
            <h2 class="text-subtitle font-semibold text-fg">磁盘空间使用率（重点监控）</h2>
          </div>
        </div>

        <div class="grid gap-4 md:grid-cols-3">
          <div
            v-for="disk in info.disks"
            :key="disk.label"
            class="rounded-xl border border-default bg-subtle p-4"
          >
            <div class="flex items-center justify-between gap-2">
              <span class="font-semibold text-fg uppercase">{{ disk.label }}</span>
              <el-tag :type="resolveDiskTagType(disk.usage_percent)" size="small" effect="light">
                {{ resolveDiskStatusLabel(disk.usage_percent) }}
              </el-tag>
            </div>
            <p class="mt-1 truncate text-caption text-fg-muted" :title="disk.path">{{ disk.path }}</p>

            <div class="mt-3">
              <el-progress
                :percentage="Math.min(100, Math.round(disk.usage_percent))"
                :stroke-width="12"
                :status="resolveProgressStatus(disk.usage_percent)"
              />
            </div>

            <div class="mt-2 flex items-center justify-between text-caption text-fg-secondary">
              <span>{{ disk.usage_percent.toFixed(1) }}%</span>
              <span>
                {{
                  `剩余 ${formatBytes(disk.free_bytes)} / 共 ${formatBytes(disk.total_bytes)}`
                }}
              </span>
            </div>
          </div>
        </div>
      </section>

      <!-- CPU、内存、数据库与运行时网格 -->
      <div class="grid gap-4 lg:grid-cols-2">
        <!-- CPU 与负载 -->
        <section class="rounded-xl border border-default bg-surface p-5 shadow-card">
          <div class="mb-4 flex items-center gap-2.5">
            <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-primary-soft text-primary">
              <AppIcon icon="mdi:cpu-64-bit" size="md" />
            </span>
            <h2 class="text-subtitle font-semibold text-fg">CPU 与负载</h2>
          </div>

          <div class="grid grid-cols-2 gap-3">
            <div class="rounded-lg bg-subtle p-3">
              <div class="text-caption text-fg-muted">逻辑核心数</div>
              <div class="mt-1 text-title font-bold text-fg">{{ info.cpu.cores }}</div>
            </div>
            <div class="rounded-lg bg-subtle p-3">
              <div class="text-caption text-fg-muted">系统架构</div>
              <div class="mt-1 text-title font-bold text-fg">{{ info.cpu.arch }}</div>
            </div>
          </div>

          <div class="mt-3 rounded-lg bg-subtle p-3">
            <div class="text-caption text-fg-muted">1/5/15 分钟负载</div>
            <div v-if="info.cpu.load_avg" class="mt-2 flex flex-wrap gap-2">
              <el-tag
                v-for="(val, idx) in info.cpu.load_avg"
                :key="idx"
                type="info"
                effect="plain"
                size="large"
              >
                {{ ['1m', '5m', '15m'][idx] ?? `#${idx}` }}: {{ val }}
              </el-tag>
            </div>
            <p v-else class="mt-1 text-caption text-fg-secondary">
              当前平台暂不支持负载统计
            </p>
          </div>
        </section>

        <!-- 内存使用率 -->
        <section class="rounded-xl border border-default bg-surface p-5 shadow-card">
          <div class="mb-4 flex items-center gap-2.5">
            <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-success-soft text-success">
              <AppIcon icon="mdi:memory" size="md" />
            </span>
            <h2 class="text-subtitle font-semibold text-fg">内存使用率</h2>
          </div>

          <div class="mb-4">
            <el-progress
              :percentage="Math.min(100, Math.round(info.memory.usage_percent))"
              :stroke-width="14"
              :status="resolveProgressStatus(info.memory.usage_percent)"
            />
          </div>

          <div class="grid grid-cols-3 gap-3">
            <div
              v-for="item in memoryRows"
              :key="item.label"
              class="rounded-lg bg-subtle p-3"
            >
              <div class="text-caption text-fg-muted">{{ item.label }}</div>
              <div class="mt-1 text-body font-semibold text-fg">{{ item.value }}</div>
            </div>
          </div>
        </section>

        <!-- PostgreSQL 数据库与连接池 -->
        <section class="rounded-xl border border-default bg-surface p-5 shadow-card">
          <div class="mb-4 flex items-center gap-2.5">
            <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-info-soft text-info">
              <AppIcon icon="mdi:database-outline" size="md" />
            </span>
            <h2 class="text-subtitle font-semibold text-fg">PostgreSQL 数据库与连接池</h2>
          </div>

          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="当前数据库">
              {{ info.database.name }}
            </el-descriptions-item>
            <el-descriptions-item label="数据库大小">
              {{ formatBytes(info.database.size_bytes) }}
            </el-descriptions-item>
            <el-descriptions-item label="连接池类型">
              {{ info.database.pool.pool_type }}
            </el-descriptions-item>
            <el-descriptions-item label="连接池容量">
              {{ info.database.pool.size ?? '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="空闲连接">
              {{ info.database.pool.checkedin ?? '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="已借出连接">
              {{ info.database.pool.checkedout ?? '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="溢出连接" :span="2">
              {{ info.database.pool.overflow ?? '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="数据库版本" :span="2">
              <span class="break-all text-caption text-fg-secondary">{{ info.database.version }}</span>
            </el-descriptions-item>
          </el-descriptions>
        </section>

        <!-- 应用运行状态 -->
        <section class="rounded-xl border border-default bg-surface p-5 shadow-card">
          <div class="mb-4 flex items-center gap-2.5">
            <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-warning-soft text-warning">
              <AppIcon icon="mdi:server-outline" size="md" />
            </span>
            <h2 class="text-subtitle font-semibold text-fg">应用运行状态</h2>
          </div>

          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="应用名称">
              {{ info.app.name }}
            </el-descriptions-item>
            <el-descriptions-item label="应用版本">
              <el-tag type="primary" size="small" effect="light">v{{ info.app.version }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="启动时间">
              {{ formatDateTime(info.app.started_at) }}
            </el-descriptions-item>
            <el-descriptions-item label="运行时长">
              {{ formatUptime(info.app.uptime_seconds) }}
            </el-descriptions-item>
            <el-descriptions-item label="Python 版本">
              {{ info.runtime.python_version }}
            </el-descriptions-item>
            <el-descriptions-item label="进程 PID">
              {{ info.runtime.pid }}
            </el-descriptions-item>
            <el-descriptions-item label="操作系统" :span="2">
              <span class="break-all text-caption text-fg-secondary">{{ info.runtime.platform }}</span>
            </el-descriptions-item>
          </el-descriptions>
        </section>
      </div>
    </div>

    <div v-else class="rounded-xl border border-default bg-surface p-10 text-center shadow-card">
      <el-empty :description="loading ? '加载中...' : '暂无数据'" />
    </div>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import dayjs from 'dayjs'
import { monitorApi, type ServerMonitorInfo } from '@/api/monitor'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import { formatDateTime } from '@/utils/format'

defineOptions({ name: 'SystemMonitor' })

const loading = ref(false)
const info = ref<ServerMonitorInfo | null>(null)
const lastUpdated = ref('')

const memoryRows = computed(() => {
  if (!info.value) return []
  return [
    { label: '已用内存', value: formatBytes(info.value.memory.used_bytes) },
    { label: '可用内存', value: formatBytes(info.value.memory.available_bytes) },
    { label: '总内存', value: formatBytes(info.value.memory.total_bytes) },
  ]
})

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const idx = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)))
  const value = bytes / 1024 ** idx
  return `${value.toFixed(idx === 0 ? 0 : 2)} ${units[idx]}`
}

function formatUptime(totalSeconds: number): string {
  const days = Math.floor(totalSeconds / 86400)
  const hours = Math.floor((totalSeconds % 86400) / 3600)
  const minutes = Math.floor((totalSeconds % 3600) / 60)
  const seconds = totalSeconds % 60
  if (days > 0) {
    return `${days} 天 ${hours} 小时 ${minutes} 分钟`
  }
  if (hours > 0) {
    return `${hours} 小时 ${minutes} 分钟 ${seconds} 秒`
  }
  return `${seconds} 秒`
}

function resolveProgressStatus(percent: number): '' | 'success' | 'warning' | 'exception' {
  if (percent >= 90) return 'exception'
  if (percent >= 75) return 'warning'
  return 'success'
}

function resolveDiskTagType(percent: number): 'success' | 'warning' | 'danger' {
  if (percent >= 90) return 'danger'
  if (percent >= 75) return 'warning'
  return 'success'
}

function resolveDiskStatusLabel(percent: number): string {
  if (percent >= 90) return '高占用告警'
  if (percent >= 75) return '空间预警'
  return '空间充足'
}

async function fetchMonitor(): Promise<void> {
  loading.value = true
  try {
    const res = await monitorApi.getServer()
    info.value = res.data
    lastUpdated.value = dayjs().format('YYYY-MM-DD HH:mm:ss')
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void fetchMonitor()
})
</script>

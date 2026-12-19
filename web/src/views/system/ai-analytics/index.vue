<template>
  <PageContainer
    :title="t('views.aiAnalytics.title')"
  >
    <template #subtitle>
      <span class="hidden text-caption text-fg-muted xl:inline">
        {{ t('views.aiAnalytics.subtitle') }}
      </span>
    </template>

    <template #action>
      <el-button :loading="loading" @click="reloadAll">
        <AppIcon icon="material-symbols:refresh" size="sm" class="mr-1" />
        {{ t('common.refresh') }}
      </el-button>
      <el-button
        v-permission="'system:ai_analytics:export'"
        type="primary"
        :loading="exporting"
        @click="handleExportCsv"
      >
        <AppIcon icon="material-symbols:download" size="sm" class="mr-1" />
        {{ t('views.aiAnalytics.filters.exportCsv') }}
      </el-button>
    </template>

    <div class="space-y-5 pb-16">
      <!-- 1. 顶部全局筛选栏 -->
      <section class="rounded-xl border border-default bg-surface p-4 shadow-card">
        <div class="flex flex-wrap items-center gap-3">
          <el-radio-group
            :model-value="datePreset"
            size="small"
            @change="handlePresetChange"
          >
            <el-radio-button
              v-for="item in DATE_PRESET_OPTIONS"
              :key="item.value"
              :value="item.value"
            >
              {{ t(item.labelKey) }}
            </el-radio-button>
          </el-radio-group>

          <el-date-picker
            :model-value="dateRange"
            type="daterange"
            value-format="YYYY-MM-DD"
            :clearable="false"
            :start-placeholder="t('views.aiAnalytics.filters.rangeStart')"
            :end-placeholder="t('views.aiAnalytics.filters.rangeEnd')"
            class="w-60!"
            @update:model-value="handleCustomDateChange"
          />

          <el-select
            v-model="granularity"
            class="w-28!"
            :placeholder="t('views.aiAnalytics.filters.granularity')"
            @change="fetchTrend"
          >
            <el-option
              v-for="item in GRANULARITY_OPTIONS"
              :key="item.value"
              :label="t(item.labelKey)"
              :value="item.value"
            />
          </el-select>

          <div class="w-48">
            <AppTreeSelect
              v-model="selectedDeptId"
              :data="deptTree"
              clearable
              :placeholder="t('views.aiAnalytics.filters.deptPlaceholder')"
              @update:model-value="handleDeptFilterChange"
            />
          </div>

          <div class="flex items-center gap-1.5 rounded-lg border border-border-subtle bg-subtle px-2.5 py-1">
            <span class="text-caption text-fg-secondary">
              {{ t('views.aiAnalytics.filters.includeChildren') }}
            </span>
            <el-switch
              :model-value="includeChildren"
              size="small"
              @change="handleIncludeChildrenChange"
            />
          </div>

          <el-select
            v-model="selectedModelCode"
            clearable
            class="w-44!"
            :placeholder="t('views.aiAnalytics.filters.modelPlaceholder')"
            @change="handleGlobalFilterChange"
          >
            <el-option
              v-for="item in knownModels"
              :key="item.code"
              :label="item.name"
              :value="item.code"
            />
          </el-select>

          <el-radio-group
            :model-value="currency"
            size="small"
            class="ml-auto"
            @change="handleCurrencyChange"
          >
            <el-radio-button value="CNY">CNY</el-radio-button>
            <el-radio-button value="USD">USD</el-radio-button>
          </el-radio-group>
        </div>

        <div
          v-if="overview?.period"
          class="mt-2.5 flex flex-wrap items-center gap-3 text-caption text-fg-muted"
        >
          <span>
            {{
              t('views.aiAnalytics.filters.periodRange', {
                start: overview.period.start_date,
                end: overview.period.end_date,
              })
            }}
          </span>
          <span>
            {{ t('views.aiAnalytics.kpi.momLabel') }}:
            {{ overview.period.mom_start_date }} ~ {{ overview.period.mom_end_date }}
          </span>
          <span>
            {{ t('views.aiAnalytics.kpi.yoyLabel') }}:
            {{ overview.period.yoy_start_date }} ~ {{ overview.period.yoy_end_date }}
          </span>
        </div>
      </section>

      <!-- 2. 4 张核心 KPI 指标卡片 -->
      <section class="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div
          v-for="card in kpiCards"
          :key="card.key"
          class="flex flex-col justify-between rounded-xl border border-default bg-surface p-5 shadow-card transition-colors hover:border-primary"
        >
          <div class="flex items-center justify-between gap-2">
            <span class="text-caption font-medium text-fg-secondary">{{ card.label }}</span>
            <span
              class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg"
              :class="card.iconClass"
            >
              <AppIcon :icon="card.icon" size="md" />
            </span>
          </div>

          <template v-if="card.kind === 'metric'">
            <div class="mt-3 flex items-baseline gap-2">
              <span class="text-display font-bold tracking-tight text-fg">
                {{ card.value }}
              </span>
              <span v-if="card.unit" class="text-caption text-fg-muted">
                {{ card.unit }}
              </span>
            </div>
            <p v-if="card.subline" class="mt-1 text-caption text-fg-muted">
              {{ card.subline }}
            </p>
            <div v-if="overview" class="mt-3 flex flex-wrap items-center gap-2 border-t border-border-subtle pt-3">
              <el-tooltip :content="t('views.aiAnalytics.kpi.prevValueTip', { value: card.momPrevText })" placement="top">
                <el-tag :type="resolveRateTagType(card.momRate, card.momIsNew)" size="small" effect="light">
                  <span class="inline-flex items-center gap-0.5">
                    <span>{{ t('views.aiAnalytics.kpi.momLabel') }}</span>
                    <AppIcon
                      v-if="!card.momIsNew && card.momRate !== null && card.momRate !== 0"
                      :icon="card.momRate > 0 ? 'material-symbols:trending-up' : 'material-symbols:trending-down'"
                      size="xs"
                    />
                    <span>{{ formatRateText(card.momRate, card.momIsNew) }}</span>
                  </span>
                </el-tag>
              </el-tooltip>

              <el-tooltip :content="t('views.aiAnalytics.kpi.prevValueTip', { value: card.yoyPrevText })" placement="top">
                <el-tag :type="resolveRateTagType(card.yoyRate, card.yoyIsNew)" size="small" effect="light">
                  <span class="inline-flex items-center gap-0.5">
                    <span>{{ t('views.aiAnalytics.kpi.yoyLabel') }}</span>
                    <AppIcon
                      v-if="!card.yoyIsNew && card.yoyRate !== null && card.yoyRate !== 0"
                      :icon="card.yoyRate > 0 ? 'material-symbols:trending-up' : 'material-symbols:trending-down'"
                      size="xs"
                    />
                    <span>{{ formatRateText(card.yoyRate, card.yoyIsNew) }}</span>
                  </span>
                </el-tag>
              </el-tooltip>
            </div>
          </template>

          <template v-else>
            <div class="mt-3 space-y-2.5">
              <div
                v-for="topItem in card.topItems"
                :key="topItem.key"
                class="flex items-center justify-between gap-2 rounded-lg border border-border-subtle bg-subtle px-3 py-2"
              >
                <div class="min-w-0 flex-1">
                  <p class="text-caption text-fg-muted">{{ topItem.title }}</p>
                  <p class="truncate text-body font-semibold text-fg">{{ topItem.deptName }}</p>
                </div>
                <div class="shrink-0 text-right">
                  <p class="text-body font-semibold text-primary">{{ topItem.valueText }}</p>
                  <el-tag
                    v-if="topItem.hasData"
                    :type="resolveRateTagType(topItem.momRate, topItem.momIsNew)"
                    size="small"
                    effect="plain"
                  >
                    {{ t('views.aiAnalytics.kpi.momLabel') }} {{ formatRateText(topItem.momRate, topItem.momIsNew) }}
                  </el-tag>
                </div>
              </div>
            </div>
          </template>
        </div>
      </section>

      <!-- 3. ECharts 同比/环比趋势叠加主图 -->
      <section class="rounded-xl border border-default bg-surface p-5 shadow-card">
        <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 class="text-subtitle font-semibold text-fg">
              {{ t('views.aiAnalytics.trend.title') }}
            </h2>
            <p class="mt-0.5 text-caption text-fg-muted">
              {{ t('views.aiAnalytics.trend.subtitle') }}
            </p>
          </div>
          <el-radio-group :model-value="trendMetric" size="small" @change="handleTrendMetricChange">
            <el-radio-button
              v-for="item in METRIC_OPTIONS"
              :key="item.value"
              :value="item.value"
            >
              {{ t(item.labelKey) }}
            </el-radio-button>
          </el-radio-group>
        </div>

        <div class="relative h-80 w-full">
          <div ref="trendChartRef" class="h-full w-full" />
          <div
            v-if="!trendLoading && (!trendData || trendData.points.length === 0)"
            class="absolute inset-0 flex items-center justify-center bg-surface"
          >
            <el-empty :description="t('views.aiAnalytics.trend.empty')" :image-size="64" />
          </div>
        </div>
      </section>

      <!-- 4. 左右双栏分析区：部门排行柱状图 + 模型占比环形图 -->
      <div class="grid gap-4 lg:grid-cols-2">
        <!-- 左：部门开销/调用排行横向柱状图（可下钻） -->
        <section class="rounded-xl border border-default bg-surface p-5 shadow-card">
          <div class="mb-3 flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 class="text-subtitle font-semibold text-fg">
                {{ t('views.aiAnalytics.deptRank.title') }}
              </h2>
              <p class="mt-0.5 text-caption text-fg-muted">
                {{ t('views.aiAnalytics.deptRank.subtitle') }}
              </p>
            </div>
            <el-radio-group :model-value="deptSortBy" size="small" @change="handleDeptSortChange">
              <el-radio-button
                v-for="item in SORT_OPTIONS"
                :key="item.value"
                :value="item.value"
              >
                {{ t(item.labelKey) }}
              </el-radio-button>
            </el-radio-group>
          </div>

          <div class="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border-subtle bg-subtle px-3 py-1.5">
            <el-breadcrumb separator="/">
              <el-breadcrumb-item>
                <el-button
                  link
                  size="small"
                  :type="drillPath.length === 0 ? 'primary' : 'info'"
                  @click="handleDrillReset"
                >
                  {{ t('views.aiAnalytics.deptRank.rootCrumb') }}
                </el-button>
              </el-breadcrumb-item>
              <el-breadcrumb-item
                v-for="(crumb, idx) in drillPath"
                :key="crumb.id"
              >
                <el-button
                  link
                  size="small"
                  :type="idx === drillPath.length - 1 ? 'primary' : 'info'"
                  @click="handleDrillTo(idx)"
                >
                  {{ crumb.name }}
                </el-button>
              </el-breadcrumb-item>
            </el-breadcrumb>

            <el-button
              v-if="drillPath.length > 0"
              size="small"
              link
              type="primary"
              @click="handleDrillBack"
            >
              <AppIcon icon="material-symbols:arrow-back" size="xs" class="mr-0.5" />
              {{ t('views.aiAnalytics.deptRank.backParent') }}
            </el-button>
          </div>

          <div class="relative h-80 w-full">
            <div ref="deptChartRef" class="h-full w-full" />
            <div
              v-if="!deptLoading && deptItems.length === 0"
              class="absolute inset-0 flex items-center justify-center bg-surface"
            >
              <el-empty :description="t('views.aiAnalytics.deptRank.empty')" :image-size="64" />
            </div>
          </div>
        </section>

        <!-- 右：模型/供应商占比环形图 -->
        <section class="rounded-xl border border-default bg-surface p-5 shadow-card">
          <div class="mb-3 flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 class="text-subtitle font-semibold text-fg">
                {{ t('views.aiAnalytics.modelShare.title') }}
              </h2>
              <p class="mt-0.5 text-caption text-fg-muted">
                {{ t('views.aiAnalytics.modelShare.subtitle') }}
              </p>
            </div>
            <div class="flex flex-wrap items-center gap-2">
              <el-tag type="primary" size="small" effect="light">
                {{ t('views.aiAnalytics.modelShare.remoteSummary') }}:
                {{ formatInteger(modelShare?.paid_calls ?? 0) }}
              </el-tag>
              <el-tag type="success" size="small" effect="light">
                {{ t('views.aiAnalytics.modelShare.localSummary') }}:
                {{ formatInteger(modelShare?.local_calls ?? 0) }}
              </el-tag>
            </div>
          </div>

          <div class="relative h-80 w-full">
            <div ref="modelChartRef" class="h-full w-full" />
            <div
              v-if="!modelLoading && modelItems.length === 0"
              class="absolute inset-0 flex items-center justify-center bg-surface"
            >
              <el-empty :description="t('views.aiAnalytics.modelShare.empty')" :image-size="64" />
            </div>
          </div>

          <div
            v-if="modelItems.length > 0"
            class="mt-3 flex flex-wrap gap-2 border-t border-border-subtle pt-3"
          >
            <div
              v-for="item in modelItems"
              :key="item.model_code"
              class="flex items-center gap-1.5 rounded-lg border border-border-subtle bg-subtle px-2.5 py-1 text-caption"
            >
              <span class="font-medium text-fg">{{ item.model_name || item.model_code }}</span>
              <el-tag :type="item.is_local ? 'success' : 'primary'" size="small" effect="plain">
                {{
                  item.is_local
                    ? t('views.aiAnalytics.modelShare.localTag')
                    : t('views.aiAnalytics.modelShare.remoteTag')
                }}
              </el-tag>
              <span class="text-fg-secondary">{{ formatCurrency(item.cost) }}</span>
            </div>
          </div>
        </section>
      </div>

      <!-- 5. 个人调用明细排行分页表 -->
      <section class="space-y-3">
        <div class="flex items-center justify-between">
          <h2 class="text-subtitle font-semibold text-fg">
            {{ t('views.aiAnalytics.users.title') }}
          </h2>
        </div>

        <CrudTable
          ref="userTableRef"
          v-model:query-items="userQueryItems"
          row-key="user_id"
          :extra-params="userTableExtraParams"
          :get-data="aiAnalyticsApi.getUsers"
        >
          <template #queryBar>
            <el-input
              v-model="userQueryItems.keyword"
              clearable
              class="w-56!"
              :placeholder="t('views.aiAnalytics.users.keywordPlaceholder')"
            />
            <el-select
              v-model="userQueryItems.sort_by"
              class="w-36!"
              @change="userTableRef?.handleSearch()"
            >
              <el-option
                v-for="item in SORT_OPTIONS"
                :key="item.value"
                :label="t(item.labelKey)"
                :value="item.value"
              />
            </el-select>
          </template>

          <el-table-column
            prop="username"
            :label="t('views.aiAnalytics.users.colUsername')"
            min-width="130"
            show-overflow-tooltip
          />
          <el-table-column
            prop="dept_name"
            :label="t('views.aiAnalytics.users.colDept')"
            min-width="150"
            show-overflow-tooltip
          >
            <template #default="{ row }">
              <span>{{ row.dept_name || t('views.aiAnalytics.users.unassignedDept') }}</span>
            </template>
          </el-table-column>
          <el-table-column
            prop="calls"
            :label="t('views.aiAnalytics.users.colCalls')"
            min-width="100"
            align="right"
          >
            <template #default="{ row }">{{ formatInteger(row.calls) }}</template>
          </el-table-column>
          <el-table-column
            prop="conversation_turns"
            :label="t('views.aiAnalytics.users.colTurns')"
            min-width="100"
            align="right"
          >
            <template #default="{ row }">{{ formatInteger(row.conversation_turns) }}</template>
          </el-table-column>
          <el-table-column
            prop="prompt_tokens"
            :label="t('views.aiAnalytics.users.colPromptTokens')"
            min-width="115"
            align="right"
          >
            <template #default="{ row }">{{ formatInteger(row.prompt_tokens) }}</template>
          </el-table-column>
          <el-table-column
            prop="completion_tokens"
            :label="t('views.aiAnalytics.users.colCompletionTokens')"
            min-width="115"
            align="right"
          >
            <template #default="{ row }">{{ formatInteger(row.completion_tokens) }}</template>
          </el-table-column>
          <el-table-column
            prop="total_tokens"
            :label="t('views.aiAnalytics.users.colTotalTokens')"
            min-width="115"
            align="right"
          >
            <template #default="{ row }">
              <span class="font-medium text-fg">{{ formatInteger(row.total_tokens) }}</span>
            </template>
          </el-table-column>
          <el-table-column
            prop="cost"
            :label="t('views.aiAnalytics.users.colCost')"
            min-width="120"
            align="right"
          >
            <template #default="{ row }">
              <span class="font-semibold text-primary">{{ formatCurrency(row.cost) }}</span>
            </template>
          </el-table-column>
          <el-table-column
            :label="t('views.aiAnalytics.users.colMomRate')"
            min-width="120"
            align="center"
          >
            <template #default="{ row }">
              <el-tag
                :type="resolveRateTagType(row.mom_rate, row.mom_is_new)"
                size="small"
                effect="light"
              >
                {{ formatRateText(row.mom_rate, row.mom_is_new) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column
            :label="t('views.aiAnalytics.users.colTopModel')"
            min-width="195"
            show-overflow-tooltip
          >
            <template #default="{ row }">
              <el-tag v-if="row.top_model_name || row.top_model_code" type="info" size="small" effect="plain">
                {{ row.top_model_name || row.top_model_code }}
              </el-tag>
              <span v-else class="text-fg-muted">{{ t('views.aiAnalytics.users.noTopModel') }}</span>
            </template>
          </el-table-column>
        </CrudTable>
      </section>
    </div>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import dayjs from 'dayjs'
import { useI18n } from 'vue-i18n'
import { aiAnalyticsApi, deptApi, triggerBlobDownload } from '@/api'
import CrudTable from '@/components/crud/CrudTable.vue'
import AppTreeSelect from '@/components/form/AppTreeSelect.vue'
import AppIcon from '@/components/icon/AppIcon.vue'
import PageContainer from '@/components/page/PageContainer.vue'
import {
  buildChartTextStyle,
  useECharts,
  type EChartsClickParams,
  type EChartsOption,
  type EChartsThemeTokens,
} from '@/composables/useECharts'
import type {
  AnalyticsBaseQuery,
  AnalyticsCurrency,
  AnalyticsGranularity,
  AnalyticsMetric,
  AnalyticsOverviewOut,
  AnalyticsSortBy,
  AnalyticsTrendOut,
  AnalyticsUserQuery,
  DeptRankOut,
  ModelShareOut,
  UserRankItem,
} from '@/types/aiAnalytics'
import type { CrudTableExpose } from '@/types/crud'
import type { DeptItem } from '@/types/system'
import { feedback } from '@/utils/feedback'

defineOptions({ name: 'SystemAiAnalytics' })

type DatePreset = '7d' | '30d' | 'thisMonth' | 'lastMonth' | 'custom'

interface DrillCrumb {
  id: number
  name: string
}

interface ModelOption {
  code: string
  name: string
}

interface KpiMetricCardView {
  kind: 'metric'
  key: string
  label: string
  value: string
  unit: string
  subline: string
  icon: string
  iconClass: string
  momRate: number | null
  momIsNew: boolean
  momPrevText: string
  yoyRate: number | null
  yoyIsNew: boolean
  yoyPrevText: string
}

interface KpiTopItemView {
  key: string
  title: string
  deptName: string
  valueText: string
  hasData: boolean
  momRate: number | null
  momIsNew: boolean
}

interface KpiTopDeptsCardView {
  kind: 'topDepts'
  key: string
  label: string
  icon: string
  iconClass: string
  topItems: KpiTopItemView[]
}

const DATE_PRESET_OPTIONS: ReadonlyArray<{ value: DatePreset; labelKey: string }> = [
  { value: '7d', labelKey: 'views.aiAnalytics.filters.preset7d' },
  { value: '30d', labelKey: 'views.aiAnalytics.filters.preset30d' },
  { value: 'thisMonth', labelKey: 'views.aiAnalytics.filters.presetThisMonth' },
  { value: 'lastMonth', labelKey: 'views.aiAnalytics.filters.presetLastMonth' },
  { value: 'custom', labelKey: 'views.aiAnalytics.filters.presetCustom' },
]

const GRANULARITY_OPTIONS: ReadonlyArray<{ value: AnalyticsGranularity; labelKey: string }> = [
  { value: 'day', labelKey: 'views.aiAnalytics.filters.granularityDay' },
  { value: 'week', labelKey: 'views.aiAnalytics.filters.granularityWeek' },
  { value: 'month', labelKey: 'views.aiAnalytics.filters.granularityMonth' },
]

const METRIC_OPTIONS: ReadonlyArray<{ value: AnalyticsMetric; labelKey: string }> = [
  { value: 'cost', labelKey: 'views.aiAnalytics.trend.metricCost' },
  { value: 'calls', labelKey: 'views.aiAnalytics.trend.metricCalls' },
  { value: 'tokens', labelKey: 'views.aiAnalytics.trend.metricTokens' },
]

const SORT_OPTIONS: ReadonlyArray<{ value: AnalyticsSortBy; labelKey: string }> = [
  { value: 'cost', labelKey: 'views.aiAnalytics.deptRank.sortCost' },
  { value: 'calls', labelKey: 'views.aiAnalytics.deptRank.sortCalls' },
  { value: 'tokens', labelKey: 'views.aiAnalytics.deptRank.sortTokens' },
]

const { t } = useI18n()

function resolvePresetRange(preset: Exclude<DatePreset, 'custom'>): [string, string] {
  const today = dayjs()
  if (preset === '7d') {
    return [today.subtract(6, 'day').format('YYYY-MM-DD'), today.format('YYYY-MM-DD')]
  }
  if (preset === '30d') {
    return [today.subtract(29, 'day').format('YYYY-MM-DD'), today.format('YYYY-MM-DD')]
  }
  if (preset === 'thisMonth') {
    return [today.startOf('month').format('YYYY-MM-DD'), today.format('YYYY-MM-DD')]
  }
  const lastMonth = today.subtract(1, 'month')
  return [lastMonth.startOf('month').format('YYYY-MM-DD'), lastMonth.endOf('month').format('YYYY-MM-DD')]
}

const datePreset = ref<DatePreset>('30d')
const dateRange = ref<[string, string]>(resolvePresetRange('30d'))
const granularity = ref<AnalyticsGranularity>('day')
const selectedDeptId = ref<number | undefined>(undefined)
const includeChildren = ref(true)
const selectedModelCode = ref<string | undefined>(undefined)
const currency = ref<AnalyticsCurrency>('CNY')

const trendMetric = ref<AnalyticsMetric>('cost')
const deptSortBy = ref<AnalyticsSortBy>('cost')
const drillPath = ref<DrillCrumb[]>([])

const deptTree = ref<DeptItem[]>([])
const knownModels = ref<ModelOption[]>([])

const loading = ref(false)
const trendLoading = ref(false)
const deptLoading = ref(false)
const modelLoading = ref(false)
const exporting = ref(false)

const overview = ref<AnalyticsOverviewOut | null>(null)
const trendData = ref<AnalyticsTrendOut | null>(null)
const deptRank = ref<DeptRankOut | null>(null)
const modelShare = ref<ModelShareOut | null>(null)

const userTableRef = ref<CrudTableExpose<UserRankItem> | null>(null)
const userQueryItems = ref<AnalyticsUserQuery>({
  keyword: '',
  sort_by: 'cost',
})

const currentParentDeptId = computed<number | undefined>(() =>
  drillPath.value.at(-1)?.id,
)

const baseFilterParams = computed<AnalyticsBaseQuery>(() => ({
  start_date: dateRange.value[0],
  end_date: dateRange.value[1],
  dept_id: selectedDeptId.value,
  include_children: includeChildren.value,
  model_code: selectedModelCode.value || undefined,
  currency: currency.value,
}))

const userTableExtraParams = computed<Record<string, unknown>>(() => ({
  ...baseFilterParams.value,
}))

const deptItems = computed(() => deptRank.value?.items ?? [])
const modelItems = computed(() => modelShare.value?.items ?? [])

const currencySymbol = computed(() => (currency.value === 'USD' ? '$' : '¥'))

function formatInteger(val: number): string {
  return Math.round(val).toLocaleString('en-US')
}

function formatCompactTokens(val: number): string {
  if (val >= 1_000_000) {
    return `${(val / 1_000_000).toFixed(2)}M`
  }
  if (val >= 1_000) {
    return `${(val / 1_000).toFixed(1)}K`
  }
  return formatInteger(val)
}

function formatCurrency(val: number): string {
  const digits = val > 0 && val < 0.01 ? 4 : 2
  return `${currencySymbol.value}${val.toLocaleString('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })}`
}

function formatMetricValue(val: number, metric: AnalyticsMetric): string {
  if (metric === 'cost') return formatCurrency(val)
  if (metric === 'tokens') return formatInteger(val)
  return formatInteger(val)
}

function formatRateText(rate: number | null, isNew: boolean): string {
  if (isNew || rate === null) return t('views.aiAnalytics.kpi.newBadge')
  if (rate === 0) return t('views.aiAnalytics.kpi.flatRate')
  const sign = rate > 0 ? '+' : ''
  return `${sign}${rate.toFixed(2)}%`
}

function resolveRateTagType(
  rate: number | null,
  isNew: boolean,
): 'success' | 'danger' | 'warning' | 'info' {
  if (isNew || rate === null) return 'warning'
  if (rate === 0) return 'info'
  return rate > 0 ? 'danger' : 'success'
}

const kpiCards = computed<Array<KpiMetricCardView | KpiTopDeptsCardView>>(() => {
  const data = overview.value
  const cost = data?.total_cost
  const calls = data?.total_calls
  const tokens = data?.total_tokens
  const users = data?.active_users
  const topCost = data?.top_cost_dept
  const topCalls = data?.top_calls_dept

  return [
    {
      kind: 'metric',
      key: 'totalCost',
      label: t('views.aiAnalytics.kpi.totalCost'),
      value: cost ? formatCurrency(cost.current) : '-',
      unit: currency.value,
      subline: '',
      icon: 'carbon:currency',
      iconClass: 'bg-primary-soft text-primary',
      momRate: cost?.mom_rate ?? 0,
      momIsNew: cost?.mom_is_new ?? false,
      momPrevText: cost ? formatCurrency(cost.mom_prev) : '-',
      yoyRate: cost?.yoy_rate ?? 0,
      yoyIsNew: cost?.yoy_is_new ?? false,
      yoyPrevText: cost ? formatCurrency(cost.yoy_prev) : '-',
    },
    {
      kind: 'metric',
      key: 'totalCalls',
      label: t('views.aiAnalytics.kpi.totalCalls'),
      value: calls ? formatInteger(calls.current) : '-',
      unit: t('views.aiAnalytics.kpi.callsUnit'),
      subline: '',
      icon: 'carbon:api',
      iconClass: 'bg-success-soft text-success',
      momRate: calls?.mom_rate ?? 0,
      momIsNew: calls?.mom_is_new ?? false,
      momPrevText: calls ? formatInteger(calls.mom_prev) : '-',
      yoyRate: calls?.yoy_rate ?? 0,
      yoyIsNew: calls?.yoy_is_new ?? false,
      yoyPrevText: calls ? formatInteger(calls.yoy_prev) : '-',
    },
    {
      kind: 'metric',
      key: 'totalTokens',
      label: t('views.aiAnalytics.kpi.totalTokensAndUsers'),
      value: tokens ? formatCompactTokens(tokens.current) : '-',
      unit: t('views.aiAnalytics.kpi.tokensLabel'),
      subline: users
        ? `${t('views.aiAnalytics.kpi.activeUsersLabel')}: ${formatInteger(users.current)} ${t('views.aiAnalytics.kpi.usersUnit')}`
        : '',
      icon: 'carbon:chart-multitype',
      iconClass: 'bg-info-soft text-info',
      momRate: tokens?.mom_rate ?? 0,
      momIsNew: tokens?.mom_is_new ?? false,
      momPrevText: tokens ? formatInteger(tokens.mom_prev) : '-',
      yoyRate: tokens?.yoy_rate ?? 0,
      yoyIsNew: tokens?.yoy_is_new ?? false,
      yoyPrevText: tokens ? formatInteger(tokens.yoy_prev) : '-',
    },
    {
      kind: 'topDepts',
      key: 'topDepts',
      label: t('views.aiAnalytics.kpi.topDepts'),
      icon: 'carbon:trophy',
      iconClass: 'bg-warning-soft text-warning',
      topItems: [
        {
          key: 'topCost',
          title: t('views.aiAnalytics.kpi.topCostDept'),
          deptName: topCost?.dept_name || t('views.aiAnalytics.kpi.noDeptData'),
          valueText: topCost ? formatCurrency(topCost.cost) : '-',
          hasData: Boolean(topCost),
          momRate: topCost?.mom_rate ?? 0,
          momIsNew: topCost?.mom_is_new ?? false,
        },
        {
          key: 'topCalls',
          title: t('views.aiAnalytics.kpi.topCallsDept'),
          deptName: topCalls?.dept_name || t('views.aiAnalytics.kpi.noDeptData'),
          valueText: topCalls
            ? `${formatInteger(topCalls.calls)} ${t('views.aiAnalytics.kpi.callsUnit')}`
            : '-',
          hasData: Boolean(topCalls),
          momRate: topCalls?.mom_rate ?? 0,
          momIsNew: topCalls?.mom_is_new ?? false,
        },
      ],
    },
  ]
})

function escapeHtml(text: string): string {
  return text
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
}

// 1. 同比/环比趋势叠加主图
const trendChartRef = ref<HTMLElement | null>(null)
useECharts(trendChartRef, (theme: EChartsThemeTokens): EChartsOption | null => {
  const data = trendData.value
  if (!data || data.points.length === 0) return null

  const metric = trendMetric.value
  const labelCurrent = t('views.aiAnalytics.trend.seriesCurrent')
  const labelMom = t('views.aiAnalytics.trend.seriesMom')
  const labelYoy = t('views.aiAnalytics.trend.seriesYoy')
  const captionText = buildChartTextStyle(theme.textSecondary, theme.captionSize)
  const tooltipText = buildChartTextStyle(theme.textPrimary, theme.captionSize)

  return {
    tooltip: {
      trigger: 'axis',
      backgroundColor: theme.bgElevated,
      borderColor: theme.borderDefault,
      borderWidth: 1,
      textStyle: tooltipText,
      axisPointer: {
        type: 'line',
        lineStyle: { color: theme.borderDefault, type: 'dashed' },
      },
      formatter(params) {
        const list = Array.isArray(params) ? params : [params]
        const first = list[0]
        const idx = typeof first?.dataIndex === 'number' ? first.dataIndex : -1
        const point = data.points[idx]
        if (!point) return ''
        const momTag = formatRateText(point.mom_rate, point.mom_is_new)
        const yoyTag = formatRateText(point.yoy_rate, point.yoy_is_new)
        return [
          `<div><strong>${escapeHtml(point.label)}</strong></div>`,
          `<div>${escapeHtml(labelCurrent)}: <strong>${escapeHtml(formatMetricValue(point.current, metric))}</strong></div>`,
          `<div>${escapeHtml(labelMom)}: ${escapeHtml(formatMetricValue(point.mom, metric))} (${escapeHtml(momTag)})</div>`,
          `<div>${escapeHtml(labelYoy)}: ${escapeHtml(formatMetricValue(point.yoy, metric))} (${escapeHtml(yoyTag)})</div>`,
        ].join('')
      },
    },
    legend: {
      top: 0,
      right: 8,
      textStyle: captionText,
      data: [labelCurrent, labelMom, labelYoy],
    },
    grid: {
      left: 16,
      right: 20,
      top: 40,
      bottom: 16,
      containLabel: true,
    },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: data.labels,
      axisLine: { lineStyle: { color: theme.borderDefault } },
      axisLabel: captionText,
    },
    yAxis: {
      type: 'value',
      splitLine: { lineStyle: { color: theme.borderSubtle, type: 'dashed' } },
      axisLabel: {
        ...captionText,
        formatter: (value: number) =>
          metric === 'cost' ? `${currencySymbol.value}${value}` : formatCompactTokens(value),
      },
    },
    series: [
      {
        name: labelCurrent,
        type: 'line',
        smooth: true,
        symbol: 'circle',
        symbolSize: 6,
        data: data.current_series,
        itemStyle: { color: theme.primary },
        lineStyle: { color: theme.primary, width: 2.5, type: 'solid' },
        areaStyle: { color: theme.primary, opacity: 0.1 },
      },
      {
        name: labelMom,
        type: 'line',
        smooth: true,
        symbol: 'none',
        data: data.mom_series,
        itemStyle: { color: theme.info },
        lineStyle: { color: theme.info, width: 1.8, type: 'dashed' },
      },
      {
        name: labelYoy,
        type: 'line',
        smooth: true,
        symbol: 'none',
        data: data.yoy_series,
        itemStyle: { color: theme.warning },
        lineStyle: { color: theme.warning, width: 1.8, type: [6, 4, 2, 4] },
      },
    ],
  }
})

// 2. 部门开销/调用排行横向柱状图（点击柱条下钻）
const deptChartRef = ref<HTMLElement | null>(null)
const reversedDeptItems = computed(() => [...deptItems.value].reverse())

function handleDeptBarClick(params: EChartsClickParams): void {
  const idx = params.dataIndex
  if (typeof idx !== 'number') return
  const item = reversedDeptItems.value[idx]
  if (!item || !item.has_children || item.dept_id === null) return
  drillPath.value = [...drillPath.value, { id: item.dept_id, name: item.dept_name }]
  void fetchDepartments()
}

useECharts(
  deptChartRef,
  (theme: EChartsThemeTokens): EChartsOption | null => {
    const items = reversedDeptItems.value
    if (items.length === 0) return null

    const sortBy = deptSortBy.value
    const captionText = buildChartTextStyle(theme.textSecondary, theme.captionSize)
    const tooltipText = buildChartTextStyle(theme.textPrimary, theme.captionSize)

    const values = items.map((item) => {
      const value = sortBy === 'cost' ? item.cost : sortBy === 'calls' ? item.calls : item.total_tokens
      return {
        value,
        itemStyle: {
          color: item.has_children ? theme.primary : item.dept_id === null ? theme.info : theme.primaryLight,
          borderRadius: [0, 6, 6, 0],
        },
        cursor: item.has_children && item.dept_id !== null ? 'pointer' : 'default',
      }
    })

    return {
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: theme.bgElevated,
        borderColor: theme.borderDefault,
        borderWidth: 1,
        textStyle: tooltipText,
        formatter(params) {
          const first = Array.isArray(params) ? params[0] : params
          const idx = typeof first?.dataIndex === 'number' ? first.dataIndex : -1
          const item = items[idx]
          if (!item) return ''
          const lines = [
            `<div><strong>${escapeHtml(item.dept_name || t('views.aiAnalytics.deptRank.unassigned'))}</strong></div>`,
            `<div>${escapeHtml(t('views.aiAnalytics.modelShare.costLabel'))}: ${escapeHtml(formatCurrency(item.cost))}</div>`,
            `<div>${escapeHtml(t('views.aiAnalytics.modelShare.callsLabel'))}: ${escapeHtml(formatInteger(item.calls))}</div>`,
            `<div>${escapeHtml(t('views.aiAnalytics.modelShare.tokensLabel'))}: ${escapeHtml(formatInteger(item.total_tokens))}</div>`,
            `<div>${escapeHtml(t('views.aiAnalytics.deptRank.shareLabel'))}: ${item.share_rate.toFixed(2)}%</div>`,
            `<div>${escapeHtml(t('views.aiAnalytics.kpi.momLabel'))}: ${escapeHtml(formatRateText(item.mom_rate, item.mom_is_new))} · ${escapeHtml(t('views.aiAnalytics.kpi.yoyLabel'))}: ${escapeHtml(formatRateText(item.yoy_rate, item.yoy_is_new))}</div>`,
          ]
          if (item.has_children && item.dept_id !== null) {
            lines.push(`<div>(${escapeHtml(t('views.aiAnalytics.deptRank.drillHint'))})</div>`)
          }
          return lines.join('')
        },
      },
      grid: {
        left: 12,
        right: 28,
        top: 12,
        bottom: 12,
        containLabel: true,
      },
      xAxis: {
        type: 'value',
        splitLine: { lineStyle: { color: theme.borderSubtle, type: 'dashed' } },
        axisLabel: {
          ...captionText,
          formatter: (value: number) =>
            sortBy === 'cost' ? `${currencySymbol.value}${value}` : formatCompactTokens(value),
        },
      },
      yAxis: {
        type: 'category',
        data: items.map((item) => item.dept_name || t('views.aiAnalytics.deptRank.unassigned')),
        axisLine: { lineStyle: { color: theme.borderDefault } },
        axisLabel: captionText,
      },
      series: [
        {
          type: 'bar',
          barMaxWidth: 22,
          data: values,
        },
      ],
    }
  },
  { onClick: handleDeptBarClick },
)

// 3. 模型/供应商占比环形图
const modelChartRef = ref<HTMLElement | null>(null)
useECharts(modelChartRef, (theme: EChartsThemeTokens): EChartsOption | null => {
  const data = modelShare.value
  if (!data || data.items.length === 0) return null

  const useCost = data.total_cost > 0
  const captionText = buildChartTextStyle(theme.textSecondary, theme.captionSize)
  const tooltipText = buildChartTextStyle(theme.textPrimary, theme.captionSize)

  return {
    color: theme.palette,
    tooltip: {
      trigger: 'item',
      backgroundColor: theme.bgElevated,
      borderColor: theme.borderDefault,
      borderWidth: 1,
      textStyle: tooltipText,
      formatter(params) {
        const first = Array.isArray(params) ? params[0] : params
        const idx = typeof first?.dataIndex === 'number' ? first.dataIndex : -1
        const item = data.items[idx]
        if (!item) return ''
        const tag = item.is_local
          ? t('views.aiAnalytics.modelShare.localTag')
          : t('views.aiAnalytics.modelShare.remoteTag')
        const share = useCost ? item.cost_share_rate : item.calls_share_rate
        return [
          `<div><strong>${escapeHtml(item.model_name || item.model_code)}</strong> [${escapeHtml(tag)}]</div>`,
          `<div>${escapeHtml(t('views.aiAnalytics.modelShare.costLabel'))}: ${escapeHtml(formatCurrency(item.cost))}</div>`,
          `<div>${escapeHtml(t('views.aiAnalytics.modelShare.callsLabel'))}: ${escapeHtml(formatInteger(item.calls))}</div>`,
          `<div>${escapeHtml(t('views.aiAnalytics.modelShare.tokensLabel'))}: ${escapeHtml(formatInteger(item.total_tokens))}</div>`,
          `<div>${escapeHtml(t('views.aiAnalytics.modelShare.shareLabel'))}: ${share.toFixed(2)}%</div>`,
        ].join('')
      },
    },
    legend: {
      bottom: 0,
      type: 'scroll',
      textStyle: captionText,
    },
    series: [
      {
        type: 'pie',
        radius: ['48%', '72%'],
        center: ['50%', '44%'],
        avoidLabelOverlap: true,
        itemStyle: {
          borderColor: theme.bgSurface,
          borderWidth: 2,
          borderRadius: 6,
        },
        label: {
          ...captionText,
          formatter: '{b}\n{d}%',
        },
        data: data.items.map((item) => ({
          name: item.model_name || item.model_code,
          value: useCost ? item.cost : item.calls,
        })),
      },
    ],
  }
})

async function fetchDeptTree(): Promise<void> {
  const res = await deptApi.getList()
  deptTree.value = res.data
}

async function fetchOverview(): Promise<void> {
  const res = await aiAnalyticsApi.getOverview(baseFilterParams.value)
  overview.value = res.data
}

async function fetchTrend(): Promise<void> {
  trendLoading.value = true
  try {
    const res = await aiAnalyticsApi.getTrend({
      ...baseFilterParams.value,
      granularity: granularity.value,
      metric: trendMetric.value,
    })
    trendData.value = res.data
  } finally {
    trendLoading.value = false
  }
}

async function fetchDepartments(): Promise<void> {
  deptLoading.value = true
  try {
    const res = await aiAnalyticsApi.getDepartments({
      ...baseFilterParams.value,
      parent_dept_id: currentParentDeptId.value,
      sort_by: deptSortBy.value,
    })
    deptRank.value = res.data
  } finally {
    deptLoading.value = false
  }
}

async function fetchModels(): Promise<void> {
  modelLoading.value = true
  try {
    const res = await aiAnalyticsApi.getModels(baseFilterParams.value)
    modelShare.value = res.data
    // 合并已知模型列表，确保筛选某个模型或无 ai_model:list 权限时下拉仍可用
    const map = new Map<string, string>()
    for (const option of knownModels.value) {
      map.set(option.code, option.name)
    }
    for (const item of res.data.items) {
      map.set(item.model_code, item.model_name || item.model_code)
    }
    knownModels.value = Array.from(map.entries()).map(([code, name]) => ({ code, name }))
  } finally {
    modelLoading.value = false
  }
}

async function reloadAll(): Promise<void> {
  loading.value = true
  try {
    await Promise.all([
      fetchOverview(),
      fetchTrend(),
      fetchDepartments(),
      fetchModels(),
      userTableRef.value?.handleSearch(),
    ])
  } finally {
    loading.value = false
  }
}

function handlePresetChange(value: string | number | boolean | undefined): void {
  if (value === '7d' || value === '30d' || value === 'thisMonth' || value === 'lastMonth') {
    dateRange.value = resolvePresetRange(value)
    granularity.value = 'day'
    void reloadAll()
  }
}

function handleCustomDateChange(value: unknown): void {
  if (Array.isArray(value) && value.length === 2 && typeof value[0] === 'string' && typeof value[1] === 'string') {
    dateRange.value = [value[0], value[1]]
    datePreset.value = 'custom'
    void reloadAll()
  }
}

function handleIncludeChildrenChange(value: string | number | boolean): void {
  includeChildren.value = Boolean(value)
  void reloadAll()
}

function handleCurrencyChange(value: string | number | boolean | undefined): void {
  if (value === 'CNY' || value === 'USD') {
    currency.value = value
    void reloadAll()
  }
}

function handleTrendMetricChange(value: string | number | boolean | undefined): void {
  if (value === 'cost' || value === 'calls' || value === 'tokens') {
    trendMetric.value = value
    void fetchTrend()
  }
}

function handleDeptSortChange(value: string | number | boolean | undefined): void {
  if (value === 'cost' || value === 'calls' || value === 'tokens') {
    deptSortBy.value = value
    void fetchDepartments()
  }
}

function handleDeptFilterChange(): void {
  drillPath.value = []
  void reloadAll()
}

function handleGlobalFilterChange(): void {
  void reloadAll()
}

function handleDrillReset(): void {
  if (drillPath.value.length === 0) return
  drillPath.value = []
  void fetchDepartments()
}

function handleDrillTo(idx: number): void {
  if (idx === drillPath.value.length - 1) return
  drillPath.value = drillPath.value.slice(0, idx + 1)
  void fetchDepartments()
}

function handleDrillBack(): void {
  if (drillPath.value.length === 0) return
  drillPath.value = drillPath.value.slice(0, -1)
  void fetchDepartments()
}

async function handleExportCsv(): Promise<void> {
  exporting.value = true
  try {
    const blob = await aiAnalyticsApi.exportCsv({
      ...baseFilterParams.value,
      parent_dept_id: currentParentDeptId.value,
      keyword: userQueryItems.value.keyword || undefined,
      sort_by: userQueryItems.value.sort_by,
    })
    const filename = `ai-analytics-${dateRange.value[0]}_${dateRange.value[1]}-${currency.value}.csv`
    triggerBlobDownload(blob, filename)
    feedback.message.success(t('views.aiAnalytics.filters.exportSuccess'))
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error)
    feedback.message.error(t('views.aiAnalytics.filters.exportFailed', { detail }))
  } finally {
    exporting.value = false
  }
}

onMounted(() => {
  void fetchDeptTree()
  void reloadAll()
})
</script>

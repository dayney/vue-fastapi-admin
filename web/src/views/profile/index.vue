<template>
  <PageContainer :title="t('views.profile.title')">
    <div class="rounded-xl border border-default bg-surface p-6 shadow-card">
      <el-tabs v-model="activeTab">
        <el-tab-pane :label="t('views.profile.basicTab')" name="basic">
          <el-form
            ref="infoFormRef"
            :model="infoForm"
            :rules="infoRules"
            label-width="110px"
            class="mt-4 max-w-lg"
          >
            <el-form-item :label="t('views.profile.avatar')">
              <el-avatar :size="72" :src="infoForm.avatar">
                {{ infoForm.username.slice(0, 1).toUpperCase() }}
              </el-avatar>
            </el-form-item>

            <el-form-item :label="t('views.profile.username')" prop="username">
              <el-input
                v-model="infoForm.username"
                :placeholder="t('views.profile.usernamePlaceholder')"
                clearable
              />
            </el-form-item>

            <el-form-item :label="t('views.profile.email')" prop="email">
              <el-input
                v-model="infoForm.email"
                :placeholder="t('views.profile.emailPlaceholder')"
                clearable
              />
            </el-form-item>

            <el-form-item>
              <el-button type="primary" :loading="infoLoading" @click="handleUpdateProfile">
                {{ t('views.profile.updateProfileBtn') }}
              </el-button>
            </el-form-item>
          </el-form>
        </el-tab-pane>

        <el-tab-pane :label="t('views.profile.passwordTab')" name="password">
          <el-form
            ref="passwordFormRef"
            :model="passwordForm"
            :rules="passwordRules"
            label-width="140px"
            class="mt-4 max-w-lg"
          >
            <el-form-item :label="t('views.profile.oldPassword')" prop="old_password">
              <el-input
                v-model="passwordForm.old_password"
                type="password"
                show-password
                :placeholder="t('views.profile.oldPasswordPlaceholder')"
              />
            </el-form-item>

            <el-form-item :label="t('views.profile.newPassword')" prop="new_password">
              <el-input
                v-model="passwordForm.new_password"
                type="password"
                show-password
                :disabled="!passwordForm.old_password"
                :placeholder="t('views.profile.newPasswordPlaceholder')"
              />
            </el-form-item>

            <el-form-item :label="t('views.profile.confirmPassword')" prop="confirm_password">
              <el-input
                v-model="passwordForm.confirm_password"
                type="password"
                show-password
                :disabled="!passwordForm.new_password"
                :placeholder="t('views.profile.confirmPasswordPlaceholder')"
              />
            </el-form-item>

            <el-form-item>
              <el-button type="primary" :loading="passwordLoading" @click="handleUpdatePassword">
                {{ t('views.profile.updatePasswordBtn') }}
              </el-button>
            </el-form-item>
          </el-form>
        </el-tab-pane>
      </el-tabs>
    </div>
  </PageContainer>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import type { FormInstance, FormRules } from 'element-plus'
import { useI18n } from 'vue-i18n'
import { authApi, userApi } from '@/api'
import PageContainer from '@/components/page/PageContainer.vue'
import { useUserStore } from '@/stores'
import { feedback } from '@/utils/feedback'

defineOptions({ name: 'Profile' })

const { t } = useI18n()
const userStore = useUserStore()
const activeTab = ref<string | number>('basic')

const infoFormRef = ref<FormInstance | null>(null)
const infoLoading = ref(false)
const infoForm = reactive({
  avatar: userStore.avatar,
  username: userStore.name,
  email: userStore.email,
})

const EMAIL_RE = /^[a-zA-Z0-9._-]+@[a-zA-Z0-9_-]+(\.[a-zA-Z0-9_-]+)+$/

const infoRules = computed<FormRules>(() => ({
  username: [{ required: true, message: t('views.profile.usernameRequired'), trigger: 'blur' }],
  email: [
    { required: true, message: t('views.profile.emailRequired'), trigger: 'blur' },
    {
      trigger: 'blur',
      validator: (_rule, value: string, callback) => {
        if (!EMAIL_RE.test(value)) {
          callback(new Error(t('views.profile.emailInvalid')))
          return
        }
        callback()
      },
    },
  ],
}))

async function handleUpdateProfile(): Promise<void> {
  const formEl = infoFormRef.value
  if (!formEl) return
  const valid = await formEl
    .validate()
    .then(() => true)
    .catch(() => false)
  if (!valid || !userStore.userId) return

  // ⚠️ [Bug Fix] 原逻辑在 validate 之前设置 isLoading = true，校验失败时直接 return 导致永久 loading
  // 原因：loading 开关与校验逻辑顺序倒置，且缺少 finally 兜底
  // 修复：先完成表单校验，再进入 try...finally 控制 loading 生命周期
  infoLoading.value = true
  try {
    const res = await userApi.update({
      id: userStore.userId,
      username: infoForm.username.trim(),
      email: infoForm.email.trim(),
      is_active: userStore.isActive,
      is_superuser: userStore.isSuperUser,
      role_ids: userStore.roles.map((role) => role.id),
    })
    userStore.setUserInfo({
      username: infoForm.username.trim(),
      email: infoForm.email.trim(),
    })
    feedback.message.success(res.msg || t('views.profile.profileUpdateSuccess'))
  } finally {
    infoLoading.value = false
  }
}

const passwordFormRef = ref<FormInstance | null>(null)
const passwordLoading = ref(false)
const passwordForm = reactive({
  old_password: '',
  new_password: '',
  confirm_password: '',
})

const passwordRules = computed<FormRules>(() => ({
  old_password: [{ required: true, message: t('views.profile.oldPasswordRequired'), trigger: 'blur' }],
  new_password: [{ required: true, message: t('views.profile.newPasswordRequired'), trigger: 'blur' }],
  confirm_password: [
    { required: true, message: t('views.profile.confirmPasswordRequired'), trigger: 'blur' },
    {
      trigger: ['blur', 'change'],
      validator: (_rule, value: string, callback) => {
        if (value !== passwordForm.new_password) {
          callback(new Error(t('views.profile.passwordMismatch')))
          return
        }
        callback()
      },
    },
  ],
}))

async function handleUpdatePassword(): Promise<void> {
  const formEl = passwordFormRef.value
  if (!formEl) return
  const valid = await formEl
    .validate()
    .then(() => true)
    .catch(() => false)
  if (!valid) return

  passwordLoading.value = true
  try {
    const res = await authApi.updatePassword({
      old_password: passwordForm.old_password,
      new_password: passwordForm.new_password,
    })
    feedback.message.success(res.msg || t('views.profile.passwordUpdateSuccess'))
    passwordForm.old_password = ''
    passwordForm.new_password = ''
    passwordForm.confirm_password = ''
    formEl.resetFields()
  } finally {
    passwordLoading.value = false
  }
}
</script>

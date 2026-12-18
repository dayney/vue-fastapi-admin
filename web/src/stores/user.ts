import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { authApi } from '@/api'
import type { UserInfo } from '@/types/auth'
import { clearAuthTokens } from '@/utils/auth'
import { resetRouter, toLogin } from '@/router'
import { useTagsStore } from './tags'
import { usePermissionStore } from './permission'

export const useUserStore = defineStore('user', () => {
  const userInfo = ref<Partial<UserInfo>>({})

  const userId = computed(() => userInfo.value.id)
  const name = computed(() => userInfo.value.username ?? '')
  const nickname = computed(() => userInfo.value.nickname ?? '')
  const email = computed(() => userInfo.value.email ?? '')
  const avatar = computed(() => userInfo.value.avatar ?? '')
  const roles = computed(() => userInfo.value.roles ?? [])
  const isSuperUser = computed(() => Boolean(userInfo.value.is_superuser))
  const status = computed(() => userInfo.value.status ?? 0)
  const isActive = computed(() =>
    userInfo.value.status !== undefined
      ? userInfo.value.status === 0
      : (userInfo.value.is_active ?? true),
  )
  const mustChangePassword = computed(() => Boolean(userInfo.value.must_change_password))

  async function getUserInfo(): Promise<UserInfo> {
    const res = await authApi.getUserInfo()
    userInfo.value = res.data
    return res.data
  }

  function setUserInfo(patch: Partial<UserInfo>): void {
    userInfo.value = { ...userInfo.value, ...patch }
  }

  async function logout(): Promise<void> {
    const tagsStore = useTagsStore()
    const permissionStore = usePermissionStore()
    clearAuthTokens()
    tagsStore.resetTags()
    permissionStore.resetPermission()
    resetRouter()
    userInfo.value = {}
    await toLogin()
  }

  return {
    userInfo,
    userId,
    name,
    nickname,
    email,
    avatar,
    roles,
    isSuperUser,
    status,
    isActive,
    mustChangePassword,
    getUserInfo,
    setUserInfo,
    logout,
  }
})

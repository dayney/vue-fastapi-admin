import { ElMessage, ElMessageBox, ElNotification, type ElMessageBoxOptions, type MessageOptions } from 'element-plus'
import NProgress from 'nprogress'
import { i18n } from '@/i18n'

NProgress.configure({ showSpinner: false })

export const feedback = {
  message: {
    success(message: string, options?: Partial<MessageOptions>) {
      return ElMessage.success({ message, duration: 2500, ...options })
    },
    error(message: string, options?: Partial<MessageOptions>) {
      return ElMessage.error({ message, duration: 3500, ...options })
    },
    warning(message: string, options?: Partial<MessageOptions>) {
      return ElMessage.warning({ message, duration: 3000, ...options })
    },
    info(message: string, options?: Partial<MessageOptions>) {
      return ElMessage.info({ message, duration: 2500, ...options })
    },
  },
  notification: ElNotification,
  confirm(message: string, title?: string, options?: ElMessageBoxOptions): Promise<void> {
    const { t } = i18n.global
    return ElMessageBox.confirm(message, title ?? t('common.confirmTitle'), {
      confirmButtonText: t('common.confirm'),
      cancelButtonText: t('common.cancel'),
      type: 'warning',
      closeOnClickModal: false,
      ...options,
    }).then(() => undefined)
  },
  progress: {
    start() {
      NProgress.start()
    },
    done() {
      NProgress.done()
    },
  },
}

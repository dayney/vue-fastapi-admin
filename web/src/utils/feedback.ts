import { ElMessage, ElMessageBox, ElNotification, type ElMessageBoxOptions, type MessageOptions } from 'element-plus'
import NProgress from 'nprogress'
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
    return ElMessageBox.confirm(message, title ?? '提示', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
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

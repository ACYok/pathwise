/**
 * 统一错误通知工具
 * 替换所有静默 catch 块，确保用户能看到错误提示
 */
import { message } from 'ant-design-vue'

/** 展示错误通知，同时 console.error 记录 */
export function notifyError(err: unknown, fallbackMsg = '操作失败，请稍后重试') {
  const msg = err instanceof Error ? err.message : fallbackMsg
  console.error('[notifyError]', err)
  message.error(msg)
}

/** 展示成功提示 */
export function notifySuccess(msg: string) {
  message.success(msg)
}

/** 展示警告提示 */
export function notifyWarning(msg: string) {
  message.warning(msg)
}

/** 展示信息提示 */
export function notifyInfo(msg: string) {
  message.info(msg)
}

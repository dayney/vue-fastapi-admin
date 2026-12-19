/**
 * 轻量类型安全领域变更事件总线
 * 用于 AI 助手完成写操作后通知当前活跃业务列表页静默刷新。
 */

export type DomainKey =
  | 'user'
  | 'role'
  | 'dept'
  | 'post'
  | 'menu'
  | 'api'
  | 'dict'
  | 'config'
  | 'notice'
  | 'job'
  | 'file'
  | (string & {})

export type DomainMutatedHandler = (domain: DomainKey) => void

const listeners = new Map<string, Set<DomainMutatedHandler>>()

/**
 * 广播指定业务域已发生变更
 */
export function emitDomainMutated(domain: DomainKey): void {
  const domainListeners = listeners.get(domain)
  if (domainListeners) {
    for (const cb of domainListeners) {
      cb(domain)
    }
  }
  const wildcardListeners = listeners.get('*')
  if (wildcardListeners) {
    for (const cb of wildcardListeners) {
      cb(domain)
    }
  }
}

/**
 * 订阅指定业务域变更事件，返回取消订阅函数
 */
export function onDomainMutated(domain: DomainKey | '*', cb: DomainMutatedHandler): () => void {
  let set = listeners.get(domain)
  if (!set) {
    set = new Set<DomainMutatedHandler>()
    listeners.set(domain, set)
  }
  set.add(cb)
  return () => {
    const current = listeners.get(domain)
    if (!current) return
    current.delete(cb)
    if (current.size === 0) {
      listeners.delete(domain)
    }
  }
}

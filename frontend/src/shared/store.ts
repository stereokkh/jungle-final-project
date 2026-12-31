import { useSyncExternalStore } from 'react'

// 화면을 옮겨 다녀도 남아야 하는 작은 상태. 새로 고치면 처음으로 돌아간다.
export function createStore<T>(value: T) {
  const listeners = new Set<() => void>()
  const get = () => value
  const subscribe = (listener: () => void) => {
    listeners.add(listener)
    return () => { listeners.delete(listener) }
  }
  return {
    get,
    subscribe,
    set(next: T) {
      value = next
      for (const listener of [...listeners]) listener()
    },
    use: () => useSyncExternalStore(subscribe, get),
  }
}

// 이 브라우저에 저장해서 새로 고쳐도 남는 상태. 저장이 막힌 브라우저에서는 새로 고칠 때까지만 남는다.
export function createSavedStore<T>(key: string, first: T) {
  const store = createStore(read())
  function read(): T {
    try {
      const text = localStorage.getItem(key)
      if (text === null) return first
      const saved = JSON.parse(text)
      return Array.isArray(first) ? saved : { ...first, ...saved } // 저장한 뒤에 새로 생긴 항목은 처음 값을 쓴다
    } catch {
      return first
    }
  }
  // 다른 탭에서 바꾼 것을 받는다. 받지 않으면 이 탭이 저장할 때 그 탭에서 바꾼 것이 사라진다.
  addEventListener('storage', (event) => { if (event.key === key) store.set(read()) })
  return {
    ...store,
    set(next: T) {
      store.set(next)
      try {
        localStorage.setItem(key, JSON.stringify(next))
      } catch {
        // 위에서 설명한 대로 그대로 쓴다
      }
    },
  }
}

// 이 탭에만 저장해서 새로 고쳐도 남는 상태. 탭을 닫으면 사라지고 다른 탭과 섞이지 않는다.
export function createTabStore<T>(key: string, first: T) {
  const store = createStore((() => {
    try { return JSON.parse(sessionStorage.getItem(key) ?? 'null') as T ?? first } catch { return first }
  })())
  return {
    ...store,
    set(next: T) {
      store.set(next)
      try {
        if (next === null) sessionStorage.removeItem(key)
        else sessionStorage.setItem(key, JSON.stringify(next))
      } catch {
        // 저장이 막힌 브라우저에서는 새로 고칠 때까지만 남는다
      }
    },
  }
}

import { EMPTY, OFF, shownKey, spokenKey } from './shortcuts'

// 단축키 하나. 눈으로는 기호로, 화면 낭독기로는 이름으로 읽힌다.
export default function ShortcutKey({ value, empty = false }: { value: string | null; empty?: boolean }) {
  if (value === null) return <span className="key-off">{empty ? EMPTY : OFF}</span>
  return <><kbd className="key" aria-hidden="true">{shownKey(value)}</kbd><span className="sr-only">{spokenKey(value)}</span></>
}

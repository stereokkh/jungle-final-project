import { OFF, shownKey, spokenKey } from './shortcuts'

// 단축키 하나. 눈으로는 기호로, 화면 낭독기로는 이름으로 읽힌다.
export default function ShortcutKey({ value }: { value: string | null }) {
  if (value === null) return <span className="key-off">{OFF}</span>
  return <><kbd className="key" aria-hidden="true">{shownKey(value)}</kbd><span className="sr-only">{spokenKey(value)}</span></>
}

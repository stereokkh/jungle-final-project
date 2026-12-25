import { useId, type ReactNode } from 'react'
import { speak, speaking, stopSpeaking } from '../../a11y/speech'
import Icon from '../../shared/Icon'

// 누르면 읽고, 읽는 동안에는 [그만 듣기]가 된다. 큰 버튼 아래의 한 줄 설명은 이름 다음에 읽힌다.
export default function ListenButton({ label, hint, text, big = false }: {
  label: string
  hint?: ReactNode
  text: () => string // 누를 때의 내용을 읽는다
  big?: boolean
}) {
  const name = useId()
  const reading = speaking.use() === name
  return (
    <button type="button" className={big ? 'listen' : 'wide-button'} onClick={() => (reading ? stopSpeaking() : speak(text(), undefined, name))}>
      <Icon name={reading ? 'close' : 'sound'} />{reading ? '그만 듣기' : label}{hint && !reading && <span>{hint}</span>}
    </button>
  )
}

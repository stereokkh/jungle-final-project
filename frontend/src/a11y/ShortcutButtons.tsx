import { useRef, useState } from 'react'
import { AFTER_FOCUS, announce } from './announce'
import ShortcutDialog from './ShortcutDialog'
import { shownKey, spokenKey, type Shortcuts } from './shortcuts'

// 단축키 하나를 바꾸고, 끄고, 기본값으로 되돌리는 버튼. 시청자 설정과 스튜디오 설정이 함께 쓴다.
// say는 눈으로도 보이게 알리는 방법이다(시청자 화면은 아래쪽 알림, 스튜디오는 announce).
export default function ShortcutButtons<Id extends string>({ keys, id, say, onlyOff = false }: { keys: Shortcuts<Id>; id: Id; say: (text: string) => void; onlyOff?: boolean }) {
  const [asking, setAsking] = useState(false)
  const changeRef = useRef<HTMLButtonElement>(null)
  const name = keys.nameOf(id)
  const off = keys.isOff(id)

  // 껐거나 바꾼 동안 그 키를 다른 기능에 주었으면 되돌릴 수 없으므로, 어느 것을 먼저 바꿔야 하는지 알린다
  function taken(key: string) {
    const other = keys.userOf(key, id)
    if (other) say(`지금 [${keys.nameOf(other)}]에서 쓰는 키입니다(${shownKey(keys.chosen(other))}). 그 단축키를 먼저 바꾸거나 끄세요.`)
    return other !== undefined
  }
  function flip() {
    const key = keys.chosen(id)
    if (off && taken(key)) return
    keys.save(id, { key, off: !off })
    announce(off ? `켰습니다. ${name}, ${spokenKey(key)}` : `껐습니다. ${name}`, { readOnly: true })
  }
  function reset() {
    const first = keys.firstOf(id)
    if (taken(first)) return
    keys.save(id, {})
    changeRef.current!.focus() // 누른 버튼은 사라진다
    setTimeout(() => announce(`기본값으로 되돌렸습니다. ${name}, ${spokenKey(first)}`, { readOnly: true }), AFTER_FOCUS)
  }
  return (
    <div className="shortcut-buttons">
      {!onlyOff && <button ref={changeRef} type="button" className="button" aria-label={`${name} 단축키 바꾸기`} onClick={() => setAsking(true)}>바꾸기</button>}
      <button type="button" className="button" aria-label={`${name} 단축키 ${off ? '켜기' : '끄기'}`} onClick={flip}>{off ? '켜기' : '끄기'}</button>
      {keys.isChanged(id) && <button type="button" className="button" aria-label={`${name} 단축키 기본값으로`} onClick={reset}>기본값으로</button>}
      {asking && (
        <ShortcutDialog
          name={name}
          now={keys.keyFor(id)}
          everywhere={keys.isEverywhere(id)}
          problem={(key) => keys.problem(id, key)}
          onSave={(key) => {
            keys.save(id, { key })
            say(`[${name}] 단축키를 바꿨습니다. 이제 ${shownKey(key)}입니다.`)
          }}
          onClose={() => setAsking(false)}
        />
      )}
    </div>
  )
}

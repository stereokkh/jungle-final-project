import { useRef, useState } from 'react'
import { AFTER_FOCUS, announce } from './announce'
import ShortcutDialog from './ShortcutDialog'
import { shownKey, spokenKey, type Shortcuts } from './shortcuts'

// 단축키 하나를 바꾸고, 끄고, 기본값으로 되돌리는 버튼. 시청자 설정과 스튜디오 설정이 함께 쓴다.
// say는 눈으로도 보이게 알리는 방법이다(시청자 화면은 아래쪽 알림, 스튜디오는 announce). undo를 주면 시청자 화면은 [실행취소]를 함께 보여 준다.
export default function ShortcutButtons<Id extends string>({ keys, id, say, onlyOff = false }: { keys: Shortcuts<Id>; id: Id; say: (text: string, undo?: () => void) => void; onlyOff?: boolean }) {
  const [asking, setAsking] = useState<{ key: string | null } | null>(null) // key는 창을 열 때 이미 골라 둔 키
  const changeRef = useRef<HTMLButtonElement>(null)
  const name = keys.nameOf(id)
  const off = keys.isOff(id)

  // 껐거나 바꾼 동안 그 키를 다른 기능에 주었으면 바꿀지 묻는 창을 연다.
  // 숫자 열 개를 쓰는 기능은 그사이 숫자를 받은 기능이 여럿일 수 있으므로, 어느 것을 먼저 바꿔야 하는지 알린다
  function taken(key: string) {
    const other = keys.userOf(key, id)
    if (other === undefined) return false
    if (onlyOff) say(`지금 [${keys.nameOf(other)}]에서 쓰는 키입니다(${shownKey(keys.chosen(other))}). 그 단축키를 먼저 바꾸거나 끄세요.`)
    else setAsking({ key })
    return true
  }
  function flip() {
    const key = keys.chosen(id)
    if (off && taken(key)) return
    keys.save(id, { key, off: !off })
    announce(off ? `켰습니다. ${name}, ${spokenKey(key)}` : `껐습니다. ${name}`, { readOnly: true })
  }
  function reset() {
    const first = keys.firstOf(id)
    changeRef.current!.focus() // 누른 버튼은 사라진다. 묻는 창이 열려도 닫히면 여기로 돌아온다
    if (taken(first)) return
    keys.save(id, {})
    setTimeout(() => announce(`기본값으로 되돌렸습니다. ${name}, ${spokenKey(first)}`, { readOnly: true }), AFTER_FOCUS)
  }
  function change(key: string) {
    const before = keys.all()
    const other = keys.userOf(key, id)
    keys.give(id, key)
    say(`[${name}] 단축키를 바꿨습니다. 이제 ${shownKey(key)}입니다.${other === undefined ? '' : ` [${keys.nameOf(other)}]의 단축키는 ${keys.isOff(other) ? '껐습니다' : '비웠습니다'}.`}`, () => keys.set(before))
  }
  return (
    <div className="shortcut-buttons">
      {!onlyOff && <button ref={changeRef} type="button" className="button" aria-label={`${name} 단축키 바꾸기`} onClick={() => setAsking({ key: null })}>바꾸기</button>}
      {!keys.isEmpty(id) && <button type="button" className="button" aria-label={`${name} 단축키 ${off ? '켜기' : '끄기'}`} onClick={flip}>{off ? '켜기' : '끄기'}</button>}
      {keys.isChanged(id) && <button type="button" className="button" aria-label={`${name} 단축키 기본값으로`} onClick={reset}>기본값으로</button>}
      {asking && (
        <ShortcutDialog
          name={name}
          start={asking.key}
          now={keys.keyFor(id)}
          empty={keys.isEmpty(id)}
          everywhere={keys.isEverywhere(id)}
          problem={(key) => keys.problem(id, key)}
          question={(key) => keys.question(id, key)}
          onSave={change}
          onClose={() => setAsking(null)}
        />
      )}
    </div>
  )
}

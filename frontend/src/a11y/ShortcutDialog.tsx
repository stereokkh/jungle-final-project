import { useId, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { announce } from './announce'
import Modal from './Modal'
import { keyOf, shownKey, spokenKey } from './shortcuts'

const HELD = ['Control', 'Alt', 'AltGraph', 'Shift', 'Meta']

// 새 단축키를 받는 창. 누른 키를 바로 바꾸지 않고, 쓸 수 있는지 알린 뒤 [저장]을 눌러야 바꾼다.
// 다른 기능이 쓰는 키면 바꿀지 묻고, [바꾸기]를 누르면 그 기능의 단축키는 비운다.
export default function ShortcutDialog({ name, start, now, empty, everywhere, problem, question, onSave, onClose }: {
  name: string
  start: string | null // 창을 열 때 이미 골라 둔 키(켜거나 기본값으로 되돌리려는데 겹칠 때)
  now: string | null // 지금 쓰는 키. 꺼 두었거나 비었으면 null
  empty: boolean // 다른 기능에 키를 주어 비어 있는지
  everywhere: boolean // 화면 어디서나 듣는 단축키인지. 글자 하나로는 바꿀 수 없다
  problem: (key: string | null) => string // 쓸 수 없는 까닭. 쓸 수 있으면 빈 글
  question: (key: string) => string // 다른 기능이 쓰는 키일 때 묻는 글. 아니면 빈 글
  onSave: (key: string) => void
  onClose: () => void
}) {
  const id = useId()
  const ref = useRef<HTMLInputElement>(null)
  const [key, setKey] = useState(start)
  const [held, setHeld] = useState('') // 아직 Alt나 Shift만 누르고 있을 때 보여 준다
  const [note, setNote] = useState({ text: start === null ? '' : question(start), wrong: false })

  function press(event: KeyboardEvent) {
    // Tab, Enter, Esc는 창을 쓰는 데 필요하므로 받지 않는다
    if (['Tab', 'Enter', 'Escape'].includes(event.key) && !event.altKey && !event.ctrlKey) return
    event.preventDefault() // Alt만 눌러도 브라우저의 메뉴로 초점이 가는 것까지 막는다
    if (event.repeat) return
    if (HELD.includes(event.key)) return setHeld(`${event.ctrlKey ? 'Ctrl+' : ''}${event.altKey ? 'Alt+' : ''}${event.shiftKey ? 'Shift+' : ''}`)
    const pressed = keyOf(event)
    const wrong = problem(pressed)
    const asked = wrong || pressed === null ? '' : question(pressed)
    setHeld('')
    setKey(wrong ? null : pressed)
    const said = pressed ? `${spokenKey(pressed)}. ` : ''
    setNote({ text: wrong ? `${pressed ? `${shownKey(pressed)}: ` : ''}${wrong}` : asked || '쓸 수 있는 키입니다. [저장]을 누르면 바뀝니다.', wrong: Boolean(wrong) })
    announce(`${said}${wrong || asked || '쓸 수 있는 키입니다. 저장을 누르면 바뀝니다.'}`, { readOnly: true })
  }
  function save(event: FormEvent, close: () => void) {
    event.preventDefault()
    if (key === null) {
      if (!note.wrong) setNote({ text: '새 키를 먼저 누르세요.', wrong: true })
      announce(note.wrong ? note.text : '새 키를 먼저 누르세요.', { readOnly: true })
      return ref.current!.focus()
    }
    close()
    onSave(key)
  }

  return (
    <Modal title={`${name} 단축키 바꾸기`} describedBy={`${id}-now ${id}-note`} onClose={onClose}>
      {(close) => (
        <form className="new-key" onSubmit={(event) => save(event, close)}>
          <p id={`${id}-now`} className="hint">{now === null ? (empty ? '지금은 단축키가 없습니다.' : '지금은 꺼 두었습니다.') : <>지금 키는 <span aria-hidden="true">{shownKey(now)}</span><span className="sr-only">{spokenKey(now)}</span>입니다.</>}</p>
          {/* 화면 낭독기가 키를 가져가지 않고 넘겨주는 입력 칸으로 만든다. 읽기 전용이어도 NVDA는 포커스 모드로 바뀌고, 한글 조합이 끼어들지 않는다 */}
          <label>새 키를 누르세요
            <input ref={ref} readOnly autoFocus autoComplete="off" value={held || (key === null ? '' : shownKey(key))} placeholder={everywhere ? '예: Alt+K' : '예: S'} aria-describedby={`${id}-help`} aria-invalid={note.wrong} onKeyDown={press} onKeyUp={(event) => { if (HELD.includes(event.key)) { event.preventDefault(); setHeld('') } }} onBlur={() => setHeld('')} />
          </label>
          <p id={`${id}-note`} className={note.wrong ? 'field-error' : 'new-key-note'}>{note.text}</p>
          <p id={`${id}-help`} className="hint">{everywhere ? '화면 어디서나 쓰는 단축키라서 글자 하나로는 바꿀 수 없습니다. Alt와 함께 누르거나, F2나 F8을 누르세요.' : '글자 하나만 눌러도 되고, Alt나 Shift와 함께 눌러도 됩니다.'} 눌러도 반응이 없으면 화면 낭독기의 읽기 모드를 끄고 다시 누르세요.</p>
          <div className="row">
            <button type="button" className="button plain" onClick={close}>취소</button>
            <button type="submit" className="button primary">{key !== null && question(key) ? '바꾸기' : '저장'}</button>
          </div>
        </form>
      )}
    </Modal>
  )
}

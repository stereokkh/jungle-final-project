import { useRef, useState } from 'react'
import { AFTER_FOCUS, announce } from '../a11y/announce'
import Modal from '../a11y/Modal'
import { deleteErrorText } from './studioApi'

// 올린 영상과 다시보기를 지우기 전에 한 번 더 묻는 창(#348). 문구는 PR #366에서 혜성과 맞춘다. 되돌릴 수 없는 일이라 초점은 [취소]에서 시작한다.
// opener: 누른 [지우기] 버튼. 지우면 그 줄이 사라지므로 초점을 다음 줄의 [지우기]로, 남은 줄이 없으면 화면 제목으로 옮긴다.
// Modal과 keepFocus에 맡기면 둘 중 먼저 도는 쪽이 정해서, 느린 컴퓨터에서는 아래쪽 스위치로 가기도 한다.
// send: 서버에서 지우는 일. 끝나야 onDelete로 줄을 없앤다. 예시 화면에는 없다.
export default function DeleteReplay({ title, opener, send, onDelete, onClose }: { title: string; opener: HTMLElement; send?: () => Promise<void>; onDelete: () => void; onClose: () => void }) {
  const [sending, setSending] = useState(false)
  const [problem, setProblem] = useState('')
  const textRef = useRef<HTMLParagraphElement>(null)
  async function remove(close: () => void) {
    if (sending) return
    if (send) {
      setSending(true)
      setProblem('')
      announce('영상을 지우고 있습니다.', { readOnly: true })
      try {
        await send()
      } catch (error) {
        if (!textRef.current) return announce(`“${title}”: ${deleteErrorText(error)}`) // 기다리다 창을 닫았다
        setProblem(deleteErrorText(error))
        return setSending(false)
      }
    }
    // 기다리는 동안 창을 닫고 다른 곳을 보고 있으면 초점을 옮기지 않는다
    if (textRef.current || document.activeElement === opener) {
      const buttons = [...opener.closest('table')?.querySelectorAll<HTMLElement>('.st-danger') ?? []]
      const at = buttons.indexOf(opener)
      if (textRef.current) close()
      ;(buttons[at + 1] ?? buttons[at - 1] ?? document.querySelector('h1'))?.focus()
    }
    onDelete()
    setTimeout(() => announce(`“${title}” 영상을 지웠습니다.`), AFTER_FOCUS)
  }
  return (
    <Modal title="이 영상을 지울까요?" describedBy="delete-replay-text" onClose={onClose}>
      {(close) => (
        <>
          <p ref={textRef} id="delete-replay-text">“{title}”<br />지운 영상은 되돌릴 수 없습니다. 해설, 자막, 댓글도 함께 지워지며, 오늘 올릴 수 있는 횟수에는 그대로 포함됩니다.</p>
          {problem && <p className="st-error" role="alert">{problem}</p>}
          <div className="row">
            <button type="button" className="button" onClick={close}>{sending ? '닫기' : '취소'}</button>
            <button type="button" className="button st-danger-fill" aria-disabled={sending} onClick={() => void remove(close)}>{sending ? '지우는 중' : '지우기'}</button>
          </div>
        </>
      )}
    </Modal>
  )
}

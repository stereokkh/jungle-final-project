import { AFTER_FOCUS, announce } from '../a11y/announce'
import Modal from '../a11y/Modal'

// 올린 영상과 다시보기를 지우기 전에 한 번 더 묻는 창(#348). 문구는 PR #366에서 혜성과 맞춘다. 되돌릴 수 없는 일이라 초점은 [취소]에서 시작한다.
// 지우는 API(DELETE /studio/videos/{video_id})가 dev에 들어오면 동영상 화면(MyVideosPage)도 이 창을 쓴다.
// opener: 누른 [지우기] 버튼. 지우면 그 줄이 사라지므로 초점을 다음 줄의 [지우기]로, 남은 줄이 없으면 화면 제목으로 옮긴다.
// Modal과 keepFocus에 맡기면 둘 중 먼저 도는 쪽이 정해서, 느린 컴퓨터에서는 아래쪽 스위치로 가기도 한다.
export default function DeleteReplay({ title, opener, onDelete, onClose }: { title: string; opener: HTMLElement; onDelete: () => void; onClose: () => void }) {
  function remove(close: () => void) {
    const row = opener.closest('tr')
    const next = (row?.nextElementSibling ?? row?.previousElementSibling)?.querySelector<HTMLElement>('.st-danger')
    close()
    ;(next ?? document.querySelector('h1'))?.focus()
    onDelete()
    setTimeout(() => announce(`“${title}” 영상을 지웠습니다.`), AFTER_FOCUS)
  }
  return (
    <Modal title="이 영상을 지울까요?" describedBy="delete-replay-text" onClose={onClose}>
      {(close) => (
        <>
          <p id="delete-replay-text">“{title}”<br />지운 영상은 되돌릴 수 없습니다. 해설, 자막, 댓글도 함께 지워지며, 오늘 올릴 수 있는 횟수에는 그대로 포함됩니다.</p>
          <div className="row">
            <button type="button" className="button" onClick={close}>취소</button>
            <button type="button" className="button st-danger-fill" onClick={() => remove(close)}>지우기</button>
          </div>
        </>
      )}
    </Modal>
  )
}

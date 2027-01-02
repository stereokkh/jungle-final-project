import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import Modal from '../a11y/Modal'
import type { Broadcast } from '../data/broadcast'
import { replayId } from '../data/narration'
import { session } from '../data/session'

// peak는 방송하기 화면을 열어 둔 동안 본 가장 많은 시청자 수. seconds는 모르면 null
export type StreamDone = { liveId: string; title: string; seconds: number | null; peak: number; replay: boolean; picture: string | null }

// 다른 화면에 다녀오거나 새로 고쳐도 끝난 방송으로 갈 수 있게 이 탭에 적어 둔다. last는 아직 끝난 줄 모르는 방송
type Memory = { account?: string; last: StreamDone | null; done: StreamDone | null }
const KEY = 'audivia.stream-done'
function recall(): Memory {
  const account = session.get()?.account
  try {
    const kept = JSON.parse(sessionStorage.getItem(KEY) ?? 'null') as Memory | null
    if (kept && kept.account === account) return kept
  } catch { /* 읽지 못하면 없는 것으로 본다 */ }
  return { account, last: null, done: null }
}

// 방송이 끝나면 그 방송을 알려 주고 창을 연다
export function useStreamDone({ state, live, save_replay }: Broadcast) {
  const [memory] = useState(recall)
  const [done, setDone] = useState(memory.done)
  const [open, setOpen] = useState(false)
  useEffect(() => {
    const { last } = memory
    const ended = last && (state === 'off' || (state === 'on' && live && live.live_id !== last.liveId)) ? last : null
    if (ended) {
      memory.done = { ...ended, replay: save_replay }
      memory.last = null
      setDone(memory.done)
      if (state === 'off') setOpen(true) // 벌써 새 방송이 시작됐으면 방해하지 않고 버튼만 남긴다
    }
    if (state === 'on' && live) {
      const seconds = (Date.now() - Date.parse(live.started_at)) / 1000
      memory.last = { liveId: live.live_id, title: live.title, seconds: seconds >= 0 ? seconds : null, peak: Math.max(memory.last?.peak ?? 0, live.viewer_count), replay: save_replay, picture: live.thumbnail_url }
    }
    try { sessionStorage.setItem(KEY, JSON.stringify(memory)) } catch { /* 적어 두지 못해도 이 화면에서는 쓸 수 있다 */ }
  }, [state, live, save_replay, memory])
  return { done, open, setOpen }
}

const lasted = (seconds: number | null) => {
  if (seconds === null) return '알 수 없음'
  const minutes = Math.floor(seconds / 60)
  if (minutes < 1) return '1분 미만'
  return minutes < 60 ? `약 ${minutes}분` : `약 ${Math.floor(minutes / 60)}시간 ${minutes % 60}분`
}

// 방송이 끝나면 방송하기 화면 위에 뜨는 창. [스튜디오에서 수정]으로 동영상 편집기(VideoEditorPage)에 간다
export default function StreamDoneDialog({ done, onClose }: { done: StreamDone; onClose: () => void }) {
  const navigate = useNavigate()
  function go() {
    // 아래에 접근성 설정 같은 다른 창이 열려 있으면 편집기를 덮으므로 함께 닫는다
    document.querySelectorAll<HTMLDialogElement>('dialog[open]').forEach((dialog) => dialog.close())
    navigate(editorPath(done), { state: { title: done.title } })
  }
  return (
    <Modal title="스트림 완료" describedBy="stream-done" onClose={onClose}>
      {(close) => (
        <div className="st-dialog">
          {done.picture && <img className="st-stream-picture" src={done.picture} alt="" onError={(event) => { event.currentTarget.hidden = true }} />}
          {/* 저절로 뜨는 창이라, 치던 스페이스나 엔터에 닫히지 않게 버튼이 아닌 제목에 초점을 둔다 */}
          <p id="stream-done" className="st-stream-done" tabIndex={-1} ref={(node) => node?.setAttribute('autofocus', '')}>{done.title}</p>
          <dl className="st-stats n2">
            <div><dt>방송 시간</dt><dd className="st-value">{lasted(done.seconds)}</dd></div>
            <div><dt>최대 동시 시청자 수</dt><dd className="st-value">{done.peak.toLocaleString('ko-KR')}명</dd><dd className="st-note">이 화면을 열어 둔 동안</dd></div>
          </dl>
          <p className="st-hint">{done.replay ? '다시보기는 1~2분 뒤에 공개됩니다. 편집기에서 방송에 나간 나레이션을 고칠 수 있습니다.' : '다시보기를 남기지 않기로 해서 수정할 영상이 없습니다.'}</p>
          <div className="row">
            <button type="button" className="button" onClick={close}>닫기</button>
            {done.replay && <button type="button" className="button primary" onClick={go}>스튜디오에서 수정</button>}
          </div>
        </div>
      )}
    </Modal>
  )
}

export const editorPath = ({ liveId }: StreamDone) => `/studio/videos/${encodeURIComponent(replayId(liveId))}/edit`

import { useRef, useState, type FormEvent } from 'react'
import Modal from '../../a11y/Modal'
import { useApp } from '../../app/AppContext'
import { ApiError, failureText, reportVideo, REPORT_REASONS, USE_SAMPLE } from '../../data/api'
import { session } from '../../data/session'
import type { Video } from '../../data/types'
import { onFailure } from '../../data/ViewerProvider'

// 영상 신고(docs/interfaces/admin.md). 유튜브처럼 까닭을 하나 고르고, 하고 싶은 말이 있으면 적어 보낸다. 관리자 화면의 「신고 관리」에 쌓인다.
export default function ReportDialog({ video, onClose }: { video: Video; onClose: () => void }) {
  const { toast } = useApp()
  const [reason, setReason] = useState('')
  const [problem, setProblem] = useState('')
  const [sending, setSending] = useState(false)
  const detailRef = useRef<HTMLTextAreaElement>(null)
  const firstRef = useRef<HTMLInputElement>(null)

  async function send(event: FormEvent, close: () => void) {
    event.preventDefault()
    if (sending) return
    if (!reason) {
      setProblem('신고하는 까닭을 골라 주세요.')
      return firstRef.current?.focus()
    }
    if (USE_SAMPLE) {
      close()
      return toast('예시 화면이라 신고를 보내지 않았습니다.')
    }
    setProblem('')
    setSending(true)
    try {
      await reportVideo(session.get()?.token ?? '', video.video_id, reason, detailRef.current!.value.trim())
      close()
      toast('신고했습니다. 운영자가 확인하겠습니다.')
    } catch (error) {
      setSending(false)
      const status = error instanceof ApiError ? error.status : 0
      if (status === 401) {
        close()
        return onFailure(error) // 로그아웃하고 다시 로그인하라고 알린다
      }
      setProblem(status === 404 ? '지금은 공개되지 않은 영상이라 신고할 수 없습니다.'
        : status === 429 ? '신고를 너무 많이 보냈습니다. 10분 뒤에 다시 해 주세요.' : failureText(error))
    }
  }

  return (
    <Modal title="동영상 신고" describedBy="report-about" onClose={onClose}>
      {(close) => (
        <form className="report" noValidate onSubmit={(event) => void send(event, close)}>
          <p id="report-about" className="hint">{video.title}<br />누가 신고했는지는 올린 사람에게도 운영자에게도 보이지 않습니다.</p>
          {problem && <p role="alert" className="box">{problem}</p>}
          <fieldset>
            <legend>신고하는 까닭</legend>
            {REPORT_REASONS.map((name, index) => (
              <label key={name} className="check">
                <input ref={index === 0 ? firstRef : undefined} type="radio" name="reason" checked={reason === name} onChange={() => { setReason(name); setProblem('') }} />
                <span>{name}</span>
              </label>
            ))}
          </fieldset>
          <label className="report-detail">자세한 내용 (선택)<textarea ref={detailRef} rows={3} maxLength={500} /></label>
          <div className="row">
            <button type="button" className="button" onClick={close}>취소</button>
            <button type="submit" className="button primary" aria-disabled={sending || undefined}>{sending ? '보내는 중' : '신고'}</button>
          </div>
        </form>
      )}
    </Modal>
  )
}

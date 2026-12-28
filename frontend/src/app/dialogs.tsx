import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import Modal from '../a11y/Modal'
import { useSupport } from '../a11y/support'
import Switch from '../a11y/Switch'
import { ApiError, failureText, leaveService, logOut } from '../data/api'
import { LIVES } from '../data/sample'
import { pathOf, type Video } from '../data/types'
import { useViewer } from '../data/ViewerProvider'
import Icon from '../shared/Icon'
import { useApp } from './AppContext'
import { useMember } from './useMember'

type Props = { onClose: () => void }

export function QuickSettingsDialog({ onClose }: Props) {
  const { support, setVisual, setHearing, toggleVisualOption } = useSupport()
  const rows = [
    { label: '시각 지원', hint: '음성 해설, 큰 글자와 버튼, 마이크', on: support.visual, change: () => setVisual(!support.visual) },
    { label: '청각 지원', hint: '대사 자막, 효과음 자막, 대본', on: support.hearing, change: () => setHearing(!support.hearing) },
    { label: '고대비', hint: '검은 바탕에 노란 버튼', on: support.visual && support.highContrast, change: () => toggleVisualOption('highContrast') },
  ]
  return (
    <Modal title="접근성 빠른 설정" onClose={onClose}>
      {(close) => (
        <>
          <p className="hint">바꾸면 바로 적용되고 이 기기에 저장됩니다.</p>
          {rows.map(({ label, hint, on, change }) => (
            <div key={label} className="setting">
              <span>{label}<small>{hint}</small></span>
              <Switch label={label} checked={on} onChange={change} />
            </div>
          ))}
          <div className="row">
            <Link to="/settings" className="button" onClick={close}>전체 설정 열기</Link>
            <button type="button" className="button primary" onClick={close}>닫기</button>
          </div>
        </>
      )}
    </Modal>
  )
}

export function CreateDialog({ onClose }: Props) {
  const { soon } = useApp()
  return (
    <Modal title="만들기" onClose={onClose}>
      {(close) => (
        <>
          <div className="choices">
            {['영상 올리기', '라이브 시작', '크리에이터 스튜디오'].map((name) => (
              <button key={name} type="button" onClick={() => { close(); soon(name) }}>{name}</button>
            ))}
          </div>
          <button type="button" className="button" onClick={close}>닫기</button>
        </>
      )}
    </Modal>
  )
}

export function NoticesDialog({ onClose }: Props) {
  const { setNotice } = useViewer()
  useEffect(() => setNotice('read'), [setNotice])
  return (
    <Modal title="알림" onClose={onClose}>
      {(close) => (
        <>
          {LIVES.length === 0 ? <p>새 알림이 없습니다.</p> : (
            <>
              <div className="box">
                <b>{LIVES[0].channel.name}</b>
                <p>라이브 “{LIVES[0].title}”가 시작됐습니다.</p>
                <Link to={pathOf(LIVES[0])} className="button primary" onClick={close}>라이브로 이동</Link>
              </div>
              <div className="box">
                <b>소리공방</b>
                <p>새 영상 “처음 배우는 기타 코드 5개”</p>
              </div>
            </>
          )}
          <button type="button" className="button" onClick={close}>닫기</button>
        </>
      )}
    </Modal>
  )
}

export function LoginDialog({ reason, onClose }: { reason: string } & Props) {
  const { pathname } = useLocation()
  return (
    <Modal title="로그인이 필요합니다" onClose={onClose}>
      {(close) => (
        <>
          <p>{reason} 로그인해 주세요. 로그인하면 보던 화면으로 돌아옵니다.</p>
          <div className="row">
            <Link to="/login" state={{ from: pathname }} className="button primary" onClick={close}>로그인</Link>
            <button type="button" className="button" onClick={close}>나중에</button>
          </div>
        </>
      )}
    </Modal>
  )
}

export function AccountDialog({ onClose }: Props) {
  const { account, signOut } = useViewer()
  const { soon, toast } = useApp()
  const navigate = useNavigate()
  const [leaving, setLeaving] = useState(false) // [회원 탈퇴]를 누른 뒤
  const [name] = useState(account?.name ?? '내 계정') // 로그아웃하는 동안 제목이 바뀌지 않게 한다
  const token = account?.token
  function exit() {
    if (token) logOut(token).catch(() => {}) // 실패해도 이 기기에서는 로그아웃한다. 토큰은 7일 뒤에 끝난다.
    signOut()
    toast('로그아웃했습니다.')
    navigate('/')
  }
  if (leaving && token) return <LeaveDialog token={token} onClose={onClose} />
  return (
    <Modal title={name} onClose={onClose}>
      {(close) => (
        <>
          <div className="menu">
            <button type="button" onClick={() => { close(); soon('내 채널') }}><Icon name="person" />내 채널</button>
            <button type="button" onClick={() => { close(); soon('크리에이터 스튜디오') }}><Icon name="live" />크리에이터 스튜디오</button>
            <Link to="/settings" onClick={close}><Icon name="settings" />설정</Link>
            <button type="button" onClick={() => { close(); exit() }}><Icon name="next" />로그아웃</button>
            {token && <button type="button" onClick={() => setLeaving(true)}><Icon name="hide" />회원 탈퇴</button>}
          </div>
          <button type="button" className="button" onClick={close}>닫기</button>
        </>
      )}
    </Modal>
  )
}

function LeaveDialog({ token, onClose }: { token: string } & Props) {
  const { signOut } = useViewer()
  const { toast } = useApp()
  const navigate = useNavigate()
  const [sending, setSending] = useState(false)
  const [problem, setProblem] = useState('')
  async function leave(close: () => void) {
    if (sending) return
    setSending(true)
    setProblem('')
    try {
      await leaveService(token)
    } catch (error) {
      setSending(false)
      const status = error instanceof ApiError ? error.status : 0
      setProblem(status === 409 ? '변환 중인 영상이 있습니다. 변환이 끝난 뒤 다시 해 주세요.'
        : status === 401 ? '로그인한 지 오래됐습니다. 로그아웃하고 다시 로그인해 주세요.' : failureText(error))
      return
    }
    close()
    signOut()
    toast('탈퇴했습니다.')
    navigate('/')
  }
  return (
    <Modal title="회원 탈퇴" onClose={onClose}>
      {(close) => (
        <>
          <p>계정, 시청 기록, 동의 기록, 올린 영상을 모두 지웁니다. 되돌릴 수 없습니다.</p>
          {problem && <p role="alert" className="box">{problem}</p>}
          <div className="row">
            <button type="button" className="button" autoFocus onClick={close}>취소</button>
            <button type="button" className="button primary" aria-disabled={sending} onClick={() => void leave(close)}>탈퇴하기</button>
          </div>
        </>
      )}
    </Modal>
  )
}

// 영상 카드와 시청 화면의 [더보기]
export function VideoMenu({ video, onClose }: { video: Video } & Props) {
  const { saved, hidden, toggle } = useViewer()
  const { soon, toast } = useApp()
  const member = useMember()
  const isSaved = saved.includes(video.video_id)
  const isHidden = hidden.includes(video.video_id)
  const save = () => {
    toggle('saved', video.video_id)
    toast(isSaved ? '나중에 볼 영상에서 뺐습니다.' : '나중에 볼 영상에 담았습니다.')
  }
  const hide = () => {
    toggle('hidden', video.video_id)
    toast(isHidden ? '다시 추천합니다.' : '이 영상을 추천하지 않습니다.')
  }
  return (
    <Modal title={video.title} onClose={onClose}>
      {(close) => (
        <>
          <div className="menu">
            <button type="button" onClick={() => { close(); member('영상을 담아 두려면', save) }}><Icon name="saved" />{isSaved ? '나중에 볼 영상에서 빼기' : '나중에 볼 영상에 담기'}</button>
            <button type="button" onClick={() => { close(); soon('공유') }}><Icon name="share" />공유</button>
            <button type="button" onClick={() => { close(); member('추천을 바꾸려면', hide) }}><Icon name="hide" />{isHidden ? '다시 추천받기' : '관심 없음'}</button>
            <button type="button" onClick={() => { close(); soon('틀린 해설·자막 알리기') }}><Icon name="text" />틀린 해설·자막 알리기</button>
            <button type="button" onClick={() => { close(); member('신고하려면', () => soon('신고')) }}><Icon name="flag" />신고</button>
          </div>
          <button type="button" className="button" onClick={close}>닫기</button>
        </>
      )}
    </Modal>
  )
}

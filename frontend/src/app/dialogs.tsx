import { useEffect } from 'react'
import { Link } from 'react-router'
import Modal from '../a11y/Modal'
import { useSupport } from '../a11y/support'
import Switch from '../a11y/Switch'
import { LIVES } from '../data/sample'
import { pathOf } from '../data/types'
import { useViewer } from '../data/ViewerProvider'
import { useApp } from './AppContext'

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
          <div className="box">
            <b>{LIVES[0].channel.name}</b>
            <p>라이브 “{LIVES[0].title}”가 시작됐습니다.</p>
            <Link to={pathOf(LIVES[0])} className="button primary" onClick={close}>라이브로 이동</Link>
          </div>
          <div className="box">
            <b>소리공방</b>
            <p>새 영상 “처음 배우는 기타 코드 5개”</p>
          </div>
          <button type="button" className="button" onClick={close}>닫기</button>
        </>
      )}
    </Modal>
  )
}

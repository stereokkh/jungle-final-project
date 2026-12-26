import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { announce } from '../a11y/announce'
import Modal from '../a11y/Modal'
import { stopSpeaking } from '../a11y/speech'
import ListenButton from '../features/voice/ListenButton'
import { useNotices } from '../data/notices'
import type { Notice } from '../data/sample'
import { pathOf } from '../data/types'
import { useViewer } from '../data/ViewerProvider'

const KINDS: { name: string; test: (notice: Notice) => boolean }[] = [
  { name: '라이브', test: (notice) => Boolean(notice.video?.live) },
  { name: '요청한 해설과 자막', test: (notice) => notice.option === 'making' },
  { name: '새 영상', test: (notice) => notice.option === 'subscriptions' && !notice.video?.live },
  { name: '댓글', test: (notice) => notice.option === 'replies' || notice.option === 'channel' },
  { name: '추천', test: (notice) => notice.option === 'recommended' },
]

// 시각 지원 화면의 알림 목록. 종류로 묶고 라이브를 맨 앞에 둔다. 알림마다 [보기], [나중에 볼 영상], [이 채널 알림 끄기]가 있다.
export default function VisualNotices({ onClose }: { onClose: () => void }) {
  const { saved, bells, toggle, setBell } = useViewer()
  const { notices, unread, see } = useNotices()
  const [shown] = useState(notices) // 채널 알림을 꺼도 열려 있는 동안에는 줄이 남아서 누르던 자리를 잃지 않는다
  const [fresh] = useState(unread)
  useEffect(see, [see])
  const groups = KINDS.map(({ name, test }) => ({ name, list: shown.filter(test) })).filter(({ list }) => list.length > 0)
  const ordered = groups.flatMap(({ list }) => list)
  const summary = groups.map(({ name, list }) => `${name} ${list.length}개`).join(', ')

  return (
    <Modal title="알림" onClose={() => { stopSpeaking(); onClose() }}>
      {(close) => (
        <div className="visual-notices">
          <p role="status">{shown.length === 0 ? '받은 알림이 없습니다.' : `${fresh > 0 ? `새 알림 ${fresh}개. ` : ''}${summary}`}</p>
          {shown.length > 0 && (
            <ListenButton
              label={fresh > 0 ? '새 알림 다시 듣기' : '알림 듣기'}
              text={() => `${summary}. ${ordered.slice(0, fresh || 5).map(({ text, when }) => `${text}, ${when}.`).join(' ')}`}
            />
          )}
          {groups.map(({ name, list }) => (
            <section key={name}>
              <h3>{name} {list.length}개</h3>
              <ul role="list">
                {list.map(({ id, text, when, video, option, channel }) => {
                  const later = video && !video.live && saved.includes(video.video_id)
                  const off = bells[channel] === 'none'
                  return (
                    <li key={id} className="visual-notice">
                      <p>{text} <small>{when}</small></p>
                      <div className="row">
                        {video && <Link to={pathOf(video)} className="button primary" aria-label={`보기, ${text}`} onClick={close}>보기</Link>}
                        {video && !video.live && (
                          <button type="button" className="button" aria-pressed={later} aria-label={`나중에 볼 영상, ${video.title}`} onClick={() => { toggle('saved', video.video_id); announce(later ? '나중에 볼 영상에서 뺐습니다.' : '나중에 볼 영상에 담았습니다.') }}>나중에 볼 영상</button>
                        )}
                        {option === 'subscriptions' && (
                          <button type="button" className="button" aria-pressed={off} aria-label={`이 채널 알림 끄기, ${channel}`} onClick={() => { setBell(channel, off ? 'custom' : 'none'); announce(off ? `${channel} 알림을 다시 받습니다.` : `${channel} 알림을 껐습니다.`) }}>이 채널 알림 끄기</button>
                        )}
                      </div>
                    </li>
                  )
                })}
              </ul>
            </section>
          ))}
          <div className="row">
            <Link to="/settings/notifications" className="button" onClick={close}>알림 설정</Link>
            <button type="button" className="button" onClick={close}>닫기</button>
          </div>
        </div>
      )}
    </Modal>
  )
}

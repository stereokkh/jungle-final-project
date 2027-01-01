import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import Modal from '../a11y/Modal'
import { useNotices } from '../data/notices'
import type { Notice } from '../data/sample'
import { useViewer } from '../data/ViewerProvider'
import { Thumbnail } from '../features/videos/cards'
import VideoLink from '../features/videos/VideoLink'
import Avatar from '../shared/Avatar'
import Icon from '../shared/Icon'

type Done = { text: string; undo: () => void }

// 기본 화면의 알림 목록. 유튜브처럼 [중요]와 [알림 더보기]로 나누고, 줄마다 숨기기·적게 받기·끄기를 둔다.
export default function Notices({ anchor, onClose }: { anchor: HTMLElement; onClose: () => void }) {
  const { openedNotices, bells, toggle, setBell, toggleNoticeOption } = useViewer()
  const { notices, see } = useNotices()
  const [shown] = useState(notices) // 숨긴 줄도 되돌릴 수 있게, 열려 있는 동안에는 처음 목록을 지킨다
  const [done, setDone] = useState<Record<string, Done>>({})
  const [menu, setMenu] = useState<{ notice: Notice; anchor: HTMLElement } | null>(null)
  const undoRef = useRef<HTMLButtonElement>(null)
  useEffect(see, [see])

  function finish(notice: Notice, text: string, undo: () => void) {
    const clear = () => setDone(({ [notice.id]: _, ...rest }) => rest)
    setDone((old) => ({ ...old, [notice.id]: { text, undo: () => { undo(); clear() } } }))
    setTimeout(() => undoRef.current?.focus()) // 누른 버튼이 사라지므로 [실행취소]로 옮긴다
  }
  const optionsOf = (notice: Notice) => {
    const hide = () => toggle('hiddenNotices', notice.id)
    const before = bells[notice.channel] ?? 'custom'
    const bell = (next: 'custom' | 'none') => { setBell(notice.channel, next); return () => setBell(notice.channel, before) }
    const list = [{ name: '이 알림 숨기기', icon: 'hide' as const, run: () => { hide(); finish(notice, '알림을 숨겼습니다.', hide) } }]
    if (notice.option !== 'subscriptions') {
      const what = notice.option === 'replies' ? '내 댓글의 활동' : notice.option === 'making' ? '요청한 해설과 자막' : '맞춤 영상'
      const off = () => toggleNoticeOption(notice.option)
      return [...list, { name: `${what} 알림 끄기`, icon: 'bellOff' as const, run: () => { off(); finish(notice, `${what} 알림을 껐습니다.`, off) } }]
    }
    return [
      ...list,
      { name: `${notice.channel} 알림 적게 받기`, icon: 'bell' as const, run: () => finish(notice, `${notice.channel} 알림을 적게 받습니다.`, bell('custom')) },
      { name: `${notice.channel} 알림 모두 끄기`, icon: 'bellOff' as const, run: () => finish(notice, `${notice.channel} 알림을 모두 껐습니다.`, bell('none')) },
    ]
  }

  function opened(notice: Notice, close: () => void) {
    close()
    if (!openedNotices.includes(notice.id)) toggle('openedNotices', notice.id)
  }
  const faceOf = (notice: Notice) => (
    <>
      {!openedNotices.includes(notice.id) && <span className="sr-only">새 알림, </span>}
      <Avatar name={notice.channel} />
      <span className="notice-text">{notice.text}<small>{notice.when}</small></span>
      {notice.video && <span aria-hidden="true"><Thumbnail video={notice.video} /></span>}
    </>
  )
  const row = (notice: Notice, close: () => void) => (
    <li key={notice.id} className={openedNotices.includes(notice.id) ? 'notice' : 'notice new'}>
      {done[notice.id] ? (
        <p className="notice-done">{done[notice.id].text}<button ref={undoRef} type="button" className="button plain" onClick={done[notice.id].undo}>실행취소</button></p>
      ) : (
        <>
          {notice.video ? <VideoLink video={notice.video} onClick={() => opened(notice, close)}>{faceOf(notice)}</VideoLink> : <Link to="/" onClick={() => opened(notice, close)}>{faceOf(notice)}</Link>}
          <button type="button" className="icon-button" aria-label={`${notice.text} 더보기`} aria-haspopup="dialog" onClick={(event) => setMenu({ notice, anchor: event.currentTarget })}><Icon name="more" /></button>
        </>
      )}
    </li>
  )
  const parts = [{ name: '중요', list: shown.filter((notice) => notice.important) }, { name: '알림 더보기', list: shown.filter((notice) => !notice.important) }].filter(({ list }) => list.length > 0)

  return (
    <>
      <Modal title="알림" anchor={anchor} onClose={onClose}>
        {(close) => (
          <div className="notices">
            <div className="notices-head">
              <b aria-hidden="true">알림</b>
              <Link to="/settings/notifications" className="icon-button" aria-label="알림 설정" onClick={close}><Icon name="settings" /></Link>
            </div>
            {parts.map(({ name, list }) => <section key={name}><h3>{name}</h3><ul role="list">{list.map((notice) => row(notice, close))}</ul></section>)}
            {shown.length === 0 && <div className="notices-empty"><Icon name="bell" /><p><b>알림이 여기에 표시됩니다</b></p><p className="sub">좋아하는 채널을 구독하면 새 영상 알림을 받습니다.</p></div>}
            <button type="button" className="button notices-close" onClick={close}>닫기</button>
          </div>
        )}
      </Modal>
      {menu && (
        <Modal title="알림 더보기" anchor={menu.anchor} onClose={() => setMenu(null)}>
          {(close) => (
            <>
              <div className="menu">
                {optionsOf(menu.notice).map(({ name, icon, run }) => <button key={name} type="button" onClick={() => { close(); run() }}><Icon name={icon} />{name}</button>)}
              </div>
              <button type="button" className="button" onClick={close}>닫기</button>
            </>
          )}
        </Modal>
      )}
    </>
  )
}

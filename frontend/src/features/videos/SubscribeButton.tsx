import { useState } from 'react'
import { Link } from 'react-router'
import { announce } from '../../a11y/announce'
import Modal from '../../a11y/Modal'
import { useAttempt } from '../../app/useAttempt'
import { useMember } from '../../app/useMember'
import { withObjectParticle } from '../../data/format'
import type { Bell } from '../../data/mine'
import { useMyChannel } from '../../data/myChannel'
import { useVideos } from '../../data/videos'
import { useViewer } from '../../data/ViewerProvider'
import Icon, { type IconName } from '../../shared/Icon'

const BELLS: { value: Bell; label: string; icon: IconName; done: string }[] = [
  { value: 'all', label: '전체', icon: 'bellAll', done: '이 채널의 알림을 모두 받습니다.' },
  { value: 'custom', label: '맞춤설정', icon: 'bell', done: '이 채널의 맞춤 알림을 받습니다.' },
  { value: 'none', label: '없음', icon: 'bellOff', done: '이 채널의 알림을 받지 않습니다.' },
]

export default function SubscribeButton({ channel, id }: { channel: string; id?: number }) {
  const { subscribed, channelIds, bells, subscribe, setBell } = useViewer()
  const { videos } = useVideos()
  const attempt = useAttempt()
  const member = useMember()
  const [anchor, setAnchor] = useState<HTMLElement | null>(null)
  const [asking, setAsking] = useState(false)
  const [left, setLeft] = useState(false) // 방금 취소했으면 새로 나온 [구독]으로 초점을 옮긴다
  const mine = useMyChannel()
  const on = subscribed.includes(channel)
  // 채널 화면은 이름만 알아서, 번호를 그 채널의 영상에서 찾는다
  const channelId = channelIds[channel] ?? id ?? videos.find((video) => video.channel.name === channel)?.channel.id
  const change = () => {
    void attempt(subscribe(channel, !on, channelId), on ? '구독을 취소했습니다.' : `${withObjectParticle(channel)} 구독했습니다.`)
  }
  // 내 채널은 구독할 수 없다. 유튜브처럼 그 자리에 관리하는 화면으로 가는 버튼을 둔다.
  // 막기 전에 이미 자신을 구독한 사람은 [구독 중]에서 취소할 수 있게 그대로 둔다.
  if (!on && (channel === '나' || (mine && (channelId === undefined ? mine.name === channel : mine.id === channelId)))) return <Link to="/studio/content/videos" className="button dark">동영상 관리</Link>
  if (!on) {
    return <button type="button" autoFocus={left} className="button dark" onClick={() => member('구독하려면', change)}>구독</button>
  }

  // 구독한 뒤에는 유튜브처럼 종이 붙은 버튼이 되고, 누르면 알림 받는 정도와 [구독 취소]가 나온다
  const bell = BELLS.find(({ value }) => value === (bells[channel] ?? 'custom'))!
  return (
    <>
      <button type="button" className="button subscribed" aria-haspopup="dialog" aria-label={`구독 중, 알림 ${bell.label}. ${channel} 알림 바꾸기`} onClick={(event) => setAnchor(event.currentTarget)}>
        <Icon name={bell.icon} />구독 중<Icon name="down" />
      </button>
      {anchor && (
        <Modal title={`${channel} 알림`} anchor={anchor} onClose={() => setAnchor(null)}>
          {(close) => (
            <>
              <div className="menu">
                {BELLS.map(({ value, label, icon, done }) => (
                  <button key={value} type="button" aria-pressed={value === bell.value} onClick={() => { close(); setBell(channel, value); setTimeout(() => announce(done), 100) }}><Icon name={icon} />{label}</button>
                ))}
                <button type="button" onClick={() => { close(); setAsking(true) }}><Icon name="unsubscribe" />구독 취소</button>
              </div>
              <button type="button" className="button" onClick={close}>닫기</button>
            </>
          )}
        </Modal>
      )}
      {asking && (
        <Modal title="구독을 취소할까요?" onClose={() => setAsking(false)}>
          {(close) => (
            <>
              <p>{channel} 채널의 구독을 취소합니다.</p>
              <div className="row">
                <button type="button" className="button plain" onClick={close}>닫기</button>
                <button type="button" className="button plain accent" onClick={() => { close(); setTimeout(() => { setLeft(true); change() }, 50) }}>구독 취소</button>
              </div>
            </>
          )}
        </Modal>
      )}
    </>
  )
}

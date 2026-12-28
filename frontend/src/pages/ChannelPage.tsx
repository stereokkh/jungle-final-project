import { useState } from 'react'
import { useParams } from 'react-router'
import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { USE_SAMPLE } from '../data/api'
import { useVideos } from '../data/videos'
import { NumberedList, VideoGrid } from '../features/videos/cards'
import ListStatus from '../features/videos/ListStatus'
import ShowMore from '../features/videos/ShowMore'
import SubscribeButton from '../features/videos/SubscribeButton'
import Avatar from '../shared/Avatar'
import NotFoundPage from './NotFoundPage'

const TABS = ['동영상', '라이브', '재생목록']

export default function ChannelPage() {
  const { name = '' } = useParams()
  const { videos, status } = useVideos()
  if (status === 'ready' && !videos.some((video) => video.channel.name === name)) return <NotFoundPage title="채널을 찾을 수 없습니다" />
  return <Channel key={name} name={name} />
}

function Channel({ name }: { name: string }) {
  const titleRef = usePage(name)
  const { support } = useSupport()
  const [tab, setTab] = useState(TABS[0])
  const { videos: all, status } = useVideos()
  const videos = all.filter((video) => video.channel.name === name && tab !== '재생목록' && (tab === '라이브') === (video.live !== null))
  return (
    <>
      <div className="channel-banner" />
      <div className="channel-head">
        <Avatar name={name} />
        <div>
          <h1 ref={titleRef} tabIndex={-1}>{name}</h1>
          {USE_SAMPLE && <p className="sub">구독자 2.4만명</p>}
          <SubscribeButton channel={name} />
        </div>
      </div>
      <div className="channel-tabs" role="group" aria-label="채널 메뉴">
        {TABS.map((label) => <button key={label} type="button" aria-pressed={label === tab} onClick={() => setTab(label)}>{label}</button>)}
      </div>
      <h2 className="sr-only">{tab}</h2>
      <ListStatus />
      {status === 'ready' && videos.length === 0 && <p>아직 올라온 것이 없습니다.</p>}
      <ShowMore key={tab} videos={videos}>{(shown) => (support.visual ? <NumberedList videos={shown} /> : <VideoGrid videos={shown} />)}</ShowMore>
    </>
  )
}

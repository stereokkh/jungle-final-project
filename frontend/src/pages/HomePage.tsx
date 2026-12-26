import { useEffect, useMemo, useRef, useState } from 'react'
import { useLocation } from 'react-router'
import { announce } from '../a11y/announce'
import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useApp } from '../app/AppContext'
import SearchForm from '../app/SearchForm'
import { useIsMobile } from '../app/useIsMobile'
import { isNew } from '../data/format'
import { feedOf, topicsOf } from '../data/recommend'
import type { Video } from '../data/types'
import { useVideos } from '../data/videos'
import { useViewer } from '../data/ViewerProvider'
import { VideoGrid } from '../features/videos/cards'
import ListStatus from '../features/videos/ListStatus'
import ListenRecommended from '../features/videos/ListenRecommended'
import ShowMore from '../features/videos/ShowMore'
import Icon from '../shared/Icon'

export default function HomePage() {
  const { signedIn } = useViewer()
  const { state, key } = useLocation()

  // 다른 화면에서 [검색]을 누르고 왔을 때
  useEffect(() => {
    if (state?.focusSearch) document.getElementById('search-input')?.focus()
  }, [state, key])

  return signedIn ? <Feed /> : <Welcome />
}

// 로그인하지 않으면 시청 기록이 없어 추천할 수 없다. 그래서 검색부터 하도록 안내한다.
function Welcome() {
  const titleRef = usePage('홈')
  const mobile = useIsMobile()
  const { support } = useSupport()
  const { openDialog } = useApp()
  return (
    <>
      {mobile && <SearchForm />}
      <section className="welcome">
        <h1 ref={titleRef} tabIndex={-1}>검색하여 시작하기</h1>
        <p>영상을 보기 시작하면 좋아할 만한 영상을 모아 드립니다.</p>
      </section>
      {support.visual && (
        <div className="big-buttons two">
          <button type="button" className="big primary" onClick={() => openDialog('mic')}><Icon name="mic" />말로 검색</button>
          <button type="button" className="big" onClick={() => document.getElementById('search-input')?.focus()}><Icon name="search" />글자로 검색</button>
        </div>
      )}
    </>
  )
}

function Feed() {
  const titleRef = usePage('홈')
  const mobile = useIsMobile()
  const { support } = useSupport()
  const { watched, hidden } = useViewer()
  const [filter, setFilter] = useState('전체')
  const [filterOpen, setFilterOpen] = useState(false)
  const filterButtonRef = useRef<HTMLButtonElement>(null)

  const { videos: all, status } = useVideos()
  const feed = useMemo(() => feedOf(all, watched).filter((video) => !hidden.includes(video.video_id)), [all, watched, hidden])
  const topics = topicsOf(watched)
  // 분류는 정해 두지 않고, 많이 본 주제를 앞에 놓는다
  const choicesOf: [name: string, test: (video: Video) => boolean][] = [
    ['전체', () => true],
    ...topics.map((topic): [string, (video: Video) => boolean] => [topic, (video) => video.category === topic]),
    ['라이브', (video) => video.live !== null],
    ['최근에 올라온 영상', isNew],
    ['새로운 주제', (video) => !topics.includes(video.category)],
  ]
  const filters = choicesOf.filter(([, test]) => feed.some(test))
  const pick = (name: string) => feed.filter(choicesOf.find((item) => item[0] === name)?.[1] ?? choicesOf[0][1])
  const videos = pick(filter)

  function choose(name: string) {
    setFilter(name)
    setFilterOpen(false)
    if (support.visual) filterButtonRef.current?.focus()
    announce(`${name} 영상 ${pick(name).length}개를 보여 줍니다.`)
  }
  const choices = filters.map(([name]) => (
    <button key={name} type="button" className="chip" aria-pressed={name === filter} onClick={() => choose(name)}>{name}</button>
  ))

  return (
    <>
      <h1 ref={titleRef} tabIndex={-1} className="sr-only">홈</h1>
      {support.visual && support.description && feed.length > 0 && <ListenRecommended videos={feed.slice(0, 6)} />}
      {mobile && <SearchForm />}
      {support.visual ? (
        <div className="filter">
          <button ref={filterButtonRef} type="button" className="button outline" aria-expanded={filterOpen} onClick={() => setFilterOpen(!filterOpen)}>
            분류: {filter} <Icon name={filterOpen ? 'up' : 'down'} />
          </button>
          {filterOpen && <div className="chips-open" role="group" aria-label="골라 보기">{choices}</div>}
        </div>
      ) : (
        <div className="chips" role="group" aria-label="골라 보기">{choices}</div>
      )}
      <h2 className="sr-only">{filter === '전체' ? '추천 영상' : `${filter} 영상`}</h2>
      <ListStatus />
      {status === 'ready' && videos.length === 0 && <p>아직 영상이 없습니다.</p>}
      <ShowMore key={filter} videos={videos}>{(shown) => <VideoGrid videos={shown} />}</ShowMore>
    </>
  )
}

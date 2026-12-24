import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router'
import { announce } from '../a11y/announce'
import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import SearchForm from '../app/SearchForm'
import { useIsMobile } from '../app/useIsMobile'
import { LIVES, RECOMMENDED } from '../data/sample'
import { hasCaptions, hasDescription, type Video } from '../data/types'
import { VideoGrid } from '../features/videos/cards'
import ListenRecommended from '../features/videos/ListenRecommended'
import Icon from '../shared/Icon'

// 뒤쪽 네 개는 시연 화면의 예시 분류다. I1의 분류(드라마, 다큐 등)와 달라서 영상 API를 붙일 때 맞춰야 한다.
const FILTERS: Record<string, (video: Video) => boolean> = {
  전체: () => true,
  배리어프리: (video) => hasDescription(video) && hasCaptions(video),
  '해설 있음': hasDescription,
  '자막 있음': hasCaptions,
  라이브: (video) => video.live !== null,
  요리: (video) => video.category === '요리',
  여행: (video) => video.category === '여행',
  음악: (video) => video.category === '음악',
  교육: (video) => video.category === '교육',
}

export default function HomePage() {
  const titleRef = usePage('홈')
  const mobile = useIsMobile()
  const { support } = useSupport()
  const { state, key } = useLocation()
  const [filter, setFilter] = useState('전체')
  const [filterOpen, setFilterOpen] = useState(false)
  const filterButtonRef = useRef<HTMLButtonElement>(null)

  // 다른 화면에서 [검색]을 누르고 왔을 때
  useEffect(() => {
    if (state?.focusSearch) document.getElementById('search-input')?.focus()
  }, [state, key])

  const videos = [...LIVES, ...RECOMMENDED].filter(FILTERS[filter])

  function choose(name: string) {
    setFilter(name)
    setFilterOpen(false)
    if (support.visual) filterButtonRef.current?.focus()
    announce(`${name} 영상 ${[...LIVES, ...RECOMMENDED].filter(FILTERS[name]).length}개를 보여 줍니다.`)
  }
  const choices = Object.keys(FILTERS).map((name) => (
    <button key={name} type="button" className="chip" aria-pressed={name === filter} onClick={() => choose(name)}>{name}</button>
  ))

  return (
    <>
      <h1 ref={titleRef} tabIndex={-1} className="sr-only">홈</h1>
      {support.visual && support.description && <ListenRecommended videos={[...LIVES.slice(0, 2), ...RECOMMENDED.slice(0, 4)]} />}
      {mobile && <SearchForm />}

      {support.visual ? (
        <>
          <button ref={filterButtonRef} type="button" className="button outline" aria-expanded={filterOpen} onClick={() => setFilterOpen(!filterOpen)}>
            분류: {filter} <Icon name={filterOpen ? 'up' : 'down'} />
          </button>
          {filterOpen && <div className="chips-open" role="group" aria-label="골라 보기">{choices}</div>}
        </>
      ) : (
        <div className="chips" role="group" aria-label="골라 보기">{choices}</div>
      )}

      {filter === '전체' ? (
        <>
          <h2>지금 라이브</h2>
          <VideoGrid videos={LIVES} wide />
          <h2>추천 영상</h2>
          <VideoGrid videos={RECOMMENDED} />
        </>
      ) : (
        <>
          <h2>{filter} {videos.length}개</h2>
          {videos.length > 0 ? <VideoGrid videos={videos} /> : <p>아직 영상이 없습니다.</p>}
        </>
      )}
    </>
  )
}

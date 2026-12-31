import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useLocation } from 'react-router'
import { announce } from '../a11y/announce'
import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useApp, useVoiceCommands } from '../app/AppContext'
import { useIsMobile } from '../app/useIsMobile'
import { isNew } from '../data/format'
import { feedOf, topicsOf } from '../data/recommend'
import { session } from '../data/session'
import type { Video } from '../data/types'
import { useVideos } from '../data/videos'
import { useViewer } from '../data/ViewerProvider'
import { NumberedList, VideoGrid } from '../features/videos/cards'
import ListStatus from '../features/videos/ListStatus'
import { FIVE, listOf, usePlayCommands } from '../features/videos/listen'
import ShowMore from '../features/videos/ShowMore'
import ListenButton from '../features/voice/ListenButton'
import ChipRow from '../shared/ChipRow'
import Icon from '../shared/Icon'
import { useSwap } from '../shared/motion'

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
  const { support } = useSupport()
  const { openDialog } = useApp()
  return (
    <>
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

// 홈을 떠날 때의 모습. 영상을 보고 뒤로 오면 유튜브처럼 같은 목록의 같은 자리로 돌아온다.
type Left = { key: string; account?: string; basis?: Video[]; filter: string; count: number; y: number; link: string | null }
let left: Left | undefined

function Feed() {
  const titleRef = usePage('홈')
  const { key } = useLocation()
  const account = session.use()?.account
  const [back] = useState(() => (left?.key === key && left.account === account ? left : undefined))
  const { support, lessMotion } = useSupport()
  const mobile = useIsMobile()
  const { openDialog } = useApp()
  const { watched, hidden, blocked, historyReady } = useViewer()
  const [gone] = useState({ hidden, blocked }) // 이 화면에서 새로 뺀 영상은 그 자리에 [실행취소]를 보여 준다
  const [filter, setFilter] = useState(back?.filter ?? '전체')

  const { videos: all, status } = useVideos()
  // 추천에 쓰는 시청 기록은 홈을 새로 열 때 한 번만 정한다. 보는 동안 순서가 바뀌면 누른 영상을 다시 찾기 어렵다.
  const [basis, setBasis] = useState(back?.basis)
  if (!basis && historyReady && status === 'ready') setBasis(watched)
  const seeds = basis ?? watched
  const feed = useMemo(() => feedOf(all, seeds).filter((video) => !(support.visual ? hidden : gone.hidden).includes(video.video_id) && !gone.blocked.includes(video.channel.name)), [all, seeds, hidden, gone, support.visual])
  const topics = topicsOf(seeds)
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
  const swap = useSwap(filter, support.visual || lessMotion) // 버튼은 바로 바뀌고 목록은 옅어졌다가 바뀐다

  const now = useRef({ key, account, basis, filter })
  useLayoutEffect(() => { now.current = { key, account, basis, filter } })
  useLayoutEffect(() => () => {
    const page = titleRef.current?.parentElement
    const link = document.activeElement?.closest('a')
    left = { ...now.current, count: page?.querySelectorAll('li').length ?? 0, y: window.scrollY, link: link && page?.contains(link) ? link.getAttribute('href') : null }
  }, [])
  useEffect(() => {
    if (!back) return
    window.scrollTo(0, back.y)
    if (back.link) titleRef.current!.parentElement!.querySelector<HTMLElement>(`a[href="${CSS.escape(back.link)}"]`)?.focus({ preventScroll: true })
  }, [back])

  const plays = usePlayCommands(videos)
  const picks = filters.filter(([name]) => name !== filter).map(([name], index) => ({ phrase: name === '전체' ? '전체 보여 줘' : `${name}만`, quiet: index > 1, run: () => choose(name) }))
  useVoiceCommands(support.visual ? [...plays, ...picks] : [])

  function choose(name: string) {
    setFilter(name)
    if (!support.visual) window.scrollTo(0, 0)
    announce(`${name} 영상 ${pick(name).length}개를 보여 줍니다.`)
  }
  const choices = filters.map(([name]) => (
    <button key={name} type="button" className="chip" aria-pressed={name === filter} onClick={() => choose(name)}>{name}</button>
  ))

  // 휴대폰에는 왼쪽 메뉴가 없어서 라이브와 주제별 영상을 여기서 연다
  const explore = <button type="button" className={support.visual ? 'chip' : 'chip chip-icon'} aria-haspopup="dialog" onClick={() => openDialog('explore')}><Icon name="moreAcross" /><span className={support.visual ? undefined : 'sr-only'}>더보기</span><span className="sr-only">, 라이브와 주제별 영상</span></button>

  return (
    <>
      <h1 ref={titleRef} tabIndex={-1} className="sr-only">홈</h1>
      <ChipRow label={support.visual ? '분류' : '골라 보기'} top>
        {mobile && !support.visual && explore}
        {choices}
        {mobile && support.visual && explore}
      </ChipRow>
      {support.visual && videos.length > 0 && (
        <ListenButton big label="추천 듣기" hint={`${filter === '전체' ? '추천' : filter} 영상 5개를 번호와 함께 읽어 줍니다`} text={() => listOf(filter === '전체' ? '추천 영상' : `${filter} 영상`, videos.slice(0, FIVE))} />
      )}
      <h2 className="sr-only">{filter === '전체' ? '추천 영상' : `${filter} 영상`}</h2>
      <ListStatus />
      {status === 'ready' && videos.length === 0 && <p>아직 영상이 없습니다.</p>}
      <ShowMore key={swap.shown} className={swap.className} videos={pick(swap.shown)} first={swap.shown === back?.filter && back.count > 0 ? back.count : undefined}>{(shown) => (support.visual ? <NumberedList videos={shown} more /> : <VideoGrid videos={shown} feed />)}</ShowMore>
    </>
  )
}

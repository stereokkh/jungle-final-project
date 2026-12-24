import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router'
import { speak } from '../a11y/speech'
import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useApp, useVoiceCommands, type VoiceCommand } from '../app/AppContext'
import SearchForm from '../app/SearchForm'
import { useIsMobile } from '../app/useIsMobile'
import { sentenceOf } from '../data/format'
import { VIDEOS } from '../data/sample'
import { hasCaptions, hasDescription, pathOf, type Video } from '../data/types'
import { NumberedList, VideoCard } from '../features/videos/cards'
import Icon from '../shared/Icon'

const PER_PAGE = 3 // 시각 지원에서 한 번에 읽는 개수
const CONDITIONS: Record<string, (video: Video) => boolean> = {
  '해설 있음': hasDescription,
  '자막 있음': hasCaptions,
  라이브: (video) => video.live !== null,
}

// 검색 API(#78)가 생기기 전까지 예시 영상에서 첫 낱말을 찾는다
function search(query: string): Video[] {
  const word = query.trim().split(/\s+/)[0]
  return word ? VIDEOS.filter((video) => `${video.title} ${video.channel.name} ${video.category}`.includes(word)) : []
}

export default function SearchPage() {
  const [params] = useSearchParams()
  const query = params.get('q')?.trim() ?? ''
  // 검색어가 바뀌면 조건과 쪽을 처음으로 돌린다
  return <Results key={query} query={query} />
}

function Results({ query }: { query: string }) {
  const titleRef = usePage(query ? `“${query}” 검색 결과` : '검색 결과')
  const mobile = useIsMobile()
  const navigate = useNavigate()
  const { support } = useSupport()
  const { soon } = useApp()
  const { state, key } = useLocation()
  const [conditions, setConditions] = useState<string[]>([])
  const [page, setPage] = useState(0)
  const listRef = useRef<HTMLDivElement>(null)

  const matching = (names: string[]) => search(query).filter((video) => names.every((name) => CONDITIONS[name](video)))
  const found = matching(conditions)
  const start = page * PER_PAGE
  const shown = found.slice(start, start + PER_PAGE)

  function read(videos: Video[], from: number) {
    const lead = from === 0 ? `${query} 검색 결과 ${videos.length}개입니다. ` : ''
    const lines = videos.slice(from, from + PER_PAGE).map((video, index) => `${from + index + 1}번. ${sentenceOf(video)}`)
    speak(lead + lines.join(' ') + (lines.length > 0 ? ' 번호로 골라 주세요.' : ''))
  }
  function show(next: number, names = conditions) {
    setPage(next)
    setConditions(names)
    read(matching(names), next * PER_PAGE)
    // 새 목록이 그려진 뒤에 첫 번째 카드로 초점을 옮긴다
    requestAnimationFrame(() => listRef.current?.querySelector('a')?.focus())
  }

  // 말로 찾았을 때는 결과를 바로 읽어 준다
  useEffect(() => {
    if (state?.read && support.visual) read(found, 0)
    // 화면에 들어올 때 한 번만 읽는다
  }, [key])

  const more = found.length > start + PER_PAGE
  const commands: VoiceCommand[] = [
    ...(shown.length > 0 ? [{ phrase: `${start + 1}번 재생`, run: () => { navigate(pathOf(shown[0])) } }] : []),
    ...(more ? [{ phrase: '다음', run: () => show(page + 1) }] : []),
    ...(conditions.length === 0 ? [{ phrase: '해설 있는 것만', run: () => show(0, ['해설 있음']) }] : []),
  ]
  useVoiceCommands(support.visual ? commands : [])

  const count = `${found.length}개`
  if (support.visual) {
    return (
      <>
        {mobile && <SearchForm />}
        <h1 ref={titleRef} tabIndex={-1}>{query} 검색 결과 {count}{conditions.length > 0 && ' (해설 있는 것만)'}</h1>
        <div ref={listRef}><NumberedList videos={shown} from={start + 1} /></div>
        {found.length === 0 && <p>맞는 영상이 없습니다. 마이크를 누르고 다시 말해 주세요.</p>}
        {more && (
          <button type="button" className="wide-button" onClick={() => show(page + 1)}>
            다음 3개 듣기 ({start + PER_PAGE + 1}~{Math.min(start + PER_PAGE * 2, found.length)}번)
          </button>
        )}
        {page > 0 && <button type="button" className="wide-button" onClick={() => show(page - 1)}>앞의 3개 듣기</button>}
        {found.length > 0 && (
          <button type="button" className="wide-button" onClick={() => read(found, start)}><Icon name="sound" />이 목록 다시 듣기</button>
        )}
      </>
    )
  }

  const toggle = (name: string) =>
    setConditions(conditions.includes(name) ? conditions.filter((item) => item !== name) : [...conditions, name])
  return (
    <>
      {mobile && <SearchForm />}
      <div className="chips" role="group" aria-label="조건">
        {Object.keys(CONDITIONS).map((name) => (
          <button key={name} type="button" className="chip" aria-pressed={conditions.includes(name)} onClick={() => toggle(name)}>{name}</button>
        ))}
        {['업로드 날짜', '길이'].map((name) => (
          <button key={name} type="button" className="chip" onClick={() => soon(`${name} 조건`)}>{name}</button>
        ))}
      </div>
      <h1 ref={titleRef} tabIndex={-1} className="small-title">{query ? `“${query}” 검색 결과 ${count}` : '검색 결과'}</h1>
      <h2 className="sr-only">영상 목록</h2>
      <ul role="list" className="rows">
        {found.map((video) => <li key={video.video_id}><VideoCard video={video} row /></li>)}
      </ul>
      {found.length === 0 && <p>맞는 영상이 없습니다. 다른 말로 찾아 주세요.</p>}
    </>
  )
}

import { useEffect, useMemo, useRef, useState, type ReactNode, type Ref } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router'
import { AFTER_FOCUS, announce } from '../a11y/announce'
import Modal from '../a11y/Modal'
import { speak } from '../a11y/speech'
import { useSupport } from '../a11y/support'
import { usePage } from '../a11y/usePage'
import { useVoiceCommands } from '../app/AppContext'
import { useSearch } from '../data/search'
import { tidy } from '../data/format'
import { channelPath, hasCaptions, hasDescription, type Video } from '../data/types'
import { useVideos } from '../data/videos'
import { Choices } from '../features/player/PlayerSettings'
import ChannelCard from '../features/videos/ChannelCard'
import { NumberedList, VideoCard } from '../features/videos/cards'
import { FIVE, listOf, usePlayCommands } from '../features/videos/listen'
import ShowMore from '../features/videos/ShowMore'
import ListenButton from '../features/voice/ListenButton'
import ChannelAvatar from '../features/videos/ChannelAvatar'
import ChipRow from '../shared/ChipRow'
import Icon from '../shared/Icon'
import { useSwap } from '../shared/motion'
import Skeleton from '../shared/Skeleton'

const DAY = 86_400_000
const KINDS = [{ value: 'all', label: '전체' }, { value: 'video', label: '영상' }, { value: 'channel', label: '채널' }, { value: 'live', label: '라이브' }]
const SORTS = [{ value: 'match', label: '관련순' }, { value: 'recent', label: '최신순' }, { value: 'views', label: '조회수순' }]
const SINCE = [{ value: 0, label: '전체' }, { value: 1, label: '오늘' }, { value: 7, label: '이번 주' }, { value: 30, label: '이번 달' }, { value: 365, label: '올해' }]
// "있음"이라고 하면 특정 영상에만 넣는 기능처럼 들린다. 모든 영상에 만들 수 있으므로 다 만든 것을 "완성"이라고 부른다
const AIDS = [{ value: 'all', label: '전체' }, { value: 'description', label: '해설 완성' }, { value: 'captions', label: '자막 완성' }]
const LENGTHS = [{ value: 'all', label: '전체' }, { value: 'short', label: '3분 미만' }, { value: 'middle', label: '3~20분' }, { value: 'long', label: '20분 초과' }]
// 영상 정보(I1)의 분류 가운데 실제로 쓰는 것
const TOPICS = ['전체', '요리', '여행', '음악', '교육', '다큐', '드라마', '연예·일상', '게임', '버튜버', '스포츠', '뉴스', '기타'].map((name) => ({ value: name, label: name }))

type Filters = { kind: string; aid: string; length: string; since: number; topic: string; sort: string }
const NO_FILTERS: Filters = { kind: 'all', aid: 'all', length: 'all', since: 0, topic: '전체', sort: 'match' }
const GROUPS: { name: keyof Filters; legend: string; choices: { value: string | number; label: string }[] }[] = [
  { name: 'kind', legend: '종류', choices: KINDS },
  { name: 'aid', legend: '해설과 자막', choices: AIDS },
  { name: 'length', legend: '길이', choices: LENGTHS },
  { name: 'since', legend: '올린 때', choices: SINCE },
  { name: 'topic', legend: '주제', choices: TOPICS },
  { name: 'sort', legend: '정렬', choices: SORTS },
]

// 검색 API(I6)에는 아직 필터가 없어서 받은 결과(최대 20개) 안에서 거르고 줄을 세운다
function applyFilters(videos: Video[], { kind, aid, length, since, topic, sort }: Filters): Video[] {
  const lengthOf = (video: Video) => (video.duration_ms < 180_000 ? 'short' : video.duration_ms <= 1_200_000 ? 'middle' : 'long')
  const found = videos.filter((video) =>
    kind !== 'channel' &&
    (kind === 'all' || (kind === 'live') === (video.live !== null)) &&
    (aid === 'all' || (aid === 'description' ? hasDescription(video) : hasCaptions(video))) &&
    (length === 'all' || (!video.live && lengthOf(video) === length)) &&
    (since === 0 || Date.now() - Date.parse(video.published_at) < since * DAY) &&
    (topic === '전체' || video.category === topic))
  if (sort === 'recent') return found.toSorted((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at))
  if (sort === 'views') return found.toSorted((a, b) => (b.live?.viewers ?? b.view_count) - (a.live?.viewers ?? a.view_count))
  return found
}

function channelsFor(videos: Video[], query: string): string[] {
  const words = query.toLowerCase().split(/\s+/).filter((word) => word && word !== '채널')
  if (words.length === 0) return []
  return [...new Set(videos.map((video) => video.channel.name))].filter((name) => words.every((word) => name.toLowerCase().includes(word)))
}

export default function SearchPage() {
  const [params] = useSearchParams()
  const query = params.get('q')?.trim() ?? ''
  // 검색어가 바뀌면 조건과 쪽을 처음으로 돌린다
  return <Results key={query} query={query} />
}

function Results({ query }: { query: string }) {
  const titleRef = usePage(query ? `“${query}” 검색 결과` : '검색 결과')
  const { support } = useSupport()
  const { videos } = useVideos()
  const { results, status, problem, retry } = useSearch(query)
  const channels = useMemo(() => channelsFor(videos, query), [videos, query])
  const { state, key } = useLocation()
  // 찾는 동안 초점은 이미 제목에 가 있어서, 뒤늦게 제목에 붙는 개수는 읽히지 않는다. 결과가 오면 한 번 알린다(#361).
  // 실패는 아래의 role="alert"가 알린다.
  // 시각 지원에서 말로 찾았을 때는 앞의 세 개도 함께 알린다(#82). 브라우저 목소리로 저절로 읽으면 화면 낭독기와 겹친다(#362).
  // 목소리로 듣는 것은 [이 목록 듣기]를 눌렀을 때만 한다.
  const waited = useRef(false)
  const said = support.visual && state?.read === true
  useEffect(() => {
    if (status === 'loading') waited.current = true
    if (status !== 'ready' || !(waited.current || said)) return
    const found = results.length > 0 ? `영상 ${results.length}개를 찾았습니다.` : channels.length > 0 ? '이름이 맞는 채널을 찾았습니다. 영상은 없습니다.' : '검색 결과가 없습니다. 다른 말로 찾아 주세요.'
    const first = said ? results.slice(0, 3).map(({ title }, index) => ` ${index + 1}번. ${title}.`).join('') : ''
    // 기다리지 않고 바로 나온 결과는 초점이 제목으로 간 다음에 알린다
    const timer = setTimeout(() => { waited.current = false; announce(tidy(found + first)) }, waited.current ? 0 : AFTER_FOCUS)
    return () => clearTimeout(timer)
  }, [status, key])
  const progress = (
    <>
      {status === 'loading' && <p role="status" className={support.visual ? undefined : 'sr-only'}>찾고 있습니다.</p>}
      {status === 'loading' && !support.visual && <Skeleton shape="rows" />}
      {status === 'failed' && (
        <div role="alert" className="box">
          <p>{problem}</p>
          <button type="button" className="button primary" onClick={retry}>다시 시도</button>
        </div>
      )}
    </>
  )
  const props = { query, results, named: channels, ready: status === 'ready', progress, titleRef }
  return support.visual ? <VisualResults {...props} /> : <BasicResults {...props} />
}

// named: 이름이 검색어와 맞는 채널, progress: 찾는 중이거나 실패했을 때 목록 자리에 보이는 것
type ResultsProps = { query: string; results: Video[]; named: string[]; ready: boolean; progress: ReactNode; titleRef: Ref<HTMLHeadingElement> }
const isDefault = (filters: Filters) => (Object.keys(NO_FILTERS) as (keyof Filters)[]).every((name) => filters[name] === NO_FILTERS[name])
// 필터를 바꾼 뒤 읽는 말. 하나도 없으면 "0개를 보여 줍니다" 대신 없다고 말한다.
function countText(filters: Filters, results: Video[], named: string[]) {
  const count = filters.kind === 'channel' ? named.length : applyFilters(results, filters).length
  const what = filters.kind === 'channel' ? '채널' : '영상'
  return count > 0 ? `${what} ${count}개를 보여 줍니다.` : `맞는 ${what}이 없습니다.`
}
const chosenIn = (filters: Filters) => GROUPS.filter(({ name }) => filters[name] !== NO_FILTERS[name]).map(({ name, choices }) => choices.find(({ value }) => value === filters[name])!.label)

// 시각 지원의 검색 결과. 다섯 개씩 번호를 붙여 보여 주고, 필터는 큰 버튼 창에서 고른다.
function VisualResults({ query, results, named, ready, progress, titleRef }: ResultsProps) {
  const navigate = useNavigate()
  const [filters, setFilters] = useState(NO_FILTERS)
  const [page, setPage] = useState(0)
  const [choosing, setChoosing] = useState(false)
  const listRef = useRef<HTMLDivElement>(null)
  const found = applyFilters(results, filters)
  const start = page * FIVE
  const shown = found.slice(start, start + FIVE)
  const chosen = chosenIn(filters)
  const channels = filters.kind === 'channel' || isDefault(filters) ? named : []

  const textOf = (videos: Video[], from: number) => {
    const some = videos.slice(from, from + FIVE)
    return `${from === 0 ? `${query} 검색 결과 ${videos.length}개입니다. ` : ''}${some.length > 0 ? listOf(`${from + 1}번부터`, some, from + 1) : ''}`
  }
  function show(next: number) {
    setPage(next)
    speak(textOf(found, next * FIVE))
    // 새 목록이 그려진 뒤에 첫 번째 카드로 초점을 옮긴다
    requestAnimationFrame(() => listRef.current?.querySelector('a')?.focus())
  }
  function change(changes: Partial<Filters>) {
    const next = { ...filters, ...changes }
    setFilters(next)
    setPage(0)
    setTimeout(() => announce(`${chosenIn(next).join(', ') || '필터 없음'}. ${countText(next, results, named)}`), 100)
  }

  const more = found.length > start + FIVE
  const plays = usePlayCommands(shown, start + 1)
  useVoiceCommands([
    ...plays,
    ...(more ? [{ phrase: '다음', run: () => show(page + 1) }] : []),
    ...(page > 0 ? [{ phrase: '이전', quiet: true, run: () => show(page - 1) }] : []),
    ...(chosen.length > 0 ? [{ phrase: '필터 지워 줘', run: () => change(NO_FILTERS) }] : []),
    // "최신순으로", "요리만", "이번 주만"
    ...GROUPS.flatMap(({ name, choices }) => choices.filter(({ value }) => value !== NO_FILTERS[name]).map(({ value, label }) => ({
      phrase: name === 'sort' ? `${label}으로` : name === 'aid' ? `${label.replace('완성', '완성된 것')}만` : `${label}만`,
      quiet: label !== '최신순' && label !== '요리',
      run: () => change({ [name]: value }),
    }))),
    ...channels.slice(0, 1).map((name) => ({ phrase: `${name} 채널 열어 줘`, run: () => { navigate(channelPath(name)) } })),
  ])

  return (
    <div className="results">
      <h1 ref={titleRef} tabIndex={-1} >{query ? `“${query}” 검색 결과` : '검색 결과'}{ready && ` ${filters.kind === 'channel' ? channels.length : found.length}개`}</h1>
      <button type="button" className="wide-button" onClick={() => setChoosing(true)}><Icon name="filter" />필터: {chosen.join(', ') || '없음'}</button>
      {progress}
      {found.length > 0 && <ListenButton label="이 목록 듣기" text={() => textOf(found, start)} />}
      {channels.length > 0 && (
        <ul role="list" className="channel-rows" aria-label="채널">
          {channels.slice(0, filters.kind === 'channel' ? undefined : 1).map((name) => (
            <li key={name}><Link to={channelPath(name)} className="channel-row"><ChannelAvatar name={name} /><span><b>{name}</b><small>채널</small></span></Link></li>
          ))}
        </ul>
      )}
      <h2 className="sr-only">영상 목록</h2>
      <div ref={listRef}><NumberedList videos={shown} from={start + 1} rows /></div>
      {ready && found.length === 0 && channels.length === 0 && <p>{chosen.length > 0 ? '필터에 맞는 영상이 없습니다. 필터를 바꾸거나 지워 보세요.' : '검색 결과가 없습니다. 다른 말로 찾아 주세요.'}</p>}
      {more && <button type="button" className="wide-button" onClick={() => show(page + 1)}>다음 {Math.min(FIVE, found.length - start - FIVE)}개 듣기 ({start + FIVE + 1}번부터)</button>}
      {page > 0 && <button type="button" className="wide-button" onClick={() => show(page - 1)}>앞의 {FIVE}개 듣기</button>}
      {choosing && <FilterDialog filters={filters} onChange={change} onClose={() => setChoosing(false)} />}
    </div>
  )
}

// 시각 지원의 필터 창. 묶음 이름과 지금 고른 값을 먼저 보여 주고, 묶음을 누르면 고를 값이 큰 버튼으로 나온다.
function FilterDialog({ filters, onChange, onClose }: { filters: Filters; onChange: (changes: Partial<Filters>) => void; onClose: () => void }) {
  const [open, setOpen] = useState<keyof Filters | null>(null)
  const listRef = useRef<HTMLDivElement>(null)
  const group = GROUPS.find(({ name }) => name === open)
  const focus = (find: string) => setTimeout(() => listRef.current?.querySelector<HTMLElement>(find)?.focus())
  function back() {
    setOpen(null)
    focus(`[data-group='${open}']`) // 방금 고른 묶음으로 돌아간다
  }
  return (
    <Modal title="필터" onClose={onClose}>
      {(close) => (
        <div ref={listRef}>
          {group ? (
            <>
              <h3>{group.legend}</h3>
              <div className="choices" role="group" aria-label={group.legend}>
                {group.choices.map(({ value, label }) => (
                  <button key={value} type="button" aria-pressed={filters[group.name] === value} onClick={() => { onChange({ [group.name]: value }); back() }}>{label}</button>
                ))}
              </div>
              <button type="button" className="button" onClick={back}>다른 필터 보기</button>
            </>
          ) : (
            <>
              <div className="choices">
                {GROUPS.map(({ name, legend, choices }) => (
                  <button key={name} type="button" data-group={name} onClick={() => { setOpen(name); focus('[aria-pressed="true"]') }}>{legend}: {choices.find(({ value }) => value === filters[name])!.label}</button>
                ))}
              </div>
              <div className="row">
                <button type="button" className="button" disabled={isDefault(filters)} onClick={() => { onChange(NO_FILTERS); focus('[data-group]') }}>모두 지우기</button>
                <button type="button" className="button primary" onClick={close}>결과 보기</button>
              </div>
            </>
          )}
        </div>
      )}
    </Modal>
  )
}

// 기본 화면의 검색 결과. [필터]를 누르면 유튜브처럼 여섯 묶음이 한 창에 나온다. 고르는 대로 뒤의 목록이 바뀐다.
function BasicResults({ query, results, named: channels, ready, progress, titleRef }: ResultsProps) {
  const [filters, setFilters] = useState(NO_FILTERS)
  const [open, setOpen] = useState(false)
  const found = applyFilters(results, filters)
  // 채널 이름으로 찾으면 그 채널을 맨 위에 보여 준다(#111)
  const withChannels = channels.length > 0 && (filters.kind === 'channel' || isDefault(filters))
  const chosen = chosenIn(filters).length
  const swap = useSwap(filters, useSupport().lessMotion) // 고른 것은 바로 표시하고 목록은 옅어졌다가 바뀐다

  function change(changes: Partial<Filters>) {
    const next = { ...filters, ...changes }
    setFilters(next)
    announce(countText(next, results, channels))
  }
  return (
    <div className="results">
      <h1 ref={titleRef} tabIndex={-1} className="sr-only">{query ? `“${query}” 검색 결과${ready ? ` ${found.length}개` : ''}` : '검색 결과'}</h1>
      <div className="search-tools chips-top">
        <ChipRow label="종류">
          {KINDS.map(({ value, label }) => (
            <button key={value} type="button" className="chip" aria-pressed={filters.kind === value} onClick={() => change({ kind: value })}>{label}</button>
          ))}
        </ChipRow>
        <button type="button" className="button plain filter-button" aria-haspopup="dialog" onClick={() => setOpen(true)}>
          필터{chosen > 0 && <span className="filter-count">{chosen}<span className="sr-only">개 고름</span></span>}<Icon name="filter" />
        </button>
      </div>
      {open && (
        <Modal title="검색 필터" onClose={() => setOpen(false)}>
          {(close) => (
            <>
              <div className="filters">
                {GROUPS.map(({ name, legend, choices }) => <Choices<string | number> key={name} name={name} legend={legend} choices={choices} value={filters[name]} onChange={(value) => change({ [name]: value })} />)}
              </div>
              <div className="row">
                <button type="button" className="button" disabled={chosen === 0} onClick={() => { change(NO_FILTERS); document.querySelector<HTMLElement>('.filters input')?.focus() }}>필터 모두 지우기</button>
                <button type="button" className="button primary" onClick={close}>결과 보기</button>
              </div>
              <button type="button" className="icon-button modal-close" aria-label="닫기" onClick={close}><Icon name="close" /></button>
            </>
          )}
        </Modal>
      )}
      <h2 className="sr-only">영상 목록</h2>
      {progress}
      {withChannels && <ul role="list" className="channel-list found-channels">{channels.slice(0, filters.kind === 'channel' ? undefined : 1).map((name) => <li key={name}><ChannelCard name={name} /></li>)}</ul>}
      <ShowMore key={JSON.stringify(swap.shown)} className={swap.className} videos={applyFilters(results, swap.shown)} step={20}>
        {(shown) => (
          <ul role="list" className="rows">
            {shown.map((video) => <li key={video.video_id}><VideoCard video={video} row /></li>)}
          </ul>
        )}
      </ShowMore>
      {ready && found.length === 0 && !withChannels && (
        <div className="no-results">
          <p><b>{chosen > 0 ? '필터에 맞는 영상이 없습니다' : '검색 결과가 없습니다'}</b></p>
          <p className="sub">{chosen > 0 ? '필터를 바꾸거나 지워 보세요.' : '다른 말로 찾아 주세요.'}</p>
        </div>
      )}
    </div>
  )
}

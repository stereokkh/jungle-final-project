import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { announce } from '../a11y/announce'
import { usePage } from '../a11y/usePage'
import DeleteReplay from './DeleteReplay'
import { Box, Chips, Find, Listen, Page, Pager, Stats, SwitchRow, Thumb, useToggles } from './ui'

// 콘텐츠 관리 묶음(Figma S18 라이브 스트리밍, S6 동영상, S19 내가 만든 클립, S20 내 채널의 클립, S21 동영상 재생목록). 이름·숫자는 모두 예시다

// [지우기]는 한 번 더 묻는다(Figma 화면 아래 안내: “한 번 더 물어본 뒤 지워요”)
const askDelete = (title: string, then: () => void) => {
  if (window.confirm(`“${title}”을(를) 지울까요?`)) { then(); announce(`“${title}”을(를) 지웠습니다.`) }
}

// ── 라이브 스트리밍(S18) ──
const LIVE_SHOW = [['all', '전체 6'], ['open', '공개 중 5'], ['me', '나만 보기 1'], ['nodesc', '해설 없음 2']] as const
// [제목, 날짜·길이·다시 본 횟수, 공개 상태, 자막·해설]
const PAST_LIVES = [
  ['겨울 국 끓이기', '12월 22일 · 1시간 52분 · 다시 본 횟수 5천', '공개 중', '둘 다 있음'],
  ['함께 만드는 김장', '12월 20일 · 2시간 10분 · 다시 본 횟수 6천', '공개 중', '둘 다 있음'],
  ['퇴근길 질문', '12월 19일 · 1시간 30분 · 다시 본 횟수 800', '나만 보기', '자막만 있음'],
  ['반찬 라이브', '12월 17일 · 1시간 45분 · 다시 본 횟수 3천', '공개 중', '둘 다 있음'],
  ['두부 요리 모음', '12월 9일 · 2시간 5분 · 다시 본 횟수 4천', '공개 중', '둘 다 있음'],
  ['첫눈 오는 날 찌개', '12월 5일 · 1시간 58분 · 다시 본 횟수 2천', '공개 중', '자막만 있음'],
]

export function LivesPage() {
  const titleRef = usePage('라이브 스트리밍')
  const [show, setShow] = useState<(typeof LIVE_SHOW)[number][0]>('all')
  const [find, setFind] = useState('')
  const [rows, setRows] = useState(PAST_LIVES)
  const [deleting, setDeleting] = useState<{ title: string; opener: HTMLElement } | null>(null)
  const [after, flip] = useToggles({ save: true, open: false })
  const list = rows.filter(([title, , open, desc]) => title.includes(find.trim()) && (show === 'all' || (show === 'open' && open === '공개 중') || (show === 'me' && open === '나만 보기') || (show === 'nodesc' && desc === '자막만 있음')))
  const setOpen = (title: string) => setRows(rows.map((row) => (row[0] === title ? [row[0], row[1], row[2] === '공개 중' ? '나만 보기' : '공개 중', row[3]] : row)))
  return (
    <Page title="라이브 스트리밍" titleRef={titleRef} sub="지난 방송을 다시 보고, 공개하거나 고쳐요." actions={<Link to="/studio/live" className="button primary">방송하기로 가기</Link>}>
      <Listen text="지난 방송이 6개 있어요. 5개는 공개 중이고, 2개는 아직 음성 해설이 없어요." />
      <Stats items={[['저장된 지난 방송', '6개', '모두 11시간 20분 · 28일 동안 보관해요'], ['다시 본 횟수', '2만 1천 회', '지난 28일'], ['공개 중', '5개', '나만 보기 1개'], ['여기서 만든 클립', '20개', '나 6개, 시청자 14개']]} />
      <div className="st-filters"><Chips label="보기" shown options={LIVE_SHOW} value={show} onChange={setShow} /><Find label="제목으로 찾기" value={find} onChange={setFind} /></div>
      <Box title="지난 방송 목록">
        <div className="st-scroll">
          <table className="st-table">
            <thead><tr><th scope="col">제목</th><th scope="col">공개 상태</th><th scope="col">자막·해설</th><th scope="col"><span className="sr-only">할 일</span></th></tr></thead>
            <tbody>
              {list.map(([title, meta, open, desc]) => (
                <tr key={title}>
                  <th scope="row" data-label="제목"><span className="st-title-cell"><Thumb /><span>{title}<small className="st-hint">{meta}</small></span></span></th>
                  <td data-label="공개 상태">{open}</td><td data-label="자막·해설">{desc}</td>
                  <td><div className="st-cells">
                    <button type="button" className="button st-outline" onClick={() => { setOpen(title); announce(open === '공개 중' ? `“${title}”을 나만 보기로 바꿨습니다.` : `“${title}”을 공개했습니다.`) }}>{open === '공개 중' ? '나만 보기로' : '공개하기'}<span className="sr-only">: {title}</span></button>
                    <button type="button" className="button st-outline" onClick={() => announce('다시보기 재생은 아직 준비 중입니다.')}>보기<span className="sr-only">: {title}</span></button>
                    <button type="button" className="button" onClick={() => announce('고치기 화면은 아직 준비 중입니다.')}>고치기<span className="sr-only">: {title}</span></button>
                    {desc === '자막만 있음' && <button type="button" className="button st-blue-line" onClick={() => announce(`“${title}”의 음성 해설을 만들기 시작했습니다.`)}>해설 만들기<span className="sr-only">: {title}</span></button>}
                    <Link to="/studio/content/my-clips" className="button st-outline">클립 만들기<span className="sr-only">: {title}</span></Link>
                    <button type="button" className="button st-danger" onClick={(event) => setDeleting({ title, opener: event.currentTarget })}>지우기<span className="sr-only">: {title}</span></button>
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Box>
      <p className="st-hint" style={{ margin: '-0.5rem 0 1.25rem' }}>[지우기]를 누르면 한 번 더 물어봐요. 방송을 지우거나 나만 보기로 바꿔도, 이미 만든 클립은 남아요. 지난 채팅은 [보기] 안에서 볼 수 있어요.</p>
      <Box title="방송이 끝나면" className="st-focus">
        <div className="st-switch-list">
          <SwitchRow title="자동으로 저장하기" hint="방송이 끝나면 지난 방송으로 남겨요" checked={after.save} onChange={() => flip('save')} />
          <SwitchRow title="저장한 방송을 바로 공개하기" hint="끄면 나만 볼 수 있게 저장해요" checked={after.open} onChange={() => flip('open')} />
        </div>
      </Box>
      {deleting && <DeleteReplay {...deleting} onDelete={() => setRows(rows.filter((row) => row[0] !== deleting.title))} onClose={() => setDeleting(null)} />}
    </Page>
  )
}

// ── 동영상(S6) ──
const VIDEO_SHOW = [['all', '전체 12'], ['open', '공개 중 9'], ['me', '나만 보기 2'], ['making', '준비 중 1']] as const
const ORDER = [['new', '최근 순'], ['views', '많이 본 순']] as const
// [제목, 날짜·길이·조회수, 공개 상태, 자막·해설, 재생목록]
const VIDEOS = [
  ['맑은 국 끓이는 법', '12월 23일 · 아직 공개 전', '준비 중 62%', '해설 만드는 중', '없음'],
  ['냉장고 정리법', '12월 12일 · 9분 · 조회수 1만', '공개 중', '둘 다 있음', '살림 이야기'],
  ['5분 반찬 3종', '12월 5일 · 6분 · 조회수 3만', '공개 중', '둘 다 있음', '반찬 모음'],
  ['칼 가는 법', '12월 2일 · 8분 · 조회수 6천', '나만 보기', '둘 다 있음', '없음'],
  ['요리 초보도 30분이면 끝나는 저녁 3가지', '11월 28일 · 12분 · 조회수 12만', '공개 중', '둘 다 있음', '저녁 요리'],
  ['김치찌개 맛 내기', '11월 25일 · 11분 · 조회수 9천', '공개 중', '둘 다 있음', '저녁 요리'],
  ['밥 맛있게 짓기', '11월 18일 · 7분 · 조회수 8천', '공개 중', '둘 다 있음', '살림 이야기'],
]

export function VideosPage() {
  const titleRef = usePage('동영상')
  const [params] = useSearchParams()
  const [show, setShow] = useState<(typeof VIDEO_SHOW)[number][0]>('all')
  const [order, setOrder] = useState<(typeof ORDER)[number][0]>('new')
  const [find, setFind] = useState(params.get('q') ?? '') // 위쪽 줄의 「내 채널에서 검색」으로 왔으면 그 낱말로 찾는다
  const [rows, setRows] = useState(VIDEOS)
  const list = rows.filter(([title, , open]) => title.includes(find.trim()) && (show === 'all' || (show === 'open' && open === '공개 중') || (show === 'me' && open === '나만 보기') || (show === 'making' && open.startsWith('준비'))))
  return (
    <Page title="동영상" titleRef={titleRef} sub="내가 올린 영상을 보고 고쳐요." actions={<Link to="/studio/upload" className="button primary">영상 올리기</Link>}>
      <Listen text="영상은 모두 12개예요. “맑은 국 끓이는 법”은 62% 준비됐고, 끝나면 알려 드려요." />
      <Stats items={[['올린 영상', '12개', '이번 달 4개 올렸어요'], ['지난 28일 조회수', '21만 회', '클립 조회수도 들어 있어요'], ['자막이 있는 영상', '12개', '모두 있어요'], ['음성 해설이 있는 영상', '11개', '1개는 만드는 중이에요']]} />
      <div className="st-filters">
        <Chips label="보기" shown options={VIDEO_SHOW} value={show} onChange={setShow} />
        <Chips label="순서" shown options={ORDER} value={order} onChange={setOrder} />
        <Find label="제목으로 찾기" value={find} onChange={setFind} />
      </div>
      <Box title="영상 목록" className="st-focus">
        <div className="st-scroll">
          <table className="st-table">
            <thead><tr><th scope="col">제목</th><th scope="col">공개 상태</th><th scope="col">자막·해설</th><th scope="col">재생목록</th><th scope="col"><span className="sr-only">할 일</span></th></tr></thead>
            <tbody>
              {list.map(([title, meta, open, desc, playlist]) => (
                <tr key={title}>
                  <th scope="row" data-label="제목"><span className="st-title-cell"><Thumb /><span>{title}<small className="st-hint">{meta}</small></span></span></th>
                  <td data-label="공개 상태">{open}</td><td data-label="자막·해설">{desc}</td><td data-label="재생목록">{playlist}</td>
                  <td><div className="st-cells">
                    {!open.startsWith('준비') && <Link to="/" className="button st-outline">보기<span className="sr-only">: {title}</span></Link>}
                    <button type="button" className="button" onClick={() => announce('고치기 화면은 아직 준비 중입니다.')}>고치기<span className="sr-only">: {title}</span></button>
                    {open.startsWith('준비')
                      ? <button type="button" className="button st-danger" onClick={() => askDelete(title, () => setRows(rows.filter((row) => row[0] !== title)))}>올리기 그만두기<span className="sr-only">: {title}</span></button>
                      : <>
                        <Link to="/studio/content/playlists" className="button st-outline">{playlist === '없음' ? '재생목록에 넣기' : '재생목록 바꾸기'}<span className="sr-only">: {title}</span></Link>
                        <button type="button" className="button st-danger" onClick={() => askDelete(title, () => setRows(rows.filter((row) => row[0] !== title)))}>지우기<span className="sr-only">: {title}</span></button>
                      </>}
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
          {list.length === 0 && <p className="st-hint">찾는 영상이 없어요.</p>}
        </div>
      </Box>
      <Pager total="2쪽" note="[지우기]를 누르면 한 번 더 물어본 뒤 지워요." />
    </Page>
  )
}

// ── 내가 만든 클립(S19) ──
const CUES: [string, string][] = [['1:24:10', '간은 마지막에 소금으로 맞춰요'], ['1:24:28', '한 번에 많이 넣지 말고 조금씩요'], ['1:24:48', '이제 드셔 보세요, 딱 좋아요']]
const CLIP_SHOW = [['all', '전체 6'], ['open', '공개 중 5'], ['me', '나만 보기 1']] as const
const OPEN = [['all', '모두 보기'], ['me', '나만 보기']] as const
// [제목, 날짜·길이·조회수, 자른 방송·영상, 공개 상태, 자막·해설]
const MY_CLIPS = [
  ['국물이 맑아지는 비법', '12월 23일 · 35초 · 조회수 3천', '겨울 국 끓이기', '공개 중', '둘 다 있음'],
  ['김장 양념 비율 한 번에 보기', '12월 21일 · 42초 · 조회수 5천', '함께 만드는 김장', '공개 중', '둘 다 있음'],
  ['대파 빨리 써는 법', '12월 18일 · 31초 · 조회수 2천', '반찬 라이브', '공개 중', '둘 다 있음'],
  ['두부 물기 빼는 법', '12월 10일 · 28초 · 조회수 2천', '두부 요리 모음', '공개 중', '둘 다 있음'],
  ['찌개 간 맞추기', '12월 7일 · 40초 · 조회수 1천', '첫눈 오는 날 찌개', '공개 중', '자막만 있음'],
  ['내가 쓰는 칼 소개', '12월 6일 · 55초 · 조회수 1천', '첫눈 오는 날 찌개', '나만 보기', '자막만 있음'],
]

export function MyClipsPage() {
  const titleRef = usePage('내가 만든 클립')
  const [start, setStart] = useState(0)
  const [end, setEnd] = useState(2)
  const [shift, setShift] = useState([0, 0]) // 시작과 끝을 초 단위로 조금씩 옮긴 값
  const [open, setOpen] = useState<(typeof OPEN)[number][0]>('all')
  const [name, setName] = useState('국 간 맞추는 때')
  const [show, setShow] = useState<(typeof CLIP_SHOW)[number][0]>('all')
  const [find, setFind] = useState('')
  const [rows, setRows] = useState(MY_CLIPS)
  const seconds = (at: string) => at.split(':').reduce((sum, part) => sum * 60 + Number(part), 0)
  const fmt = (value: number) => `${Math.floor(value / 3600)}:${String(Math.floor(value / 60) % 60).padStart(2, '0')}:${String(value % 60).padStart(2, '0')}`
  const from = seconds(CUES[start][0]) + shift[0]
  const to = seconds(CUES[end][0]) + 4 + shift[1]
  const nudge = (which: 0 | 1, by: number) => setShift(which === 0 ? [shift[0] + by, shift[1]] : [shift[0], shift[1] + by])
  const list = rows.filter(([title, , , state]) => title.includes(find.trim()) && (show === 'all' || (show === 'open' && state === '공개 중') || (show === 'me' && state === '나만 보기')))
  return (
    <Page title="내가 만든 클립" titleRef={titleRef} sub="방송과 영상에서 짧은 장면을 잘라 만들어요." actions={
      <button type="button" className="button primary" onClick={() => document.getElementById('clip-make')?.focus()}>새 클립 만들기</button>
    }>
      <Listen text="클립을 6개 만들었어요. 지난 28일 동안 1만 4천 번 봤어요." />
      <Stats items={[['내가 만든 클립', '6개', '모두 이번 달에 만들었어요'], ['지난 28일 조회수', '1만 4천 회', '한 개에 평균 2천 3백 회'], ['가장 많이 본 클립', '5천 회', '김장 양념 비율 한 번에 보기'], ['공개 중', '5개', '나만 보기 1개']]} />
      <Box title="새 클립 만들기">
        <h3 id="clip-make" tabIndex={-1} className="sr-only">새 클립 만들기</h3>
        <div className="st-row" style={{ justifyContent: 'space-between', marginBottom: '0.75rem' }}>
          <p>1. 자를 방송이나 영상: 겨울 국 끓이기 (12월 22일)</p>
          <button type="button" className="button st-outline" onClick={() => announce('다른 방송이나 영상 고르기는 아직 준비 중입니다.')}>다른 것 고르기</button>
        </div>
        <div className="st-clip-steps">
          <div>
            <div className="st-row" style={{ justifyContent: 'space-between', marginBottom: '0.5rem' }}>
              <h3 style={{ margin: 0 }}>2. 시작과 끝을 대사로 고르기</h3>
              <div className="st-row"><button type="button" className="button st-outline" onClick={() => announce('앞 대사가 더 없습니다.')}>앞 대사 보기</button><button type="button" className="button st-outline" onClick={() => announce('뒤 대사가 더 없습니다.')}>뒤 대사 보기</button></div>
            </div>
            <ul className="st-cue-list" role="list">
              {CUES.map(([at, line], index) => (
                <li key={at} className={index === start || index === end ? 'picked' : undefined}>
                  <b>{at}</b><span>{line}</span>
                  {index === start ? <em>✓ 시작</em> : <button type="button" className="button st-outline" disabled={index > end} onClick={() => { setStart(index); setShift([0, shift[1]]) }}>시작으로<span className="sr-only">: {at}</span></button>}
                  {index === end ? <em>✓ 끝</em> : <button type="button" className="button st-outline" disabled={index < start} onClick={() => { setEnd(index); setShift([shift[0], 0]) }}>끝으로<span className="sr-only">: {at}</span></button>}
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h3>3. 시간으로 조금씩 맞추기</h3>
            <div className="st-nudge"><span>시작 {fmt(from)}</span><button type="button" className="button st-outline" onClick={() => nudge(0, -1)}>시작 1초 이르게</button><button type="button" className="button st-outline" onClick={() => nudge(0, 1)}>시작 1초 늦게</button></div>
            <div className="st-nudge"><span>끝 {fmt(to)}</span><button type="button" className="button st-outline" onClick={() => nudge(1, -1)}>끝 1초 이르게</button><button type="button" className="button st-outline" onClick={() => nudge(1, 1)}>끝 1초 늦게</button></div>
            <p className="st-hint" aria-live="polite">길이 {to - from}초 · 고른 대사가 끝날 때까지 담아요 · 60초까지 만들 수 있어요</p>
          </div>
          <div>
            <h3>4. 제목과 공개 상태</h3>
            <input className="st-input" aria-label="클립 제목" value={name} onChange={(event) => setName(event.target.value)} />
          </div>
          <div style={{ alignSelf: 'end' }}><Chips label="공개 상태" options={OPEN} value={open} onChange={setOpen} /></div>
        </div>
        <div className="st-row" style={{ justifyContent: 'space-between', marginTop: '1rem' }}>
          <p className="st-hint">자막과 해설은 방송 것을 그대로 가져와요.</p>
          <div className="st-row">
            <button type="button" className="button st-outline" onClick={() => announce(`미리 보기: ${CUES[start][1]}부터 ${CUES[end][1]}까지`)}>미리 보기 (화면과 소리)</button>
            <button type="button" className="button primary" disabled={to - from > 60 || !name.trim()} onClick={() => {
              setRows([[name.trim(), `오늘 · ${to - from}초 · 조회수 0`, '겨울 국 끓이기', open === 'all' ? '공개 중' : '나만 보기', '둘 다 있음'], ...rows]); announce(`“${name.trim()}” 클립을 저장했습니다.`)
            }}>클립 저장하기</button>
          </div>
        </div>
      </Box>
      <div className="st-filters"><Chips label="보기" shown options={CLIP_SHOW} value={show} onChange={setShow} /><Find label="제목으로 찾기" value={find} onChange={setFind} /></div>
      <Box title="클립 목록 · 최근 만든 순" className="st-focus">
        <div className="st-scroll">
          <table className="st-table">
            <thead><tr><th scope="col">제목</th><th scope="col">자른 방송·영상</th><th scope="col">공개 상태</th><th scope="col">자막·해설</th><th scope="col"><span className="sr-only">할 일</span></th></tr></thead>
            <tbody>
              {list.map(([title, meta, source, state, desc]) => (
                <tr key={title}>
                  <th scope="row" data-label="제목"><span className="st-title-cell"><Thumb /><span>{title}<small className="st-hint">{meta}</small></span></span></th>
                  <td data-label="자른 방송·영상">{source}</td><td data-label="공개 상태">{state}</td><td data-label="자막·해설">{desc}</td>
                  <td><div className="st-cells">
                    <button type="button" className="button st-outline" onClick={() => announce('클립 재생은 아직 준비 중입니다.')}>보기<span className="sr-only">: {title}</span></button>
                    <button type="button" className="button" onClick={() => announce('고치기 화면은 아직 준비 중입니다.')}>고치기<span className="sr-only">: {title}</span></button>
                    <button type="button" className="button st-outline" onClick={() => announce('클립 주소를 복사했습니다.')}>주소 복사<span className="sr-only">: {title}</span></button>
                    <button type="button" className="button st-danger" onClick={() => askDelete(title, () => setRows(rows.filter((row) => row[0] !== title)))}>지우기<span className="sr-only">: {title}</span></button>
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Box>
      <p className="st-hint">[지우기]를 누르면 한 번 더 물어본 뒤 지워요.</p>
    </Page>
  )
}

// ── 내 채널의 클립(S20) ──
const CH_SHOW = [['all', '전체 14'], ['report', '신고된 것 1'], ['hidden', '숨긴 것 2']] as const
const WHO = [['all', '모두'], ['follow', '팔로워만'], ['sub', '구독자만']] as const
// [제목, 날짜·길이·조회수, 만든 사람, 자른 방송·영상, 상태]
const CH_CLIPS = [
  ['김장 속 넣는 법', '오늘 · 48초 · 조회수 200', '파도', '함께 만드는 김장', '보이는 중'],
  ['국 끓이다 웃은 장면', '오늘 · 22초 · 조회수 900', '시청자2', '겨울 국 끓이기', '보이는 중'],
  ['방송인 말실수', '어제 · 15초 · 조회수 300', '시청자9', '반찬 라이브', '신고됨'],
  ['콩나물 무침 1분 정리', '12월 18일 · 58초 · 조회수 1천', '밝은하루', '반찬 라이브', '보이는 중'],
  ['두부 뒤집기 성공', '12월 10일 · 19초 · 조회수 2천', '파도', '두부 요리 모음', '보이는 중'],
  ['찌개 끓는 소리', '12월 6일 · 30초 · 조회수 600', '소리없는밤', '첫눈 오는 날 찌개', '숨김'],
]

export function ChannelClipsPage() {
  const titleRef = usePage('내 채널의 클립')
  const [show, setShow] = useState<(typeof CH_SHOW)[number][0]>('all')
  const [order, setOrder] = useState<(typeof ORDER)[number][0]>('new')
  const [find, setFind] = useState('')
  const [rows, setRows] = useState(CH_CLIPS)
  const [allow, setAllow] = useState(true)
  const [who, setWho] = useState<(typeof WHO)[number][0]>('all')
  const [report, setReport] = useState(true)
  const setState = (title: string, state: string) => setRows(rows.map((row) => (row[0] === title ? [row[0], row[1], row[2], row[3], state] : row)))
  const list = rows.filter(([title, , maker, , state]) => (title.includes(find.trim()) || maker.includes(find.trim())) && (show === 'all' || (show === 'report' && state === '신고됨') || (show === 'hidden' && state === '숨김')))
  return (
    <Page title="내 채널의 클립" titleRef={titleRef} sub="시청자가 내 방송과 영상으로 만든 클립을 봐요.">
      <Listen text={report ? '시청자가 만든 클립은 14개예요. 확인을 기다리는 신고가 1개 있어요.' : '시청자가 만든 클립은 14개예요. 확인할 신고는 없어요.'} />
      <Stats items={[['시청자가 만든 클립', '14개', '모두 이번 달에 만들었어요'], ['지난 28일 조회수', '8천 회', '새 시청자 210명이 들어왔어요'], ['만든 사람', '8명', '파도님이 가장 많이 만들었어요'], ['신고된 클립', report ? '1개' : '0개', report ? '확인이 필요해요' : '모두 확인했어요']]} />
      {report && (
        <Box title="확인할 신고 1개 · “방송인 말실수”" className="st-warn">
          <p className="st-hint" style={{ marginBottom: '0.75rem' }}>신고 이유: 앞뒤를 잘라 다른 뜻으로 들려요 (3명이 신고) · 만든 사람: 시청자9 (이미 활동 제한 중 · 2시간 남음)</p>
          <div className="st-row">
            <button type="button" className="button st-outline" onClick={() => announce('클립 재생은 아직 준비 중입니다.')}>클립 보기</button>
            <button type="button" className="button st-outline" onClick={() => { setReport(false); setState('방송인 말실수', '보이는 중'); announce('문제없음으로 두었습니다.') }}>문제없음으로 두기</button>
            <button type="button" className="button st-danger" onClick={() => { setReport(false); setState('방송인 말실수', '숨김'); announce('클립을 숨겼습니다. 언제든 다시 보이게 할 수 있습니다.') }}>클립 숨기기</button>
            <button type="button" className="button st-danger" onClick={() => announce('제한 기간 바꾸기는 활동 제한 화면에서 합니다.')}>제한 기간 바꾸기</button>
          </div>
        </Box>
      )}
      <div className="st-filters st-filters-split">
        <Chips label="보기" shown options={CH_SHOW} value={show} onChange={setShow} />
        <Chips label="순서" shown options={ORDER} value={order} onChange={setOrder} />
        <Find label="제목이나 만든 사람 찾기" value={find} onChange={setFind} />
      </div>
      <Box title="클립 목록">
        <div className="st-scroll">
          <table className="st-table">
            <thead><tr><th scope="col">제목</th><th scope="col">만든 사람</th><th scope="col">자른 방송·영상</th><th scope="col">상태</th><th scope="col"><span className="sr-only">할 일</span></th></tr></thead>
            <tbody>
              {list.map(([title, meta, maker, source, state]) => (
                <tr key={title}>
                  <th scope="row" data-label="제목"><span className="st-title-cell"><Thumb /><span>{title}<small className="st-hint">{meta}</small></span></span></th>
                  <td data-label="만든 사람">{maker}</td><td data-label="자른 방송·영상">{source}</td><td data-label="상태">{state}</td>
                  <td><div className="st-cells">
                    <button type="button" className="button st-outline" onClick={() => announce('클립 재생은 아직 준비 중입니다.')}>보기<span className="sr-only">: {title}</span></button>
                    <button type="button" className="button st-outline" onClick={() => announce('클립 주소를 복사했습니다.')}>주소 복사<span className="sr-only">: {title}</span></button>
                    {state === '숨김'
                      ? <button type="button" className="button st-blue-line" onClick={() => { setState(title, '보이는 중'); announce(`“${title}”을 다시 보이게 했습니다.`) }}>다시 보이기<span className="sr-only">: {title}</span></button>
                      : <button type="button" className="button st-outline" onClick={() => { setState(title, '숨김'); announce(`“${title}”을 숨겼습니다.`) }}>숨기기<span className="sr-only">: {title}</span></button>}
                    {maker === '시청자9'
                      ? <button type="button" className="button st-blue-line" onClick={() => announce('시청자9님의 제한을 풀었습니다.')}>제한 풀기<span className="sr-only">: {maker}</span></button>
                      : <button type="button" className="button st-danger" onClick={() => announce(`${maker}님을 10분 동안 제한했습니다.`)}>활동 제한<span className="sr-only">: {maker}</span></button>}
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Box>
      <Pager total="3쪽" note="숨긴 클립은 언제든 다시 보이게 할 수 있어요." />
      <Box title="시청자가 클립을 만드는 규칙" className="st-focus">
        <SwitchRow title="시청자가 클립을 만들 수 있게 하기" hint="끄면 새 클립을 만들 수 없어요. 이미 만든 클립은 남아 있어요" checked={allow} onChange={() => setAllow(!allow)} />
        <div className="st-field" style={{ marginTop: '0.875rem' }}><span className="st-label">만들 수 있는 사람</span><Chips label="만들 수 있는 사람" options={WHO} value={who} onChange={setWho} /></div>
      </Box>
    </Page>
  )
}

// ── 동영상 재생목록(S21) ──
interface Playlist { name: string; about: string; open: boolean; plays: string; videos: [string, string][] }
const PLAYLISTS: Playlist[] = [
  { name: '저녁 요리', about: '퇴근하고 30분 안에 만드는 저녁 요리예요.', open: true, plays: '9천', videos: [['요리 초보도 30분이면 끝나는 저녁 3가지', '12분 · 조회수 12만 · 공개 중'], ['김치찌개 맛 내기', '11분 · 조회수 9천 · 공개 중'], ['된장국 끓이기', '8분 · 조회수 5천 · 공개 중'], ['두부조림 만들기', '9분 · 조회수 4천 · 공개 중']] },
  { name: '반찬 모음', about: '한 번 만들어 두면 며칠 먹는 반찬이에요.', open: true, plays: '6천', videos: [['5분 반찬 3종', '6분 · 조회수 3만 · 공개 중'], ['콩나물 무침', '5분 · 조회수 2천 · 공개 중'], ['멸치 볶음', '7분 · 조회수 1천 · 공개 중']] },
  { name: '살림 이야기', about: '부엌 살림 이야기예요.', open: true, plays: '3천', videos: [['냉장고 정리법', '9분 · 조회수 1만 · 공개 중'], ['밥 맛있게 짓기', '7분 · 조회수 8천 · 공개 중']] },
  { name: '연습용 모음', about: '연습으로 찍은 영상이에요.', open: false, plays: '1천', videos: [['칼 가는 법', '8분 · 조회수 6천 · 나만 보기']] },
]
const LOOSE: [string, string, string, string][] = [['맑은 국 끓이는 법', '12월 23일', '아직 공개 전', '준비 중 62%'], ['칼 가는 법', '12월 2일', '6천 회', '나만 보기']]
const VIEW = [['all', '모두'], ['me', '나만 보기']] as const

export function PlaylistsPage() {
  const titleRef = usePage('동영상 재생목록')
  const [lists, setLists] = useState(PLAYLISTS)
  const [picked, setPicked] = useState(0)
  const list = lists[picked]
  const update = (next: Playlist) => setLists(lists.map((item, index) => (index === picked ? next : item)))
  function move(from: number, to: number) {
    const videos = [...list.videos]
    const [video] = videos.splice(from, 1)
    videos.splice(to, 0, video)
    update({ ...list, videos })
    announce(`${to + 1}번째로 옮겼어요.`) // Figma: 순서를 바꾸면 “2번째로 옮겼어요”처럼 소리와 글로 알려 준다
  }
  function moveList() {
    if (picked >= lists.length - 1) return
    const next = [...lists]
    ;[next[picked], next[picked + 1]] = [next[picked + 1], next[picked]]
    setLists(next); setPicked(picked + 1)
    announce(`“${list.name}”을 아래로 옮겼어요.`)
  }
  return (
    <Page title="동영상 재생목록" titleRef={titleRef} sub="영상을 묶고, 보여 줄 순서를 정해요." actions={
      <button type="button" className="button primary" onClick={() => announce('새 재생목록 만들기 창은 아직 준비 중입니다.')}>새 재생목록 만들기</button>
    }>
      <Listen text={`재생목록이 ${lists.length}개 있어요. 아직 묶지 않은 영상은 2개예요.`} />
      <Stats items={[['재생목록', `${lists.length}개`, '공개 중 3개, 나만 보기 1개'], ['묶은 영상', '10개', '아직 묶지 않은 영상 2개'], ['재생목록에서 이어 본 횟수', '1만 9천 회', '지난 28일 · 저녁 요리가 가장 많아요']]} />
      <div className="st-two">
        <Box title="내 재생목록">
          <ul className="st-pick-list" role="list">
            {lists.map((item, index) => (
              <li key={item.name} className={index === picked ? 'on' : undefined}>
                <div><b>{item.name}</b><p className="st-hint">영상 {item.videos.length}개 · {item.open ? '공개 중' : '나만 보기'} · 이어 본 횟수 {item.plays}</p></div>
                {index === picked ? <span className="st-accent" aria-current="true">✓ 고른 목록</span> : <button type="button" className="button st-outline" onClick={() => setPicked(index)}>고르기<span className="sr-only">: {item.name}</span></button>}
              </li>
            ))}
          </ul>
          <p className="st-hint">위에 있는 목록부터 채널에 보여요.</p>
          <div className="st-row" style={{ marginTop: '0.75rem' }}>
            <button type="button" className="button st-outline" disabled={picked >= lists.length - 1} onClick={moveList}>“{list.name}” 아래로 옮기기</button>
            {picked === 0 && <span className="st-hint">맨 위에 있어서 더 올릴 수 없어요.</span>}
          </div>
          <div className="st-row" style={{ marginTop: '0.5rem' }}>
            <button type="button" className="button st-danger" onClick={() => askDelete(list.name, () => { setLists(lists.filter((_, index) => index !== picked)); setPicked(0) })}>“{list.name}” 지우기</button>
            <span className="st-hint">한 번 더 물어봐요. 영상은 남아요</span>
          </div>
        </Box>
        <Box title={list.name} actions={
          <>
            <button type="button" className="button st-outline" onClick={() => announce('이름과 설명 고치기 창은 아직 준비 중입니다.')}>이름과 설명 고치기</button>
            <button type="button" className="button primary" onClick={() => announce('아래 「아직 묶지 않은 영상」에서 넣을 수 있어요.')}>영상 넣기</button>
          </>
        }>
          <p>설명: {list.about}</p>
          <p className="st-hint">끌어서 옮기지 않아도 [위로], [아래로]로 순서를 바꿀 수 있어요.</p>
          <ol className="st-order">
            {list.videos.map(([title, meta], index) => (
              <li key={title}>
                <Thumb />
                <div><b>{index + 1}. {title}</b><p className="st-hint">{meta}</p></div>
                {index > 0 && <button type="button" className="button st-outline" onClick={() => move(index, index - 1)}>위로<span className="sr-only">: {title}</span></button>}
                {index < list.videos.length - 1 && <button type="button" className="button st-outline" onClick={() => move(index, index + 1)}>아래로<span className="sr-only">: {title}</span></button>}
                <button type="button" className="button st-danger" onClick={() => { update({ ...list, videos: list.videos.filter((_, at) => at !== index) }); announce(`“${title}”을 뺐어요.`) }}>빼기<span className="sr-only">: {title}</span></button>
              </li>
            ))}
          </ol>
          <p className="st-hint">순서를 바꾸면 “2번째로 옮겼어요”처럼 소리와 글로 알려 줘요.</p>
          <div className="st-field" style={{ marginTop: '0.875rem' }}>
            <span className="st-label">볼 수 있는 사람</span>
            <Chips label="볼 수 있는 사람" options={VIEW} value={list.open ? 'all' : 'me'} onChange={(value) => update({ ...list, open: value === 'all' })} />
          </div>
        </Box>
      </div>
      <Box title="아직 묶지 않은 영상" className="st-focus">
        <table className="st-table">
          <thead><tr><th scope="col">제목</th><th scope="col">올린 날</th><th scope="col">조회수</th><th scope="col">공개 상태</th><th scope="col"><span className="sr-only">할 일</span></th></tr></thead>
          <tbody>
            {LOOSE.map(([title, date, views, state]) => (
              <tr key={title}>
                <th scope="row" data-label="제목"><span className="st-title-cell"><Thumb />{title}</span></th>
                <td data-label="올린 날">{date}</td><td data-label="조회수">{views}</td><td data-label="공개 상태">{state}</td>
                <td><div className="st-cells"><button type="button" className="button st-outline" onClick={() => { update({ ...list, videos: [...list.videos, [title, `${state}`]] }); announce(`“${title}”을 “${list.name}”에 넣었어요.`) }}>재생목록에 넣기<span className="sr-only">: {title}</span></button></div></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Box>
    </Page>
  )
}

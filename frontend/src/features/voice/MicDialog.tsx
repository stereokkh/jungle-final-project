import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { announce } from '../../a11y/announce'
import Modal from '../../a11y/Modal'
import { speak, stopSpeaking } from '../../a11y/speech'
import { useApp, type VoiceCommand } from '../../app/AppContext'
import { useMember } from '../../app/useMember'
import { askVoice, USE_SAMPLE } from '../../data/api'
import { pathOf } from '../../data/types'
import { useVideos } from '../../data/videos'
import { useViewer } from '../../data/ViewerProvider'
import Icon from '../../shared/Icon'
import { watching } from '../player/mini'
import { listen } from './listen'
import { findCommand } from './match'

const LAST = '저번에 보던 거 틀어 줘'

// AI에게 맡길 말: '찾아 줘'가 아닌 부탁이나 질문. 낱말만 말한 것은 기다리지 않고 바로 검색한다.
const REQUEST = /(줘|주세요|줘요|줄래|볼래|\?)[.!]?$/
const FIND = /찾아|검색/
let asked = 0 // 가장 나중에 한 말의 번호

type Props = { commands: VoiceCommand[]; onClose: () => void }

// 브라우저가 알려 준 오류 이름을 할 일로 바꾼다
function failure(error: string) {
  if (error === 'NotAllowedError' || error === 'not-allowed') return '마이크를 쓸 수 없습니다. 브라우저에서 마이크를 허용해 주세요.'
  if (error === 'NotFoundError' || error === 'audio-capture') return '마이크를 찾을 수 없습니다. 마이크를 연결해 주세요.'
  if (['NotSupportedError', 'language-not-supported', 'service-not-allowed'].includes(error)) {
    return '이 브라우저는 한국어 음성 인식을 지원하지 않습니다. 크롬에서 열거나 글로 입력해 주세요.'
  }
  if (error === 'network') return '음성 인식에 연결하지 못했습니다. 인터넷 연결을 확인해 주세요.'
  return '잘 듣지 못했습니다. 다시 말해 주세요.'
}

// 말하거나 입력하기. 마이크가 없어도 똑같이 쓸 수 있게 입력칸을 처음부터 보여 준다.
export default function MicDialog({ commands, onClose }: Props) {
  const afterClose = useRef<() => void>(undefined)
  // 창이 사라진 뒤에 움직인다. 먼저 움직이면 "멈춰 줘"로 멈춘 영상을 창이 닫히면서 다시 재생한다(usePlayer의 held).
  function closed() {
    stopSpeaking()
    onClose()
    setTimeout(() => afterClose.current?.())
  }
  return (
    <Modal title="말하거나 입력하기" onClose={closed}>
      {(close) => <Listening commands={commands} onClose={close} onDone={(act) => { afterClose.current = act; close() }} />}
    </Modal>
  )
}

function Listening({ commands, onClose, onDone }: Props & { onDone: (act: () => void) => void }) {
  const navigate = useNavigate()
  const { openDialog, toast } = useApp()
  const { watched, subscribed, saved, signedIn } = useViewer()
  const { videos } = useVideos()
  const member = useMember()
  const inputRef = useRef<HTMLInputElement>(null)
  const [empty, setEmpty] = useState(false)
  const [turn, setTurn] = useState(0) // 다시 말하기를 누르면 바뀐다
  const [status, setStatus] = useState('마이크를 켜고 있습니다.')
  const [on, setOn] = useState(true) // 마이크를 켜고 있거나 듣는 중
  const [heard, setHeard] = useState('')
  const [answer, setAnswer] = useState('')
  const stopRef = useRef(() => {})

  const places: [test: RegExp, to: string][] = [
    [/^시작화면/, '/start'], [/^홈(열|보|화면|으?로|$)/, '/'], [/^라이브(열|보|화면|로|$)/, '/live'], [/^구독(열|보|화면|한|으로|$)/, '/subscriptions'], [/^(내페이지|보관함|시청기록)/, '/library'], [/^설정(열|보|화면|으로|$)/, '/settings'],
  ]
  // 마지막에 본 영상. 지금 보고 있는 영상은 기록의 맨 앞에 있어서 뺀다. 보던 위치부터 재생하는 것은 시청 화면이 한다.
  const watchLast = () => member('보던 영상을 이어 보려면', () => {
    const now = watching.get()
    const last = watched.find(({ video_id }) => video_id !== now?.video_id)
    if (last) navigate(pathOf(last), { state: { play: true } }) // 말로 틀어 달라고 했으니 시각 지원에서도 바로 재생한다
    else toast(now ? '이 영상 말고는 본 영상이 없습니다.' : '아직 본 영상이 없습니다.')
  })
  // 묻는 말에는 창을 닫지 않고 답을 읽어 준다. 영상이 멈춰 있어서 소리가 겹치지 않고, 이어서 말할 수 있다.
  const names = (what: string, items: string[]) => (items.length > 0 ? `${what} ${items.length}개입니다. ${items.slice(0, 5).join('. ')}.` : `${what}이 없습니다.`)
  const WHAT = '(?:뭐있어|뭐있지|읽어줘|알려줘|들려줘)$'
  const questions: [test: RegExp, answer: () => string][] = [
    [/^(도움말|(뭐|무슨말)(을|를)?할수있어|명령어(알려줘|뭐있어)?)$/, () => `이렇게 말할 수 있습니다. ${[...commands.filter(({ phrase }) => !/^([2-9]|\d\d+)번/.test(phrase)).map(({ phrase }) => phrase), LAST].join(', ')}`],
    [new RegExp(`^(?:내가)?구독(?:한|하는|중인)?(?:채널|목록)(?:이|은|에)?${WHAT}`), () => names('구독한 채널', subscribed)],
    [new RegExp(`^(?:내가)?(?:구독한(?:데서|채널에서|채널에)?)?(?:새로올라온|새|최신)영상(?:이|은)?${WHAT}`), () => names('구독한 채널의 새 영상', videos.filter((video) => subscribed.includes(video.channel.name)).sort((a, b) => b.published_at.localeCompare(a.published_at)).slice(0, 5).map(({ title }) => title))],
    [new RegExp(`^(?:내)?나중에볼(?:영상|목록)(?:이|은|에|에는)?${WHAT}`), () => names('나중에 볼 영상', videos.filter(({ video_id }) => saved.includes(video_id)).map(({ title }) => title))],
    [new RegExp(`^(?:내)?(?:시청기록|최근(?:에)?본(?:영상|거))(?:이|은)?${WHAT}|^(?:내가)?(?:최근에|요즘)(?:내가)?(?:뭐|무슨영상)(?:을)?봤(?:어|지|더라)$`), () => names('최근에 본 영상', watched.map(({ title }) => title))],
  ]
  function answerOf(words: string) {
    const said = words.replace(/[\s?.!,]/g, '')
    const index = questions.findIndex(([test]) => test.test(said))
    if (index < 0) return undefined
    return index > 0 && !signedIn ? '로그인하면 들을 수 있습니다.' : questions[index][1]()
  }
  function run(words: string) {
    asked += 1
    const known = findCommand([...commands, { phrase: LAST, run: watchLast }], words)
    if (known) return known.run()
    const said = words.replace(/[\s?.!,]/g, '')
    if (/^(새)?알림(열|보|화면|으로|$)/.test(said)) return openDialog('notices')
    if (/^(뒤로|이전화면)/.test(said)) return navigate(-1)
    const place = places.find(([test]) => test.test(said))
    if (place) return navigate(place[1])
    if (!USE_SAMPLE && REQUEST.test(words.trim()) && !FIND.test(words)) return void ask(words)
    search(words)
  }
  function search(words: string) {
    const query = words.trim().replace(/\s*(영상)?\s*(찾아|검색해|틀어)\s*(줘|주세요)[.!]?$/, '')
    navigate(`/search?${new URLSearchParams({ q: query })}`, { state: { read: true } })
  }
  async function ask(words: string) {
    const turn = asked
    const page = window.location.href
    announce('알아보고 있습니다.')
    // 60개까지만 보낸다. 다음 영상이 많으면 '12번 재생' 같은 말이 다른 명령을 밀어내므로 뒤로 보낸다.
    const phrases = commands.map(({ phrase }) => phrase).sort((a, b) => Number(/^\d+번/.test(a)) - Number(/^\d+번/.test(b))).slice(0, 60)
    const answer = await askVoice(words.slice(0, 200), phrases, watched.slice(0, 10).map((video) => video.video_id)).catch(() => null)
    if (turn !== asked || page !== window.location.href) return // 기다리는 동안 다른 말을 했거나 화면을 옮겼다
    const known = (answer?.commands ?? []).map((phrase) => findCommand(commands, phrase)).filter((command) => command !== undefined)
    known.forEach((command) => command.run())
    if (answer?.video_id) navigate(`/watch/${encodeURIComponent(answer.video_id)}`, { state: { play: true } })
    else if (known.length === 0 && answer?.say) announce(answer.say)
    else if (known.length === 0) search(words)
  }
  const examples = [...commands.filter(({ quiet }) => !quiet).slice(0, 5).map(({ phrase }) => phrase), '김장 영상 찾아 줘', LAST, '설정 열어 줘']

  // 잘못 들었는지 알 수 있게 들은 말을 먼저 알린다
  function start(words: string) {
    const said = answerOf(words)
    if (!said) return onDone(() => { announce(`“${words}”`); run(words) })
    stopRef.current()
    setOn(false)
    setHeard('')
    setStatus(`“${words}”`)
    setAnswer(said)
    speak(said)
  }
  // 듣는 동안 화면이 등록한 말이 바뀔 수 있어서, 다 들은 때의 것을 쓴다
  const latest = useRef(start)
  useEffect(() => { latest.current = start })

  useEffect(() => {
    let current = true
    stopSpeaking()
    const listening = listen({
      onStart: () => { if (current) setStatus('듣고 있습니다. 말해 주세요.') },
      onText: (text) => { if (current) setHeard(text) },
    })
    stopRef.current = () => { current = false; listening.stop() }
    void listening.done.then(({ text, error }) => {
      if (!current) return
      if (text) return latest.current(text)
      setOn(false)
      setStatus(failure(error))
    })
    return () => stopRef.current()
  }, [turn])

  function stop() {
    stopRef.current()
    setOn(false)
    setHeard('')
    setStatus('듣기를 멈췄습니다.')
  }
  function again() {
    setEmpty(false)
    setAnswer('')
    setOn(true)
    setStatus('마이크를 켜고 있습니다.')
    setTurn(turn + 1)
  }
  function submit(event: FormEvent) {
    event.preventDefault()
    const words = inputRef.current!.value.trim()
    if (words) return start(words)
    setEmpty(true)
    inputRef.current!.focus()
  }

  return (
    <div className="mic-dialog">
      <div className="mic-mark"><Icon name="mic" /></div>
      <p role="status">{status}</p>
      <p className="heard">{heard && `“${heard}”`}</p>
      {answer && <p>{answer}</p>}
      <button type="button" className="button primary" onClick={on ? stop : again}>{on ? '그만 듣기' : '다시 말하기'}</button>
      <form className="write" onSubmit={submit}>
        <input ref={inputRef} aria-label="할 말" aria-describedby="mic-error" aria-invalid={empty || undefined} placeholder="예) 김장 영상 찾아 줘" autoComplete="off" onChange={() => { setEmpty(false); if (on) stop() }} />
        <button type="submit" className="button">실행</button>
      </form>
      <p id="mic-error" role="alert" className="form-error">{empty && '할 말을 입력해 주세요'}</p>
      <h3>이 화면에서 할 수 있는 말</h3>
      <div className="choices">{examples.map((phrase) => <button key={phrase} type="button" onClick={() => start(phrase)}>“{phrase}”</button>)}</div>
      <button type="button" className="button" onClick={onClose}>닫기</button>
    </div>
  )
}

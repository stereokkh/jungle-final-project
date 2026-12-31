import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { announce } from '../a11y/announce'
import Modal from '../a11y/Modal'
import { usePage } from '../a11y/usePage'
import Icon from '../shared/Icon'
import { canUpload, changeVideo, createVideo, fetchMine, markUploaded, MAX_BYTES, publishVideo, sendFile, STUDIO_SAMPLE, uploadErrorText } from './studioApi'

export const CATEGORIES = ['요리', '게임', '음악', '여행', '연예⁠·⁠일상', '교육', '스포츠', '뉴스', '다큐', '드라마', '기타']
const STEPS = ['파일 선택', '세부 정보', 'AI 해설⁠·⁠자막', '공개 설정'] as const
const MAKING = [['대사 자막', 9], ['소리 자막', 7], ['음성 해설', 5]] as const // [이름, 서버 없을 때 한 번에 오르는 %]
const plain = (text: string) => text.replace(/\u2060/g, '') // 서버는 줄바꿈 막는 글자(U+2060) 없는 이름을 받는다
const sizeText = (bytes: number) => (bytes >= 1024 ** 3 ? `${(bytes / 1024 ** 3).toFixed(1)}GB` : `${Math.max(1, Math.round(bytes / 1024 ** 2))}MB`)
const clock = (sec: number) => `${Math.floor(sec / 60)}:${String(Math.round(sec % 60)).padStart(2, '0')}`

// 영상 올리기(Figma v0.7 6-1, 휴대폰 M5). 파일 선택 → 세부 정보 → AI 해설·자막 → 공개 설정 네 단계로 나눈다.
// 파일을 고르면 바로 올리기 시작하고(업로드 API: studioApi.ts), 올리기가 끝나면 서버가 대사 자막·소리 자막·음성 해설을 만든다.
// [게시 전에 내가 검수하기](Figma, 12/21 결정): 켜면 승인한 해설·자막만 공개하고, 다 만들면 검수하러 가자는 창을 연다.
// 끄면 다 만드는 대로 AI 결과를 영상과 함께 바로 공개한다.
// 서버 주소(VITE_API_URL)가 없으면 올리기와 만들기 진행을 흉내 낸다.
export default function UploadPage() {
  const titleRef = usePage('영상 올리기')
  const navigate = useNavigate()
  const fileRef = useRef<HTMLInputElement>(null)
  const nameRef = useRef<HTMLInputElement>(null)
  const reviewRef = useRef<HTMLButtonElement>(null)
  const [step, setStep] = useState(0) // 지금 보는 단계(0부터)
  const [file, setFile] = useState('')
  const [length, setLength] = useState('') // 영상 길이. 브라우저가 파일에서 읽는다
  const [videoId, setVideoId] = useState('') // 서버가 준 영상 번호
  const [title, setTitle] = useState('')
  const [about, setAbout] = useState('')
  const [category, setCategory] = useState('기타')
  const [uploaded, setUploaded] = useState(0) // 올린 %
  const [made, setMade] = useState([0, 0, 0]) // 대사 자막·소리 자막·음성 해설을 만든 %. 서버는 %를 주지 않아 0 또는 100이다
  const [failed, setFailed] = useState('') // 올리기나 만들기가 실패한 까닭
  const [review, setReview] = useState(true) // [게시 전에 내가 검수하기]. Figma처럼 처음에는 켜 둔다
  const [waiting, setWaiting] = useState(false) // [올리기 마치기]를 눌렀는데 AI가 아직 만드는 중
  const [asking, setAsking] = useState(false) // 「검수하러 갈까요?」 창(검수를 켰을 때만)
  const [busy, setBusy] = useState(false) // 저장이나 게시를 보내는 중
  const [error, setError] = useState('')
  const ready = made.every((value) => value >= 100)

  // 서버가 없을 때: 올리기 → 만들기 진행을 흉내 낸다
  useEffect(() => {
    if (!STUDIO_SAMPLE || !file || ready) return
    const timer = setInterval(() => {
      setUploaded((value) => Math.min(100, value + 20))
      setMade((old) => (uploaded < 100 ? old : old.map((value, index) => Math.min(100, value + MAKING[index][1]))))
    }, 300)
    return () => clearInterval(timer)
  }, [file, ready, uploaded])
  // 서버가 있을 때: 다 올린 뒤 5초마다 변환과 AI 해설·자막이 끝났는지 묻는다(processing → review)
  useEffect(() => {
    if (STUDIO_SAMPLE || !videoId || uploaded < 100 || ready || failed) return
    const timer = setInterval(async () => {
      try {
        const video = await fetchMine(videoId)
        if (video.status === 'review' || video.status === 'published') setMade([100, 100, 100])
        else if (video.status === 'failed') setFailed(video.fail_reason ?? 'AI가 해설과 자막을 만들지 못했습니다.')
      } catch { /* 잠깐 끊겨도 다음 차례에 다시 묻는다 */ }
    }, 5000)
    return () => clearInterval(timer)
  }, [videoId, uploaded, ready, failed])
  useEffect(() => { if (uploaded === 100 && file) announce('영상을 올렸습니다. AI가 해설과 자막을 만들고 있습니다.') }, [uploaded, file])
  useEffect(() => { if (failed) announce(failed, { readOnly: true }) }, [failed])
  useEffect(() => {
    if (!ready || !file) return
    announce('AI가 해설과 자막을 다 만들었습니다.')
    if (!waiting) return
    setWaiting(false)
    if (review) setAsking(true)
    else void publish(false)
  }, [ready]) // eslint-disable-line react-hooks/exhaustive-deps

  // 창이 열리면 [바로 게시]가 아니라 [검수하기]에 초점을 둔다. Enter 한 번에 검수 없이 공개되지 않게 하려는 것이다.
  useEffect(() => {
    if (!asking) return
    const timer = setTimeout(() => reviewRef.current?.focus())
    return () => clearTimeout(timer)
  }, [asking])

  // Figma의 [닫기(Esc)]: 창이 열려 있지 않을 때 Esc를 누르면 대시보드로 돌아간다
  useEffect(() => {
    const close = (event: KeyboardEvent) => { if (event.key === 'Escape' && !asking && !document.querySelector('dialog[open]')) navigate('/studio') }
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [asking, navigate])

  // 올리는 중, 또는 검수를 끄고 자동 게시를 기다리는 중에 창을 닫으면 끊긴다고 브라우저가 묻게 한다
  // (서버에 「다 만들면 자동 공개」 설정이 아직 없어 자동 게시는 이 화면이 한다)
  useEffect(() => {
    const busyNow = (file && uploaded < 100 && !failed) || (waiting && !review)
    if (!busyNow) return
    const stay = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', stay)
    return () => window.removeEventListener('beforeunload', stay)
  }, [file, uploaded, failed, waiting, review])

  function refuse(message: string) {
    setError(message)
    announce(message, { readOnly: true })
    if (fileRef.current) fileRef.current.value = ''
    fileRef.current?.focus()
  }

  async function pick(chosen: File | undefined) {
    if (!chosen) return
    // 고르는 즉시 알린다. 서버도 2GB가 넘으면 받지 않는다
    if (chosen.size > MAX_BYTES) return refuse(`${chosen.name}은 ${sizeText(chosen.size)}라서 올릴 수 없습니다. 2GB까지 올릴 수 있습니다.`)
    if (chosen.size === 0) return refuse(`${chosen.name}은 빈 파일이라서 올릴 수 없습니다.`)
    if (chosen.type && !chosen.type.startsWith('video/')) return refuse(`${chosen.name}은 영상 파일이 아닙니다. MP4나 MOV 파일을 골라 주세요.`)
    if (!STUDIO_SAMPLE && !canUpload()) return refuse('영상을 올리려면 먼저 로그인해 주세요.')
    const name = title.trim() || chosen.name.replace(/\.[^.]+$/, '').trim().slice(0, 100) || '새 영상'
    setFile(chosen.name); setTitle(name); setLength('')
    setUploaded(0); setMade([0, 0, 0]); setFailed(''); setVideoId('')
    setError('')
    setStep(1)
    readLength(chosen)
    announce(`${chosen.name}을 올리기 시작했습니다. 그동안 세부 정보를 적어 주세요.`)
    if (STUDIO_SAMPLE) return
    try {
      const upload = await createVideo({ title: name, category: plain(category), description: about, size_bytes: chosen.size })
      setVideoId(upload.video_id)
      await sendFile(upload, chosen, (percent) => setUploaded(Math.min(99, percent)))
      await markUploaded(upload.video_id)
      setUploaded(100)
    } catch (problem) {
      setFailed(uploadErrorText(problem))
    }
  }

  // 미리보기 칸에 보일 영상 길이를 파일에서 읽는다
  function readLength(chosen: File) {
    const url = URL.createObjectURL(chosen)
    const video = document.createElement('video')
    video.preload = 'metadata'
    video.onloadedmetadata = () => { if (Number.isFinite(video.duration)) setLength(clock(video.duration)); URL.revokeObjectURL(url) }
    video.onerror = () => URL.revokeObjectURL(url)
    video.src = url
  }

  // 적은 세부 정보를 서버에 저장한다. 영상 줄은 파일을 고를 때 이미 만들었다
  async function save() {
    if (STUDIO_SAMPLE || !videoId) return true
    try {
      await changeVideo(videoId, { title: title.trim(), category: plain(category), description: about })
      return true
    } catch (problem) {
      setError(uploadErrorText(problem))
      return false
    }
  }

  function go(next: number) {
    if (next >= 1 && !file) { setError('올릴 영상 파일을 골라 주세요.'); setStep(0); return void fileRef.current?.focus() }
    if (next >= 2 && !title.trim()) { setError('제목을 입력해 주세요.'); setStep(1); return void setTimeout(() => nameRef.current?.focus()) }
    setError('')
    setStep(next)
    titleRef.current?.focus()
    announce(`${next + 1}단계 ${STEPS[next].replace(/\u2060/g, '')}`, { readOnly: true })
  }

  async function finish(event: FormEvent) {
    event.preventDefault()
    if (step < 3) return go(step + 1)
    if (failed) return refuse(failed)
    setBusy(true)
    const saved = await save()
    setBusy(false)
    if (!saved) return
    if (ready) return review ? setAsking(true) : void publish(false)
    setWaiting(true)
    announce(review ? 'AI가 아직 해설과 자막을 만들고 있습니다. 다 만들면 검수하러 갈지 묻습니다.' : 'AI가 아직 해설과 자막을 만들고 있습니다. 다 만들면 바로 게시합니다.')
  }
  async function keep() {
    if (await save()) announce(STUDIO_SAMPLE || !videoId ? '임시 저장했습니다.' : '세부 정보를 저장했습니다. 스튜디오의 콘텐츠에서 이어서 볼 수 있습니다.')
  }
  async function publish(toReview: boolean) {
    const id = videoId || 'new'
    if (toReview) return navigate(`/studio/review/${id}`, { state: { title: title.trim(), review } })
    if (!STUDIO_SAMPLE && videoId) {
      setBusy(true)
      try { await publishVideo(videoId) } catch (problem) { setBusy(false); return setError(uploadErrorText(problem)) }
    }
    navigate(`/studio/done/${id}`, { state: { title: title.trim(), review: false } })
  }
  const percentText = (value: number) => (value >= 100 ? '다 만듦' : STUDIO_SAMPLE ? `만드는 중 · ${value}%` : uploaded < 100 ? '올리기를 기다리는 중' : '만드는 중')

  return (
    <div className="st-page st-upload">
      <form className="st-upload-card" onSubmit={finish} noValidate aria-labelledby="upload-title">
        <div className="st-upload-head">
          <h1 id="upload-title" ref={titleRef} tabIndex={-1}>영상 올리기</h1>
          <button type="button" className="button st-outline" onClick={() => navigate('/studio')}>닫기 <kbd className="st-kbd">Esc</kbd></button>
        </div>
        <ol className="st-steps">
          {STEPS.map((name, index) => (
            <li key={name}>
              <button type="button" className="st-step" aria-current={step === index ? 'step' : undefined} onClick={() => go(index)}>
                {index < step && <Icon name="check" />}{index + 1} {name}
              </button>
            </li>
          ))}
        </ol>
        {error && <p className="st-error" role="alert">{error}</p>}
        {failed && !error && <p className="st-error" role="alert">{failed} <button type="button" className="button st-outline" onClick={() => { setFailed(''); setFile(''); setStep(0); setTimeout(() => fileRef.current?.focus()) }}>다시 고르기</button></p>}

        <div className="st-upload-body">
          <div className="st-upload-main">
            {step === 0 && (
              <div className="st-drop">
                <Icon name="upload" />
                <p>{file ? <b>{file}</b> : '올릴 영상 파일을 골라 주세요.'}</p>
                <p className="st-hint" id="up-limit">MP4, MOV · 2GB까지</p>
                <label className="button st-outline">
                  {file ? '다른 파일 고르기' : '파일 고르기'}
                  <input ref={fileRef} type="file" accept="video/*" className="sr-only" aria-describedby="up-limit" onChange={(event) => void pick(event.target.files?.[0])} />
                </label>
              </div>
            )}
            {step === 1 && (
              <>
                <label className="st-field-label" htmlFor="up-title">제목 (필수)</label>
                <input ref={nameRef} id="up-title" className="st-text" value={title} maxLength={100} aria-describedby="up-title-count" aria-invalid={!!error && !title.trim()}
                  onChange={(event) => setTitle(event.target.value)} />
                <p className="st-hint st-count" id="up-title-count">{title.length}/100</p>
                <label className="st-field-label" htmlFor="up-about">설명</label>
                <textarea id="up-about" className="st-text st-area" rows={3} value={about} maxLength={5000} onChange={(event) => setAbout(event.target.value)} />
                <label className="st-field-label" htmlFor="up-category">분류</label>
                <select id="up-category" className="st-text" value={category} onChange={(event) => setCategory(event.target.value)}>
                  {CATEGORIES.map((name) => <option key={name}>{name}</option>)}
                </select>
                <h2 className="st-accent-title">접근성</h2>
                <div className="st-soft-row">
                  <b>AI가 해설⁠·⁠자막을 자동으로 만듭니다</b>
                  <span className="st-hint">올린 영상마다 대사 자막, 소리 자막(효과음⁠·⁠음악), 음성 해설을 만듭니다. 진행률은 영상 칸에 보입니다.</span>
                </div>
                <label className="st-soft-row st-review-check">
                  <input type="checkbox" checked={review} onChange={(event) => setReview(event.target.checked)} aria-describedby="up-review-hint" />
                  <span><b>게시 전에 내가 검수하기</b><span className="st-hint" id="up-review-hint">AI가 자신 없는 곳을 먼저 보여 줍니다. 끄면 AI가 만든 해설⁠·⁠자막이 바로 공개됩니다.</span></span>
                </label>
                <p className="st-hint">해설⁠·⁠자막 언어: 한국어</p>
              </>
            )}
            {step === 2 && (
              <>
                <h2 className="st-accent-title">AI 해설⁠·⁠자막</h2>
                <ul className="st-making" role="list">
                  {MAKING.map(([name], index) => (
                    <li key={name}>
                      <label htmlFor={`make-${index}`}>{name}<span>{percentText(made[index])}</span></label>
                      {STUDIO_SAMPLE || made[index] >= 100 ? <progress id={`make-${index}`} max={100} value={made[index]} /> : <progress id={`make-${index}`} />}
                    </li>
                  ))}
                </ul>
                <p className="st-hint">{review ? '[게시 전에 내가 검수하기]를 켰습니다. 다 만들면 검수하러 갈지 묻고, 승인한 해설⁠·⁠자막만 공개됩니다.' : '[게시 전에 내가 검수하기]를 껐습니다. 다 만들면 AI가 만든 해설⁠·⁠자막과 함께 바로 공개됩니다.'}</p>
              </>
            )}
            {step === 3 && (
              <>
                <h2 className="st-accent-title">공개 설정</h2>
                <p className="st-field-label">볼 수 있는 사람</p>
                <p><b>누구나 (공개)</b> <span className="st-hint">일부 공개와 비공개는 아직 지원하지 않습니다.</span></p>
                <p className="st-hint">분류: {category}</p>
                <p className="st-hint">검수: {review ? '게시 전에 내가 검수함' : '하지 않음(바로 공개)'}</p>
                {waiting && <p className="st-callout" role="status">{review ? 'AI가 해설⁠·⁠자막을 다 만들면 검수하러 갈지 묻습니다.' : 'AI가 해설⁠·⁠자막을 다 만들면 바로 게시합니다. 이 화면을 닫지 말아 주세요.'}</p>}
              </>
            )}
          </div>

          <aside className="st-upload-side" aria-label="올리는 영상">
            <div className="st-preview-box"><span className="st-hint">{file ? `${file}${length && ` · ${length}`}` : '아직 고른 영상이 없어요'}</span></div>
            {file && (
              <div className="st-progress-box">
                <b>{failed ? '올리지 못함' : uploaded < 100 ? `올리는 중 ${uploaded}%` : '업로드 완료 100%'}</b>
                {MAKING.map(([name], index) => <p key={name}>AI {name} {percentText(made[index])}</p>)}
              </div>
            )}
          </aside>
        </div>

        <div className="st-upload-foot">
          <button type="button" className="button st-soft" onClick={() => void keep()}>임시 저장</button>
          <button type="submit" className="button primary" aria-disabled={busy}>{step < 3 ? `다음: ${STEPS[step + 1]}` : '올리기 마치기'}</button>
        </div>
      </form>

      {asking && (
        <Modal title="해설⁠·⁠자막을 검수하러 갈까요?" describedBy="ask-text" onClose={() => setAsking(false)}>
          {(close) => (
            <>
              <div id="ask-text" className="st-ask">
                <p>「{title.trim()}」의 해설과 자막을 다 만들었습니다. [게시 전에 내가 검수하기]를 켜 두셔서, 검수를 마쳐야 공개됩니다.</p>
                <p>나중에 하면 대시보드의 「검수 대기」에서 이어서 할 수 있습니다.</p>
              </div>
              <div className="row">
                <button type="button" className="button" onClick={() => { close(); navigate('/studio') }}>나중에 하기</button>
                <button ref={reviewRef} type="button" className="button primary" onClick={() => { close(); void publish(true) }}>검수하기</button>
              </div>
            </>
          )}
        </Modal>
      )}
    </div>
  )
}

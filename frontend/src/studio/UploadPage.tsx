import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { announce } from '../a11y/announce'
import Modal from '../a11y/Modal'
import { usePage } from '../a11y/usePage'
import Icon from '../shared/Icon'
import { StudioTitle } from './Parts'

const CATEGORIES = ['요리', '게임', '음악', '여행', '연예⁠·⁠일상', '교육', '스포츠', '뉴스', '다큐', '드라마', '기타']
type Step = 'none' | 'uploading' | 'making' | 'ready'

// 영상 올리기(Figma v0.7). 파일과 정보를 넣고 [올리기]를 누르면 올리고, AI가 해설과 자막을 만든다.
// 다 만들면 「검수할까요?」 창이 열리고, [검수하기]는 검수 화면으로, [바로 게시]는 게시 완료로 간다(12/28 상균 님 요청).
// 업로드 API(#126)가 아직 없어 올리기와 만들기 진행은 흉내 낸다.
export default function UploadPage() {
  const titleRef = usePage('동영상 올리기')
  const navigate = useNavigate()
  const fileRef = useRef<HTMLInputElement>(null)
  const nameRef = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState('')
  const [title, setTitle] = useState('')
  const [about, setAbout] = useState('')
  const [category, setCategory] = useState('기타')
  const [asking, setAsking] = useState(false) // 「검수할까요?」 창
  const [step, setStep] = useState<Step>('none')
  const [percent, setPercent] = useState(0)
  const [errors, setErrors] = useState<{ file?: string; title?: string }>({})
  const busy = step === 'uploading' || step === 'making'
  const reviewRef = useRef<HTMLButtonElement>(null)

  // 창이 열리면 [바로 게시]가 아니라 [검수하기]에 초점을 둔다. Enter 한 번에 검수 없이 공개되지 않게 하려는 것이다.
  // 창(showModal)이 첫 버튼으로 초점을 옮긴 다음에 옮겨야 해서 한 박자 늦춘다.
  useEffect(() => {
    if (!asking) return
    const timer = setTimeout(() => reviewRef.current?.focus())
    return () => clearTimeout(timer)
  }, [asking])

  // 올리기 → 만들기 진행을 흉내 낸다. 진행 숫자는 화면에만 쓰고, 단계가 바뀔 때만 알린다
  useEffect(() => {
    if (step !== 'uploading' && step !== 'making') return
    const timer = setInterval(() => setPercent((value) => Math.min(100, value + 10)), 250)
    return () => clearInterval(timer)
  }, [step])
  useEffect(() => {
    if (percent < 100) return
    if (step === 'uploading') { setStep('making'); setPercent(0); announce('영상을 올렸습니다. AI가 해설과 자막을 만들고 있습니다.') }
    if (step === 'making') { setStep('ready'); setAsking(true) }
  }, [percent, step])

  function pick(chosen: File | undefined) {
    if (!chosen) return
    setFile(chosen.name)
    setStep('none') // 다른 파일을 고르면 처음부터 다시 올린다
    if (title === '') setTitle(chosen.name.replace(/\.[^.]+$/, '').slice(0, 100))
    setErrors({}) // 파일 이름으로 제목도 채우므로 두 오류를 함께 지운다
  }

  function submit(event: React.FormEvent) {
    event.preventDefault()
    const next = { file: file ? undefined : '올릴 영상 파일을 골라 주세요.', title: title.trim() ? undefined : '제목을 입력해 주세요.' }
    setErrors(next)
    if (next.file) return void fileRef.current?.focus()
    if (next.title) return void nameRef.current?.focus()
    if (step === 'ready') return void setAsking(true)
    if (step !== 'none') return void announce('올리는 중입니다. 끝나면 검수할지 묻습니다.')
    setPercent(0); setStep('uploading')
    announce(`${file}을 올리고 있습니다. 끝나면 검수할지 묻습니다.`)
  }
  const go = (review: boolean) => navigate(review ? '/studio/review/new' : '/studio/done/new', { state: { title: title.trim(), review } })

  return (
    <div className="studio-page">
      <StudioTitle title="동영상 올리기" titleRef={titleRef} />
      <form className="studio-columns" onSubmit={submit} noValidate>
        <div>
          <section className="panel" aria-labelledby="file-title">
            <h2 id="file-title">영상 파일</h2>
            <div className="drop">
              <Icon name="upload" />
              <p>{file ? <b>{file}</b> : '올릴 영상 파일을 골라 주세요.'}</p>
              <p className="hint">MP4, MOV · 2GB까지</p>
              <label className="button outline">
                {file ? '다른 파일 고르기' : '파일 고르기'}
                <input ref={fileRef} type="file" accept="video/*" className="sr-only" disabled={busy} aria-invalid={!!errors.file} aria-describedby={errors.file ? 'file-error' : undefined}
                  onChange={(event) => pick(event.target.files?.[0])} />
              </label>
              {errors.file && <p className="error" id="file-error">{errors.file}</p>}
            </div>
            {step !== 'none' && (
              <div className="progress-box">
                <label htmlFor="upload-progress">{step === 'uploading' ? '영상 올리는 중' : step === 'making' ? 'AI가 해설과 자막을 만드는 중' : '해설과 자막을 만들었습니다'}</label>
                <progress id="upload-progress" max={100} value={step === 'ready' ? 100 : percent} />
              </div>
            )}
          </section>

          <section className="panel" aria-labelledby="detail-title">
            <h2 id="detail-title">자세한 정보</h2>
            <label className="field-label" htmlFor="up-title">제목 (필수)</label>
            <input ref={nameRef} id="up-title" className="field" value={title} maxLength={100}
              onChange={(event) => { setTitle(event.target.value); if (event.target.value.trim()) setErrors((old) => ({ ...old, title: undefined })) }}
              aria-invalid={!!errors.title} aria-describedby="up-title-count" />
            <p className="hint field-count" id="up-title-count"><span>{errors.title ?? ''}</span><span>{title.length}/100</span></p>
            <label className="field-label" htmlFor="up-about">설명</label>
            <textarea id="up-about" className="field area" value={about} maxLength={5000} rows={4} onChange={(event) => setAbout(event.target.value)} />
            <label className="field-label" htmlFor="up-category">분류</label>
            <select id="up-category" className="field" value={category} onChange={(event) => setCategory(event.target.value)}>
              {CATEGORIES.map((name) => <option key={name}>{name}</option>)}
            </select>
          </section>
        </div>

        <div>
          <section className="panel" aria-labelledby="ai-title">
            <h2 id="ai-title">해설과 자막</h2>
            <div className="auto-box">
              <p><b>AI가 해설과 자막을 자동으로 만듭니다.</b></p>
              <p className="hint">해설은 대사가 없는 곳에 화면을 설명하고, 자막은 말과 소리를 글자로 보여 줍니다.</p>
            </div>
            <p className="hint after-box">올리기가 끝나면 AI가 만든 해설⁠·⁠자막을 검수할지, 바로 게시할지 고릅니다.</p>
          </section>
          <section className="panel" aria-labelledby="open-title">
            <h2 id="open-title">공개 범위</h2>
            <p>누구나 (공개) <span className="hint">일부 공개와 비공개는 아직 지원하지 않습니다.</span></p>
          </section>
          <div className="form-end">
            <button type="submit" className="button primary" aria-disabled={busy}><Icon name="upload" />{step === 'ready' ? '검수할지 고르기' : '올리기'}</button>
          </div>
        </div>
      </form>

      {asking && (
        <Modal title="AI가 만든 해설⁠·⁠자막을 검수할까요?" describedBy="ask-text" onClose={() => setAsking(false)}>
          {(close) => (
            <>
              <div id="ask-text" className="ask-text">
                <p>「{title.trim()}」의 해설과 자막을 다 만들었습니다.</p>
                <ul className="ask-list">
                  <li><b>검수하기:</b> 한 줄씩 보고 고치거나 승인합니다. 승인한 해설⁠·⁠자막만 공개됩니다.</li>
                  <li><b>바로 게시:</b> AI가 만든 해설⁠·⁠자막을 영상과 함께 바로 공개합니다.</li>
                </ul>
              </div>
              <div className="row">
                <button type="button" className="button" onClick={() => { close(); go(false) }}>바로 게시</button>
                <button ref={reviewRef} type="button" className="button primary" onClick={() => { close(); go(true) }}>검수하기</button>
              </div>
            </>
          )}
        </Modal>
      )}
    </div>
  )
}


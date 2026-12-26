import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { announce } from '../../a11y/announce'
import Modal from '../../a11y/Modal'
import { stopSpeaking } from '../../a11y/speech'
import { useApp, type VoiceCommand } from '../../app/AppContext'
import Icon from '../../shared/Icon'

const plain = (words: string) => words.replace(/[\s?.!,]/g, '').toLowerCase()

// 말하거나 입력하기. 마이크가 없어도 똑같이 쓸 수 있게 입력칸을 처음부터 보여 준다.
// 음성 인식(#78)은 아직 붙이지 않았다. 붙이면 알아들은 말을 그대로 run에 넣는다.
export default function MicDialog({ commands, onClose }: { commands: VoiceCommand[]; onClose: () => void }) {
  const navigate = useNavigate()
  const { openDialog } = useApp()
  const inputRef = useRef<HTMLInputElement>(null)
  const [empty, setEmpty] = useState(false)
  useEffect(() => {
    stopSpeaking()
    inputRef.current!.focus()
  }, [])

  const places: [test: RegExp, to: string][] = [
    [/^시작화면/, '/start'], [/^홈/, '/'], [/^라이브(열|보|화면|로|$)/, '/live'], [/^구독(열|보|화면|한|으로|$)/, '/subscriptions'], [/^(내페이지|보관함|시청기록)/, '/library'], [/^설정/, '/settings'],
  ]
  function run(words: string) {
    const said = plain(words)
    const known = commands.find(({ phrase }) => plain(phrase) === said)
    if (known) return known.run()
    if (/^(새)?알림/.test(said)) return openDialog('notices')
    if (/^(뒤로|이전화면)/.test(said)) return navigate(-1)
    const place = places.find(([test]) => test.test(said))
    if (place) return navigate(place[1])
    const query = words.trim().replace(/\s*(영상)?\s*(찾아|검색해|틀어)\s*(줘|주세요)[.!]?$/, '')
    navigate(`/search?${new URLSearchParams({ q: query })}`, { state: { read: true } })
  }
  const examples = [...commands.filter(({ quiet }) => !quiet).slice(0, 5).map(({ phrase }) => phrase), '김장 영상 찾아 줘', '설정 열어 줘']

  return (
    <Modal title="말하거나 입력하기" onClose={onClose}>
      {(close) => {
        // 창이 닫혀 초점이 돌아간 뒤에 움직인다. 잘못 들었는지 알 수 있게 들은 말을 먼저 알린다.
        const start = (words: string) => {
          close()
          setTimeout(() => { announce(`“${words}”`); run(words) }, 50)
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
            <p id="mic-hint" className="hint">음성 인식은 아직 연결하지 않았습니다. 할 말을 글로 넣으면 말했을 때와 똑같이 움직입니다.</p>
            <form className="write" onSubmit={submit}>
              <input ref={inputRef} aria-label="할 말" aria-describedby="mic-error mic-hint" aria-invalid={empty || undefined} placeholder="예) 김장 영상 찾아 줘" autoComplete="off" onChange={() => setEmpty(false)} />
              <button type="submit" className="button primary">실행</button>
            </form>
            <p id="mic-error" role="alert" className="form-error">{empty && '할 말을 입력해 주세요'}</p>
            <h3>이 화면에서 할 수 있는 말</h3>
            <div className="choices">{examples.map((phrase) => <button key={phrase} type="button" onClick={() => start(phrase)}>“{phrase}”</button>)}</div>
            <button type="button" className="button" onClick={close}>닫기</button>
          </div>
        )
      }}
    </Modal>
  )
}

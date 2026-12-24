import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import Modal from '../../a11y/Modal'
import { stopSpeaking } from '../../a11y/speech'
import type { VoiceCommand } from '../../app/AppContext'
import { LIVES } from '../../data/sample'
import Icon from '../../shared/Icon'

// 음성 인식(#78)은 아직 붙이지 않았다. 말하는 대신 예시를 누르면 알아들었을 때의 동작을 볼 수 있다.
export default function MicDialog({ commands, onClose }: { commands: VoiceCommand[]; onClose: () => void }) {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [heard, setHeard] = useState('')
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  useEffect(() => {
    stopSpeaking()
    return () => clearTimeout(timer.current)
  }, [])

  const everywhere: VoiceCommand[] = [
    { phrase: '김장 영상 찾아 줘', run: () => navigate('/search?q=김장', { state: { read: true } }) },
    ...(pathname === '/settings' ? [] : [{ phrase: '설정 열어 줘', run: () => navigate('/settings') }]),
    ...(pathname.startsWith('/live/') || LIVES.length === 0 ? [] : [{ phrase: '김장 라이브 틀어 줘', run: () => navigate('/live/l1') }]),
  ]

  return (
    <Modal title="듣고 있습니다" onClose={onClose}>
      {(close) => (
        <div className="mic-dialog">
          <div className="mic-mark"><Icon name="mic" /></div>
          <p className="heard" role="status">{heard && `“${heard}”`}</p>
          <p className="hint">음성 인식은 아직 연결하지 않았습니다. 말하는 대신 아래 예시를 눌러 보세요.</p>
          <div className="choices">
            {[...commands, ...everywhere].map(({ phrase, run }) => (
              <button
                key={phrase}
                type="button"
                onClick={() => {
                  // 잘못 들었는지 확인할 수 있게, 들은 말을 잠깐 보여 준 뒤에 움직인다
                  setHeard(phrase)
                  clearTimeout(timer.current)
                  timer.current = setTimeout(() => { close(); run() }, 1100)
                }}
              >
                “{phrase}”
              </button>
            ))}
          </div>
          <button type="button" className="button" onClick={close}>그만 듣기</button>
        </div>
      )}
    </Modal>
  )
}

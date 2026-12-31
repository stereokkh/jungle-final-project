import { useNavigate } from 'react-router'
import Modal from '../a11y/Modal'
import Switch from '../a11y/Switch'
import { assist, flipAssist } from './assist'
import { SwitchRow } from './ui'

// 접근성 빠른 설정(Figma S2-1). 방송 중에도 화면 위에 열어 바로 켜고 끈다. 바꾸면 바로 적용되고 이 기기에만 저장한다
export default function AssistDialog({ onClose }: { onClose: () => void }) {
  const value = assist.use()
  const navigate = useNavigate()
  return (
    <Modal title="접근성 빠른 설정" describedBy="assist-about" onClose={onClose}>
      {(close) => (
        <div className="st-dialog st-assist">
          <button type="button" className="button st-close" onClick={close}>닫기 <kbd className="st-kbd" aria-hidden="true">Esc</kbd></button>
          <div id="assist-about">
            <p>누구나 켤 수 있어요. 켜는 이유나 장애 종류는 묻지 않습니다.</p>
            <p className="st-hint">바꾸면 바로 적용되고, 이 설정은 이 기기에만 저장됩니다.</p>
          </div>
          <div className={value.visual ? 'st-big-switch on' : 'st-big-switch'}>
            <div>
              <b>시각 지원</b>
              <p className="st-accent">켜면 “소리 안내 창”이 열려요</p>
              <ul><li>방송 상태가 바뀌면 소리로 알림</li><li>채팅과 후원 듣기, 속도 조절</li><li>지금 상황 다시 듣기</li></ul>
            </div>
            <Switch label="시각 지원" checked={value.visual} onChange={() => flipAssist('visual')} />
          </div>
          <div className={value.hearing ? 'st-big-switch on' : 'st-big-switch'}>
            <div>
              <b>청각 지원</b>
              <p className="st-accent">켜면 “글자 알림 창”이 열려요</p>
              <ul><li>방송 상태와 새 알림을 큰 글자로 표시</li><li>마이크 소리를 막대와 글로 표시</li><li>내 방송 자막, 화면 테두리 깜빡임</li></ul>
            </div>
            <Switch label="청각 지원" checked={value.hearing} onChange={() => flipAssist('hearing')} />
          </div>
          <h3>하나씩 고르기</h3>
          <div className="st-switch-list">
            <SwitchRow title="상태를 소리로 알림" checked={value.sound} onChange={() => flipAssist('sound')} />
            <SwitchRow title="상태를 큰 글자로 알림" checked={value.bigText} onChange={() => flipAssist('bigText')} />
            <SwitchRow title="채팅 듣기" checked={value.readChat} onChange={() => flipAssist('readChat')} />
            <SwitchRow title="단축키" checked={value.keys} onChange={() => flipAssist('keys')} />
          </div>
          <p className="st-hint">시각 지원과 청각 지원을 함께 켜도 됩니다. 두 창이 위아래로 열려요.</p>
          <button type="button" className="button st-outline" onClick={() => { close(); navigate('/studio/live/settings') }}>전체 접근성 설정 열기</button>
        </div>
      )}
    </Modal>
  )
}

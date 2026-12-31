import Modal from '../../a11y/Modal'

// 우클릭 메뉴의 [재생 문제해결]. 시청자가 스스로 해 볼 수 있는 것만 적는다
const STEPS: [when: string, how: string][] = [
  ['자꾸 멈추거나 흐릴 때', '플레이어의 톱니바퀴를 누르고 [화질]에서 낮은 화질을 고릅니다. 인터넷이 느린 곳에서는 낮은 화질이 덜 멈춥니다.'],
  ['소리가 나지 않을 때', '플레이어의 음소거와 음량, 브라우저 탭의 음소거, 기기의 음량을 차례로 확인합니다.'],
  ['화면이 검거나 시작하지 않을 때', '아래의 [새로 고침]을 누릅니다. 로그인했으면 보던 곳부터 이어집니다.'],
  ['그래도 안 될 때', '브라우저를 최신으로 바꾸거나 다른 브라우저로 열어 봅니다. 영상을 우클릭해 [디버그 정보 복사]를 누르면 지금 상태를 글로 남길 수 있습니다.'],
]

export default function HelpDialog({ onClose }: { onClose: () => void }) {
  return (
    <Modal title="재생 문제해결" onClose={onClose}>
      {(close) => (
        <>
          <dl className="help-steps">{STEPS.map(([when, how]) => <div key={when}><dt>{when}</dt><dd>{how}</dd></div>)}</dl>
          <div className="row">
            <button type="button" className="button" onClick={() => window.location.reload()}>새로 고침</button>
            <button type="button" className="button primary" onClick={close}>닫기</button>
          </div>
        </>
      )}
    </Modal>
  )
}

import { announce } from '../../a11y/announce'
import Modal from '../../a11y/Modal'
import { useMember } from '../../app/useMember'
import { useViewer } from '../../data/ViewerProvider'
import Icon from '../../shared/Icon'

// 시각 지원: 구독 화면에서 맨 앞에 두고 먼저 듣는 채널. 채널 화면에서도 정할 수 있다.
export function useFirstChannels() {
  const { favorites, toggle } = useViewer()
  const isFirst = (name: string) => favorites.includes(name)
  function change(name: string) {
    toggle('favorites', name)
    announce(isFirst(name) ? `${name}, 먼저 듣는 채널에서 뺐습니다.` : `${name}, 이제 먼저 듣습니다.`)
  }
  return { isFirst, change }
}

export function FirstChannelButton({ name }: { name: string }) {
  const { isFirst, change } = useFirstChannels()
  const member = useMember()
  return <button type="button" className="wide-button" aria-pressed={isFirst(name)} onClick={() => member('먼저 들을 채널을 정하려면', () => change(name))}><Icon name="star" />먼저 듣는 채널로 정하기</button>
}

export function FirstChannelsDialog({ names, onClose }: { names: string[]; onClose: () => void }) {
  const { isFirst, change } = useFirstChannels()
  return (
    <Modal title="먼저 들을 채널 고르기" onClose={onClose}>
      {(close) => (
        <>
          <p className="hint">고른 채널이 구독 목록의 맨 앞에 옵니다.</p>
          <div className="choices" role="group" aria-label="구독한 채널">
            {names.map((name) => <button key={name} type="button" aria-pressed={isFirst(name)} onClick={() => change(name)}>{name}</button>)}
          </div>
          <button type="button" className="button primary" onClick={close}>다 골랐습니다</button>
        </>
      )}
    </Modal>
  )
}

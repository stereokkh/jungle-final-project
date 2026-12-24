import { announce } from '../../a11y/announce'
import { useMember } from '../../app/useMember'
import { withObjectParticle } from '../../data/format'
import { useViewer } from '../../data/ViewerProvider'

export default function SubscribeButton({ channel }: { channel: string }) {
  const { subscribed, toggle } = useViewer()
  const member = useMember()
  const on = subscribed.includes(channel)
  return (
    <button
      type="button"
      className={on ? 'button' : 'button dark'}
      onClick={() => member('구독하려면', () => {
        toggle('subscribed', channel)
        announce(on ? '구독을 취소했습니다.' : `${withObjectParticle(channel)} 구독했습니다.`)
      })}
    >
      {on ? '구독 중' : '구독'}
    </button>
  )
}

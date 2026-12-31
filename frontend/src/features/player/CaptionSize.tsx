import { useSupport } from '../../a11y/support'
import Icon from '../../shared/Icon'
import { CAPTION_SIZE, captionSizeBy } from './captionStyle'

// 자막 글자 크기를 고르는 막대. 끌기 어려우면 양쪽의 버튼으로 한 칸씩 바꾼다. 플레이어의 설정과 설정 화면이 함께 쓴다.
// 버튼은 막대와 같은 일을 하므로 키보드와 스크린 리더는 막대만 쓴다(화살표로 한 칸씩 바뀐다).
export default function CaptionSize() {
  const { support: { captionSize }, change } = useSupport()
  const button = (steps: 1 | -1) => (
    <button type="button" tabIndex={-1} aria-hidden="true" onClick={() => change({ captionSize: captionSizeBy(captionSize, steps) })}>
      <Icon name={steps > 0 ? 'plus' : 'minus'} />
    </button>
  )
  return (
    <div className="size-range">
      {button(-1)}
      <input type="range" {...CAPTION_SIZE} value={captionSize} aria-label="자막 크기" onChange={(event) => change({ captionSize: Number(event.target.value) })} />
      {button(1)}
      <output aria-hidden="true">{captionSize}</output>
    </div>
  )
}

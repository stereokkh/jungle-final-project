import type { RefObject } from 'react'
import Icon, { type IconName } from '../../shared/Icon'

// 라이브와 주제 화면의 머리: 둥근 그림과 큰 제목
export default function TopicHead({ icon, name, titleRef }: { icon: IconName; name: string; titleRef: RefObject<HTMLHeadingElement | null> }) {
  return <div className="topic-head"><Icon name={icon} /><h1 ref={titleRef} tabIndex={-1}>{name}</h1></div>
}

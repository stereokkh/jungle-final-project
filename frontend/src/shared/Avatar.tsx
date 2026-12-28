import { hueOf } from '../data/format'

// 채널 그림이 없을 때 이름의 첫 글자를 보여 준다. 옆에 이름이 있으므로 읽어 주지 않는다.
export default function Avatar({ name }: { name: string }) {
  return <span className="avatar" style={{ backgroundColor: `hsl(${hueOf(name)} 45% 36%)` }} aria-hidden="true">{name[0]}</span>
}

import { hueOf } from '../data/format'

// 채널 그림이 없거나 받지 못하면 이름의 첫 글자를 보여 준다. 옆에 이름이 있으므로 읽어 주지 않는다.
export default function Avatar({ name, picture }: { name: string; picture?: string | null }) {
  return (
    <span className="avatar" style={{ backgroundColor: `hsl(${hueOf(name)} 45% 36%)` }} aria-hidden="true">
      {name[0]}
      {picture && <img key={picture} src={picture} alt="" loading="lazy" referrerPolicy="no-referrer" onError={(event) => { event.currentTarget.hidden = true }} />}
    </span>
  )
}

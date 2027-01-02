import { hueOf } from '../data/format'

// 채널 그림이 없거나 받지 못하면 이름의 첫 글자를 보여 준다. 옆에 이름이 있으므로 읽어 주지 않는다.
// 첫 글자는 꾸밈이라 CSS로 그린다(components.css). 글자로 두면 버튼에 보이는 이름으로 쳐서, 읽는 이름과 다르다는 오류가 난다(#332).
export default function Avatar({ name, picture }: { name: string; picture?: string | null }) {
  return (
    <span className="avatar" data-letter={name[0]} style={{ backgroundColor: `hsl(${hueOf(name)} 45% 36%)` }} aria-hidden="true">
      {picture && <img key={picture} src={picture} alt="" loading="lazy" referrerPolicy="no-referrer" onError={(event) => { event.currentTarget.hidden = true }} />}
    </span>
  )
}

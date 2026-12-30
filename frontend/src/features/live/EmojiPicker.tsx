import { useRef, useState, type KeyboardEvent } from 'react'
import { useSupport } from '../../a11y/support'
import { EMOJI_GROUPS } from '../../data/emoji'
import Icon from '../../shared/Icon'

// 유튜브 라이브 채팅처럼 쓰기 줄 아래에 펼쳐지는 이모티콘 고르기.
// Tab은 목록에 한 번만 멈추고, 화살표로 옮긴 뒤 Enter로 넣는다. 그림마다 이름이 있어 듣고 고를 수 있다.
export default function EmojiPicker({ onPick, onClose }: { onPick: (icon: string, name: string) => void; onClose: () => void }) {
  const { support } = useSupport() // 시각 지원에서는 그림 옆에 이름을 글자로 함께 보여 준다
  const listRef = useRef<HTMLDivElement>(null)
  const [query, setQuery] = useState('')
  const [current, setCurrent] = useState('') // 화살표로 옮겨 온 그림
  const word = query.replace(/\s/g, '')
  const groups = EMOJI_GROUPS
    .map(({ name, emojis }) => ({ name, emojis: emojis.filter((emoji) => (emoji.name + name).replace(/\s/g, '').includes(word)) }))
    .filter(({ emojis }) => emojis.length > 0)
  const icons = groups.flatMap(({ emojis }) => emojis.map(({ icon }) => icon))
  const stop = icons.includes(current) ? current : icons[0]

  function move(event: KeyboardEvent<HTMLButtonElement>) {
    const from = event.currentTarget
    const all = [...listRef.current!.querySelectorAll<HTMLButtonElement>('.emoji')]
    const index = all.indexOf(from)
    // 위아래는 바로 다음 줄에서 가장 가까운 그림으로 옮긴다
    const line = (down: boolean) => {
      const beyond = all.filter((one) => (down ? one.offsetTop > from.offsetTop : one.offsetTop < from.offsetTop))
      const top = down ? beyond[0]?.offsetTop : beyond.at(-1)?.offsetTop
      const far = (one: HTMLElement) => Math.abs(one.offsetLeft - from.offsetLeft)
      return beyond.filter((one) => one.offsetTop === top).toSorted((a, b) => far(a) - far(b))[0]
    }
    const next = {
      ArrowRight: () => all[index + 1], ArrowLeft: () => all[index - 1], ArrowDown: () => line(true), ArrowUp: () => line(false),
      Home: () => all[0], End: () => all.at(-1),
    }[event.key]
    if (!next) return
    event.preventDefault()
    next()?.focus()
  }

  return (
    <div className="emoji-box" role="group" aria-label="이모티콘 고르기" onKeyDown={(event) => { if (event.key === 'Escape') { event.stopPropagation(); onClose() } }}>
      <div className="emoji-search">
        <Icon name="search" />
        <input type="search" value={query} aria-label="이모티콘 검색" placeholder="이모티콘 검색" autoComplete="off" onChange={(event) => setQuery(event.target.value)} />
      </div>
      <div className="emoji-list" ref={listRef}>
        {groups.map(({ name, emojis }) => (
          <section key={name} aria-label={name} data-group={name}>
            <h3>{name}</h3>
            <div>
              {emojis.map((emoji) => (
                <button key={emoji.icon} type="button" className="emoji" aria-label={emoji.name} title={emoji.name} tabIndex={emoji.icon === stop ? 0 : -1} onFocus={() => setCurrent(emoji.icon)} onKeyDown={move} onClick={() => onPick(emoji.icon, emoji.name)}>
                  {emoji.icon}{support.visual && <small aria-hidden="true">{emoji.name}</small>}
                </button>
              ))}
            </div>
          </section>
        ))}
        {groups.length === 0 && <p>찾는 이모티콘이 없습니다.</p>}
      </div>
      <p className="sr-only" role="status">{word && `이모티콘 ${icons.length}개를 찾았습니다.`}</p>
      {word === '' && (
        <div className="emoji-groups">
          {EMOJI_GROUPS.map(({ name, emojis }) => (
            <button key={name} type="button" className="emoji-group" aria-label={`${name} 묶음으로 가기`} title={name} onClick={() => {
              const section = listRef.current!.querySelector<HTMLElement>(`[data-group="${name}"]`)!
              listRef.current!.scrollTop = section.offsetTop - listRef.current!.offsetTop
              section.querySelector<HTMLButtonElement>('.emoji')!.focus({ preventScroll: true })
            }}>
              {emojis[0].icon}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

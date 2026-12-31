import { useRef, useState } from 'react'
import { announce } from '../a11y/announce'

const MAX = 5
const MAX_LENGTH = 20
// 추천 태그. 방송 기록 API가 생기면 지난 방송에서 많이 쓴 태그로 바꾼다
const SUGGESTED = ['저녁메뉴', '간단요리', '라이브쿠킹', '겨울요리', '레시피']

// 라이브 시작 설정의 해시태그(건호 님 Figma 댓글: 분류 대신 해시태그 칩, 최대 5개, ×로 삭제, 추천 태그).
// 입력칸에서 Enter나 쉼표로 넣고, 넣은 태그는 칩으로 보인다. 지우면 초점을 입력칸으로 돌려 길을 잃지 않게 한다.
// 모양은 Figma 「스트리머 페이지」 S2를 따른다: 글자 수는 입력칸 안 오른쪽, 넣은 태그는 [#태그 지우기], 추천은 [+ #태그]
export default function HashtagInput({ tags, onChange, id = 'live-tags' }: { tags: string[]; onChange: (tags: string[]) => void; id?: string }) {
  const inputRef = useRef<HTMLInputElement>(null)
  const suggestedRef = useRef<HTMLUListElement>(null)
  const [text, setText] = useState('')
  const [error, setError] = useState('')
  const full = tags.length >= MAX

  function add(raw: string) {
    const tag = raw.replace(/^#+/, '').replace(/\s+/g, '').slice(0, MAX_LENGTH)
    if (!tag) return
    if (full) return fail(`태그는 ${MAX}개까지 넣을 수 있습니다.`)
    if (tags.includes(tag)) return fail(`#${tag}는 이미 넣었습니다.`)
    onChange([...tags, tag])
    setText(''); setError('')
    announce(`#${tag}를 넣었습니다. ${tags.length + 1}/${MAX}개`)
  }
  // 누른 추천 태그는 목록에서 사라지므로, 초점을 그 자리에 온 추천 태그로 옮긴다. 더 넣을 수 없으면 입력칸으로 옮긴다
  function addSuggested(tag: string, index: number) {
    add(tag)
    setTimeout(() => {
      const rest = suggestedRef.current?.querySelectorAll<HTMLButtonElement>('button:enabled')
      ;(rest?.[index] ?? rest?.[rest.length - 1] ?? inputRef.current)?.focus()
    })
  }
  function fail(message: string) { setError(message); announce(message, { readOnly: true }) }
  function remove(tag: string) {
    onChange(tags.filter((item) => item !== tag))
    setError('')
    announce(`#${tag}를 뺐습니다.`)
    inputRef.current?.focus()
  }

  return (
    <div className="st-field">
      <label className="st-label" htmlFor={id}>해시태그 (최대 {MAX}개 · 검색과 추천에 쓰입니다)</label>
      <div className="st-tag-input">
        <input ref={inputRef} id={id} className="st-input" value={text} maxLength={MAX_LENGTH + 1} placeholder={full ? '' : '태그를 쓰고 엔터 키를 누르세요'}
          aria-invalid={!!error} aria-describedby={`${id}-hint`}
          onChange={(event) => {
            const value = event.target.value
            if (value.endsWith(',')) add(value.slice(0, -1))
            else setText(value)
          }}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.nativeEvent.isComposing) { event.preventDefault(); add(text) }
            if (event.key === 'Backspace' && text === '' && tags.length > 0) remove(tags[tags.length - 1])
          }} />
        <span className="st-tag-count" aria-hidden="true">{tags.length} / {MAX}</span>
      </div>
      <p className="sr-only" id={`${id}-hint`}>{error || `${tags.length}/${MAX}개`}</p>
      {error && <p className="st-hint st-error" aria-hidden="true">{error}</p>}
      {tags.length > 0 && (
        <ul className="st-tags" aria-label="넣은 해시태그">
          {tags.map((tag) => <li key={tag}><button type="button" className="st-tag" onClick={() => remove(tag)}>#{tag} 지우기</button></li>)}
        </ul>
      )}
      <ul ref={suggestedRef} className="st-tags" aria-label="추천 태그">
        {SUGGESTED.filter((tag) => !tags.includes(tag)).slice(0, 3).map((tag, index) => (
          <li key={tag}><button type="button" className="st-tag add" disabled={full} onClick={() => addSuggested(tag, index)}>+ #{tag}<span className="sr-only"> 넣기</span></button></li>
        ))}
      </ul>
    </div>
  )
}

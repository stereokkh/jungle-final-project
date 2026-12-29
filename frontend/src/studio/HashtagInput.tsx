import { useRef, useState } from 'react'
import { announce } from '../a11y/announce'
import Icon from '../shared/Icon'

const MAX = 5
const MAX_LENGTH = 20
// 추천 태그. 방송 기록 API가 생기면 지난 방송에서 많이 쓴 태그로 바꾼다
const SUGGESTED = ['요리', '집밥', '겨울요리', '레시피', '같이만들어요']

// 라이브 시작 설정의 해시태그(건호 님 Figma 댓글: 분류 대신 해시태그 칩, 최대 5개, ×로 삭제, 추천 태그).
// 입력칸에서 Enter나 쉼표로 넣고, 넣은 태그는 칩으로 보인다. 지우면 초점을 입력칸으로 돌려 길을 잃지 않게 한다.
export default function HashtagInput({ tags, onChange }: { tags: string[]; onChange: (tags: string[]) => void }) {
  const inputRef = useRef<HTMLInputElement>(null)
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
  function fail(message: string) { setError(message); announce(message) }
  function remove(tag: string) {
    onChange(tags.filter((item) => item !== tag))
    setError('')
    announce(`#${tag}를 뺐습니다.`)
    inputRef.current?.focus()
  }

  return (
    <div className="hashtags">
      <label className="field-label" htmlFor="live-tags">해시태그</label>
      {tags.length > 0 && (
        <ul className="tag-chips" aria-label="넣은 해시태그">
          {tags.map((tag) => (
            <li key={tag}>
              <span>#{tag}</span>
              <button type="button" className="icon-button" aria-label={`#${tag} 빼기`} onClick={() => remove(tag)}><Icon name="close" /></button>
            </li>
          ))}
        </ul>
      )}
      <input ref={inputRef} id="live-tags" className="field" value={text} maxLength={MAX_LENGTH + 1} placeholder={full ? '' : '태그를 쓰고 Enter'}
        aria-invalid={!!error} aria-describedby="live-tags-hint"
        onChange={(event) => {
          const value = event.target.value
          if (value.endsWith(',')) add(value.slice(0, -1))
          else setText(value)
        }}
        onKeyDown={(event) => {
          if (event.key === 'Enter' && !event.nativeEvent.isComposing) { event.preventDefault(); add(text) }
          if (event.key === 'Backspace' && text === '' && tags.length > 0) remove(tags[tags.length - 1])
        }} />
      <p className="hint field-count" id="live-tags-hint"><span>{error}</span><span>{tags.length}/{MAX}</span></p>
      <div className="suggested">
        <p className="hint" id="suggested-title">추천 태그</p>
        <ul className="studio-filter" aria-labelledby="suggested-title">
          {SUGGESTED.filter((tag) => !tags.includes(tag)).map((tag) => (
            <li key={tag}><button type="button" className="chip" disabled={full} onClick={() => add(tag)}>
              <Icon name="plus" />#{tag}<span className="sr-only"> 넣기</span></button></li>
          ))}
        </ul>
      </div>
    </div>
  )
}

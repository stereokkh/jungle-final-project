import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { useSupport } from '../a11y/support'
import { suggest } from '../data/suggest'
import { LONGEST_QUERY } from '../data/search'
import { useVideos } from '../data/videos'
import { useViewer } from '../data/ViewerProvider'
import Icon from '../shared/Icon'

// 이미 친 글은 그대로, 이어질 말은 굵게 보여 준다. 무엇이 더 붙는지 한눈에 고르기 쉽다(유튜브와 같다)
const completed = (words: string, typed: string) => (typed && words.toLowerCase().startsWith(typed.toLowerCase()) && words.length > typed.length
  ? <>{words.slice(0, typed.length)}<b>{words.slice(typed.length)}</b></> : words)

export default function SearchForm({ autoFocus = false }: { autoFocus?: boolean }) {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const { support } = useSupport()
  const { searches, addSearch, toggle } = useViewer()
  const { videos } = useVideos()
  const query = params.get('q') ?? ''
  const [empty, setEmpty] = useState(false)
  const [text, setText] = useState(query)
  const [open, setOpen] = useState(false)
  const [at, setAt] = useState(-1) // 화살표로 고른 줄
  const inputRef = useRef<HTMLInputElement>(null)
  const items = open && !support.visual ? suggest(text, searches, videos) : []
  const shown = items.length > 0

  // 뒤로 가기나 마이크로 주소의 검색어가 바뀌면 입력칸의 글도 맞춘다
  useEffect(() => {
    setText(query)
    setEmpty(false)
    setOpen(false)
  }, [query])
  useEffect(() => {
    if (autoFocus) inputRef.current!.focus()
  }, [autoFocus])

  function search(given: string) {
    const words = given.trim()
    setOpen(false)
    setAt(-1)
    if (words === '설정') return navigate('/settings') // 글로도 화면을 옮길 수 있다
    if (words) {
      setText(words)
      addSearch(words)
      return navigate(`/search?${new URLSearchParams({ q: words })}`)
    }
    // 빈칸으로는 찾지 않고 무엇을 해야 하는지 알린다
    setEmpty(true)
    inputRef.current!.focus()
  }
  function submit(event: FormEvent) {
    event.preventDefault()
    search(items[at]?.words ?? text)
  }
  function onKeyDown(event: KeyboardEvent) {
    if (event.nativeEvent.isComposing) return // 한글을 쓰는 중
    if (event.key === 'Escape' && shown) {
      event.preventDefault() // 쓴 글은 지우지 않고 목록만 닫는다
      setOpen(false)
      setAt(-1)
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      if (!shown) return setOpen(true)
      const count = items.length + 1 // 입력칸도 한 자리로 센다
      setAt(((at + 1 + (event.key === 'ArrowDown' ? 1 : -1) + count) % count) - 1)
    }
  }

  return (
    <form
      role="search"
      className={shown ? 'search suggesting' : 'search'}
      onSubmit={submit}
      onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) { setOpen(false); setAt(-1) } }}
    >
      {!support.visual && <span className="search-inside" aria-hidden="true"><Icon name="search" /></span>}
      <input
        ref={inputRef}
        id="search-input"
        type="search"
        aria-label="검색"
        aria-invalid={empty || undefined}
        aria-describedby="search-error"
        placeholder="검색"
        autoComplete="off"
        maxLength={LONGEST_QUERY}
        value={items[at]?.words ?? text}
        {...(!support.visual && {
          role: 'combobox',
          'aria-expanded': shown,
          'aria-controls': 'search-suggestions',
          'aria-autocomplete': 'list' as const,
          'aria-activedescendant': at >= 0 ? `suggestion-${at}` : undefined,
        })}
        onFocus={() => setOpen(true)}
        onClick={() => setOpen(true)}
        onKeyDown={onKeyDown}
        onChange={(event) => { setText(event.target.value); setEmpty(false); setOpen(true); setAt(-1) }}
      />
      {!support.visual && text && (
        <button type="button" className="search-clear" aria-label="검색어 지우기" onClick={() => { setText(''); setAt(-1); setOpen(true); inputRef.current!.focus() }}><Icon name="close" /></button>
      )}
      <button type="submit" className="icon-button" aria-label="찾기"><Icon name="search" /></button>
      <p id="search-error" role="alert" className="search-error">{empty && '검색어를 입력해 주세요'}</p>
      {!support.visual && (
        <ul id="search-suggestions" role="listbox" aria-label="추천 검색어" className="suggestions" hidden={!shown}>
          {items.map(({ words, past }, index) => (
            // 누르기 전에 입력칸의 초점이 빠지면 목록이 사라지므로 막는다
            <li key={words} id={`suggestion-${index}`} role="option" aria-selected={index === at} onMouseDown={(event) => event.preventDefault()} onClick={() => search(words)}>
              <Icon name={past ? 'history' : 'search'} /><span>{completed(words, text.trimStart())}</span>
              {/* 마우스로만 쓴다. 키보드로는 시청 기록 화면의 [검색 기록 지우기]를 쓴다 */}
              {past && <span className="suggestion-remove" aria-hidden="true" onClick={(event) => { event.stopPropagation(); toggle('searches', words) }}>삭제</span>}
            </li>
          ))}
        </ul>
      )}
    </form>
  )
}

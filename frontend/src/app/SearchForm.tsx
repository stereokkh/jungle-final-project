import { useEffect, useRef, type FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import Icon from '../shared/Icon'

// 웹은 머리글에, 휴대폰은 홈과 검색 결과의 본문에 있다.
export default function SearchForm() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const query = params.get('q') ?? ''

  // 뒤로 가기나 마이크로 주소의 검색어가 바뀌면 입력칸의 글도 맞춘다
  const inputRef = useRef<HTMLInputElement>(null)
  useEffect(() => {
    inputRef.current!.value = query
  }, [query])

  function submit(event: FormEvent) {
    event.preventDefault()
    const words = inputRef.current!.value.trim()
    if (words === '설정') navigate('/settings') // 글로도 화면을 옮길 수 있다
    else if (words) navigate(`/search?${new URLSearchParams({ q: words })}`)
  }

  return (
    <form role="search" className="search" onSubmit={submit}>
      <input ref={inputRef} id="search-input" type="search" aria-label="검색" placeholder="검색" autoComplete="off" />
      <button type="submit" className="icon-button" aria-label="찾기"><Icon name="search" /></button>
    </form>
  )
}

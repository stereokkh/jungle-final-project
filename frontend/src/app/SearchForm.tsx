import { useEffect, useRef, type FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import Icon from '../shared/Icon'

export default function SearchForm() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const query = params.get('q') ?? ''

  // 뒤로 가기로 주소의 검색어가 바뀌면 입력칸의 글도 맞춘다
  const inputRef = useRef<HTMLInputElement>(null)
  useEffect(() => {
    inputRef.current!.value = query
  }, [query])

  function submit(event: FormEvent) {
    event.preventDefault()
    const words = inputRef.current!.value.trim()
    if (words) navigate(`/search?${new URLSearchParams({ q: words })}`)
  }

  return (
    <form role="search" className="search" onSubmit={submit}>
      <input ref={inputRef} type="search" aria-label="영상 검색" placeholder="검색" />
      <button type="submit" className="button" aria-label="검색">
        <Icon name="search" />
      </button>
    </form>
  )
}

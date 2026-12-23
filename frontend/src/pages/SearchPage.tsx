import { useSearchParams } from 'react-router'
import EmptyPage from './EmptyPage'

export default function SearchPage() {
  const [params] = useSearchParams()
  const query = params.get('q')
  return <EmptyPage title={query ? `"${query}" 검색 결과` : '검색 결과'} text="찾은 영상이 들어갈 자리입니다." />
}

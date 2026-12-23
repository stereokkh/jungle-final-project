import { Route, Routes } from 'react-router'
import { SupportProvider } from './a11y/support'
import AppLayout from './app/AppLayout'
import EmptyPage from './pages/EmptyPage'
import HomePage from './pages/HomePage'
import SearchPage from './pages/SearchPage'

// 화면을 만들면 그 줄의 EmptyPage를 새 화면으로 바꾼다.
export default function App() {
  return (
    <SupportProvider>
      <Routes>
        <Route element={<AppLayout />}>
          <Route index element={<HomePage />} />
          <Route path="search" element={<SearchPage />} />
          <Route path="watch/:videoId" element={<EmptyPage title="시청" text="플레이어가 들어갈 자리입니다." />} />
          <Route path="live" element={<EmptyPage title="라이브" text="라이브 목록이 들어갈 자리입니다." />} />
          <Route path="subscriptions" element={<EmptyPage title="구독" text="구독한 채널이 들어갈 자리입니다." />} />
          <Route path="library" element={<EmptyPage title="보관함" text="시청 기록과 저장한 영상이 들어갈 자리입니다." />} />
          <Route path="settings" element={<EmptyPage title="설정" text="자세한 설정이 들어갈 자리입니다." />} />
          <Route path="*" element={<EmptyPage title="없는 화면" text="주소가 바뀌었거나 지워졌습니다." />} />
        </Route>
      </Routes>
    </SupportProvider>
  )
}

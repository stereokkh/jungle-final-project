import { Route, Routes } from 'react-router'
import { SupportProvider } from './a11y/support'
import AppLayout from './app/AppLayout'
import { ViewerProvider } from './data/ViewerProvider'
import AboutPage from './pages/AboutPage'
import BroadcastPage from './pages/BroadcastPage'
import ChannelPage from './pages/ChannelPage'
import HomePage from './pages/HomePage'
import LibraryPage, { LibraryListPage, PlaylistPage } from './pages/LibraryPage'
import LivePage from './pages/LivePage'
import LivesPage from './pages/LivesPage'
import LoginPage from './pages/LoginPage'
import NotificationSettingsPage from './pages/NotificationSettingsPage'
import NotFoundPage from './pages/NotFoundPage'
import SearchPage from './pages/SearchPage'
import SettingsPage from './pages/SettingsPage'
import SignupPage from './pages/SignupPage'
import StartPage from './pages/StartPage'
import SubscriptionsPage, { AllChannelsPage } from './pages/SubscriptionsPage'
import TopicPage from './pages/TopicPage'
import WatchPage from './pages/WatchPage'

export default function App() {
  return (
    <SupportProvider>
      <ViewerProvider>
        <Routes>
          <Route element={<AppLayout />}>
            <Route index element={<HomePage />} />
            <Route path="start" element={<StartPage />} />
            <Route path="search" element={<SearchPage />} />
            <Route path="watch/:videoId" element={<WatchPage />} />
            <Route path="live" element={<LivesPage />} />
            <Route path="topic/:name" element={<TopicPage />} />
            <Route path="live/:liveId" element={<LivePage />} />
            <Route path="subscriptions" element={<SubscriptionsPage />} />
            <Route path="subscriptions/channels" element={<AllChannelsPage />} />
            <Route path="channel/:name" element={<ChannelPage />} />
            <Route path="library" element={<LibraryPage />} />
            <Route path="library/:list" element={<LibraryListPage />} />
            <Route path="library/playlist/:id" element={<PlaylistPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="settings/:group" element={<SettingsPage />} />
            <Route path="settings/notifications" element={<NotificationSettingsPage />} />
            <Route path="studio/live" element={<BroadcastPage />} />
            <Route path="about/:page" element={<AboutPage />} />
            <Route path="login" element={<LoginPage />} />
            <Route path="signup" element={<SignupPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </ViewerProvider>
    </SupportProvider>
  )
}

import { Navigate, Route, Routes } from 'react-router'
import { SupportProvider } from './a11y/support'
import AppLayout from './app/AppLayout'
import { ViewerProvider } from './data/ViewerProvider'
import AboutPage from './pages/AboutPage'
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
import ShortcutSettingsPage from './pages/ShortcutSettingsPage'
import SignupPage from './pages/SignupPage'
import StartPage from './pages/StartPage'
import SubscriptionsPage, { AllChannelsPage } from './pages/SubscriptionsPage'
import TopicPage from './pages/TopicPage'
import WatchPage from './pages/WatchPage'
import { ChannelClipsPage, LivesPage as StudioLivesPage, MyClipsPage, PlaylistsPage, VideosPage } from './studio/ContentPages'
import DashboardPage from './studio/DashboardPage'
import DonePage from './studio/DonePage'
import LiveOnPage from './studio/LiveOnPage'
import LiveNoticesPage from './studio/LiveNoticesPage'
import LivePrepPage from './studio/LivePrepPage'
import LiveSettingsPage from './studio/LiveSettingsPage'
import LiveStatsPage from './studio/LiveStatsPage'
import MyVideosPage from './studio/MyVideosPage'
import { STUDIO_SAMPLE } from './studio/studioApi'
import RehearsalPage from './studio/RehearsalPage'
import RevenuePage from './studio/RevenuePage'
import ReviewPage from './studio/ReviewPage'
import StudioLayout from './studio/StudioLayout'
import UploadPage from './studio/UploadPage'
import VideoStatsPage from './studio/VideoStatsPage'
import StatsOverviewPage from './studio/StatsOverviewPage'
import { FollowersPage, ManagersPage, RestrictedPage, SubscribersPage } from './studio/ViewersPages'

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
            <Route path="embed/:videoId" element={<WatchPage embed />} />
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
            <Route path="settings/shortcuts" element={<ShortcutSettingsPage />} />
            <Route path="settings/notifications" element={<NotificationSettingsPage />} />
            <Route path="about/:page" element={<AboutPage />} />
            <Route path="login" element={<LoginPage />} />
            <Route path="signup" element={<SignupPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
          <Route path="studio" element={<StudioLayout />}>
            <Route index element={<DashboardPage />} />
            <Route path="upload" element={<UploadPage />} />
            <Route path="review/:id" element={<ReviewPage />} />
            <Route path="done/:id" element={<DonePage />} />
            <Route path="live" element={<LivePrepPage />} />
            <Route path="live/on" element={<LiveOnPage />} />
            <Route path="live/settings" element={<LiveSettingsPage />} />
            <Route path="live/notices" element={<LiveNoticesPage />} />
            <Route path="live/rehearsal" element={<RehearsalPage />} />
            <Route path="stats" element={<StatsOverviewPage />} />
            <Route path="stats/live" element={<LiveStatsPage />} />
            <Route path="stats/videos" element={<VideoStatsPage />} />
            <Route path="viewers/followers" element={<FollowersPage />} />
            <Route path="viewers/subscribers" element={<SubscribersPage />} />
            <Route path="viewers/restricted" element={<RestrictedPage />} />
            <Route path="viewers/managers" element={<ManagersPage />} />
            <Route path="content/lives" element={<StudioLivesPage />} />
            <Route path="content/videos" element={STUDIO_SAMPLE ? <VideosPage /> : <MyVideosPage />} />
            <Route path="content/my-clips" element={<MyClipsPage />} />
            <Route path="content/channel-clips" element={<ChannelClipsPage />} />
            <Route path="content/playlists" element={<PlaylistsPage />} />
            <Route path="revenue" element={<RevenuePage />} />
            {/* 예전 「후원 내역」 주소는 수익 창출(Figma S10)로 보낸다 */}
            <Route path="donations" element={<Navigate to="/studio/revenue" replace />} />
          </Route>
        </Routes>
      </ViewerProvider>
    </SupportProvider>
  )
}

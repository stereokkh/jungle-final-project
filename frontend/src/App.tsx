import { useEffect, useRef, useState } from 'react';
import { useAppState } from './AppState';
import CaptionSettingsPanel from './components/CaptionSettingsPanel';
import FocusOrderGuard from './components/FocusOrderGuard';
import NotificationMenu from './components/NotificationMenu';
import QuickSettings from './components/QuickSettings';
import UploadDialog from './components/UploadDialog';
import VoiceSearchDialog from './components/VoiceSearchDialog';
import ChannelPage from './pages/ChannelPage';
import HomePage from './pages/HomePage';
import LivePage from './pages/LivePage';
import SearchPage from './pages/SearchPage';
import StudioDashboardPage from './pages/StudioDashboardPage';
import StudioLivePage from './pages/StudioLivePage';
import HintInput from './components/HintInput';
import { HistoryPage, SavedPage, SubscriptionsPage } from './pages/LibraryPages';
import SettingsPage from './pages/SettingsPage';
import { StudioContentPage, StudioIncomePage, StudioSettingsPage, StudioStatsPage } from './pages/StudioPages';
import StudioReviewPage from './pages/StudioReviewPage';
import WatchPage from './pages/WatchPage';
import { findVideo, STUDIO, VIDEOS } from './data/catalog';
import type { AutoAi, NavTarget, Page, Video } from './types';

// 지원 상태 3개: 실제 서비스에서는 접근성 빠른 설정 패널로 바꾸지만, 시연을 위해 상단 바에 둔다

// name은 화면 글자보다 짧게 읽힐 이름(없으면 화면 글자 그대로).
type SideLabel = { sep?: undefined; t: string; name?: string; icon: string; sub?: boolean };
type SideItem = { sep: true } | (SideLabel & { page: NavTarget });
// 왼쪽 메뉴
const SIDE: SideItem[] = [
  { page: 'home', t: '홈', icon: '⌂' },
  { page: 'subs', t: '구독', icon: '▤' },
  { page: 'live', t: '라이브', icon: '◉' },
  { page: 'saved', t: '보관함', icon: '▣' },
  { page: 'history', t: '시청 기록', name: '기록', icon: '↺' },
  { sep: true },
  { page: 'studio-dash', t: '크리에이터 스튜디오', name: '스튜디오', icon: '✎' },
  { page: 'access', t: '접근성 설정', name: '접근성', icon: '♿' },
  { page: 'settings', t: '설정', icon: '⚙' },
];

const STUDIO_PAGES: NavTarget[] = ['studio-dash', 'studio-content', 'studio-review', 'studio-live', 'studio-income', 'studio-stats', 'studio-settings'];
// 화면이 바뀔 때 낭독기가 먼저 읽어 줄 화면 이름
const PAGE_NAMES: Record<Page, string> = {
  home: '홈',
  subs: '구독',
  saved: '보관함',
  history: '기록',
  settings: '설정',
  search: '검색',
  channel: '채널',
  watch: '영상',
  live: '라이브',
  'studio-dash': '대시보드',
  'studio-review': '검수',
  'studio-live': '방송',
  'studio-content': '콘텐츠',
  'studio-income': '후원',
  'studio-stats': '분석',
  'studio-settings': '스튜디오 설정',
};

export default function App() {
  const { visual, hearing, setSupport, announce, setUploadedAuto } = useAppState();
  const [page, setPage] = useState<Page>('home');
  const [video, setVideo] = useState<Video>(VIDEOS[0]); // 시청 화면에서 보고 있는 영상
  const pageStartRef = useRef<HTMLDivElement>(null);
  const firstRender = useRef(true);
  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false; // 처음 열었을 때는 브라우저가 원래 맨 위에서 시작하므로 건드리지 않음
      return;
    }
    pageStartRef.current?.focus({ preventScroll: true });
  }, [page, video]);
  const [panel, setPanel] = useState<'quick' | 'caption' | 'upload' | 'voice' | null>(null); // null | 'quick' | 'caption' | 'upload' | 'voice'
  const [navOpen, setNavOpen] = useState(true);
  const [query, setQuery] = useState('');
  const [search, setSearch] = useState({ q: '바다 소리', voice: false });
  const [published, setPublished] = useState(false);
  const [made, setMade] = useState<AutoAi>({ captions: true, description: true }); // 올릴 때 고른 자동 생성
  const [reviewCount, setReviewCount] = useState(STUDIO.reviewWaiting.need);
  const mainRef = useRef<HTMLElement>(null);

  const inStudio = STUDIO_PAGES.includes(page);
  const wide = page === 'watch' || page === 'live'; // 영상 화면은 메뉴를 접고 시작

  // 화면 바꾸기. fromHistory=true는 브라우저 뒤로/앞으로 버튼에서 온 경우라 기록을 다시 쌓지 않는다.
  const go = (next: NavTarget, fromHistory = false, nextVideo = video) => {
    if (next === 'access') return setPanel('quick');
    if (STUDIO_PAGES.includes(next) !== inStudio) setQuery(''); // 시청↔스튜디오를 오가면 검색칸을 비운다
    if (!fromHistory && (next !== page || nextVideo !== video)) {
      // from: 영상에서 바로 다른 영상으로 갔을 때만 남긴다. 플레이어의 "이전 영상"이 이 값을 본다
      window.history.pushState({ page: next, video: nextVideo.video_id, from: page === 'watch' && next === 'watch' ? video.video_id : undefined }, '');
    }
    setPage(next);
    setVideo(nextVideo);
    if (next === 'watch' || next === 'live') setNavOpen(false);
    window.scrollTo(0, 0);
  };
  // 브라우저 뒤로 가기: 화면마다 기록을 하나씩 쌓고(pushState), 뒤로 가면 그 기록의 화면으로 돌아간다.
  // 주소는 바꾸지 않는다(라우터 없이 화면 상태 하나로 바꾸는 구조라서).
  useEffect(() => {
    window.history.replaceState({ page: 'home' }, ''); // 첫 화면 기록은 한 번만
  }, []);
  useEffect(() => {
    // 매 렌더마다 다시 붙인다: go가 지금 화면(inStudio)을 보고 동작하므로 최신 go를 써야 함
    const onPop = (e: PopStateEvent) => {
      const state: { page?: Page; video?: string } | null = e.state;
      setPanel(null);
      go(state?.page || 'home', true, findVideo(state?.video));
    };
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  });
  const openVideo = (v: Video) => (v.live ? go('live') : go('watch', false, v));
  const runSearch = (q: string, voice = false) => {
    if (!q.trim()) return;
    setSearch({ q: q.trim(), voice });
    setQuery(q.trim());
    setPanel(null);
    go('search');
    announce(`“${q.trim()}” 결과`);
  };

  return (
    <>
      <FocusOrderGuard />
      {/* 1-1. 첫 Tab에서 나타나는 바로가기 두 개 */}
      <div className="skip-links">
        <button type="button" aria-label="접근성 이동" onClick={() => setPanel('quick')}>
          접근성 설정 바로가기
        </button>
        <button type="button" aria-label="본문 이동" onClick={() => mainRef.current?.focus()}>
          본문으로 건너뛰기
        </button>
      </div>

      <header className="topbar site-header app-header">
        {/* 화면이 바뀌면 초점을 여기로 옮긴다. 그래서 다음 Tab은 바로가기가 아니라 바로 메뉴(≡)부터 시작한다.
            Tab으로는 멈추지 않는 칸(tabIndex -1). */}
        <div ref={pageStartRef} tabIndex={-1} className="sr-only page-start">
          {PAGE_NAMES[page]}
        </div>
        <button type="button" className="menu-button" aria-label="메뉴" onClick={() => setNavOpen((v) => !v)}>
          ≡
        </button>
        <button className="brand-button" type="button" onClick={() => go('home')} aria-label="홈">
          <img className="brand-mark" src="/audivia-icon-512.png" alt="" />
          <span className="logo">
            Audivia{inStudio && <span className="logo-sub"> 스튜디오</span>}
          </span>
        </button>

        <form
          className="search-box"
          onSubmit={(e) => {
            e.preventDefault();
            runSearch(query);
          }}
        >
          <HintInput hint="검색" value={query} onChange={setQuery} />
          <button type="button" className="mic-button" aria-label="마이크" onClick={() => setPanel('voice')}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <rect x="9" y="3" width="6" height="11" rx="3" />
              <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
            </svg>
          </button>
        </form>

        <div className="header-actions">
          {/* 시각·청각은 함께 켤 수 있어서 확인란으로 둔다. "기본"은 둘 다 끈 상태다(누르면 둘 다 꺼진다).
              바꿀 때 알림 문장은 따로 보내지 않는다: 확인란이 이름과 "선택됨"을 스스로 읽어서 두 번 들린다 */}
          <div className="row mode-switch">
            {[
              { t: '기본', on: !visual && !hearing, press: () => setSupport({ visual: false, hearing: false }) },
              { t: '시각 지원', on: visual, press: () => setSupport({ visual: !visual }) },
              { t: '청각 지원', on: hearing, press: () => setSupport({ hearing: !hearing }) },
            ].map((b) => (
              <button key={b.t} type="button" role="checkbox" className={`pill ${b.on ? 'on' : ''}`} data-label={b.t} aria-checked={b.on} onClick={b.press}>
                {b.on && <span aria-hidden="true">✓ </span>}
                {b.t}
              </button>
            ))}
          </div>
          <button className="btn outline access-action" type="button" onClick={() => setPanel('quick')} aria-haspopup="dialog">
            접근성
          </button>
          <button className={`btn ${inStudio ? 'primary' : 'ghost'} make-button`} type="button" onClick={() => setPanel('upload')} aria-haspopup="dialog">
            <span aria-hidden="true">+ </span>만들기
          </button>
          <NotificationMenu onOpenItem={(n) => go(n.live ? 'live' : 'watch', false, findVideo(n.video_id))} />
          <button type="button" className="me-avatar" aria-label="내 채널" onClick={() => go('channel')}>
            {inStudio ? '집' : '나'}
          </button>
        </div>
      </header>

      <div className={`app-body ${navOpen && !inStudio ? 'with-side' : ''} ${wide ? 'wide' : ''}`}>
        {navOpen && !inStudio && (
          <nav className="side-nav" aria-label="메뉴">
            {SIDE.map((s, k) =>
              s.sep ? (
                <hr key={k} />
              ) : (
                <button
                  key={s.t}
                  type="button"
                  className={`${page === s.page ? 'on' : ''} ${s.sub ? 'sub' : ''}`}
                  aria-label={s.name}
                  aria-current={page === s.page ? 'page' : undefined}
                  onClick={() => go(s.page)}
                >
                  <span aria-hidden="true">{s.icon}</span>
                  {s.t}
                </button>
              ),
            )}
          </nav>
        )}

        <main className="site-main" ref={mainRef} tabIndex={-1}>
          {page === 'home' && <HomePage onOpenVideo={openVideo} />}
          {page === 'subs' && <SubscriptionsPage onOpenVideo={openVideo} />}
          {page === 'saved' && <SavedPage onOpenVideo={openVideo} />}
          {page === 'history' && <HistoryPage onOpenVideo={openVideo} />}
          {page === 'settings' && <SettingsPage onOpenAccess={() => setPanel('quick')} onOpenCaption={() => setPanel('caption')} />}
          {page === 'search' && <SearchPage key={search.q} query={search.q} byVoice={search.voice} onOpenVideo={openVideo} />}
          {page === 'channel' && <ChannelPage onOpenVideo={openVideo} />}
          {page === 'watch' && <WatchPage key={video.video_id} video={video} onOpenVideo={openVideo} onOpenSettings={() => setPanel('caption')} />}
          {page === 'live' && <LivePage onOpenSettings={() => setPanel('caption')} />}
          {page === 'studio-dash' && (
            <StudioDashboardPage
              onNav={(to) => (to === 'watch' ? openVideo(VIDEOS[0]) : go(to))} // 방금 올린 영상(가짜)은 첫 영상이다
              onUpload={() => setPanel('upload')}
              published={published}
              reviewCount={reviewCount}
            />
          )}
          {page === 'studio-review' && (
            <StudioReviewPage
              made={made}
              onNav={(to) => go(to)}
              onPublished={() => {
                setReviewCount(0);
                setUploadedAuto(made);
                setPublished(true);
                go('studio-dash');
              }}
            />
          )}
          {page === 'studio-content' && (
            <StudioContentPage onNav={(to) => go(to)} reviewCount={reviewCount} onUpload={() => setPanel('upload')} onOpenVideo={openVideo} />
          )}
          {page === 'studio-income' && <StudioIncomePage onNav={(to) => go(to)} reviewCount={reviewCount} />}
          {page === 'studio-stats' && <StudioStatsPage onNav={(to) => go(to)} reviewCount={reviewCount} />}
          {page === 'studio-settings' && <StudioSettingsPage onNav={(to) => go(to)} reviewCount={reviewCount} />}
          {page === 'studio-live' && <StudioLivePage onNav={(to) => go(to)} reviewCount={reviewCount} />}
        </main>
      </div>

      {panel === 'quick' && <QuickSettings onClose={() => setPanel(null)} onOpenCaptionSettings={() => setPanel('caption')} />}
      {panel === 'caption' && <CaptionSettingsPanel onClose={() => setPanel(null)} />}
      {panel === 'voice' && <VoiceSearchDialog onClose={() => setPanel(null)} onResult={(q) => runSearch(q, true)} />}
      {panel === 'upload' && (
        <UploadDialog
          onClose={() => setPanel(null)}
          onGoReview={(auto) => {
            setMade(auto);
            setPanel(null);
            go('studio-review');
          }}
          onPublish={(auto) => {
            setUploadedAuto(auto);
            setPanel(null);
            setPublished(true);
            go('studio-dash');
          }}
        />
      )}
    </>
  );
}

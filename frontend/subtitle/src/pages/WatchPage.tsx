import { useEffect, useRef, useState } from 'react';
import { useAppState } from '../AppState';
import { activeCues } from '../components/CaptionLayer';
import CaptionLayer from '../components/CaptionLayer';
import CaptionSettingsSide from '../components/CaptionSettingsSide';
import DescriptionCard from '../components/DescriptionCard';
import ControlBar from '../components/ControlBar';
import Transcript from '../components/Transcript';
import TranscriptLayoutMenu from '../components/TranscriptLayoutMenu';
import { describeLines, sampleTrack, VIDEO_LENGTH_MS } from '../data/sampleTrack';
import { durationText, viewText } from '../format';
import type { LayoutCommand, TranscriptSide, VideoChannel, VideoMetadata } from '../types';

const HIDE_AFTER_MS = 3000; // 121쪽: 3초 동안 움직이지 않으면 숨김 (3초는 확정 필요)
// 필드 이름은 catalog.ts의 영상과 같다(I1). scene은 썸네일이 오기 전까지 쓰는 그림 이름
type RelatedVideo = Pick<VideoMetadata, 'title' | 'view_count' | 'duration_ms'> & { channel: Pick<VideoChannel, 'name'>; scene: string; label: string };
const RELATED_VIDEOS: RelatedVideo[] = [
  { title: '제주 동쪽 해안 하루 걷기', channel: { name: '느린여행' }, view_count: 30000, duration_ms: 500000, scene: 'coast', label: '제주 해안 산책' },
  { title: '20분 전신 스트레칭', channel: { name: '몸튼튼' }, view_count: 30000, duration_ms: 1204000, scene: 'stretch', label: '아침 스트레칭' },
  { title: '겨울 캠핑 장비 고르기', channel: { name: '바깥생활' }, view_count: 30000, duration_ms: 862000, scene: 'camp', label: '겨울 캠핑' },
  { title: '고양이와 함께하는 아침 루틴', channel: { name: '냥이네' }, view_count: 30000, duration_ms: 500000, scene: 'cat', label: '고양이와 아침' },
  { title: '초등 과학 실험: 화산 만들기', channel: { name: '실험실' }, view_count: 30000, duration_ms: 500000, scene: 'science', label: '화산 실험' },
];

interface Comment {
  name: string;
  age: string;
  text: string;
  likes?: number;
  creator?: boolean;
}
const COMMENTS: Comment[] = [
  { name: '밝은하루', age: '2일 전', text: '음성 해설이 재료 위치까지 알려 줘서 따라 하기 편했어요.', likes: 24 },
  { name: '집밥연구소', age: '2일 전', text: '감사합니다! 다음 영상도 해설을 검수해서 올릴게요.', creator: true },
  { name: '소리있는밤', age: '1일 전', text: '소리 자막에 기름 튀는 소리까지 있어서 불 조절 타이밍을 알았어요.', likes: 24 },
];

/** 3. 시청 화면 (74·75쪽). 영상은 가짜 시계로 흉내 낸다. */
export default function WatchPage({ onOpenSettings }: { onOpenSettings: () => void }) {
  const { hearing, mode, announce } = useAppState();
  const [nowMs, setNowMs] = useState(280000); // 04:40
  const [playing, setPlaying] = useState(false); // 자동 재생 금지(99쪽)
  const [ccOn, setCcOn] = useState(hearing);
  const [adOn, setAdOn] = useState(mode === 'visual');
  const [transcriptOn, setTranscriptOn] = useState(hearing);
  const [barVisible, setBarVisible] = useState(true);
  const [layoutOpen, setLayoutOpen] = useState(false); // ▭ 대본 창 위치·크기 메뉴
  const [layoutCmd, setLayoutCmd] = useState<(LayoutCommand & { n: number }) | null>(null);
  const [side, setSide] = useState<TranscriptSide>('right'); // 대본 창이 영상 왼쪽/오른쪽 어디 있는지
  const [liked, setLiked] = useState(false);
  const [subscribed, setSubscribed] = useState(false);
  const [saved, setSaved] = useState(false);
  const [shareNotice, setShareNotice] = useState('');
  // 오른쪽 자막 설정 칸 열림/닫힘. 처음에는 열려 있고, 직접 여닫은 뒤부터 그 상태를 이 기기에 저장한다
  const [settingsOpen, setSettingsOpen] = useState(() => localStorage.getItem('audivia.captionSideOpen') !== 'false');
  const toggleSettings = () => {
    localStorage.setItem('audivia.captionSideOpen', String(!settingsOpen));
    setSettingsOpen(!settingsOpen);
  };
  const hideTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const playerRef = useRef<HTMLDivElement>(null);

  // 청각 지원을 켜면 자막 항상 켜기 + 대본 열기
  useEffect(() => {
    setCcOn(hearing);
    setTranscriptOn(hearing);
  }, [hearing]);
  // 시각 지원을 켜면 음성 해설(AD)을 처음부터 켠다
  useEffect(() => setAdOn(mode === 'visual'), [mode]);

  useEffect(() => {
    if (!playing) return;
    const id = setInterval(() => setNowMs((t) => Math.min(t + 250, VIDEO_LENGTH_MS)), 250);
    return () => clearInterval(id);
  }, [playing]);

  // 컨트롤 바 숨김 규칙: 일시정지 중·키보드 초점이 바 안에 있으면 숨기지 않는다
  const poke = () => {
    setBarVisible(true);
    clearTimeout(hideTimer.current);
    hideTimer.current = setTimeout(() => {
      if (playerRef.current?.querySelector('.control-bar')?.contains(document.activeElement)) return;
      setBarVisible(false);
    }, HIDE_AFTER_MS);
  };
  const keepBar = !playing || mode === 'visual' || layoutOpen; // 시각 지원이 켜져 있으면 숨기지 않음(121쪽)

  // 단축키 제안(121쪽): Space·K 재생, ←/→ 10초, C 자막
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target instanceof Element ? e.target : null;
      if (document.querySelector('[role=dialog]') || target?.closest('input,select,textarea')) return;
      if (e.key === ' ' && target?.closest('button')) return; // 버튼 위 Space는 그 버튼 누르기로만 쓴다
      if (e.key === ' ' || e.key === 'k') {
        e.preventDefault();
        setPlaying((p) => !p);
      } else if (e.key === 'ArrowLeft') {
        setNowMs((t) => Math.max(0, t - 10000));
        announce('10초 뒤로');
      } else if (e.key === 'ArrowRight') {
        setNowMs((t) => Math.min(VIDEO_LENGTH_MS, t + 10000));
        announce('10초 앞으로');
      } else if (e.key === 'c') {
        setCcOn((v) => !v);
      } else if (e.key === 'd') {
        setAdOn((v) => !v);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [announce]);

  // [AI 연결] 아래 sampleTrack·describeLines는 가짜 값. 영상 id로 서버에서 받아 오게 바꿀 자리.
  const important = hearing ? activeCues(sampleTrack.cues, nowMs).find((c) => c.important) : null;

  const shareVideo = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setShareNotice('영상 주소를 복사했습니다.');
      announce('영상 주소를 복사했습니다.');
    } catch {
      setShareNotice('주소창에서 현재 영상 주소를 복사할 수 있습니다.');
      announce('주소 복사 기능을 사용할 수 없습니다. 주소창에서 복사해 주세요.');
    }
  };

  return (
    <div className="watch-shell">
      <div className="watch-layout">
        <main className="watch-main">
          <div className="player-stage">
            <div
              ref={playerRef}
              className={`player ${important ? 'flash' : ''} ${transcriptOn ? `with-transcript transcript-${side}` : ''}`}
              onMouseMove={poke}
              onMouseLeave={() => setBarVisible(false)}
              onFocus={() => setBarVisible(true)}
              aria-label="플레이어"
            >
              <span className="video-placeholder" aria-hidden="true" />

              <div className="top-left-stack">
                {important && (
                  <div className="sound-alert" role="status">
                    <span className="sound-alert-dot" aria-hidden="true" />
                    <div>
                      <strong>중요한 소리</strong>
                      <p>{important.text} · 자막에 표시됩니다</p>
                    </div>
                  </div>
                )}
                {adOn && (
                  <DescriptionCard
                    line={describeLines.find((d) => d.startMs <= nowMs && nowMs < d.endMs)}
                    onOff={() => {
                      setAdOn(false);
                      announce('음성 해설을 껐습니다.');
                    }}
                  />
                )}
              </div>

              {ccOn && <CaptionLayer cues={sampleTrack.cues} nowMs={nowMs} showSpeaker={hearing} showSound={hearing} />}

              {layoutOpen && transcriptOn && (
                <TranscriptLayoutMenu
                  onClose={() => setLayoutOpen(false)}
                  onPick={(cmd, label) => {
                    setLayoutCmd({ ...cmd, n: Date.now() });
                    const msg = {
                      place: `대본 창을 ${label}로 옮겼습니다.`,
                      size: `대본 창 크기를 ${label} 바꿨습니다.`,
                      reset: '대본 창을 처음 위치로 되돌렸습니다.',
                    };
                    announce(msg[cmd.type]);
                  }}
                />
              )}

              <div className={`bar-wrap ${barVisible || keepBar ? '' : 'hidden'}`}>
                <ControlBar
                  playing={playing}
                  onTogglePlay={() => setPlaying((p) => !p)}
                  nowMs={nowMs}
                  lengthMs={VIDEO_LENGTH_MS}
                  onSeek={setNowMs}
                  ccOn={ccOn}
                  // 켜짐·꺼짐은 버튼이 스스로 읽으므로 안내 문장을 보내지 않는다
                  onToggleCC={() => setCcOn((v) => !v)}
                  adOn={adOn}
                  onToggleAD={() => setAdOn((v) => !v)}
                  transcriptOn={transcriptOn}
                  onToggleTranscript={() => {
                    setTranscriptOn((v) => !v);
                    setLayoutOpen(false);
                  }}
                  layoutOpen={layoutOpen}
                  onToggleLayout={() => setLayoutOpen((v) => !v)}
                  settingsOpen={settingsOpen}
                  // 한 줄로 쌓이는 좁은 화면에는 오른쪽 칸이 없으므로 창으로 연다
                  onOpenSettings={() => (window.matchMedia('(max-width: 900px)').matches ? onOpenSettings() : toggleSettings())}
                />
              </div>
            </div>
            {transcriptOn && (
              <Transcript
                cues={sampleTrack.cues}
                describeLines={describeLines}
                nowMs={nowMs}
                playing={playing}
                onSeek={setNowMs}
                command={layoutCmd}
                onSide={setSide}
                onAnnounce={announce}
              />
            )}
          </div>

          <section className="video-details" aria-labelledby="video-title">
            <div className="video-heading">
              <h1 id="video-title" className="video-title">요리 초보도 30분이면 끝나는 저녁 3가지</h1>
              <p className="video-statline">조회수 12만회 <span aria-hidden="true">·</span> 3일 전</p>
            </div>

            <div className="video-toolbar">
              <div className="channel-profile">
                <span className="channel-avatar" aria-hidden="true">집</span>
                <div className="channel-copy">
                  <strong>집밥연구소</strong>
                  <span>구독자 2.4만명</span>
                </div>
                <button className={`subscribe-button ${subscribed ? 'subscribed' : ''}`} type="button" aria-label="구독" aria-pressed={subscribed} onClick={() => setSubscribed((value) => !value)}>
                  {subscribed ? '구독 중' : '구독'}
                </button>
              </div>
              <div className="video-actions" aria-label="영상 작업">
                <button className={`video-action ${liked ? 'selected' : ''}`} type="button" aria-pressed={liked} onClick={() => setLiked((value) => !value)}>
                  <span aria-hidden="true">♡</span> 좋아요 {liked ? '1.2천 + 1' : '1.2천'}
                </button>
                <button className="video-action" type="button" onClick={shareVideo}>
                  <span aria-hidden="true">↗</span> 공유
                </button>
                <button className={`video-action ${saved ? 'selected' : ''}`} type="button" aria-label="보관함" aria-pressed={saved} onClick={() => setSaved((value) => !value)}>
                  <span aria-hidden="true">＋</span> {saved ? '보관함에 저장됨' : '보관함에 저장'}
                </button>
              </div>
            </div>
            {shareNotice && <p className="share-notice" role="status">{shareNotice}</p>}

            <section className="video-description" aria-label="영상 설명">
              <p className="description-meta">조회수 12만회 <span aria-hidden="true">·</span> 3일 전</p>
              <p>재료 손질부터 마무리까지 한 번에 따라 하는 저녁 세 가지입니다. 각 단계는 챕터로 나눠 두었습니다.</p>
              <button type="button" className="description-more">더보기</button>
            </section>

          </section>
        </main>

        <div className={`watch-side ${settingsOpen ? 'settings-open' : ''}`}>
          <CaptionSettingsSide open={settingsOpen} onToggle={toggleSettings} />
          <aside className="next-up" aria-labelledby="next-up-title">
            <h2 id="next-up-title">다음 영상</h2>
            <div className="next-video-list">
              {RELATED_VIDEOS.map((video) => (
                <button
                  type="button"
                  className="next-video"
                  key={video.title}
                  aria-label={video.title}
                  onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })} // [백엔드 연결] 고른 영상 id로 시청 화면을 다시 열 자리
                >
                  <div className={`recommendation-thumb ${video.scene}`} aria-hidden="true">
                    <span className="recommendation-label">{video.label}</span>
                    <span className="duration-label">{durationText(video.duration_ms)}</span>
                  </div>
                  <div className="recommendation-copy" aria-hidden="true">
                    <h3>{video.title}</h3>
                    <p>{video.channel.name}</p>
                    <span>{viewText(video.view_count)}</span>
                  </div>
                </button>
              ))}
            </div>
          </aside>
        </div>

        {/* 댓글은 다음 영상 뒤에 둔다: Tab·낭독기 순서가 설명란 → 다음 영상 → 댓글. 화면에서는 왼쪽 열(설명란 아래)에 보이게 CSS로 배치 */}
        <section className="comments-section" aria-label="댓글">
          <h2 id="comments-title">댓글 342개</h2>
          <div className="comment-list">
            {COMMENTS.map((comment) => (
              <article className="comment" key={comment.name} tabIndex={0} aria-label={`${comment.name}, ${comment.text}`}>
                <span className="comment-avatar" aria-hidden="true">{comment.name.slice(0, 1)}</span>
                <div className="comment-body">
                  <div className="comment-byline">
                    <strong>{comment.name}</strong>
                    {comment.creator && <span className="creator-label">크리에이터</span>}
                    <span>{comment.age}</span>
                  </div>
                  <p>{comment.text}</p>
                  {comment.likes && <span className="comment-reaction">좋아요 {comment.likes} · 답글</span>}
                </div>
              </article>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}

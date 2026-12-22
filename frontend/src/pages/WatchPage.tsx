import { useEffect, useRef, useState } from 'react';
import { useAppState } from '../AppState';
import Marks, { spokenTitle, useMarks } from '../components/AiMark';
import { useFits } from '../components/SupportFilter';
import { activeCues } from '../components/CaptionLayer';
import CaptionLayer, { useCaptionBelow } from '../components/CaptionLayer';
import CaptionSettingsSide from '../components/CaptionSettingsSide';
import DescriptionCard from '../components/DescriptionCard';
import ControlBar, { type Volume } from '../components/ControlBar';
import Transcript from '../components/Transcript';
import TranscriptLayoutMenu from '../components/TranscriptLayoutMenu';
import { describeLines, sampleTrack, VIDEO_LENGTH_MS } from '../data/sampleTrack';
import { CHANNEL, findVideo } from '../data/catalog';
import { agoText, durationText, viewText } from '../format';
import type { LayoutCommand, TranscriptSide, Video } from '../types';

const HIDE_AFTER_MS = 3000; // 121쪽: 3초 동안 움직이지 않으면 숨김 (3초는 확정 필요)
// 다음 영상. scene은 썸네일이 오기 전까지 쓰는 그림 이름
// [백엔드 연결] 추천 목록을 서버에서 받을 자리
const RELATED = [
  ['v2', 'coast'],
  ['v6', 'stretch'],
  ['v10', 'camp'],
  ['v5', 'cat'],
  ['v8', 'science'],
  ['v1', ''],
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
interface Props {
  video: Video;
  onOpenVideo: (video: Video) => void;
  onOpenSettings: () => void;
}

const VOLUME_KEY = 'audivia.volume';
const loadVolume = (): Volume => {
  try {
    const v = JSON.parse(localStorage.getItem(VOLUME_KEY) ?? '');
    if (typeof v?.level === 'number') return { level: Math.min(100, Math.max(0, v.level)), muted: v.muted === true };
  } catch {
    // 저장된 값이 없거나 깨졌으면 아래 처음 값을 쓴다
  }
  return { level: 100, muted: false };
};

export default function WatchPage({ video, onOpenVideo, onOpenSettings }: Props) {
  const { hearing, visual, announce, library, toggleIn, watched } = useAppState();
  const fits = useFits();
  // 지금 보는 영상과 켠 지원에 맞지 않는 영상은 빼고 다섯 개까지. 지금 영상 다음 것부터 돌려서, ⏭를 계속 눌러도 두 영상만 오가지 않게 한다
  const at = RELATED.findIndex(([id]) => id === video.video_id);
  const related = [...RELATED.slice(at + 1), ...RELATED.slice(0, Math.max(at, 0))].flatMap(([id, scene]) => {
    const next = findVideo(id);
    return next && id !== video.video_id && fits(next) ? [{ video: next, scene }] : [];
  }).slice(0, 5);
  const marksOf = useMarks();
  const marks = marksOf(video);
  const seekSec = library.seekSec;
  useEffect(() => watched(video.video_id), [video.video_id, watched]);
  const isSample = video.video_id === 'v1'; // 댓글·좋아요 수는 이 영상 것만 있다(가짜)
  const [nowMs, setNowMs] = useState(280000); // 04:40
  const [playing, setPlaying] = useState(false); // 자동 재생 금지(99쪽)
  const [ccOn, setCcOn] = useState(hearing);
  const [adOn, setAdOn] = useState(visual);
  const [transcriptOn, setTranscriptOn] = useState(hearing);
  const [barVisible, setBarVisible] = useState(true);
  const [layoutOpen, setLayoutOpen] = useState(false); // ▭ 대본 창 위치·크기 메뉴
  const [layoutCmd, setLayoutCmd] = useState<(LayoutCommand & { n: number }) | null>(null);
  const [side, setSide] = useState<TranscriptSide>('right'); // 대본 창이 영상 왼쪽/오른쪽 어디 있는지
  const liked = library.liked.includes(video.video_id);
  const saved = library.saved.includes(video.video_id);
  const subscribed = library.subs.includes(video.channel.id);
  // 이전 영상: 바로 앞에 본 영상이 있을 때만 브라우저 뒤로 가기로 돌아간다(App의 go가 기록에 from을 남긴다)
  const [canPrev] = useState(() => Boolean(window.history.state?.from));
  const next = related[0]?.video;
  // [백엔드 연결] 진짜 <video>가 생기면 이 값을 넘긴다: el.volume = level / 100, el.muted = muted. 지금은 값만 기억한다
  const [volume, setVolume] = useState(loadVolume);
  useEffect(() => localStorage.setItem(VOLUME_KEY, JSON.stringify(volume)), [volume]);
  const [full, setFull] = useState(false);
  const stageRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // Esc로 나가는 경우도 있어서 버튼이 아니라 브라우저가 알려 주는 상태를 따른다
    const sync = () => setFull(document.fullscreenElement !== null);
    document.addEventListener('fullscreenchange', sync);
    return () => document.removeEventListener('fullscreenchange', sync);
  }, []);
  const toggleFull = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await stageRef.current?.requestFullscreen();
    } catch {
      announce('전체 화면을 쓸 수 없습니다.');
    }
  };
  const [shareNotice, setShareNotice] = useState('');
  // 오른쪽 자막 설정 칸 열림/닫힘. 처음에는 열려 있고, 직접 여닫은 뒤부터 그 상태를 이 기기에 저장한다
  const [settingsOpen, setSettingsOpen] = useState(() => localStorage.getItem('audivia.captionSideOpen') !== 'false');
  const toggleSettings = () => {
    localStorage.setItem('audivia.captionSideOpen', String(!settingsOpen));
    setSettingsOpen(!settingsOpen);
  };
  const hideTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const playerRef = useRef<HTMLDivElement>(null);
  const captionBelow = useCaptionBelow(playerRef);
  const stacked = window.matchMedia('(max-width: 680px)').matches; // 대본이 영상 아래로 쌓이는 폭

  // 청각 지원을 켜면 자막 항상 켜기 + 대본 열기
  useEffect(() => {
    setCcOn(hearing);
    setTranscriptOn(hearing);
  }, [hearing]);
  // 시각 지원을 켜면 음성 해설(AD)을 처음부터 켠다
  useEffect(() => setAdOn(visual), [visual]);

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
  const keepBar = !playing || visual || layoutOpen; // 시각 지원이 켜져 있으면 숨기지 않음(121쪽)

  // 단축키 제안(121쪽): Space·K 재생, ←/→ 이동(간격은 설정에서), C 자막
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target instanceof Element ? e.target : null;
      if (document.querySelector('[role=dialog]') || target?.closest('input,select,textarea')) return;
      if (e.key === ' ' && target?.closest('button')) return; // 버튼 위 Space는 그 버튼 누르기로만 쓴다
      if (e.key === ' ' || e.key === 'k') {
        e.preventDefault();
        setPlaying((p) => !p);
      } else if (e.key === 'ArrowLeft') {
        setNowMs((t) => Math.max(0, t - seekSec * 1000));
        announce(`${seekSec}초 뒤로`);
      } else if (e.key === 'ArrowRight') {
        setNowMs((t) => Math.min(VIDEO_LENGTH_MS, t + seekSec * 1000));
        announce(`${seekSec}초 앞으로`);
      } else if (e.key === 'c') {
        setCcOn((v) => !v);
      } else if (e.key === 'd') {
        setAdOn((v) => !v);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [announce, seekSec]);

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

  const captions = ccOn && <CaptionLayer cues={sampleTrack.cues} nowMs={nowMs} showSpeaker={hearing} showSound={hearing} />;
  // 전체 화면에는 영상 아래 자리가 없어서 자막과 해설을 모두 영상 위에 둔다
  const under = captionBelow && !full;
  const captionsUnder = under && captions && <div className="caption-below">{captions}</div>;
  const description = adOn && (
    <DescriptionCard
      line={describeLines.find((d) => d.startMs <= nowMs && nowMs < d.endMs)}
      onOff={() => {
        setAdOn(false);
        announce('음성 해설을 껐습니다.');
      }}
    />
  );

  return (
    <div className="watch-shell">
      <div className="watch-layout">
        <main className="watch-main">
          <div className="player-stage" ref={stageRef}>
            <div
              ref={playerRef}
              className={`player ${important ? 'flash' : ''} ${transcriptOn ? `with-transcript transcript-${side}` : ''}`}
              onMouseMove={poke}
              onMouseLeave={() => setBarVisible(false)}
              onFocus={() => setBarVisible(true)}
              aria-label="플레이어"
            >
              {/* [백엔드 연결] 진짜 영상 자리: playback_url을 받으면 <video>로 바꾸고, nowMs·playing·길이를 그 영상에서 받는다 */}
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
                {(!ccOn || full) && description}
              </div>

              {!under && captions}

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
                  onPrev={canPrev ? () => window.history.back() : undefined}
                  onNext={next && (() => {
                    onOpenVideo(next);
                    announce(next.title);
                  })}
                  volume={volume}
                  onVolume={setVolume}
                  full={full}
                  onToggleFull={toggleFull}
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
                  onOpenSettings={() => {
                    const narrow = window.matchMedia('(max-width: 900px)').matches;
                    if (full) document.exitFullscreen(); // 설정 칸은 전체 화면 밖에 있다
                    if (narrow) onOpenSettings();
                    else if (!full || !settingsOpen) toggleSettings();
                  }}
                />
              </div>
            </div>
            {stacked && captionsUnder}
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
          {/* 대본 창 크기가 위 칸 높이의 %라서, 넓은 화면에서는 자막을 그 칸 밖에 둔다 */}
          {!stacked && captionsUnder}
          {/* 자막도 켜져 있으면 해설 카드를 영상 아래에 둔다. 위에 두면 자막에 가려지고 재생 버튼을 덮는다 */}
          {ccOn && !full && description && <div className="ad-below">{description}</div>}

          <section className="video-details" aria-labelledby="video-title">
            <div className="video-heading">
              <h1 id="video-title" className="video-title" aria-label={spokenTitle(video.title, marks)}>
                <Marks marks={marks} />
                {video.title}
              </h1>
              <p className="video-statline">{viewText(video.view_count)} <span aria-hidden="true">·</span> {agoText(video.published_at)}</p>
            </div>

            <div className="video-toolbar">
              <div className="channel-profile">
                <span className="channel-avatar" aria-hidden="true">{video.channel.name.slice(0, 1)}</span>
                <div className="channel-copy">
                  <strong>{video.channel.name}</strong>
                  {video.channel.id === CHANNEL.id && <span>{CHANNEL.subscribers}</span>}
                </div>
                <button className={`subscribe-button ${subscribed ? 'subscribed' : ''}`} type="button" aria-label="구독" aria-pressed={subscribed} onClick={() => toggleIn('subs', video.channel.id)}>
                  {subscribed ? '구독 중' : '구독'}
                </button>
              </div>
              <div className="video-actions" aria-label="영상 작업">
                <button className={`video-action ${liked ? 'selected' : ''}`} type="button" aria-pressed={liked} onClick={() => toggleIn('liked', video.video_id)}>
                  <span aria-hidden="true">♡</span> 좋아요 {isSample && '1.2천'}{isSample && liked && ' + 1'}
                </button>
                <button className="video-action" type="button" onClick={shareVideo}>
                  <span aria-hidden="true">↗</span> 공유
                </button>
                <button className={`video-action ${saved ? 'selected' : ''}`} type="button" aria-label="보관함" aria-pressed={saved} onClick={() => toggleIn('saved', video.video_id)}>
                  <span aria-hidden="true">＋</span> {saved ? '보관함에 저장됨' : '보관함에 저장'}
                </button>
              </div>
            </div>
            {shareNotice && <p className="share-notice" role="status">{shareNotice}</p>}

            <section className="video-description" aria-label="영상 설명">
              <p className="description-meta">{viewText(video.view_count)} <span aria-hidden="true">·</span> {agoText(video.published_at)}</p>
              <p>{video.description || '설명이 없습니다.'}</p>
              {/* 수집한 영상만 출처가 있다. 올린 영상은 credit이 null이다(I1) */}
              {video.credit && (
                <p className="video-credit">
                  출처: {video.license_url ? <a href={video.license_url}>{video.credit}</a> : video.credit}
                  <br />
                  AI 해설·자막 추가
                </p>
              )}
            </section>

          </section>
        </main>

        <div className={`watch-side ${settingsOpen ? 'settings-open' : ''}`}>
          <CaptionSettingsSide open={settingsOpen} onToggle={toggleSettings} />
          <aside className="next-up" aria-labelledby="next-up-title">
            <h2 id="next-up-title">다음 영상</h2>
            <div className="next-video-list">
              {related.map(({ video, scene }) => (
                <button
                  type="button"
                  className="next-video"
                  key={video.video_id}
                  aria-label={spokenTitle(video.title, marksOf(video))}
                  onClick={() => onOpenVideo(video)}
                >
                  <div className={`recommendation-thumb ${scene}`} aria-hidden="true">
                    <span className="recommendation-label">{video.label}</span>
                    <span className="duration-label">{durationText(video.duration_ms)}</span>
                  </div>
                  <div className="recommendation-copy" aria-hidden="true">
                    <h3>
                      <Marks marks={marksOf(video)} />
                      {video.title}
                    </h3>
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
          <h2 id="comments-title">댓글 {isSample ? 342 : 0}개</h2>
          {!isSample && <p className="muted">아직 댓글이 없습니다.</p>}
          <div className="comment-list">
            {(isSample ? COMMENTS : []).map((comment) => (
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

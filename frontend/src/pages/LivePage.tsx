import { useEffect, useRef, useState, type SubmitEvent } from 'react';
import { useAppState } from '../AppState';
import { useCaptionBelow } from '../components/CaptionLayer';
import CaptionLine from '../components/CaptionLine';
import ContextSummaryCard from '../components/ContextSummaryCard';
import DescriptionCard from '../components/DescriptionCard';
import HintInput from '../components/HintInput';
import { liveCues, liveScene, liveSummary } from '../data/sampleTrack';
import type { LiveCue, LiveSpeechCue } from '../types';

const isDialogue = (c: LiveCue): c is LiveSpeechCue => c.cueType === 'dialogue';
const isSound = (c: LiveCue): c is LiveSpeechCue => c.cueType === 'sfx' || c.cueType === 'bgm';

const SUMMARY_MS = 12000; // 들어온 뒤 AI 요약이 보이는 시간. 두 줄을 읽고 남는 길이로 잡은 제안값

/** 5. 라이브 (13쪽 웹 · 31쪽 모바일). 실시간 자막은 5초마다 다음 줄로 바뀐다(가짜). */
export default function LivePage({ onOpenSettings }: { onOpenSettings: () => void }) {
  const { hearing, visual, announce } = useAppState();
  const [i, setI] = useState(0);
  const playerRef = useRef<HTMLDivElement>(null);
  const captionBelow = useCaptionBelow(playerRef);
  const [ccOn, setCcOn] = useState(hearing);

  // 중간에 들어온 사람에게 방금 오간 대화를 한 번 알려 주고 사라진다. 낭독기에는 알림 문장으로 보낸다
  const [summaryOn, setSummaryOn] = useState(true);
  const announceRef = useRef(announce);
  useEffect(() => {
    announceRef.current(`AI 요약. ${liveSummary.text}`);
    const id = setTimeout(() => setSummaryOn(false), SUMMARY_MS);
    return () => clearTimeout(id);
  }, []);

  const [adOn, setAdOn] = useState(visual);
  const [draft, setDraft] = useState('');
  const [myChat, setMyChat] = useState<string[]>([]);
  const [readAloud, setReadAloud] = useState(visual); // 시각 지원이면 처음부터 켬(5-1)
  useEffect(() => setReadAloud(visual), [visual]);
  const sendChat = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!draft.trim()) return;
    setMyChat((c) => [...c, draft.trim()]);
    setDraft('');
    announce('채팅을 보냈습니다.');
  };
  useEffect(() => setCcOn(hearing), [hearing]);
  useEffect(() => setAdOn(visual), [visual]);
  useEffect(() => {
    // [AI 연결] 가짜 5초 돌리기. 실제로는 실시간 자막·장면 해설을 서버에서 받아 바꾼다(sampleTrack.ts의 liveCues 참고).
    const id = setInterval(() => setI((n) => n + 1), 5000);
    return () => clearInterval(id);
  }, []);

  // 지금 대사 1줄 + 가장 최근 소리 1줄
  const recent = Array.from({ length: liveCues.length }, (_, k) => liveCues[(i - k + liveCues.length * 10) % liveCues.length]);
  const lastDialogue = recent.find(isDialogue);
  const dialogue = lastDialogue && { ...lastDialogue, id: 'ld' };
  const lastSound = recent.find(isSound);
  const sound = lastSound && { ...lastSound, id: 'ls' };
  // 대사가 멈춘 구간이면 대사 자막을 내린다
  const now = liveCues[i % liveCues.length];
  const pausing = now.cueType === 'pause';
  const donationFlash = hearing && liveCues[i % liveCues.length].cueType === 'sfx';

  const captions = ccOn && (
    <div className="caption-layer">
      {hearing && sound && <CaptionLine cue={sound} />}
      {!pausing && dialogue && <CaptionLine cue={dialogue} showSpeaker={hearing} />}
    </div>
  );
  const description = adOn && (
    <DescriptionCard
      title="장면 해설 · 실시간"
      line={{ text: liveScene, long: `${liveScene} 방송 32분째, 두 번째 요리를 준비하고 있습니다.` }}
      onOff={() => setAdOn(false)}
    />
  );

  return (
    <div className="live">
      <div className="live-main">
        <div ref={playerRef} className={`player live-player ${donationFlash ? 'flash' : ''}`}>
          <span className="live-badge">LIVE</span>
          <span className="viewers">1,024명 시청 중</span>
          <span className="video-placeholder" aria-hidden="true" />
          {hearing && <span className="delay">자막 지연 약 3초</span>}
          {donationFlash && (
            <div className="alert-card" role="status">
              <strong>새 후원이 도착했습니다</strong>
            </div>
          )}
          {/* 왼쪽 위 카드 자리: 장면 해설 + AI 요약을 세로로 쌓는다 */}
          <div className="top-left-stack live-stack">
            {!ccOn && description}
            {summaryOn && <ContextSummaryCard {...liveSummary} />}
          </div>
          {!captionBelow && captions}
          <div className="bar-wrap">
            <div className="control-bar row between">
              <span>● 실시간</span>
              <div className="row">
                <button className={`icon cc ${ccOn ? 'on' : ''}`} aria-pressed={ccOn} aria-label="자막" onClick={() => setCcOn((v) => !v)}>
                  CC
                </button>
                <button
                  className={`icon cc ${adOn ? 'on' : ''}`}
                  aria-pressed={adOn}
                  aria-label="장면 해설"
                  onClick={() => setAdOn((v) => !v)}
                >
                  AD
                </button>
                <button className="icon" aria-label="자막 설정" onClick={onOpenSettings}>
                  ⚙
                </button>
              </div>
            </div>
          </div>
        </div>

        {captionBelow && captions && <div className="caption-below">{captions}</div>}
        {/* 자막도 켜져 있으면 영상 아래에 둔다(시청 화면과 같은 규칙) */}
        {ccOn && description && <div className="ad-below">{description}</div>}

        <h1 className="video-title">집밥연구소 라이브</h1>
        <p className="muted live-subtitle">1,024명 시청 중 · 32분 전 시작 · 실시간 자막</p>

        {hearing && (
          <div className="card">
            <strong>들어오기 전</strong>
            <p>오늘은 집에서 하는 간단한 요리 세 가지. 첫 번째를 마치고 두 번째를 준비하고 있습니다.</p>
            <strong>알림</strong>
            <p>후원과 채팅 알림을 자막과 함께 확인할 수 있습니다.</p>
          </div>
        )}
      </div>

      <aside className="chat" aria-label="채팅">
        <h3>채팅</h3>
        <ul>
          <li>시청자1: 안녕하세요</li>
          <li>시청자2: 자막 잘 보여요</li>
          <li>시청자3: 질문 있습니다</li>
          <li className="host">방송인 · 진행자: 네, 시청자3님 질문 받을게요</li>
          <li className="donate">후원 · 시청자4님 5,000원</li>
          {myChat.map((m, k) => (
            <li key={k}>나: {m}</li>
          ))}
        </ul>
        {/* [백엔드 연결] 채팅 보내기·받기는 웹소켓으로 바꿀 자리 */}
        <form className="row" onSubmit={sendChat}>
          <HintInput hint="채팅" value={draft} onChange={setDraft} />
          <button className="btn primary" type="submit">
            보내기
          </button>
        </form>
        <div className="row between live-chat-foot">
          <button type="button" className="btn primary" onClick={() => announce('후원 창은 준비 중입니다.')}>
            후원하기
          </button>
          <div className="row read-aloud">
            <span className="small muted">새 채팅·후원 낭독기로 읽기</span>
            <button
              type="button"
              role="switch"
              aria-checked={readAloud}
              aria-label="채팅 읽어 주기"
              className={`mini-switch ${readAloud ? 'on' : ''}`}
              onClick={() => setReadAloud((v) => !v)}
            >
              <span />
            </button>
          </div>
        </div>
      </aside>
    </div>
  );
}

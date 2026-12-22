import StudioNav from '../components/StudioNav';
import { useState } from 'react';
import { useAppState, type Mode } from '../AppState';
import CaptionLine from '../components/CaptionLine';
import { fmt } from '../components/ControlBar';
import { reviewItems, VIDEO_LENGTH_MS } from '../data/sampleTrack';
import type { LineCue, NavTarget, ReviewItem, ReviewKind } from '../types';

interface ReviewState {
  status: 'pending' | 'editing' | 'approved' | 'fixed';
  text: string;
}

const VIEWERS: [Mode, string][] = [
  ['basic', '기본 시청자'],
  ['visual', '시각 지원 시청자'],
  ['hearing', '청각 지원 시청자'],
];
const TRACKS: ReviewKind[] = ['dialogue', 'sfx', 'describe'];
const KIND: Record<ReviewKind, string> = { describe: '음성 해설', dialogue: '대사 자막', sfx: '소리 자막', bgm: '소리 자막' };
const LOW = 0.6; // 이 값보다 신뢰도가 낮으면 "확인 필요"

/** 한 줄의 상태 전이: 대기 → (고치기 → 편집) → 승인 / 고쳐서 승인 → 되돌리기 → 대기 (40~42쪽) */
function ReviewRow({ item, state, onChange }: { item: ReviewItem; state: ReviewState; onChange: (patch: Partial<ReviewState>) => void }) {
  const [draft, setDraft] = useState(state.text);
  const editing = state.status === 'editing';
  const done = state.status === 'approved' || state.status === 'fixed';
  // 버튼만 Tab으로 들러도 어느 줄의 버튼인지 들리게: 시각·종류·글을 설명으로 잇는다
  const about = `rv-${item.id}-h rv-${item.id}-t`;

  return (
    <li className={`review-row ${done ? 'done' : ''}`}>
      <div className="row" id={`rv-${item.id}-h`}>
        <span className="t">{fmt(item.timeMs)}</span>
        <span className={`kind ${item.kind}`}>{KIND[item.kind]}</span>
        {item.confidence < LOW && !done && <span className="low">AI 확신 낮음 · {item.reason}</span>}
        {state.status === 'approved' && <span className="ok"><span aria-hidden="true">✓ </span>승인됨</span>}
        {state.status === 'fixed' && <span className="ok"><span aria-hidden="true">✓ </span>고쳐서 승인됨</span>}
      </div>
      {editing ? (
        <input className="edit" aria-label={`${fmt(item.timeMs)} ${KIND[item.kind]} 고치는 칸`} value={draft} autoFocus onChange={(e) => setDraft(e.target.value)} />
      ) : (
        <p className="review-text" id={`rv-${item.id}-t`}>
          {state.text}
        </p>
      )}
      <div className="row end">
        {state.status === 'pending' && (
          <>
            <button className="btn ghost" aria-describedby={about} onClick={() => onChange({ status: 'editing' })}>
              고치기
            </button>
            <button className="btn primary" aria-describedby={about} onClick={() => onChange({ status: 'approved' })}>
              승인
            </button>
          </>
        )}
        {editing && (
          <button
            className="btn primary"
            onClick={() => onChange(draft === item.text ? { status: 'approved' } : { status: 'fixed', text: draft })}
          >
            저장하고 승인
          </button>
        )}
        {done && (
          <button className="btn ghost" aria-describedby={about} onClick={() => onChange({ status: 'pending', text: item.text })}>
            되돌리기
          </button>
        )}
      </div>
    </li>
  );
}

/** 6-2 AI 해설·자막 검수 (17쪽). 승인한 내용만 시청자에게 공개된다. */
export default function StudioReviewPage({ onNav = () => {}, onPublished = () => {} }: { onNav?: (to: NavTarget) => void; onPublished?: () => void }) {
  const { announce } = useAppState();
  const [states, setStates] = useState<Record<string, ReviewState>>(() => Object.fromEntries(reviewItems.map((r) => [r.id, { status: 'pending', text: r.text }])));
  const [tab, setTab] = useState('need');
  const [viewer, setViewer] = useState<Mode>('basic');
  const [published, setPublished] = useState(false);

  const need = reviewItems.filter((r) => r.confidence < LOW);
  const needLeft = need.filter((r) => !['approved', 'fixed'].includes(states[r.id].status)).length;
  const tabs = [
    { k: 'need', t: '확인 필요', n: needLeft, list: need },
    { k: 'describe', t: '음성 해설', n: 46, list: reviewItems.filter((r) => r.kind === 'describe') },
    { k: 'dialogue', t: '대사 자막', n: 512, list: reviewItems.filter((r) => r.kind === 'dialogue') },
    { k: 'sfx', t: '소리 자막', n: 38, list: reviewItems.filter((r) => r.kind === 'sfx' || r.kind === 'bgm') },
  ];
  const list = tabs.find((x) => x.k === tab)?.list ?? need;

  // [AI 연결] 승인·고쳐서 승인·되돌리기를 서버에 저장해야 한다(경로 미정). 고친 글은 AI 재학습 자료로 쓸 수도 있음(미정).
  const change = (id: string, patch: Partial<ReviewState>) => {
    setStates((s) => ({ ...s, [id]: { ...s[id], ...patch } }));
    if (patch.status === 'approved') announce('승인했습니다.');
    if (patch.status === 'fixed') announce('고쳐서 승인했습니다.');
  };

  const previewCue: LineCue = { id: 'pv', cueType: 'dialogue', speaker: '진행자', text: '이제 불을 중불로 줄여 주세요.' };
  const previewSound: LineCue = { id: 'ps', cueType: 'sfx', text: states.r2.text.replace(/^\[효과음\]\s*/, '') };

  return (
    <div className="studio">
      <StudioNav current="studio-review" onNav={onNav} reviewCount={needLeft} />

      <section className="studio-main">
        <div className="row between">
          <div>
            <h1>요리 초보도 30분이면 끝나는 저녁 3가지</h1>
            <p className="muted">AI가 만든 음성 해설 46개, 대사 자막 512개, 소리 자막 38개 · 확인 필요 {needLeft}곳</p>
          </div>
          <button
            className="btn primary"
            disabled={needLeft > 0}
            title={needLeft > 0 ? '확인 필요한 곳을 먼저 처리하세요' : ''}
            onClick={() => {
              // [AI 연결] 게시 = 트랙을 reviewed: true로 바꿔 시청자에게 공개. 서버 요청 필요(경로 미정).
              setPublished(true);
              onPublished(); // 대시보드로 가서 게시 완료 알림(6-3)을 띄운다
              announce('게시했습니다. 해설·자막이 함께 공개됩니다.');
            }}
          >
            {published ? <><span aria-hidden="true">✓ </span>게시됨</> : '검수 마치고 게시'}
          </button>
        </div>

        <div className="studio-grid">
          <div>
            <div className="preview-player">
              <div className="row">
                {VIEWERS.map(([k, t]) => (
                  <button key={k} className={`pill ${viewer === k ? 'on' : ''}`} aria-pressed={viewer === k} onClick={() => setViewer(k)}>
                    {viewer === k && <span aria-hidden="true">✓ </span>}
                    {t}
                  </button>
                ))}
              </div>
              <span className="video-placeholder review-frame" aria-label="미리보기" />
              {viewer === 'hearing' && (
                <div className="caption-layer">
                  <CaptionLine cue={previewSound} />
                  <CaptionLine cue={previewCue} />
                </div>
              )}
              <p className="viewer-note">
                {viewer === 'basic' && '기본 시청자: 자막·해설이 꺼진 상태로 시작합니다. 시청자가 [자막]·[해설] 버튼으로 켤 수 있습니다.'}
                {viewer === 'visual' && '시각 지원 시청자: 음성 해설 · 짧게 · 해설 볼륨 80% (자막 범위 밖 · 자리만)'}
                {viewer === 'hearing' && '청각 지원 시청자: 대사 자막 + 소리 자막, 말하는 사람 표시. 고친 소리 자막이 바로 보입니다.'}
              </p>
            </div>
            <button className="btn ghost" aria-label="미리듣기">
              <span aria-hidden="true">▶ </span>해설과 함께 미리 듣기
            </button>

            <div className="timeline" aria-label="자막 타임라인">
              {TRACKS.map((k) => (
                <div className="track" key={k}>
                  <span>{KIND[k]}</span>
                  <div className="lane">
                    {Array.from({ length: 9 }, (_, n) => (
                      <i key={n} className={k} style={{ left: `${4 + n * 10.5}%` }} />
                    ))}
                    {reviewItems
                      .filter((r) => (k === 'sfx' ? r.kind === 'sfx' || r.kind === 'bgm' : r.kind === k) && r.confidence < LOW)
                      .map((r) => (
                        <b key={r.id} title={`${fmt(r.timeMs)} 확인 필요`} style={{ left: `${(r.timeMs / VIDEO_LENGTH_MS) * 100}%` }} />
                      ))}
                  </div>
                </div>
              ))}
              <div className="playhead" style={{ left: `calc(100px + (100% - 110px) * ${286000 / VIDEO_LENGTH_MS})` }} />
            </div>
          </div>

          <div>
            <div className="row tabs" role="tablist">
              {tabs.map((x) => (
                <button key={x.k} role="tab" aria-selected={tab === x.k} className={`pill ${tab === x.k ? 'on' : ''}`} onClick={() => setTab(x.k)}>
                  {x.t} {x.n}
                </button>
              ))}
            </div>
            <ul className="review-list">
              {list.map((item) => (
                <ReviewRow key={item.id} item={item} state={states[item.id]} onChange={(p) => change(item.id, p)} />
              ))}
            </ul>
          </div>
        </div>
      </section>
    </div>
  );
}

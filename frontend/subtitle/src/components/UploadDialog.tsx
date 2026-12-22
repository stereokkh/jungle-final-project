import { useEffect, useState } from 'react';
import { useAppState } from '../AppState';
import type { AutoAi } from '../types';
import Dialog from './Dialog';

const STEPS = ['파일 선택', '세부 정보', 'AI 해설·자막', '공개 설정'];

/** 영상 올리기(6-1). 파일 고르기 → 세부 정보 → (검수하면) 검수 화면 / (안 하면) 공개 설정. */
interface Props {
  onClose: () => void;
  onGoReview: (auto: AutoAi) => void;
  onPublish: (auto: AutoAi) => void;
}

export default function UploadDialog({ onClose, onGoReview, onPublish }: Props) {
  const { announce, library } = useAppState();
  const [step, setStep] = useState(0);
  const [file, setFile] = useState<{ name: string; length: string } | null>(null);
  const [title, setTitle] = useState('요리 초보도 30분이면 끝나는 저녁 3가지');
  const [desc, setDesc] = useState('재료 손질부터 마무리까지 한 번에 따라 하는 저녁 세 가지입니다.');
  const [auto, setAuto] = useState<AutoAi>({ captions: library.upload.captions, description: library.upload.description });
  const autoAi = auto.captions || auto.description;
  const [review, setReview] = useState(library.upload.review);
  const [ai, setAi] = useState({ dialogue: 0, sound: 0, ad: 0 });

  // [AI 연결] 업로드 후 AI 대사·소리 자막·음성 해설 만들기 진행률. 지금은 가짜로 올라간다.
  useEffect(() => {
    if (!file || !autoAi) return;
    const id = setInterval(
      () => setAi((p) => ({ dialogue: Math.min(100, p.dialogue + 9), sound: Math.min(100, p.sound + 7), ad: Math.min(100, p.ad + 5) })),
      400,
    );
    return () => clearInterval(id);
  }, [file, autoAi]);

  const go = (n: number) => {
    setStep(n);
    announce(`${n + 1}단계 ${STEPS[n]}`);
  };

  return (
    <Dialog title="영상 올리기" onClose={onClose} className="upload-dialog" firstFocusSelector=".step-body button, .step-body input">
      <ol className="stepper" aria-label="단계">
        {STEPS.map((s, k) => (
          <li key={s} className={k < step ? 'done' : k === step ? 'on' : ''} aria-current={k === step ? 'step' : undefined}>
            {k < step && <span aria-hidden="true">✓ </span>}
            {k + 1} {s}
          </li>
        ))}
      </ol>

      <div className="step-body">
        {step === 0 && (
          <div className="drop-zone">
            <p>
              <strong>영상 파일을 끌어 놓거나 골라 주세요</strong>
            </p>
            <p className="muted small">mp4, mov · 최대 2시간</p>
            {/* [백엔드 연결] 실제 파일 업로드(input type=file)로 바꿀 자리 */}
            <button
              type="button"
              className="btn primary"
              onClick={() => {
                setFile({ name: '요리초보_저녁3가지.mp4', length: '12:34' });
                announce('파일을 골랐습니다. 업로드를 시작합니다.');
                go(1);
              }}
            >
              파일 고르기
            </button>
          </div>
        )}

        {step === 1 && (
          <div className="upload-grid">
            <div className="upload-form">
              <label>
                제목 (필수)
                <input value={title} onChange={(e) => setTitle(e.target.value)} required />
              </label>
              <label>
                설명
                <textarea rows={3} value={desc} onChange={(e) => setDesc(e.target.value)} />
              </label>
              <h3 className="section-label">접근성</h3>
              <label className="check-row">
                <input type="checkbox" checked={auto.captions} onChange={(e) => setAuto({ ...auto, captions: e.target.checked })} />
                <span>
                  <strong>자막 자동 생성</strong>
                  <span className="muted small">{auto.captions ? 'AI가 대사 자막과 소리 자막(효과음·음악)을 만들고, 영상 제목에 “AI 자막”을 표시합니다.' : 'AI 자막을 만들지 않습니다. 영상에 원래 있던 자막은 그대로 보입니다. 제목에 “AI 자막 없음”을 표시하고, 청각 지원을 켠 사람의 목록에는 나오지 않습니다.'}</span>
                </span>
              </label>
              <label className="check-row">
                <input type="checkbox" checked={auto.description} onChange={(e) => setAuto({ ...auto, description: e.target.checked })} />
                <span>
                  <strong>음성 해설 자동 생성</strong>
                  <span className="muted small">{auto.description ? 'AI가 음성 해설(짧게·자세히)을 만듭니다.' : 'AI 해설을 만들지 않습니다. 제목에 “AI 해설 없음”을 표시하고, 시각 지원을 켠 사람의 목록에는 나오지 않습니다.'}</span>
                </span>
              </label>
              <label className="check-row">
                <input type="checkbox" checked={review} disabled={!autoAi} onChange={(e) => setReview(e.target.checked)} />
                <span>
                  <strong>게시 전에 내가 검수하기</strong>
                  <span className="muted small">AI가 자신 없는 곳을 먼저 보여 줍니다. 끄면 AI가 만든 것이 바로 공개됩니다.</span>
                </span>
              </label>
              <p className="muted small">해설·자막 언어: 한국어</p>
            </div>
            <aside className="upload-side">
              <div className="upload-preview">
                <span className="muted small">
                  {file?.name} · {file?.length}
                </span>
              </div>
              <div className="upload-progress" aria-live="polite">
                <strong>업로드 완료 100%</strong>
                {autoAi ? (
                  <ul>
                    {auto.captions && <li>AI 대사 자막 만드는 중 · {ai.dialogue}%</li>}
                    {auto.captions && <li>AI 소리 자막 만드는 중 · {ai.sound}%</li>}
                    {auto.description && <li>AI 음성 해설 만드는 중 · {ai.ad}%</li>}
                  </ul>
                ) : (
                  <p className="muted small">AI 해설·자막을 만들지 않습니다.</p>
                )}
              </div>
            </aside>
          </div>
        )}

        {step === 3 && (
          <fieldset className="visibility">
            <legend>공개 범위</legend>
            {['공개', '일부 공개', '비공개'].map((v, k) => (
              <label key={v} className="check-row">
                <input type="radio" name="vis" defaultChecked={k === 0} />
                <span>{v}</span>
              </label>
            ))}
          </fieldset>
        )}
      </div>

      <footer className="dialog-foot">
        {step === 1 && (
          <>
            {/* [백엔드 연결] 임시 저장: 제목·설명·접근성 설정을 서버에 저장하는 요청. 지금은 알림 문장만 나온다. 저장에 성공했을 때만 알려야 한다 */}
            <button type="button" className="btn ghost" onClick={() => announce('임시 저장했습니다.')}>
              임시 저장
            </button>
            <button
              type="button"
              className="btn primary"
              disabled={!title.trim()}
              onClick={() => (autoAi && review ? onGoReview(auto) : go(3))}
            >
              {autoAi && review ? '다음: AI 검수' : '다음: 공개 설정'}
            </button>
          </>
        )}
        {step === 3 && (
          <>
            <button type="button" className="btn ghost" onClick={() => go(1)}>
              이전
            </button>
            <button type="button" className="btn primary" onClick={() => onPublish(auto)}>
              게시
            </button>
          </>
        )}
      </footer>
    </Dialog>
  );
}

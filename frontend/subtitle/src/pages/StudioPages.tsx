import { useAppState } from '../AppState';
import Meter from '../components/Meter';
import StudioNav from '../components/StudioNav';
import VideoCard from '../components/VideoCard';
import { CHANNEL, STUDIO } from '../data/catalog';
import { viewText } from '../format';
import type { NavTarget, UploadDefaults, Video } from '../types';

interface Props {
  onNav: (to: NavTarget) => void;
  reviewCount: number;
}

/** 콘텐츠: 내가 올린 영상 전부. 지원 모드로 거르지 않는다(올린 사람은 "AI 자막 없음" 영상도 찾아야 한다) */
export function StudioContentPage({ onNav, reviewCount, onUpload, onOpenVideo }: Props & { onUpload: () => void; onOpenVideo: (video: Video) => void }) {
  return (
    <div className="studio">
      <StudioNav current="studio-content" onNav={onNav} reviewCount={reviewCount} />
      <section className="studio-main">
        <div className="row between">
          <h1>콘텐츠</h1>
          <button type="button" className="btn primary" onClick={onUpload}>
            영상 올리기
          </button>
        </div>
        {/* [백엔드 연결] 내 영상 목록(비공개·처리 중 포함)을 받을 자리. 지금은 채널의 예시 영상이다. 고치기·지우기 요청도 여기에 붙인다 */}
        <div className="result-list studio-list">
          {CHANNEL.videos.map((v) => (
            <VideoCard key={v.video_id} video={v} layout="list" showChannel={false} onOpen={onOpenVideo} />
          ))}
        </div>
      </section>
    </div>
  );
}

const won = (text: string) => Number(text.replace(/\D/g, '')); // "5,000원" → 5000

/** 후원·수익 */
export function StudioIncomePage({ onNav, reviewCount }: Props) {
  const total = STUDIO.donations.reduce((sum, d) => sum + won(d.amount), 0);
  return (
    <div className="studio">
      <StudioNav current="studio-income" onNav={onNav} reviewCount={reviewCount} />
      <section className="studio-main">
        <div className="row between">
          <h1>후원·수익</h1>
        </div>
        {/* [백엔드 연결] 후원 내역과 합계를 받을 자리. 합계는 서버 값을 써야 한다. 지금은 예시 3건을 더한다. 정산(출금)은 결제 담당과 정한다 */}
        <div className="dash-grid">
          <article className="dash-card" aria-labelledby="income-total">
            <h2 id="income-total">받은 후원</h2>
            <p className="dash-big">{total.toLocaleString('ko-KR')}원</p>
            <p className="muted small">최근 {STUDIO.donations.length}건</p>
          </article>
          <article className="dash-card" aria-labelledby="income-list">
            <h2 id="income-list">후원 내역</h2>
            <ul className="dash-list plain">
              {STUDIO.donations.map((d) => (
                <li key={d.who}>
                  <span>
                    <strong>
                      {d.who} · {d.amount}
                    </strong>
                    <span className="muted small">{d.msg}</span>
                  </span>
                </li>
              ))}
            </ul>
          </article>
        </div>
      </section>
    </div>
  );
}

/** 분석: 영상별 조회수와 자막·해설을 쓰는 비율 */
export function StudioStatsPage({ onNav, reviewCount }: Props) {
  const videos = CHANNEL.videos.filter((v) => v.view_count != null).sort((a, b) => (b.view_count ?? 0) - (a.view_count ?? 0));
  const most = videos[0]?.view_count || 1;
  return (
    <div className="studio">
      <StudioNav current="studio-stats" onNav={onNav} reviewCount={reviewCount} />
      <section className="studio-main">
        <div className="row between">
          <h1>분석</h1>
        </div>
        {/* [백엔드 연결] 조회수와 시청 비율을 받을 자리. 지금은 예시 값이다 */}
        <div className="dash-grid">
          <article className="dash-card" aria-labelledby="stats-views">
            <h2 id="stats-views">영상별 조회수</h2>
            {videos.map((v) => (
              <Meter key={v.video_id} label={v.title} value={Math.round(((v.view_count ?? 0) / most) * 100)} text={viewText(v.view_count).replace('조회수 ', '')} />
            ))}
          </article>
          <article className="dash-card" aria-labelledby="stats-access">
            <h2 id="stats-access">자막·해설 사용</h2>
            <Meter label="자막을 켠 시청" value={STUDIO.usage.ccOn} />
            <Meter label="해설을 켠 시청" value={STUDIO.usage.adOn} />
          </article>
        </div>
      </section>
    </div>
  );
}

const DEFAULTS: { k: keyof UploadDefaults; t: string; d: string }[] = [
  { k: 'captions', t: '자막 자동 생성', d: 'AI가 대사 자막과 소리 자막을 만듭니다.' },
  { k: 'description', t: '음성 해설 자동 생성', d: 'AI가 음성 해설을 만듭니다.' },
  { k: 'review', t: '게시 전에 내가 검수하기', d: '끄면 AI가 만든 것이 바로 공개됩니다.' },
];

/** 스튜디오 설정: 영상 올리기 창을 열었을 때 처음부터 켜 둘 것 */
export function StudioSettingsPage({ onNav, reviewCount }: Props) {
  const { library, updateLibrary } = useAppState();
  return (
    <div className="studio">
      <StudioNav current="studio-settings" onNav={onNav} reviewCount={reviewCount} />
      <section className="studio-main">
        <div className="row between">
          <h1>설정</h1>
        </div>
        {/* [백엔드 연결] 채널마다 서버에 저장할 값. 지금은 이 기기에만 저장한다 */}
        <article className="dash-card studio-defaults" aria-labelledby="upload-defaults">
          <h2 id="upload-defaults">영상 올리기 기본값</h2>
          {DEFAULTS.map(({ k, t, d }) => (
            <label key={k} className="check-row">
              <input type="checkbox" checked={library.upload[k]} onChange={(e) => updateLibrary({ upload: { ...library.upload, [k]: e.target.checked } })} />
              <span>
                <strong>{t}</strong>
                <span className="muted small">{d}</span>
              </span>
            </label>
          ))}
        </article>
      </section>
    </div>
  );
}

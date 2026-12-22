import StudioNav from '../components/StudioNav';
import { CHANNEL, STUDIO } from '../data/catalog';
import type { NavTarget } from '../types';

interface Props {
  onNav: (to: NavTarget) => void;
  onUpload: () => void;
  published: boolean;
  reviewCount: number;
}

/** 크리에이터 스튜디오 대시보드(6). published면 아래쪽에 게시 완료 알림(6-3)을 띄운다. */
export default function StudioDashboardPage({ onNav, onUpload, published, reviewCount }: Props) {
  const w = STUDIO.reviewWaiting;
  return (
    <div className="studio">
      <StudioNav current="studio-dash" onNav={onNav} reviewCount={reviewCount} />
      <section className="studio-main dash">
        <div className="row between">
          <h1>채널 대시보드</h1>
          <div className="row">
            <button type="button" className="btn primary" onClick={onUpload}>
              영상 올리기
            </button>
            <button type="button" className="btn ghost" onClick={() => onNav('studio-live')}>
              라이브 시작
            </button>
          </div>
        </div>

        <div className="dash-grid">
          <article className="dash-card attention" aria-labelledby="dash-review">
            <h2 id="dash-review">검수 대기</h2>
            <p className="dash-big">{reviewCount > 0 ? '1건' : '0건'}</p>
            {reviewCount > 0 ? (
              <>
                <p className="muted">
                  • {w.title} — 확인 필요 {w.need}곳
                </p>
                <button type="button" className="btn primary" onClick={() => onNav('studio-review')}>
                  검수하기
                </button>
              </>
            ) : (
              <p className="muted">AI가 만든 해설·자막을 모두 검수했습니다.</p>
            )}
          </article>

          <article className="dash-card" aria-labelledby="dash-access">
            <h2 id="dash-access">채널 접근성</h2>
            <Meter label="음성 해설 제공 영상" value={CHANNEL.adRate} />
            <Meter label="자막 제공 영상(소리 자막 포함)" value={CHANNEL.ccRate} />
            <p className="muted small">{STUDIO.usage}</p>
          </article>

          <article className="dash-card" aria-labelledby="dash-recent">
            <h2 id="dash-recent">최근 영상</h2>
            <ul className="dash-list">
              {STUDIO.recent.map((v) => (
                <li key={v.title}>
                  <span className={`thumb mini tone-${v.tone}`} aria-hidden="true" />
                  <span>
                    <strong>{v.title}</strong>
                    <span className="muted small">{v.meta}</span>
                  </span>
                </li>
              ))}
            </ul>
          </article>

          <article className="dash-card" aria-labelledby="dash-donate">
            <h2 id="dash-donate">최근 후원</h2>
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
            <button type="button" className="btn ghost" disabled>
              후원 내역 보기
            </button>
          </article>
        </div>

        {published && (
          <div className="publish-toast" role="status">
            <span>게시했습니다. 검수한 음성 해설과 자막이 영상과 함께 공개됩니다.</span>
            <button type="button" className="btn primary" onClick={() => onNav('watch')}>
              시청 화면에서 보기
            </button>
          </div>
        )}
      </section>
    </div>
  );
}

function Meter({ label, value }: { label: string; value: number }) {
  return (
    <div className="meter">
      <span>{label}</span>
      <span className="meter-row">
        <span className="meter-track" role="meter" aria-label={label} aria-valuenow={value} aria-valuemin={0} aria-valuemax={100}>
          <span style={{ width: `${value}%` }} />
        </span>
        <b>{value}%</b>
      </span>
    </div>
  );
}

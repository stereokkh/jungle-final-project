import { CaptionSettingsForm } from './CaptionSettingsPanel';

/**
 * 시청 화면 오른쪽 "다음 영상" 위의 접는 자막 설정 칸.
 * 제목 줄을 누르면 미끄러지듯 열리고 닫힌다. 영상을 가리지 않아서 자막을 보며 고칠 수 있다.
 * - 제목 줄은 Tab으로 닿지 않는다(마우스로만 열고 닫음). 키보드는 상단 바 접근성 → 자막 설정 열기로 창을 쓴다.
 * - 닫혀 있으면 안쪽 칸도 inert라서 Tab과 낭독기가 그냥 지나간다.
 */
export default function CaptionSettingsSide({ open, onToggle }: { open: boolean; onToggle: () => void }) {
  return (
    <section className={`caption-side ${open ? 'open' : ''}`} aria-label="자막 설정">
      <button type="button" className="caption-side-head" tabIndex={-1} aria-expanded={open} onClick={onToggle}>
        <span>자막 설정</span>
        <span className="caption-side-arrow" aria-hidden="true">
          ▾
        </span>
      </button>
      <div className="caption-side-slide" inert={!open}>
        <div className="caption-side-body">
          <div className="caption-side-scroll">
            <CaptionSettingsForm />
          </div>
        </div>
      </div>
    </section>
  );
}

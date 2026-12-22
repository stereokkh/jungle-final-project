import { COLORS, EDGE_COLORS, useAppState, type ColorOption, type EdgeKind, type FontKind, type MotionLevel } from '../AppState';
import type { LineCue } from '../types';
import CaptionLine from './CaptionLine';
import Dialog from './Dialog';

const PREVIEW_CUE: LineCue = { id: 'p', cueType: 'dialogue', speaker: '진행자', text: '이제 불을 중불로 줄여요' };

// 고르는 칸(select)의 값은 글자로 오므로, 이 목록에서 같은 것을 찾아 쓴다
const FONTS: FontKind[] = ['gothic', 'serif', 'round', 'cartoon'];
const EDGES: EdgeKind[] = ['none', 'shade', 'outline', 'soft'];

interface SliderProps {
  label: string;
  min: number;
  max: number;
  step?: number;
  value: number;
  onChange: (value: number) => void;
  ends: [string, string];
}

/** 퍼센트 값 슬라이딩바. ←→로 한 칸씩 움직이고, 낭독기는 "글자 크기, 80퍼센트"처럼 읽는다. */
function Slider({ label, min, max, step = 5, value, onChange, ends }: SliderProps) {
  return (
    <label className="slider">
      <span className="slider-head">
        <span>{label}</span>
        <output aria-hidden="true">{value}%</output>
      </span>
      <input
        type="range"
        aria-label={label}
        aria-valuetext={`${value}퍼센트`}
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
      />
      <span className="slider-ends" aria-hidden="true">
        <span>{ends[0]}</span>
        <span>{ends[1]}</span>
      </span>
    </label>
  );
}

interface SwatchesProps<K extends string> {
  label: string;
  colors: ColorOption<K>[];
  value: K;
  onPick: (color: ColorOption<K>) => void;
}

function Swatches<K extends string>({ label, colors, value, onPick }: SwatchesProps<K>) {
  return (
    <fieldset className="choice">
      <legend>{label}</legend>
      <div className="swatches">
        {colors.map((c) => (
          <button
            key={c.key}
            type="button"
            className={`swatch ${value === c.key ? 'on' : ''}`}
            style={{ background: c.css }}
            aria-label={`${label} ${c.name}`}
            aria-pressed={value === c.key}
            onClick={() => onPick(c)}
          >
            {value === c.key && <span aria-hidden="true">✓</span>}
          </button>
        ))}
      </div>
      <p className="muted small">선택한 색: {colors.find((c) => c.key === value)?.name}</p>
    </fieldset>
  );
}

interface ChoiceProps<T extends string | number> {
  label: string;
  options: ({ v: T; t: string } | T)[];
  value: T;
  onPick: (value: T, text: string) => void;
  unit?: string;
}

function Choice<T extends string | number>({ label, options, value, onPick, unit = '' }: ChoiceProps<T>) {
  return (
    <fieldset className="choice">
      <legend>{label}</legend>
      <div className="pills">
        {options.map((o) => {
          const v = typeof o === 'object' ? o.v : o;
          const text = typeof o === 'object' ? o.t : `${o}${unit}`;
          const on = v === value;
          return (
            <button key={v} className={`pill ${on ? 'on' : ''}`} aria-pressed={on} onClick={() => onPick(v, text)}>
              {on && <span aria-hidden="true">✓ </span>}
              {text}
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

const MOTION_HELP: Record<MotionLevel, string> = {
  much: '말하는 글자가 색과 함께 살짝 위로 움직이고, 긴박한 말은 짧게 떨립니다.',
  little: '움직임을 절반으로 줄입니다.',
  off: '움직이지 않고 색으로만 지금 말하는 곳을 알려 줍니다. 기기의 "동작 줄이기"가 켜져 있으면 처음부터 끕니다.',
};

/** 자막 설정 칸들. 창(아래)과 시청 화면 오른쪽 칸(CaptionSettingsSide)이 함께 쓴다. (와이어프레임 108·114~120쪽) */
export function CaptionSettingsForm() {
  const { caption, updateCaption, resetCaption, announce } = useAppState();

  return (
    <>
      <div className="preview-box">
        <span className="preview-label">미리보기</span>
        <div className="caption-layer static">
          <CaptionLine cue={PREVIEW_CUE} />
        </div>
      </div>

      <Slider
        label="글자 크기"
        min={50}
        max={160}
        value={caption.fontScale}
        ends={['작게', '크게']}
        onChange={(v) => updateCaption({ fontScale: v })}
      />

      <Swatches
        label="글자색"
        colors={COLORS}
        value={caption.color}
        onPick={(c) => updateCaption({ color: c.key })}
      />

      <Slider
        label="자막 창 투명도"
        min={0}
        max={100}
        value={caption.boxOpacity}
        ends={['투명', '진하게']}
        onChange={(v) => updateCaption({ boxOpacity: v })}
      />

      <hr />

      <Choice
        label="움직임"
        options={[
          { v: 'much', t: '많이' },
          { v: 'little', t: '조금' },
          { v: 'off', t: '끄기' },
        ]}
        value={caption.motion}
        onPick={(v) => updateCaption({ motion: v })}
      />
      <p className="muted small">{MOTION_HELP[caption.motion]}</p>

      <Slider
        label="글자 투명도"
        min={25}
        max={100}
        value={caption.textOpacity}
        ends={['옅게', '진하게']}
        onChange={(v) => updateCaption({ textOpacity: v })}
      />

      <label className="select-row">
        <span>글꼴</span>
        <select value={caption.font} onChange={(e) => updateCaption({ font: FONTS.find((f) => f === e.target.value) ?? caption.font })}>
          <option value="gothic">고딕</option>
          <option value="serif">명조</option>
          <option value="round">둥근 글꼴</option>
          <option value="cartoon">카툰·예능</option>
        </select>
      </label>
      <p className="muted small">고딕 · 명조 · 둥근 글꼴 · 카툰·예능 (고정폭은 전화 목소리에 자동 적용)</p>

      <label className="select-row">
        <span>글자 테두리</span>
        <select value={caption.edge} onChange={(e) => updateCaption({ edge: EDGES.find((k) => k === e.target.value) ?? caption.edge })}>
          <option value="none">없음</option>
          <option value="shade">명암</option>
          <option value="outline">외곽선</option>
          <option value="soft">번지는 그림자</option>
        </select>
      </label>
      {caption.edge !== 'none' && (
        <>
          <Swatches
            label="테두리 색"
            colors={EDGE_COLORS}
            value={caption.edgeColor}
            onPick={(c) => updateCaption({ edgeColor: c.key })}
          />
          <Slider
            label="테두리 투명도"
            min={10}
            max={100}
            value={caption.edgeOpacity}
            ends={['옅게', '진하게']}
            onChange={(v) => updateCaption({ edgeOpacity: v })}
          />
        </>
      )}

      <div className="row between">
        <button
          className="btn outline"
          onClick={() => {
            resetCaption();
            announce('처음 값으로 되돌렸습니다.');
          }}
        >
          처음 값으로
        </button>
        <span className="muted small">화면 글자 크기와 따로 바뀝니다</span>
      </div>
    </>
  );
}

/** 자막 설정 창. 라이브, 빠른 설정, 좁은 화면에서 쓴다 */
export default function CaptionSettingsPanel({ onClose }: { onClose: () => void }) {
  return (
    <Dialog
      title="자막 설정"
      subtitle="청각 지원 · 이 기기에만 저장됩니다"
      onClose={onClose}
      firstFocusSelector="input[type=range]"
      className="caption-settings"
    >
      <CaptionSettingsForm />
    </Dialog>
  );
}

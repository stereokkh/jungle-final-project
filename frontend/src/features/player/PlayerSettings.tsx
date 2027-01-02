import { useEffect, useRef, useState, type ReactNode } from 'react'
import { progressOf, type TrackName } from '../../data/making'
import type { Video } from '../../data/types'
import { useSupport, type CaptionColor, type CaptionFont, type CaptionKind, type CaptionPlace } from '../../a11y/support'
import Icon from '../../shared/Icon'
import CaptionSize from './CaptionSize'
import { setCaptionKind, useCaptionKind } from './captionKind'
import { styleNameOf } from '../sound/look'
import { setSleep, sleep, SLEEP_CHOICES } from './sleep'
import type { Player } from './types'
import { usePlayerState } from './usePlayerState'

const RATES = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2]
const rateName = (rate: number) => (rate === 1 ? '보통' : `${rate}배`)

type Choice<T> = { value: T; label: string }
export const CAPTION_CHOICES: Choice<'off' | CaptionKind>[] = [
  { value: 'off', label: '끄기' }, { value: 'speech', label: '대사만' }, { value: 'sound', label: '소리만' }, { value: 'all', label: '대사와 소리' },
]
export const CAPTION_COLOR_CHOICES: Choice<CaptionColor>[] = [
  { value: 'white', label: '흰색' }, { value: 'yellow', label: '노란색' }, { value: 'orange', label: '주황색' }, { value: 'pink', label: '분홍색' },
  { value: 'violet', label: '연보라색' }, { value: 'blue', label: '연파란색' }, { value: 'cyan', label: '하늘색' }, { value: 'green', label: '연두색' },
]
// 이름과 목록은 docs/interfaces/sound-caption.md의 글꼴 표를 따른다
export const CAPTION_FONT_CHOICES: Choice<CaptionFont>[] = [
  { value: 'pretendard', label: '고딕' }, { value: 'maruburi', label: '명조' }, { value: 'nanum-square-round', label: '둥근 글꼴' }, { value: 'hakgyo-dunggeunmiso', label: '카툰·예능' },
]
export const CAPTION_BACK_CHOICES: Choice<number>[] = [
  { value: 0, label: '없음' }, { value: 50, label: '연하게' }, { value: 75, label: '보통' }, { value: 100, label: '진하게' },
]
export const CAPTION_PLACE_CHOICES: Choice<CaptionPlace>[] = [{ value: 'bottom', label: '아래' }, { value: 'speaker', label: '말하는 사람 옆' }]
const labelOf = <T,>(choices: Choice<T>[], value: T) => choices.find((choice) => choice.value === value)?.label ?? ''

// 하나만 고르는 목록. 화살표 키로 옮기는 것은 라디오 버튼이 맡는다.
export function Choices<T extends string | number>({ name, legend, choices, value, onChange }: {
  name: string
  legend: string
  choices: Choice<T>[]
  value: T
  onChange: (value: T) => void
}) {
  return (
    <fieldset className="radio-list">
      <legend>{legend}</legend>
      {choices.map((choice) => (
        <label key={choice.value}>
          <input type="radio" name={name} checked={choice.value === value} onChange={() => onChange(choice.value)} />
          <Icon name="check" /><span>{choice.label}</span>
        </label>
      ))}
    </fieldset>
  )
}

type View = 'main' | 'captions' | 'style' | 'rate' | 'sleep' | 'quality'

// 톱니바퀴를 누르면 플레이어 안에 열리는 설정. 자막 모양은 바꾸는 대로 영상 위의 자막에 바로 보인다.
export default function PlayerSettings({ player, live, captionsOn, hasCaptions, places = 'none', soundOnly = false, descriptionOn, onToggleDescription, tracks, onShortcuts, onLook, onClose }: {
  player: Player
  live: boolean
  captionsOn: boolean
  hasCaptions: boolean
  places?: 'found' | 'finding' | 'none' // 자막에 말하는 사람의 자리가 있는지, 서버가 아직 찾는 중인지
  soundOnly?: boolean // 소리 자막만 있는 방송이면 고를 것이 '끄기'와 '소리만'이다
  descriptionOn: boolean
  onToggleDescription: (() => void) | undefined // 해설이 없는 영상이면 undefined
  tracks?: Video['tracks'] // 자막과 해설을 어디까지 만들었는지. 라이브에는 없다
  onShortcuts?: () => void // [키보드 단축키] 창을 연다. 휴대폰에서는 없다
  onLook?: () => void // [자막 옵션] 창을 연다. 자막이 없는 방송에는 없다
  onClose: () => void
}) {
  const { support, change, toggle } = useSupport()
  const rate = usePlayerState(player, (state) => state.rate)
  const qualities = usePlayerState(player, (state) => state.qualities)
  const quality = usePlayerState(player, (state) => state.quality)
  const timer = sleep.use()
  const sleepNow = SLEEP_CHOICES.find(({ value }) => value === (timer?.minutes ?? 0))!.label
  const qualityName = quality === null ? '자동' : `${quality}p`
  const [view, setView] = useState<View>('main')
  const ref = useRef<HTMLDivElement>(null)
  const from = useRef<View>('main') // 돌아왔을 때 초점을 둘 줄

  // 화면이 바뀌면 누른 버튼이 사라지므로 새로 나온 것으로 초점을 옮긴다
  useEffect(() => {
    const panel = ref.current!
    const next = view === 'main'
      ? panel.querySelector<HTMLElement>(`[data-view="${from.current}"]`) ?? panel.querySelector<HTMLElement>('button')
      : panel.querySelector<HTMLElement>('input[type=range], input:checked') ?? panel.querySelector<HTMLElement>('button')
    from.current = view
    next?.focus()
  }, [view])

  const kind = useCaptionKind(player)
  const captions = !captionsOn ? 'off' : soundOnly ? 'sound' : kind
  const choices = soundOnly ? CAPTION_CHOICES.filter(({ value }) => value === 'off' || value === 'sound') : CAPTION_CHOICES
  // 자막 종류와 켜고 끄기는 이 영상을 보는 동안만 바꾼다. 자막 모양(크기, 색, 배경)은 다음 영상에도 이어지도록 저장한다.
  function chooseCaptions(value: 'off' | CaptionKind) {
    if (value !== 'off') setCaptionKind(player, value)
    player.setCaptions(value !== 'off')
  }

  const row = (to: View, label: string, now: string, disabled = false) => (
    <button type="button" data-view={to} className="settings-row" disabled={disabled} onClick={() => setView(to)}>
      <span>{label}</span><small>{now}</small><Icon name="right" />
    </button>
  )
  const onOff = (label: string, on: boolean, onChange: () => void, disabled = false) => (
    <button type="button" role="switch" aria-checked={on} className="settings-row" disabled={disabled} onClick={onChange}>
      <span>{label}</span><span className="mini-switch" aria-hidden="true" />
    </button>
  )
  // 자막에서 바로 켜고 끄는 것. 켜도 바뀌는 것이 없을 때는 스위치 대신 까닭을 보여 준다(#320)
  const quick = (label: string, on: boolean, onChange: () => void, why: string | false) => (!why ? onOff(label, on, onChange) : (
    <button type="button" className="settings-row" aria-disabled="true"><span>{label}</span><small>{why}</small></button>
  ))
  const look = support.captionLook
  const beside = support.captionPlace === 'speaker'
  const noPlace = { found: false, finding: '얼굴 찾는 중', none: '얼굴 못 찾음' } as const
  // 아직 고를 수 없는 줄. 까닭을 함께 보여 주고, 초점이 가면 읽히도록 disabled 대신 aria-disabled를 쓴다(#320)
  const waiting = (name: TrackName, label: string) => {
    const progress = tracks && progressOf(name, tracks[name])
    if (!progress) return null
    return (
      <>
        <button type="button" className="settings-row" aria-disabled="true" aria-describedby={`waiting-${name}`}><span>{label}</span><small aria-hidden="true">{progress.short}</small></button>
        <p id={`waiting-${name}`} className="settings-note">{progress.text}</p>
      </>
    )
  }
  const page = (title: string, content: ReactNode) => (
    <>
      <button type="button" className="settings-back" onClick={() => setView('main')}><Icon name="left" />{title}<span className="sr-only">, 설정으로 돌아가기</span></button>
      {content}
    </>
  )

  return (
    <div ref={ref} className="player-settings" role="group" aria-label="자막과 재생 설정">
      {view === 'main' && (
        <>
          {(!hasCaptions && waiting('captions', '자막')) || row('captions', '자막', hasCaptions ? labelOf(CAPTION_CHOICES, captions) : '없음', !hasCaptions)}
          {row('style', '자막 모양', String(support.captionSize), !hasCaptions)}
          {/* [자막 옵션]의 [음악]과 설정 화면의 [대사 자리]와 같은 값이다. 거기까지 들어가야 보여서 여기에도 둔다 */}
          {hasCaptions && quick('음악 표시', look.music, () => change({ captionLook: { ...look, music: !look.music } }), captions === 'off' ? '자막 꺼짐' : captions === 'speech' && '소리 자막 꺼짐')}
          {hasCaptions && !live && quick('대사를 말하는 사람 옆에', beside, () => change({ captionPlace: beside ? 'bottom' : 'speaker' }), captions === 'off' ? '자막 꺼짐' : captions === 'sound' ? '대사 꺼짐' : noPlace[places])}
          {(!onToggleDescription && waiting('description', '해설')) || onOff('해설', descriptionOn, () => onToggleDescription?.(), !onToggleDescription)}
          {!live && !support.visual && row('sleep', '취침 타이머', sleepNow)}
          {!live && row('rate', '재생 속도', rateName(rate))}
          {!live && !support.visual && row('quality', '화질', qualityName, qualities.length === 0)}
          {!live && onOff('자동재생', support.autoplay, () => toggle('autoplay'))}
          {/* 단축키는 버튼마다 읽지 않으므로, 플레이어 안에서도 찾을 수 있게 둔다(플레이어 안에서 ?를 눌러도 열린다) */}
          {onShortcuts && <button type="button" className="settings-row" onClick={onShortcuts}><span>키보드 단축키</span><small>?</small></button>}
          <button type="button" className="settings-row settings-close" onClick={onClose}><span>닫기</span></button>
        </>
      )}
      {view === 'captions' && page('자막', (
        <>
          <Choices name="player-captions" legend="자막" choices={choices} value={captions} onChange={chooseCaptions} />
          {!live && onOff('화면을 떠나면 멈추기', support.pauseAway, () => toggle('pauseAway'))}
        </>
      ))}
      {view === 'rate' && page('재생 속도', <Choices name="player-rate" legend="재생 속도" choices={RATES.map((value) => ({ value, label: rateName(value) }))} value={rate} onChange={player.setRate} />)}
      {view === 'sleep' && page('취침 타이머', <Choices name="player-sleep" legend="취침 타이머" choices={SLEEP_CHOICES} value={timer?.minutes ?? 0} onChange={setSleep} />)}
      {view === 'quality' && page('화질', <Choices name="player-quality" legend="화질" choices={[...qualities.map((value) => ({ value, label: `${value}p${value >= 720 ? ' HD' : ''}` })), { value: 0, label: '자동' }]} value={quality ?? 0} onChange={(value) => player.setQuality(value || null)} />)}
      {view === 'style' && page('자막 모양', (
        <>
          {onLook && <button type="button" className="settings-row" onClick={onLook}><span>자막 옵션</span><small>{styleNameOf(support.captionLook)}</small><Icon name="right" /></button>}
          <p className="settings-label" aria-hidden="true">글자 크기</p>
          <CaptionSize />
          <Choices name="player-font" legend="글꼴" choices={CAPTION_FONT_CHOICES} value={support.captionFont} onChange={(captionFont) => change({ captionFont })} />
          <Choices name="player-color" legend="글자색" choices={CAPTION_COLOR_CHOICES} value={support.captionColor} onChange={(captionColor) => change({ captionColor })} />
          <Choices name="player-back" legend="배경 진하기" choices={CAPTION_BACK_CHOICES} value={support.captionBack} onChange={(captionBack) => change({ captionBack })} />
        </>
      ))}
    </div>
  )
}

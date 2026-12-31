import { memo, useEffect, useMemo, useState, type CSSProperties, type ReactNode } from 'react'
import Modal from '../../a11y/Modal'
import { showsSounds, showsSpeech, useSupport } from '../../a11y/support'
import { forgetCaptionKinds } from '../player/captionKind'
import type { Clock } from '../player/followPlayer'
import { CAPTION_COLORS, captionFontOf } from '../player/captionStyle'
import CaptionLine from './CaptionLine'
import { FIRST_LOOK, FIT, lineLookOf, MIX_PARTS, mixFrom, partsOf, PRESETS, SOUNDS, soundLookOf, swatches, WAYS, withSound, type Amp, type CaptionLook, type Mix, type SoundId, type Way } from './look'
import type { Cue } from './types'

const REST = 400 // 한 바퀴가 끝나고 다시 시작하기 전에 쉬는 시간(ms)
const TURN = 3000 // 프리셋 칸이 다음 소리로 넘어가는 시간(ms)
const DEMO = (['laugh', 'scream', 'siren'] as const).map((id) => SOUNDS.find((one) => one.id === id)!.sample)
const DOTS: SoundId[] = ['laugh', 'honk', 'fire', 'scream', 'flow', 'phone'] // 색 칸에 보여 줄 소리
const SAID: Cue = { id: 0, startMs: 0, endMs: 1, cueType: 'dialogue', text: '거기 누구 있어요?', speaker: null }

const never = () => () => {}
// 본보기는 진짜 자막과 같은 부품으로 그린다. 영상 대신 저절로 되풀이되는 시계를 준다
function Sample({ cue, look, still, said = false }: { cue: Cue; look: CaptionLook; still: boolean; said?: boolean }) {
  const bare = useSupport().support.captionBack === 0
  const rest = partsOf(look).move === 'film' ? 0 : REST // 영화는 끝에서 사라지므로 쉬면 칸이 비어 보인다
  const clock = useMemo<Clock>(() => {
    const from = performance.now()
    return { getCurrentMs: () => (performance.now() - from) % (cue.endMs + rest), getState: () => ({ paused: still }), on: never }
  }, [cue, still, rest])
  const line = { player: clock, look, still, letterByLetter: false, withSpeaker: false }
  return (
    <span className="look-scene" aria-hidden="true">
      <span className={bare ? 'captions bare' : 'captions'}>
        <CaptionLine key={cue.text} cue={cue} {...line} />{/* 소리가 바뀌면 새로 그린다. 앞 소리의 움직임이 글자에 남지 않게 하려는 것이다 */}
        {said && <CaptionLine cue={SAID} {...line} />}
      </span>
    </span>
  )
}
const Preview = memo(Sample)

function Group({ title, children, className = 'look-chips' }: { title: string; children: ReactNode; className?: string }) {
  return <div className={className} role="group" aria-label={title}>{children}</div>
}

// 자막 옵션 창. 바꾸면 바로 적용되고 이 기기에 저장된다(support.tsx)
export default function LookDialog({ onClose }: { onClose: () => void }) {
  const { support, change, setCaptions, lessMotion } = useSupport()
  const look = support.captionLook
  const [id, setId] = useState<SoundId>('laugh') // 고른 소리
  const [every, setEvery] = useState(false) // 다른 움직임도 보는 중인지
  // 움직임을 줄인 사람에게는 멈춘 채로 열고, 눌렀을 때만 움직인다
  const [stopped, setStopped] = useState(lessMotion)
  const [turn, setTurn] = useState(0)
  useEffect(() => {
    if (stopped) return
    const timer = setInterval(() => setTurn((old) => (old + 1) % DEMO.length), TURN)
    return () => clearInterval(timer)
  }, [stopped])

  const save = (changes: Partial<CaptionLook>) => change({ captionLook: { ...look, ...changes } })
  const sound = SOUNDS.find((one) => one.id === id)!
  const mine = soundLookOf(look, id)
  const setSound = (changes: Partial<typeof mine> | null) => change({ captionLook: withSound(look, id, changes) })

  const speech = support.captions && showsSpeech(support.captionKind)
  const sounds = support.captions && showsSounds(support.captionKind)
  function setKind(withSpeech: boolean, withSounds: boolean) {
    setCaptions(withSpeech && withSounds ? 'all' : withSpeech ? 'speech' : withSounds ? 'sound' : null)
    forgetCaptionKinds()
  }

  // 커스텀 칸은 아직 만들지 않았으면 섞은 본보기를 보인다
  const custom = useMemo<CaptionLook>(() => ({ ...FIRST_LOOK, style: 'mix', mix: look.mix ?? { color: 'neon', face: 'show', back: 'basic', move: 'toon' } }), [look.mix])
  const cards = useMemo(() => PRESETS.map(({ id: style, ...rest }) => ({ style, ...rest, look: { ...FIRST_LOOK, style } })), [])
  const card = (style: CaptionLook['style'], name: string, note: string, shown: CaptionLook) => (
    <button key={style} type="button" className="look-card" aria-pressed={look.style === style} onClick={() => save({ style, ...(style === 'mix' && !look.mix && { mix: mixFrom(look.style as Mix['move']) }) })}>
      <Preview cue={DEMO[turn]} look={shown} still={stopped} said />
      <b>{name}</b><small>{note}</small>
    </button>
  )

  const own = FIT[id]
  const rest = WAYS.filter(({ value }) => !own.some((one) => one.value === value) && (every || mine.how === value))
  const ways: { value: Way | ''; label: string }[] = [{ value: '', label: look.style === 'basic' ? '기본값' : '프리셋대로' }, ...own, { value: 'none', label: '움직이지 않기' }, ...rest]
  const toneOf = (one: SoundId, from = look) => lineLookOf(from, SOUNDS.find((item) => item.id === one)!.sample, false)
  const paint = (one: SoundId) => (one === 'siren' ? 'linear-gradient(90deg, #ff5050 50%, #4da3ff 50%)' : toneOf(one).tone)
  const hidden = SOUNDS.filter((one) => !soundLookOf(look, one.id).show).length

  const style = {
    '--caption-color': CAPTION_COLORS[support.captionColor],
    '--caption-font': captionFontOf(support.captionFont),
    '--caption-back': `rgb(8 8 8 / ${support.captionBack}%)`,
  } as CSSProperties

  return (
    <Modal title="자막 옵션" onClose={onClose}>
      {(close) => (
        <div className="look-options" style={style}>
          <div className="look-head">
            <p className="hint">바꾸면 바로 적용되고 이 기기에 저장됩니다.</p>
            <button type="button" className="button" onClick={() => setStopped(!stopped)}>{stopped ? '움직임 보기' : '움직임 멈추기'}</button>
          </div>
          {lessMotion && <p className="look-note">움직임 줄이기가 켜져 있어서, 영상에서는 자막이 움직이지 않습니다. 색과 모양은 그대로 바뀝니다.</p>}
          {support.highContrast && <p className="look-note">고대비를 켠 동안에는 프리셋의 색과 모양 대신 고대비 자막이 나옵니다.</p>}

          <h3>프리셋</h3>
          <Group title="프리셋" className="look-cards">
            {cards.map((one) => card(one.style, one.name, one.note, one.look))}
            {card('mix', '커스텀', '프리셋을 섞어서 만들기', custom)}
          </Group>

          {look.style === 'mix' && look.mix && (
            <section className="look-box" aria-label="커스텀">
              <div className="look-head"><h3>커스텀</h3><button type="button" className="button" onClick={() => save({ mix: mixFrom('basic') })}>커스텀 처음으로</button></div>
              <p className="hint">프리셋에서 마음에 드는 부분만 골라 섞습니다. 본보기는 아래에서 고른 소리입니다.</p>
              <div className="look-parts">
                {MIX_PARTS.map(({ part, name, choices }) => (
                  <div key={part}>
                    <h4>{name}</h4>
                    {part === 'color' && id === 'siren' && <p className="hint">사이렌은 어느 색을 골라도 빨강과 파랑입니다. 다른 소리의 색만 바뀝니다.</p>}
                    {part === 'move' && mine.how !== '' && <p className="hint">{sound.name}에는 따로 고른 움직임이 있어서, 여기서 골라도 그 움직임으로 나옵니다.</p>}
                    {part === 'move' && look.amp === 0 && <p className="hint">모든 소리의 세기가 [끄기]라서 멈춰 있습니다.</p>}
                    <Group title={name} className="look-ways">
                      {choices.map(({ value, label }) => {
                        const mixed: CaptionLook = { ...look, mix: { ...look.mix!, [part]: value } }
                        const shown = part === 'move' ? withSound(mixed, id, { how: '' }) : mixed // 이 소리에 따로 고른 움직임이 있으면 칸마다 똑같아진다
                        return (
                          <Choice key={value} label={label} on={look.mix![part] === value} cue={sound.sample} look={shown} still={stopped} onPick={() => save({ mix: mixed.mix })}>
                            {part === 'color' && <span className="look-dots" aria-hidden="true">{DOTS.map((one) => <i key={one} style={{ background: toneOf(one, mixed).tone }} />)}</span>}
                          </Choice>
                        )
                      })}
                    </Group>
                  </div>
                ))}
              </div>
            </section>
          )}

          <div className="look-columns">
            <div>
              <h3>보일 것</h3>
              <Group title="보일 것">
                <Chip on={speech} onClick={() => setKind(!speech, sounds)}>대사</Chip>
                <Chip on={sounds} onClick={() => setKind(speech, !sounds)}>소리</Chip>
                <Chip on={look.music} disabled={!sounds} onClick={() => save({ music: !look.music })}>음악</Chip>
                <Chip on={look.fly} disabled={!sounds} onClick={() => save({ fly: !look.fly })}>화면에서 튀어나오는 글자</Chip>
              </Group>
              <h3>소리마다 바꾸기</h3>
              <Group title="소리">
                {SOUNDS.map((one) => {
                  const { show } = soundLookOf(look, one.id)
                  return (
                    <Chip key={one.id} on={one.id === id} off={!show} onClick={() => setId(one.id)}>
                      <i className="look-dot" aria-hidden="true" style={{ background: paint(one.id) }} />{one.name}
                      {!show ? <small>숨김</small> : look.sounds[one.id] && <small>바꿈</small>}
                    </Chip>
                  )
                })}
              </Group>
              <p className="hint" role="status">바꾼 소리 {Object.keys(look.sounds).length}개, 숨긴 소리 {hidden}개</p>
              <button type="button" className="button" onClick={() => { change({ captionLook: FIRST_LOOK }); setId('laugh'); setEvery(false) }}>모두 처음으로</button>
            </div>

            <section className="look-box" aria-label="고른 소리">
              <div className="look-head">
                <h3>{sound.name}</h3>
                <button type="button" className="button" onClick={() => setSound({ show: !mine.show })}>{mine.show ? '이 소리 숨기기' : '이 소리 다시 보기'}</button>
                <button type="button" className="button" disabled={!look.sounds[id]} onClick={() => setSound(null)}>처음으로</button>
              </div>
              {!mine.show && <p className="look-note">숨긴 소리라 영상에 나오지 않습니다.</p>}
              {!sounds && <p className="look-note">설정에 소리 자막이 꺼져 있습니다. [보일 것]에서 [소리]를 켜면 다른 영상에서도 나옵니다.</p>}
              <div className={mine.show ? 'look-big' : 'look-big gone'}><Preview cue={sound.sample} look={look} still={stopped} said /></div>

              <h4>움직임</h4>
              <Group title="움직임" className="look-ways">
                {ways.map(({ value, label }) => (
                  <Choice key={value} label={label} on={mine.how === value} cue={sound.sample} look={withSound(look, id, { how: value })} still={stopped} onPick={() => setSound({ how: value })} />
                ))}
              </Group>
              <button type="button" className="button" aria-expanded={every} onClick={() => setEvery(!every)}>다른 움직임도 보기</button>

              <h4>세기</h4>
              <div className="look-row"><span>이 소리</span>
                <Group title="이 소리의 세기">
                  {([[1, '많이'], [0.5, '조금']] as const).map(([value, label]) => <Chip key={value} on={mine.amp === value} disabled={mine.how === 'none' || look.amp === 0} onClick={() => setSound({ amp: value })}>{label}</Chip>)}
                </Group>
              </div>
              <div className="look-row"><span>모든 소리</span>
                <Group title="모든 소리의 세기">
                  {([[1, '많이'], [0.5, '조금'], [0, '끄기']] as [Amp, string][]).map(([value, label]) => <Chip key={value} on={look.amp === value} onClick={() => save({ amp: value })}>{label}</Chip>)}
                </Group>
              </div>

              <h4>색</h4>
              {([['hue', '색감'], ['light', '밝기']] as const).map(([name, label]) => (
                <label key={name} className="look-row"><span>{label}</span>
                  <input type="range" min={-1} max={1} step={0.1} value={mine[name]} onChange={(event) => setSound({ [name]: Number(event.target.value) })} style={{ '--track': `linear-gradient(90deg, ${swatches(look, id, name).join()})` } as CSSProperties} />
                </label>
              ))}
            </section>
          </div>
          <div className="row"><button type="button" className="button primary" onClick={close}>닫기</button></div>
        </div>
      )}
    </Modal>
  )
}

function Chip({ on, off = false, disabled, onClick, children }: { on: boolean; off?: boolean; disabled?: boolean; onClick: () => void; children: ReactNode }) {
  return <button type="button" className={off ? 'look-chip off' : 'look-chip'} aria-pressed={on} disabled={disabled} onClick={onClick}>{children}</button>
}

function Choice({ label, on, cue, look, still, onPick, children }: { label: string; on: boolean; cue: Cue; look: CaptionLook; still: boolean; onPick: () => void; children?: ReactNode }) {
  return <button type="button" className="look-way" aria-pressed={on} onClick={onPick}><Preview cue={cue} look={look} still={still} />{children}<span>{label}</span></button>
}

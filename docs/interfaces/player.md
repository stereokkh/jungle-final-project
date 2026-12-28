# I8. 플레이어 이벤트·명령

- 상태: **초안** (2026-12-24). 공통 명령과 음성 명령에서 쓰는 방법은 준우가 확인했다(12월 24일). 자막과 맞물리는 부분은 정혁이 정했다(12월 24일). **해설과 맞물리는 부분은 건호가, 둘이 함께 움직이는 방법은 건호와 정혁이 정한다.**
- 담당: 상균(공통 명령), 건호(해설과 맞물리는 부분, #80), 정혁(자막과 맞물리는 부분, #81) / 쓰는 사람: 준우(음성 명령, #82·#99)
- 구현: `frontend/src/features/player/` (#75, 12월 24일). 아직 저장소에 없다.
- 시간은 **ms 정수**, 음량은 `0`~`1`로 적는다.

`player`는 영상의 **리모컨**이다. 영상을 다루는 기능은 영상(`<video>`)을 직접 만지지 않고 모두 이 리모컨 하나를 쓴다. 하는 일은 두 가지다.

| 하는 일 | 부르는 이름 | 예 |
| --- | --- | --- |
| 영상에 **시키기** | 명령 | 음성 명령이 "10초 뒤로"를 알아듣고 `player.seekBy(-10_000)`을 부른다. 영상이 10초 전으로 간다 |
| 영상에 생긴 일을 **알려 주기** | 이벤트, 상태 | 시청자가 영상을 멈춘다. `player`가 `pause`를 알리고, 화면의 버튼이 "재생"으로 바뀐다 |

모두가 같은 리모컨을 쓰므로 화면의 버튼과 실제 영상이 어긋나지 않는다.

이름 옆에 "정할 것"이라고 적혀 있으면 아직 약속이 아니다. 아래 "아직 정할 것"에서 정하는 대로 바뀐다.

## 타입

```ts
export interface PlayerState {
  paused: boolean
  waiting: boolean
  failed: boolean
  currentMs: number
  durationMs: number
  volume: number
  muted: boolean
  rate: number
  captionsOn: boolean
  descriptionOn: boolean // 정할 것
}

export interface PlayerEvents {
  play: { currentMs: number }
  pause: { currentMs: number }
  seek: { currentMs: number }
  timeupdate: { currentMs: number }
  ended: { currentMs: number }
  change: PlayerState
}

export interface Player {
  on<K extends keyof PlayerEvents>(name: K, listener: (detail: PlayerEvents[K]) => void): () => void
  getState(): PlayerState
  getCurrentMs(): number

  play(): Promise<boolean>
  pause(): void
  toggle(): void
  seekTo(ms: number): void
  seekBy(ms: number): void
  setVolume(volume: number): void
  changeVolume(amount: number): void
  setMuted(muted: boolean): void
  setRate(rate: number): void
  setDescription(on: boolean): void // 정할 것
  setCaptions(on: boolean): void
}
```

## 받는 방법

시청 화면이 컴포넌트에 `player`를 넘겨준다. 화면을 그릴 때는 상태를, 시각을 맞출 때는 이벤트를 쓴다.

```tsx
import { useEffect } from 'react'
import type { Player } from '../player/types'
import { usePlayerState } from '../player/usePlayerState'

export function Example({ player }: { player: Player }) {
  // 상태가 바뀔 때마다 다시 그린다
  const { paused } = usePlayerState(player)

  // on()이 돌려준 함수를 부르면 그만 듣는다. useEffect가 정리할 때 대신 불러 준다
  useEffect(() => player.on('seek', ({ currentMs }) => console.log(currentMs)), [player])

  return <p>{paused ? '멈춤' : '재생 중'}</p>
}
```

## 이벤트

| 이름 | 언제 | 받는 값 |
| --- | --- | --- |
| `play` | 재생을 시작함 | `{ currentMs }` |
| `pause` | 멈춤. 끝까지 재생했을 때도 `ended`보다 먼저 온다 | `{ currentMs }` |
| `seek` | 다른 위치로 이동을 마침 | `{ currentMs }`, 이동한 뒤의 시각 |
| `timeupdate` | 재생하는 동안 계속. 이동했을 때도 온다 | `{ currentMs }` |
| `ended` | 끝까지 재생함 | `{ currentMs }` |
| `change` | 아래 상태가 하나라도 바뀜 | 상태 전체 |

`timeupdate`의 간격은 브라우저가 정한다. 보통 가장 느릴 때 0.25초에 한 번이고, 기기가 바쁘면 더 늦을 수 있다. 더 촘촘한 시각이 필요하면 `requestAnimationFrame` 안에서 `getCurrentMs()`를 부른다.

## 상태: `getState()`

| 이름 | 형식 | 설명 |
| --- | --- | --- |
| `paused` | 참/거짓 | 멈춰 있는지 |
| `waiting` | 참/거짓 | 영상 데이터를 기다리는 중인지 |
| `failed` | 참/거짓 | 영상을 재생하지 못하는지 |
| `currentMs` | 정수 | 지금 시각 |
| `durationMs` | 정수 | 전체 길이. 아직 모르면 `0` |
| `volume` | 0~1 | 시청자가 정한 음량 |
| `muted` | 참/거짓 | 음소거했는지 |
| `rate` | 숫자 | 재생 속도. 보통 속도는 `1` |
| `captionsOn` | 참/거짓 | 자막 전체가 켜져 있는지 |
| `descriptionOn` **(정할 것)** | 참/거짓 | 음성 해설이 켜져 있는지 |

## 명령

| 명령 | 하는 일 | 음성 명령 (#99) |
| --- | --- | --- |
| `play()` | 재생한다. 브라우저가 막으면 `false`를 돌려준다 | 재생 |
| `pause()` | 멈춘다 | 정지 |
| `toggle()` | 재생과 정지를 바꾼다 | |
| `seekBy(ms)` | 지금 위치에서 이동한다 | 10초 앞으로 `seekBy(10_000)`, 10초 뒤로 `seekBy(-10_000)` |
| `seekTo(ms)` | 정한 시각으로 이동한다 | |
| `changeVolume(amount)` | 지금 음량에서 더하거나 뺀다 | 볼륨 크게 `changeVolume(0.1)`, 볼륨 작게 `changeVolume(-0.1)` |
| `setVolume(volume)` | 음량을 정한다 | |
| `setMuted(muted)` | 음소거를 켜고 끈다 | |
| `setRate(rate)` | 재생 속도를 바꾼다 | |
| `setDescription(on)` **(정할 것)** | 음성 해설을 켜고 끕니다. 켜면 소리2(원본에 해설을 합친 것)로, 끄면 소리1(원본)로 바꿉니다. 바꿔도 보던 곳에서 이어집니다 | 해설 켜기 `setDescription(true)`, 해설 끄기 `setDescription(false)` |
| `setCaptions(on)` | 자막 전체를 켜고 끈다 | |

- "앞으로"는 나중 장면 쪽, "뒤로"는 지난 장면 쪽이다.
- 범위를 벗어난 값은 `player`가 맞춘다. 3초 지점에서 `seekBy(-10_000)`을 부르면 `0`으로 간다.
- 음량을 바꾸면 음소거도 풀린다.

## 자막이 맞물리는 방법 (정혁, #81)

**시각 맞추기**

- 재생하는 동안 `requestAnimationFrame` 안에서 `getCurrentMs()`를 읽고, `startMs <= 지금 < endMs`인 줄을 보여 준다.
- `timeupdate`만 쓰면 0.25초까지 늦을 수 있어, #81의 기준(±300ms)에 여유가 거의 없다.

**멈추거나 이동했을 때**

| 이벤트 | 자막이 하는 일 |
| --- | --- |
| `pause` | 보이던 자막을 그대로 두고 움직임만 멈춘다 |
| `seek` | 이전 자막을 지우고 새 시각의 자막을 바로 보여 준다. 멈춘 상태에서 이동해도 같다. 건너뛴 구간의 `important` 알림 카드는 띄우지 않는다 |

**켜기와 끄기**

- `setCaptions(on)`과 `captionsOn`은 자막 전체를 켜고 끄는 데 쓴다.
- 대사 자막과 효과음 자막을 따로 켜는 것과 자막 크기는 `player`가 아니라 화면 설정에 둔다. `captionsOn`이 켜져 있고 그 종류도 켜져 있을 때만 보여 준다. 배경음악(`bgm`)은 효과음 자막에 넣는다.
- 청각 지원을 켠 사람에게는 처음부터 자막이 보이도록, 시청 화면이 `setCaptions(true)`를 부른다.
- 자막 스타일을 바꾸는 명령은 두지 않는다. 음성 명령에 필요해지면 그때 더한다.

## 아직 정할 것

해설이 플레이어와 어떻게 맞물려 움직이는지는 건호가, 해설과 자막이 함께 움직이는 방법은 건호와 정혁이 정한다. "참고"는 이야기를 시작하기 위한 제안이고 규칙이 아니다. 정하면 이 문서를 고친다.

### 해설 (건호, #80)

| 정할 것 | 참고 |
| --- | --- |
| 영상을 멈추거나 이동했을 때 해설 음성을 어떻게 할지 | **정했습니다 (I2, #202).** 해설이 소리2에 합쳐져 영상과 한 묶음입니다. 멈추거나 이동하면 그 시점의 소리가 그대로 나오므로, 플레이어가 해설 시각을 따로 맞추지 않습니다 |
| 해설과 원본 소리가 겹칠 때 어떻게 줄일지 | **정했습니다 (I2, #202).** 서버가 소리2를 만들 때 덜 중요한 쪽의 소리를 줄여서 합칩니다. 플레이어는 해설에 맞춰 음량을 바꾸지 않습니다. 아이폰은 웹에서 `<video>`의 음량을 바꿀 수 없어, 플레이어에서 줄이면 적용되지 않습니다 |
| 해설을 켜고 끌 때 소리1과 소리2를 어떻게 바꿔 틀지 | **방식은 정했습니다 (I2, #202).** HLS 재생목록 하나에 소리 두 개(소리1 원본, 소리2 원본에 해설을 합친 것)를 담고 플레이어가 고릅니다. 크롬에서 시험 영상으로 재 보니 재생 중에 0.3~0.6초 만에 바뀌었습니다(12월 25일). Safari와 아이폰은 확인이 필요합니다. 재생목록의 모양은 혜성이 정해 I5에 적고, 바꿔 트는 기능은 건호가 #80에서 만듭니다 |
| 해설 문장을 화면에 보여 줄 때 시각을 어떻게 맞출지 | 해설 음성은 소리2에 합쳐져 있어 플레이어가 시작 시각을 맞출 필요가 없습니다. 해설 문장(`text`)을 화면에 보여 줄 때만 `start_ms`부터 `end_ms`까지 보여 주며, ±500ms 기준은 이때 적용합니다. 자막처럼 `requestAnimationFrame` 안에서 `getCurrentMs()`를 읽는 방법을 제안합니다 |
| 해설 켜기·끄기 버튼을 어디에 둘지 | #80에는 해설 폴더에 만든다고 적혀 있다. 플레이어의 버튼 줄에 하나만 두는 방법도 있다 |

### 함께 정할 것 (건호, 정혁)

"정혁의 제안"은 건호가 확인하면 확정한다.

| 정할 것 | 정혁의 제안 |
| --- | --- |
| 해설과 자막이 같이 켜졌을 때 어떻게 움직일지 | 서로 끄지 않고 따로 움직인다. 원본 소리가 줄어도 자막은 그대로다 |
| 해설이 켜져 있을 때 `important` 알림 카드를 스크린 리더로 읽을지 | 화면에만 보여 주고 읽지 않는다. 해설 음성과 겹칠 수 있다 |

## 음성 명령에서 쓰는 방법 (준우, #82·#99)

1. 듣기 시작할 때 `getState().paused`를 기억하고 `pause()`를 부른다. 영상 소리가 마이크에 들어가지 않게 하기 위해서다.
2. 알아들은 말을 위 표의 명령으로 바꿔 부른다.
3. 듣기 전에 재생 중이었고 "정지"가 아니었으면 `play()`로 이어서 재생한다. 검색처럼 다른 화면으로 가는 말이면 이어서 재생하지 않는다.
4. `play()`가 `false`를 돌려주면 시청자에게 재생 버튼을 눌러 달라고 알린다. 브라우저는 시청자가 아직 아무것도 누르지 않은 화면에서 소리가 나는 재생을 막을 수 있다.

## 규칙

1. `<video>`의 `currentTime`, `volume` 등을 직접 바꾸지 않는다.
2. 컴포넌트가 사라질 때 이벤트 듣기를 멈춘다.
3. 자막이나 해설이 없는 영상인지는 `player`가 아니라 I1의 `tracks`로 확인한다.
4. 바뀐 것을 스크린 리더에 알리는 일은 화면이 맡는다. `docs/a11y-rules.md` 5장을 따른다.
5. 이름을 더하는 것은 알리고 바로 하고, 빼거나 바꾸는 것은 그 이름을 쓰는 사람이 승인한 뒤에 한다.

## 여기에 없는 것

- 해설과 자막의 내용과 모양: 해설은 I2, 자막은 I3에서 정한다.
- 라이브에서만 쓰는 명령(실시간으로 이동 등): VOD를 먼저 끝내고 #128에서 더한다.

## 승인 전에 확인할 것

- [ ] 건호: "해설"의 다섯 가지 중 세 가지는 I2(#202)로 정했습니다. 남은 것은 해설 문장의 시각 맞추기, 버튼 위치, Safari·아이폰 확인입니다.
- [x] 정혁: 자막의 세 가지를 정한다. (12월 24일)
- [ ] 건호: "함께 정할 것"에 적은 정혁의 제안을 확인한다.
- [x] 준우: 음성 명령 7가지를 위 표의 명령으로 모두 할 수 있다. 해설 켜기·끄기는 건호가 `setDescription`을 확정하면 된다. (12월 24일)

## 근거

- `timeupdate`의 간격: https://developer.mozilla.org/en-US/docs/Web/API/HTMLMediaElement/timeupdate_event
- 아이폰의 음량 제한: https://developer.apple.com/library/safari/documentation/audiovideo/conceptual/using_html5_audio_video/Device-SpecificConsiderations/Device-SpecificConsiderations.html

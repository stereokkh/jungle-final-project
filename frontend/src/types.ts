// 화면들이 함께 쓰는 타입. 앞의 둘은 팀이 정한 문서를 그대로 옮긴 것이고, 나머지는 화면이 쓰는 모양이다.

// ── I1 영상 정보 (docs/interfaces/video-metadata.md) ─────────────────

/** 해설·자막을 만드는 작업의 상태. 작업을 만들기 전에는 null */
export type TrackStatus = 'queued' | 'processing' | 'done' | 'failed' | null;

/** 영상 분류. 이 8개 가운데 하나만 쓴다 */
export type Category = '드라마' | '다큐' | '뉴스' | '교육' | '예능' | '스포츠' | '연예' | '기타';

export interface VideoTracks {
  description: TrackStatus; // 음성 해설
  captions: TrackStatus; // 자막
}

export interface VideoChannel {
  id: number;
  handle: string;
  name: string;
}

export interface VideoMetadata {
  video_id: string;
  origin: 'upload' | 'collected';
  title: string;
  description: string;
  channel: VideoChannel;
  category: Category;
  tags: string[];
  series_title: string | null;
  episode: number | null;
  status: 'uploading' | 'processing' | 'review' | 'published' | 'failed';
  tracks: VideoTracks;
  view_count: number;
  created_at: string;
  published_at: string | null; // 공개 전이면 null
  duration_ms: number | null; // 공개 전이면 null
  has_audio: boolean | null;
  thumbnail_url: string | null;
  playback_url: string | null;
  reviewed_at: string | null;
  source_url: string | null;
  license: string | null;
  license_url: string | null;
  credit: string | null;
}

/** 목록 카드가 쓰는 영상. I1에서 화면이 쓰는 필드만 골랐고, 가짜 목록에 없는 값이 있어서 생략할 수 있게 했다 */
export type Video = Pick<VideoMetadata, 'video_id' | 'title' | 'channel'> &
  Partial<Pick<VideoMetadata, 'view_count' | 'published_at' | 'duration_ms' | 'tracks' | 'category' | 'description' | 'license_url' | 'credit'>> & {
    // I1에 없는 것
    live?: boolean;
    viewers?: string;
    tone?: string;
    label?: string;
    ai_captions?: boolean; // 자막을 AI가 만들었는지. 제목 앞 "AI 자막" 태그에 쓴다. "AI 자막 없음"·"AI 해설 없음"은 tracks를 본다
  };

/** 영상 올리기 창이 처음에 켜 둘 것. 스튜디오 설정에서 바꾼다 */
export interface UploadDefaults extends AutoAi {
  review: boolean; // 게시 전에 내가 검수하기
}

/** 영상을 올릴 때 AI가 무엇을 만들지 */
export interface AutoAi {
  captions: boolean;
  description: boolean;
}

// ── I3 소리 자막 (docs/interfaces/sound-caption.md) ─────────────────

export type CueType = 'dialogue' | 'sfx' | 'bgm';

export interface CaptionStyle {
  fontKey: string;
  fontScale: number;
}

export interface CaptionKeyframe {
  t: number; // 줄 길이를 기준으로 한 비율. 0 = startMs, 1 = endMs
  x: number;
  y: number;
  scaleX: number;
  scaleY: number;
  opacity: number;
  rotate: number;
}

export interface CaptionWord {
  text: string;
  startMs: number;
  endMs: number;
  fontKey?: string;
}

export interface CaptionCue {
  id: number;
  version: number;
  startMs: number;
  endMs: number;
  layer: number;
  cueType: CueType;
  text: string;
  speaker: string | null;
  style: string;
  important?: boolean;
  urgent?: boolean;
  styleOverride?: Partial<CaptionStyle> & { color?: string };
  motionPreset?: string;
  motion?: { anchor: [number, number]; keyframes: CaptionKeyframe[] };
  words?: CaptionWord[];
}

export interface CaptionTrack {
  schemaVersion: number;
  videoId: string;
  trackId: number;
  version: number;
  aiGenerated: boolean;
  reviewed: boolean;
  credit: string;
  usedFonts: string[];
  styles: { default: CaptionStyle } & Record<string, CaptionStyle>;
  cues: CaptionCue[];
}

/** 시각에 맞춰 보여 줄 자막 줄. 지금 화면이 읽는 I3 필드만 */
export type TimedCue = Omit<CaptionCue, 'version' | 'style' | 'styleOverride' | 'motionPreset' | 'motion' | 'words'>;

/** 지금 쓰는 가짜 트랙. I3 응답에 있는 videoId, usedFonts, styles와 줄의 version, style이 아직 없다 */
export type SampleTrack = Omit<CaptionTrack, 'videoId' | 'usedFonts' | 'styles' | 'cues'> & { cues: TimedCue[] };

/** 자막 한 줄을 그리는 데 필요한 값. 시각이 없는 미리보기와 라이브 자막도 쓴다 */
export type LineCue = Pick<CaptionCue, 'cueType' | 'text'> &
  Partial<Pick<CaptionCue, 'speaker' | 'urgent'>> & { id?: number | string };

// ── 형식이 아직 정해지지 않은 AI 결과 (가짜 데이터의 모양) ──────────

/** 음성 해설 한 줄. 형식은 I2에서 정한다 */
export interface DescribeLine {
  startMs: number;
  endMs: number;
  text: string;
  long: string;
}

export interface LiveSpeechCue {
  cueType: CueType;
  speaker: string | null;
  text: string;
}

/** 대사가 멈춘 구간 */
export interface LivePauseCue {
  cueType: 'pause';
}

export type LiveCue = LiveSpeechCue | LivePauseCue;

export type ReviewKind = 'describe' | CueType;

export interface ReviewItem {
  id: string;
  timeMs: number;
  kind: ReviewKind;
  text: string;
  confidence: number;
  reason?: string;
}

// ── 화면 ─────────────────────────────────────────────────────────

export type Page = 'home' | 'subs' | 'saved' | 'history' | 'settings' | 'search' | 'channel' | 'watch' | 'live' | 'studio-dash' | 'studio-content' | 'studio-review' | 'studio-live' | 'studio-income' | 'studio-stats' | 'studio-settings';

/** 메뉴가 갈 수 있는 곳. 'access'는 화면이 아니라 접근성 설정 창을 연다 */
export type NavTarget = Page | 'access';

export interface NotificationItem {
  id: string;
  video_id?: string; // 누르면 열 영상. 라이브는 라이브 화면으로 간다
  channel: string;
  text: string;
  time: string;
  tone: string;
  live?: boolean;
  unread?: boolean;
}

export interface ChatMessage {
  who: string;
  text: string;
  donate?: boolean;
  host?: boolean;
}

/** 대본 창이 영상의 어느 쪽에 있는지. 'outside'는 영상 밖 오른쪽 여백 */
export type TranscriptSide = 'left' | 'right' | 'outside';

/** 대본 창 배치 메뉴(컨트롤 바 ▭)에서 고른 것 */
export type LayoutCommand =
  | { type: 'place'; value: 'left' | 'right' }
  | { type: 'size'; value: 'small' | 'medium' | 'large' }
  | { type: 'reset' };

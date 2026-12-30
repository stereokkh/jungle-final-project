-- 자막 표. 자막의 모양은 docs/interfaces/sound-caption.md(I3), 만드는 규칙은 ai-job.md(I4)를 따라요.
CREATE TABLE IF NOT EXISTS caption_tracks (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- I3의 trackId
    video_id       text NOT NULL REFERENCES videos (video_id) ON DELETE CASCADE,
    method_version integer NOT NULL CHECK (method_version >= 1), -- 만드는 방법의 버전. job_key의 끝 숫자예요
    version        integer NOT NULL DEFAULT 1 CHECK (version >= 1), -- 내용이 바뀐 횟수(I3의 version)
    reviewed       boolean NOT NULL DEFAULT false,
    is_public      boolean NOT NULL,             -- 시청자에게 보내는 자막
    body           jsonb NOT NULL,               -- credit, usedFonts, styles, cues
    original       jsonb,                        -- 사람이 고치기 전에 AI가 만든 body. 고친 적이 없으면 NULL
    created_at     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (video_id, method_version)
);

-- 시청자에게 보내는 자막은 영상마다 하나예요.
CREATE UNIQUE INDEX IF NOT EXISTS caption_tracks_public ON caption_tracks (video_id) WHERE is_public;

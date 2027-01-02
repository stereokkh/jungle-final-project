-- 영상 정보 표. 필드는 docs/interfaces/video-metadata.md(I1)를 따라요.
CREATE TABLE IF NOT EXISTS channels (
    id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id text UNIQUE,              -- 수집한 채널의 유튜브 ID. 우리 이용자의 채널은 NULL
    handle    text UNIQUE,
    name      text NOT NULL CHECK (btrim(name) <> '')
);

CREATE TABLE IF NOT EXISTS videos (
    video_id           text PRIMARY KEY CHECK (video_id <> ''),
    origin             text NOT NULL CHECK (origin IN ('upload', 'collected')),
    title              text NOT NULL CHECK (btrim(title) <> ''),
    description        text NOT NULL DEFAULT '',
    channel_id         bigint NOT NULL REFERENCES channels (id),
    category           text NOT NULL CHECK (category <> ''),
    tags               text[] NOT NULL DEFAULT '{}',
    series_title       text CHECK (btrim(series_title) <> ''),
    episode            integer CHECK (episode >= 1),
    status             text NOT NULL CHECK (status IN ('uploading', 'processing', 'review', 'published', 'hidden', 'failed')),
    description_status text CHECK (description_status IN ('queued', 'processing', 'done', 'failed')),
    captions_status    text CHECK (captions_status IN ('queued', 'processing', 'done', 'failed')),
    view_count         bigint NOT NULL DEFAULT 0 CHECK (view_count >= 0),
    created_at         timestamptz NOT NULL DEFAULT now(),
    published_at       timestamptz,
    duration_ms        integer CHECK (duration_ms > 0),
    has_audio          boolean,
    thumbnail_url      text,
    playback_url       text,
    reviewed_at        timestamptz,
    source_url         text UNIQUE,
    license            text,
    license_url        text,
    credit             text,
    -- 아래 두 칸은 서버 안에서만 써요. API로 내보내지 않아요.
    raw_key            text,                        -- 원본 파일의 S3 위치
    flags              text[] NOT NULL DEFAULT '{}', -- politics(정치), still(정지 화면)

    CHECK ((series_title IS NULL) = (episode IS NULL)),
    CHECK (origin = 'upload' OR num_nulls(source_url, license, credit) = 0),
    CHECK (status <> 'published'
           OR num_nulls(published_at, duration_ms, has_audio, thumbnail_url, playback_url) = 0)
);

-- 먼저 만든 표에도 hidden(관리자가 공개를 멈춤)을 넣어요.
ALTER TABLE videos DROP CONSTRAINT IF EXISTS videos_status_check;
ALTER TABLE videos ADD CONSTRAINT videos_status_check
    CHECK (status IN ('uploading', 'processing', 'review', 'published', 'hidden', 'failed'));

CREATE INDEX IF NOT EXISTS videos_published ON videos (category, published_at DESC) WHERE status = 'published';
CREATE INDEX IF NOT EXISTS videos_channel ON videos (channel_id);

-- 수집한 채널의 유튜브 프로필. load_channels.py가 넣고, 우리 이용자의 채널은 비어 있어요.
ALTER TABLE channels ADD COLUMN IF NOT EXISTS picture_url text;
-- 소개에는 개인 연락처가 남아 있을 수 있어서 API로 내보내지 않아요.
ALTER TABLE channels ADD COLUMN IF NOT EXISTS about text;
-- 유튜브의 구독자 수예요. 우리 서비스의 구독자는 subscriptions 표에서 세요.
ALTER TABLE channels ADD COLUMN IF NOT EXISTS youtube_subscribers bigint CHECK (youtube_subscribers >= 0);
-- 위 세 칸을 유튜브에서 받은 날. 약관에 따라 30일 안에 새로 받아요.
ALTER TABLE channels ADD COLUMN IF NOT EXISTS youtube_fetched_on date;

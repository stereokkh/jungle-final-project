-- 라이브 방송과 채팅 표. 규칙은 docs/interfaces/live-chat.md를 따라요.
-- live_id는 재생 주소(hls/live/{live_id}/)와 송출 이름에 그대로 들어가요.
CREATE TABLE IF NOT EXISTS lives (
    live_id     text PRIMARY KEY CHECK (live_id ~ '^[A-Za-z0-9_-]{1,64}$'),
    title       text NOT NULL CHECK (btrim(title) <> ''),
    description text NOT NULL DEFAULT '',
    channel_id  bigint NOT NULL REFERENCES channels (id),
    category    text NOT NULL CHECK (category <> ''),
    started_at  timestamptz NOT NULL DEFAULT now(),
    ended_at    timestamptz -- 비어 있으면 방송 중
);

CREATE TABLE IF NOT EXISTS live_chats (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    live_id    text NOT NULL REFERENCES lives (live_id) ON DELETE CASCADE,
    user_id    bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    text       text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- 후원이면 금액(원), 보통 채팅이면 비어 있어요. 실제 결제는 없어요. 글은 후원일 때만 비울 수 있어요.
ALTER TABLE live_chats DROP CONSTRAINT IF EXISTS live_chats_text_check;
ALTER TABLE live_chats ADD COLUMN IF NOT EXISTS amount integer
    CHECK (amount > 0) CHECK (amount IS NOT NULL OR btrim(text) <> '');

CREATE INDEX IF NOT EXISTS live_chats_live ON live_chats (live_id, id DESC);
CREATE INDEX IF NOT EXISTS live_chats_user ON live_chats (user_id);

-- 채널마다 하나인 송출 키와 방송 설정. 키는 주인만 볼 수 있고 다른 API와 기록에는 넣지 않아요.
CREATE TABLE IF NOT EXISTS live_settings (
    channel_id  bigint PRIMARY KEY REFERENCES channels (id) ON DELETE CASCADE,
    stream_key  text NOT NULL UNIQUE,
    title       text NOT NULL CHECK (btrim(title) <> ''),
    description text NOT NULL DEFAULT '',
    category    text NOT NULL DEFAULT '기타' CHECK (category <> '')
);

-- 재생목록이 처음 나온 시각. 비어 있으면 아직 볼 수 없어서 목록에 넣지 않아요.
ALTER TABLE lives ADD COLUMN IF NOT EXISTS shown_at timestamptz DEFAULT now();
-- 라이브 서버가 30초마다 고쳐요. 직접 넣은 방송은 비어 있고, 저절로 끝나지 않아요.
ALTER TABLE lives ADD COLUMN IF NOT EXISTS last_seen_at timestamptz;
CREATE INDEX IF NOT EXISTS lives_channel ON lives (channel_id);

-- 다시보기. 방송이 끝나면 replay_pending이 true가 되고, 영상으로 옮기고 나면 false가 돼요.
ALTER TABLE live_settings ADD COLUMN IF NOT EXISTS save_replay boolean NOT NULL DEFAULT true;
ALTER TABLE lives ADD COLUMN IF NOT EXISTS replay_pending boolean NOT NULL DEFAULT false;

-- 해설을 만들 때 화면에서 살필 곳. 모양은 detection.py에 있어요. 비어 있으면 정하지 않은 거예요.
ALTER TABLE live_settings ADD COLUMN IF NOT EXISTS detection jsonb;

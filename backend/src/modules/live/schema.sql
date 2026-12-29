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

-- 별풍선(후원)이면 쓴 포인트, 보통 채팅이면 비어 있어요. 글은 후원일 때만 비울 수 있어요.
ALTER TABLE live_chats DROP CONSTRAINT IF EXISTS live_chats_text_check;
ALTER TABLE live_chats ADD COLUMN IF NOT EXISTS amount integer
    CHECK (amount > 0) CHECK (amount IS NOT NULL OR btrim(text) <> '');

-- 가상 포인트. 이미 있던 이용자도 처음 100,000포인트를 받아요.
ALTER TABLE users ADD COLUMN IF NOT EXISTS points integer NOT NULL DEFAULT 100000
    CHECK (points >= 0);

CREATE INDEX IF NOT EXISTS live_chats_live ON live_chats (live_id, id DESC);
CREATE INDEX IF NOT EXISTS live_chats_user ON live_chats (user_id);

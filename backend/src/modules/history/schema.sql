-- 시청 기록 표. 이용자와 영상마다 마지막으로 본 위치 한 줄만 둬요.
CREATE TABLE IF NOT EXISTS watch_history (
    user_id     bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    video_id    text NOT NULL REFERENCES videos (video_id) ON DELETE CASCADE,
    position_ms integer NOT NULL CHECK (position_ms >= 0),
    watched_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, video_id)
);

CREATE INDEX IF NOT EXISTS watch_history_recent ON watch_history (user_id, watched_at DESC);

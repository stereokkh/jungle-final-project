-- 조회수, 좋아요, 구독 표. 규칙은 docs/interfaces/community.md를 따라요.
-- 조회수를 하루 한 번만 올리려고, 마지막으로 센 때를 남겨요. viewer_id는 브라우저가 만든 임의의 값이에요.
CREATE TABLE IF NOT EXISTS video_views (
    video_id   text NOT NULL REFERENCES videos (video_id) ON DELETE CASCADE,
    viewer_id  uuid NOT NULL,
    counted_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (video_id, viewer_id)
);

CREATE TABLE IF NOT EXISTS video_votes (
    video_id text NOT NULL REFERENCES videos (video_id) ON DELETE CASCADE,
    user_id  bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    vote     text NOT NULL CHECK (vote IN ('like', 'dislike')),
    PRIMARY KEY (video_id, user_id)
);

CREATE TABLE IF NOT EXISTS subscriptions (
    channel_id    bigint NOT NULL REFERENCES channels (id) ON DELETE CASCADE,
    user_id       bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    subscribed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (channel_id, user_id)
);

-- 이용자를 지울 때와 내 구독 목록을 찾을 때 써요.
CREATE INDEX IF NOT EXISTS video_votes_user ON video_votes (user_id);
CREATE INDEX IF NOT EXISTS subscriptions_user ON subscriptions (user_id, subscribed_at DESC);

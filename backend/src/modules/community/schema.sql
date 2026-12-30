-- 조회수, 좋아요, 구독, 댓글 표. 규칙은 docs/interfaces/community.md를 따라요.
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

-- 답글은 parent_id가 있는 댓글이에요. 댓글을 지우면 답글도 함께 지워져요.
CREATE TABLE IF NOT EXISTS comments (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    video_id   text NOT NULL REFERENCES videos (video_id) ON DELETE CASCADE,
    user_id    bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    parent_id  bigint REFERENCES comments (id) ON DELETE CASCADE,
    text       text NOT NULL CHECK (btrim(text) <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    edited_at  timestamptz
);

CREATE TABLE IF NOT EXISTS comment_votes (
    comment_id bigint NOT NULL REFERENCES comments (id) ON DELETE CASCADE,
    user_id    bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    vote       text NOT NULL CHECK (vote IN ('like', 'dislike')),
    PRIMARY KEY (comment_id, user_id)
);

-- 이용자를 지울 때와 내 구독 목록, 영상의 댓글과 답글을 찾을 때 써요.
CREATE INDEX IF NOT EXISTS video_votes_user ON video_votes (user_id);
CREATE INDEX IF NOT EXISTS subscriptions_user ON subscriptions (user_id, subscribed_at DESC);
CREATE INDEX IF NOT EXISTS comments_video ON comments (video_id, id DESC);
CREATE INDEX IF NOT EXISTS comments_user ON comments (user_id);
CREATE INDEX IF NOT EXISTS comments_parent ON comments (parent_id);
CREATE INDEX IF NOT EXISTS comment_votes_user ON comment_votes (user_id);

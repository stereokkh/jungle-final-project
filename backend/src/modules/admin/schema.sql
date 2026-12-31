-- 시청자가 보낸 신고. 규칙은 docs/interfaces/admin.md를 따라요.
CREATE TABLE IF NOT EXISTS reports (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    video_id   text NOT NULL REFERENCES videos (video_id) ON DELETE CASCADE,
    user_id    bigint REFERENCES users (id) ON DELETE SET NULL, -- 신고한 사람. 탈퇴하면 비워요
    reason     text NOT NULL CHECK (reason <> ''),
    detail     text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    closed_at  timestamptz -- 비어 있으면 새 신고
);

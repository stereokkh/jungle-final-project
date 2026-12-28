-- AI 처리 작업 목록. 규칙은 docs/interfaces/ai-job.md(I4)를 따라요.
CREATE TABLE IF NOT EXISTS ai_jobs (
    job_key      text GENERATED ALWAYS AS (video_id || ':' || type || ':' || version::text) STORED PRIMARY KEY,
    video_id     text NOT NULL REFERENCES videos (video_id) ON DELETE CASCADE,
    type         text NOT NULL CHECK (type IN ('description', 'captions')),
    version      integer NOT NULL CHECK (version >= 1),
    status       text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'processing', 'done', 'failed')),
    attempts     integer NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 3),
    error        jsonb, -- {code, message}
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(), -- 상태가 마지막으로 바뀐 시각
    -- 아래 두 칸은 서버 안에서만 써요. API로 내보내지 않아요.
    worker_id    text,
    heartbeat_at timestamptz,

    CHECK ((status = 'failed') = (error IS NOT NULL)),
    CHECK ((status = 'processing') = (worker_id IS NOT NULL)),
    CHECK ((status = 'processing') = (heartbeat_at IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS ai_jobs_queued ON ai_jobs (type, updated_at) WHERE status = 'queued';

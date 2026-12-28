-- AI 호출 비용 기록. 필드는 docs/interfaces/ai-cost-log.md(I7)를 따라요.
-- video_id는 일부러 videos와 연결하지 않아요. 영상을 지워도 쓴 돈의 기록은 남아야 해요.
CREATE TABLE IF NOT EXISTS ai_calls (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at          timestamptz NOT NULL DEFAULT now(),
    part                text NOT NULL CHECK (part IN ('description', 'sound', 'voice', 'search')),
    provider            text NOT NULL CHECK (provider <> ''),
    model               text NOT NULL CHECK (model <> ''),
    video_id            text,
    job_key             text,
    unit                text NOT NULL CHECK (unit IN ('token', 'char', 'audio_ms')),
    input_amount        bigint CHECK (input_amount >= 0),
    cached_input_amount bigint NOT NULL DEFAULT 0 CHECK (cached_input_amount >= 0),
    output_amount       bigint CHECK (output_amount >= 0),
    cost_usd            numeric(14, 8) CHECK (cost_usd BETWEEN 0 AND 999999), -- NaN도 막아요
    ok                  boolean NOT NULL DEFAULT true,

    CHECK (cached_input_amount <= input_amount)
);

CREATE INDEX IF NOT EXISTS ai_calls_created ON ai_calls (created_at);

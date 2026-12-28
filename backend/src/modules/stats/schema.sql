-- API 호출 기록. 요청마다 한 줄이 아니라 5분 단위로 모아서 횟수만 세요.
CREATE TABLE IF NOT EXISTS api_stats (
    at     timestamptz NOT NULL, -- 5분 구간의 시작
    route  text NOT NULL,        -- 'GET /videos/{video_id}'처럼 /api/v1과 값을 뺀 주소
    status smallint NOT NULL,
    ms     integer NOT NULL,     -- 걸린 시간의 구간. '이 시간 안에 응답'이라는 뜻
    calls  bigint NOT NULL,
    PRIMARY KEY (at, route, status, ms)
);

-- AWS에서 받은 비용과 전송량. 물어볼 때마다 요금이 붙어서 마지막 답 하나를 저장해 두고 써요.
CREATE TABLE IF NOT EXISTS aws_usage (
    id         boolean PRIMARY KEY DEFAULT true CHECK (id), -- 한 줄만 있어요
    tried_at   timestamptz NOT NULL DEFAULT '-infinity',
    fetched_at timestamptz,
    data       jsonb
);
INSERT INTO aws_usage DEFAULT VALUES ON CONFLICT DO NOTHING;

-- 서버마다 1분에 한 줄. infra/status/agent.py가 적어요.
CREATE TABLE IF NOT EXISTS server_stats (
    server         text NOT NULL CHECK (server IN ('main', 'live')),
    at             timestamptz NOT NULL,
    cpu            smallint NOT NULL, -- cpu, memory, disk는 %
    memory         smallint NOT NULL,
    disk           smallint NOT NULL,
    sent_bytes     bigint NOT NULL,   -- 1분 동안 보내고 받은 양
    received_bytes bigint NOT NULL,
    broadcasts     integer NOT NULL,  -- 받고 있는 방송 수
    booted_at      timestamptz NOT NULL,
    api_ok         boolean,           -- API가 응답하는지. 라이브 서버에는 API가 없어서 NULL
    PRIMARY KEY (server, at)
);

-- 디스코드에 띄운 현황 메시지. 새로 보내지 않고 이 메시지를 계속 고쳐요.
CREATE TABLE IF NOT EXISTS discord_message (
    id         boolean PRIMARY KEY DEFAULT true CHECK (id), -- 한 줄만 있어요
    message_id text NOT NULL
);

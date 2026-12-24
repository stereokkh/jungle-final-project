-- 이용자와 로그인 토큰 표.
CREATE TABLE IF NOT EXISTS users (
    id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account  text NOT NULL UNIQUE,
    name     text NOT NULL,
    is_admin boolean NOT NULL DEFAULT false
);

-- 토큰은 해시만 저장해요. 표가 새어 나가도 그 값으로 로그인할 수 없어요.
CREATE TABLE IF NOT EXISTS tokens (
    token_hash text PRIMARY KEY,
    user_id    bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);

-- 가입 없이 쓰는 체험 계정 5개와 관리자. 관리자는 비밀번호(ADMIN_PASSWORD)가 있어야 로그인해요.
INSERT INTO users (account, name, is_admin) VALUES
    ('demo1', '체험 1', false),
    ('demo2', '체험 2', false),
    ('demo3', '체험 3', false),
    ('demo4', '체험 4', false),
    ('demo5', '체험 5', false),
    ('admin', '관리자', true)
ON CONFLICT (account) DO NOTHING;

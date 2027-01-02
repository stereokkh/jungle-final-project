-- 이용자와 로그인 토큰 표.
CREATE TABLE IF NOT EXISTS users (
    id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account  text NOT NULL UNIQUE,
    name     text NOT NULL,
    is_admin boolean NOT NULL DEFAULT false
);

-- 가입한 사람의 비밀번호. 알아볼 수 없게 바꿔서 저장해요. 체험·관리자·회사 계정은 비어 있어요.
ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash text;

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

-- 회사 로그인을 마치고 돌아온 사람. 토큰을 주거나 1시간이 지나면 지워요.
CREATE TABLE IF NOT EXISTS login_tickets (
    ticket_hash text PRIMARY KEY,
    account     text NOT NULL, -- 회사:계정번호. 예) kakao:123
    name        text NOT NULL,
    expires_at  timestamptz NOT NULL
);

-- 누가 어떤 약관에 언제 동의했는지. 약관 id는 화면의 terms.ts와 같아요.
CREATE TABLE IF NOT EXISTS consents (
    user_id   bigint NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    term      text NOT NULL,
    agreed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, term)
);

-- 가입한 때. 이 칸이 생기기 전에 가입한 사람은 약관에 동의한 때로 채우고, 그것도 없으면 비워 둬요.
ALTER TABLE users ADD COLUMN IF NOT EXISTS created_at timestamptz;
ALTER TABLE users ALTER COLUMN created_at SET DEFAULT now();
UPDATE users SET created_at = (SELECT min(agreed_at) FROM consents WHERE user_id = users.id) WHERE created_at IS NULL;

-- 관리자가 이용을 정지한 때. 비어 있으면 쓰고 있는 계정이에요.
ALTER TABLE users ADD COLUMN IF NOT EXISTS suspended_at timestamptz;
-- 관리자가 고른 정지 사유. 이 칸이 생기기 전에 정지한 계정은 비어 있어요.
ALTER TABLE users ADD COLUMN IF NOT EXISTS suspended_reason text;

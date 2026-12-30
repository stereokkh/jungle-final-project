-- 수집한 채널마다 이용자를 하나씩 만들고 이어요. 여러 번 실행해도 같은 결과예요.
-- 아이디는 유튜브 채널 ID예요. 비밀번호가 없어서 아무도 이 계정으로 로그인할 수 없어요.
INSERT INTO users (account, name)
SELECT source_id, name FROM channels WHERE source_id IS NOT NULL ORDER BY id
ON CONFLICT (account) DO UPDATE SET name = excluded.name;

UPDATE channels c SET user_id = u.id
FROM users u WHERE u.account = c.source_id AND c.user_id IS NULL;

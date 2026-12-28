-- connect-db.sh가 표를 만든 뒤 실행해요. 여러 번 실행해도 돼요.
-- 앱 계정: 자료를 읽고 쓰기만 하고, 표를 지우거나 바꾸지는 못해요.
\getenv app_pw APP_PW
SELECT 'CREATE ROLE audivia_app LOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'audivia_app') \gexec
ALTER ROLE audivia_app PASSWORD :'app_pw';
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO audivia_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO audivia_app;

-- 수집한 영상은 변환이 끝나 재생 주소가 있으면 공개해요. 올린 영상은 올린 사람이 공개해요.
UPDATE videos SET status = 'published', published_at = now()
WHERE origin = 'collected' AND status = 'processing' AND num_nulls(playback_url, thumbnail_url) = 0;

SELECT status || ' ' || count(*) FROM videos GROUP BY status;

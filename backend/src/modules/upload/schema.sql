-- 이용자가 올린 영상에 필요한 칸. users와 videos 표를 만든 뒤에 실행해요.
ALTER TABLE channels ADD COLUMN IF NOT EXISTS user_id bigint UNIQUE REFERENCES users (id);
ALTER TABLE videos ADD COLUMN IF NOT EXISTS convert_job text;  -- MediaConvert 작업 번호. API로 내보내지 않아요
ALTER TABLE videos ADD COLUMN IF NOT EXISTS fail_reason text;  -- 올린 사람에게 보여 줄 실패 까닭
ALTER TABLE videos ADD COLUMN IF NOT EXISTS retried_at timestamptz;  -- 관리자가 변환을 다시 시킨 때

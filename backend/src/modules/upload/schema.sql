-- 이용자가 올린 영상에 필요한 칸. users와 videos 표를 만든 뒤에 실행해요.
ALTER TABLE channels ADD COLUMN IF NOT EXISTS user_id bigint UNIQUE REFERENCES users (id);
ALTER TABLE videos ADD COLUMN IF NOT EXISTS convert_job text;  -- MediaConvert 작업 번호. API로 내보내지 않아요
ALTER TABLE videos ADD COLUMN IF NOT EXISTS fail_reason text;  -- 올린 사람에게 보여 줄 실패 까닭
ALTER TABLE videos ADD COLUMN IF NOT EXISTS retried_at timestamptz;  -- 관리자가 변환을 다시 시킨 때

-- 지운 영상의 기록. 하루 한도에 계속 세요. 안 세면 올리고 지우기를 되풀이해서 변환 비용이 커져요.
CREATE TABLE IF NOT EXISTS deleted_videos (
    channel_id   bigint REFERENCES channels (id) ON DELETE SET NULL,
    created_at   timestamptz NOT NULL,
    converted_at timestamptz, -- 변환하지 않았으면 비어 있어요
    duration_ms  integer
);

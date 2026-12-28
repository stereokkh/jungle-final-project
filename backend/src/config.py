from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # 허용할 화면 주소. 여러 개면 쉼표로 구분해요.
    allowed_origins: str = "http://localhost:5173"
    # PostgreSQL 접속 주소. 비밀번호가 들어 있으니 환경 변수로만 넣어요.
    database_url: str = ""
    # 관리자 비밀번호. 비어 있으면 관리자로 로그인할 수 없어요.
    admin_password: str = ""
    # 로그인, 시청 기록, 관리자 비용 API를 열지 정해요. 배포 값은 deploy.yml에 있어요.
    login_enabled: bool = False
    # 영상 올리기: S3 버킷, 영상 CDN 주소, MediaConvert가 쓸 역할.
    # 비어 있으면 올릴 수 없어요.
    media_bucket: str = ""
    media_url: str = ""
    convert_role: str = ""

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


settings = Settings()

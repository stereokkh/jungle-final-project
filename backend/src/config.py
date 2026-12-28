from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # 허용할 화면 주소. 여러 개면 쉼표로 구분해요.
    allowed_origins: str = "http://localhost:5173"
    # PostgreSQL 접속 주소. 비밀번호가 들어 있으니 환경 변수로만 넣어요.
    database_url: str = ""
    # 음성 도우미가 쓰는 AI(OpenAI 호환 주소). 비어 있으면 AI를 부르지 않아요.
    # 키는 환경 변수로만 넣어요.
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "gpt-6-luna"
    # 관리자 비밀번호. 비어 있으면 관리자로 로그인할 수 없어요.
    admin_password: str = ""
    # 로그인, 시청 기록, 관리자 비용 API를 열지 정해요. 배포 값은 deploy.yml에 있어요.
    login_enabled: bool = False

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


settings = Settings()

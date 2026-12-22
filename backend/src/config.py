from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # 허용할 화면 주소. 여러 개면 쉼표로 구분해요.
    allowed_origins: str = "http://localhost:5173"

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


settings = Settings()

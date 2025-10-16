from pydantic_settings import BaseSettings
from pydantic import Field
from dotenv import load_dotenv

# Load variables from .env into process env
load_dotenv()


class Settings(BaseSettings):
    OPENAI_API_KEY: str | None = Field(default=None)
    GITHUB_TOKEN: str
    GITHUB_USERNAME: str
    APP_SECRET: str

    GITHUB_DEFAULT_BRANCH: str = Field(default="main")
    GITHUB_ORG: str | None = Field(default=None)

    HOST: str = Field(default="0.0.0.0")
    PORT: int = Field(default=8000)

    PAGES_SOURCE: str = Field(default="gh-pages")
    EVALUATION_TIMEOUT_SECONDS: int = Field(default=600)

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()

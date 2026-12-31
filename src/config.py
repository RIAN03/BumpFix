from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict
)

class Settings(BaseSettings):

    # Application Name
    app_name: str = (
        "BumpFix"
    )

    # Current Environment
    environment: str = (
        "development"
    )

    # Api_key
    GEMINI_API_KEY: str
    TAVILY_API_KEY: str

    # Github keys
    github_token: str
    github_link: str

    # Postgre DB
    db_uri: str

    # Package Name
    package_name: str

    # llm_model
    llm_model: str = (
        "demo"
    )

    # load variables
    model_config = SettingsConfigDict(
        env_file=".env"
    )

# Shared settings instance
settings = Settings()

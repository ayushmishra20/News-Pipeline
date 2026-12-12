from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    llm_api_key: str = ""
    llm_model: str = "gemini-2.5-flash"
    data_dir: str = "data"
    request_timeout_seconds: int = 15

    # 2+ RSS/Atom feeds covering tech & startups
    rss_feeds: dict[str, str] = {
        "TechCrunch": "https://techcrunch.com/feed/",
        "Crunchbase News": "https://news.crunchbase.com/feed/",
        "Y Combinator Blog": "https://www.ycombinator.com/blog/rss/",
    }

    # 1+ HTML news/blog page
    html_sources: dict[str, str] = {
        "Hacker News": "https://news.ycombinator.com/",
    }

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()

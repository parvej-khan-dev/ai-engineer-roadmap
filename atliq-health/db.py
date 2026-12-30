from collections.abc import Generator
from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH)


@dataclass(frozen=True)
class DBConfig:
    """PostgreSQL connection settings loaded from environment variables."""

    host: str
    port: int
    dbname: str
    user: str
    password: str

    @classmethod
    def from_env(cls) -> "DBConfig":
        """Build DBConfig from environment variables."""
        user = os.getenv("DB_USER")
        password = os.getenv("DB_PASSWORD")
        if not user or not password:
            raise ValueError("DB_USER and DB_PASSWORD must be set in the environment or .env file.")

        return cls(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "5432")),
            dbname=os.getenv("DB_NAME", "atliqhealth"),
            user=user,
            password=password,
        )


def get_connection(config: DBConfig | None = None) -> psycopg.Connection:
    """Return a PostgreSQL connection with dict_row enabled."""
    cfg = config or DBConfig.from_env()
    return psycopg.connect(
        host=cfg.host,
        port=cfg.port,
        dbname=cfg.dbname,
        user=cfg.user,
        password=cfg.password,
        row_factory=dict_row,
    )


def get_db() -> Generator[psycopg.Connection, None, None]:
    """Yield a PostgreSQL connection scoped to the request lifecycle."""
    with get_connection() as conn:
        yield conn


def init_db(config: DBConfig | None = None) -> DBConfig:
    """Verify the PostgreSQL connection and return the active configuration."""
    cfg = config or DBConfig.from_env()
    with get_connection(cfg) as conn:
        conn.execute("SELECT 1")
    return cfg

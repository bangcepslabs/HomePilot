from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from homepilot.core.config import Settings


def make_engine(settings: Settings) -> Engine:
    if not settings.database_url.startswith("sqlite:"):
        raise ValueError("Phase 1 supports SQLite only")
    connect_args = {"check_same_thread": False, "timeout": 30}
    engine = create_engine(settings.database_url, connect_args=connect_args, pool_pre_ping=True)

    @event.listens_for(engine, "connect")
    def set_sqlite_pragmas(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    return engine


def prepare_sqlite_directory(database_url: str) -> None:
    url = make_url(database_url)
    if url.drivername != "sqlite" or url.database in (None, ":memory:"):
        return
    Path(unquote(url.database)).parent.mkdir(parents=True, exist_ok=True)


def sqlite_file_sizes(database_url: str) -> tuple[int, int]:
    url = make_url(database_url)
    if url.drivername != "sqlite" or url.database in (None, ":memory:"):
        return 0, 0
    database = Path(unquote(url.database))

    def size(path: Path) -> int:
        try:
            return path.stat().st_size
        except OSError:
            return 0

    return size(database), size(database.with_name(database.name + "-wal"))


def database_capacity_state(total_bytes: int, warning_bytes: int, critical_bytes: int) -> str:
    if total_bytes <= 0:
        return "UNKNOWN"
    if total_bytes >= critical_bytes:
        return "CRITICAL"
    if total_bytes >= warning_bytes:
        return "WARNING"
    return "OK"


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def check_database(engine: Engine) -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def get_db(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    with session_factory() as session:
        yield session

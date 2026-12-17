import argparse
import getpass
import re
import sys
from pathlib import Path

from alembic.config import Config
from sqlalchemy import select

from alembic import command
from homepilot.core.auth import hash_password
from homepilot.core.config import get_settings
from homepilot.core.logging import configure_logging
from homepilot.db.database import make_engine, make_session_factory, prepare_sqlite_directory
from homepilot.db.models import Admin, AuthSession

_USERNAME = re.compile(r"^[a-zA-Z0-9_.-]{1,64}$")


def _alembic_config() -> Config:
    root = Path(__file__).resolve().parents[2]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    config.set_main_option("sqlalchemy.url", get_settings().database_url.replace("%", "%%"))
    return config


def _read_password() -> str:
    password = getpass.getpass("새 관리자 암호: ")
    confirmation = getpass.getpass("암호 확인: ")
    if password != confirmation:
        raise ValueError("암호 확인이 일치하지 않습니다")
    if len(password) < 12 or len(password) > 1024:
        raise ValueError("암호는 12자 이상 1024자 이하여야 합니다")
    return password


def bootstrap_admin(username: str) -> None:
    if not _USERNAME.fullmatch(username):
        raise ValueError("사용자명은 영문자, 숫자, 점, 밑줄, 하이픈만 사용할 수 있습니다")
    settings = get_settings()
    prepare_sqlite_directory(settings.database_url)
    command.upgrade(_alembic_config(), "head")
    engine = make_engine(settings)
    try:
        factory = make_session_factory(engine)
        with factory.begin() as session:
            if session.scalar(select(Admin.id).limit(1)) is not None:
                raise ValueError("관리자 계정이 이미 있습니다. reset-password 명령을 사용하세요")
        password = _read_password()
        with factory.begin() as session:
            session.add(Admin(username=username.casefold(), password_hash=hash_password(password)))
    finally:
        engine.dispose()
    print("관리자 계정을 생성했습니다. 로그인 정보는 저장소에 기록되지 않았습니다.")


def reset_password(username: str) -> None:
    prepare_sqlite_directory(get_settings().database_url)
    command.upgrade(_alembic_config(), "head")
    engine = make_engine(get_settings())
    try:
        factory = make_session_factory(engine)
        password = _read_password()
        with factory.begin() as session:
            admin = session.scalar(select(Admin).where(Admin.username == username.casefold()))
            if admin is None:
                raise ValueError("관리자 계정을 찾을 수 없습니다")
            admin.password_hash = hash_password(password)
            for auth_session in session.scalars(
                select(AuthSession).where(AuthSession.admin_id == admin.id)
            ):
                session.delete(auth_session)
    finally:
        engine.dispose()
    print("암호를 변경하고 기존 세션을 폐기했습니다.")


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(prog="homepilot")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("bootstrap-admin", help="최초 관리자 계정을 대화형으로 설정")
    create.add_argument("--username", required=True)
    reset = commands.add_parser("reset-password", help="관리자 암호를 바꾸고 세션을 폐기")
    reset.add_argument("--username", required=True)
    args = parser.parse_args()
    try:
        if args.command == "bootstrap-admin":
            bootstrap_admin(args.username)
        else:
            reset_password(args.username)
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()

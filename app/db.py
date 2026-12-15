import pymysql
from datetime import datetime, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config

ensure_db_url = make_url(config.DATABASE_URL)


def utcnow() -> datetime:
    """统一的 UTC 时间（naive，便于 MySQL DATETIME 存储）。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def ensure_database() -> None:
    """数据库不存在时自动创建，方便首次启动。"""
    if not ensure_db_url.drivername.startswith("mysql"):
        return
    dbname = ensure_db_url.database
    if not dbname:
        return
    password = ensure_db_url.password or ""
    if any(ord(ch) > 127 for ch in password):
        raise RuntimeError(
            "DATABASE_URL 中的 MySQL 密码包含非 ASCII 字符（中文等），"
            "请改成真实的英文/数字密码；若忘记密码可先执行 "
            'mysql -uroot -p你的密码 -e "SELECT VERSION();" 验证。'
        )
    try:
        conn = pymysql.connect(
            host=ensure_db_url.host or "127.0.0.1",
            port=ensure_db_url.port or 3306,
            user=ensure_db_url.username or "root",
            password=password,
            charset="utf8mb4",
        )
    except UnicodeEncodeError as exc:
        raise RuntimeError(
            "数据库连接失败：DATABASE_URL 中的密码无法编码，"
            "请确认 .env 中填写的是真实 MySQL 密码而不是占位文字。"
        ) from exc
    except pymysql.err.OperationalError as exc:
        raise RuntimeError(
            f"数据库连接失败：{exc}。请检查 .env 中的 DATABASE_URL（账号/密码/端口）以及 MySQL 服务是否已启动。"
        ) from exc
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{dbname}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        conn.commit()
    finally:
        conn.close()


engine = create_engine(config.DATABASE_URL, pool_pre_ping=True, pool_recycle=3600)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_fulltext_index() -> None:
    if not ensure_db_url.drivername.startswith("mysql"):
        return
    try:
        with engine.connect() as conn:
            exists = conn.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.STATISTICS "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'chunk' "
                    "AND INDEX_NAME = 'ft_chunk_content'"
                )
            ).scalar()
            if not exists:
                conn.execute(
                    text(
                        "CREATE FULLTEXT INDEX ft_chunk_content ON chunk(content) "
                        "WITH PARSER ngram"
                    )
                )
                conn.commit()
                print("[fulltext index] created ft_chunk_content on chunk(content)")
            else:
                print("[fulltext index] ft_chunk_content already exists")
    except Exception as exc:  # noqa: BLE001
        print(f"[fulltext index] skipped: {exc}")


def ensure_schema() -> None:
    """MySQL 兼容性迁移：补充尚未存在的列与索引。首次部署的数据库可直接使用。"""
    if not ensure_db_url.drivername.startswith("mysql"):
        return
    try:
        with engine.connect() as conn:

            def column_exists(table: str, column: str) -> bool:
                return conn.execute(
                    text(
                        "SELECT COUNT(*) FROM information_schema.COLUMNS "
                        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t AND COLUMN_NAME = :c"
                    ),
                    {"t": table, "c": column},
                ).scalar() == 1

            if not column_exists("chunk", "content_hash"):
                conn.execute(
                    text(
                        "ALTER TABLE chunk "
                        "ADD COLUMN content_hash CHAR(64) NULL AFTER content, "
                        "ADD INDEX idx_chunk_content_hash (content_hash)"
                    )
                )
                conn.commit()
                print("[schema] chunk.content_hash added")

            if not column_exists("chunk", "context"):
                conn.execute(
                    text("ALTER TABLE chunk ADD COLUMN context TEXT NULL AFTER content_hash")
                )
                conn.commit()
                print("[schema] chunk.context added")

            if not column_exists("chat_session", "user_id"):
                conn.execute(
                    text(
                        "ALTER TABLE chat_session "
                        "ADD COLUMN user_id BIGINT NULL AFTER kb_id, "
                        "ADD INDEX idx_chat_session_user_id (user_id)"
                    )
                )
                conn.commit()
                print("[schema] chat_session.user_id added")
    except Exception as exc:  # noqa: BLE001
        print(f"[schema] skipped: {exc}")

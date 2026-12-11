import pymysql
from datetime import datetime, timezone

from sqlalchemy import create_engine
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

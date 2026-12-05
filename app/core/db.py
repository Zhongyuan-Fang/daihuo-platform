"""数据库层 —— 平台的记忆。

用 SQLite：就是一个文件，不用装任何服务。
以后要换 PostgreSQL，只需要改 DB_PATH 那一行和 conn 的创建方式。

表设计思路（先想清楚，后面才不会返工）：

  tenants      客户（一个 MCN 机构 = 一个 tenant）
  users        用户（登录的人，属于某个 tenant，有角色）
  accounts     带货账号（一个 tenant 下面可以有很多账号）
  projects     项目（一次带货企划，绑一个商品 + 一个账号）
  drafts       稿件（一个项目可以生成多版稿子）
  metrics      数据（每篇稿子发布后的阅读/点击/订单/佣金）
  sms_codes    验证码（临时表，5 分钟过期）

为什么要有 tenant 和 account 两层？
因为你的客户是 MCN，一个机构管很多账号。
只看"用户"不够，数据要能按账号拆开看，给运营端做归因。
"""

import os
import sqlite3
from pathlib import Path
from typing import Any, Iterator

# 数据库位置：
# - 默认放在项目下的 data/platform.db（本地开发）
# - 部署到云平台时，把 DB_PATH 指向挂载的持久化磁盘，数据才不会随重启丢失
DB_PATH = Path(
    os.environ.get("DB_PATH")
    or (Path(__file__).resolve().parent.parent.parent / "data" / "platform.db")
)

SCHEMA = """
-- 客户（机构）
CREATE TABLE IF NOT EXISTS tenants (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    plan        TEXT NOT NULL DEFAULT 'free',   -- free / pro
    created_at  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 用户
CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id   INTEGER NOT NULL REFERENCES tenants(id),
    phone       TEXT NOT NULL UNIQUE,
    display_name TEXT,
    role        TEXT NOT NULL DEFAULT 'creator', -- creator / owner / admin
    created_at  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 带货账号
CREATE TABLE IF NOT EXISTS accounts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id   INTEGER NOT NULL REFERENCES tenants(id),
    name        TEXT NOT NULL,
    platform    TEXT NOT NULL DEFAULT 'douyin',  -- douyin / xiaohongshu / shipinhao
    niche       TEXT,                            -- 赛道：家电 / 美妆 / 食品
    created_at  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 项目
CREATE TABLE IF NOT EXISTS projects (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id    INTEGER NOT NULL REFERENCES tenants(id),
    account_id   INTEGER REFERENCES accounts(id),
    product_name TEXT NOT NULL,
    price        REAL,
    audience     TEXT,
    status       TEXT NOT NULL DEFAULT 'draft',
    created_at   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 稿件
CREATE TABLE IF NOT EXISTS drafts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES projects(id),
    title       TEXT,
    body        TEXT,
    persona     TEXT,
    risk        TEXT,          -- 合规风险（JSON）
    created_at  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 数据（稿子发布后的表现）
CREATE TABLE IF NOT EXISTS metrics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id    INTEGER NOT NULL REFERENCES drafts(id),
    reads       INTEGER NOT NULL DEFAULT 0,
    clicks      INTEGER NOT NULL DEFAULT 0,
    orders      INTEGER NOT NULL DEFAULT 0,
    commission  REAL NOT NULL DEFAULT 0,
    recorded_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 验证码（临时）
CREATE TABLE IF NOT EXISTS sms_codes (
    phone       TEXT PRIMARY KEY,
    code        TEXT NOT NULL,
    expires_at  TEXT NOT NULL
);
"""


def get_conn() -> sqlite3.Connection:
    """取一个数据库连接。row_factory 让结果能按列名取值。"""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """建表。可以重复调用，已有的表不会被覆盖。"""
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        _migrate(conn)
    _seed_demo_data()


def _migrate(conn: sqlite3.Connection) -> None:
    """给已经存在的表补字段。

    为什么需要这个？因为 v1 的表已经建好了，
    加字段不能靠改 CREATE TABLE（它对已存在的表不生效）。
    这里用 ALTER TABLE 做增量升级，重复执行安全。
    """
    additions = [
        # 稿件归属到具体用户，方便后台按用户看
        ("drafts", "user_id", "INTEGER"),
        # 记录每次操作，后台能看到"谁用了什么功能"
        ("projects", "user_id", "INTEGER"),
    ]
    for table, col, typ in additions:
        cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        if col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")

    # 操作日志表：记录用户用了哪个能力，什么时候用的
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS activity_log (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER,
            capability TEXT NOT NULL,
            summary    TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );
    """)


def _seed_demo_data() -> None:
    """灌一个演示账号，方便你打开就能看到东西。

    只在数据库为空时执行一次。
    个人版不需要 MCN 那种账号矩阵，所以只建一个用户，不建 accounts。
    """
    with get_conn() as conn:
        exists = conn.execute("SELECT COUNT(*) AS n FROM tenants").fetchone()["n"]
        if exists:
            return

        cur = conn.execute(
            "INSERT INTO tenants (name, plan) VALUES (?, ?)", ("演示空间", "free")
        )
        tenant_id = cur.lastrowid

        conn.execute(
            "INSERT INTO users (tenant_id, phone, display_name, role) VALUES (?, ?, ?, ?)",
            (tenant_id, "13800000000", "演示账号", "creator"),
        )
        user_id = conn.execute("SELECT id FROM users WHERE phone = ?", ("13800000000",)).fetchone()["id"]

        # 灌 3 条演示项目 + 稿件 + 指标。
        # 数字是编的，但比例贴合真实带货场景：CTR 约 6.5%、CVR 约 5%。
        # 目的只有一个——新部署的站一打开不是一片 0，能直接看出页面长什么样。
        demo = [
            ("石头H7 无线吸尘器横评：2699 这一档怎么选", "测评博主", 12000, 940, 52, 138000),
            ("戴森V15：4299 元到底值不值", "理性测评", 8500, 710, 61, 164000),
            ("宠物毛清洁实测：养猫家庭该买哪台", "生活记录", 23000, 1180, 29, 78000),
        ]
        for title, persona, reads, clicks, orders, commission in demo:
            pid = conn.execute(
                "INSERT INTO projects (tenant_id, user_id, product_name, status) VALUES (?, ?, ?, ?)",
                (tenant_id, user_id, title, "done"),
            ).lastrowid
            did = conn.execute(
                "INSERT INTO drafts (project_id, user_id, title, body, persona) VALUES (?, ?, ?, ?, ?)",
                (pid, user_id, title, "演示稿件内容，可以删除后重新生成。", persona),
            ).lastrowid
            conn.execute(
                "INSERT INTO metrics (draft_id, recorded_at, reads, clicks, orders, commission) "
                "VALUES (?, date('now', 'localtime'), ?, ?, ?, ?)",
                (did, reads, clicks, orders, commission),
            )

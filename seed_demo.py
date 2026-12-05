"""灌演示数据。可以反复运行：每次先清空稿件和数据，重新灌一份。

    .venv/bin/python seed_demo.py

为什么单独写一个脚本而不是放进 init_db：
init_db 只该管建表，不该管内容。
演示数据是"产品体验"的一部分，改了要能重来。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.core import db

# 数字是编的，但比例是合理的：
# CTR 6.5%（基线 7.1，略低）、CVR 5.0%（基线 4.2，达标）
DEMO = [
    # 标题, 人设, 阅读, 点击, 订单, 佣金
    ("石头H7 无线吸尘器横评：2699 这一档怎么选", "测评博主", 12000, 940, 52, 138000),
    ("戴森V15：4299 元到底值不值", "理性测评", 8500, 710, 61, 164000),
    ("宠物毛清洁实测：养猫家庭该买哪台", "生活记录", 23000, 1180, 29, 78000),
]


def main() -> None:
    db.init_db()

    with db.get_conn() as conn:
        user = conn.execute(
            "SELECT id, tenant_id FROM users WHERE phone = ?", ("13800000000",)
        ).fetchone()
        if not user:
            print("找不到演示账号 13800000000，先跑一次服务让它初始化")
            return

        uid, tid = user["id"], user["tenant_id"]

        # 清空这个用户的旧数据（不动别的用户）
        conn.execute(
            "DELETE FROM metrics WHERE draft_id IN (SELECT id FROM drafts WHERE user_id = ?)",
            (uid,),
        )
        conn.execute("DELETE FROM drafts WHERE user_id = ?", (uid,))
        conn.execute("DELETE FROM projects WHERE user_id = ?", (uid,))

        for title, persona, reads, clicks, orders, commission in DEMO:
            cur = conn.execute(
                "INSERT INTO projects (tenant_id, user_id, product_name) VALUES (?, ?, ?)",
                (tid, uid, title),
            )
            pid = cur.lastrowid
            cur = conn.execute(
                "INSERT INTO drafts (project_id, user_id, title, persona, body) "
                "VALUES (?, ?, ?, ?, '')",
                (pid, uid, title, persona),
            )
            did = cur.lastrowid
            conn.execute(
                "INSERT INTO metrics (draft_id, reads, clicks, orders, commission) "
                "VALUES (?, ?, ?, ?, ?)",
                (did, reads, clicks, orders, commission),
            )

        total_reads = sum(d[2] for d in DEMO)
        total_clicks = sum(d[3] for d in DEMO)
        total_orders = sum(d[4] for d in DEMO)
        total_comm = sum(d[5] for d in DEMO)

    print(f"灌好了 {len(DEMO)} 篇稿子")
    print(f"  阅读 {total_reads:,}  点击 {total_clicks:,}  订单 {total_orders}  佣金 ¥{total_comm:,}")
    print(f"  CTR {total_clicks / total_reads * 100:.2f}%   CVR {total_orders / total_clicks * 100:.2f}%")


if __name__ == "__main__":
    main()

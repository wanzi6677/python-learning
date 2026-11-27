"""SQL 学习库 —— 专门为学 SQL 造的练习库。

为什么不用 stocks.db 学 SQL:
    stocks.db 的数据是"干净"的:没有 NULL、没有重复、日期连续。
    但 SQL 里所有的坑都藏在"脏数据"里:
        没有 NULL      → 学不会 IS NULL / COALESCE / AVG 跳过 NULL
        没有重复       → 学不会 GROUP BY 去重 / DISTINCT
        没有缺行       → 学不会 LEFT JOIN 找缺失
        只有一张事实表 → 学不会 JOIN
    所以这里专门造一批"故意的脏数据"。

库结构(经典电商场景,4 张表):
    customers  客户(6 行,其中 1 个 city 是 NULL)
    products   商品(5 行,其中 1 个已下架)
    orders     订单(12 行,有取消的、有 NULL 的、有未来日期的)
    order_items 订单明细(15 行,一单多件 → 一对多)

为什么用电商不用股票:
    电商的"客户/商品/订单/明细"是面试里最标准的例子,
    所有 SQL 教学都用它。学完能直接对上考题。
    股票数据是"时间序列",练 JOIN 不如练窗口函数。

用法:
    cd D:\\Python-Project\\py_project01\\test\\ability_test
    ..\\..\\.venv\\Scripts\\python.exe sql_lab_setup.py
"""
import sqlite3
import sys
from pathlib import Path

LAB_PATH = Path(__file__).parent / "sql_lab.db"


# 每条数据都标注了"为什么故意这么写"
CUSTOMERS = [
    # id,  name,    city,     signup_date,  level
    (1, "张伟", "北京", "2024-01-05", "金卡"),
    (2, "王芳", "上海", "2024-02-10", "银卡"),
    (3, "李娜", "北京", "2024-03-15", "金卡"),
    (4, "刘强", "广州", "2024-05-20", "普通"),
    (5, "陈静", None, "2024-06-01", "普通"),      # ← city 是 NULL:练 IS NULL
    (6, "杨洋", "深圳", "2024-08-08", "银卡"),
]

PRODUCTS = [
    # id, name,      category,  price,   stock, on_sale
    (101, "机械键盘", "外设", 299.0, 50, 1),
    (102, "无线鼠标", "外设", 89.0, 120, 1),
    (103, "显示器", "显示", 1299.0, 15, 1),
    (104, "旧款耳机", "音频", 199.0, 0, 0),        # ← 已下架:练 LEFT JOIN 找"从没卖出过"
    (105, "音响", "音频", 599.0, 30, 1),
]

ORDERS = [
    # id,   customer_id, order_date,  status
    (1001, 1, "2024-09-01", "已完成"),
    (1002, 1, "2024-09-15", "已完成"),
    (1003, 2, "2024-09-20", "已完成"),
    (1004, 3, "2024-10-01", "已取消"),              # ← 取消的:练 WHERE 过滤
    (1005, 3, "2024-10-10", "已完成"),
    (1006, 4, "2024-10-20", "已完成"),
    (1007, 5, "2024-11-01", "已完成"),
    (1008, 2, "2024-11-15", "已完成"),
    (1009, 6, "2024-12-01", "待发货"),              # ← 待发货:练状态筛选
    (1010, 1, "2024-12-20", "已完成"),
    (1011, 4, "2025-01-05", "已完成"),              # ← 跨年:练日期条件
    (1012, 2, "2025-01-20", "待发货"),
]

ORDER_ITEMS = [
    # order_id, product_id, qty, unit_price
    # 注意 unit_price 和 products.price 可以不同(下单时打了折)
    (1001, 101, 1, 299.0),
    (1001, 102, 2, 89.0),
    (1002, 103, 1, 1199.0),                 # ← 打折:1199 不是 1299
    (1003, 102, 1, 89.0),
    (1003, 105, 1, 599.0),
    (1004, 101, 1, 299.0),                  # 已取消订单的明细
    (1005, 103, 2, 1299.0),
    (1005, 101, 1, 299.0),
    (1006, 105, 1, 599.0),
    (1007, 102, 3, 89.0),
    (1008, 103, 1, 1299.0),
    (1008, 105, 1, 599.0),
    (1009, 101, 1, 299.0),
    (1010, 103, 1, 1299.0),
    (1011, 102, 1, 89.0),
]


def create(conn):
    """建 4 张表。用 IF NOT EXISTS,可重复执行。"""
    conn.execute("PRAGMA foreign_keys = ON")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS customers (
            id          INTEGER PRIMARY KEY,
            name        TEXT NOT NULL,
            city        TEXT,                     -- 允许 NULL:练习 IS NULL
            signup_date TEXT NOT NULL,
            level       TEXT NOT NULL DEFAULT '普通'
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id       INTEGER PRIMARY KEY,
            name     TEXT NOT NULL,
            category TEXT NOT NULL,
            price    REAL NOT NULL,
            stock    INTEGER NOT NULL DEFAULT 0,
            on_sale  INTEGER NOT NULL DEFAULT 1    -- 1 在售 / 0 下架
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id          INTEGER PRIMARY KEY,
            customer_id INTEGER NOT NULL,
            order_date  TEXT NOT NULL,
            status      TEXT NOT NULL DEFAULT '已完成',
            FOREIGN KEY (customer_id) REFERENCES customers(id)
        )
    """)

    # 复合主键:一个订单里同一个商品只能出现一次
    conn.execute("""
        CREATE TABLE IF NOT EXISTS order_items (
            order_id   INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            qty        INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            PRIMARY KEY (order_id, product_id),
            FOREIGN KEY (order_id)   REFERENCES orders(id)   ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES products(id)
        )
    """)
    conn.commit()


def load(conn):
    """灌数据。先清空再灌,保证可重复执行(幂等)。"""
    # 外键先关,才能按任意顺序清空
    conn.execute("PRAGMA foreign_keys = OFF")
    for t in ["order_items", "orders", "products", "customers"]:
        conn.execute(f"DELETE FROM {t}")

    conn.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?)", CUSTOMERS)
    conn.executemany("INSERT INTO products  VALUES (?, ?, ?, ?, ?, ?)", PRODUCTS)
    conn.executemany("INSERT INTO orders    VALUES (?, ?, ?, ?)", ORDERS)
    conn.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?)", ORDER_ITEMS)
    conn.commit()
    conn.execute("PRAGMA foreign_keys = ON")


def verify(conn):
    """每张表应有几行。返回全过的标志。"""
    expect = {"customers": 6, "products": 5, "orders": 12, "order_items": 15}
    ok_all = True
    for t, n in expect.items():
        got = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        ok = got == n
        ok_all = ok_all and ok
        print(f"  {'✅' if ok else '❌'} {t:<12} {got:>3} 行(应为 {n})")

    # 故意埋的 NULL 还在吗
    null_city = conn.execute("SELECT COUNT(*) FROM customers WHERE city IS NULL").fetchone()[0]
    ok = null_city == 1
    ok_all = ok_all and ok
    print(f"  {'✅' if ok else '❌'} city 为 NULL 的客户 = {null_city}(应为 1,用来练 IS NULL)")
    return ok_all


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"库文件:{LAB_PATH}")
    conn = sqlite3.connect(LAB_PATH)
    create(conn)
    load(conn)
    print("建表 + 灌数据完成,各表行数:")
    ok = verify(conn)
    conn.close()
    sys.exit(0 if ok else 1)

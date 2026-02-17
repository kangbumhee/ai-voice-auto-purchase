# purchase_backend/purchase_db.py
# 구매 이력 DB — 계정/수량/flow_id 지원

import sqlite3
import os
from datetime import datetime
from pathlib import Path

DB_PATH = str(Path(__file__).resolve().parent.parent / "purchase_history.db")


def _get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """DB 테이블 생성/마이그레이션"""
    conn = _get_conn()
    c = conn.cursor()

    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='purchases'")
    exists = c.fetchone()

    if not exists:
        c.execute("""
            CREATE TABLE purchases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site TEXT NOT NULL,
                domain TEXT,
                account_id TEXT,
                account_alias TEXT,
                product TEXT NOT NULL,
                product_url TEXT,
                quantity INTEGER DEFAULT 1,
                unit_price INTEGER DEFAULT 0,
                total_price INTEGER DEFAULT 0,
                flow_id TEXT,
                purchased_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        """)
    else:
        existing_cols = [row[1] for row in c.execute("PRAGMA table_info(purchases)").fetchall()]
        new_cols = {
            "domain": "TEXT",
            "account_id": "TEXT",
            "account_alias": "TEXT",
            "product": "TEXT",
            "product_url": "TEXT",
            "quantity": "INTEGER DEFAULT 1",
            "unit_price": "INTEGER DEFAULT 0",
            "total_price": "INTEGER DEFAULT 0",
            "flow_id": "TEXT",
            "purchased_at": "TEXT",
        }
        for col, col_type in new_cols.items():
            if col not in existing_cols:
                try:
                    c.execute(f"ALTER TABLE purchases ADD COLUMN {col} {col_type}")
                except Exception:
                    pass

    conn.commit()
    conn.close()


def save_purchase(
    site: str,
    product: str,
    quantity: int = 1,
    unit_price: int = 0,
    total_price: int = 0,
    domain: str = "",
    account_id: str = "",
    account_alias: str = "",
    product_url: str = "",
    flow_id: str = "",
) -> dict:
    """구매 이력 저장"""
    init_db()

    if total_price == 0 and unit_price > 0:
        total_price = unit_price * quantity
    if unit_price == 0 and total_price > 0 and quantity > 0:
        unit_price = round(total_price / quantity)

    conn = _get_conn()
    c = conn.cursor()
    c.execute(
        """
        INSERT INTO purchases (site, domain, account_id, account_alias,
                               product, product_url, quantity, unit_price,
                               total_price, flow_id, purchased_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """,
        (
            site,
            domain,
            account_id,
            account_alias,
            product,
            product_url,
            quantity,
            unit_price,
            total_price,
            flow_id,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ),
    )
    conn.commit()
    row_id = c.lastrowid
    conn.close()

    print(
        f"[DB] 구매 저장: #{row_id} {site}/{account_alias or account_id} "
        f"{product[:30]} {quantity}개 {total_price:,}원",
        flush=True,
    )

    return {
        "success": True,
        "id": row_id,
        "message": f"구매 이력 저장: {product[:30]} {quantity}개 {total_price:,}원 ({account_alias or account_id})",
    }


def save_purchase_from_flow(flow: dict, status: str = "attempted") -> None:
    """flow dict에서 추출하여 DB 저장 (재생 완료 시 호출)"""
    qty = flow.get("quantity", 1)
    unit = flow.get("unit_price", 0)
    total = flow.get("total_price", 0) or (unit * qty if unit else 0)
    save_purchase(
        site=flow.get("site", ""),
        product=flow.get("product", ""),
        quantity=qty,
        unit_price=unit,
        total_price=total,
        domain=flow.get("domain", ""),
        account_id=flow.get("account_id", ""),
        account_alias=flow.get("account_alias", ""),
        product_url=flow.get("product_url", ""),
        flow_id=flow.get("id", ""),
    )


def get_purchase_history(limit: int = 30, site: str = "", account_id: str = "") -> list:
    """구매 이력 조회"""
    init_db()
    conn = _get_conn()
    c = conn.cursor()

    query = "SELECT * FROM purchases WHERE 1=1"
    params = []

    if site:
        query += " AND site LIKE ?"
        params.append(f"%{site}%")
    if account_id:
        query += " AND account_id LIKE ?"
        params.append(f"%{account_id}%")

    query += " ORDER BY purchased_at DESC LIMIT ?"
    params.append(limit)

    rows = c.execute(query, params).fetchall()
    conn.close()

    return [dict(row) for row in rows]


def delete_purchase(purchase_id: int) -> dict:
    """구매 이력 삭제"""
    init_db()
    conn = _get_conn()
    conn.execute("DELETE FROM purchases WHERE id = ?", (purchase_id,))
    conn.commit()
    conn.close()
    return {"success": True, "message": f"구매 #{purchase_id} 삭제됨"}


def delete_all_purchases() -> dict:
    """전체 구매 이력 삭제"""
    init_db()
    conn = _get_conn()
    conn.execute("DELETE FROM purchases")
    conn.commit()
    conn.close()
    return {"success": True, "message": "전체 구매 이력 삭제됨"}


# ── 하위 호환용 PurchaseDB 래퍼 ──
class PurchaseDB:
    """하위 호환용 래퍼 — 기존 코드에서 db.save_purchase() 등 사용 시"""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path

    def save_purchase(
        self,
        customer_id: str = "default",
        site: str = "",
        product_name: str = "",
        quantity: int = 1,
        unit_price: float = 0,
        product_url: str = "",
        account_id: str = "",
        account_alias: str = "",
        domain: str = "",
        flow_id: str = "",
        **kwargs,
    ) -> dict:
        total_price = int(unit_price * quantity) if unit_price and quantity else 0
        return save_purchase(
            site=site,
            product=product_name,
            quantity=quantity,
            unit_price=int(unit_price),
            total_price=total_price,
            domain=domain,
            account_id=account_id,
            account_alias=account_alias,
            product_url=product_url,
            flow_id=flow_id,
        )

    def get_purchase_history(
        self,
        product_name: str = "",
        site: str = "",
        customer_id: str = "default",
        limit: int = 30,
    ) -> list:
        rows = get_purchase_history(limit=limit, site=site)
        if product_name:
            kw = product_name.lower()
            rows = [r for r in rows if kw in (r.get("product") or "").lower()]
        return rows

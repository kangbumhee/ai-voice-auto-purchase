"""
price_compare.py — 가격 비교 엔진

DB에서 이전 매입가 조회 → 현재가와 비교 → 한국어 요약.
save_and_log()로 DB 저장 + 시트 기록 동시 수행.
"""

from .purchase_db import PurchaseDB
from .sheet_logger import SheetLogger


class PriceCompareEngine:
    """매입 가격 비교 + 기록 통합"""

    def __init__(self):
        self.db = PurchaseDB()
        self.sheet = SheetLogger()

    def compare(
        self,
        product_name: str,
        site: str = "",
        current_unit_price: float = 0,
        currency: str = "KRW",
        exchange_rate: float = 1.0,
        quantity: int = 1,
        shipping_fee_krw: float = 0,
        customer_id: str = "default",
    ) -> dict:
        """
        현재 가격 vs 이전 매입가 비교.
        반환: {found, prev_record, current_krw_unit, current_krw_total,
               price_diff, diff_percent, summary}
        """
        current_krw_unit = round(current_unit_price * exchange_rate, 2)
        current_krw_total = round(
            current_krw_unit * quantity + shipping_fee_krw, 2
        )

        prev = self.db.get_last_price(product_name, site, customer_id)

        result = {
            "found": prev is not None,
            "prev_record": prev,
            "current_unit_price": current_unit_price,
            "currency": currency,
            "exchange_rate": exchange_rate,
            "current_krw_unit": current_krw_unit,
            "current_krw_total": current_krw_total,
            "quantity": quantity,
            "price_diff": 0,
            "diff_percent": 0,
            "summary": "",
        }

        if prev is None:
            result["summary"] = (
                f"'{product_name}' 첫 매입입니다. "
                f"단가 {current_krw_unit:,.0f}원, "
                f"{quantity}개 총 {current_krw_total:,.0f}원입니다."
            )
        else:
            prev_krw = prev["krw_unit_price"]
            diff = current_krw_unit - prev_krw
            diff_pct = (diff / prev_krw * 100) if prev_krw > 0 else 0
            result["price_diff"] = round(diff, 2)
            result["diff_percent"] = round(diff_pct, 1)

            if diff > 0:
                direction = "올랐습니다"
            elif diff < 0:
                direction = "내렸습니다"
                diff = abs(diff)
            else:
                direction = "동일합니다"

            prev_date = prev.get("date", "알수없음")
            prev_qty = prev.get("quantity", 0)

            warning = ""
            if result["diff_percent"] >= 30:
                warning = (
                    " ⚠️ 가격이 30% 넘게 올랐어요. 확인 후 진행하세요."
                )

            result["summary"] = (
                f"'{product_name}' — "
                f"이전: {prev_date}, {prev_qty}개, 개당 {prev_krw:,.0f}원. "
                f"현재: 개당 {current_krw_unit:,.0f}원. "
                f"개당 {abs(result['price_diff']):,.0f}원 {direction} "
                f"({result['diff_percent']:+.1f}%). "
                f"{quantity}개 총 {current_krw_total:,.0f}원.{warning}"
            )

        return result

    def save_and_log(
        self,
        site: str,
        product_name: str,
        quantity: int,
        unit_price: float,
        currency: str = "KRW",
        exchange_rate: float = 1.0,
        krw_unit_price: float = 0,
        shipping_fee_krw: float = 0,
        product_url: str = "",
        option_desc: str = "",
        note: str = "",
        customer_id: str = "default",
    ) -> dict:
        """구매 확정: DB 저장 + 시트 기록."""
        prev = self.db.get_last_price(product_name, site, customer_id)
        prev_krw = prev["krw_unit_price"] if prev else 0

        record = self.db.save_purchase(
            customer_id=customer_id,
            site=site,
            product_name=product_name,
            quantity=quantity,
            unit_price=unit_price,
            currency=currency,
            exchange_rate=exchange_rate,
            krw_unit_price=krw_unit_price,
            shipping_fee_krw=shipping_fee_krw,
            product_url=product_url,
            option_desc=option_desc,
            note=note,
        )

        sheet_ok = self.sheet.log_purchase(record, prev_krw)

        return {
            "record": record,
            "sheet_logged": sheet_ok,
            "message": (
                f"기록 완료. {record['product_name']} "
                f"{record['quantity']}개, 총 {record['krw_total_price']:,.0f}원. "
                f"시트: {'완료' if sheet_ok else '미연결'}"
            ),
        }

    def get_history_summary(
        self,
        product_name: str = "",
        site: str = "",
        customer_id: str = "default",
        limit: int = 5,
    ) -> str:
        """최근 매입 이력을 한국어 문장으로 반환."""
        records = self.db.get_purchase_history(
            product_name, site, customer_id, limit
        )

        if not records:
            keyword = product_name if product_name else "전체"
            return f"'{keyword}' 매입 이력이 없습니다."

        lines = []
        for r in records:
            lines.append(
                f"- {r['date']} | {r['site']} | {r['product_name']} "
                f"| {r.get('option_desc', '')} "
                f"| {r['quantity']}개 "
                f"| 개당 {r['krw_unit_price']:,.0f}원 "
                f"| 총 {r['krw_total_price']:,.0f}원"
            )

        return f"최근 매입 이력 ({len(records)}건):\n" + "\n".join(lines)

    def get_trend_summary(
        self,
        product_name: str,
        customer_id: str = "default",
        days: int = 90,
    ) -> str:
        """가격 추이 요약."""
        data = self.db.get_price_trend(product_name, customer_id, days)
        if not data:
            return f"'{product_name}' 최근 {days}일 내 기록 없음."

        prices = [d["krw_unit_price"] for d in data]
        first = prices[0]
        last = prices[-1]
        diff = last - first

        return (
            f"'{product_name}' {days}일 추이: "
            f"처음 {first:,.0f}원 → 최근 {last:,.0f}원 "
            f"(변동 {diff:+,.0f}원, {len(data)}건)"
        )


# ── 단독 테스트 ──
if __name__ == "__main__":
    engine = PriceCompareEngine()
    r = engine.compare(
        product_name="아이폰 케이스", site="1688",
        current_unit_price=4.2, currency="CNY",
        exchange_rate=185.0, quantity=300,
    )
    print("비교:", r["summary"])
    print()
    print(engine.get_history_summary())
    print()
    print(engine.get_trend_summary("아이폰 케이스"))

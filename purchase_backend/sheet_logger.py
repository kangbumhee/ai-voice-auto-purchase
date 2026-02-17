"""
sheet_logger.py — 구글 시트 자동 기록

service_account.json 없으면 에러 없이 비활성화.
DB 기록이 메인, 시트는 부가 기능.

사용: SheetLogger().log_purchase(data_dict, prev_krw_price=650)
"""

import os
from pathlib import Path
from dotenv import load_dotenv

_env_path = Path(__file__).parent / ".env"
load_dotenv(_env_path)
load_dotenv(Path(__file__).parent.parent / ".env")

SERVICE_ACCOUNT_FILE = os.getenv(
    "GOOGLE_SERVICE_ACCOUNT_FILE",
    str(Path(__file__).parent.parent / "service_account.json"),
)
SHEET_NAME = os.getenv("GOOGLE_SHEET_NAME", "매입장부")

HEADERS = [
    "날짜", "사이트", "상품URL", "품명", "옵션",
    "수량", "단가(현지)", "통화", "환율",
    "단가(원)", "총액(원)", "배송비(원)",
    "이전단가(원)", "가격변동", "비고",
]


class SheetLogger:
    """구글 시트에 매입 기록 추가."""

    def __init__(self):
        self._sheet = None
        self._available = False
        self._init_sheet()

    def _init_sheet(self):
        try:
            import gspread
            from google.oauth2.service_account import Credentials
        except ImportError:
            print("[SheetLogger] gspread 미설치. pip install gspread google-auth")
            return

        if not Path(SERVICE_ACCOUNT_FILE).exists():
            print(f"[SheetLogger] {SERVICE_ACCOUNT_FILE} 없음 — 시트 비활성화")
            return

        try:
            creds = Credentials.from_service_account_file(
                SERVICE_ACCOUNT_FILE,
                scopes=[
                    "https://www.googleapis.com/auth/spreadsheets",
                    "https://www.googleapis.com/auth/drive",
                ],
            )
            gc = gspread.authorize(creds)

            try:
                spreadsheet = gc.open(SHEET_NAME)
            except gspread.SpreadsheetNotFound:
                spreadsheet = gc.create(SHEET_NAME)
                print(f"[SheetLogger] 시트 '{SHEET_NAME}' 생성")

            self._sheet = spreadsheet.sheet1

            existing = self._sheet.row_values(1)
            if not existing or existing[0] != HEADERS[0]:
                self._sheet.insert_row(HEADERS, index=1)

            self._available = True
            print(f"[SheetLogger] 시트 '{SHEET_NAME}' 연결 성공")

        except Exception as e:
            print(f"[SheetLogger] 연결 실패: {e}")

    def log_purchase(self, data: dict, prev_krw_price: float = 0) -> bool:
        """시트에 한 줄 추가. 반환: 성공 여부."""
        if not self._available:
            return False

        price_diff = ""
        prev_display = "첫 구매"
        if prev_krw_price > 0:
            prev_display = str(prev_krw_price)
            diff = data.get("krw_unit_price", 0) - prev_krw_price
            if diff > 0:
                price_diff = f"+{diff:.0f}"
            elif diff < 0:
                price_diff = f"{diff:.0f}"
            else:
                price_diff = "변동없음"

        row = [
            data.get("date", ""),
            data.get("site", ""),
            data.get("product_url", ""),
            data.get("product_name", ""),
            data.get("option_desc", ""),
            data.get("quantity", 0),
            data.get("unit_price", 0),
            data.get("currency", "KRW"),
            data.get("exchange_rate", 1.0),
            data.get("krw_unit_price", 0),
            data.get("krw_total_price", 0),
            data.get("shipping_fee_krw", 0),
            prev_display,
            price_diff,
            data.get("note", ""),
        ]

        try:
            self._sheet.append_row(row, value_input_option="USER_ENTERED")
            return True
        except Exception as e:
            print(f"[SheetLogger] 기록 실패: {e}")
            return False


# ── 단독 테스트 ──
if __name__ == "__main__":
    logger = SheetLogger()
    if logger._available:
        ok = logger.log_purchase(
            {
                "date": "2026-02-16", "site": "1688",
                "product_url": "https://detail.1688.com/test",
                "product_name": "실리콘 아이폰 케이스", "option_desc": "투명",
                "quantity": 300, "unit_price": 3.8, "currency": "CNY",
                "exchange_rate": 185.0, "krw_unit_price": 703,
                "krw_total_price": 210900, "shipping_fee_krw": 0, "note": "테스트",
            },
            prev_krw_price=650,
        )
        print(f"시트 기록: {'성공' if ok else '실패'}")
    else:
        print("시트 미연결 — service_account.json 필요")

"""
세션 간 영구 기억 저장소
- 구매 설정 (주소, 결제수단, 사이트 로그인 등)
- UI 상태, 사용자 환경설정
- JSON 파일 기반 (사람이 읽을 수 있음)
"""
import json
from datetime import datetime
from pathlib import Path

MEMORY_FILE = Path(__file__).resolve().parent.parent / "user_memory.json"


class PersistentMemory:
    def __init__(self, filepath=None):
        self.filepath = Path(filepath) if filepath else MEMORY_FILE
        self.data = self._load()

    def _load(self):
        if self.filepath.exists():
            try:
                with open(self.filepath, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                return self._default()
        return self._default()

    def _default(self):
        return {
            "user_profile": {
                "name": "",
                "customer_id": "default",
            },
            "payment": {
                "card_name": "",
                "card_last4": "",
            },
            "shipping": {
                "address": "",
                "zip_code": "",
                "recipient": "",
                "phone": "",
            },
            "site_accounts": {},
            "preferences": {
                "default_site": "",
                "voice": "Kore",
                "language": "ko-KR",
                "auto_confirm_under_krw": 50000,
            },
            "conversation_context": {
                "last_topic": "",
                "last_product": "",
                "last_site": "",
                "updated_at": "",
            },
            "purchase_shortcuts": [],
        }

    def _save(self):
        self.filepath.parent.mkdir(parents=True, exist_ok=True)
        with open(self.filepath, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def get(self, section, key=None):
        sec = self.data.get(section, {})
        if key is None:
            return sec
        return sec.get(key, "")

    def get_site_account(self, domain):
        """도메인으로 계정 찾기 — 부분 일치도 지원. password 포함 반환."""
        accounts = self.data.get("site_accounts", {})
        if domain in accounts:
            return accounts[domain]
        for key, val in accounts.items():
            if domain in key or key in domain:
                return val
        return {}

    def set(self, section, key, value):
        if section not in self.data:
            self.data[section] = {}
        self.data[section][key] = value
        self._save()

    def set_payment(self, card_name, card_last4=""):
        self.data["payment"]["card_name"] = card_name
        self.data["payment"]["card_last4"] = card_last4
        self._save()

    def set_shipping(self, address, zip_code="", recipient="", phone=""):
        self.data["shipping"].update({
            "address": address,
            "zip_code": zip_code,
            "recipient": recipient,
            "phone": phone,
        })
        self._save()

    def set_site_account(self, domain, login_id):
        if "site_accounts" not in self.data:
            self.data["site_accounts"] = {}
        self.data["site_accounts"][domain] = {
            "login_id": login_id,
            "updated_at": datetime.now().isoformat(),
        }
        self._save()

    def update_context(self, **kwargs):
        ctx = self.data.get("conversation_context", {})
        ctx.update(kwargs)
        ctx["updated_at"] = datetime.now().isoformat()
        self.data["conversation_context"] = ctx
        self._save()

    def add_shortcut(self, name, site, url, options=None):
        self.data.setdefault("purchase_shortcuts", []).append({
            "name": name,
            "site": site,
            "url": url,
            "options": options or {},
            "created_at": datetime.now().isoformat(),
        })
        self._save()

    def get_summary_for_ai(self):
        d = self.data
        lines = []
        if d["user_profile"]["name"]:
            lines.append(f"사용자: {d['user_profile']['name']}")
        if d["payment"]["card_name"]:
            lines.append(f"결제수단: {d['payment']['card_name']}")
        if d["shipping"]["address"]:
            lines.append(f"배송지: {d['shipping']['address']}")
        if d["conversation_context"].get("last_product"):
            lines.append(
                f"최근 관심 상품: {d['conversation_context']['last_product']}"
            )
        sites = list(d.get("site_accounts", {}).keys())
        if sites:
            lines.append(f"등록 사이트: {', '.join(sites)}")
        return "\n".join(lines) if lines else "저장된 정보 없음"

    def to_dict(self):
        return self.data.copy()


if __name__ == "__main__":
    mem = PersistentMemory()
    mem.set_payment("현대카드", "1234")
    mem.set_shipping(
        "서울시 강남구 테헤란로 123", "06234", "홍길동", "010-1234-5678"
    )
    mem.set_site_account("smartstore.naver.com", "my_naver_id")
    mem.update_context(
        last_product="뉴트로지나 바디 오일", last_site="gmarket.co.kr"
    )
    print("=== 저장된 기억 ===")
    print(json.dumps(mem.to_dict(), ensure_ascii=False, indent=2))
    print("\n=== AI용 요약 ===")
    print(mem.get_summary_for_ai())

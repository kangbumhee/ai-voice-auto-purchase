"""
tools.py — Gemini Function Calling (정리 v4)

8개 핵심 tool만 등록. 품목별 구매 흐름은 product_flows.json에 저장.
"""

import json
import os
from datetime import datetime
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
USER_MEMORY_PATH = str(_PROJECT_ROOT / "user_memory.json")
SITE_MEMORY_PATH = str(_PROJECT_ROOT / "site_memory.json")
PRODUCT_FLOWS_PATH = str(_PROJECT_ROOT / "product_flows.json")
REPURCHASE_QUEUE_PATH = str(_PROJECT_ROOT / "repurchase_queue.json")


def _load_json(path: str, default=None):
    if default is None:
        default = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default


def _save_json(path: str, data: dict):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_memory_summary_for_prompt() -> str:
    """시스템 프롬프트용 기억 요약 (호환용)"""
    mem = _load_json(USER_MEMORY_PATH)
    if not mem:
        return ""
    parts = []
    if mem.get("accounts"):
        parts.append(f"계정: {', '.join(mem['accounts'].keys())}")
    if mem.get("cards"):
        parts.append(f"카드: {len(mem['cards'])}장")
    return " ".join(parts) if parts else ""


# ═══════════════════════════════════
# Tool 선언 — 8개 (Gemini 등록용)
# ═══════════════════════════════════

TOOL_DECLARATIONS = [
    {
        "function_declarations": [
            {
                "name": "browser_action",
                "description": (
                    "브라우저를 제어합니다. action 종류:\n"
                    "- navigate: URL이나 사이트 이름으로 이동\n"
                    "- login: 사이트 로그인 (user_memory의 계정 사용)\n"
                    "- search: 상품 검색\n"
                    "- click_product: N번째 상품 클릭\n"
                    "- add_to_cart: 장바구니 담기\n"
                    "- screenshot: 현재 화면 스크린샷\n"
                    "- page_info: 현재 페이지 URL/제목 반환"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": ["navigate", "login", "search", "click_product", "add_to_cart", "screenshot", "page_info"],
                            "description": "실행할 브라우저 액션",
                        },
                        "site_name": {"type": "string", "description": "사이트 이름 (예: G마켓, 쿠팡)"},
                        "url": {"type": "string", "description": "이동할 URL"},
                        "keyword": {"type": "string", "description": "검색 키워드"},
                        "product_index": {"type": "integer", "description": "클릭할 상품 번호 (1부터)"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "learning_mode",
                "description": (
                    "구매 학습/자동구매 통합 도구.\n"
                    "- start: 학습 시작 (사용자: '학습 시작', '기억해', '외워'). site_name 없으면 현재 URL에서 자동 감지.\n"
                    "- stop: 학습 종료 (사용자: '학습 끝', '다 했어', '완료', '저장해', '끝').\n"
                    "- replay: 저장된 흐름으로 자동 구매 (사용자: '다시 사줘', '재구매', '자동 구매', '구매해줘'). 가격 있으면 확인 메시지 반환.\n"
                    "- confirm_buy: 사용자가 구매 확인함 (사용자: '응', '해줘', '진행해', '구매해'). 확인 후 바로 실행.\n"
                    "- set_price: 가격/수량 수동 설정. list: 저장된 상품 목록.\n"
                    "중요: '구매해줘' → replay. 사용자가 '응/해줘' 등 확인하면 confirm_buy 호출 (한 번만 확인 후 실행)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": ["start", "stop", "replay", "confirm_buy", "set_price", "list"],
                            "description": "start, stop, replay, confirm_buy(확인 후 실행), set_price, list",
                        },
                        "command": {
                            "type": "string",
                            "enum": ["start", "stop", "replay", "confirm_buy", "set_price", "list"],
                            "description": "action과 동일 (호환용)",
                        },
                        "site_name": {"type": "string", "description": "사이트 이름"},
                        "product_name": {"type": "string", "description": "품목/상품 이름"},
                        "account_id": {"type": "string", "description": "구매에 사용할 계정 ID"},
                        "account_alias": {"type": "string", "description": "계정 별칭 (예: 메인계정)"},
                        "quantity": {"type": "integer", "description": "수량 (replay/stop 시)"},
                        "total_price": {"type": "integer", "description": "총 금액 (stop 시 수동 설정)"},
                    },
                    "required": ["action"],
                },
            },
            {
                "name": "purchase_history",
                "description": (
                    "구매 이력을 관리합니다.\n"
                    "- save: 구매 기록 저장\n"
                    "- list: 구매 이력 조회\n"
                    "- trend: 가격 추이 조회"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "command": {"type": "string", "enum": ["save", "list", "trend"]},
                        "site": {"type": "string"},
                        "product_name": {"type": "string"},
                        "price": {"type": "number"},
                        "quantity": {"type": "integer"},
                    },
                    "required": ["command"],
                },
            },
            {
                "name": "compare_price",
                "description": "여러 사이트에서 상품 가격을 비교합니다. 사용자가 '이거 얼마야?', '가격 비교해줘' 라고 하면 호출.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "product_name": {"type": "string", "description": "비교할 상품명"},
                    },
                    "required": ["product_name"],
                },
            },
            {
                "name": "select_card",
                "description": (
                    "특정 사이트의 결제 카드를 선택합니다.\n"
                    "사용자가 '삼성카드로 결제해', 'G마켓은 현대카드' 라고 하면 호출."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "site_name": {"type": "string"},
                        "card_keyword": {"type": "string", "description": "카드사, 별칭, 또는 번호 일부"},
                    },
                    "required": ["site_name", "card_keyword"],
                },
            },
            {
                "name": "get_settings",
                "description": (
                    "현재 등록된 설정을 조회합니다: 사이트 목록, 계정 목록, 카드 목록, 배송 정보, 학습된 품목 목록.\n"
                    "사용자가 '내 설정 보여줘', '뭐가 등록돼있어?' 라고 하면 호출."
                ),
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
            {
                "name": "teach_selector",
                "description": (
                    "사이트의 CSS 셀렉터를 수동으로 학습시킵니다.\n"
                    "field: id(아이디), pw(비밀번호), submit(로그인 버튼), search(검색), login_url(로그인 URL)"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "site_name": {"type": "string"},
                        "field": {"type": "string", "enum": ["id", "pw", "submit", "search", "login_url"]},
                        "selector": {"type": "string"},
                    },
                    "required": ["site_name", "field", "selector"],
                },
            },
            # buy_saved_product 제거 — learning_mode(action="replay") 사용. 호출 시 자동 변환.
            {
                "name": "set_purchase_price",
                "description": (
                    "상품의 구매 가격·수량을 수동으로 설정합니다. "
                    "학습 시 가격이 자동 감지되지 않았을 때 사용."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "product_name": {"type": "string", "description": "상품명"},
                        "quantity": {"type": "integer", "description": "수량"},
                        "total_price": {"type": "integer", "description": "총 금액 (원)"},
                    },
                    "required": ["product_name", "quantity", "total_price"],
                },
            },
            {
                "name": "analyze_screen",
                "description": (
                    "현재 브라우저 화면을 스크린샷으로 캡처하고 AI 비전으로 분석합니다. "
                    "결제 키패드, 팝업, 에러 메시지 등 화면의 내용을 파악할 때 사용합니다."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "question": {"type": "string", "description": "화면에 대해 물어볼 질문 (예: '결제 키패드가 보이나요?')"}
                    },
                    "required": ["question"]
                },
            },
            {
                "name": "click_keypad",
                "description": (
                    "결제 비밀번호 입력용. 화면의 보안 키패드에서 숫자를 찾아 클릭합니다. "
                    "사용자가 '비밀번호 1234 입력해줘' 등으로 요청 시 사용."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "numbers": {"type": "string", "description": "입력할 숫자 (예: '123456')"}
                    },
                    "required": ["numbers"]
                },
            },
            {
                "name": "analyze_site",
                "description": (
                    "현재 페이지의 구조(폼, 버튼, 입력필드, 가격 요소)를 자동 분석하고 기억합니다. "
                    "처음 방문하는 사이트에서 자동으로 호출하여 구조를 파악합니다."
                ),
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        ]
    }
]


# ═══════════════════════════════════
# 통합 핸들러 (async)
# ═══════════════════════════════════

_last_confirm_data = None  # replay 시 confirm_purchase 저장 → confirm_buy에서 사용

async def handle_tool_call(function_name: str, args: dict) -> dict:
    """Gemini tool_call → 실행 → 결과 dict 반환 (message 또는 error)"""
    global _last_confirm_data
    if not isinstance(args, dict):
        args = getattr(args, "__dict__", None) or {}

    # 자가 수정: 이전 함수명/파라미터 호환
    if function_name == "buy_saved_product":
        function_name = "learning_mode"
        args = {"action": "replay", "product_name": args.get("product_name", ""), "site_name": args.get("site_name", "")}
    if "command" in args and "action" not in args:
        args["action"] = args.pop("command")
    if function_name == "browser_action" and args.get("action") == "login":
        args["action"] = "auto_login"

    try:
        if function_name == "browser_action":
            return await _handle_browser(args)
        elif function_name == "learning_mode":
            return await _handle_learning(args)
        elif function_name == "purchase_history":
            return _handle_purchase_history(args)
        elif function_name == "compare_price":
            return _handle_compare_price(args)
        elif function_name == "select_card":
            return _handle_select_card(args)
        elif function_name == "get_settings":
            return _handle_get_settings()
        elif function_name == "teach_selector":
            return await _handle_teach_selector(args)
        elif function_name == "set_purchase_price":
            return await _handle_set_purchase_price(args)
        elif function_name == "analyze_screen":
            from purchase_backend.browser_engine import BrowserEngine
            engine = BrowserEngine.get_instance()
            r = await engine.analyze_screen(args.get("question", "화면 분석"))
            return {"message": r.get("analysis", r.get("error", str(r))), "success": r.get("success")}
        elif function_name == "click_keypad":
            from purchase_backend.browser_engine import BrowserEngine
            engine = BrowserEngine.get_instance()
            r = await engine.find_and_click_keypad(args.get("numbers", ""))
            return {"message": r.get("message", r.get("error", str(r))), "success": r.get("success")}
        elif function_name == "analyze_site":
            from purchase_backend.browser_engine import BrowserEngine
            engine = BrowserEngine.get_instance()
            r = await engine.analyze_site_structure()
            return {"message": r.get("message", r.get("error", str(r))), "success": r.get("success")}
        else:
            return {"error": f"알 수 없는 함수: {function_name}"}
    except Exception as e:
        return {"error": str(e)}


def _tool_message(d: dict) -> str:
    """결과 dict에서 사용자에게 보여줄 문자열 추출"""
    if d.get("error"):
        return f"오류: {d['error']}"
    return d.get("message") or d.get("result") or str(d)


# ═══════════════════════════════════
# 1. 브라우저
# ═══════════════════════════════════

async def _handle_browser(args: dict) -> dict:
    from purchase_backend.browser_engine import BrowserEngine
    engine = BrowserEngine.get_instance()
    action = args.get("action", "")
    site = args.get("site_name", "")
    url = args.get("url", "")
    keyword = args.get("keyword", "")
    product_index = int(args.get("product_index", 1))

    if action == "navigate":
        r = await engine.navigate(url or site)
        return {"message": r.get("message", f"이동 완료: {r.get('url', '')}")}
    elif action in ("login", "auto_login"):
        r = await engine.auto_login(site or url)
        return {"message": r.get("message", str(r))}
    elif action == "search":
        r = await engine.search_product(keyword)
        return {"message": r.get("message", str(r))}
    elif action == "click_product":
        r = await engine.click_product(product_index)
        return {"message": r.get("message", str(r))}
    elif action == "add_to_cart":
        r = await engine.add_to_cart()
        return {"message": r.get("message", str(r))}
    elif action == "screenshot":
        r = await engine.screenshot()
        return {"message": r.get("message", f"스크린샷: {r.get('path', '')}")}
    elif action == "page_info":
        r = await engine.get_page_info()
        return {"message": f"제목: {r.get('title','')}, URL: {r.get('url','')}, 가격: {r.get('price','')}"}
    else:
        return {"error": f"알 수 없는 action: {action}"}


# ═══════════════════════════════════
# 2. 학습 모드 (품목별 저장)
# ═══════════════════════════════════

async def _handle_learning(args: dict) -> dict:
    global _last_confirm_data
    from purchase_backend.browser_engine import BrowserEngine
    engine = BrowserEngine.get_instance()
    action = args.get("action") or args.get("command", "")
    site = args.get("site_name", "")
    product = args.get("product_name", "")
    account_id = args.get("account_id", "")
    account_alias = args.get("account_alias", "")
    quantity = int(args.get("quantity", 0) or 0)

    if action == "start":
        result = await engine.start_learning_mode(
            site_name=site,
            product_name=product,
            account_id=account_id,
            account_alias=account_alias,
            quantity=quantity if quantity > 0 else 1,
        )
        return {"message": result.get("message", result.get("error", str(result)))}

    elif action == "stop":
        total_price = int(args.get("total_price", 0) or 0)
        result = await engine.stop_learning_mode(quantity=quantity, total_price=total_price)
        return {"message": result.get("message", result.get("error", str(result)))}

    elif action == "replay":
        result = await engine.replay_learned_flow(
            product_name=product,
            site_name=site,
            account_id=account_id,
            quantity=quantity,
            skip_confirm=False,
        )
        if result.get("action") == "confirm_purchase":
            _last_confirm_data = result
        return result

    elif action == "confirm_buy":
        if _last_confirm_data:
            product = _last_confirm_data.get("product", "")
            site = _last_confirm_data.get("site", "")
            acct = _last_confirm_data.get("account", "")
            qty = _last_confirm_data.get("price_info", {}).get("quantity", 0)
            _last_confirm_data = None
            result = await engine.replay_learned_flow(
                product_name=product, site_name=site,
                account_id=acct, quantity=qty, skip_confirm=True,
            )
            return result
        result = await engine.replay_learned_flow(
            product_name=product, site_name=site,
            quantity=quantity, skip_confirm=True,
        )
        return result

    elif action == "list":
        result = engine.get_saved_products()
        products = result.get("products", [])
        if not products:
            return {"message": result.get("message", "저장된 상품이 없습니다.")}
        lines = []
        for i, p in enumerate(products[:15], 1):
            site = p.get("site", "?")
            product = p.get("product", "?")
            qty = p.get("qty", 0)
            unit = p.get("unit", 0)
            total = p.get("total", 0)
            line = f"{i}. [{site}] {product}"
            if total:
                line += f" | {qty}개 × {unit:,}원 = {total:,}원"
            else:
                line += " | 가격 미설정"
            lines.append(line)
        return {"message": "저장된 상품:\n" + "\n".join(lines)}

    elif action == "set_price":
        qty = int(args.get("quantity", 1))
        total = int(args.get("total_price", 0))
        result = await engine.set_purchase_price(product or "", qty, total)
        return {"message": result.get("message", str(result))}

    return {"error": f"알 수 없는 action: {action}"}


# ═══════════════════════════════════
# 3. 구매 이력
# ═══════════════════════════════════

def _handle_purchase_history(args: dict) -> dict:
    cmd = args.get("command", "")
    try:
        from purchase_backend.purchase_db import save_purchase, get_purchase_history
    except Exception as e:
        return {"error": f"DB 초기화 실패: {e}"}

    if cmd == "save":
        try:
            r = save_purchase(
                site=args.get("site", ""),
                product=args.get("product_name", args.get("product", "")),
                quantity=int(args.get("quantity", 1)),
                unit_price=int(args.get("price", args.get("unit_price", 0))),
                total_price=int(args.get("total_price", 0)),
                domain=args.get("domain", ""),
                account_id=args.get("account_id", ""),
                account_alias=args.get("account_alias", ""),
                product_url=args.get("product_url", ""),
                flow_id=args.get("flow_id", ""),
            )
            return {"message": r.get("message", "구매 이력 저장됨")}
        except Exception as e:
            return {"error": str(e)}
    elif cmd == "list":
        try:
            rows = get_purchase_history(limit=int(args.get("limit", 20)))
            lines = [f"- {r.get('product','')} @ {r.get('site','')} "
                     f"({r.get('account_alias') or r.get('account_id','')}) "
                     f"{r.get('unit_price',0):,}원 × {r.get('quantity',1)}" for r in rows[:15]]
            return {"message": "최근 구매 이력:\n" + "\n".join(lines) if lines else "기록 없음"}
        except Exception as e:
            return {"error": str(e)}
    elif cmd == "trend":
        return {"message": "가격 추이 기능은 준비 중입니다."}
    return {"error": f"알 수 없는 command: {cmd}"}


# ═══════════════════════════════════
# 4. 가격 비교
# ═══════════════════════════════════

def _handle_compare_price(args: dict) -> dict:
    try:
        from purchase_backend.price_compare import PriceCompareEngine
        engine = PriceCompareEngine()
        r = engine.compare(product_name=args.get("product_name", ""))
        return {"message": r.get("summary", str(r))}
    except Exception as e:
        return {"error": str(e)}


# ═══════════════════════════════════
# 5. 카드 선택
# ═══════════════════════════════════

def _handle_select_card(args: dict) -> dict:
    mem = _load_json(USER_MEMORY_PATH)
    cards = mem.get("cards", [])
    site = args.get("site_name", "")
    keyword = (args.get("card_keyword", "") or "").lower()
    if not cards:
        return {"error": "등록된 카드가 없습니다."}
    matched = None
    for card in cards:
        s = f"{card.get('company','')} {card.get('alias','')} {card.get('number','')}".lower()
        if keyword in s:
            matched = card
            break
    if not matched:
        return {"error": f"'{keyword}'와 일치하는 카드 없음"}
    if "site_card_mapping" not in mem:
        mem["site_card_mapping"] = {}
    mem["site_card_mapping"][site] = matched.get("alias", matched.get("company", ""))
    _save_json(USER_MEMORY_PATH, mem)
    return {"message": f"{site} → {matched.get('alias', '')} 설정됨"}


# ═══════════════════════════════════
# 6. 설정 조회
# ═══════════════════════════════════

def _handle_get_settings() -> dict:
    mem = _load_json(USER_MEMORY_PATH)
    flows = _load_json(PRODUCT_FLOWS_PATH)
    lines = [
        f"사이트: {[s.get('name','') for s in mem.get('sites', [])]}",
        f"계정: {list(mem.get('accounts', {}).keys())}",
        f"카드: {[c.get('alias', c.get('company','?')) for c in mem.get('cards', [])]}",
        f"사이트별 카드: {mem.get('site_card_mapping', {})}",
        f"배송 정보: {'등록됨' if mem.get('delivery', {}).get('name') else '미등록'}",
        f"저장된 품목(자동 구매 가능): {list(flows.keys())}",
    ]
    return {"message": "\n".join(lines)}


# ═══════════════════════════════════
# 7. 셀렉터 학습
# ═══════════════════════════════════

async def _handle_teach_selector(args: dict) -> dict:
    from purchase_backend.browser_engine import BrowserEngine
    engine = BrowserEngine.get_instance()
    r = await engine.teach_selector(
        site_name=args.get("site_name", ""),
        field=args.get("field", ""),
        selector=args.get("selector", ""),
    )
    return {"message": r.get("message", str(r))}


# ═══════════════════════════════════
# 8. 저장된 품목 구매
# ═══════════════════════════════════

async def _handle_buy_saved(args: dict) -> dict:
    product = args.get("product_name", "")
    site = args.get("site_name", "")
    return await _handle_learning({
        "command": "replay",
        "product_name": product,
        "site_name": site,
    })


async def _handle_set_purchase_price(args: dict) -> dict:
    from purchase_backend.browser_engine import BrowserEngine
    engine = BrowserEngine.get_instance()
    r = await engine.set_purchase_price(
        args.get("product_name", ""),
        int(args.get("quantity", 1)),
        int(args.get("total_price", 0)),
    )
    return {"message": r.get("message", str(r))}

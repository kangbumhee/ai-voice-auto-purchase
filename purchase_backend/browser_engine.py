"""
Playwright 기반 브라우저 자동화 — 봇 감지 우회 + 실시간 설정 반영
"""
import base64
import asyncio
import json
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from playwright.async_api import async_playwright, Page, Browser, BrowserContext

BASE_DIR = Path(__file__).resolve().parent.parent
SITE_MEMORY_PATH = str(BASE_DIR / "site_memory.json")
USER_MEMORY_PATH = str(BASE_DIR / "user_memory.json")
PRODUCT_FLOWS_PATH = str(BASE_DIR / "product_flows.json")


class BrowserEngine:
    """Playwright 기반 브라우저 자동화 — 봇 감지 우회 강화"""

    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self, memory=None, keyboard_ui=None):
        self.playwright = None
        self.browser = None
        self.context: BrowserContext = None
        self.page: Page = None
        self.site_memory = self._load_json(SITE_MEMORY_PATH)
        self._launched = False
        self._init_learning()
        self._init_known_sites()

    # ── 도메인 → 사이트명 (자동 판별용) ──
    DOMAIN_TO_SITE = {
        "gmarket": "G마켓", "g-market": "G마켓",
        "auction": "옥션", "coupang": "쿠팡",
        "11st": "11번가", "11street": "11번가",
        "ssg": "SSG", "shinsegae": "SSG",
        "tmon": "티몬", "wemakeprice": "위메프",
        "naver": "네이버쇼핑", "shopping.naver": "네이버쇼핑",
        "kurly": "마켓컬리", "oliveyoung": "올리브영",
        "lotteon": "롯데온", "interpark": "인터파크",
        "hmall": "현대Hmall", "gsshop": "GS샵",
    }

    def _detect_site_from_url(self, url: str) -> str:
        """URL에서 사이트명 자동 판별"""
        if not url:
            return ""
        domain = urlparse(url).netloc.lower().replace("www.", "")
        for key, name in self.DOMAIN_TO_SITE.items():
            if key in domain:
                return name
        return domain.split(".")[0] if domain else ""

    def _detect_site(self, url: str) -> str:
        """URL에서 사이트명 자동 판별 (_detect_site_from_url 별칭)"""
        return self._detect_site_from_url(url)

    PRODUCT_PAGE_PATTERNS = [
        "item.gmarket.co.kr", "goods.gmarket.co.kr",
        "www.coupang.com/vp/products", "buy.11st.co.kr",
        "/Item?", "/goods/", "/product/", "/vp/products/",
        "shopping.naver.com/product", "item.auction.co.kr",
        "www.lotteon.com/p/product", "display.maris.com",
        "www.oliveyoung.co.kr/store/goods",
    ]
    SKIP_TEXTS = [
        "쿠폰", "팝업닫기", "닫기", "close", "99+", "쿠폰받기",
        "쿠폰적용가", "프라임상품", "광고", "노출보장",
        "쿠폰 적용하기", "쿠폰적용",
    ]

    def _get_domain(self, url: str) -> str:
        try:
            return urlparse(url).netloc.lower().replace("www.", "")
        except Exception:
            return ""

    def _is_product_page(self, url: str) -> bool:
        return any(p in (url or "") for p in self.PRODUCT_PAGE_PATTERNS)

    def _should_skip(self, text: str, sel: str) -> bool:
        t = (text or "").lower()
        for p in self.SKIP_TEXTS:
            if p.lower() in t:
                return True
        if not text and sel in ("html.js", "div#__next", "div.box__head-content"):
            return True
        return False

    def _generate_flow_id(self) -> str:
        return f"flow_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{random.randint(100, 999)}"

    def _init_learning(self):
        """__init__ 끝에서 호출 — 학습 상태 초기화 (v6)"""
        self._learning_active = False
        self._learning_site = ""
        self._learning_product = ""
        self._learning_steps = []
        self._learning_start_url = ""
        self._learning_start_time = None
        self._learning_urls_visited = []
        self._learning_price_info = {}
        self._learning_page_handler = None
        self._learn_clicks = []
        self._learn_urls = []
        self._learn_exposed = False
        self._learn_site = ""
        self._learn_domain = ""
        self._learn_product = ""
        self._learn_account_id = ""
        self._learn_account_alias = ""
        self._learn_product_url = ""
        self._learn_quantity = 1

    def _load_json(self, path, default=None):
        if default is None:
            default = {}
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return default
        return default

    def _save_json(self, path, data):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def get_user_memory(self):
        """매번 최신 user_memory.json을 읽어옴"""
        return self._load_json(USER_MEMORY_PATH, {
            "sites": [], "accounts": {}, "cards": [],
            "site_card_mapping": {}, "delivery": {}, "preferences": {},
        })

    def _init_known_sites(self):
        """자주 사용하는 사이트의 알려진 셀렉터 사전 등록"""
        known = {
            "G마켓": {
                "login": {
                    "login_url": "https://signinssl.gmarket.co.kr/login/login",
                    "id_selector": "input#id",
                    "pw_selector": "input#pwd",
                    "pw_method": "js_set",
                    "submit_selector": "button[type='submit'], input.button_login",
                    "updated_at": "preset",
                },
            },
            "지마켓": {
                "login": {
                    "login_url": "https://signinssl.gmarket.co.kr/login/login",
                    "id_selector": "input#id",
                    "pw_selector": "input#pwd",
                    "pw_method": "js_set",
                    "submit_selector": "button[type='submit'], input.button_login",
                    "updated_at": "preset",
                },
            },
            "쿠팡": {
                "login": {
                    "login_url": "https://login.coupang.com/login/login.pang",
                    "id_selector": "input#login-email-input",
                    "pw_selector": "input#login-password-input",
                    "pw_method": "type",
                    "submit_selector": "button.login__button",
                    "updated_at": "preset",
                },
            },
            "11번가": {
                "login": {
                    "login_url": "https://login.11st.co.kr/auth/front/login.tmall",
                    "id_selector": "input#memId",
                    "pw_selector": "input#memPw",
                    "pw_method": "type",
                    "submit_selector": "button.btn_login",
                    "updated_at": "preset",
                },
            },
        }
        self.site_memory = self._load_json(SITE_MEMORY_PATH)
        changed = False
        for site, data in known.items():
            if site not in self.site_memory:
                self.site_memory[site] = data
                changed = True
            elif "login" not in self.site_memory[site]:
                self.site_memory[site]["login"] = data["login"]
                changed = True
            elif self.site_memory[site]["login"].get("updated_at") == "preset":
                self.site_memory[site]["login"] = data["login"]
                changed = True
        if changed:
            self._save_json(SITE_MEMORY_PATH, self.site_memory)

    # ──────────────────────────────────────────────
    # 유연한 사이트/계정/카드 매칭 (이름, 도메인, URL 모두 검색)
    # ──────────────────────────────────────────────
    def _normalize(self, text: str) -> str:
        """비교를 위한 정규화: 소문자, 공백 제거, 특수문자 제거"""
        if not text:
            return ""
        return re.sub(r"[^a-z0-9가-힣]", "", text.lower())

    def _match_site(self, query: str) -> dict:
        """
        사이트 이름, 도메인, URL 중 하나라도 매칭되면 반환.
        'gmarket.co.kr', 'G마켓', '지마켓', 'gmarket' 모두 매칭됨.
        """
        mem = self.get_user_memory()
        sites = mem.get("sites", [])
        query_norm = self._normalize(query)

        for site in sites:
            name_norm = self._normalize(site.get("name", ""))
            domain_norm = self._normalize(site.get("domain", ""))
            url_norm = self._normalize(site.get("url", ""))
            if query_norm in (name_norm, domain_norm):
                return site
            if query_norm and query_norm in url_norm:
                return site

        for site in sites:
            name_norm = self._normalize(site.get("name", ""))
            domain_norm = self._normalize(site.get("domain", ""))
            url_norm = self._normalize(site.get("url", ""))
            searchable = f"{name_norm} {domain_norm} {url_norm}"
            if query_norm in searchable or any(
                part in query_norm for part in [name_norm, domain_norm] if part
            ):
                return site

        alias_map = {
            "지마켓": ["gmarket", "g마켓", "지마켓"],
            "g마켓": ["gmarket", "지마켓", "g마켓"],
            "gmarket": ["g마켓", "지마켓", "gmarket"],
            "쿠팡": ["coupang", "쿠팡"],
            "coupang": ["쿠팡", "coupang"],
            "11번가": ["11st", "11번가", "십일번가"],
            "옥션": ["auction", "옥션"],
            "auction": ["옥션", "auction"],
            "위메프": ["wemakeprice", "위메프"],
            "티몬": ["tmon", "티몬"],
        }
        query_aliases = alias_map.get(query_norm, [query_norm])
        for site in sites:
            name_norm = self._normalize(site.get("name", ""))
            domain_norm = self._normalize(site.get("domain", ""))
            for alias in query_aliases:
                alias_n = self._normalize(alias)
                if alias_n in name_norm or alias_n in domain_norm or name_norm in alias_n:
                    return site

        return {}

    def _match_account_key(self, query: str) -> str:
        """accounts 딕셔너리에서 query와 매칭되는 키 반환"""
        mem = self.get_user_memory()
        accounts = mem.get("accounts", {})
        query_norm = self._normalize(query)

        for key in accounts:
            if self._normalize(key) == query_norm:
                return key

        for key in accounts:
            key_norm = self._normalize(key)
            if query_norm in key_norm or key_norm in query_norm:
                return key

        site = self._match_site(query)
        if site:
            site_name = site.get("name", "")
            for key in accounts:
                if self._normalize(key) == self._normalize(site_name):
                    return key
                if self._normalize(site_name) in self._normalize(key) or self._normalize(key) in self._normalize(site_name):
                    return key

        alias_map = {
            "지마켓": ["g마켓", "gmarket"],
            "g마켓": ["지마켓", "gmarket"],
            "gmarket": ["g마켓", "지마켓"],
            "gmarketcokr": ["g마켓", "지마켓", "gmarket"],
        }
        if "." in query:
            alias_map.setdefault(query_norm, ["g마켓", "지마켓", "gmarket"])
        for alias in alias_map.get(query_norm, []):
            for key in accounts:
                if self._normalize(key) == self._normalize(alias):
                    return key
        if "." in query:
            for key in accounts:
                if self._normalize(key) in query_norm or query_norm.replace(".", "") in self._normalize(key):
                    return key

        return ""

    def _resolve_site_name(self, domain_or_name: str) -> str:
        """도메인/이름 → 사이트 표시 이름 (유연 매칭)"""
        site = self._match_site(domain_or_name or "")
        return site.get("name", domain_or_name) if site else (domain_or_name or "")

    def get_account(self, site_name: str) -> dict:
        """실시간으로 최신 계정 정보 반환 — 유연한 매칭"""
        mem = self.get_user_memory()
        accounts = mem.get("accounts", {})

        matched_key = self._match_account_key(site_name)
        if matched_key:
            return accounts[matched_key]

        return {}

    def get_site_url(self, site_name: str) -> str:
        """실시간으로 최신 사이트 URL 반환 — 유연한 매칭"""
        site = self._match_site(site_name)
        if site:
            return site.get("url", "") or ("https://" + (site.get("domain", "") or ""))
        return ""

    def get_card_for_site(self, site_name: str) -> dict:
        """실시간으로 해당 사이트에 매핑된 카드 정보 반환 — 유연한 매칭"""
        mem = self.get_user_memory()
        mapping = mem.get("site_card_mapping", {})

        matched_site = self._match_site(site_name)
        site_display_name = matched_site.get("name", site_name) if matched_site else site_name

        alias = ""
        for key in mapping:
            if self._normalize(key) == self._normalize(site_display_name):
                alias = mapping[key]
                break
            if self._normalize(site_name) in self._normalize(key) or self._normalize(key) in self._normalize(site_name):
                alias = mapping[key]
                break

        if not alias:
            return {}

        for card in mem.get("cards", []):
            if card.get("alias", "") == alias:
                return card
        return {}

    # ──────────────────────────────────────────────
    # 브라우저 실행 — 실제 Chrome 사용 (봇 감지 근본 우회)
    # ──────────────────────────────────────────────
    async def launch(self):
        if self._launched and self.page and not self.page.is_closed():
            return

        self.playwright = await async_playwright().start()

        chrome_paths = [
            os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ]
        chrome_exe = None
        for p in chrome_paths:
            if os.path.exists(p):
                chrome_exe = p
                break

        user_data_dir = os.path.join(os.path.expanduser("~"), ".ai_assistant_chrome")
        os.makedirs(user_data_dir, exist_ok=True)

        launch_args = [
            "--disable-blink-features=AutomationControlled",
            "--disable-infobars",
            "--disable-dev-shm-usage",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-popup-blocking",
            "--window-size=1366,768",
        ]

        if chrome_exe:
            self.context = await self.playwright.chromium.launch_persistent_context(
                user_data_dir=user_data_dir,
                executable_path=chrome_exe,
                headless=False,
                args=launch_args,
                locale="ko-KR",
                timezone_id="Asia/Seoul",
                viewport={"width": 1366, "height": 768},
                color_scheme="light",
                ignore_https_errors=True,
            )
        else:
            self.context = await self.playwright.chromium.launch_persistent_context(
                user_data_dir=user_data_dir,
                headless=False,
                args=launch_args,
                locale="ko-KR",
                timezone_id="Asia/Seoul",
                viewport={"width": 1366, "height": 768},
                color_scheme="light",
                ignore_https_errors=True,
            )

        await self.context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            delete window.__playwright;
            delete window.__pw_manual;
            if (!window.chrome) window.chrome = {};
            if (!window.chrome.runtime) {
                window.chrome.runtime = {
                    connect: function(){},
                    sendMessage: function(){},
                    onMessage: { addListener: function(){} }
                };
            }
            const origQuery = window.navigator.permissions.query.bind(window.navigator.permissions);
            window.navigator.permissions.query = (params) =>
                params.name === 'notifications'
                    ? Promise.resolve({ state: Notification.permission })
                    : origQuery(params);
        """)

        pages = self.context.pages
        if pages:
            self.page = pages[0]
        else:
            self.page = await self.context.new_page()

        self._launched = True

    async def start(self, headless=False):
        """기존 호환: start() → launch()"""
        await self.launch()

    async def _human_delay(self, min_ms=300, max_ms=800):
        await asyncio.sleep(random.uniform(min_ms / 1000, max_ms / 1000))

    async def _human_type(self, selector: str, text: str):
        element = await self.page.query_selector(selector)
        if not element:
            return False
        await element.click()
        await self._human_delay(200, 400)
        await element.fill("")
        await self._human_delay(100, 200)
        for char in text:
            await element.type(char, delay=random.uniform(50, 150))
        return True

    async def _human_click(self, selector_or_locator):
        """selector(str) 또는 locator/element 허용"""
        if isinstance(selector_or_locator, str):
            element = await self.page.query_selector(selector_or_locator)
        else:
            element = selector_or_locator
        if not element:
            return False
        try:
            box = await element.bounding_box()
        except Exception:
            box = None
        if box:
            x = box["x"] + box["width"] * random.uniform(0.3, 0.7)
            y = box["y"] + box["height"] * random.uniform(0.3, 0.7)
            await self.page.mouse.move(x, y, steps=random.randint(5, 15))
            await self._human_delay(100, 300)
            await self.page.mouse.click(x, y)
        else:
            await element.click()
        await self._human_delay(300, 600)
        return True

    async def _random_scroll(self):
        scroll_amount = random.randint(100, 400)
        await self.page.mouse.wheel(0, scroll_amount)
        await self._human_delay(500, 1000)

    async def _random_mouse_movement(self):
        x = random.randint(100, 1200)
        y = random.randint(100, 600)
        await self.page.mouse.move(x, y, steps=random.randint(10, 25))
        await self._human_delay(200, 500)

    async def navigate(self, url_or_site_name: str) -> dict:
        await self.launch()

        url = url_or_site_name
        if not url.startswith("http"):
            found_url = self.get_site_url(url_or_site_name)
            if found_url:
                url = found_url
            else:
                url = f"https://www.{url_or_site_name}"

        is_gmarket = any(kw in url.lower() for kw in ["gmarket", "auction", "esmplus"])

        if is_gmarket:
            try:
                current_url = self.page.url or ""
                if "gmarket" not in current_url.lower():
                    await self.page.goto("https://www.naver.com", wait_until="domcontentloaded", timeout=15000)
                    await self._human_delay(1000, 2000)
                    await self._random_mouse_movement()
                    await self._human_delay(500, 1000)
            except Exception:
                pass

        try:
            await self._random_mouse_movement()
        except Exception:
            pass

        await self.page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await self._human_delay(1500, 3000)

        if is_gmarket:
            await self._handle_gmarket_bot_check()
        else:
            await self._check_and_bypass_bot_detection()

        title = await self.page.title()
        return {"success": True, "url": self.page.url, "title": title}

    async def _handle_gmarket_bot_check(self):
        """G마켓 전용 봇 감지 우회"""
        content = await self.page.content()
        if "봇의 동작과 유사" not in content and "사용자 활동 검토" not in content:
            return
        await self._human_delay(3000, 5000)
        for _ in range(3):
            await self._random_mouse_movement()
            await self._human_delay(800, 1500)
        await self._random_scroll()
        await self._human_delay(2000, 3000)
        keywords = ["확인", "계속", "Continue", "홈으로"]
        for sel in ["button", "a", "input[type='button']", "input[type='submit']"]:
            try:
                elements = await self.page.query_selector_all(sel)
                for el in elements:
                    try:
                        if not await el.is_visible():
                            continue
                        text = (await el.inner_text()).strip()
                        if not any(kw in text for kw in keywords):
                            continue
                        box = await el.bounding_box()
                        if box:
                            x = box["x"] + box["width"] * random.uniform(0.3, 0.7)
                            y = box["y"] + box["height"] * random.uniform(0.3, 0.7)
                            await self.page.mouse.move(x, y, steps=random.randint(5, 15))
                            await self._human_delay(100, 300)
                            await self.page.mouse.click(x, y)
                            await self._human_delay(2000, 3000)
                            return
                    except Exception:
                        continue
            except Exception:
                continue
        await self._human_delay(3000, 5000)
        await self.page.goto("https://www.gmarket.co.kr", wait_until="domcontentloaded", timeout=30000)
        await self._human_delay(2000, 3000)

    async def navigate_to_product(self, url: str):
        """기존 호환: URL로 이동 후 제목 반환"""
        r = await self.navigate(url)
        return r.get("title", "")

    async def _check_and_bypass_bot_detection(self):
        content = await self.page.content()
        bot_keywords = [
            "봇의 동작과 유사", "사용자 활동 검토", "bot detection",
            "captcha", "recaptcha", "challenge", "보안 검증",
            "자동화된 요청", "비정상적인 트래픽",
        ]
        is_bot_page = any(kw in content.lower() for kw in bot_keywords)
        if is_bot_page:
            await self._human_delay(2000, 4000)
            await self._random_mouse_movement()
            await self._random_scroll()
            await self._human_delay(1000, 2000)
            await self._random_mouse_movement()
            for sel in ["input[type='checkbox']", ".recaptcha-checkbox", "#recaptcha-anchor"]:
                try:
                    el = await self.page.query_selector(sel)
                    if el and await el.is_visible():
                        await self._human_click(sel)
                        await self._human_delay(2000, 3000)
                        break
                except Exception:
                    continue
            for sel in ["button:has-text('확인')", "button:has-text('계속')", "a:has-text('확인')"]:
                try:
                    el = await self.page.query_selector(sel)
                    if el and await el.is_visible():
                        await self._human_click(sel)
                        await self._human_delay(2000, 3000)
                        break
                except Exception:
                    continue

    # ──────────────────────────────────────────────
    # 로그인 — 단계별 + 학습 기반 + 클립보드 방식
    # ──────────────────────────────────────────────
    async def _ensure_logged_in(self, site_name: str = "") -> bool:
        """구매 관련 액션 전 로그인 확인. 미로그인이면 auto_login 시도."""
        if not self.page:
            return False
        url = self.page.url if self.page else ""
        detected = self._detect_site_from_url(url) or site_name
        if not detected:
            return False
        account = self.get_account(detected)
        if isinstance(account, list):
            account = account[0] if account else {}
        if not account or not account.get("id"):
            return False
        try:
            has_mypage = await self.page.evaluate("""() => {
                const texts = ['마이페이지','로그아웃','MY','mypage','logout'];
                const el = document.body?.innerText || '';
                return texts.some(t => el.toLowerCase().includes(t.toLowerCase()));
            }""")
            if has_mypage:
                return True
            needs_login = await self.page.evaluate("""() => {
                const loginTexts = ['로그인','로그 인','Sign in','Login'];
                const els = document.querySelectorAll('a, button');
                for (const el of els) {
                    const t = (el.innerText || '').trim();
                    if (loginTexts.some(lt => t.includes(lt))) {
                        const rect = el.getBoundingClientRect();
                        if (rect.width > 0 && rect.height > 0) return true;
                    }
                }
                return false;
            }""")
            if needs_login:
                result = await self.auto_login(detected)
                return result.get("success", False)
        except Exception:
            pass
        return True

    async def auto_login(self, site_name: str) -> dict:
        """로그인 — 학습된 셀렉터 우선 사용, 없으면 자동 탐색"""
        await self.launch()

        account = self.get_account(site_name)
        if not account or not account.get("id"):
            return {
                "success": False,
                "message": f"'{site_name}' 계정 정보 없음. "
                           f"등록된 계정: {list(self.get_user_memory().get('accounts', {}).keys())}",
            }

        user_id = account["id"]
        password = account.get("pw", "")

        site = self._match_site(site_name)
        site_display = site.get("name", site_name) if site else site_name
        site_url = site.get("url", "") if site else self.get_site_url(site_name)

        current_url = self.page.url if self.page.url else ""
        if site_display.lower() not in current_url.lower() and site_name.lower() not in current_url.lower():
            if site_url:
                await self.navigate(site_url)
            else:
                await self.navigate(site_name)

        learned = self._get_learned_login(site_display)
        if learned:
            result = await self._login_with_learned(learned, user_id, password, site_display)
            if result.get("success"):
                return result

        await self._go_to_login_page()
        await self._human_delay(1500, 2500)

        id_result = await self._fill_field("id", user_id, site_display)
        pw_result = await self._fill_password(password, site_display)
        submit_result = await self._click_login_button(site_display)

        await self._human_delay(2000, 3000)
        await self._check_and_bypass_bot_detection()

        success = id_result and pw_result
        return {
            "success": success,
            "id_filled": id_result,
            "pw_filled": pw_result,
            "submit_clicked": submit_result,
            "message": "로그인 완료" if success else "일부 필드 입력 실패 — 수동 학습이 필요합니다",
            "url": self.page.url,
            "hint": "" if success else (
                "settings_ui '학습 데이터' 탭에서 수동 셀렉터를 등록하거나, "
                "'teach_selector' 명령으로 학습시켜주세요."
            ),
        }

    async def _go_to_login_page(self):
        """로그인 페이지/버튼 탐색"""
        login_selectors = [
            "a:has-text('로그인')", "a:has-text('로그 인')",
            "a:has-text('Sign In')", "a:has-text('Login')",
            "button:has-text('로그인')",
            "[class*='login'] a", "[class*='signin'] a",
            "[href*='login']", "[href*='signin']",
            "a[class*='member']",
        ]
        for sel in login_selectors:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    await self._human_click(sel)
                    await self._human_delay(1500, 2500)
                    return True
            except Exception:
                continue
        return False

    async def _fill_field(self, field_type: str, value: str, site_name: str) -> bool:
        """ID 또는 일반 텍스트 필드 입력"""
        if field_type == "id":
            selectors = [
                "input[name='id']", "input[name='userId']",
                "input[name='username']", "input[name='email']",
                "input[name='user_id']", "input[name='loginId']",
                "input[name='member_id']", "input[name='login_id']",
                "input[type='email']",
                "input[id*='id' i]", "input[id*='user' i]",
                "input[id*='email' i]", "input[id*='login' i]",
                "input[placeholder*='아이디' i]",
                "input[placeholder*='이메일' i]",
                "input[placeholder*='ID' i]",
            ]
        else:
            selectors = []

        for sel in selectors:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    await el.click()
                    await self._human_delay(200, 400)
                    await el.fill("")
                    await self._human_delay(100, 200)
                    for char in value:
                        await el.type(char, delay=random.uniform(50, 120))
                    self._save_learned_selector(site_name, f"{field_type}_selector", sel)
                    return True
            except Exception:
                continue

        try:
            inputs = await self.page.query_selector_all("input:visible")
            for inp in inputs:
                inp_type = await inp.get_attribute("type") or "text"
                if inp_type in ("text", "email", "tel", ""):
                    if await inp.is_visible():
                        await inp.click()
                        await inp.fill("")
                        for char in value:
                            await inp.type(char, delay=random.uniform(50, 120))
                        return True
        except Exception:
            pass
        return False

    async def _fill_password(self, password: str, site_name: str) -> bool:
        """비밀번호 입력 — type → JS 설정 → 클립보드 → JS 한 글자씩 순차 시도"""
        pw_selectors = [
            "input[type='password']",
            "input[name='pw']", "input[name='password']",
            "input[name='passwd']", "input[name='user_pw']",
            "input[name='pass']", "input[name='login_pw']",
            "input[id*='pass' i]", "input[id*='pw' i]",
            "input[placeholder*='비밀번호' i]",
            "input[placeholder*='Password' i]",
        ]
        learned_sel = self._get_learned_selector(site_name, "pw_selector")
        if learned_sel:
            pw_selectors.insert(0, learned_sel)

        for sel in pw_selectors:
            try:
                el = await self.page.query_selector(sel)
                if not el or not await el.is_visible():
                    continue

                try:
                    await el.click()
                    await self._human_delay(300, 500)
                    await el.fill("")
                    await self._human_delay(100, 200)
                    for char in password:
                        await el.type(char, delay=random.uniform(60, 140))
                    await self._human_delay(200, 300)
                    val = await el.evaluate("el => el.value")
                    if val and len(val) > 0:
                        self._save_learned_selector(site_name, "pw_selector", sel)
                        self._save_learned_selector(site_name, "pw_method", "type")
                        return True
                except Exception:
                    pass

                try:
                    await el.click()
                    await self._human_delay(200, 300)
                    await el.evaluate("(el, pw) => { el.value = pw; el.dispatchEvent(new Event('input', {bubbles: true})); el.dispatchEvent(new Event('change', {bubbles: true})); el.dispatchEvent(new KeyboardEvent('keyup', {bubbles: true})); }", password)
                    await self._human_delay(200, 300)
                    val = await el.evaluate("el => el.value")
                    if val and len(val) > 0:
                        self._save_learned_selector(site_name, "pw_selector", sel)
                        self._save_learned_selector(site_name, "pw_method", "js_set")
                        return True
                except Exception:
                    pass

                try:
                    await el.click()
                    await self._human_delay(200, 300)
                    await el.fill("")
                    await self.page.evaluate("(pw) => navigator.clipboard.writeText(pw).catch(()=>{})", password)
                    await self._human_delay(100, 200)
                    await el.press("Control+KeyA")
                    await self._human_delay(50, 100)
                    await el.press("Control+KeyV")
                    await self._human_delay(300, 500)
                    val = await el.evaluate("el => el.value")
                    if val and len(val) > 0:
                        self._save_learned_selector(site_name, "pw_selector", sel)
                        self._save_learned_selector(site_name, "pw_method", "clipboard")
                        return True
                except Exception:
                    pass

                try:
                    await el.click()
                    await el.fill("")
                    for char in password:
                        await el.evaluate("(el, c) => { el.value += c; el.dispatchEvent(new Event('input', {bubbles: true})); }", char)
                        await self._human_delay(30, 80)
                    await el.evaluate("el => el.dispatchEvent(new Event('change', {bubbles: true}))")
                    val = await el.evaluate("el => el.value")
                    if val and len(val) > 0:
                        self._save_learned_selector(site_name, "pw_selector", sel)
                        self._save_learned_selector(site_name, "pw_method", "js_char")
                        return True
                except Exception:
                    pass

            except Exception:
                continue
        return False

    async def _click_login_button(self, site_name: str) -> bool:
        """로그인 버튼 클릭"""
        learned_sel = self._get_learned_selector(site_name, "submit_selector")
        submit_selectors = []
        if learned_sel:
            submit_selectors.append(learned_sel)
        submit_selectors.extend([
            "button[type='submit']",
            "input[type='submit']",
            "button:has-text('로그인')",
            "button:has-text('Login')",
            "button:has-text('Sign In')",
            "a:has-text('로그인')",
            "[class*='login'][class*='btn']",
            "[class*='btn'][class*='login']",
            "[class*='submit']",
            "button[class*='login']",
        ])
        for sel in submit_selectors:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    await self._human_click(sel)
                    self._save_learned_selector(site_name, "submit_selector", sel)
                    return True
            except Exception:
                continue
        return False

    async def _login_with_learned(self, learned: dict, user_id: str, password: str, site_name: str) -> dict:
        """이전에 학습된 셀렉터로 로그인 시도"""
        try:
            login_url = learned.get("login_url")
            if login_url:
                await self.page.goto(login_url, wait_until="domcontentloaded", timeout=15000)
                await self._human_delay(1500, 2500)
            else:
                await self._go_to_login_page()
                await self._human_delay(1500, 2500)

            id_ok = False
            id_sel = learned.get("id_selector")
            if id_sel:
                try:
                    el = await self.page.query_selector(id_sel)
                    if el and await el.is_visible():
                        await el.click()
                        await el.fill("")
                        for char in user_id:
                            await el.type(char, delay=random.uniform(50, 120))
                        id_ok = True
                except Exception:
                    pass

            pw_ok = False
            pw_sel = learned.get("pw_selector")
            pw_method = learned.get("pw_method", "type")
            if pw_sel:
                try:
                    el = await self.page.query_selector(pw_sel)
                    if el and await el.is_visible():
                        await el.click()
                        await self._human_delay(200, 400)
                        await el.fill("")
                        if pw_method == "js_set":
                            await el.evaluate("(el, pw) => { el.value = pw; el.dispatchEvent(new Event('input', {bubbles: true})); el.dispatchEvent(new Event('change', {bubbles: true})); }", password)
                        elif pw_method == "js_char":
                            for char in password:
                                await el.evaluate("(el, c) => { el.value += c; el.dispatchEvent(new Event('input', {bubbles: true})); }", char)
                                await self._human_delay(30, 80)
                        elif pw_method == "clipboard":
                            await self.page.evaluate("(pw) => navigator.clipboard.writeText(pw).catch(()=>{})", password)
                            await el.press("Control+KeyA")
                            await el.press("Control+KeyV")
                        else:
                            for char in password:
                                await el.type(char, delay=random.uniform(60, 140))
                        val = await el.evaluate("el => el.value")
                        pw_ok = val and len(val) > 0
                except Exception:
                    pass

            if learned.get("submit_selector"):
                try:
                    el = await self.page.query_selector(learned["submit_selector"])
                    if el and await el.is_visible():
                        await self._human_click(learned["submit_selector"])
                except Exception:
                    pass

            await self._human_delay(2000, 3000)
            return {
                "success": id_ok and pw_ok,
                "message": "학습된 셀렉터로 로그인" if (id_ok and pw_ok) else "학습된 셀렉터 실패, 재학습 필요",
                "url": self.page.url,
            }
        except Exception as e:
            return {"success": False, "message": f"학습 로그인 실패: {e}"}

    async def teach_selector(self, site_name: str, field: str, selector: str) -> dict:
        """사용자가 수동으로 셀렉터를 알려줌. field: id, pw, submit, search, login_url 등"""
        site = self._match_site(site_name)
        display_name = site.get("name", site_name) if site else site_name

        if field == "login_url":
            self._save_learned_selector(display_name, "login_url", selector)
            return {"success": True, "message": f"{display_name} 로그인 URL 학습됨: {selector}"}

        if self.page and not self.page.is_closed():
            try:
                el = await self.page.query_selector(selector)
                if el:
                    is_visible = await el.is_visible()
                    tag = await el.evaluate("el => el.tagName")
                    self._save_learned_selector(display_name, f"{field}_selector", selector)
                    return {
                        "success": True,
                        "message": f"{display_name} {field} 셀렉터 학습됨: {selector} (태그: {tag}, 보임: {is_visible})",
                    }
                self._save_learned_selector(display_name, f"{field}_selector", selector)
                return {
                    "success": True,
                    "message": f"{display_name} {field} 셀렉터 저장됨 (현재 페이지에서 미발견, 다음에 시도): {selector}",
                }
            except Exception as e:
                self._save_learned_selector(display_name, f"{field}_selector", selector)
                return {"success": True, "message": f"저장됨 (검증 실패: {e}): {selector}"}
        self._save_learned_selector(display_name, f"{field}_selector", selector)
        return {"success": True, "message": f"{display_name} {field} 셀렉터 저장됨: {selector}"}

    async def detect_page_inputs(self) -> dict:
        """현재 페이지의 모든 input/button 요소를 스캔 — 수동 학습 도우미"""
        if not self.page or self.page.is_closed():
            return {"success": False, "message": "브라우저가 열려있지 않습니다"}

        inputs = []
        try:
            elements = await self.page.query_selector_all("input, button, select, textarea")
            for i, el in enumerate(elements):
                try:
                    info = await el.evaluate("""el => {
                        const rect = el.getBoundingClientRect();
                        return {
                            tag: el.tagName,
                            type: el.type || '',
                            name: el.name || '',
                            id: el.id || '',
                            class: el.className || '',
                            placeholder: el.placeholder || '',
                            value: el.type === 'password' ? '***' : (el.value || '').substring(0, 30),
                            visible: rect.width > 0 && rect.height > 0,
                            text: el.innerText ? el.innerText.substring(0, 50) : ''
                        };
                    }""")
                    if info.get("visible"):
                        if info.get("id"):
                            info["selector"] = f"#{info['id']}"
                        elif info.get("name"):
                            info["selector"] = f"{info['tag'].lower()}[name='{info['name']}']"
                        else:
                            info["selector"] = f"{info['tag'].lower()}[class='{str(info.get('class', ''))[:50]}']"
                        info["index"] = i
                        inputs.append(info)
                except Exception:
                    continue
        except Exception as e:
            return {"success": False, "message": f"스캔 실패: {e}"}

        return {
            "success": True,
            "url": self.page.url,
            "inputs_count": len(inputs),
            "inputs": inputs[:30],
        }

    def _get_learned_login(self, site_name: str) -> dict:
        """학습된 로그인 셀렉터 전체 반환"""
        self.site_memory = self._load_json(SITE_MEMORY_PATH)
        return self.site_memory.get(site_name, {}).get("login", {})

    def _get_learned_selector(self, site_name: str, key: str) -> str:
        """특정 학습 셀렉터 반환"""
        self.site_memory = self._load_json(SITE_MEMORY_PATH)
        return self.site_memory.get(site_name, {}).get("login", {}).get(key, "")

    def _save_learned_selector(self, site_name: str, key: str, value: str):
        """학습 셀렉터 저장"""
        self.site_memory = self._load_json(SITE_MEMORY_PATH)
        if site_name not in self.site_memory:
            self.site_memory[site_name] = {}
        if "login" not in self.site_memory[site_name]:
            self.site_memory[site_name]["login"] = {}
        self.site_memory[site_name]["login"][key] = value
        self.site_memory[site_name]["login"]["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self._save_json(SITE_MEMORY_PATH, self.site_memory)

    async def search_product(self, keyword: str) -> dict:
        await self.launch()
        await self._ensure_logged_in("")
        await self._random_mouse_movement()
        search_selectors = [
            "input[name='keyword']", "input[name='query']", "input[name='search']", "input[name='q']",
            "input[id*='search' i]", "input[placeholder*='검색' i]", "input[type='search']",
        ]
        filled = False
        for sel in search_selectors:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    await self._human_type(sel, keyword)
                    filled = True
                    await self._human_delay(300, 500)
                    await self.page.keyboard.press("Enter")
                    break
            except Exception:
                continue
        if not filled:
            return {"success": False, "message": "검색 필드를 찾을 수 없습니다"}
        await self._human_delay(2000, 3000)
        await self._check_and_bypass_bot_detection()
        await self._random_scroll()
        title = await self.page.title()
        return {"success": True, "keyword": keyword, "url": self.page.url, "title": title, "message": f"검색: {keyword}"}

    # ═══════════════════════════════════════════════════
    #  학습 모드 v6 — 확실한 저장 + 계정/수량 구분
    # ═══════════════════════════════════════════════════

    async def _setup_expose(self):
        """한 번만 설치 — 네비게이션에서도 살아남음"""
        if getattr(self, "_learn_exposed", False):
            return

        async def _on_click(data_json: str):
            if not self._learning_active:
                return
            try:
                data = json.loads(data_json)
                url = data.get("url", "")
                if url and self._is_product_page(url) and not getattr(self, "_learn_product_url", ""):
                    self._learn_product_url = url
                    print(f"[LEARN] 📌 상품 URL: {url[:80]}", flush=True)
                self._learn_clicks.append(data)
                if url and url not in self._learn_urls:
                    self._learn_urls.append(url)
                print(f"[LEARN✓] #{len(self._learn_clicks)}: "
                      f"{data.get('tag','?')} '{data.get('text','')[:35]}' "
                      f"sel={data.get('sel','')[:40]}", flush=True)
            except Exception as e:
                print(f"[LEARN] 오류: {e}", flush=True)

        try:
            await self.page.expose_function("__aiClick", _on_click)
            self._learn_exposed = True
        except Exception as e:
            if "already" in str(e).lower():
                self._learn_exposed = True
            else:
                print(f"[LEARN] expose 오류: {e}", flush=True)

    async def _install_listener(self):
        """add_init_script: 모든 페이지 이동 시 자동 재주입"""
        js = """
        (() => {
            if (window.__aiClickInstalled) return;
            window.__aiClickInstalled = true;

            document.addEventListener('click', (e) => {
                try {
                    const el = e.target.closest(
                        'a,button,input[type=submit],input[type=button],' +
                        '[role=button],[onclick],label,span[class],div[class]'
                    ) || e.target;

                    let sel = '';
                    if (el.id) {
                        sel = '#' + el.id;
                    } else {
                        const cn = (typeof el.className === 'string')
                            ? el.className.trim().split(/\\s+/)
                                .filter(c => c && c.length < 40 && !c.includes('hover') && !c.includes('active') && !c.includes('focus'))
                                .slice(0, 3).join('.')
                            : '';
                        if (cn) sel = el.tagName.toLowerCase() + '.' + cn;
                        else sel = el.tagName.toLowerCase();
                    }

                    function getXPath(el) {
                        if (el.id) return '//*[@id="' + el.id + '"]';
                        const parts = [];
                        while (el && el.nodeType === 1) {
                            let idx = 0;
                            let sib = el.previousSibling;
                            while (sib) {
                                if (sib.nodeType === 1 && sib.tagName === el.tagName) idx++;
                                sib = sib.previousSibling;
                            }
                            parts.unshift(el.tagName.toLowerCase() + '[' + (idx + 1) + ']');
                            el = el.parentNode;
                        }
                        return '/' + parts.join('/');
                    }

                    const r = el.getBoundingClientRect();
                    const data = {
                        sel: sel,
                        xpath: getXPath(el),
                        tag: el.tagName.toLowerCase(),
                        text: (el.textContent || '').trim().slice(0, 100),
                        href: el.href || el.closest('a')?.href || '',
                        url: location.href,
                        x: Math.round(r.x + r.width / 2),
                        y: Math.round(r.y + r.height / 2),
                        w: Math.round(r.width),
                        h: Math.round(r.height),
                        t: new Date().toISOString()
                    };

                    if (typeof window.__aiClick === 'function') {
                        window.__aiClick(JSON.stringify(data));
                    }
                } catch(e) {}
            }, true);

            let lastUrl = location.href;
            const obs = new MutationObserver(() => {
                if (location.href !== lastUrl) {
                    const nav = {
                        sel: '__navigation__',
                        tag: 'nav',
                        text: '',
                        href: location.href,
                        url: lastUrl,
                        x: 0, y: 0, w: 0, h: 0,
                        t: new Date().toISOString()
                    };
                    if (typeof window.__aiClick === 'function') {
                        window.__aiClick(JSON.stringify(nav));
                    }
                    lastUrl = location.href;
                }
            });
            obs.observe(document, {subtree: true, childList: true});
        })();
        """
        try:
            await self.page.add_init_script(js)
            await self.page.evaluate(js)
            print("[LEARN] init_script 설치 완료 (매 페이지 자동 재주입)", flush=True)
        except Exception as e:
            print(f"[LEARN] init_script 오류: {e}", flush=True)

    async def start_learning_mode(self, site_name: str = "", product_name: str = "",
                                   account_id: str = "", account_alias: str = "",
                                   quantity: int = 1) -> dict:
        """학습 모드 시작 — 계정/수량 지원"""
        await self.launch()
        if not self.page:
            return {"success": False, "error": "브라우저가 열려있지 않습니다"}

        self._init_learning()
        self._learning_active = True
        self._learning_start_url = self.page.url or ""
        self._learn_urls = [self.page.url] if self.page.url else []

        if not site_name or site_name.lower() in ("unknown", ""):
            site_name = self._detect_site(self.page.url)
        self._learn_site = site_name or "기타"
        self._learn_domain = self._get_domain(self.page.url)
        self._learn_product = product_name or ""
        self._learn_account_id = account_id or ""
        self._learn_account_alias = account_alias or ""
        self._learn_quantity = quantity

        if not self._learn_account_id and os.path.exists(USER_MEMORY_PATH):
            try:
                mem = self._load_json(USER_MEMORY_PATH)
                accounts = mem.get("accounts", {})
                for key in accounts:
                    if self._learn_site.lower() in (key or "").lower() or (key or "").lower() in self._learn_site.lower():
                        accs = accounts[key]
                        if isinstance(accs, list) and accs:
                            self._learn_account_id = accs[0].get("id", "")
                            self._learn_account_alias = accs[0].get("alias", "")
                        elif isinstance(accs, dict):
                            self._learn_account_id = accs.get("id", "")
                            self._learn_account_alias = accs.get("alias", "")
                        break
            except Exception:
                pass

        await self._setup_expose()
        await self._install_listener()

        try:
            self._learning_page_handler = lambda p: asyncio.ensure_future(self._on_tab(p))
            self.context.on("page", self._learning_page_handler)
        except Exception:
            pass

        info = (f"사이트: {self._learn_site}"
                f"{f', 계정: {self._learn_account_alias or self._learn_account_id}' if self._learn_account_id else ''}"
                f"{f', 상품: {self._learn_product}' if self._learn_product else ''}"
                f"{f', 수량: {quantity}개' if quantity > 1 else ''}")
        print(f"[LEARN] ====== 학습 시작 ======", flush=True)
        print(f"[LEARN] {info}", flush=True)

        return {
            "success": True, "site": self._learn_site,
            "account": self._learn_account_alias or self._learn_account_id,
            "product": self._learn_product, "quantity": quantity,
            "message": f"학습 모드 시작! {info}. 구매 과정을 직접 진행해 주세요. 완료되면 '학습 끝'."
        }

    async def _on_tab(self, new_page):
        """새 탭 열리면 추적 & 리스너 재주입"""
        try:
            await new_page.wait_for_load_state("domcontentloaded", timeout=10000)
            url = new_page.url
            if url not in self._learn_urls:
                self._learn_urls.append(url)
            if self._is_product_page(url) and not getattr(self, "_learn_product_url", ""):
                self._learn_product_url = url
                print(f"[LEARN] 📌 상품 URL(탭): {url[:80]}", flush=True)
            self.page = new_page
            self._learn_exposed = False
            await self._setup_expose()
            await self._install_listener()
        except Exception as e:
            print(f"[LEARN] 탭 오류: {e}", flush=True)

    async def stop_learning_mode(self, quantity: int = 0, total_price: int = 0) -> dict:
        """학습 종료 — flows 배열 구조로 저장"""
        if not self._learning_active:
            return {"success": False, "error": "학습 모드가 활성화되지 않았습니다"}

        self._learning_active = False
        end_url = self.page.url if self.page else ""

        site = self._learn_site
        if not site or site in ("unknown", "기타", ""):
            for u in [end_url, self._learning_start_url] + list(self._learn_urls):
                s = self._detect_site(u)
                if s:
                    site = s
                    break
        if not site:
            site = "기타"
        domain = self._learn_domain or self._get_domain(end_url)

        if end_url and end_url not in self._learn_urls:
            self._learn_urls.append(end_url)

        raw = list(self._learn_clicks)
        product = self._learn_product or ""

        if not product:
            for c in raw:
                text = c.get("text", "").strip()
                href = c.get("href", "")
                if len(text) > 10 and href and not self._should_skip(text, ""):
                    product = text[:80]
                    break

        product_url = getattr(self, "_learn_product_url", "") or ""
        if not product_url:
            for u in self._learn_urls:
                if self._is_product_page(u):
                    product_url = u
                    break

        found_product = False
        steps = []
        for c in raw:
            c_url = c.get("url", "")
            c_sel = c.get("sel", "")

            if c_sel == "__nav__" and c.get("href") and self._is_product_page(c.get("href", "")):
                found_product = True
            if not found_product and c_url and self._is_product_page(c_url):
                found_product = True

            if not found_product:
                continue

            if c_sel == "__nav__":
                steps.append({"type": "navigation", "to_url": c.get("href", ""), "t": c.get("t", "")})
                continue

            text = c.get("text", "")
            if self._should_skip(text, c_sel):
                continue

            steps.append({
                "type": "click", "selector": c_sel, "text": text[:60],
                "href": c.get("href", ""), "url_at": c_url,
                "x": c.get("x", 0), "y": c.get("y", 0), "tag": c.get("tag", ""),
                "t": c.get("t", "")
            })

        price_qty = quantity if quantity > 0 else self._learn_quantity
        price_total = total_price
        price_unit = 0

        if not price_total:
            try:
                pd = await self.page.evaluate("""(() => {
                    const r={qty:0,total:0};
                    const qi=document.querySelector('input[name*=qty],input[name*=quantity],input[id*=qty],input[type=number][min],.quantity input');
                    if(qi){const v=parseInt(qi.value);if(v>0)r.qty=v;}
                    const ps=['.total_price','.price_total','#totalPrice','.order_price','.payment_price','#paymentPrice','.total_payment','.final_price'];
                    for(const s of ps){const el=document.querySelector(s);if(el){const p=parseInt(el.textContent.replace(/[^0-9]/g,''));if(p>100){r.total=p;break;}}}
                    if(!r.total){const m=document.body.innerText.match(/(?:총\\s*(?:금액|결제|상품)|결제\\s*금액|합계)[\\s:]*([0-9,]+)\\s*원/);if(m)r.total=parseInt(m[1].replace(/,/g,''));}
                    return r;
                })()""")
                if pd.get("total"):
                    price_total = pd["total"]
                if pd.get("qty") and pd["qty"] > 0:
                    price_qty = pd["qty"]
            except Exception:
                pass

        if price_total > 0 and price_qty > 0:
            price_unit = round(price_total / price_qty)
        elif price_total > 0:
            price_qty = 1
            price_unit = price_total

        flow_id = self._generate_flow_id()
        flow_entry = {
            "id": flow_id,
            "site": site, "domain": domain,
            "account_id": self._learn_account_id,
            "account_alias": self._learn_account_alias,
            "product": product or "구매흐름",
            "product_url": product_url,
            "start_url": self._learning_start_url, "end_url": end_url,
            "urls": list(self._learn_urls),
            "quantity": price_qty, "unit_price": price_unit, "total_price": price_total,
            "steps": steps, "step_count": len(steps),
            "total_raw_clicks": len(raw),
            "saved_at": datetime.now().isoformat(),
            "last_purchased": None, "purchase_count": 0,
        }

        flows_data = {"flows": []}
        if os.path.exists(PRODUCT_FLOWS_PATH):
            try:
                loaded = self._load_json(PRODUCT_FLOWS_PATH)
                if isinstance(loaded, dict) and "flows" in loaded:
                    flows_data = loaded
                elif isinstance(loaded, dict):
                    for k, v in loaded.items():
                        if isinstance(v, dict):
                            v = dict(v)
                            v["id"] = v.get("id", f"legacy_{str(k)[:20]}")
                            flows_data["flows"].append(v)
            except Exception:
                pass

        flows_data["flows"].append(flow_entry)
        self._save_json(PRODUCT_FLOWS_PATH, flows_data)

        try:
            if self.context and getattr(self, "_learning_page_handler", None):
                self.context.remove_listener("page", self._learning_page_handler)
        except Exception:
            pass

        acct = self._learn_account_alias or self._learn_account_id or "미지정"
        print(f"[LEARN] ====== 학습 완료 ======", flush=True)
        print(f"[LEARN] ID: {flow_id}", flush=True)
        print(f"[LEARN] 사이트: {site} ({domain})", flush=True)
        print(f"[LEARN] 계정: {acct}", flush=True)
        print(f"[LEARN] 상품: {product}", flush=True)
        print(f"[LEARN] 클릭 {len(raw)}개 → 유효 {len(steps)}개", flush=True)
        print(f"[LEARN] 수량: {price_qty}, 단가: {price_unit:,}, 총액: {price_total:,}", flush=True)

        price_msg = f"\n💰 {price_qty}개 × {price_unit:,}원 = 총 {price_total:,}원" if price_total > 0 else ""
        return {
            "success": True, "flow_id": flow_id,
            "site": site, "domain": domain, "account": acct,
            "product": product or "구매흐름", "product_url": product_url,
            "quantity": price_qty, "unit_price": price_unit, "total_price": price_total,
            "raw_clicks": len(raw), "effective_steps": len(steps),
            "message": (
                f"✅ 학습 완료!\n"
                f"📍 사이트: {site} (계정: {acct})\n"
                f"🛒 상품: {product}\n"
                f"📝 {len(raw)}번 클릭 → {len(steps)}단계 저장{price_msg}\n"
                f"'{product[:15] if product else '이 상품'}... 다시 사줘'로 자동 구매 가능"
            )
        }

    async def analyze_screen(self, question: str = "화면에 보이는 내용을 설명해주세요") -> dict:
        """현재 화면 스크린샷을 찍고 Gemini Vision으로 분석"""
        if not self.page:
            return {"success": False, "error": "브라우저가 열려있지 않습니다"}
        try:
            screenshot_bytes = await self.page.screenshot(type="jpeg", quality=80)
            b64 = base64.b64encode(screenshot_bytes).decode("utf-8")
            import google.generativeai as genai
            model = genai.GenerativeModel("gemini-2.0-flash")
            response = model.generate_content([
                question,
                {"mime_type": "image/jpeg", "data": b64}
            ])
            analysis = response.text if response.text else "분석 결과 없음"
            print(f"[VISION] 화면 분석 완료: {analysis[:200]}", flush=True)
            return {
                "success": True,
                "analysis": analysis,
                "url": self.page.url,
                "screenshot_size": len(screenshot_bytes)
            }
        except Exception as e:
            print(f"[VISION] 분석 오류: {e}", flush=True)
            return {"success": False, "error": str(e)}

    async def find_and_click_keypad(self, numbers: str) -> dict:
        """결제 비밀번호 키패드에서 숫자를 찾아 클릭 (스크린샷 → Gemini Vision)"""
        if not self.page:
            return {"success": False, "error": "브라우저가 열려있지 않습니다"}
        try:
            screenshot_bytes = await self.page.screenshot(type="jpeg", quality=90)
            b64 = base64.b64encode(screenshot_bytes).decode("utf-8")
            import google.generativeai as genai
            model = genai.GenerativeModel("gemini-2.0-flash")
            prompt = f"""이 스크린샷에서 숫자 키패드/보안 키보드를 찾아주세요.
각 숫자 버튼(0-9)의 화면 좌표(x, y)를 JSON으로 알려주세요.

응답 형식 (JSON만):
{{"keypad_found": true, "keys": {{"0": {{"x": 100, "y": 200}}, "1": {{"x": 150, "y": 200}}, ...}}}}

키패드가 없으면:
{{"keypad_found": false, "reason": "이유"}}
"""
            response = model.generate_content([prompt, {"mime_type": "image/jpeg", "data": b64}])
            text = response.text.strip()
            if "```json" in text:
                text = text.split("```json")[1].split("```")[0].strip()
            elif "```" in text:
                text = text.split("```")[1].split("```")[0].strip()
            result = json.loads(text)
            if not result.get("keypad_found"):
                return {"success": False, "error": f"키패드를 찾을 수 없음: {result.get('reason', '')}"}
            keys = result.get("keys", {})
            clicked = []
            for digit in numbers:
                if digit in keys:
                    pos = keys[digit]
                    x, y = pos.get("x", 0), pos.get("y", 0)
                    await self._human_delay(100, 300)
                    await self.page.mouse.click(x, y)
                    clicked.append(digit)
                    print(f"[KEYPAD] '{digit}' 클릭 at ({x}, {y})", flush=True)
                else:
                    print(f"[KEYPAD] '{digit}' 위치를 찾을 수 없음", flush=True)
            return {
                "success": True,
                "clicked": clicked,
                "total": len(numbers),
                "message": f"키패드 {len(clicked)}/{len(numbers)} 자리 입력 완료"
            }
        except Exception as e:
            print(f"[KEYPAD] 오류: {e}", flush=True)
            return {"success": False, "error": str(e)}

    async def analyze_site_structure(self) -> dict:
        """현재 페이지 구조를 자동 분석하여 site_memory에 저장"""
        if not self.page:
            return {"success": False, "error": "브라우저가 열려있지 않습니다"}
        try:
            structure = await self.page.evaluate("""(() => {
                const r = {
                    url: location.href,
                    domain: location.hostname,
                    title: document.title,
                    forms: [],
                    buttons: [],
                    inputs: [],
                    links_count: document.querySelectorAll('a').length,
                    images_count: document.querySelectorAll('img').length
                };
                document.querySelectorAll('form').forEach(f => {
                    r.forms.push({
                        action: f.action, method: f.method, id: f.id,
                        inputs: Array.from(f.querySelectorAll('input')).map(i => ({
                            type: i.type, name: i.name, id: i.id,
                            placeholder: i.placeholder
                        }))
                    });
                });
                document.querySelectorAll('button, input[type=submit], input[type=button], [role=button]').forEach(b => {
                    const rect = b.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0) {
                        r.buttons.push({
                            text: (b.textContent || b.value || '').trim().slice(0, 50),
                            tag: b.tagName.toLowerCase(),
                            id: b.id,
                            class: (b.className || '').toString().slice(0, 80),
                            type: b.type,
                            x: Math.round(rect.x + rect.width / 2),
                            y: Math.round(rect.y + rect.height / 2)
                        });
                    }
                });
                document.querySelectorAll('input:not([type=hidden]), select, textarea').forEach(i => {
                    r.inputs.push({
                        type: i.type || i.tagName.toLowerCase(),
                        name: i.name, id: i.id,
                        placeholder: i.placeholder,
                        label: (i.labels?.[0]?.textContent || '').trim().slice(0, 50)
                    });
                });
                r.price_elements = [];
                const priceSels = ['.price','.total_price','#totalPrice','.sell_price',
                    '.item_price','.order_price','.payment_price','.amount'];
                priceSels.forEach(s => {
                    document.querySelectorAll(s).forEach(el => {
                        const text = el.textContent.trim();
                        if (text && /[0-9]/.test(text)) {
                            r.price_elements.push({selector: s, text: text.slice(0, 50)});
                        }
                    });
                });
                return r;
            })()""")
            domain = structure.get("domain", "")
            site_name = self._detect_site(structure.get("url", ""))
            site_mem = self._load_json(SITE_MEMORY_PATH)
            key = site_name or domain
            site_mem[key] = {
                "domain": domain,
                "analyzed_at": datetime.now().isoformat(),
                "structure": structure
            }
            self._save_json(SITE_MEMORY_PATH, site_mem)
            print(f"[ANALYZE] {key}: forms={len(structure.get('forms',[]))}, "
                  f"buttons={len(structure.get('buttons',[]))}, "
                  f"inputs={len(structure.get('inputs',[]))}", flush=True)
            return {
                "success": True,
                "site": key,
                "domain": domain,
                "forms": len(structure.get("forms", [])),
                "buttons": len(structure.get("buttons", [])),
                "inputs": len(structure.get("inputs", [])),
                "price_elements": structure.get("price_elements", []),
                "message": f"{key} 사이트 구조 분석 완료. 폼 {len(structure.get('forms',[]))}개, "
                          f"버튼 {len(structure.get('buttons',[]))}개, 입력 {len(structure.get('inputs',[]))}개 발견."
            }
        except Exception as e:
            print(f"[ANALYZE] 오류: {e}", flush=True)
            return {"success": False, "error": str(e)}

    def _load_flows(self) -> list:
        if not os.path.exists(PRODUCT_FLOWS_PATH):
            return []
        try:
            data = self._load_json(PRODUCT_FLOWS_PATH)
            if isinstance(data, dict) and "flows" in data:
                return data["flows"]
            if isinstance(data, dict):
                return list(data.values())
            return []
        except Exception:
            return []

    def _find_flow(self, flows: list, product: str, site: str, account: str = None):
        search = (product or "").lower().replace(" ", "")
        site_s = (site or "").lower().replace(" ", "")
        acct_s = (account or "").lower()

        for f in flows:
            p = (f.get("product") or "").lower().replace(" ", "")
            s = (f.get("site") or "").lower().replace(" ", "")
            a = (f.get("account_id") or "").lower()
            aa = (f.get("account_alias") or "").lower()
            if search and site_s and (search in p or p in search) and (site_s in s or s in site_s):
                if not acct_s or acct_s in a or acct_s in aa:
                    return f
        for f in flows:
            p = (f.get("product") or "").lower().replace(" ", "")
            if search and (search in p or p in search):
                return f
        for f in flows:
            p = (f.get("product") or "").lower().replace(" ", "")
            if search and len(search) >= 5 and (search[:5] in p or p[:5] in search):
                return f
        if site_s:
            for f in flows:
                s = (f.get("site") or "").lower().replace(" ", "")
                if site_s in s or s in site_s:
                    return f
        if flows:
            return max(flows, key=lambda x: x.get("saved_at", ""))
        return None

    async def replay_learned_flow(self, product_name: str = "", site_name: str = "",
                                   account_id: str = "", quantity: int = 0,
                                   skip_confirm: bool = False) -> dict:
        flows_data = self._load_flows()
        if not flows_data:
            return {"success": False, "error": "저장된 구매 흐름이 없습니다"}

        flow = self._find_flow(flows_data, product_name, site_name, account_id)
        if not flow:
            names = [f"{f.get('site','')}/{f.get('product','')[:20]}" for f in flows_data[:5]]
            return {"success": False, "error": f"'{product_name}'을 못 찾음. 저장: {names}"}

        qty = quantity if quantity > 0 else flow.get("quantity", 1)
        unit = flow.get("unit_price", 0)
        total = unit * qty if unit > 0 else flow.get("total_price", 0)
        price_info = {"quantity": qty, "unit_price": unit, "total_price": total}
        acct = flow.get("account_alias") or flow.get("account_id") or "미지정"

        if not skip_confirm and total > 0:
            return {
                "success": True, "action": "confirm_purchase",
                "flow_id": flow.get("id", ""),
                "site": flow.get("site", ""), "product": flow.get("product", ""),
                "account": acct,
                "price_info": price_info,
                "message": (
                    f"🛒 구매 확인\n"
                    f"상품: {flow.get('product','')}\n"
                    f"사이트: {flow.get('site','')} (계정: {acct})\n"
                    f"수량: {qty}개\n"
                    f"개당: {unit:,}원\n"
                    f"총액: {total:,}원\n"
                    f"진행할까요?"
                )
            }

        return await self._execute_replay(flow, qty)

    async def _execute_replay(self, flow: dict, quantity: int = 0) -> dict:
        """실제 재생 수행 — 로그인 확인 → 상품 URL 이동 → 스텝 재생"""
        await self.launch()
        page = self.page
        if not page:
            return {"success": False, "error": "브라우저 페이지가 없습니다."}

        site_name = flow.get("site", "")
        product_url = flow.get("product_url", "")
        start_url = flow.get("start_url", "")
        steps = flow.get("steps", [])

        # ━━ 1단계: 반드시 로그인 확인 ━━
        login_result = await self._ensure_logged_in_before_purchase(page, site_name)
        print(f"[REPLAY] 로그인 확인: {login_result}", flush=True)

        # ━━ 2단계: 상품 페이지로 이동 ━━
        target_url = product_url or start_url
        if target_url:
            print(f"[REPLAY] 상품 페이지 이동: {target_url[:80]}", flush=True)
            try:
                await page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
                await asyncio.sleep(3)
            except Exception as e:
                print(f"[REPLAY] 페이지 이동 실패: {e}", flush=True)
                return {"success": False, "error": f"상품 페이지 이동 실패: {e}"}

        # ━━ 3단계: 로그인 상태 재확인 (이동 후) ━━
        is_logged = await self._check_login_status(page)
        if not is_logged:
            return {
                "success": False,
                "error": "로그인되지 않은 상태입니다. 먼저 로그인해주세요."
            }

        # ━━ 4단계: 스텝 재생 ━━
        executed = 0
        failed = 0
        for i, step in enumerate(steps):
            if step.get("type") == "navigation":
                continue
            try:
                ok = await self._smart_click(
                    step.get("selector", ""), step.get("text", ""),
                    step.get("href", ""), step.get("x", 0), step.get("y", 0)
                )
                if ok:
                    executed += 1
                    print(f"[REPLAY] 스텝 {i+1}/{len(steps)} 성공: {step.get('text','')[:30]}", flush=True)
                else:
                    failed += 1
                await asyncio.sleep(1.5)
            except Exception as e:
                failed += 1
                print(f"[REPLAY] 스텝 {i+1} 실패: {e}", flush=True)
                if failed >= 3:
                    print("[REPLAY] 실패 3회 — 중단", flush=True)
                    break

        # ━━ 5단계: 구매 완료 확인 ━━
        purchase_confirmed = await self._verify_purchase_result(page)

        # DB 저장
        try:
            from purchase_backend.purchase_db import save_purchase_from_flow
            status = "completed" if purchase_confirmed else "attempted"
            save_purchase_from_flow(flow, status)
        except Exception as e:
            print(f"[REPLAY] 이력 저장 오류: {e}", flush=True)

        # purchase_count 갱신
        try:
            data = self._load_json(PRODUCT_FLOWS_PATH)
            if isinstance(data, dict) and "flows" in data:
                for fl in data["flows"]:
                    if fl.get("id") == flow.get("id"):
                        fl["purchase_count"] = fl.get("purchase_count", 0) + 1
                        fl["last_purchased"] = datetime.now().isoformat()
                        break
                self._save_json(PRODUCT_FLOWS_PATH, data)
        except Exception:
            pass

        product_name = flow.get("product", "")
        if purchase_confirmed:
            msg = f"구매 완료: [{site_name}] {product_name}\n실행: {executed}스텝, 실패: {failed}스텝"
        else:
            msg = (f"구매 미확인: [{site_name}] {product_name}\n"
                   f"{executed}스텝 실행했지만 구매 완료 화면이 확인되지 않았습니다.\n브라우저를 직접 확인해주세요.")

        return {
            "success": purchase_confirmed,
            "flow_id": flow.get("id", ""),
            "total": len(steps),
            "ok": executed,
            "current_url": page.url if page else "",
            "message": msg,
        }

    async def _ensure_logged_in_before_purchase(self, page, site_name: str) -> str:
        """구매 전 로그인 확인 — 미로그인이면 자동 로그인 시도"""
        is_logged = await self._check_login_status(page)
        if is_logged:
            return "이미 로그인됨"

        domain_urls = {
            "G마켓": "https://www.gmarket.co.kr/",
            "지마켓": "https://www.gmarket.co.kr/",
            "쿠팡": "https://www.coupang.com/",
            "11번가": "https://www.11st.co.kr/",
            "옥션": "https://www.auction.co.kr/",
        }
        main_url = domain_urls.get(site_name, "")
        if main_url:
            try:
                await page.goto(main_url, wait_until="domcontentloaded", timeout=15000)
                await asyncio.sleep(2)
            except Exception:
                pass

        try:
            result = await self.auto_login(site_name)
            await asyncio.sleep(3)
            is_logged = await self._check_login_status(page)
            return f"로그인 성공: {site_name}" if is_logged else f"로그인 실패: {site_name}"
        except Exception as e:
            return f"로그인 오류: {e}"

    async def _check_login_status(self, page) -> bool:
        """현재 페이지에서 로그인 상태 확인"""
        try:
            result = await page.evaluate("""
            (() => {
                const loggedInIndicators = [
                    'a[href*="logout"]', 'a[href*="signout"]',
                    '.btn-logout', '.logout', '#logout',
                    'a[href*="mypage"]', 'a[href*="my-page"]',
                    '.my-info', '.user-name', '.member-name',
                    'a[href*="MyPage"]', 'a[href*="myg"]',
                ];
                for (const sel of loggedInIndicators) {
                    const el = document.querySelector(sel);
                    if (el && el.offsetParent !== null) return true;
                }
                const loginIndicators = [
                    'a[href*="login"]', 'a[href*="signin"]',
                    '.btn-login', '.login-btn', '#login_link',
                    'a[href*="Login"]', 'a[href*="SignIn"]',
                ];
                for (const sel of loginIndicators) {
                    const el = document.querySelector(sel);
                    if (el && el.offsetParent !== null) {
                        const text = (el.innerText || '').trim();
                        if (text.match(/로그인|Login|Sign.?in/i)) return false;
                    }
                }
                return null;
            })()
            """)
            if result is True:
                return True
            if result is False:
                return False
            print("[LOGIN] JS로 판단 불가 — 미로그인으로 간주", flush=True)
            return False
        except Exception:
            return False

    async def _verify_purchase_result(self, page) -> bool:
        """구매 완료 여부 확인 — 화면에서 완료 텍스트 검색"""
        try:
            result = await page.evaluate("""
            (() => {
                const text = document.body.innerText || '';
                const successPatterns = [
                    '주문이 완료', '주문완료', '결제가 완료', '결제완료',
                    '구매가 완료', '구매완료', '주문 완료',
                    'order complete', 'payment complete',
                    '감사합니다', '주문번호',
                ];
                for (const p of successPatterns) {
                    if (text.includes(p)) return true;
                }
                return false;
            })()
            """)
            return result is True
        except Exception:
            return False

    async def _smart_click(self, sel: str, text: str, href: str, x: int, y: int) -> bool:
        if sel and sel != "__nav__":
            try:
                loc = self.page.locator(sel).first
                if await loc.is_visible(timeout=3000):
                    await self._human_click(loc)
                    return True
            except Exception:
                pass
        if text and len(text) >= 2:
            for t in [text, text[:20], text[:10]]:
                try:
                    loc = self.page.get_by_text(t, exact=True).first
                    if await loc.is_visible(timeout=2000):
                        await self._human_click(loc)
                        return True
                except Exception:
                    pass
        if href and href.startswith("http"):
            try:
                await self.page.goto(href, wait_until="domcontentloaded", timeout=12000)
                return True
            except Exception:
                pass
        if x > 0 and y > 0:
            try:
                await self.page.mouse.click(x, y)
                return True
            except Exception:
                pass
        return False

    async def set_purchase_price(self, product_name: str, quantity: int, total_price: int) -> dict:
        unit = round(total_price / quantity) if quantity > 0 else total_price
        if self._learning_active:
            self._learning_price_info = {"quantity": quantity, "total_price": total_price, "unit_price": unit}
        if os.path.exists(PRODUCT_FLOWS_PATH):
            try:
                data = self._load_json(PRODUCT_FLOWS_PATH)
                if isinstance(data, dict) and "flows" in data:
                    s = product_name.lower().replace(" ", "")
                    for fl in data["flows"]:
                        p = (fl.get("product") or "").lower().replace(" ", "")
                        if s in p or p in s:
                            fl["quantity"] = quantity
                            fl["unit_price"] = unit
                            fl["total_price"] = total_price
                    self._save_json(PRODUCT_FLOWS_PATH, data)
            except Exception:
                pass
        return {
            "success": True, "product": product_name, "quantity": quantity,
            "unit_price": unit, "total_price": total_price,
            "message": f"💰 {product_name}: {quantity}개 × {unit:,}원 = 총 {total_price:,}원"
        }

    def get_saved_products(self) -> dict:
        flows = self._load_flows()
        if not flows:
            return {"products": [], "message": "저장된 상품 없음"}
        return {"products": [
            {"id": f.get("id", ""), "site": f.get("site", ""),
             "account": f.get("account_alias") or f.get("account_id", ""),
             "product": f.get("product", ""),
             "product_url": (f.get("product_url") or "")[:60],
             "qty": f.get("quantity", 0), "unit": f.get("unit_price", 0),
             "total": f.get("total_price", 0), "steps": f.get("step_count", 0),
             "purchases": f.get("purchase_count", 0),
             "last": f.get("last_purchased", "")}
            for f in flows
        ], "count": len(flows)}

    # ──────────────────────────────────────────────
    # 상품 클릭 — G마켓/쿠팡/11번가 전용 셀렉터 + 학습 기반
    # ──────────────────────────────────────────────
    async def click_product(self, index: int = 1) -> dict:
        await self.launch()
        await self._random_mouse_movement()
        await self._human_delay(500, 1000)

        current_url = (self.page.url or "").lower()
        site_mem = self._load_json(SITE_MEMORY_PATH)
        for mem_site_name, data in site_mem.items():
            prod_sel = data.get("product_selector", "")
            if prod_sel and mem_site_name.lower() in current_url:
                try:
                    elements = await self.page.query_selector_all(prod_sel)
                    if elements and len(elements) >= index:
                        target = elements[index - 1]
                        if await target.is_visible():
                            text = (await target.inner_text()).strip()[:100]
                            box = await target.bounding_box()
                            if box:
                                x = box["x"] + box["width"] * random.uniform(0.2, 0.8)
                                y = box["y"] + box["height"] * random.uniform(0.3, 0.7)
                                await self.page.mouse.move(x, y, steps=random.randint(8, 20))
                                await self._human_delay(200, 400)
                                await self.page.mouse.click(x, y)
                            else:
                                await target.click()
                            await self._human_delay(2000, 3000)
                            return {"success": True, "product_name": text, "url": self.page.url}
                except Exception:
                    pass

        gmarket_selectors = [
            "div.box__item-container a.link__item",
            "div.box__item-container .text__item-title",
            "li.box__item a",
            ".item_tit a",
            "a.link__item",
            ".text__item-title",
            "div[class*='item'] a[class*='link']",
            "span.text__item-title",
            ".box__item-info a",
            "div.section__item-list a",
            "ul.list__search-product a",
            "div.search-product a",
        ]
        coupang_selectors = [
            "a.search-product-link",
            "div.search-product a",
            "li.search-product a",
            "a[class*='product']",
        ]
        _11st_selectors = [
            "li.search_item a",
            "div.product_info a",
            "a.product_name",
        ]
        generic_selectors = [
            ".prd-name a", ".product-name a",
            "[class*='product'] a[class*='name']",
            "[class*='item'] a[class*='title']",
            "[class*='goods'] a[class*='name']",
            ".search_list a", ".prod_info a",
            "li[class*='product'] a",
            "div[class*='product'] a",
        ]

        if "gmarket" in current_url:
            all_selectors = gmarket_selectors + generic_selectors
        elif "coupang" in current_url:
            all_selectors = coupang_selectors + generic_selectors
        elif "11st" in current_url:
            all_selectors = _11st_selectors + generic_selectors
        else:
            all_selectors = generic_selectors

        for sel in all_selectors:
            try:
                elements = await self.page.query_selector_all(sel)
                visible_elements = []
                for el in elements:
                    try:
                        if await el.is_visible():
                            text = (await el.inner_text()).strip()
                            if text and len(text) > 3:
                                visible_elements.append((el, text))
                    except Exception:
                        continue

                if visible_elements and len(visible_elements) >= index:
                    target_el, target_text = visible_elements[index - 1]
                    box = await target_el.bounding_box()
                    if box:
                        x = box["x"] + box["width"] * random.uniform(0.2, 0.8)
                        y = box["y"] + box["height"] * random.uniform(0.3, 0.7)
                        await self.page.mouse.move(x, y, steps=random.randint(8, 20))
                        await self._human_delay(200, 400)
                        await self.page.mouse.click(x, y)
                    else:
                        await target_el.click()
                    await self._human_delay(2000, 3000)
                    return {
                        "success": True,
                        "product_name": target_text[:100],
                        "url": self.page.url,
                        "selector_used": sel,
                        "total_found": len(visible_elements),
                    }
            except Exception:
                continue

        try:
            all_links = await self.page.query_selector_all("a[href]")
            product_links = []
            for link in all_links:
                try:
                    href = await link.get_attribute("href") or ""
                    text = (await link.inner_text()).strip()
                    is_visible = await link.is_visible()
                    if is_visible and text and len(text) > 5 and any(
                        kw in href.lower() for kw in ["/item", "/product", "/goods", "goodscode", "itemid"]
                    ):
                        product_links.append((link, text, href))
                except Exception:
                    continue

            if product_links and len(product_links) >= index:
                target_link, target_text, target_href = product_links[index - 1]
                await target_link.click()
                await self._human_delay(2000, 3000)
                return {
                    "success": True,
                    "product_name": target_text[:100],
                    "url": self.page.url,
                    "selector_used": "href_pattern_match",
                    "total_found": len(product_links),
                }
        except Exception:
            pass

        return {
            "success": False,
            "message": f"{index}번째 상품을 찾을 수 없습니다. '학습 모드 시작'으로 직접 클릭하면 다음부터 자동으로 됩니다.",
            "url": self.page.url,
        }

    async def add_to_cart(self, quantity=1, option_index=None) -> dict:
        await self.launch()
        await self._ensure_logged_in("")
        await self._random_scroll()
        await self._human_delay(500, 1000)
        cart_selectors = [
            "button:has-text('장바구니')", "a:has-text('장바구니')", "button:has-text('카트')",
            "[class*='cart'] button", "#addToCart", "#add-to-cart",
        ]
        for sel in cart_selectors:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    await self._human_click(sel)
                    await self._human_delay(1500, 2500)
                    return {"success": True, "message": "장바구니에 담았습니다", "url": self.page.url}
            except Exception:
                continue
        return {"success": False, "message": "장바구니 버튼을 찾을 수 없습니다"}

    async def fill_checkout(self, site_name_or_domain: str = "") -> dict:
        await self.launch()
        site_name = self._resolve_site_name(site_name_or_domain) if site_name_or_domain else ""
        await self._ensure_logged_in(site_name)
        mem = self.get_user_memory()
        delivery = mem.get("delivery", {})
        card = self.get_card_for_site(site_name) if site_name else {}
        results = {"delivery_filled": False, "card_filled": False}

        delivery_map = {
            "name": ["input[name*='name' i]", "input[name*='receiver' i]", "input[placeholder*='이름' i]"],
            "phone": ["input[name*='phone' i]", "input[name*='mobile' i]", "input[placeholder*='연락처' i]"],
            "zipcode": ["input[name*='zip' i]", "input[name*='post' i]"],
            "address": ["input[name*='addr' i]:not([name*='detail' i])", "input[placeholder*='주소' i]"],
            "address_detail": ["input[name*='detail' i]", "input[name*='addr2' i]"],
        }
        for field, selectors in delivery_map.items():
            value = delivery.get(field, "")
            if not value:
                continue
            for sel in selectors:
                try:
                    el = await self.page.query_selector(sel)
                    if el and await el.is_visible():
                        await self._human_type(sel, value)
                        results["delivery_filled"] = True
                        break
                except Exception:
                    continue

        return {"success": True, "message": "결제 정보 입력 완료", "details": results, "url": self.page.url}

    async def confirm_purchase(self, auto_confirm=False) -> str:
        """결제하기/주문하기 버튼 클릭 (기존 호환)"""
        pay_sels = [
            "button:has-text('결제하기')", "button:has-text('결제')",
            "button:has-text('주문하기')", "a:has-text('결제하기')",
        ]
        for sel in pay_sels:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    await self._human_click(sel)
                    await self._human_delay(2000, 3000)
                    return "결제 버튼 클릭 완료"
            except Exception:
                continue
        return "결제 버튼을 찾지 못함"

    async def learn_checkout_flow(self, site_name_or_domain: str) -> list:
        await self.launch()
        site_name = self._resolve_site_name(site_name_or_domain)
        flow_steps = []
        selectors_to_check = [
            ("결제하기 버튼", ["button:has-text('결제')", "button:has-text('주문')", "a:has-text('결제하기')"]),
            ("카드선택", ["select[name*='card' i]", "[class*='payment'] select"]),
            ("약관동의", ["input[name*='agree' i]", "[class*='agree'] input"]),
            ("최종결제", ["button:has-text('결제하기')", "button:has-text('주문완료')", "#submitOrder"]),
        ]
        for step_name, sels in selectors_to_check:
            for sel in sels:
                try:
                    el = await self.page.query_selector(sel)
                    if el:
                        is_vis = await el.is_visible()
                        flow_steps.append({"step": step_name, "selector": sel, "visible": is_vis})
                        break
                except Exception:
                    continue
        self._learn_site_selectors(site_name, "checkout_flow", {"steps": flow_steps, "url": self.page.url, "learned_at": time.strftime("%Y-%m-%d %H:%M:%S")})
        return flow_steps

    def _learn_site_selectors(self, site_name: str, category: str, data: dict):
        self.site_memory = self._load_json(SITE_MEMORY_PATH)
        if site_name not in self.site_memory:
            self.site_memory[site_name] = {}
        self.site_memory[site_name][category] = data
        self._save_json(SITE_MEMORY_PATH, self.site_memory)

    async def screenshot(self, path: str = "screenshot.png") -> dict:
        await self.launch()
        await self.page.screenshot(path=path)
        return {"success": True, "path": path}

    async def get_page_info(self) -> dict:
        if not self.page or self.page.is_closed():
            return {"success": False, "title": "", "url": "", "price": ""}
        title = await self.page.title()
        url = self.page.url
        price_text = ""
        for sel in ["[class*='price'] strong", "[class*='price'] em", ".total_price", "span.price"]:
            try:
                loc = self.page.locator(sel).first
                if await loc.is_visible(timeout=1000):
                    price_text = await loc.inner_text()
                    break
            except Exception:
                continue
        return {"success": True, "title": title, "url": url, "price": price_text or "가격 미확인"}

    async def close(self):
        if self.context:
            await self.context.close()
        if self.playwright:
            await self.playwright.stop()
        self._launched = False
        BrowserEngine._instance = None

    async def stop(self):
        """기존 호환"""
        await self.close()

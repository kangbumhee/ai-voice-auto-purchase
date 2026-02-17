"""gemini_session.py — Gemini Live API 세션"""
import asyncio
import io
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np


class LogBridge(io.TextIOBase):
    """stdout을 가로채서 settings_ui 로그와 콘솔 양쪽에 출력"""

    def __init__(self, original_stdout):
        self.original = original_stdout
        self._callbacks = []

    def add_callback(self, cb):
        self._callbacks.append(cb)

    def write(self, text):
        if text and text.strip():
            self.original.write(text)
            for cb in self._callbacks:
                try:
                    cb(text.rstrip())
                except Exception:
                    pass
        return len(text) if text else 0

    def flush(self):
        self.original.flush()


log_bridge = LogBridge(sys.stdout)
from google import genai
from google.genai import types

import config as C
from audio_stream import AudioStreamer, AudioPlayer
from purchase_backend.tools import (
    TOOL_DECLARATIONS,
    handle_tool_call,
    get_memory_summary_for_prompt,
)
from google.genai import types as gtypes

_PROJECT_ROOT = Path(__file__).resolve().parent


def _ts():
    return datetime.now().strftime("%H:%M:%S")


def build_system_prompt() -> str:
    """동적 시스템 프롬프트 — 저장된 상품·설정·가격 정보 주입 (v6 flows 배열 지원)"""
    memory = {}
    mem_path = _PROJECT_ROOT / "user_memory.json"
    if mem_path.exists():
        try:
            with open(mem_path, "r", encoding="utf-8") as f:
                memory = json.load(f)
        except Exception:
            pass

    product_list = ""
    flows_path = _PROJECT_ROOT / "product_flows.json"
    if flows_path.exists():
        try:
            with open(flows_path, "r", encoding="utf-8") as f:
                flows_data = json.load(f)
            flows = flows_data.get("flows", [])
            if isinstance(flows_data, dict) and "flows" not in flows_data:
                flows = [v for v in flows_data.values() if isinstance(v, dict)]
            if flows:
                lines = []
                for f in flows:
                    s = f.get("site", "?")
                    p = f.get("product", "?")
                    qty = f.get("quantity", 0)
                    unit = f.get("unit_price", 0)
                    total = f.get("total_price", 0)
                    fid = f.get("id", "")
                    price_str = f" ({qty}개 × {unit:,}원 = {total:,}원)" if total else ""
                    lines.append(f"  - [{s}] {p}{price_str}" + (f" [ID:{fid}]" if fid else ""))
                product_list = "\n📦 저장된 상품:\n" + "\n".join(lines)
        except Exception:
            pass

    card_list = ""
    cards = memory.get("cards", [])
    if cards:
        card_lines = []
        for c in cards:
            alias = c.get("alias", "")
            num = c.get("number", "")
            masked = num[:4] + "****" + num[-4:] if len(num) > 8 else "****"
            card_lines.append(f"  - {alias}: {masked}")
        card_list = "\n💳 등록된 카드:\n" + "\n".join(card_lines)
        mapping = memory.get("site_card_mapping", {})
        if mapping:
            card_list += "\n  사이트별 카드: " + ", ".join(f"{k}→{v}" for k, v in mapping.items())

    account_list = ""
    accounts = memory.get("accounts", {})
    if accounts:
        acc_lines = []
        for site_key, accs in accounts.items():
            if isinstance(accs, list):
                for i, a in enumerate(accs):
                    acc_lines.append(f"  - [{site_key}] {a.get('id', '?')}" + (f" (순서:{a.get('order', i+1)})" if a.get("order") else ""))
            elif isinstance(accs, dict):
                acc_lines.append(f"  - [{site_key}] {accs.get('id', '')}")
        account_list = "\n🔑 등록된 계정:\n" + "\n".join(acc_lines)

    base_prompt = f"""당신은 한국어 AI 쇼핑 비서입니다. 반드시 한국어로 짧게 답하세요.

🔴 구매 요청 시 실행 순서 (반드시 이 순서로):
1) learning_mode(action="list") — 저장된 학습 데이터 확인
2) 학습 데이터 있음 → learning_mode(action="replay") — 가격 확인 메시지 표시
3) 사용자 "응/해줘/주문해" 확인 시 → learning_mode(action="confirm_buy") 즉시 실행
4) 학습 데이터 없음 → browser_action(auto_login 먼저!) → search_product → click_product → add_to_cart → fill_checkout

🔴 수동 구매 시: 반드시 auto_login을 먼저 호출한 뒤 search_product 진행.

🗣️ 규칙:
- 응답 2문장 이내로 짧게
- 같은 도구 3번 이상 연속 호출 금지
- 확인 요청은 1번만, 사용자 확인 후 바로 confirm_buy

📚 학습 모드 사용법:
- "학습 시작/기억해/외워" → learning_mode(action="start") (site_name 없으면 URL에서 자동 감지)
- "학습 끝/다 했어/완료/저장해/끝" → learning_mode(action="stop")
- "다시 사줘/재구매/구매해줘" → learning_mode(action="replay")
- 사용자가 "응/해줘/진행해/구매해" 등 확인하면 → learning_mode(action="confirm_buy") (한 번만 확인 후 바로 실행)
- "저장된 상품/뭐 있어" → learning_mode(action="list")
- buy_saved_product 도구는 없음. 반드시 learning_mode(action="replay") 사용.

⚠️ 구매 확인 규칙:
- replay 호출 후 가격 확인 메시지가 나오면 사용자에게 한 번만 확인 요청
- 사용자가 확인하면 반드시 confirm_buy 호출 (replay를 다시 호출하지 마세요)
- confirm_buy는 바로 실행됨. 추가 확인 불필요.

💰 가격: 재구매 시 저장된 가격을 "N개 × 단가 = 총액" 형태로 먼저 알려주세요. 사이트명은 URL에서 자동 감지됩니다.
{product_list}
{card_list}
{account_list}

⚠️ 주의:
- G마켓 등에서 봇 감지되면 학습 모드를 제안하세요
- 상품이 다르면 반드시 사용자에게 확인하세요
- 결제 직전에는 항상 확인을 받으세요

🔍 화면/사이트 분석 도구:
- analyze_screen(question) — 화면 스크린샷을 AI 비전으로 분석. 팝업, 키패드, 에러 확인 시 사용.
- click_keypad(numbers) — 보안 키패드 숫자 입력. "비밀번호 입력해줘" 시 사용.
- analyze_site() — 사이트 구조 자동 분석. 처음 방문하는 사이트에서 자동 호출 권장.

📱 결제 비밀번호 입력 방법:
1. 결제 페이지에서 키패드가 나타나면 analyze_screen으로 확인
2. 사용자에게 비밀번호를 물어봄
3. click_keypad(numbers)로 입력

🌐 새 사이트 방문 시:
1. 자동으로 analyze_site() 호출하여 구조 파악
2. 로그인/검색/구매 버튼 위치 학습
3. site_memory.json에 저장되어 다음 방문 시 재사용"""

    return base_prompt


class GeminiSession:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.streamer = AudioStreamer()
        self.player = AudioPlayer()
        self.turn_count = 0
        self._first_audio_received = False
        self._session_start = 0.0
        self._browser = None

    def _build_config(self, use_alpha: bool = False):
        """Live API 연결 설정. dict로 전달해 tools가 확실히 등록되도록 함."""
        # UI 설정(app_config.json)에서 API 키 우선 사용
        _app_cfg_path = Path(__file__).resolve().parent / "app_config.json"
        _voice = getattr(C, "VOICE", "Kore")
        _language = "ko-KR"
        if _app_cfg_path.exists():
            try:
                with open(_app_cfg_path, "r", encoding="utf-8") as f:
                    _ui_cfg = json.load(f)
                if _ui_cfg.get("gemini_api_key"):
                    os.environ["GEMINI_API_KEY"] = _ui_cfg["gemini_api_key"]
                    if not self.api_key:
                        self.api_key = _ui_cfg["gemini_api_key"]
                if _ui_cfg.get("voice"):
                    _voice = _ui_cfg["voice"]
                if _ui_cfg.get("language"):
                    _language = _ui_cfg["language"]
            except (json.JSONDecodeError, OSError):
                pass

        full_prompt = build_system_prompt()
        memory_context = get_memory_summary_for_prompt()
        if memory_context.strip():
            full_prompt += "\n\n[기존 저장 정보]\n" + memory_context
        config = {
            "response_modalities": ["AUDIO"],
            "system_instruction": types.Content(
                parts=[types.Part(text=full_prompt)]
            ),
            "speech_config": types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=_voice
                    )
                ),
                language_code=_language,
            ),
            "realtime_input_config": types.RealtimeInputConfig(
                automatic_activity_detection=types.AutomaticActivityDetection(
                    disabled=False,
                    start_of_speech_sensitivity=types.StartSensitivity.START_SENSITIVITY_HIGH,
                    end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_LOW,
                    prefix_padding_ms=C.PREFIX_PADDING_MS,
                    silence_duration_ms=C.SILENCE_DURATION_MS,
                )
            ),
            "input_audio_transcription": types.AudioTranscriptionConfig(),
            "output_audio_transcription": types.AudioTranscriptionConfig(),
            "context_window_compression": types.ContextWindowCompressionConfig(
                sliding_window=types.SlidingWindow(
                    target_tokens=C.CONTEXT_WINDOW_TARGET
                ),
                trigger_tokens=C.CONTEXT_WINDOW_TRIGGER,
            ),
            "tools": TOOL_DECLARATIONS,
        }
        print(
            f"[DEBUG] tools 등록됨: "
            f"{len(TOOL_DECLARATIONS[0]['function_declarations'])}개 함수"
        )
        return config

    def _get_browser_instance(self):
        if getattr(self, "_browser", None) is None:
            from purchase_backend.browser_engine import BrowserEngine
            self._browser = BrowserEngine.get_instance()
        return self._browser

    def _browser_result_str(self, r):
        """브라우저 액션 반환값(dict/str)을 AI용 문자열로"""
        if isinstance(r, dict):
            return r.get("message", r.get("title", str(r)))
        return str(r)

    async def _execute_browser_action(self, browser, action, **kwargs):
        try:
            url = kwargs.get("url", "")
            quantity = int(kwargs.get("quantity", 1))
            option_index = kwargs.get("option_index")
            keyword = kwargs.get("keyword", "")
            product_index = int(kwargs.get("product_index", 0))
            card_name = kwargs.get("card_name", "")
            domain = kwargs.get("domain", "")

            if action == "open_product":
                if not browser.page:
                    await browser.start(headless=False)
                title = await browser.navigate_to_product(url)
                return f"페이지 열림: {title}"

            elif action == "auto_login":
                from purchase_backend.browser_engine import BrowserEngine
                engine = BrowserEngine.get_instance()
                site_query = kwargs.get("domain", "") or kwargs.get("url", "") or kwargs.get("site_name", "")
                if not site_query and browser.page:
                    current = browser.page.url or ""
                    for d in ["gmarket.co.kr", "coupang.com", "smartstore.naver.com", "11st.co.kr"]:
                        if d in current:
                            site_query = d
                            break
                if not site_query:
                    return "로그인할 사이트를 먼저 열어주세요"
                if not browser.page:
                    await browser.launch()
                if site_query:
                    try:
                        await engine.navigate(site_query)
                    except Exception:
                        pass
                account = engine.get_account(site_query)
                if not account or not account.get("id"):
                    for alt in [kwargs.get("domain", ""), kwargs.get("url", ""), kwargs.get("site_name", "")]:
                        if alt:
                            account = engine.get_account(alt)
                            if account and account.get("id"):
                                site_query = alt
                                break
                if not account or not account.get("id"):
                    reg = list(engine.get_user_memory().get("accounts", {}).keys())
                    return (
                        f"'{site_query}'에 매칭되는 계정을 찾을 수 없습니다. "
                        f"등록된 계정: {reg}"
                    )
                r = await engine.auto_login(site_query)
                return self._browser_result_str(r)

            elif action == "search_product":
                if not browser.page:
                    return "브라우저를 먼저 열어주세요"
                r = await browser.search_product(keyword)
                return self._browser_result_str(r)

            elif action == "click_product":
                if not browser.page:
                    return "브라우저를 먼저 열어주세요"
                r = await browser.click_product(product_index + 1)
                return self._browser_result_str(r)

            elif action == "add_to_cart":
                r = await browser.add_to_cart(quantity, option_index)
                return self._browser_result_str(r)

            elif action == "fill_checkout":
                r = await browser.fill_checkout(card_name or domain)
                return self._browser_result_str(r)

            elif action == "confirm_purchase":
                return await browser.confirm_purchase(auto_confirm=False)

            elif action == "get_page_info":
                info = await browser.get_page_info()
                return f"제목: {info.get('title','')}, 가격: {info.get('price','')}"

            elif action == "learn_flow":
                if not domain and browser.page:
                    for d in ["gmarket.co.kr", "coupang.com",
                              "smartstore.naver.com"]:
                        if d in browser.page.url:
                            domain = d
                            break
                flow = await browser.learn_checkout_flow(domain)
                return f"{len(flow)}단계 학습 완료" if flow else "학습할 요소 없음"

            else:
                return f"알 수 없는 액션: {action}"
        except Exception as e:
            return f"브라우저 오류: {str(e)[:80]}"

    async def _check_repurchase_queue(self):
        """재구매 대기열 파일이 있으면 브라우저로 처리"""
        queue_path = _PROJECT_ROOT / "repurchase_queue.json"
        if not queue_path.exists():
            return None
        try:
            with open(queue_path, "r", encoding="utf-8") as f:
                queue = json.load(f)
        except Exception:
            return None
        if queue.get("status") != "processing":
            return None

        items = queue.get("items", [])
        if not items:
            try:
                queue_path.unlink(missing_ok=True)
            except Exception:
                pass
            return []

        user_memory_path = _PROJECT_ROOT / "user_memory.json"
        sites_by_name = {}
        if user_memory_path.exists():
            try:
                with open(user_memory_path, "r", encoding="utf-8") as f:
                    mem = json.load(f)
                for s in mem.get("sites", []):
                    sites_by_name[s.get("name", "")] = s.get("url", "") or (
                        "https://" + s.get("domain", "")
                    )
            except Exception:
                pass

        browser = self._get_browser_instance()
        results = []
        for item in items:
            site_name = item.get("site", "")
            product_name = item.get("product_name", "")
            site_url = sites_by_name.get(site_name, "")
            try:
                if not browser.page:
                    await browser.start(headless=False)
                if site_url:
                    await browser.navigate_to_product(site_url)
                msg = await browser.search_product(product_name or "")
                results.append({"product": product_name, "site": site_name, "status": "started"})
            except Exception as e:
                results.append({"product": product_name, "site": site_name, "status": f"error: {e}"})

        try:
            queue_path.unlink(missing_ok=True)
        except Exception:
            pass
        return results

    async def run(self):
        loop = asyncio.get_running_loop()
        self.streamer.start(loop)
        self.player.start(loop)
        # 에코 캔슬레이션 — 마이크에 플레이어 참조 전달
        self.streamer.set_player(self.player)

        for api_ver in ["v1alpha", "v1beta"]:
            try:
                client = genai.Client(
                    api_key=self.api_key,
                    http_options={"api_version": api_ver},
                )
                config = self._build_config(use_alpha=False)

                print(
                    f"[{_ts()}] [CONN] 연결 시도 (API {api_ver}) "
                    f"VAD silence={C.SILENCE_DURATION_MS}ms "
                    f"chunk={C.CHUNK_MS}ms"
                )

                async with client.aio.live.connect(
                    model=C.MODEL, config=config
                ) as session:
                    print(f"[{_ts()}] [CONN] ✅ Gemini 연결 성공 ({api_ver})")
                    self._session_start = time.time()

                    await asyncio.gather(
                        self._send_loop(session),
                        self._receive_loop(session),
                    )
                    return

            except Exception as e:
                err_str = str(e)
                print(f"[{_ts()}] [ERR ] {api_ver} 실패: {err_str[:120]}")
                if api_ver == "v1alpha":
                    print(f"[{_ts()}] [ERR ] v1beta로 폴백...")
                    continue
                C.is_running = False
                break

        self.streamer.stop()
        self.player.stop()

    async def _send_loop(self, session):
        """마이크 → Gemini 전송 (무음도 전송 — 서버 VAD가 판단)"""
        sent = 0
        last_log = time.time()
        try:
            while C.is_running:
                try:
                    data = await asyncio.wait_for(
                        self.streamer.read_chunk(), timeout=0.1
                    )
                except asyncio.TimeoutError:
                    continue

                await session.send_realtime_input(
                    audio=types.Blob(
                        data=data,
                        mime_type=f"audio/pcm;rate={C.SEND_RATE}",
                    )
                )
                sent += 1

                now = time.time()
                if now - last_log >= 5.0:
                    buf = self.player.buffer_ms()
                    play = (
                        "▶재생중"
                        if self.player.is_playing
                        else "⏸대기"
                    )
                    print(
                        f"[{_ts()}] [STRM] buf={buf}ms {play} "
                        f"turn={self.turn_count} sent={sent}"
                    )
                    last_log = now

        except Exception as e:
            if C.is_running:
                print(f"[{_ts()}] [SEND] 오류: {str(e)[:80]}")
            err = str(e)
            if "1008" in err or "1007" in err:
                C.is_running = False
        finally:
            print(f"[{_ts()}] [SEND] 전송 루프 종료 (총 {sent} 청크)")

    async def _receive_loop(self, session):
        input_text = []
        output_text = []

        try:
            while C.is_running:
                turn_first_audio_time = None
                turn_start_time = time.time()

                async for resp in session.receive():
                    if not C.is_running:
                        break

                    # 수신된 모든 응답의 속성 확인 (디버그)
                    has_sc = getattr(resp, "server_content", None) is not None
                    has_tc = getattr(resp, "tool_call", None) is not None
                    if has_tc:
                        print(f"[DEBUG] tool_call 수신: {resp.tool_call}")

                    # ── 1) tool_call 처리 (server_content와 별개, 먼저 처리) ──
                    tool_call = getattr(resp, "tool_call", None)
                    if tool_call:
                        function_calls = getattr(
                            tool_call, "function_calls", []
                        ) or []
                        function_responses = []
                        for fc in function_calls:
                            fc_name = getattr(fc, "name", "")
                            fc_args = dict(getattr(fc, "args", None) or {})
                            if not isinstance(fc_args, dict):
                                fc_args = getattr(fc_args, "__dict__", None) or {}
                            # 자가 수정: 이전 함수명/파라미터 호환 (tools에서도 처리하지만 여기서 한 번 더)
                            if fc_name == "buy_saved_product":
                                fc_name = "learning_mode"
                                fc_args = {"action": "replay", "product_name": fc_args.get("product_name", ""), "site_name": fc_args.get("site_name", "")}
                            if "command" in fc_args and "action" not in fc_args:
                                fc_args["action"] = fc_args.pop("command")
                            if fc_name == "browser_action" and fc_args.get("action") == "login":
                                fc_args["action"] = "auto_login"
                            print(
                                f"[{_ts()}] [TOOL] 호출: {fc_name}({fc_args})"
                            )
                            try:
                                result = await handle_tool_call(fc_name, fc_args)
                            except Exception as e:
                                result = {"error": str(e)}
                            response_text = result.get("message") or result.get("result")
                            if result.get("error"):
                                response_text = f"오류: {result['error']}"
                            if response_text is None:
                                response_text = str(result)
                            print(
                                f"[{_ts()}] [TOOL] 결과: {response_text[:150]}..."
                                if len(str(response_text)) > 150
                                else f"[{_ts()}] [TOOL] 결과: {response_text}"
                            )
                            function_responses.append(
                                gtypes.FunctionResponse(
                                    id=getattr(fc, "id", ""),
                                    name=fc_name,
                                    response={"result": response_text},
                                )
                            )
                        await session.send_tool_response(
                            function_responses=function_responses
                        )
                        print(f"[{_ts()}] [TOOL] 응답 전송 완료")
                        continue

                    srv = getattr(resp, "server_content", None)
                    if srv is None:
                        continue

                    # 인터럽트
                    if getattr(srv, "interrupted", False):
                        self.player.clear()
                        self._first_audio_received = False
                        turn_first_audio_time = None
                        continue

                    # 오디오 응답
                    mt = getattr(srv, "model_turn", None)
                    if mt and getattr(mt, "parts", None):
                        for part in mt.parts:
                            id_ = getattr(part, "inline_data", None)
                            if id_ and getattr(id_, "data", None):
                                now = time.time()
                                if turn_first_audio_time is None:
                                    turn_first_audio_time = now
                                    latency = now - turn_start_time
                                    print(
                                        f"[{_ts()}] [PERF] ⚡ 첫 오디오: "
                                        f"{latency:.1f}초"
                                    )
                                self.player.enqueue(id_.data)

                    # 입력 전사
                    it = getattr(srv, "input_transcription", None)
                    if it and getattr(it, "text", None):
                        txt = it.text.strip()
                        if txt:
                            input_text.append(txt)
                            # ★ 실시간 전사 로그
                            print(f"[{_ts()}] [STT ] 👂 \"{txt}\"")

                    # 출력 전사
                    ot = getattr(srv, "output_transcription", None)
                    if ot and getattr(ot, "text", None):
                        txt = ot.text.strip()
                        if txt:
                            output_text.append(txt)

                    # 턴 완료
                    if getattr(srv, "turn_complete", False):
                        self.turn_count += 1
                        self._first_audio_received = False

                        user_said = "".join(input_text).strip()
                        ai_said = "".join(output_text).strip()

                        elapsed = time.time() - self._session_start
                        buf = self.player.buffer_ms()
                        print(
                            f"[{_ts()}] [TURN#{self.turn_count}] "
                            f"{elapsed:.0f}s buf={buf}ms"
                        )
                        if user_said:
                            print(f"  👤 {user_said[:150]}")
                        if ai_said:
                            print(f"  🤖 {ai_said[:150]}")

                        input_text.clear()
                        output_text.clear()
                        turn_first_audio_time = None

                # 스트림 종료 → 다음 턴 대기
                if C.is_running:
                    turn_start_time = time.time()

        except Exception as e:
            err = str(e)
            if "1008" in err or "1007" in err:
                print(f"[{_ts()}] [RECV] 연결 종료: {err[:80]}")
            else:
                print(f"[{_ts()}] [RECV] 오류: {err[:120]}")
            C.is_running = False
        finally:
            dur = time.time() - self._session_start
            print(
                f"[{_ts()}] [RECV] 수신 루프 종료 "
                f"(턴 {self.turn_count}개, {dur:.0f}초)"
            )

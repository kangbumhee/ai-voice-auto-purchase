"""
Self-Evolving Engine.
Gemini Function Calling으로 AI가 자기 자신을 수정/확장.

제공하는 function tools:
1. set_speed / set_volume / set_sensitivity — 기존 설정 변경
2. set_voice — 음성 변경
3. set_timer — 타이머/알람
4. recall_conversation — 과거 대화 검색
5. create_plugin — 새 기능을 코드로 생성
6. list_plugins — 설치된 플러그인 목록
7. run_plugin — 플러그인 실행
8. self_note — 자기 학습 메모 저장
"""
import asyncio
import json
import os
import re
from datetime import datetime
from pathlib import Path

from google.genai import types
from config import State, THINK_LEVELS, ts
import memory as mem_mod
import plugins
import beep as beep_mod
from plugin_sandbox import validate_plugin_code
from skill_registry import register_skill
from reflection import add_reflection


# ========== 자기 학습 메모 ==========
NOTES_FILE = "coach_notes.json"


def _load_notes() -> list[dict]:
    if os.path.exists(NOTES_FILE):
        try:
            with open(NOTES_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []


def _save_notes(notes: list[dict]) -> None:
    with open(NOTES_FILE, "w", encoding="utf-8") as f:
        json.dump(notes[-200:], f, ensure_ascii=False, indent=2)


# ========== Function 정의 ==========

def get_tool_declarations() -> list[dict]:
    """Gemini에 등록할 function 선언 목록."""
    return [
        {
            "name": "set_speed",
            "description": "AI 음성 재생 속도를 변경한다. 0.5~3.0 범위.",
            "parameters": {
                "type": "object",
                "properties": {
                    "speed": {"type": "number", "description": "재생 배속 (예: 1.5, 2.0)"}
                },
                "required": ["speed"],
            },
        },
        {
            "name": "set_volume",
            "description": "AI 음성 볼륨을 변경한다. 0.1~3.0 범위.",
            "parameters": {
                "type": "object",
                "properties": {
                    "volume": {"type": "number", "description": "볼륨 배율 (예: 0.5, 1.0, 2.0)"}
                },
                "required": ["volume"],
            },
        },
        {
            "name": "set_sensitivity",
            "description": "마이크 VAD 민감도를 변경한다. 0.001~0.05 범위. 낮을수록 민감.",
            "parameters": {
                "type": "object",
                "properties": {
                    "sensitivity": {"type": "number", "description": "민감도 값"}
                },
                "required": ["sensitivity"],
            },
        },
        {
            "name": "set_voice",
            "description": "AI 음성을 변경한다. 사용 가능: Kore(여성), Puck(남성), Charon(남성저음), Aoede(여성밝음), Fenrir(남성깊음), Leda(여성차분).",
            "parameters": {
                "type": "object",
                "properties": {
                    "voice_name": {"type": "string", "description": "음성 이름 (예: Puck, Kore, Charon)"}
                },
                "required": ["voice_name"],
            },
        },
        {
            "name": "set_thinking",
            "description": "AI의 사고 깊이를 변경한다. off(즉답), light(가벼운), medium(보통), deep(깊은 사고).",
            "parameters": {
                "type": "object",
                "properties": {
                    "level": {"type": "string", "enum": ["off", "light", "medium", "deep"]}
                },
                "required": ["level"],
            },
        },
        {
            "name": "set_timer",
            "description": "타이머를 설정한다. 지정 시간(초) 후에 알림 메시지를 말한다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "seconds": {"type": "integer", "description": "타이머 시간(초)"},
                    "message": {"type": "string", "description": "알림 시 말할 메시지"},
                },
                "required": ["seconds"],
            },
        },
        {
            "name": "recall_conversation",
            "description": "과거 대화 기록에서 키워드로 검색한다. 사용자가 '아까 뭐라고 했지?', '1시간 전에 뭐 말했지?' 같은 질문을 하면 사용.",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "검색할 키워드 또는 시간 (예: '보험', '1시간 전')"},
                    "max_results": {"type": "integer", "description": "최대 결과 수"},
                },
                "required": ["keyword"],
            },
        },
        {
            "name": "self_note",
            "description": "AI가 스스로 학습 메모를 저장한다. 사용자의 선호, 패턴, 중요 사항을 기록.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "description": "카테고리 (preference/pattern/important/context)"},
                    "content": {"type": "string", "description": "메모 내용"},
                },
                "required": ["category", "content"],
            },
        },
        {
            "name": "create_plugin",
            "description": "새로운 기능을 Python 코드로 생성하여 플러그인으로 설치한다. "
                           "기존 기능으로 해결 불가능한 새로운 요청이 있을 때 사용. "
                           "예: 알람, 퀴즈, 날씨, 번역, 게임 등.",
            "parameters": {
                "type": "object",
                "properties": {
                    "plugin_name": {"type": "string", "description": "플러그인 이름 (영문, snake_case)"},
                    "description": {"type": "string", "description": "기능 설명"},
                    "python_code": {"type": "string", "description": "전체 Python 코드. "
                                    "반드시 async def execute(state, memory, **kwargs) -> str 함수를 포함해야 함."},
                },
                "required": ["plugin_name", "description", "python_code"],
            },
        },
        {
            "name": "list_plugins",
            "description": "설치된 플러그인 목록을 보여준다.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
        {
            "name": "run_plugin",
            "description": "설치된 플러그인을 실행한다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "plugin_name": {"type": "string", "description": "실행할 플러그인 이름"},
                    "args": {"type": "string", "description": "플러그인에 전달할 인수 (JSON 문자열)"},
                },
                "required": ["plugin_name"],
            },
        },
        {
            "name": "reflect",
            "description": "자기 응답 품질을 평가하고 개선점을 기록한다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "lesson": {"type": "string", "description": "학습한 교훈 (한 문장)"},
                    "category": {
                        "type": "string",
                        "enum": ["accuracy", "speed", "style", "general"],
                        "description": "교훈 카테고리",
                    },
                },
                "required": ["lesson", "category"],
            },
        },
        {
            "name": "detect_intent",
            "description": "사용자 발화의 목적을 감지하여 프롬프트를 자동 최적화한다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "user_text": {"type": "string", "description": "사용자의 발화 텍스트"},
                },
                "required": ["user_text"],
            },
        },
        {
            "name": "change_beep",
            "description": "특정 효과음의 주파수, 길이, 볼륨, 파형을 변경한다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "효과음 이름 (listen, done, setting, think, error, timer)",
                    },
                    "frequencies": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "주파수 배열(Hz). 예: [880, 1108]",
                    },
                    "durations": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "각 음의 길이(초). 예: [0.07, 0.07]",
                    },
                    "volume": {"type": "number", "description": "볼륨 (0.0~1.0)"},
                    "wave": {
                        "type": "string",
                        "enum": ["sine", "square", "triangle", "sawtooth"],
                        "description": "파형 종류",
                    },
                },
                "required": ["name"],
            },
        },
        {
            "name": "apply_beep_preset",
            "description": "효과음 프리셋을 적용한다 (기본, 게임, 부드러운, 미니멀).",
            "parameters": {
                "type": "object",
                "properties": {
                    "preset_name": {
                        "type": "string",
                        "enum": ["기본", "게임", "부드러운", "미니멀"],
                        "description": "적용할 프리셋 이름",
                    },
                },
                "required": ["preset_name"],
            },
        },
        {
            "name": "list_beeps",
            "description": "현재 설정된 모든 효과음 목록과 설정값을 보여준다.",
            "parameters": {"type": "object", "properties": {}},
        },
        {
            "name": "enable_auto_adjust",
            "description": "사용자 말속도/음량에 맞춰 AI 속도·볼륨을 자동으로 맞추는 기능을 다시 켠다.",
            "parameters": {"type": "object", "properties": {}},
        },
        {
            "name": "register_speaker",
            "description": "새 화자를 등록한다. 사용자가 '내 목소리 등록해줘'라고 하면 호출. 5초간 음성을 수집하여 등록.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "등록할 화자 이름 (예: 강범, 영희)"},
                },
                "required": ["name"],
            },
        },
        {
            "name": "list_speakers",
            "description": "등록된 화자 목록을 보여준다.",
            "parameters": {"type": "object", "properties": {}},
        },
        {
            "name": "remove_speaker",
            "description": "등록된 화자를 삭제한다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "삭제할 화자 이름"},
                },
                "required": ["name"],
            },
        },
    ]


# ========== Function 실행 ==========

_active_timers: list[asyncio.Task] = []


async def execute_function(
    fc_name: str,
    fc_args: dict,
    state: State,
    mem: dict,
    session,
    analyzer=None,
    speaker_mgr=None,
) -> str:
    """function call을 실행하고 결과 문자열 반환."""
    print(f"  [{ts()}] [tool] {fc_name}({fc_args})")

    try:
        if fc_name == "set_speed":
            new = max(0.5, min(3.0, float(fc_args["speed"])))
            state.speed = new
            state.speed_changed.set()
            if analyzer:
                analyzer.force_speed(new)
            beep_mod.trigger(state, "setting")
            return f"속도를 {new}x로 변경했습니다."

        elif fc_name == "set_volume":
            new = max(0.1, min(3.0, float(fc_args["volume"])))
            state.volume = new
            if analyzer:
                analyzer.force_volume(new)
            beep_mod.trigger(state, "setting")
            return f"볼륨을 {new}로 변경했습니다."

        elif fc_name == "set_sensitivity":
            new = max(0.001, min(0.05, float(fc_args["sensitivity"])))
            state.sensitivity = new
            beep_mod.trigger(state, "setting")
            return f"민감도를 {new}로 변경했습니다."

        elif fc_name == "set_voice":
            voice = str(fc_args["voice_name"]).strip()
            state.voice = voice
            state.session_restart.set()
            beep_mod.trigger(state, "setting")
            return f"음성을 {voice}로 변경합니다. 세션을 재연결합니다."

        elif fc_name == "set_thinking":
            level = fc_args["level"]
            if level in THINK_LEVELS:
                old = state.think_level
                state.think_level = level
                if abs(THINK_LEVELS[level] - THINK_LEVELS[old]) >= 1024:
                    state.session_restart.set()
                beep_mod.trigger(state, "think")
                return f"thinking을 {level}({THINK_LEVELS[level]})로 변경했습니다."
            return f"알 수 없는 레벨: {level}"

        elif fc_name == "set_timer":
            secs = int(fc_args["seconds"])
            msg = fc_args.get("message", "타이머가 끝났습니다!")

            async def _timer():
                await asyncio.sleep(secs)
                beep_mod.trigger(state, "setting")
                beep_mod.trigger(state, "setting")
                print(f"\n  [{ts()}] [타이머] ⏰ {msg}")
                try:
                    await session.send_client_content(
                        turns=types.Content(
                            parts=[types.Part(text=f"[타이머 알림] {secs}초 경과. 사용자에게 알려줘: {msg}")]
                        )
                    )
                except Exception:
                    pass

            task = asyncio.create_task(_timer())
            _active_timers.append(task)
            return f"{secs}초({secs//60}분) 타이머를 설정했습니다."

        elif fc_name == "recall_conversation":
            keyword = fc_args["keyword"].strip().lower()
            max_r = int(fc_args.get("max_results", 5))
            turns = mem.get("turns", [])
            results = []

            # 시간 기반 검색
            time_match = re.search(r"(\d+)\s*(시간|분)", keyword)
            if time_match:
                amount = int(time_match.group(1))
                unit = time_match.group(2)
                delta_min = amount * 60 if unit == "시간" else amount
                now = datetime.now()
                for t in reversed(turns):
                    try:
                        t_time = datetime.strptime(t["time"], "%Y-%m-%d %H:%M:%S")
                        diff = (now - t_time).total_seconds() / 60
                        if diff <= delta_min:
                            results.append(t)
                    except Exception:
                        continue
                results = results[:max_r]
            else:
                # 키워드 검색
                for t in reversed(turns):
                    text = (t.get("user", "") + " " + t.get("ai", "")).lower()
                    if keyword in text:
                        results.append(t)
                        if len(results) >= max_r:
                            break

            if not results:
                return f"'{keyword}' 관련 대화를 찾지 못했습니다."

            lines = []
            for r in results:
                lines.append(f"[{r.get('time','')}] 사용자: {r.get('user','')} / AI: {r.get('ai','')}")
            return "\n".join(lines)

        elif fc_name == "self_note":
            cat = fc_args["category"]
            content = fc_args["content"]
            notes = _load_notes()
            notes.append({
                "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "category": cat,
                "content": content,
            })
            _save_notes(notes)
            print(f"  [{ts()}] [self-note] [{cat}] {content}")
            return f"메모 저장: [{cat}] {content}"

        elif fc_name == "create_plugin":
            pname = fc_args["plugin_name"]
            desc = fc_args["description"]
            code = fc_args["python_code"]

            # AST 기반 안전성 검증
            is_safe, msg = validate_plugin_code(code)
            if not is_safe:
                return f"코드 안전성 검증 실패: {msg}"

            # 파일 저장 (프로젝트 루트 기준 plugins/)
            plugin_dir = Path(__file__).resolve().parent / "plugins"
            plugin_dir.mkdir(exist_ok=True)
            filepath = plugin_dir / f"{pname}.py"

            header = f'"""\n자동 생성 플러그인: {desc}\n생성: {datetime.now()}\n"""\n'
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(header + code)

            # 스킬 레지스트리에 등록
            register_skill(pname, desc, "plugin")

            # 로드
            mod = plugins.reload_plugin(pname)
            if mod:
                beep_mod.trigger(state, "think")
                print(f"  [{ts()}] [evolve] ✨ 새 플러그인 '{pname}' 생성 및 로드 완료!")
                return f"플러그인 '{pname}'을 생성하고 활성화했습니다. 설명: {desc}"
            return f"플러그인 '{pname}' 파일은 생성했지만 로드에 실패했습니다."

        elif fc_name == "list_plugins":
            loaded = plugins.get_all()
            if not loaded:
                return "설치된 플러그인이 없습니다."
            lines = []
            for name, mod in loaded.items():
                info_fn = getattr(mod, "info", None)
                if info_fn:
                    info = info_fn()
                    lines.append(f"- {name}: {info.get('description', '(설명 없음)')}")
                else:
                    lines.append(f"- {name}")
            return "설치된 플러그인:\n" + "\n".join(lines)

        elif fc_name == "run_plugin":
            pname = fc_args["plugin_name"]
            args_str = fc_args.get("args", "{}")
            mod = plugins.get(pname)
            if not mod:
                mod = plugins.reload_plugin(pname)
            if not mod:
                return f"플러그인 '{pname}'을 찾을 수 없습니다."
            exec_fn = getattr(mod, "execute", None)
            if not exec_fn:
                return f"플러그인 '{pname}'에 execute 함수가 없습니다."
            try:
                kwargs = json.loads(args_str) if args_str else {}
            except json.JSONDecodeError:
                kwargs = {"input": args_str}
            result = await exec_fn(state, mem, **kwargs)
            return str(result)

        elif fc_name == "reflect":
            lesson = fc_args.get("lesson", "")
            category = fc_args.get("category", "general")
            add_reflection(lesson, category)
            return f"교훈 기록 완료: [{category}] {lesson}"

        elif fc_name == "detect_intent":
            from prompt_optimizer import detect_intent as _detect_intent
            text = fc_args.get("user_text", "")
            intent = _detect_intent(text)
            return f"감지된 목적: {intent}"

        elif fc_name == "change_beep":
            name = fc_args.get("name", "listen")
            kwargs = {}
            if "frequencies" in fc_args:
                kwargs["frequencies"] = fc_args["frequencies"]
            if "durations" in fc_args:
                kwargs["durations"] = fc_args["durations"]
            if "volume" in fc_args:
                kwargs["volume"] = float(fc_args["volume"])
            if "wave" in fc_args:
                kwargs["wave"] = fc_args["wave"]
            result = beep_mod.update_beep(name, **kwargs)
            await beep_mod.play_beep(name)
            return result

        elif fc_name == "apply_beep_preset":
            preset_name = fc_args.get("preset_name", "기본")
            result = beep_mod.apply_preset(preset_name)
            await beep_mod.play_beep("listen")
            return result

        elif fc_name == "list_beeps":
            config = beep_mod.list_beeps()
            presets = beep_mod.list_presets()
            summary = [f"{k}: {v.get('frequencies', [])}Hz, {v.get('wave', 'sine')}" for k, v in config.items()]
            return f"효과음: {' | '.join(summary)}. 프리셋: {', '.join(presets)}"

        elif fc_name == "enable_auto_adjust":
            if analyzer:
                analyzer.enable_auto()
            return "자동 속도/볼륨 조절을 활성화했습니다."

        elif fc_name == "register_speaker":
            if not speaker_mgr:
                return "화자 등록 기능을 사용할 수 없습니다."
            name = (fc_args.get("name") or "").strip()
            if not name:
                return "화자 이름을 말해주세요."
            speaker_mgr.start_registration(name)
            beep_mod.trigger(state, "listen")
            return f"'{name}' 등록을 시작합니다. 5초간 자연스럽게 말해주세요."

        elif fc_name == "list_speakers":
            if not speaker_mgr:
                return "화자 목록을 불러올 수 없습니다."
            speakers = speaker_mgr.list_speakers()
            if not speakers:
                return "등록된 화자가 없습니다. '내 목소리 등록해줘'라고 말해주세요."
            lines = [f"{s['name']} (턴:{s['total_turns']}, 등록:{s['registered_at'][:10]})" for s in speakers]
            return "등록된 화자: " + ", ".join(lines)

        elif fc_name == "remove_speaker":
            if not speaker_mgr:
                return "화자 삭제 기능을 사용할 수 없습니다."
            name = (fc_args.get("name") or "").strip()
            return speaker_mgr.remove_speaker(name)

        else:
            return f"알 수 없는 함수: {fc_name}"

    except Exception as e:
        return f"실행 오류: {type(e).__name__}: {e}"


def get_notes_context() -> str:
    """self_note 메모를 system instruction에 주입할 문자열로 변환."""
    notes = _load_notes()
    if not notes:
        return ""
    recent = notes[-30:]
    lines = [f"[{n['category']}] {n['content']}" for n in recent]
    return "\n[AI 자기 학습 메모]\n" + "\n".join(lines) + "\n[메모 끝]\n"

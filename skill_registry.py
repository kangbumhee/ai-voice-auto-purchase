"""
skill_registry.py — 기능 레지스트리
• 시스템이 가진 모든 기능(Function Calling 도구 + 플러그인)을 추적
• AI가 새 기능을 만들면 여기에 등록
• 시스템 프롬프트에 "현재 가능한 기능 목록" 주입
"""
import json
import os
from datetime import datetime

SKILLS_FILE = "coach_skills.json"

DEFAULT_SKILLS = [
    {"name": "set_speed", "desc": "음성 재생 속도 변경 (0.5~3.0)", "type": "builtin"},
    {"name": "set_volume", "desc": "음성 볼륨 변경 (0.1~3.0)", "type": "builtin"},
    {"name": "set_sensitivity", "desc": "마이크 민감도 변경", "type": "builtin"},
    {"name": "set_voice", "desc": "음성 변경 (Kore, Puck, Charon 등)", "type": "builtin"},
    {"name": "set_thinking", "desc": "thinking 레벨 변경 (off/light/medium/deep)", "type": "builtin"},
    {"name": "set_timer", "desc": "타이머 설정 (초 단위)", "type": "builtin"},
    {"name": "recall_conversation", "desc": "과거 대화 검색", "type": "builtin"},
    {"name": "self_note", "desc": "메모 저장", "type": "builtin"},
    {"name": "create_plugin", "desc": "새 플러그인 코드 생성", "type": "builtin"},
    {"name": "list_plugins", "desc": "설치된 플러그인 목록", "type": "builtin"},
    {"name": "run_plugin", "desc": "플러그인 실행", "type": "builtin"},
    {"name": "reflect", "desc": "자기성찰 실행", "type": "builtin"},
    {"name": "detect_intent", "desc": "대화 목적 자동 감지", "type": "builtin"},
    {"name": "change_beep", "desc": "효과음 주파수/길이/볼륨/파형 변경", "type": "builtin"},
    {"name": "apply_beep_preset", "desc": "효과음 프리셋 적용 (기본/게임/부드러운/미니멀)", "type": "builtin"},
    {"name": "list_beeps", "desc": "효과음 목록 및 설정 보기", "type": "builtin"},
    {"name": "enable_auto_adjust", "desc": "사용자 말속도/음량에 맞춰 AI 속도·볼륨 자동 조절 ON", "type": "builtin"},
    {"name": "google_search", "desc": "Google 검색 (실시간 정보)", "type": "tool"},
]


def load_skills() -> list:
    if not os.path.exists(SKILLS_FILE):
        save_skills(DEFAULT_SKILLS)
        return list(DEFAULT_SKILLS)
    try:
        with open(SKILLS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return list(DEFAULT_SKILLS)


def save_skills(data: list) -> None:
    with open(SKILLS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def register_skill(name: str, desc: str, skill_type: str = "plugin") -> None:
    """새 스킬 등록 (플러그인 생성 시 자동 호출)."""
    skills = load_skills()
    for s in skills:
        if s.get("name") == name:
            s["desc"] = desc
            s["type"] = skill_type
            s["updated"] = datetime.now().isoformat()
            save_skills(skills)
            print(f"  ★ 스킬 등록(갱신): {name} ({skill_type})")
            return
    skills.append({
        "name": name,
        "desc": desc,
        "type": skill_type,
        "created": datetime.now().isoformat(),
    })
    save_skills(skills)
    print(f"  ★ 스킬 등록: {name} ({skill_type})")


def unregister_skill(name: str) -> None:
    skills = load_skills()
    skills = [s for s in skills if s.get("name") != name]
    save_skills(skills)


def build_skills_summary() -> str:
    """시스템 프롬프트에 주입할 기능 목록."""
    skills = load_skills()
    lines = []
    for s in skills:
        tag = {"builtin": "내장", "plugin": "플러그인", "tool": "도구"}.get(
            s.get("type", ""), s.get("type", "")
        )
        lines.append(f"  • {s.get('name', '')}: {s.get('desc', '')} [{tag}]")
    return "현재 사용 가능한 기능:\n" + "\n".join(lines)

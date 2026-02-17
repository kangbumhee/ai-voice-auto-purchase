# skills.py — 스킬 (Function Calling 없이 로컬 처리)
import json

from config import C
from audio_stream import _log


class SkillHandler:
    def __init__(self):
        self.notes = []
        self.stats = {
            "total_questions": 0,
            "correct": 0,
            "wrong": 0,
        }
        self._load()

    def _load(self):
        try:
            if C.skills_path.exists():
                data = json.loads(
                    C.skills_path.read_text(encoding="utf-8")
                )
                self.notes = data.get("notes", [])
                self.stats = data.get("stats", self.stats)
        except Exception:
            pass

    def _save(self):
        try:
            C.skills_path.write_text(
                json.dumps(
                    {"notes": self.notes, "stats": self.stats},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        except Exception:
            pass

    def handle(self, name: str, args: dict) -> str:
        _log("SKILL", f"🔧 {name}({args})")

        if name == "set_speed":
            speed = float(args.get("speed", 1.0))
            C.SPEED = max(0.5, min(2.0, speed))
            return f"속도 {C.SPEED}x"

        elif name == "set_thinking":
            budget = int(args.get("budget", 0))
            C.THINKING_BUDGET = max(0, min(8192, budget))
            return f"thinking {C.THINKING_BUDGET}"

        elif name == "save_note":
            content = args.get("content", "")
            if content:
                self.notes.append(content)
                self._save()
            return f"메모 저장: {content[:30]}"

        elif name == "get_study_stats":
            s = self.stats
            return (
                f"총 {s['total_questions']}문제 "
                f"정답 {s['correct']} 오답 {s['wrong']}"
            )

        return f"알 수 없음: {name}"

    def record_answer(self, correct: bool):
        self.stats["total_questions"] += 1
        if correct:
            self.stats["correct"] += 1
        else:
            self.stats["wrong"] += 1
        self._save()

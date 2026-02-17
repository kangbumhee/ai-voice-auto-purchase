# AI 음성 코치 — 프로젝트 상태 문서 (v3.0)
> 마지막 업데이트: 2026-02-16
> 이 파일을 새 대화 시작 시 Ctrl+C로 복사하여 붙여넣으세요.

## 프로젝트: AI 음성 코치 (자기진화형)
- **모델**: gemini-2.5-flash-native-audio-preview-12-2025
- **런타임**: Python 3.10+, Windows, Cursor 에디터
- **사용자**: 강범 (경기도 중소기업시연합회 CEO)
- **목표**: 앱 출시 예정
- **위치**: C:\Projects\음성 인식 ai비서\
- **실행**: python coach.py

## 핵심 기능 (v3.0 — 자기진화 완성판)
1. **실시간 음성 대화** — Gemini Live API + VAD
2. **동적 Thinking** — off/light/medium/deep 자동 조절
3. **Google Search 연동** — 실시간 정보 검색
4. **Function Calling** — AI가 직접 시스템 설정 변경
5. **대화 메모리** — coach_memory.json (최근 50턴)
6. **셀프노트** — coach_notes.json (AI 자체 메모)
7. **플러그인 시스템** — AI가 코드 생성 → AST 검증 → 자동 로드
8. **자기성찰** — 10턴마다 자동 평가, 교훈 축적 (coach_reflection.json)
9. **프롬프트 자동 최적화** — 대화 목적(시험/검색/코딩/잡담) 감지
10. **스킬 레지스트리** — 모든 기능 추적 (coach_skills.json)
11. **세션 재개** — 10분 연결 끊겨도 자동 복원
12. **컨텍스트 압축** — 15분 제한 해제, 무제한 대화
13. **AST 코드 검증** — AI 생성 코드 안전성 보장
14. **30종 음성** — Kore(여/단호), Puck(남/활발) 등
15. **효과음 JSON화** — beep_config.json 기반, AI가 change_beep / apply_beep_preset / list_beeps로 변경
16. **말속도·볼륨 자동 맞춤** — speech_analyzer: 사용자 발화 분석 → AI 속도/볼륨 추천, enable_auto_adjust로 재활성화
17. **통합 로깅** — logger.py 카테고리별 색상, log_level, 턴 요약(log_turn_summary)

## 파일 구조 (17개 파일)
| 파일 | 기능 | 상태 |
|------|------|------|
| coach.py | 엔트리포인트 | ✅ |
| config.py | 상수, State | ✅ 수정 |
| audio_io.py | 마이크/스피커 | ✅ |
| vad.py | 음성감지 | ✅ |
| gemini_session.py | Gemini 연결 | ✅ 수정 |
| thinking.py | 동적 씽킹 | ✅ |
| commands.py | 음성 명령 | ✅ |
| memory.py | 대화 메모리 | ✅ |
| beep.py | 효과음 | ✅ |
| self_evolve.py | Function Calling | ✅ 수정 |
| **reflection.py** | 자기성찰 | ★ NEW |
| **plugin_sandbox.py** | 코드 검증 | ★ NEW |
| **session_manager.py** | 세션재개+압축 | ★ NEW |
| **prompt_optimizer.py** | 프롬프트 최적화 | ★ NEW |
| **skill_registry.py** | 스킬 레지스트리 | ★ NEW |
| **speech_analyzer.py** | 사용자 말속도/음량 분석 → AI 속도·볼륨 자동 조절 | ★ NEW |
| **logger.py** | 통합 로깅 (카테고리별 색상, 턴 요약) | ★ NEW |
| plugins/__init__.py | 플러그인 로더 | ✅ |
| plugins/_base.py | 플러그인 기반 | ✅ |

## 자기진화 워크플로우
```
사용자 음성 → Gemini 판단
  ├─ 일반 대화 → 목적 감지 → 프롬프트 최적화 → 음성 응답
  ├─ 설정 명령 → Function Calling → set_speed/volume/voice 등
  ├─ 새 기능 요청 → create_plugin → AST 검증 → 저장 → 스킬 등록
  ├─ 정보 요청 → Google Search → 응답
  └─ 매 10턴 → 자기성찰 → 교훈 축적 → 다음 세션에 반영
```

## 데이터 파일
| 파일 | 내용 |
|------|------|
| coach_memory.json | 대화 기록 (최대 50턴) |
| coach_notes.json | AI 메모 |
| coach_reflection.json | 성찰 기록 (최대 50건) |
| coach_skills.json | 기능 레지스트리 |
| session_handle.json | 세션 재개 핸들 |
| beep_config.json | 효과음 설정 (listen/done/setting/think/error/timer, 프리셋: 기본/게임/부드러운/미니멀) |

## 현재 설정값
- Speed: 1.5x, Volume: 1.0, Sensitivity: 0.006
- VAD: silence 38 chunks (~1.2s), prefix 16 chunks
- Thinking: light (512), auto-adjust 활성
- Voice: Kore (여성/단호)
- Session: 재개 ON, 압축 ON (trigger 100k, target 80k)
- 비용: 분당 약 ₩10 (VAD 적용 후)

## 적용한 자기진화 스킬 요약
- **Self-Reflection Loop** — 10턴마다 응답 품질 평가, coach_reflection.json에 교훈 저장
- **Prompt Auto-Optimization** — intent(시험/검색/코딩/잡담) 감지 → 목적별 프롬프트·thinking_budget
- **Safe Code Generation** — create_plugin 시 AST 검증(exec, subprocess 등 차단)
- **Session Resumption** — session_handle.json으로 10분 제한 극복
- **Context Window Compression** — trigger 100k / target 80k로 무제한 대화
- **Skill Registry** — coach_skills.json에 내장·플러그인·도구 등록, 시스템 프롬프트 주입
- **Speech Analyzer** — 발화 글자/초·평균음량 → AI 속도/볼륨 추천, 가중평균(30% 기존 + 70% 추천), set_speed/set_volume 시 자동 OFF, enable_auto_adjust로 재활성화

## 다음 할 일
- [ ] UI 개발 (Flutter/React Native)
- [ ] PyInstaller 패키징
- [ ] 다국어 지원
- [ ] 사용자 프로필 시스템
- [ ] 앱 스토어 출시 준비

## 사용자 환경
- OS: Windows
- 마이크/스피커: Corsair VOID PRO USB (2채널)
- 편집기: Cursor

## 해결된 버그 이력
1. gemini-2.0-flash-live-001 모델 폐기 → 2.5 flash native audio로 교체
2. Corsair 2채널 마이크 → mono 변환 추가
3. receive_audio 한 턴 후 종료 → while True 루프로 수정
4. 말해도 반응 없음 → VAD 초기 스트림 활성화 + keep-alive 추가
5. 음성 명령 인식 실패 → 개별 단어 검색으로 매칭 강화
6. 응답 지연 → silence_duration_ms 1500→800, VAD_SILENCE_CHUNKS 50→30

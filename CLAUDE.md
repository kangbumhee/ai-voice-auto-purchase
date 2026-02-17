# AI 음성 코치 프로젝트

## 기술 스택
- Python 3.10+, asyncio
- google-genai SDK (Gemini Live API)
- sounddevice + numpy (실시간 오디오)
- 모델: gemini-2.5-flash-native-audio-preview-12-2025

## 프로젝트 구조
- `config.py`: 모든 설정 상수와 전역 상태 (속도/볼륨/민감도/thinking 레벨)
- `audio_io.py`: 마이크 InputStream, 스피커 OutputStream 관리
- `vad.py`: 클라이언트 사이드 VAD (Voice Activity Detection)
- `gemini_session.py`: Gemini Live API WebSocket 연결, 오디오 송수신
- `thinking.py`: 발화 복잡도 분석 → thinking_budget 자동 조절
- `commands.py`: 음성 명령 파싱 (속도/볼륨/민감도/메모리 등)
- `memory.py`: JSON 파일 기반 대화 기록 저장/로드/컨텍스트 빌드
- `beep.py`: 사인파 효과음 생성 및 비동기 재생
- `coach.py`: 메인 진입점, 세션 오케스트레이션

## 코딩 규칙
- 타입 힌트 사용 (파라미터, 리턴 타입)
- 모든 async 함수는 CancelledError를 graceful하게 처리
- 전역 상태는 config.py의 State 클래스에서만 관리
- 로그 출력은 config.py의 ts() 함수로 타임스탬프 포함
- 한국어 사용자 대상 → 로그 메시지는 한국어

## 빌드/실행
- 설치: `pip install google-genai sounddevice numpy`
- 실행: `python coach.py`
- API 키: config.py의 API_KEY 변수에 설정

## 주의사항
- Corsair VOID PRO USB는 2채널 마이크 → mono 변환 필수
- Live API는 세션 중 config 변경 불가 → thinking 레벨 변경 시 세션 재연결
- VAD로 무음 시 전송 차단하여 비용 절감
- Google Search grounding 활성화됨 (Free tier 500 RPD)

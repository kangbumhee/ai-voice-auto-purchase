---
name: add-feature
description: AI 음성 코치에 새 기능 추가
disable-model-invocation: true
---
AI 음성 코치에 기능을 추가합니다: $ARGUMENTS

1. config.py에 필요한 설정 상수 추가
2. 해당 모듈 파일에 기능 구현 (새 모듈이면 파일 생성)
3. coach.py에서 import 및 연결
4. CLAUDE.md의 프로젝트 구조 섹션 업데이트
5. `python coach.py`로 실행 테스트
6. 커밋 메시지: "feat: [기능명]"

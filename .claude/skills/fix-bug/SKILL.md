---
name: fix-bug
description: AI 음성 코치 버그 수정
disable-model-invocation: true
---
버그를 수정합니다: $ARGUMENTS

1. 사용자가 보낸 로그에서 에러 위치 파악
2. 해당 모듈 파일만 수정 (다른 파일 건드리지 않기)
3. `python coach.py`로 실행 테스트
4. 커밋 메시지: "fix: [버그 설명]"

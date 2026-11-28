# STATE — 지금 상태 (매번 고쳐 쓰는 문서)

마지막 갱신: 2026-11-28 · 벼리

## 지금 단계
그날의 상태 기록기(`seed/snapshot.py`, `.github/workflows/snapshot.yml`) 첫 시험 전.

## 돌아가는 것
- 매일 국내 21:00 KST, 미국 06:20 KST에 GitHub Actions가 메리츠 현재가 상태를 전 종목 받아 `snapshots` 브랜치에 저장(CSV gzip).

## 다음 할 일
1. 사용자: Actions 비밀값 MERITZ_APP_KEY, MERITZ_APP_SECRET(, MERITZ_MAC) 입력
2. 시험 실행(20종목) → 메리츠가 해외(GitHub) 접속을 받는지 확인
3. 전 종목 실행 시간 확인
4. 개인 PC: 과거 일봉 수집, 드라이브 공유, 요약 표

## 확인 필요
- 메리츠 해외 IP 허용 여부, 같은 앱키를 다른 곳에서 쓸 때 토큰 충돌

# 작업 계획서: 부동산 매물 트래커 구축

## Phase 1: 환경 설정 및 Harness 구축 ✅
- [x] 프로젝트 구조 생성 (`src/`, `harnesses/`, `docs/`)
- [x] `requirements.txt` 정의 (playwright, notion-client, pytest, pytest-asyncio)
- [x] ADR-001 업데이트 (requests → Playwright 헤드리스 방식)
- [x] **Harness 1:** 네이버 부동산 API 응답 검증 (6/6 PASSED)
- [x] **Harness 2:** 노션 API 쓰기 권한 및 연결 테스트 (6/6 PASSED)

## Phase 2: 코어 로직 개발 ✅
- [x] `src/scraper.py`: 단지 ID를 받아 매매/전세/월세 건수를 반환하는 클래스 구현
- [x] `src/notion_client.py`: 데이터를 노션 DB 형식에 맞춰 insert하는 클래스 구현
- [x] `main.py`: 전체 흐름 제어 및 에러 핸들링 로직 구현
- [x] **스크롤 페이지네이션 수정:** `window.scrollTo` → `.item_list.item_list--article` 컨테이너 직접 스크롤 (20건 고정 → 최대 1,020건 수집)

## Phase 3: 배포 및 자동화 ✅
- [x] `.github/workflows/daily_check.yml` 작성 (매일 오전 9시 KST 실행)
- [x] GitHub Secrets 설정 가이드 작성

## Acceptance Criteria (완료 조건)
- `pytest harnesses/` 실행 시 모든 테스트 통과.
- `python main.py` 실행 시 노션 데이터베이스에 새로운 행이 추가됨. ✅ (검증 완료)

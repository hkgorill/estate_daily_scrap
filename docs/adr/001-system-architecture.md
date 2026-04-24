# ADR 001: 아파트 매물 자동 트래킹 시스템 아키텍처

## 1. Context (배경)
- 관심 있는 아파트 단지(5~10개)의 전/월세 매물 건수를 매일 정해진 시간에 확인하고 기록해야 함.
- 24시간 가동되어야 하며, 비용은 무료여야 함.
- 결과물은 Notion 데이터베이스에 누적 기록되어야 함.

## 2. Decision (결정사항)
- **언어:** Python 3.10+ (스크래핑 라이브러리 생태계 및 AI 생성 효율성 고려)
- **실행 환경:** GitHub Actions (Cron 스케줄러 활용하여 서버 비용 0원 실현)
- **데이터 소스:** 네이버 부동산 (`new.land.naver.com`) Playwright 헤드리스 브라우저 방식
- **데이터 저장:** Notion API (Official SDK 사용)
- **개발 방법론:** Harness-driven 개발 (테스트 코드를 먼저 작성하고 본 코드를 완성)

## 3. Rationale (근거)
- **GitHub Actions:** 별도의 서버 관리 없이 24시간 스케줄링 가능.
- **Python:** Java에 비해 비동기 스크래핑 코드가 간결하여 AI 에이전트가 오류 없이 작성할 확률이 높음.
- **Playwright 헤드리스:** 단순 requests 방식은 네이버의 API 인증(세션 토큰, Rate Limit) 정책으로 인해 동작하지 않음.
  Playwright는 실제 브라우저를 구동하여 JS 실행 및 쿠키를 자동으로 처리하고,
  네트워크 인터셉트로 내부 API 응답을 안정적으로 캡처함.
- **네트워크 인터셉트 전략:** DOM 파싱보다 API JSON 응답을 직접 캡처하는 방식이 레이아웃 변경에 더 강건함.

## 4. Consequences (결과)
- 네이버 부동산의 내부 API 구조 또는 URL이 변경될 경우 인터셉트 필터 수정이 필요함.
- GitHub Actions workflow에 `playwright install chromium --with-deps` 단계 추가 필요.
- GitHub Secrets를 통해 Notion API Key와 Token을 안전하게 관리해야 함.
- 실행 시간이 requests 방식(~1초)보다 길어짐 (브라우저 실행 포함 ~10초 예상).

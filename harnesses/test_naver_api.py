"""
Harness 1: 네이버 부동산 Playwright 기반 API 응답 검증

목적:
  - Playwright 헤드리스 브라우저로 네이버 부동산 단지 페이지를 방문한다.
  - 브라우저가 자동으로 호출하는 내부 API 응답을 네트워크 인터셉트로 캡처한다.
  - src/scraper.py 구현 전에, 우리가 의존할 데이터가 실제로 존재하는지 확인한다.
  - 이 Harness가 통과해야 Phase 2(scraper.py 구현)를 시작할 수 있다.

조사 결과 (TestDiagnosis 실행으로 확정):
  - 실제 매물 목록 API: https://new.land.naver.com/api/articles/complex/{complexNo}
  - 응답 구조: {"isMoreData": bool, "articleList": [...], "totalCount": int}
  - tradeType 파라미터: "" = 전체, "B1" = 전세, "B2" = 월세

실행 방법:
  pytest harnesses/test_naver_api.py -v -s
"""
import pytest
from playwright.async_api import async_playwright, Response

# 테스트에 사용할 단지 목록 (최대 10개까지 추가 가능)
# {"id": "네이버 단지 ID", "name": "단지명"}
COMPLEXES = [
    {"id": "122109", "name": "힐스테이트 중동"},{"id": "17558", "name": "성지 리벨루스"}, 
]

# 단일 테스트용 대표 단지 (COMPLEXES[0] 기반)
COMPLEX_ID = COMPLEXES[0]["id"]
COMPLEX_URL = f"https://new.land.naver.com/complexes/{COMPLEX_ID}"

# TestDiagnosis 실행으로 확정된 API URL 기본 경로 (ID는 동적으로 결합)
ARTICLE_API_BASE = "api/articles/complex/"

BROWSER_CONTEXT_OPTIONS = {
    "user_agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "locale": "ko-KR",
}


# ---------------------------------------------------------------------------
# 공통 헬퍼
# ---------------------------------------------------------------------------

async def fetch_article_data(complex_id: str) -> dict | None:
    """
    Playwright로 단지 페이지를 방문하고, 매물 목록 API 응답을 캡처하여 반환한다.

    Args:
        complex_id: 네이버 부동산 단지 ID (예: "111515")

    Returns:
        {"url": str, "body": dict} 또는 None (캡처 실패 시)

    Note:
        인터셉트 패턴을 complex_id 기반으로 동적 생성하므로
        COMPLEXES 목록에 어떤 ID를 추가해도 올바르게 동작한다.
    """
    captured: list[dict] = []
    pattern = f"{ARTICLE_API_BASE}{complex_id}"  # ID별 고유 패턴
    target_url = f"https://new.land.naver.com/complexes/{complex_id}"

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(**BROWSER_CONTEXT_OPTIONS)
        page = await context.new_page()

        async def on_response(response: Response):
            if pattern in response.url and response.status == 200:
                try:
                    body = await response.json()
                    if body and isinstance(body, dict) and "articleList" in body:
                        captured.append({"url": response.url, "body": body})
                except Exception:
                    pass

        page.on("response", on_response)
        await page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(5000)
        await browser.close()

    return captured[0] if captured else None


# ---------------------------------------------------------------------------
# TestDiagnosis: 실행 결과를 보고 정확한 API URL 패턴을 파악한다
# ---------------------------------------------------------------------------

class TestDiagnosis:
    """
    [완료] 네이버 부동산 단지 페이지에서 발생하는 모든 API 호출을 출력한다.
    조사 결과: api/articles/complex/{complexNo} 패턴으로 확정.
    재조사가 필요할 때만 실행: pytest harnesses/test_naver_api.py::TestDiagnosis -v -s
    """

    @pytest.mark.asyncio
    async def test_print_all_api_calls(self):
        """[탐색] 단지 페이지 로드 중 발생하는 모든 JSON API 호출 목록을 출력한다."""
        api_calls: list[dict] = []

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(**BROWSER_CONTEXT_OPTIONS)
            page = await context.new_page()

            async def on_response(response: Response):
                content_type = response.headers.get("content-type", "")
                if "json" in content_type and response.status == 200:
                    try:
                        body = await response.json()
                        if body:
                            api_calls.append({
                                "url": response.url,
                                "type": type(body).__name__,
                                "preview": str(body)[:200],
                            })
                    except Exception:
                        pass

            page.on("response", on_response)
            await page.goto(
                f"https://new.land.naver.com/complexes/{COMPLEX_ID}",
                wait_until="domcontentloaded",
                timeout=30000,
            )
            await page.wait_for_timeout(5000)
            await browser.close()

        print(f"\n  === 단지 페이지에서 발생한 JSON API 호출 (총 {len(api_calls)}개) ===")
        for i, call in enumerate(api_calls):
            print(f"\n  [{i+1}] {call['url'][:100]}")
            print(f"       내용: {call['preview'][:150]}")

        assert len(api_calls) > 0, "JSON API 호출이 하나도 캡처되지 않았습니다."


# ---------------------------------------------------------------------------
# TestNaverApiResponse: 실제 검증 테스트
# ---------------------------------------------------------------------------

class TestNaverApiResponse:
    """
    Harness 본 테스트.
    pytest harnesses/test_naver_api.py::TestNaverApiResponse -v -s
    """

    @pytest.mark.asyncio
    async def test_browser_can_reach_complex_page(self):
        """Playwright로 단지 페이지에 접근할 수 있어야 한다."""
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(**BROWSER_CONTEXT_OPTIONS)
            page = await context.new_page()
            response = await page.goto(COMPLEX_URL, timeout=30000)
            status = response.status
            await browser.close()

        assert status == 200, f"단지 페이지가 {status}를 반환했습니다."
        print(f"\n  [OK] 단지 페이지 HTTP {status}")

    @pytest.mark.asyncio
    async def test_article_api_is_intercepted(self):
        """페이지 로드 시 매물 목록 API가 자동으로 호출되고 캡처되어야 한다."""
        result = await fetch_article_data(COMPLEX_ID)

        assert result is not None, (
            f"'{ARTICLE_API_PATTERN}' 패턴의 API가 캡처되지 않았습니다."
        )
        print(f"\n  [OK] API 캡처 성공: {result['url'][:80]}...")

    @pytest.mark.asyncio
    async def test_response_has_article_list(self):
        """캡처된 응답에 articleList 키가 있어야 한다."""
        result = await fetch_article_data(COMPLEX_ID)
        assert result is not None, "API 응답이 캡처되지 않았습니다."

        body = result["body"]
        assert "articleList" in body, (
            f"'articleList' 키가 없습니다. 실제 키: {list(body.keys())}"
        )
        print(f"\n  [OK] articleList 키 확인. 전체 키: {list(body.keys())}")

    @pytest.mark.asyncio
    async def test_article_count_is_non_negative(self):
        """매물 건수가 0 이상의 정수여야 한다."""
        result = await fetch_article_data(COMPLEX_ID)
        assert result is not None, "API 응답이 캡처되지 않았습니다."

        article_list = result["body"].get("articleList", [])
        total_count = result["body"].get("totalCount", len(article_list))
        assert isinstance(total_count, int) and total_count >= 0
        print(f"\n  [OK] 전체 매물 건수: {total_count}건 (1페이지 노출: {len(article_list)}건)")

    @pytest.mark.asyncio
    async def test_all_complexes_return_article_data(self):
        """
        COMPLEXES 목록의 모든 단지에 대해 매물 데이터를 정상 수집할 수 있어야 한다.
        단지를 추가할 때마다 이 테스트가 자동으로 검증한다.
        """
        results = {}
        for complex_info in COMPLEXES:
            cid = complex_info["id"]
            name = complex_info["name"]
            result = await fetch_article_data(cid)
            results[cid] = result
            if result:
                count = len(result["body"].get("articleList", []))
                print(f"\n  [OK] {name} ({cid}): {count}건")
            else:
                print(f"\n  [FAIL] {name} ({cid}): 캡처 실패")

        failed = [cid for cid, r in results.items() if r is None]
        assert not failed, f"다음 단지 ID에서 데이터를 가져오지 못했습니다: {failed}"

    @pytest.mark.asyncio
    async def test_print_first_article_structure(self):
        """
        [탐색용] 첫 번째 매물의 전체 필드를 출력한다.
        scraper.py 에서 어떤 키를 사용할지 파악하기 위한 테스트.
        """
        result = await fetch_article_data(COMPLEX_ID)
        if result is None:
            print("\n  API가 캡처되지 않았습니다.")
            assert True
            return

        body = result["body"]
        article_list = body.get("articleList", [])
        print(f"\n  ===== 캡처된 API 응답 구조 =====")
        print(f"  API URL   : {result['url'][:100]}...")
        print(f"  최상위 키 : {list(body.keys())}")
        print(f"  totalCount: {body.get('totalCount', 'N/A')}")
        print(f"  isMoreData: {body.get('isMoreData', 'N/A')}")
        if article_list:
            first = article_list[0]
            print(f"\n  [첫 번째 매물 필드]")
            for key, value in first.items():
                print(f"    {key}: {value}")
        else:
            print("  현재 매물이 없습니다.")
        print("  =================================")
        assert True

"""
src/scraper.py

네이버 부동산에서 단지별 매매/전세/월세 매물 건수를 수집한다.

설계 원칙:
  - Playwright 헤드리스 브라우저를 사용해 세션 인증을 자동으로 처리한다.
  - tm= URL 파라미터로 거래 유형을 필터링하고, 브라우저의 API 응답을 인터셉트한다.
  - isMoreData=True인 경우 스크롤 페이지네이션으로 전체 건수를 집계한다.
  - 단지 1개당 브라우저 1개를 열고, 거래 유형별로 별도 페이지를 사용한다.
  - 네트워크 오류 시 최대 MAX_RETRIES 회 재시도한다.
"""
import asyncio
import logging
from dataclasses import dataclass

from playwright.async_api import async_playwright, Page, Response

logger = logging.getLogger(__name__)

# 거래 유형 파라미터 (URL의 tm=값, 한글명)
TRADE_TYPES: list[tuple[str, str]] = [
    ("a1", "매매"),
    ("b1", "전세"),
    ("b2", "월세"),
]

BROWSER_CONTEXT_OPTIONS = {
    "user_agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "locale": "ko-KR",
}

BASE_COMPLEX_URL = "https://new.land.naver.com/complexes/{complex_id}"
MAX_SCROLL_PAGES = 50    # 안전 상한 (1,000건)
PAGE_TIMEOUT_MS = 60000  # 60초 (GitHub Actions 네트워크 지연 대응)
MAX_RETRIES = 3          # 네트워크 오류 시 재시도 횟수
RETRY_DELAY_S = 5        # 재시도 간격(초)

# 아티클 리스트의 스크롤 컨테이너 CSS 셀렉터 (진단으로 확정)
ARTICLE_LIST_SELECTOR = ".item_list.item_list--article"

# 스크롤 JS: 컨테이너를 맨 아래로 내린다
_SCROLL_JS = f"""
    () => {{
        const el = document.querySelector('{ARTICLE_LIST_SELECTOR}');
        if (!el) return false;
        el.scrollTop = el.scrollHeight;
        return true;
    }}
"""


@dataclass
class ComplexResult:
    """단지 1개의 스크래핑 결과."""
    complex_id: str
    complex_name: str
    매매: int
    전세: int
    월세: int

    def to_dict(self) -> dict:
        return {
            "complex_id": self.complex_id,
            "complex_name": self.complex_name,
            "매매": self.매매,
            "전세": self.전세,
            "월세": self.월세,
        }


async def _count_articles_by_trade(
    page: Page,
    complex_id: str,
    trade_param: str,
    trade_name: str,
) -> int:
    """
    특정 거래 유형의 총 매물 건수를 반환한다.

    1. tm= 파라미터가 포함된 URL로 이동 (거래 유형 필터 적용)
    2. 브라우저의 articles API 응답을 인터셉트하여 articleList를 수집
    3. isMoreData=True 이면 스크롤하여 다음 페이지 로드 반복
    """
    collected: list[dict] = []
    is_more_data = True
    pattern = f"api/articles/complex/{complex_id}"

    async def on_response(response: Response) -> None:
        nonlocal is_more_data
        if pattern not in response.url or response.status != 200:
            return
        try:
            body = await response.json()
            if body and isinstance(body, dict) and "articleList" in body:
                collected.append(body)
                is_more_data = bool(body.get("isMoreData", False))
        except Exception:
            pass

    page.on("response", on_response)

    # ms=0,0 대신 실제 좌표를 사용하지 않아도 단지 ID 기반으로 API가 호출된다.
    # 단, 빈 좌표보다 실제 서울 중심부 좌표를 쓰면 타임아웃 가능성이 줄어든다.
    url = (
        BASE_COMPLEX_URL.format(complex_id=complex_id)
        + f"?ms=37.5,127.0,17&a=APT%3AABYG%3AJGC&e=RETAIL&tm={trade_param}"
    )
    await page.goto(url, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT_MS)
    await page.wait_for_timeout(3000)

    scroll_count = 0
    while is_more_data and scroll_count < MAX_SCROLL_PAGES:
        prev_total = sum(len(b.get("articleList", [])) for b in collected)

        # window 대신 아티클 리스트 컨테이너를 직접 스크롤
        scrolled = await page.evaluate(_SCROLL_JS)
        if not scrolled:
            logger.warning("[%s] %s 스크롤 컨테이너를 찾지 못함, 중단", complex_id, trade_name)
            break

        await page.wait_for_timeout(2000)
        new_total = sum(len(b.get("articleList", [])) for b in collected)

        if new_total == prev_total:
            logger.warning("[%s] %s 스크롤 후 새 데이터 없음, 페이지네이션 중단", complex_id, trade_name)
            break
        scroll_count += 1

    page.remove_listener("response", on_response)

    total = sum(len(b.get("articleList", [])) for b in collected)
    logger.info("[%s] %s 건수: %d건 (스크롤 %d회)", complex_id, trade_name, total, scroll_count)
    return total


async def scrape_complex(complex_id: str, complex_name: str) -> ComplexResult:
    """
    단지 ID와 이름을 받아 매매/전세/월세 건수를 담은 ComplexResult를 반환한다.

    - 브라우저 1개 + 페이지 3개로 세션을 재사용한다.
    - 각 거래 유형별로 최대 MAX_RETRIES 회 재시도한다.
    """
    counts: dict[str, int] = {}

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(**BROWSER_CONTEXT_OPTIONS)

        for trade_param, trade_name in TRADE_TYPES:
            last_error: Exception | None = None

            for attempt in range(1, MAX_RETRIES + 1):
                page = await context.new_page()
                try:
                    count = await _count_articles_by_trade(
                        page, complex_id, trade_param, trade_name
                    )
                    counts[trade_name] = count
                    last_error = None
                    break  # 성공 시 재시도 루프 탈출
                except Exception as e:
                    last_error = e
                    logger.warning(
                        "[%s] %s 수집 실패 (시도 %d/%d): %s",
                        complex_id, trade_name, attempt, MAX_RETRIES, type(e).__name__,
                    )
                    if attempt < MAX_RETRIES:
                        await asyncio.sleep(RETRY_DELAY_S * attempt)
                finally:
                    await page.close()

            if last_error is not None:
                logger.error(
                    "[%s] %s 최종 실패: %s", complex_id, trade_name, last_error
                )
                counts[trade_name] = -1

        await browser.close()

    return ComplexResult(
        complex_id=complex_id,
        complex_name=complex_name,
        매매=counts.get("매매", -1),
        전세=counts.get("전세", -1),
        월세=counts.get("월세", -1),
    )


async def scrape_all(complexes: list[dict]) -> list[ComplexResult]:
    """
    단지 목록 전체를 순차적으로 스크래핑하고 결과 리스트를 반환한다.

    Args:
        complexes: [{"id": "111515", "name": "힐스테이트 중동"}, ...] 형식의 리스트

    Returns:
        ComplexResult 리스트
    """
    results = []
    for complex_info in complexes:
        logger.info("스크래핑 시작: %s (%s)", complex_info["name"], complex_info["id"])
        result = await scrape_complex(complex_info["id"], complex_info["name"])
        results.append(result)
        logger.info(
            "스크래핑 완료: %s → 매매=%d, 전세=%d, 월세=%d",
            result.complex_name, result.매매, result.전세, result.월세,
        )
    return results

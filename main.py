"""
main.py

아파트 매물 트래커 진입점.

실행 방법:
  python main.py

GitHub Actions 환경에서는 .env 대신 GitHub Secrets가 환경변수로 주입된다.
"""
import asyncio
import logging
import sys
from datetime import date

from dotenv import load_dotenv

from src.scraper import scrape_all
from src.notion_client import NotionWriter

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

# 추적할 단지 목록 (최대 10개)
# 네이버 부동산 단지 ID: https://new.land.naver.com/complexes/{id} 에서 확인
COMPLEXES = [
    {"id": "111515", "name": "힐스테이트 중동"},
    # 단지를 추가하려면 아래에 계속 입력:
    # {"id": "000000", "name": "단지명"},
]


async def main() -> None:
    scrap_date = date.today()
    logger.info("===== 매물 트래킹 시작: %s =====", scrap_date)
    logger.info("대상 단지: %d개", len(COMPLEXES))

    # 1. 스크래핑
    logger.info("[Step 1] 네이버 부동산 스크래핑 시작...")
    results = await scrape_all(COMPLEXES)

    # 2. 결과 출력
    logger.info("\n[Step 2] 수집 결과 요약:")
    logger.info("%-20s %6s %6s %6s", "단지명", "매매", "전세", "월세")
    logger.info("-" * 42)
    for r in results:
        logger.info(
            "%-20s %6s %6s %6s",
            r.complex_name,
            str(r.매매) if r.매매 >= 0 else "오류",
            str(r.전세) if r.전세 >= 0 else "오류",
            str(r.월세) if r.월세 >= 0 else "오류",
        )

    # 3. Notion 기록
    logger.info("\n[Step 3] Notion DB 기록 시작...")
    writer = NotionWriter.from_env()
    page_ids = writer.insert_all(results, scrap_date=scrap_date)

    logger.info("===== 완료: %d/%d건 기록 성공 =====", len(page_ids), len(results))


if __name__ == "__main__":
    asyncio.run(main())

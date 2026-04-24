"""
src/notion_client.py

스크래핑 결과를 Notion 데이터베이스에 기록한다.

DB 스펙 (방식 A: 날짜 x 단지 = 1행 누적):
  - 단지명     : Title
  - 스크랩 날짜: Date
  - 단지ID     : Rich Text
  - 매매       : Number
  - 전세       : Number
  - 월세       : Number
"""
import logging
import os
from datetime import date

from notion_client import Client
from notion_client.errors import APIResponseError

from src.scraper import ComplexResult

logger = logging.getLogger(__name__)


class NotionWriter:
    """Notion DB에 매물 건수 행을 추가하는 클라이언트."""

    def __init__(self, api_key: str, database_id: str) -> None:
        self._client = Client(auth=api_key)
        self._database_id = database_id

    @classmethod
    def from_env(cls) -> "NotionWriter":
        """환경변수에서 인증 정보를 읽어 인스턴스를 생성한다."""
        api_key = os.getenv("NOTION_API_KEY", "")
        database_id = os.getenv("NOTION_DATABASE_ID", "")
        if not api_key or not database_id:
            raise ValueError(
                "NOTION_API_KEY 또는 NOTION_DATABASE_ID가 설정되지 않았습니다. "
                ".env 파일을 확인하세요."
            )
        return cls(api_key=api_key, database_id=database_id)

    def _build_properties(self, result: ComplexResult, scrap_date: date) -> dict:
        """ComplexResult를 Notion 페이지 properties 형식으로 변환한다."""
        return {
            "단지명": {
                "title": [{"text": {"content": result.complex_name}}]
            },
            "스크랩 날짜": {
                "date": {"start": str(scrap_date)}
            },
            "단지ID": {
                "rich_text": [{"text": {"content": result.complex_id}}]
            },
            "매매": {"number": result.매매 if result.매매 >= 0 else None},
            "전세": {"number": result.전세 if result.전세 >= 0 else None},
            "월세": {"number": result.월세 if result.월세 >= 0 else None},
        }

    def insert_result(self, result: ComplexResult, scrap_date: date | None = None) -> str:
        """
        단지 1개의 스크래핑 결과를 Notion DB에 행으로 추가한다.

        Args:
            result: scraper.ComplexResult 인스턴스
            scrap_date: 기록할 날짜 (None이면 오늘)

        Returns:
            생성된 Notion 페이지 ID
        """
        if scrap_date is None:
            scrap_date = date.today()

        properties = self._build_properties(result, scrap_date)

        try:
            response = self._client.pages.create(
                parent={"database_id": self._database_id},
                properties=properties,
            )
            page_id = response["id"]
            logger.info(
                "[Notion] 기록 완료: %s (%s) → page_id=%s",
                result.complex_name, scrap_date, page_id,
            )
            return page_id
        except APIResponseError as e:
            logger.error(
                "[Notion] 기록 실패: %s → %s",
                result.complex_name, str(e),
            )
            raise

    def insert_all(
        self,
        results: list[ComplexResult],
        scrap_date: date | None = None,
    ) -> list[str]:
        """
        여러 단지의 스크래핑 결과를 순차적으로 Notion DB에 기록한다.

        Returns:
            생성된 Notion 페이지 ID 리스트
        """
        if scrap_date is None:
            scrap_date = date.today()

        page_ids = []
        for result in results:
            try:
                page_id = self.insert_result(result, scrap_date)
                page_ids.append(page_id)
            except APIResponseError as e:
                logger.error(
                    "[Notion] %s 기록 건너뜀: %s", result.complex_name, str(e)
                )
        return page_ids

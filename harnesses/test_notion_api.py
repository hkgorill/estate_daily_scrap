"""
Harness 2: Notion API 연결 및 쓰기 권한 검증

목적:
  - .env의 NOTION_API_KEY, NOTION_DATABASE_ID가 유효한지 확인한다.
  - Notion DB의 컬럼 구조가 scraper.py가 기대하는 스펙과 일치하는지 검증한다.
  - 테스트용 행(row)을 실제로 insert하고 삭제하여 쓰기 권한을 확인한다.
  - 이 Harness가 통과해야 Phase 2(notion_client.py 구현)를 시작할 수 있다.

DB 스펙 (방식 A: 날짜 x 단지 = 1행 누적):
  - 단지명     : Title
  - 스크랩 날짜: Date
  - 단지ID     : Rich Text
  - 매매       : Number
  - 전세       : Number
  - 월세       : Number

실행 방법:
  pytest harnesses/test_notion_api.py -v -s
"""
import os
import pytest
from datetime import date
from dotenv import load_dotenv
from notion_client import Client
from notion_client.errors import APIResponseError

load_dotenv()

NOTION_API_KEY = os.getenv("NOTION_API_KEY", "")
NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID", "")

# Notion DB 컬럼 스펙 (Phase 2 notion_client.py가 의존하는 계약)
EXPECTED_PROPERTIES = {
    "단지명": "title",
    "스크랩 날짜": "date",
    "단지ID": "rich_text",
    "매매": "number",
    "전세": "number",
    "월세": "number",
}

# 테스트용 더미 데이터 (Harness 실행 후 자동 삭제)
TEST_ROW = {
    "단지명": "[TEST] Harness 검증용 행 - 자동 삭제",
    "단지ID": "TEST-0000",
    "스크랩 날짜": str(date.today()),
    "매매": 0,
    "전세": 0,
    "월세": 0,
}


def get_client() -> Client:
    return Client(auth=NOTION_API_KEY)


def build_page_properties(row: dict) -> dict:
    """notion_client.py가 사용할 property 빌더 (여기서 먼저 스펙을 확정한다)."""
    return {
        "단지명": {
            "title": [{"text": {"content": row["단지명"]}}]
        },
        "스크랩 날짜": {
            "date": {"start": row["스크랩 날짜"]}
        },
        "단지ID": {
            "rich_text": [{"text": {"content": row["단지ID"]}}]
        },
        "매매": {"number": row["매매"]},
        "전세": {"number": row["전세"]},
        "월세": {"number": row["월세"]},
    }


class TestNotionApiConnection:

    def test_env_variables_are_loaded(self):
        """NOTION_API_KEY와 NOTION_DATABASE_ID가 .env에서 정상 로드되어야 한다."""
        assert NOTION_API_KEY, "NOTION_API_KEY가 비어 있습니다. .env를 확인하세요."
        assert NOTION_DATABASE_ID, "NOTION_DATABASE_ID가 비어 있습니다. .env를 확인하세요."
        print(f"\n  [OK] API Key: {NOTION_API_KEY[:10]}... (길이: {len(NOTION_API_KEY)})")
        print(f"  [OK] DB ID  : {NOTION_DATABASE_ID[:8]}...")

    def test_api_key_is_valid(self):
        """API Key로 Notion에 인증이 성공해야 한다."""
        client = get_client()
        try:
            result = client.users.me()
            print(f"\n  [OK] 인증 성공. Bot 이름: {result.get('name', 'N/A')}")
        except APIResponseError as e:
            pytest.fail(f"Notion API 인증 실패: {e.code} - {e.message}")

    def test_database_is_accessible(self):
        """DB ID로 데이터베이스에 접근할 수 있어야 한다."""
        client = get_client()
        try:
            db = client.databases.retrieve(database_id=NOTION_DATABASE_ID)
            title = db.get("title", [{}])[0].get("plain_text", "제목 없음")
            print(f"\n  [OK] DB 접근 성공. DB 제목: '{title}'")
        except APIResponseError as e:
            pytest.fail(
                f"DB 접근 실패: {e.code}\n"
                f"  - Integration이 DB에 연결되어 있는지 확인하세요.\n"
                f"  - DB 우측 상단 ... > Connections > Integration 선택 필요"
            )

    def test_database_schema_matches_spec(self):
        """
        DB 컬럼 구조가 EXPECTED_PROPERTIES 스펙과 일치해야 한다.
        컬럼 이름이나 타입이 다르면 notion_client.py 구현 전에 수정해야 한다.
        """
        client = get_client()
        db = client.databases.retrieve(database_id=NOTION_DATABASE_ID)
        actual_props = db.get("properties", {})

        print("\n  [DB 컬럼 검증]")
        mismatches = []
        for col_name, expected_type in EXPECTED_PROPERTIES.items():
            if col_name not in actual_props:
                mismatches.append(f"  - '{col_name}' 컬럼이 DB에 없습니다.")
                print(f"  [MISS] '{col_name}' - 없음")
                continue

            actual_type = actual_props[col_name]["type"]
            if actual_type != expected_type:
                mismatches.append(
                    f"  - '{col_name}' 타입 불일치: 기대={expected_type}, 실제={actual_type}"
                )
                print(f"  [FAIL] '{col_name}': 기대={expected_type}, 실제={actual_type}")
            else:
                print(f"  [OK]   '{col_name}': {actual_type}")

        assert not mismatches, "DB 스펙 불일치:\n" + "\n".join(mismatches)


class TestNotionApiWrite:

    def test_can_insert_a_row(self):
        """테스트 행을 DB에 삽입할 수 있어야 한다."""
        client = get_client()
        try:
            response = client.pages.create(
                parent={"database_id": NOTION_DATABASE_ID},
                properties=build_page_properties(TEST_ROW),
            )
            page_id = response["id"]
            print(f"\n  [OK] 행 삽입 성공. page_id: {page_id}")

            # 생성 즉시 삭제 (테스트 데이터 정리)
            client.pages.update(page_id=page_id, archived=True)
            print(f"  [OK] 테스트 행 자동 삭제 완료.")

        except APIResponseError as e:
            pytest.fail(f"행 삽입 실패: {e.code} - {e.message}")

    def test_inserted_row_has_correct_values(self):
        """삽입된 행의 값이 입력한 데이터와 일치해야 한다."""
        client = get_client()

        response = client.pages.create(
            parent={"database_id": NOTION_DATABASE_ID},
            properties=build_page_properties(TEST_ROW),
        )
        page_id = response["id"]
        props = response["properties"]

        try:
            # 단지명 검증
            actual_name = props["단지명"]["title"][0]["plain_text"]
            assert actual_name == TEST_ROW["단지명"], f"단지명 불일치: {actual_name}"

            # 단지ID 검증
            actual_id = props["단지ID"]["rich_text"][0]["plain_text"]
            assert actual_id == TEST_ROW["단지ID"], f"단지ID 불일치: {actual_id}"

            # 전세 건수 검증
            actual_jeonse = props["전세"]["number"]
            assert actual_jeonse == TEST_ROW["전세"], f"전세 불일치: {actual_jeonse}"

            print(f"\n  [OK] 삽입 값 검증 완료.")
            print(f"       단지명: {actual_name}")
            print(f"       단지ID: {actual_id}")
            print(f"       전세  : {actual_jeonse}건")

        finally:
            # 성공/실패 무관하게 반드시 삭제
            client.pages.update(page_id=page_id, archived=True)
            print(f"  [OK] 테스트 행 자동 삭제 완료.")

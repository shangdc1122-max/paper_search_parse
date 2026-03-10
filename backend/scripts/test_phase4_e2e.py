"""
Phase 4 端到端测试脚本
运行完整流程验证

运行方式：
    cd backend
    python scripts/test_phase4_e2e.py
"""
from __future__ import annotations

import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import case, func


def _bootstrap() -> None:
    project_root = Path(__file__).resolve().parents[1]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    env_path = project_root / ".env"
    if env_path.exists():
        load_dotenv(env_path)


_bootstrap()

from src.config.loader import CONFIG
from src.crawler.base import SourceItem
from src.database.connection import SessionLocal, engine
from src.database.models import Base
from src.services.deduplicator import PaperDeduplicator
from src.services.email_service import get_email_service
from src.services.ingest_service import IngestService
from src.storage.schemas import APIKey, Paper
from src.web.app import create_app
from src.web.auth import generate_api_key, hash_api_key


def reset_database() -> None:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def run_multi_source_ingestion():
    service = IngestService()
    return service.run_multi_source_ingestion(
        keywords=["steganography", "covert channel"],
        sources=["arxiv", "semantic_scholar"],
        arxiv_max_results=10,
        s2_max_results=15,
    )


def assert_no_duplicates_in_db() -> None:
    session = SessionLocal()
    try:
        duplicates = (
            session.query(Paper.primary_id, func.count(Paper.id))
            .group_by(Paper.primary_id)
            .having(func.count(Paper.id) > 1)
            .all()
        )
        assert not duplicates, f"发现重复 primary_id: {duplicates[:5]}"
    finally:
        session.close()


def assert_all_papers_have_primary_id() -> None:
    session = SessionLocal()
    try:
        missing = (
            session.query(Paper)
            .filter((Paper.primary_id.is_(None)) | (Paper.primary_id == ""))
            .count()
        )
        assert missing == 0, f"发现 {missing} 篇论文缺少 primary_id"
    finally:
        session.close()


def assert_doi_arxiv_consistency() -> None:
    session = SessionLocal()
    try:
        doi_mismatch = (
            session.query(Paper)
            .filter(Paper.doi.isnot(None))
            .filter(Paper.doi != "")
            .filter(Paper.primary_id != Paper.doi)
            .count()
        )
        assert doi_mismatch == 0, f"发现 {doi_mismatch} 篇 DOI 与 primary_id 不一致"

        arxiv_mismatch = (
            session.query(Paper)
            .filter(Paper.arxiv_id.isnot(None))
            .filter(Paper.arxiv_id != "")
            .filter(Paper.doi.is_(None))
            .filter(Paper.primary_id != Paper.arxiv_id)
            .count()
        )
        assert arxiv_mismatch == 0, f"发现 {arxiv_mismatch} 篇 ArXiv ID 与 primary_id 不一致"
    finally:
        session.close()


def generate_email_preview(subscription_name: str, days: int = 7) -> str:
    email_service = get_email_service(config=CONFIG)
    cutoff = datetime.utcnow() - timedelta(days=days)

    session = SessionLocal()
    try:
        papers = (
            session.query(Paper)
            .filter(Paper.ingested_at >= cutoff)
            .order_by(
                case(
                    (Paper.source == "arxiv", 1),
                    (Paper.source == "semantic_scholar", 2),
                    else_=3,
                ),
                Paper.published_date.desc(),
            )
            .all()
        )
    finally:
        session.close()

    if papers:
        return email_service._render_email_html(subscription_name, papers)
    return email_service._render_no_papers_email(subscription_name)


def verify_email_content(html: str) -> None:
    assert "<html" in html.lower(), "邮件 HTML 结构不完整"
    assert "subscription" in html.lower() or "订阅" in html, "未包含订阅信息"
    assert "href" in html.lower(), "未包含论文链接"


def _create_api_key() -> str:
    session = SessionLocal()
    try:
        raw_key = generate_api_key()
        record = APIKey(
            key=hash_api_key(raw_key),
            name="e2e-script",
            permissions=["write"],
            is_active=True,
        )
        session.add(record)
        session.commit()
        return raw_key
    finally:
        session.close()


def test_api_endpoints() -> None:
    app = create_app(CONFIG)
    client = TestClient(app)

    api_key = _create_api_key()
    headers = {"X-API-Key": api_key}

    health = client.get("/health")
    assert health.status_code == 200

    payload = {
        "name": "Test Subscription",
        "enabled": True,
        "sources": {
            "arxiv": {
                "keywords": ["steganography", "covert channel"],
                "max_results": 10,
            }
        },
        "schedule": {
            "frequency": "daily",
            "time": "10:00",
            "priority": "medium",
        },
    }

    created = client.post("/subscriptions", json=payload, headers=headers)
    assert created.status_code == 201, created.text
    subscription_id = created.json()["id"]

    preview = client.get(f"/api/v1/email/preview/{subscription_id}")
    assert preview.status_code == 200, preview.text

    stats = client.get(f"/api/v1/email/stats/{subscription_id}")
    assert stats.status_code == 200, stats.text


def benchmark_performance() -> None:
    session = SessionLocal()
    try:
        papers = session.query(Paper).limit(100).all()
    finally:
        session.close()

    if not papers:
        return

    start = time.time()
    deduplicator = PaperDeduplicator()
    session = SessionLocal()
    try:
        for paper in papers[:20]:
            item = SourceItem(
                source_type=paper.source or "unknown",
                source_id=paper.source_id or paper.primary_id,
                title=paper.title,
                description=paper.abstract or "",
                url=paper.paper_url or paper.pdf_url or "",
                published_date=paper.published_date,
                authors=paper.authors or [],
                extra_metadata={
                    "doi": paper.doi,
                    "arxiv_id": paper.arxiv_id,
                    "year": paper.year,
                },
            )
            deduplicator._is_duplicate(item, session)
    finally:
        session.close()
    dedup_seconds = time.time() - start
    assert dedup_seconds < 5.0, f"去重耗时过长: {dedup_seconds:.2f}s"

    start = time.time()
    email_service = get_email_service(config=CONFIG)
    email_service._render_email_html("Benchmark", papers[:50])
    render_seconds = time.time() - start
    assert render_seconds < 2.0, f"邮件生成耗时过长: {render_seconds:.2f}s"


def main() -> None:
    print("=" * 60)
    print("Phase 4 端到端测试")
    print("=" * 60)

    print("\n[Step 1] 初始化数据库...")
    reset_database()
    print("✅ 数据库清空")

    print("\n[Step 2] 执行多源爬取...")
    result = run_multi_source_ingestion()
    print("✅ 爬取完成")
    print(f"  - 总新增：{result['total_new']} 篇")
    print(f"  - ArXiv：{result['by_source']['arxiv']['new']} 篇")
    print(f"  - S2：{result['by_source']['semantic_scholar']['new']} 篇")
    print(f"  - 去重：{result['total_duplicates']} 篇")

    print("\n[Step 3] 数据一致性检查...")
    assert_no_duplicates_in_db()
    assert_all_papers_have_primary_id()
    assert_doi_arxiv_consistency()
    print("✅ 数据完整性验证通过")

    print("\n[Step 4] 邮件生成与验证...")
    html = generate_email_preview("test-sub", days=7)
    verify_email_content(html)
    print("✅ 邮件内容验证通过")

    print("\n[Step 5] API 端点测试...")
    test_api_endpoints()
    print("✅ API 端点验证通过")

    print("\n[Step 6] 性能基准测试...")
    benchmark_performance()
    print("✅ 性能测试完成")

    print("\n" + "=" * 60)
    print("✅ Phase 4 端到端测试全部通过！")
    print("=" * 60)


if __name__ == "__main__":
    main()

"""Verify Semantic Scholar API key availability.

Usage:
    cd backend
    python scripts/verify_semantic_api.py
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    from src.crawler.semantic_scholar_crawler import SemanticScholarCrawler

    env_path = Path(__file__).resolve().parents[1] / ".env"
    if env_path.exists():
        load_dotenv(env_path)

    api_key = os.getenv("SEMANTIC_SCHOLAR_API_KEY") or os.getenv("S2_API_KEY")
    if not api_key:
        print("❌ 未找到 SEMANTIC_SCHOLAR_API_KEY 或 S2_API_KEY 环境变量")
        if env_path.exists():
            print(f"已检测到 .env 文件，但未读到变量：{env_path}")
        else:
            print("未检测到 .env 文件，请确认已在环境变量或 .env 中配置 API Key")
        return 1

    keywords = ["steganography", "covert channel"]
    crawler = SemanticScholarCrawler(
        api_key=api_key,
        max_results=5,
        timeout_seconds=20,
        max_retries=2,
    )

    print("=" * 60)
    print("Semantic Scholar API 可用性验证")
    print("=" * 60)
    print(f"关键词: {keywords}")

    start = time.time()
    try:
        items = crawler.crawl(keywords)
    except Exception as exc:
        print(f"❌ 调用失败: {exc}")
        return 2

    elapsed = time.time() - start

    if not items:
        print("❌ 未获取到结果，API 可能不可用或没有权限")
        print(f"耗时: {elapsed:.2f}s")
        return 3

    first = items[0]
    print("✅ API 可用")
    print(f"获取条数: {len(items)}")
    print(f"耗时: {elapsed:.2f}s")
    print("示例结果:")
    print(f"  - title: {first.title}")
    print(f"  - source_id: {first.source_id}")
    print(f"  - published_date: {first.published_date}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

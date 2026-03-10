"""Full E2E verification: crawl -> ModelScope analysis -> email delivery.

Usage:
    cd backend
    python scripts/test_modelscope_full_e2e.py
"""

from __future__ import annotations

import html
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from dotenv import load_dotenv
from loguru import logger


BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _mask_secret(value: Optional[str]) -> str:
    if not value:
        return "None"
    if len(value) <= 8:
        return "****"
    return f"{value[:3]}****{value[-4:]}"


def _write_markdown_report(report_path: Path, result: Dict[str, Any]) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "# ModelScope 端到端验证报告",
        "",
        f"- 执行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 总耗时: {result.get('total_seconds', 0):.2f} 秒",
        "",
        "## 1. 环境检查",
        f"- MODELSCOPE_ACCESS_TOKEN: {result.get('token_masked', 'None')}",
        f"- DEFAULT_TARGET_EMAIL: {result.get('target_email', 'N/A')}",
        "",
        "## 2. 爬取与入库",
        f"- 状态: {'✅ 成功' if result.get('crawl_ok') else '❌ 失败'}",
        f"- 统计: {result.get('crawl_stats', {})}",
        "",
        "## 3. 大模型分析（ModelScope）",
        f"- 状态: {'✅ 成功' if result.get('analysis_ok') else '❌ 失败'}",
        f"- 论文: {result.get('paper_title', 'N/A')}",
        f"- PDF: {result.get('paper_pdf_url', 'N/A')}",
        f"- 任务成功数: {result.get('analysis_task_success', 0)}/8",
        f"- 分析耗时: {result.get('analysis_seconds', 0):.2f} 秒",
        "",
        "## 4. 报告生成",
        f"- 状态: {'✅ 成功' if result.get('report_ok') else '❌ 失败'}",
        f"- 报告文件: {result.get('analysis_report_path', 'N/A')}",
        "",
        "## 5. 邮件推送",
        f"- 状态: {'✅ 成功' if result.get('email_ok') else '❌ 失败'}",
        f"- 收件人: {result.get('target_email', 'N/A')}",
        "",
        "## 6. 总结",
        f"- E2E 结果: {'✅ 全链路通过' if result.get('all_ok') else '❌ 存在失败步骤'}",
        "",
    ]

    if result.get("errors"):
        lines.extend(["## 7. 错误详情", ""])
        for err in result["errors"]:
            lines.append(f"- {err}")

    report_path.write_text("\n".join(lines), encoding="utf-8")


def _fetch_latest_paper_with_pdf() -> Optional[Any]:
    from src.database.connection import get_session
    from src.storage.schemas import Paper

    with get_session() as session:
        paper = (
            session.query(Paper)
            .filter(Paper.pdf_url.isnot(None))
            .order_by(Paper.ingested_at.desc())
            .first()
        )
        if paper:
            session.expunge(paper)
        return paper


def main() -> int:
    started = time.time()
    env_path = BACKEND_DIR / ".env"
    load_dotenv(env_path)

    result: Dict[str, Any] = {
        "crawl_ok": False,
        "analysis_ok": False,
        "report_ok": False,
        "email_ok": False,
        "errors": [],
        "token_masked": _mask_secret(
            os.getenv("MODELSCOPE_ACCESS_TOKEN") or os.getenv("MODELSCOPE_API_KEY")
        ),
        "target_email": os.getenv("DEFAULT_TARGET_EMAIL", ""),
    }

    logger.remove()
    logger.add(sys.stderr, level="INFO")

    try:
        from src.config.loader import load_config
        from src.paper_analysis.deep_reader import DeepReaderEngine
        from src.paper_analysis.report_generator import TechnicalReportGenerator
        from src.services.email_service import EmailService
        from src.services.ingest_service import IngestService

        # Step 1: Crawl / ingest
        logger.info("[1/4] Running ingest pipeline...")
        cfg = load_config()
        keywords = list(getattr(cfg.arxiv, "keywords", []) or [])
        if not keywords:
            keywords = ["cs.CL"]
        ingest_stats = IngestService(cfg).ingest_arxiv(
            keywords=keywords[:2],
            max_results=10,
        )
        result["crawl_ok"] = True
        result["crawl_stats"] = ingest_stats

        # Step 2: Deep analysis on latest paper with PDF
        logger.info("[2/4] Running ModelScope deep analysis...")
        paper = _fetch_latest_paper_with_pdf()
        if not paper:
            raise RuntimeError("No paper with pdf_url found in database after ingestion")

        result["paper_title"] = paper.title
        result["paper_pdf_url"] = paper.pdf_url

        deep_reader = DeepReaderEngine(
            model=os.getenv("MODELSCOPE_MODEL", "Qwen/Qwen3.5-35B-A3B"),
            modelscope_api_base=os.getenv("MODELSCOPE_API_BASE", "https://api-inference.modelscope.cn/v1"),
            modelscope_timeout=120,
        )

        analysis_started = time.time()
        analysis = deep_reader.analyze_paper(
            pdf_source=paper.pdf_url,
            paper_metadata={"title": paper.title, "paper_id": str(paper.id)},
        )
        result["analysis_seconds"] = time.time() - analysis_started

        analyses = analysis.get("analyses", {}) if isinstance(analysis, dict) else {}
        success_tasks = len([k for k, v in analyses.items() if v and not v.get("error")])
        result["analysis_task_success"] = success_tasks
        result["analysis_ok"] = bool(analysis.get("success", False))

        # Step 3: Generate markdown report
        logger.info("[3/4] Generating technical report markdown...")
        report_gen = TechnicalReportGenerator()
        md_report = report_gen.generate_report(analysis)

        analysis_report_path = BACKEND_DIR / "logs" / f"analysis_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        analysis_report_path.parent.mkdir(parents=True, exist_ok=True)
        analysis_report_path.write_text(md_report, encoding="utf-8")

        result["report_ok"] = bool(md_report)
        result["analysis_report_path"] = str(analysis_report_path)

        # Step 4: Send email
        logger.info("[4/4] Sending verification email...")
        sender = os.getenv("EMAIL_SENDER_EMAIL")
        password = os.getenv("EMAIL_SENDER_PASSWORD")
        target = os.getenv("DEFAULT_TARGET_EMAIL")

        if not sender or not password or not target:
            raise RuntimeError("Missing email env vars: EMAIL_SENDER_EMAIL/EMAIL_SENDER_PASSWORD/DEFAULT_TARGET_EMAIL")

        email_service = EmailService(
            smtp_host="smtp.gmail.com",
            smtp_port=465,
            sender_email=sender,
            sender_password=password,
        )

        subject = f"[E2E验证] Crawl→ModelScope→Email {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        preview = html.escape(md_report[:2000])
        html_content = (
            "<h2>ModelScope E2E 验证结果</h2>"
            f"<p><b>Crawl:</b> {'PASS' if result['crawl_ok'] else 'FAIL'}</p>"
            f"<p><b>Analysis:</b> {'PASS' if result['analysis_ok'] else 'FAIL'} "
            f"({success_tasks}/8 tasks)</p>"
            f"<p><b>Report:</b> {'PASS' if result['report_ok'] else 'FAIL'}</p>"
            f"<p><b>Paper:</b> {html.escape(result.get('paper_title', 'N/A'))}</p>"
            "<hr/><pre style='white-space: pre-wrap;'>"
            f"{preview}</pre>"
        )

        result["email_ok"] = email_service._send_email(target, subject, html_content)
        if not result["email_ok"]:
            result["errors"].append("Email send failed")

    except Exception as exc:
        logger.exception("E2E execution failed: {}", exc)
        result["errors"].append(str(exc))

    result["all_ok"] = all([result["crawl_ok"], result["analysis_ok"], result["report_ok"], result["email_ok"]])
    result["total_seconds"] = time.time() - started

    validation_doc = BACKEND_DIR / "docs" / "MODELSCOPE_E2E_VALIDATION_RESULT.md"
    _write_markdown_report(validation_doc, result)
    logger.info("Validation markdown written to {}", validation_doc)

    if result["all_ok"]:
        logger.success("E2E PASSED")
        return 0

    logger.error("E2E FAILED")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

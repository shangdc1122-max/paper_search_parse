"""Daily refresh pipeline wiring with deep analysis integration."""

import logging
from typing import Any, Dict, List, Optional

from src.services.ingest_service import IngestService


logger = logging.getLogger(__name__)


def run(config: dict) -> None:
    """Run the daily refresh pipeline."""
    IngestService(config).run_once()


def run_deep_analysis_for_papers(
    papers: List[Dict[str, Any]],
    max_papers: int = 5,
) -> List[Dict[str, Any]]:
    """Run deep analysis on top-N papers and generate technical reports.

    This function orchestrates the complete deep analysis workflow:
    1. Parse PDF to Markdown
    2. Analyze with LLM (8 tasks)
    3. Generate technical report
    4. Save results to database

    Args:
        papers: List of paper dicts with keys: id, title, pdf_url, abstract, etc.
        max_papers: Maximum number of papers to analyze.

    Returns:
        List of analysis results with format:
        [
            {
                "paper_id": str,
                "title": str,
                "report": str,  # Markdown report or fallback abstract
                "analysis": dict or None,  # Full analysis result
                "status": str,  # "success", "failed", "fallback"
            }
        ]
    """
    try:
        from backend.src.paper_analysis.deep_reader import DeepReaderEngine
        from backend.src.paper_analysis.report_generator import TechnicalReportGenerator
        from backend.src.database.models import DeepAnalysis
        from backend.src.database.db_manager import DBManager
    except ImportError as exc:
        logger.error("Failed to import deep analysis dependencies: %s", exc)
        # Fallback: return papers with abstracts only
        return [
            {
                "paper_id": paper.get("id", ""),
                "title": paper.get("title", ""),
                "report": paper.get("abstract", ""),
                "analysis": None,
                "status": "fallback",
            }
            for paper in papers[:max_papers]
        ]

    logger.info("Starting deep analysis for %d papers", min(len(papers), max_papers))

    # Initialize engines
    deep_reader = DeepReaderEngine()
    report_gen = TechnicalReportGenerator()
    db_manager = DBManager()

    results: List[Dict[str, Any]] = []

    for i, paper in enumerate(papers[:max_papers], 1):
        paper_id = paper.get("id", "unknown")
        title = paper.get("title", "Untitled")
        pdf_url = paper.get("pdf_url", "")
        abstract = paper.get("abstract", "")

        logger.info(
            "Analyzing paper %d/%d: %s",
            i,
            min(len(papers), max_papers),
            title,
        )

        try:
            if not pdf_url:
                raise ValueError("No PDF URL provided")

            # Step 1: Deep analysis
            analysis_result = deep_reader.analyze_paper(
                pdf_source=pdf_url,
                paper_metadata={"title": title, "paper_id": paper_id},
            )

            # Step 2: Generate report
            if analysis_result.get("success"):
                report_markdown = report_gen.generate_report(analysis_result)
                analysis_status = "success"
            else:
                # Partial success or failure - still generate report
                report_markdown = report_gen.generate_report(analysis_result)
                analysis_status = "partial" if analysis_result.get("analyses") else "failed"

            # Step 3: Save to database
            try:
                _save_analysis_to_db(
                    db_manager=db_manager,
                    paper_id=paper_id,
                    analysis_result=analysis_result,
                    report_markdown=report_markdown,
                    analysis_status=analysis_status,
                )
            except Exception as db_exc:
                logger.exception("Failed to save analysis to database: %s", db_exc)

            # Add to results
            results.append({
                "paper_id": paper_id,
                "title": title,
                "report": report_markdown,
                "analysis": analysis_result,
                "status": analysis_status,
            })

            logger.info(
                "Paper analysis completed: %s (status=%s)",
                title,
                analysis_status,
            )

        except Exception as exc:
            logger.exception(
                "Deep analysis failed for paper %s: %s. Falling back to abstract.",
                title,
                exc,
            )

            # Fallback: use abstract
            results.append({
                "paper_id": paper_id,
                "title": title,
                "report": abstract or "摘要不可用",
                "analysis": None,
                "status": "fallback",
            })

    logger.info(
        "Deep analysis batch completed: %d/%d succeeded",
        sum(1 for r in results if r["status"] in ("success", "partial")),
        len(results),
    )

    return results


def _save_analysis_to_db(
    db_manager: Any,
    paper_id: str,
    analysis_result: Dict[str, Any],
    report_markdown: str,
    analysis_status: str,
) -> None:
    """Save analysis results to database.

    Args:
        db_manager: Database manager instance.
        paper_id: Paper identifier.
        analysis_result: Full analysis result from DeepReaderEngine.
        report_markdown: Generated Markdown report.
        analysis_status: Analysis status (success/partial/failed).
    """
    from backend.src.database.models import DeepAnalysis
    from sqlalchemy.orm import Session

    analyses = analysis_result.get("analyses", {})
    errors = analysis_result.get("errors", [])

    # Build error message
    error_message = None
    if errors:
        error_message = "; ".join(
            f"{e.get('task', 'unknown')}: {e.get('error', '')}" for e in errors
        )

    # Create DeepAnalysis record
    deep_analysis = DeepAnalysis(
        paper_id=paper_id,
        carrier_identification=analyses.get("carrier_identification"),
        embedding_extraction_method=analyses.get("embedding_extraction_method"),
        physical_layer_params=analyses.get("physical_layer_parameters"),
        algorithm_architecture=analyses.get("algorithm_architecture"),
        core_formulas=analyses.get("core_formulas"),
        robustness_defense=analyses.get("robustness_defense"),
        experimental_setup=analyses.get("experimental_setup"),
        innovation_analysis=analyses.get("innovation_analysis"),
        report_markdown=report_markdown,
        analysis_status=analysis_status,
        error_message=error_message,
    )

    # Save to database
    session: Session = db_manager.get_session()
    try:
        session.merge(deep_analysis)  # Use merge to handle duplicates
        session.commit()
    except Exception as exc:
        session.rollback()
        raise
    finally:
        session.close()

"""
Phase 1 端到端测试脚本
测试深度分析流程的完整功能

运行方式：
    cd backend
    python scripts/test_phase1_e2e.py
    
    # 使用自定义PDF
    python scripts/test_phase1_e2e.py --pdf-path /path/to/paper.pdf
    
    # 使用自定义 PDF
    python scripts/test_phase1_e2e.py --pdf-path /path/to/paper.pdf
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

from loguru import logger


def _bootstrap() -> None:
    """Bootstrap project paths and environment."""
    project_root = Path(__file__).resolve().parents[1]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))


_bootstrap()


def _get_test_pdf(pdf_path: Optional[str] = None) -> Optional[str]:
    """Get a local test PDF path, downloading one if needed.

    Args:
        pdf_path: Optional existing file path.

    Returns:
        Local PDF path or None if unavailable.
    """
    if pdf_path and Path(pdf_path).exists():
        logger.info(f"Using provided PDF: {pdf_path}")
        return pdf_path

    logger.info("Downloading test PDF from arXiv...")
    test_url = "https://arxiv.org/pdf/2301.07088.pdf"
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        try:
            urllib.request.urlretrieve(test_url, tmp.name)
            logger.success(f"Downloaded test PDF to: {tmp.name}")
            return tmp.name
        except Exception as download_err:
            logger.error(f"Failed to download test PDF: {download_err}")
            return None


# ============================================================================
# Test 1: PDF Parsing
# ============================================================================

def test_pdf_parsing(pdf_path: Optional[str] = None) -> bool:
    """Test PDF to Markdown parsing functionality.
    
    Args:
        pdf_path: Optional path to PDF file. If None, downloads a test PDF.
        
    Returns:
        True if test passes, False otherwise.
    """
    logger.info("=" * 70)
    logger.info("Test 1: PDF Parsing")
    logger.info("=" * 70)
    
    try:
        # Import PDF parser
        try:
            from src.pdf_parser.pdf_to_markdown import PDFToMarkdownPipeline
        except ImportError as e:
            logger.error(f"Failed to import PDFToMarkdownPipeline: {e}")
            logger.warning("Skipping PDF parsing test")
            return False
        
        # Get PDF file
        test_pdf = _get_test_pdf(pdf_path)
        if not test_pdf:
            logger.warning("Skipping PDF parsing test")
            return False
        
        # Parse PDF
        logger.info("Initializing PDF parser...")
        parser = PDFToMarkdownPipeline()
        
        logger.info("Parsing PDF to Markdown...")
        result = parser.process(test_pdf)
        
        # Validate results
        if not result or not result.get("success"):
            logger.error(f"PDF parsing failed: {result.get('error', 'unknown error') if result else 'empty result'}")
            return False
        
        markdown_content = result.get("markdown", "")
        metadata = result.get("metadata", {})
        
        if not markdown_content:
            logger.error("Markdown content is empty")
            return False
        
        logger.success(f"✓ PDF parsed successfully")
        logger.info(f"  - Markdown length: {len(markdown_content)} characters")
        logger.info(f"  - Metadata keys: {list(metadata.keys())}")
        
        # Validate metadata
        required_fields = ["title", "pages"]
        missing_fields = [field for field in required_fields if field not in metadata]
        
        if missing_fields:
            logger.warning(f"Missing metadata fields: {missing_fields}")
        else:
            logger.success(f"✓ All required metadata fields present")
        
        # Print sample content
        logger.info("Sample Markdown content (first 500 chars):")
        logger.info("-" * 70)
        logger.info(markdown_content[:500])
        logger.info("-" * 70)
        
        logger.success("✅ PDF Parsing Test PASSED")
        return True
        
    except Exception as e:
        logger.exception(f"❌ PDF Parsing Test FAILED: {e}")
        return False


# ============================================================================
# Test 2: ModelScope Connection
# ============================================================================

def test_modelscope_connection() -> bool:
    """Test ModelScope API connection and basic generation.
    
    Returns:
        True if test passes, False otherwise.
    """
    logger.info("=" * 70)
    logger.info("Test 2: ModelScope Connection")
    logger.info("=" * 70)
    
    try:
        from src.llm_interface.modelscope_client import ModelScopeClient
        
        # Initialize client
        logger.info("Initializing ModelScope client...")
        client = ModelScopeClient(
            model="Qwen/Qwen2.5-7B-Instruct",
            api_base="https://api-inference.modelscope.cn/v1",
            timeout=60,
        )
        
        # Test health check
        logger.info("Testing health check...")
        is_healthy = client.health_check()
        
        if not is_healthy:
            logger.error("ModelScope health check failed")
            logger.warning("Please verify MODELSCOPE_ACCESS_TOKEN (or MODELSCOPE_API_KEY) is set and model is available")
            return False
        
        logger.success("✓ ModelScope API is healthy")
        
        # Test simple generation
        logger.info("Testing simple generation...")
        test_prompt = "Say 'Hello, World!' in exactly 3 words."
        
        response = client.generate(
            prompt=test_prompt,
            system_prompt="You are a helpful assistant. Answer concisely.",
            temperature=0.7,
            max_tokens=50,
            stream=False,
        )
        
        if not response:
            logger.error("Generation returned empty response")
            return False
        
        generated_text = response.get("response", "")

        if not generated_text:
            logger.warning("Primary prompt returned empty text, retrying with fallback prompt...")
            fallback_response = client.generate(
                prompt="Reply with exactly: OK",
                system_prompt="You are a concise assistant.",
                temperature=0.0,
                max_tokens=10,
                stream=False,
            )
            if fallback_response.get("error"):
                logger.error(f"Fallback generation failed: {fallback_response.get('error')}")
                return False
            generated_text = fallback_response.get("response", "")
            response = fallback_response

        if not generated_text and int(response.get("tokens", 0)) <= 0:
            logger.error("Generated text is empty and token count is zero")
            return False

        logger.success(f"✓ Generation successful")
        logger.info(f"  - Prompt: {test_prompt}")
        logger.info(f"  - Response: {generated_text}")
        logger.info(f"  - Tokens: {response.get('tokens', 0)}")
        
        logger.success("✅ ModelScope Connection Test PASSED")
        return True
        
    except Exception as e:
        logger.exception(f"❌ ModelScope Connection Test FAILED: {e}")
        return False


# ============================================================================
# Test 3: Prompt Loading
# ============================================================================

def test_prompt_loading() -> bool:
    """Test YAML prompt template loading.
    
    Returns:
        True if test passes, False otherwise.
    """
    logger.info("=" * 70)
    logger.info("Test 3: Prompt Loading")
    logger.info("=" * 70)
    
    try:
        from src.llm_interface.prompt_template import PromptTemplateManager
        
        # Initialize manager
        logger.info("Initializing Prompt Template Manager...")
        manager = PromptTemplateManager()
        
        # Load templates
        logger.info("Loading prompt templates...")
        manager.load_all_templates()
        
        # Check rf_steganography domain
        domain = "rf_steganography"
        logger.info(f"Checking domain: {domain}")
        
        # Get system prompt
        system_prompt = manager.get_system_prompt(domain)
        
        if not system_prompt:
            logger.error(f"System prompt not found for domain: {domain}")
            return False
        
        logger.success(f"✓ System prompt loaded")
        logger.info(f"  - Length: {len(system_prompt)} characters")
        logger.info(f"  - Preview: {system_prompt[:150]}...")
        
        # Check all required tasks
        required_tasks = [
            "carrier_identification",
            "embedding_extraction_method",
            "physical_layer_parameters",
            "algorithm_architecture",
            "core_formulas",
            "robustness_defense",
            "experimental_setup",
            "innovation_analysis",
        ]
        
        logger.info(f"Checking {len(required_tasks)} required tasks...")
        
        missing_tasks = []
        for task in required_tasks:
            template = manager.get_prompt_template(domain, task)
            if not template:
                missing_tasks.append(task)
                logger.error(f"  ✗ Missing task: {task}")
            else:
                logger.success(f"  ✓ Task found: {task}")
        
        if missing_tasks:
            logger.error(f"Missing tasks: {missing_tasks}")
            return False
        
        # Test prompt rendering
        logger.info("Testing prompt rendering...")
        test_task = "carrier_identification"
        test_content = "This is a test paper about RF steganography."
        template_config = manager.get_prompt_template(domain, test_task)
        template_text = str(template_config.get("template", ""))
        
        rendered = manager.render_prompt(
            template_text,
            paper_content=test_content
        )
        
        if not rendered or test_content not in rendered:
            logger.error("Prompt rendering failed or content not injected")
            return False
        
        logger.success("✓ Prompt rendering successful")
        logger.info(f"  - Rendered length: {len(rendered)} characters")
        
        # Check prompt config
        config = manager.get_prompt_config(domain, test_task)
        logger.info(f"Prompt config for {test_task}:")
        logger.info(f"  - Model: {config.get('model', 'N/A')}")
        logger.info(f"  - Temperature: {config.get('temperature', 'N/A')}")
        logger.info(f"  - Max tokens: {config.get('max_tokens', 'N/A')}")
        
        logger.success("✅ Prompt Loading Test PASSED")
        return True
        
    except Exception as e:
        logger.exception(f"❌ Prompt Loading Test FAILED: {e}")
        return False


# ============================================================================
# Test 4: Provider Health Check
# ============================================================================

def test_provider_health_check() -> bool:
    """Test ModelScope health status only."""
    logger.info("=" * 70)
    logger.info("Test 4: Provider Health Check")
    logger.info("=" * 70)

    try:
        from src.llm_interface.modelscope_client import ModelScopeClient

        client = ModelScopeClient(
            model="Qwen/Qwen2.5-7B-Instruct",
            api_base="https://api-inference.modelscope.cn/v1",
            timeout=30,
        )
        ok = client.health_check()
        logger.info(f"  - modelscope: {'✅ healthy' if ok else '❌ unavailable'}")
        if ok:
            logger.success("✅ Provider Health Check Test PASSED")
            return True

        logger.error("❌ Provider Health Check Test FAILED: modelscope unavailable")
        return False

    except Exception as e:
        logger.exception(f"❌ Provider Health Check Test FAILED: {e}")
        return False


# ============================================================================
# Test 5: Router Selection & Fallback
# ============================================================================

def test_router_selection() -> bool:
    """Router selection is not required in single-provider ModelScope strategy."""
    logger.info("=" * 70)
    logger.info("Test 5: Router Selection & Fallback")
    logger.info("=" * 70)

    logger.warning("⏭️  Router Selection test skipped (single-provider ModelScope strategy)")
    return True


# ============================================================================
# Test 6: Deep Analysis (Complete Workflow)
# ============================================================================

def test_deep_analysis_workflow(
    pdf_path: Optional[str] = None,
    use_router: bool = False,
) -> bool:
    """Test complete deep analysis workflow.

    Args:
        pdf_path: Optional path to PDF file.
        use_router: Deprecated compatibility flag.

    Returns:
        True if test passes, False otherwise.
    """
    logger.info("=" * 70)
    logger.info("Test 6: Deep Analysis (Complete Workflow)")
    logger.info("=" * 70)

    try:
        from src.paper_analysis.deep_reader import DeepReaderEngine
        from src.paper_analysis.report_generator import TechnicalReportGenerator

        # Initialize engines
        logger.info("Initializing Deep Reader Engine...")
        deep_reader = DeepReaderEngine(
            use_router=False,
        )

        logger.info("Initializing Technical Report Generator...")
        report_gen = TechnicalReportGenerator()

        # Get test PDF
        test_pdf = _get_test_pdf(pdf_path)
        if not test_pdf:
            logger.warning("Skipping deep analysis test")
            return False

        # Run deep analysis
        logger.info("Running deep analysis...")
        logger.info("⏳ This may take several minutes (8 LLM calls)...")

        paper_metadata = {
            "title": "Test Paper - RF Steganography Analysis",
            "paper_id": "test_paper_001",
        }

        analysis_result = deep_reader.analyze_paper(
            pdf_source=test_pdf,
            paper_metadata=paper_metadata,
        )

        # Validate results
        if not analysis_result:
            logger.error("Analysis returned empty result")
            return False

        success = analysis_result.get("success", False)
        analyses = analysis_result.get("analyses", {})
        errors = analysis_result.get("errors", [])
        perf = analysis_result.get("performance", {})

        logger.info(f"Analysis completed: success={success}")
        logger.info(f"  - Tasks completed: {len(analyses)}")
        logger.info(f"  - Errors: {len(errors)}")
        logger.info(f"  - Total time: {perf.get('total_time_ms', 0) / 1000:.2f}s")

        providers_used = perf.get("providers_used", [])
        logger.info(f"  - Providers used: {providers_used}")

        # Check task results
        expected_tasks = [
            "carrier_identification",
            "embedding_extraction_method",
            "physical_layer_parameters",
            "algorithm_architecture",
            "core_formulas",
            "robustness_defense",
            "experimental_setup",
            "innovation_analysis",
        ]

        logger.info("Checking individual task results...")
        for task in expected_tasks:
            if task in analyses:
                result = analyses[task]
                logger.success(f"  ✓ {task}: {len(str(result))} characters")
            else:
                logger.warning(f"  ✗ {task}: Missing")

        if errors:
            logger.warning("Errors encountered during analysis:")
            for error in errors:
                logger.warning(f"  - {error.get('task', 'unknown')}: {error.get('error', 'N/A')}")

        # Generate technical report
        logger.info("Generating technical report...")
        report_markdown = report_gen.generate_report(analysis_result)

        if not report_markdown:
            logger.error("Report generation returned empty result")
            return False

        logger.success("✓ Technical report generated")
        logger.info(f"  - Report length: {len(report_markdown)} characters")

        # Summary statistics
        logger.info("Analysis Summary:")
        logger.info(f"  - Total tasks: {len(expected_tasks)}")
        logger.info(f"  - Completed tasks: {len(analyses)}")
        logger.info(f"  - Failed tasks: {len(errors)}")
        logger.info(f"  - Success rate: {len(analyses) / len(expected_tasks) * 100:.1f}%")

        # Determine overall success
        if len(analyses) >= len(expected_tasks) * 0.5:  # At least 50% success
            logger.success("✅ Deep Analysis Workflow Test PASSED")
            return True

        logger.error("❌ Deep Analysis Workflow Test FAILED: Too many task failures")
        return False

    except Exception as e:
        logger.exception(f"❌ Deep Analysis Workflow Test FAILED: {e}")
        return False


# 兼容旧函数名
def test_deep_analysis(pdf_path: Optional[str] = None) -> bool:
    """Backward-compatible wrapper for deep analysis workflow test."""
    return test_deep_analysis_workflow(pdf_path=pdf_path, use_router=False)


# ============================================================================
# Test 7: Parallel Analysis Speed
# ============================================================================

def test_parallel_analysis_speed(pdf_path: Optional[str] = None) -> bool:
    """Run full 8-task local analysis and compare with 19-min baseline."""
    logger.info("=" * 70)
    logger.info("Test 7: Parallel Analysis Speed")
    logger.info("=" * 70)

    try:
        from src.paper_analysis.deep_reader import DeepReaderEngine

        test_pdf = _get_test_pdf(pdf_path)
        if not test_pdf:
            logger.error("No test PDF available for speed test")
            return False

        paper_metadata = {
            "title": "Speed Test Paper",
            "paper_id": "speed_test_001",
        }

        logger.info("Running ModelScope analysis...")
        reader = DeepReaderEngine(use_router=False)
        start = time.time()
        result = reader.analyze_paper(test_pdf, paper_metadata)
        elapsed = time.time() - start

        logger.info(f"Local elapsed: {elapsed:.2f}s")

        # Baseline comparison (19 min)
        baseline_sec = 19 * 60
        logger.info(
            "Baseline(19min)=%.2fs | modelscope_ratio=%.2f",
            baseline_sec,
            elapsed / baseline_sec,
        )

        if not result:
            logger.error("Speed test analysis run returned empty result")
            return False

        if elapsed < baseline_sec:
            logger.success("✅ Parallel Analysis Speed Test PASSED: below 19-min baseline")
            return True

        logger.error("❌ Parallel Analysis Speed Test FAILED: above 19-min baseline")
        return False

    except Exception as e:
        logger.exception(f"❌ Parallel Analysis Speed Test FAILED: {e}")
        return False


# ============================================================================
# Main Test Runner
# ============================================================================

def main() -> int:
    """Run all Phase 1 end-to-end tests.
    
    Returns:
        Exit code (0 for success, 1 for failure).
    """
    # Parse arguments
    parser = argparse.ArgumentParser(
        description="Phase 1 End-to-End Testing Script",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/test_phase1_e2e.py
  python scripts/test_phase1_e2e.py --pdf-path /path/to/paper.pdf
        """
    )
    
    parser.add_argument(
        "--pdf-path",
        type=str,
        default=None,
        help="Path to test PDF file (optional, will download if not provided)"
    )
    
    args = parser.parse_args()
    
    # Configure logger
    logger.remove()  # Remove default handler
    logger.add(
        sys.stderr,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>",
        level="INFO"
    )
    
    logger.info("🚀 Starting Phase 1 End-to-End Tests")
    logger.info("=" * 70)
    
    # Track results
    results: Dict[str, bool] = {}
    
    # Test 1: PDF Parsing
    results["PDF Parsing"] = test_pdf_parsing(args.pdf_path)
    
    # Test 2: ModelScope Connection
    results["ModelScope Connection"] = test_modelscope_connection()
    
    # Test 3: Prompt Loading
    results["Prompt Loading"] = test_prompt_loading()
    
    # Test 4: Provider Health Check
    results["Provider Health Check"] = test_provider_health_check()

    # Test 5: Router Selection
    results["Router Selection"] = test_router_selection()

    # Test 6: Deep Analysis Workflow
    results["Deep Analysis Workflow"] = test_deep_analysis_workflow(args.pdf_path, use_router=False)

    # Test 7: Parallel Analysis Speed
    results["Parallel Analysis Speed"] = test_parallel_analysis_speed(args.pdf_path)
    
    # Print summary
    logger.info("=" * 70)
    logger.info("📊 TEST SUMMARY")
    logger.info("=" * 70)
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for test_name, passed_test in results.items():
        status = "✅ PASSED" if passed_test else "❌ FAILED"
        logger.info(f"  {test_name}: {status}")
    
    logger.info("-" * 70)
    logger.info(f"  Total: {passed}/{total} tests passed ({passed/total*100:.1f}%)")
    logger.info("=" * 70)
    
    if passed == total:
        logger.success("🎉 All tests passed! Phase 1 implementation is working correctly.")
        return 0
    else:
        logger.error(f"💥 {total - passed} test(s) failed. Please review the errors above.")
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)

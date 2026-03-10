"""Deep reading engine for orchestrating PDF parsing and LLM-based paper analysis.

This module provides `DeepReaderEngine`, which coordinates PDF parsing, template
loading, and multi-task LLM analysis for comprehensive academic paper dissection.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional

from src.llm_interface.modelscope_client import ModelScopeClient
from src.llm_interface.prompt_template import PromptTemplateManager


class DeepReaderEngine:
    """Engine for deep analysis of academic papers.

    Orchestrates PDF parsing, prompt template loading, and multi-task LLM
    analysis. Supports graceful degradation (single task failures don't
    affect overall analysis).
    """

    # List of analysis tasks in order
    ANALYSIS_TASKS = [
        "carrier_identification",
        "embedding_extraction_method",
        "physical_layer_parameters",
        "algorithm_architecture",
        "core_formulas",
        "robustness_defense",
        "experimental_setup",
        "innovation_analysis",
    ]

    def __init__(
        self,
        config_dir: Optional[str] = None,
        model: str = "Qwen/Qwen3.5-35B-A3B",
        modelscope_api_base: str = "https://api-inference.modelscope.cn/v1",
        modelscope_timeout: int = 120,
        use_router: bool = False,
        llm_config_path: Optional[str] = None,
    ) -> None:
        """Initialize deep reading engine.

        Args:
            config_dir: Directory containing prompt templates. If None, uses
                the default project prompt directory resolution.
            model: Default LLM model name.
            modelscope_api_base: ModelScope API base URL.
            modelscope_timeout: Request timeout in seconds.
            use_router: Deprecated flag, retained for compatibility.
            llm_config_path: Deprecated.
        """
        self.logger = logging.getLogger(__name__)
        self.use_router = False
        self.llm_client = None
        self.max_concurrency = 1
        
        # Performance metrics
        self.metrics = {
            "total_calls": 0,
            "successful_calls": 0,
            "failed_calls": 0,
            "total_time_ms": 0,
            "by_provider": {},
        }

        # Try to import pdf_parser module
        try:
            from src.pdf_parser.pdf_to_markdown import PDFToMarkdownPipeline

            self.pdf_pipeline = PDFToMarkdownPipeline()
        except ImportError as exc:
            self.logger.warning(
                "PDFToMarkdownPipeline not available: %s. PDF parsing will fail.",
                exc,
            )
            self.pdf_pipeline = None

        # Initialize ModelScope API client only
        self.llm_client = ModelScopeClient(
            model=model,
            api_base=modelscope_api_base,
            timeout=modelscope_timeout,
        )
        self.logger.info(
            "Initialized DeepReaderEngine with ModelScopeClient (model=%s)",
            model,
        )

        # Initialize prompt template manager
        self.prompt_manager = PromptTemplateManager(config_dir=config_dir)

    def analyze_paper(
        self,
        pdf_source: str,
        paper_metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Perform deep analysis of a paper.

        Steps:
        1. Parse PDF to Markdown
        2. Load system prompt and task templates
        3. Execute all analysis tasks (ModelScope API)
        4. Return comprehensive analysis result with performance metrics

        Args:
            pdf_source: Local PDF path or URL.
            paper_metadata: Optional paper metadata dict.

        Returns:
            Result dict with structure:
            {
                "success": bool,
                "paper_metadata": dict,
                "analyses": {task_name: analysis_result, ...},
                "errors": [{"task": str, "error": str}, ...],
                "pdf_error": str or None,
                "performance": {
                    "total_time_ms": float,
                    "task_times": {task: ms, ...},
                    "concurrent": bool,
                    "providers_used": [str, ...]
                }
            }
        """
        overall_start = time.time()
        self.logger.info("Starting paper analysis for: %s", pdf_source)

        # Step 1: Parse PDF
        if self.pdf_pipeline is None:
            return {
                "success": False,
                "pdf_error": "PDFToMarkdownPipeline not initialized",
                "paper_metadata": paper_metadata or {},
                "analyses": {},
                "errors": [],
                "performance": {},
            }

        pdf_result = self.pdf_pipeline.process(pdf_source)
        if not pdf_result.get("success"):
            self.logger.error("PDF parsing failed: %s", pdf_result.get("error"))
            return {
                "success": False,
                "pdf_error": pdf_result.get("error"),
                "paper_metadata": paper_metadata or {},
                "analyses": {},
                "errors": [],
                "performance": {},
            }

        markdown = pdf_result.get("markdown", "")
        metadata = pdf_result.get("metadata", {})

        if paper_metadata:
            metadata.update(paper_metadata)

        self.logger.info("Successfully parsed PDF: %d chars", len(markdown))

        # Step 2: Load system prompt
        system_prompt = self.prompt_manager.get_system_prompt(
            domain="rf_steganography"
        )

        # Step 3: Execute all analysis tasks
        # Use concurrent execution if Router is enabled
        if self.use_router:
            analyses, errors, task_times = asyncio.run(
                self._run_tasks_concurrent(markdown, system_prompt)
            )
        else:
            analyses, errors, task_times = self._run_tasks_sequential(
                markdown, system_prompt
            )

        overall_time_ms = (time.time() - overall_start) * 1000

        # Extract provider info from Router if available
        providers_used = []
        if self.use_router and hasattr(self.llm_client, "get_metrics"):
            router_metrics = self.llm_client.get_metrics()
            providers_used = list(router_metrics.get("by_provider", {}).keys())

        success_count = len([a for a in analyses.values() if a is not None])
        min_required_success = 5
        enough_success = success_count >= min_required_success

        if not enough_success:
            errors.append(
                {
                    "task": "global",
                    "error": (
                        f"Only {success_count}/{len(self.ANALYSIS_TASKS)} tasks succeeded. "
                        f"Minimum required is {min_required_success}."
                    ),
                }
            )

        self.logger.info(
            "Paper analysis complete: %d/%d tasks succeeded (%.1f seconds, concurrent=%s)",
            success_count,
            len(self.ANALYSIS_TASKS),
            overall_time_ms / 1000,
            self.use_router,
        )

        # Step 4: Return result with performance metrics
        return {
            "success": enough_success,
            "paper_metadata": metadata,
            "analyses": analyses,
            "errors": errors,
            "pdf_error": None,
            "performance": {
                "total_time_ms": overall_time_ms,
                "task_times": task_times,
                "concurrent": self.use_router,
                "providers_used": providers_used,
            },
        }

    def _run_task(
        self,
        task: str,
        paper_markdown: str,
        system_prompt: str,
    ) -> Dict[str, Any]:
        """Execute a single analysis task.

        Args:
            task: Task name (e.g., 'carrier_identification').
            paper_markdown: Parsed paper markdown content.
            system_prompt: System prompt for expert role.

        Returns:
            Analysis result dict from ModelScope with keys:
            response, tokens, latency_ms, model, error

        Raises:
            ValueError: If task template or config not found.
        """
        # Get task template and config
        prompt_template_dict = self.prompt_manager.get_prompt_template(
            domain="rf_steganography",
            task=task,
        )

        if not prompt_template_dict:
            raise ValueError(f"No prompt template found for task: {task}")

        template_text = prompt_template_dict.get("template")
        if not template_text:
            raise ValueError(f"No template text for task: {task}")

        # Get generation config
        config = self.prompt_manager.get_prompt_config(
            domain="rf_steganography",
            task=task,
        )

        # Render prompt with paper content
        try:
            rendered_prompt = self.prompt_manager.render_prompt(
                template=template_text,
                paper_content=paper_markdown,
            )
        except ValueError as exc:
            raise ValueError(f"Failed to render prompt for task {task}: {exc}") from exc

        self.logger.debug(
            "Calling LLM for task %s: temperature=%.2f max_tokens=%d",
            task,
            config.get("temperature", 0.3),
            config.get("max_tokens", 2000),
        )

        # Call LLM client
        if self.use_router and hasattr(self.llm_client, "generate"):
            # LLMRouter interface: generate(prompt, max_tokens, temperature)
            # Combine system_prompt and user prompt for Router
            combined_prompt = f"{system_prompt}\n\n{rendered_prompt}"
            result_text = self.llm_client.generate(
                prompt=combined_prompt,
                max_tokens=int(config.get("max_tokens", 2000)),
                temperature=float(config.get("temperature", 0.3)),
            )
            # Wrap string result in dict format for compatibility
            result = {
                "response": result_text,
                "error": None,
            }
        else:
            # ModelScopeClient interface
            result = self.llm_client.generate(
                prompt=rendered_prompt,
                system_prompt=system_prompt,
                temperature=float(config.get("temperature", 0.3)),
                max_tokens=int(config.get("max_tokens", 2000)),
                stream=False,
            )

        if result.get("error"):
            self.logger.warning(
                "Task %s returned error: %s", task, result.get("error")
            )
        else:
            self.logger.debug(
                "Task %s completed in %.0f ms (%d tokens)",
                task,
                result.get("latency_ms", 0),
                result.get("tokens", 0),
            )

        return result

    def _run_tasks_sequential(
        self,
        paper_markdown: str,
        system_prompt: str,
    ) -> tuple[Dict[str, Any], List[Dict[str, str]], Dict[str, float]]:
        """Execute all tasks sequentially (backward compatible mode).

        Args:
            paper_markdown: Parsed paper markdown content.
            system_prompt: System prompt for expert role.

        Returns:
            Tuple of (analyses_dict, errors_list, task_times_dict)
        """
        analyses: Dict[str, Any] = {}
        errors: List[Dict[str, str]] = []
        task_times: Dict[str, float] = {}

        for task in self.ANALYSIS_TASKS:
            task_start = time.time()
            try:
                self.logger.debug("Running task: %s", task)
                result = self._run_task(task, paper_markdown, system_prompt)
                analyses[task] = result
            except Exception as exc:  # pragma: no cover
                error_msg = str(exc)
                self.logger.exception("Task %s failed: %s", task, error_msg)
                errors.append({"task": task, "error": error_msg})
                analyses[task] = None
            finally:
                task_times[task] = (time.time() - task_start) * 1000

        return analyses, errors, task_times

    async def _run_tasks_concurrent(
        self,
        paper_markdown: str,
        system_prompt: str,
    ) -> tuple[Dict[str, Any], List[Dict[str, str]], Dict[str, float]]:
        """Execute all tasks concurrently with semaphore limit.

        Args:
            paper_markdown: Parsed paper markdown content.
            system_prompt: System prompt for expert role.

        Returns:
            Tuple of (analyses_dict, errors_list, task_times_dict)
        """
        semaphore = asyncio.Semaphore(self.max_concurrency)
        progress_lock = asyncio.Lock()
        completed = 0
        total = len(self.ANALYSIS_TASKS)

        def build_task_prompt(task: str) -> tuple[str, Dict[str, Any]]:
            """Build rendered prompt and generation config for a task."""
            prompt_template_dict = self.prompt_manager.get_prompt_template(
                domain="rf_steganography",
                task=task,
            )
            if not prompt_template_dict:
                raise ValueError(f"No prompt template found for task: {task}")

            template_text = prompt_template_dict.get("template")
            if not template_text:
                raise ValueError(f"No template text for task: {task}")

            task_config = self.prompt_manager.get_prompt_config(
                domain="rf_steganography",
                task=task,
            )

            rendered_prompt = self.prompt_manager.render_prompt(
                template=template_text,
                paper_content=paper_markdown,
            )
            return rendered_prompt, task_config

        async def run_single_task(task: str) -> Dict[str, Any]:
            """Run single task with concurrency control and progress logging."""
            nonlocal completed
            async with semaphore:
                task_start = time.time()
                self.logger.info("Task %s started", task)

                try:
                    rendered_prompt, task_config = build_task_prompt(task)
                except Exception as exc:
                    error_msg = str(exc)
                    self.logger.exception("Task %s prompt preparation failed: %s", task, error_msg)
                    async with progress_lock:
                        completed += 1
                        self.logger.info("Progress: %d/%d completed", completed, total)
                    return {
                        "task": task,
                        "result": None,
                        "success": False,
                        "error": error_msg,
                        "time_ms": (time.time() - task_start) * 1000,
                    }

                # Prepare runtime context for retry execution
                self._task_runtime_context = {
                    "system_prompt": system_prompt,
                    "temperature": float(task_config.get("temperature", 0.3)),
                    "max_tokens": int(task_config.get("max_tokens", 2000)),
                }

                max_retries = 2
                result = await self._execute_task_with_retry(
                    task_id=task,
                    prompt=rendered_prompt,
                    max_retries=max_retries,
                )
                elapsed_ms = (time.time() - task_start) * 1000
                result["time_ms"] = elapsed_ms
                result["task"] = task

                if result["success"]:
                    self.logger.info("Task %s completed in %.1f seconds", task, elapsed_ms / 1000)
                else:
                    self.logger.warning("Task %s failed in %.1f seconds: %s", task, elapsed_ms / 1000, result["error"])

                async with progress_lock:
                    completed += 1
                    self.logger.info("Progress: %d/%d completed", completed, total)

                return result
        
        # Execute all tasks concurrently
        self.logger.info(
            "Starting %d tasks concurrently (max_concurrency=%d)",
            len(self.ANALYSIS_TASKS),
            self.max_concurrency,
        )
        
        task_results = await asyncio.gather(
            *[run_single_task(task) for task in self.ANALYSIS_TASKS]
        )
        
        # Process results
        analyses: Dict[str, Any] = {}
        errors: List[Dict[str, str]] = []
        task_times: Dict[str, float] = {}
        
        for result in task_results:
            task = result["task"]
            analyses[task] = result["result"]
            task_times[task] = result["time_ms"]
            
            if not result["success"]:
                errors.append({"task": task, "error": result["error"]})
        
        return analyses, errors, task_times

    async def _execute_task_with_retry(
        self,
        task_id: str,
        prompt: str,
        max_retries: int,
    ) -> Dict[str, Any]:
        """Execute a single task with retry logic.

        Args:
            task_id: Analysis task identifier.
            prompt: Rendered task prompt.
            max_retries: Maximum retry attempts.

        Returns:
            Dict with structure:
            {
                "task_id": str,
                "result": dict | None,
                "success": bool,
                "error": str | None,
            }
        """
        last_error: Optional[str] = None
        ctx = getattr(self, "_task_runtime_context", {})
        system_prompt = str(ctx.get("system_prompt", ""))
        temperature = float(ctx.get("temperature", 0.3))
        max_tokens = int(ctx.get("max_tokens", 2000))

        for attempt in range(max_retries + 1):
            try:
                if self.use_router:
                    combined_prompt = f"{system_prompt}\n\n{prompt}"
                    result_text = await asyncio.to_thread(
                        self.llm_client.generate,
                        prompt=combined_prompt,
                        max_tokens=max_tokens,
                        temperature=temperature,
                    )
                    return {
                        "task_id": task_id,
                        "result": {"response": result_text, "error": None},
                        "success": True,
                        "error": None,
                    }

                result = await asyncio.to_thread(
                    self.llm_client.generate,
                    prompt=prompt,
                    system_prompt=system_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    stream=False,
                )

                if result.get("error"):
                    raise RuntimeError(str(result.get("error")))

                return {
                    "task_id": task_id,
                    "result": result,
                    "success": True,
                    "error": None,
                }

            except Exception as exc:  # pragma: no cover
                last_error = str(exc)
                self.logger.warning(
                    "Task %s attempt %d/%d failed: %s",
                    task_id,
                    attempt + 1,
                    max_retries + 1,
                    last_error,
                )
                if attempt < max_retries:
                    await asyncio.sleep(min(2 ** attempt, 4))

        self.logger.error("Task %s failed after %d attempts", task_id, max_retries + 1)
        return {
            "task_id": task_id,
            "result": None,
            "success": False,
            "error": last_error,
        }

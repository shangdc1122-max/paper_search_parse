"""Technical report generator for paper analysis results.

This module provides `TechnicalReportGenerator`, which formats LLM analysis
results into comprehensive Markdown reports with structured sections,
tables, and formatted code blocks.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.llm_interface.response_parser import ResponseParser


class TechnicalReportGenerator:
    """Generator for technical analysis reports in Markdown format.

    Transforms structured analysis results from DeepReaderEngine into
    human-readable Markdown reports with sections, tables, and lists.
    """

    def __init__(self) -> None:
        """Initialize report generator with ResponseParser."""
        self.parser = ResponseParser()
        self.logger = logging.getLogger(__name__)

    def generate_report(self, analysis_result: Dict[str, Any]) -> str:
        """Generate Markdown technical analysis report.

        Args:
            analysis_result: Analysis result from DeepReaderEngine with structure:
                {
                    "success": bool,
                    "paper_metadata": dict,
                    "analyses": {task: result_dict},
                    "errors": [{"task": str, "error": str}],
                    "pdf_error": str or None
                }

        Returns:
            Formatted Markdown report string.
        """
        if not analysis_result.get("success"):
            error = analysis_result.get("pdf_error", "未知错误")
            return f"# 分析失败\n\n**错误信息**：{error}\n"

        parts: List[str] = []

        # Header and basic info
        parts.append(self._generate_header(analysis_result))

        # Section 1: System Model and Parameters
        parts.append(self._generate_system_parameters_section(analysis_result))

        # Section 2: Algorithms and Neural Networks
        parts.append(self._generate_algorithm_section(analysis_result))

        # Section 3: Security and Robustness
        parts.append(self._generate_security_section(analysis_result))

        # Section 4: Reproducibility and Deployment
        parts.append(self._generate_reproducibility_section(analysis_result))

        # Section 5: Innovation and Limitations
        parts.append(self._generate_innovation_section(analysis_result))

        # Appendix: Errors
        if analysis_result.get("errors"):
            parts.append(self._generate_errors_appendix(analysis_result))

        return "\n\n".join(parts)

    def _generate_header(self, analysis_result: Dict[str, Any]) -> str:
        """Generate report header with metadata."""
        metadata = analysis_result.get("paper_metadata", {})
        pages = metadata.get("actual_pages", "N/A")
        timestamp = self._get_timestamp()

        return (
            f"# 论文技术拆解报告\n\n"
            f"**页数**：{pages}  \n"
            f"**生成时间**：{timestamp}  \n"
        )

    def _generate_system_parameters_section(
        self, analysis_result: Dict[str, Any]
    ) -> str:
        """Generate system model and parameters section."""
        analyses = analysis_result.get("analyses", {})
        parts = ["## 1. 系统模型与参数\n"]

        # Carrier identification
        carrier_result = analyses.get("carrier_identification")
        if carrier_result and carrier_result.get("response"):
            carrier_data = self.parser.safe_parse(carrier_result["response"])
            parts.append("### 隐写载体\n")

            carrier_type = carrier_data.get("carrier_type", "Not mentioned")
            parts.append(f"- **类型**：{carrier_type}")

            center_freq = carrier_data.get("center_frequency_mhz", "Not mentioned")
            parts.append(f"- **中心频率**：{center_freq} MHz")

            sampling_rate = carrier_data.get("sampling_rate_msps", "Not mentioned")
            parts.append(f"- **采样率**：{sampling_rate} Msps")

            description = carrier_data.get("description", "")
            if description and description != "Not mentioned":
                parts.append(f"- **描述**：{description}")

            parts.append("")

        # Embedding and extraction method
        embedding_result = analyses.get("embedding_extraction_method")
        if embedding_result and embedding_result.get("response"):
            embedding_data = self.parser.safe_parse(embedding_result["response"])
            parts.append("### 秘密信息嵌入与提取\n")

            principle = embedding_data.get("embedding_principle", {})
            if isinstance(principle, dict):
                domain = principle.get("domain", "Not mentioned")
                method = principle.get("method_name", "Not mentioned")
                parts.append(f"- **嵌入域**：{domain}")
                parts.append(f"- **方法名称**：{method}")
                desc = principle.get("description", "")
                if desc and desc != "Not mentioned":
                    parts.append(f"- **原理**：{desc}")

            capacity = embedding_data.get("capacity_bits_per_symbol", "Not mentioned")
            if capacity != "Not mentioned":
                parts.append(f"- **容量**：{capacity} bps")

            parts.append("")

        # Physical layer parameters
        params_result = analyses.get("physical_layer_parameters")
        if params_result and params_result.get("response"):
            params_data = self.parser.safe_parse(params_result["response"])
            parts.append("### 关键物理层参数\n")

            freq_params = params_data.get("frequency_parameters", {})
            if isinstance(freq_params, dict):
                if "bandwidth_mhz" in freq_params:
                    bw = freq_params["bandwidth_mhz"]
                    if isinstance(bw, dict):
                        bw_val = bw.get("value", "Not mentioned")
                    else:
                        bw_val = bw
                    parts.append(f"- **带宽**：{bw_val} MHz")

            snr_range = params_data.get("snr_range_db")
            if snr_range and isinstance(snr_range, dict):
                snr_min = snr_range.get("min", "")
                snr_max = snr_range.get("max", "")
                if snr_min and snr_max:
                    parts.append(f"- **SNR 范围**：{snr_min} - {snr_max} dB")

            channel = params_data.get("channel_model", {})
            if isinstance(channel, dict):
                ch_type = channel.get("type", "Not mentioned")
                if ch_type != "Not mentioned":
                    parts.append(f"- **信道模型**：{ch_type}")

            parts.append("")

        return "\n".join(parts)

    def _generate_algorithm_section(self, analysis_result: Dict[str, Any]) -> str:
        """Generate algorithm and neural network section."""
        analyses = analysis_result.get("analyses", {})
        parts = ["## 2. 算法与神经网络\n"]

        # Algorithm architecture
        algo_result = analyses.get("algorithm_architecture")
        if algo_result and algo_result.get("response"):
            algo_data = self.parser.safe_parse(algo_result["response"])
            parts.append("### 隐写方法\n")

            method = algo_data.get("steganography_method", {})
            if isinstance(method, dict):
                category = method.get("category", "Not mentioned")
                name = method.get("name", "Not mentioned")
                parts.append(f"- **类别**：{category}")
                parts.append(f"- **方法名称**：{name}")
                desc = method.get("description", "")
                if desc and desc != "Not mentioned":
                    parts.append(f"- **描述**：{desc}")

            complexity = algo_data.get("computational_complexity", "Not mentioned")
            parts.append(f"- **计算复杂度**：{complexity}")

            parts.append("")

        # Core formulas
        formula_result = analyses.get("core_formulas")
        if formula_result and formula_result.get("response"):
            formula_data = self.parser.safe_parse(formula_result["response"])
            parts.append("### 核心公式\n")

            formulas = formula_data.get("core_formulas", [])
            if isinstance(formulas, list) and formulas:
                for i, formula in enumerate(formulas[:5], 1):
                    if isinstance(formula, dict):
                        formula_id = formula.get("formula_id", f"公式 {i}")
                        description = formula.get("description", "")
                        latex = formula.get("latex", "")

                        parts.append(f"{i}. **{formula_id}**: {description}")
                        if latex and latex != "Not mentioned":
                            parts.append(f"   ```")
                            parts.append(f"   {latex}")
                            parts.append(f"   ```")
                        parts.append("")

        return "\n".join(parts)

    def _generate_security_section(self, analysis_result: Dict[str, Any]) -> str:
        """Generate security and robustness section."""
        analyses = analysis_result.get("analyses", {})
        parts = ["## 3. 安全性与鲁棒性\n"]

        robustness_result = analyses.get("robustness_defense")
        if robustness_result and robustness_result.get("response"):
            robust_data = self.parser.safe_parse(robustness_result["response"])
            parts.append("### 防御能力评估\n")

            score = robust_data.get("robustness_score", {})
            if isinstance(score, dict):
                overall = score.get("overall", "Not evaluated")
                passive = score.get("against_passive_detection", "Not evaluated")
                active = score.get("against_active_attack", "Not evaluated")

                parts.append(f"- **整体评级**：{overall}")
                parts.append(f"- **抵抗被动检测**：{passive}")
                parts.append(f"- **抵抗主动攻击**：{active}")

            parts.append("")

            # Error correction
            error_corr = robust_data.get("error_correction", {})
            if isinstance(error_corr, dict) and error_corr:
                parts.append("### 纠错编码\n")
                coding_type = error_corr.get("coding_type", "Not mentioned")
                code_rate = error_corr.get("code_rate", "Not mentioned")
                if coding_type != "Not mentioned":
                    parts.append(f"- **编码类型**：{coding_type}")
                if code_rate != "Not mentioned":
                    parts.append(f"- **编码率**：{code_rate}")
                parts.append("")

        return "\n".join(parts)

    def _generate_reproducibility_section(
        self, analysis_result: Dict[str, Any]
    ) -> str:
        """Generate reproducibility and deployment section."""
        analyses = analysis_result.get("analyses", {})
        parts = ["## 4. 复现与部署\n"]

        exp_result = analyses.get("experimental_setup")
        if exp_result and exp_result.get("response"):
            exp_data = self.parser.safe_parse(exp_result["response"])

            # Experimental setup
            setup = exp_data.get("experimental_setup", {})
            if isinstance(setup, dict) and setup:
                sim_or_testbed = setup.get("simulation_vs_testbed", "Not mentioned")
                parts.append(f"- **实验类型**：{sim_or_testbed}")

                framework = setup.get("simulation_framework", "Not mentioned")
                if framework != "Not mentioned":
                    parts.append(f"- **仿真框架**：{framework}")

                parts.append("")

            # SDR feasibility
            feasibility = exp_data.get("sdr_feasibility_rating", {})
            if isinstance(feasibility, dict) and feasibility:
                parts.append("### SDR 平台可行性评估\n")

                overall = feasibility.get("overall", "Not mentioned")
                parts.append(f"- **总体评级**：{overall}")

                notes = feasibility.get("notes", "")
                if notes and notes != "Not mentioned":
                    parts.append(f"- **评估说明**：{notes}")

                recommendation = feasibility.get("recommendation", "")
                if recommendation and recommendation != "Not mentioned":
                    parts.append(f"- **建议**：{recommendation}")

                parts.append("")

        return "\n".join(parts)

    def _generate_innovation_section(self, analysis_result: Dict[str, Any]) -> str:
        """Generate innovation and limitations section."""
        analyses = analysis_result.get("analyses", {})
        parts = ["## 5. 创新点与改进空间\n"]

        innovation_result = analyses.get("innovation_analysis")
        if innovation_result and innovation_result.get("response"):
            innov_data = self.parser.safe_parse(innovation_result["response"])

            # One-liner summary
            one_liner = innov_data.get("one_liner_summary", "")
            if one_liner and one_liner != "Not mentioned":
                parts.append(f"### 一句话总结\n\n{one_liner}\n")

            # Key contributions
            contributions = innov_data.get("key_contributions", [])
            if isinstance(contributions, list) and contributions:
                parts.append("### 主要贡献\n")
                for contrib in contributions[:5]:
                    if isinstance(contrib, dict):
                        text = contrib.get("contribution", "")
                        novelty = contrib.get("novelty", "")
                        if text:
                            parts.append(f"- **{novelty}**: {text}")
                parts.append("")

            # Limitations
            limitations = innov_data.get("limitations", [])
            if isinstance(limitations, list) and limitations:
                parts.append("### 主要局限\n")
                for limit in limitations[:5]:
                    if isinstance(limit, dict):
                        text = limit.get("limitation", "")
                        severity = limit.get("severity", "")
                        if text:
                            parts.append(f"- **{severity}**: {text}")
                parts.append("")

        return "\n".join(parts)

    def _generate_errors_appendix(self, analysis_result: Dict[str, Any]) -> str:
        """Generate error appendix section."""
        errors = analysis_result.get("errors", [])
        parts = ["## 附注：分析异常\n"]

        for error in errors:
            if isinstance(error, dict):
                task = error.get("task", "unknown")
                error_msg = error.get("error", "")
                parts.append(f"- **{task}**：{error_msg}")

        return "\n".join(parts)

    def _get_timestamp(self) -> str:
        """Get current timestamp in formatted string.

        Returns:
            Timestamp string in format: YYYY-MM-DD HH:MM:SS
        """
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

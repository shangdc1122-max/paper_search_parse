"""Marker PDF adapter for converting PDF files to Markdown."""

import os
import logging
from typing import Dict, Tuple

try:
    from marker.converters.pdf import PdfConverter
    from marker.models import create_model_dict
    MARKER_AVAILABLE = True
except ImportError:
    MARKER_AVAILABLE = False
    logging.warning("marker-pdf is not installed; PDF parsing is unavailable")

try:
    import PyPDF2
    PYPDF2_AVAILABLE = True
except ImportError:
    PYPDF2_AVAILABLE = False
    logging.warning("PyPDF2 is not installed; unable to extract page-count metadata")


class MarkerPDFAdapter:
    """
    Marker PDF adapter class.

    Converts academic-paper PDFs into Markdown while preserving structures such as
    formulas and tables.
    
    Attributes:
        logger: Logger instance.
        converter: Marker PDF converter instance.
    """
    
    def __init__(self, batch_size: int = 1):
        """
        Initialize the Marker PDF adapter.

        Args:
            batch_size: Batch size, default is 1 (suitable for single-file parsing).

        Raises:
            RuntimeError: If marker-pdf is not installed.
        """
        self.logger = logging.getLogger(__name__)
        
        if not MARKER_AVAILABLE:
            raise RuntimeError(
                "marker-pdf is not installed. Please run: pip install marker-pdf"
            )
        
        try:
            # Initialize Marker converter
            self.converter = PdfConverter(
                artifact_dict=create_model_dict(),
            )
            self.logger.info("Marker PDF adapter initialized successfully")
        except Exception as e:
            self.logger.error(f"Failed to initialize Marker converter: {str(e)}")
            raise
    
    def parse_pdf(self, pdf_path: str) -> Tuple[str, Dict]:
        """
        Parse a PDF file into Markdown format.

        Args:
            pdf_path: Local path to the PDF file.

        Returns:
            Tuple[str, Dict]: A tuple with two elements
                - str: Markdown text content
                - Dict: Metadata dictionary including:
                    - file_path: File path
                    - file_size_kb: File size in KB
                    - actual_pages: Actual page count
                    - markdown_length: Markdown text length

        Raises:
            FileNotFoundError: If the PDF file does not exist.
            ValueError: If the file is not a valid PDF.
            RuntimeError: If parsing fails.

        Example:
            >>> adapter = MarkerPDFAdapter()
            >>> markdown, metadata = adapter.parse_pdf("paper.pdf")
            >>> print(f"Parsed {metadata['actual_pages']} pages")
        """
        # Validate file existence
        if not os.path.exists(pdf_path):
            error_msg = f"PDF file does not exist: {pdf_path}"
            self.logger.error(error_msg)
            raise FileNotFoundError(error_msg)

        # Validate file extension
        if not pdf_path.lower().endswith('.pdf'):
            error_msg = f"File is not a PDF: {pdf_path}"
            self.logger.error(error_msg)
            raise ValueError(error_msg)

        self.logger.info(f"Starting PDF parsing: {pdf_path}")
        
        try:
            # Convert PDF with Marker
            conversion_output = self.converter(pdf_path)
            markdown_text = self._normalize_markdown_output(conversion_output)

            # Extract metadata
            metadata = self._extract_metadata(pdf_path, markdown_text)

            self.logger.info(
                f"PDF parsed successfully: {metadata['actual_pages']} pages, "
                f"{metadata['markdown_length']} characters"
            )

            return markdown_text, metadata

        except Exception as e:
            error_msg = f"PDF parsing failed: {str(e)}"
            self.logger.error(error_msg)
            raise RuntimeError(error_msg) from e
    
    def _normalize_markdown_output(self, conversion_output: object) -> str:
        """Normalize Marker conversion output into plain markdown text.

        Different marker-pdf versions may return:
        - plain string markdown
        - object with `.markdown` attribute
        - object with `.text` attribute
        - tuple/list where first element is markdown
        """
        if isinstance(conversion_output, str):
            return conversion_output

        if isinstance(conversion_output, (tuple, list)) and conversion_output:
            first = conversion_output[0]
            return first if isinstance(first, str) else str(first)

        markdown_attr = getattr(conversion_output, "markdown", None)
        if isinstance(markdown_attr, str):
            return markdown_attr

        text_attr = getattr(conversion_output, "text", None)
        if isinstance(text_attr, str):
            return text_attr

        return str(conversion_output)

    def _extract_metadata(self, pdf_path: str, markdown_text: str) -> Dict:
        """
        Extract PDF metadata.

        Args:
            pdf_path: PDF file path.
            markdown_text: Converted Markdown text.

        Returns:
            Dict: Metadata dictionary.
        """
        metadata = {
            "file_path": pdf_path,
            "file_size_kb": round(os.path.getsize(pdf_path) / 1024, 2),
            "markdown_length": len(markdown_text),
            "estimated_pages": self._estimate_pages(markdown_text),
            "actual_pages": None,
        }
        
        # Extract actual page count via PyPDF2
        if PYPDF2_AVAILABLE:
            try:
                with open(pdf_path, 'rb') as f:
                    reader = PyPDF2.PdfReader(f)
                    metadata["actual_pages"] = len(reader.pages)

                    # Try extracting PDF metadata fields
                    if reader.metadata:
                        metadata["pdf_title"] = reader.metadata.get('/Title', None)
                        metadata["pdf_author"] = reader.metadata.get('/Author', None)
                        metadata["pdf_subject"] = reader.metadata.get('/Subject', None)
            except Exception as e:
                self.logger.warning(f"Unable to extract PDF metadata: {str(e)}")
                metadata["actual_pages"] = metadata["estimated_pages"]
        else:
            metadata["actual_pages"] = metadata["estimated_pages"]
        
        return metadata
    
    def _estimate_pages(self, markdown_text: str) -> int:
        """
        Roughly estimate page count from Markdown length.

        Assumes about 3000 characters per page (including spaces and markup).

        Args:
            markdown_text: Markdown text.

        Returns:
            int: Estimated page count.
        """
        chars_per_page = 3000
        estimated = max(1, len(markdown_text) // chars_per_page)
        return estimated
    
    def validate_output(self, markdown_text: str) -> bool:
        """
        Validate Markdown output quality.

        Checks for basic content requirements (non-empty, sufficient length, etc.).

        Args:
            markdown_text: Markdown text.

        Returns:
            bool: Whether the output passes validation.
        """
        if not markdown_text or len(markdown_text) < 100:
            self.logger.warning("Markdown output is too short; parsing may have failed")
            return False

        # Check for common academic-paper elements
        has_headers = '#' in markdown_text
        has_content = len(markdown_text.strip()) > 500

        if not has_headers:
            self.logger.warning("No section headers detected; parsing may be incomplete")

        return has_content

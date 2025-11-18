"""
Base parser class for all document types
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
import logging
from pathlib import Path
import fitz  # PyMuPDF
import pdfplumber

import sys
sys.path.append("..")

from models.schemas import ParsedDocument, DataQuality, DocumentType
from services.openai_service import OpenAIService

logger = logging.getLogger(__name__)


class BaseParser(ABC):
    """Abstract base class for document parsers"""

    def __init__(self, openai_service: Optional[OpenAIService] = None):
        """
        Initialize parser

        Args:
            openai_service: Optional OpenAI service for AI-enhanced parsing
        """
        self.openai_service = openai_service
        self.extraction_stats = {
            "fields_extracted": 0,
            "fields_failed": 0,
            "confidence": 0.0
        }

    @abstractmethod
    def parse(self, pdf_path: Path, source_url: str) -> ParsedDocument:
        """
        Parse PDF document

        Args:
            pdf_path: Path to PDF file
            source_url: Original source URL

        Returns:
            Parsed document object
        """
        pass

    @abstractmethod
    def get_document_type(self) -> DocumentType:
        """
        Get the document type this parser handles

        Returns:
            DocumentType enum value
        """
        pass

    def extract_text_from_pdf(self, pdf_path: Path) -> str:
        """
        Extract all text from PDF

        Args:
            pdf_path: Path to PDF file

        Returns:
            Extracted text
        """
        try:
            # Try pdfplumber first (better for structured documents)
            with pdfplumber.open(pdf_path) as pdf:
                text_parts = []
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text_parts.append(page_text)

                if text_parts:
                    return "\n\n".join(text_parts)
        except Exception as e:
            logger.warning(f"pdfplumber extraction failed: {e}, trying PyMuPDF")

        try:
            # Fallback to PyMuPDF
            doc = fitz.open(pdf_path)
            text_parts = []
            for page_num in range(doc.page_count):
                page = doc[page_num]
                text_parts.append(page.get_text())
            doc.close()
            return "\n\n".join(text_parts)
        except Exception as e:
            logger.error(f"PyMuPDF extraction failed: {e}")
            return ""

    def extract_tables_from_pdf(self, pdf_path: Path) -> List[List[List[str]]]:
        """
        Extract tables from PDF

        Args:
            pdf_path: Path to PDF file

        Returns:
            List of tables (each table is a list of rows, each row is a list of cells)
        """
        tables = []

        try:
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    page_tables = page.extract_tables()
                    if page_tables:
                        tables.extend(page_tables)

            logger.info(f"Extracted {len(tables)} tables from PDF")
            return tables

        except Exception as e:
            logger.error(f"Table extraction failed: {e}")
            return []

    def extract_with_ai_fallback(
            self,
            text: str,
            doc_type: str,
            primary_data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Use AI as fallback or enhancement for extraction

        Args:
            text: Document text
            doc_type: Document type
            primary_data: Data extracted by primary method

        Returns:
            Enhanced or fallback data
        """
        if not self.openai_service:
            logger.debug("OpenAI service not available, returning primary data")
            return primary_data or {}

        try:
            # If we have primary data, use AI to enhance it
            if primary_data:
                logger.info("Using AI to enhance extracted data")
                ai_data = self.openai_service.extract_structured_data(text, doc_type)

                # Merge AI data with primary data (primary takes precedence)
                merged_data = {**ai_data, **primary_data}
                self.extraction_stats["confidence"] = 0.9
                return merged_data

            # Otherwise, use AI as primary extraction method
            logger.info("Using AI for primary data extraction")
            ai_data = self.openai_service.extract_structured_data(text, doc_type)
            self.extraction_stats["confidence"] = 0.7
            return ai_data

        except Exception as e:
            logger.error(f"AI extraction failed: {e}")
            return primary_data or {}

    def calculate_quality_score(
            self,
            total_fields: int,
            extracted_fields: int,
            warnings: List[str]
    ) -> DataQuality:
        """
        Calculate data quality metrics

        Args:
            total_fields: Total expected fields
            extracted_fields: Successfully extracted fields
            warnings: List of validation warnings

        Returns:
            DataQuality object
        """
        if total_fields == 0:
            completeness = 0.0
        else:
            completeness = extracted_fields / total_fields

        # Adjust score based on warnings
        warning_penalty = min(len(warnings) * 0.05, 0.3)
        final_score = max(0.0, completeness - warning_penalty)

        return DataQuality(
            completeness_score=round(final_score, 2),
            validation_warnings=warnings,
            extraction_confidence=self.extraction_stats.get("confidence", 0.8)
        )

    def clean_text(self, text: Optional[str]) -> Optional[str]:
        """
        Clean and normalize text

        Args:
            text: Input text

        Returns:
            Cleaned text
        """
        if not text:
            return None

        # Remove excessive whitespace
        text = " ".join(text.split())

        # Remove common artifacts
        text = text.replace("\x00", "")

        return text.strip() if text else None

    def parse_number(self, value: Any) -> Optional[float]:
        """
        Parse number from various formats

        Args:
            value: Value to parse

        Returns:
            Parsed float or None
        """
        if value is None:
            return None

        if isinstance(value, (int, float)):
            return float(value)

        if isinstance(value, str):
            # Remove common number formatting
            value = value.strip()
            value = value.replace(",", "")
            value = value.replace(" ", "")

            # Handle percentage
            if "%" in value:
                value = value.replace("%", "")
                try:
                    return float(value) / 100
                except:
                    return None

            try:
                return float(value)
            except:
                return None

        return None

    def extract_date_from_text(self, text: str) -> Optional[str]:
        """
        Extract date from text using regex patterns

        Args:
            text: Text containing date

        Returns:
            Date string in YYYY-MM-DD format or None
        """
        import re
        from dateutil import parser as date_parser

        if not text:
            return None

        # Common date patterns
        patterns = [
            r'\d{4}-\d{2}-\d{2}',  # YYYY-MM-DD
            r'\d{4}/\d{2}/\d{2}',  # YYYY/MM/DD
            r'\d{2}/\d{2}/\d{4}',  # DD/MM/YYYY or MM/DD/YYYY
            r'\d{4}年\d{1,2}月\d{1,2}日',  # Chinese format
        ]

        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                try:
                    date_str = match.group(0)
                    # Try to parse with dateutil
                    parsed_date = date_parser.parse(date_str, dayfirst=False)
                    return parsed_date.strftime("%Y-%m-%d")
                except:
                    continue

        return None

    def validate_field(self, field_name: str, value: Any, expected_type: type) -> bool:
        """
        Validate that a field matches expected type

        Args:
            field_name: Name of the field
            value: Value to validate
            expected_type: Expected type

        Returns:
            True if valid, False otherwise
        """
        if value is None:
            return False

        try:
            if expected_type == str:
                return isinstance(value, str) and len(value) > 0
            elif expected_type == float:
                return isinstance(value, (int, float)) and not isinstance(value, bool)
            elif expected_type == int:
                return isinstance(value, int) and not isinstance(value, bool)
            else:
                return isinstance(value, expected_type)
        except:
            return False

    def log_extraction_stats(self):
        """Log extraction statistics"""
        logger.info(
            f"Extraction stats - "
            f"Fields extracted: {self.extraction_stats['fields_extracted']}, "
            f"Fields failed: {self.extraction_stats['fields_failed']}, "
            f"Confidence: {self.extraction_stats['confidence']:.2f}"
        )
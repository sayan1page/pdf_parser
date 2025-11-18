"""
Factory for creating appropriate parsers
"""
from pathlib import Path
from typing import Optional
import logging
import fitz  # PyMuPDF
import pdfplumber

from .base_parser import BaseParser
from .bulk_deal_parser import BulkDealParser
from .board_meeting_parser import BoardMeetingParser
from .shareholding_parser import ShareholdingParser
from .generic_parser import GenericParser
import sys
sys.path.append("..")
from models.schemas import ParsedDocument, DocumentType
from services.openai_service import OpenAIService

logger = logging.getLogger(__name__)


class PDFParserFactory:
    """Factory for creating document-type-specific parsers"""

    def __init__(self, openai_service: Optional[OpenAIService] = None):
        """
        Initialize factory

        Args:
            openai_service: Optional OpenAI service
        """
        self.openai_service = openai_service
        self.parsers = {
            DocumentType.BULK_DEAL: BulkDealParser(openai_service),
            DocumentType.BOARD_MEETING: BoardMeetingParser(openai_service),
            DocumentType.SHAREHOLDING_PATTERN: ShareholdingParser(openai_service),
            DocumentType.UNKNOWN: GenericParser(openai_service),
        }
        logger.info("PDF Parser Factory initialized with all parser types")

    def detect_document_type(self, pdf_path: Path) -> str:
        """
        Detect document type from PDF content

        Args:
            pdf_path: Path to PDF file

        Returns:
            Document type string
        """
        try:
            # Extract text sample
            text_sample = self._extract_text_sample(pdf_path, max_pages=2)

            if not text_sample or len(text_sample.strip()) < 50:
                logger.warning(f"Insufficient text extracted from {pdf_path}")
                return DocumentType.UNKNOWN.value

            # Try AI detection first if available
            if self.openai_service:
                try:
                    doc_type = self.openai_service.detect_document_type(text_sample)
                    if doc_type in [e.value for e in DocumentType]:
                        logger.info(f"AI detected document type: {doc_type}")
                        return doc_type
                except Exception as e:
                    logger.warning(f"AI detection failed: {e}, falling back to keyword-based detection")

            # Fallback to keyword-based detection
            doc_type = self._keyword_based_detection(text_sample)
            logger.info(f"Detected document type: {doc_type}")
            return doc_type

        except Exception as e:
            logger.error(f"Error detecting document type: {e}")
            return DocumentType.UNKNOWN.value

    def _extract_text_sample(self, pdf_path: Path, max_pages: int = 2) -> str:
        """
        Extract text sample from PDF

        Args:
            pdf_path: Path to PDF file
            max_pages: Maximum number of pages to extract

        Returns:
            Extracted text
        """
        try:
            # Try pdfplumber first
            with pdfplumber.open(pdf_path) as pdf:
                text_parts = []
                for page in pdf.pages[:max_pages]:
                    text = page.extract_text()
                    if text:
                        text_parts.append(text)

                if text_parts:
                    return "\n".join(text_parts)
        except Exception as e:
            logger.debug(f"pdfplumber extraction failed: {e}")

        try:
            # Fallback to PyMuPDF
            doc = fitz.open(pdf_path)
            text_parts = []
            for page_num in range(min(max_pages, doc.page_count)):
                text_parts.append(doc[page_num].get_text())
            doc.close()
            return "\n".join(text_parts)
        except Exception as e:
            logger.error(f"PyMuPDF extraction also failed: {e}")
            return ""

    def _keyword_based_detection(self, text: str) -> str:
        """
        Simple keyword-based document type detection

        Args:
            text: Document text

        Returns:
            Document type string
        """
        text_lower = text.lower()

        # Define keywords for each document type (Chinese and English)
        bulk_deal_keywords = [
            '大宗交易', 'bulk deal', 'block deal',
            '买入', '卖出', '成交价', '成交量',
            'buy', 'sell', 'transaction price', 'volume'
        ]

        meeting_keywords = [
            '董事会', 'board meeting', '会议', '决议',
            'resolution', '股东大会', '审议', '表决',
            'meeting notice', 'agenda'
        ]

        shareholding_keywords = [
            '股东', 'shareholding', '持股', '股权',
            '股份变动', 'shareholder', 'ownership',
            '持股比例', 'shareholding pattern'
        ]

        # Count keyword matches with weights
        bulk_score = sum(2 if kw in text_lower else 0 for kw in bulk_deal_keywords)
        meeting_score = sum(2 if kw in text_lower else 0 for kw in meeting_keywords)
        shareholding_score = sum(2 if kw in text_lower else 0 for kw in shareholding_keywords)

        # Check for table presence (bulk deals and shareholding patterns often have tables)
        has_tables = any(keyword in text_lower for keyword in ['┼', '─', '│', 'table'])

        if has_tables:
            bulk_score += 1
            shareholding_score += 1

        scores = {
            DocumentType.BULK_DEAL.value: bulk_score,
            DocumentType.BOARD_MEETING.value: meeting_score,
            DocumentType.SHAREHOLDING_PATTERN.value: shareholding_score
        }

        logger.debug(f"Document type scores: {scores}")

        max_score = max(scores.values())
        if max_score >= 1:  # Require at least 2 points to classify
            detected_type = max(scores, key=scores.get)
            logger.info(f"Keyword-based detection: {detected_type} (score: {max_score})")
            return detected_type

        logger.info("Could not confidently detect document type, defaulting to UNKNOWN")
        return DocumentType.UNKNOWN.value

    def parse_document(self, pdf_path: Path, source_url: str) -> Optional[ParsedDocument]:
        """
        Parse PDF document with appropriate parser

        Args:
            pdf_path: Path to PDF file
            source_url: Original source URL

        Returns:
            Parsed document or None if parsing fails
        """
        try:
            if not pdf_path.exists():
                logger.error(f"PDF file not found: {pdf_path}")
                return None

            # Detect document type
            doc_type_str = self.detect_document_type(pdf_path)

            # Convert string to DocumentType enum
            try:
                doc_type = DocumentType(doc_type_str)
            except ValueError:
                logger.warning(f"Invalid document type: {doc_type_str}, using UNKNOWN")
                doc_type = DocumentType.UNKNOWN

            # Get appropriate parser
            parser = self.parsers.get(doc_type)

            if not parser:
                logger.warning(f"No parser found for {doc_type}, using generic parser")
                parser = self.parsers[DocumentType.UNKNOWN]

            logger.info(f"Using {parser.__class__.__name__} for {doc_type}")

            # Parse the document
            parsed_doc = parser.parse(pdf_path, source_url)

            if parsed_doc:
                logger.info(f"Successfully parsed document as {parsed_doc.doc_type}")
                return parsed_doc
            else:
                logger.error("Parser returned None")
                return None

        except Exception as e:
            logger.error(f"Error parsing document {pdf_path}: {e}")
            logger.exception(e)

            # Try generic parser as last resort
            try:
                logger.info("Attempting generic parser as fallback")
                generic_parser = self.parsers[DocumentType.UNKNOWN]
                return generic_parser.parse(pdf_path, source_url)
            except Exception as e2:
                logger.error(f"Generic parser also failed: {e2}")
                return None

    def get_parser_for_type(self, doc_type: DocumentType) -> Optional[BaseParser]:
        """
        Get parser instance for specific document type

        Args:
            doc_type: Document type

        Returns:
            Parser instance or None
        """
        return self.parsers.get(doc_type)

    def add_custom_parser(self, doc_type: DocumentType, parser: BaseParser) -> None:
        """
        Add or replace parser for a document type

        Args:
            doc_type: Document type
            parser: Parser instance
        """
        self.parsers[doc_type] = parser
        logger.info(f"Added custom parser for {doc_type}")
"""
Parser for board meeting documents
"""
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime
import logging
import re

from .base_parser import BaseParser
import sys
sys.path.append("..")
from models.schemas import (
    BoardMeetingDocument,
    BoardMeetingDetails,
    BoardMeetingMetadata,
    Resolution,
    DocumentType,
    DataQuality
)
from services.openai_service import OpenAIService

logger = logging.getLogger(__name__)


class BoardMeetingParser(BaseParser):
    """Parser for board meeting announcement documents"""

    def __init__(self, openai_service: Optional[OpenAIService] = None):
        super().__init__(openai_service)

    def get_document_type(self) -> DocumentType:
        return DocumentType.BOARD_MEETING

    def parse(self, pdf_path: Path, source_url: str) -> BoardMeetingDocument:
        """
        Parse board meeting document

        Args:
            pdf_path: Path to PDF file
            source_url: Original source URL

        Returns:
            Parsed BoardMeetingDocument
        """
        logger.info(f"Parsing board meeting document: {pdf_path}")

        # Extract text
        text = self.extract_text_from_pdf(pdf_path)

        # Parse metadata and details
        metadata = self._parse_metadata(text)
        details = self._parse_details(text)

        # Use
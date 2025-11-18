"""
Generic parser for unknown document types
"""
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime
import logging
import sys
sys.path.append("..")
from .base_parser import BaseParser
from models.schemas import (
    GenericDocument,
    BaseMetadata,
    DocumentType,
    DataQuality
)
from services.openai_service import OpenAIService

logger = logging.getLogger(__name__)


class GenericParser(BaseParser):
    """Generic parser for documents that don't fit other categories"""

    def __init__(self, openai_service: Optional[OpenAIService] = None):
        super().__init__(openai_service)

    def get_document_type(self) -> DocumentType:
        return DocumentType.UNKNOWN

    def parse(self, pdf_path: Path, source_url: str) -> GenericDocument:
        """
        Parse document with generic extraction

        Args:
            pdf_path: Path to PDF file
            source_url: Original source URL

        Returns:
            Parsed GenericDocument
        """
        logger.info(f"Parsing document with generic parser: {pdf_path}")

        # Extract text
        text = self.extract_text_from_pdf(pdf_path)

        # Extract tables
        tables = self.extract_tables_from_pdf(pdf_path)

        # Basic metadata
        metadata = BaseMetadata(
            language='zh-CN',
            extraction_method='generic'
        )

        # Store content
        content = {
            'text_length': len(text) if text else 0,
            'table_count': len(tables) if tables else 0,
            'has_text': bool(text and len(text) > 100),
            'has_tables': bool(tables)
        }

        # Try AI extraction if available
        if self.openai_service and text:
            try:
                ai_data = self.extract_with_ai_fallback(
                    text,
                    DocumentType.UNKNOWN.value,
                    None
                )
                content['ai_extracted_data'] = ai_data
            except Exception as e:
                logger.warning(f"AI extraction failed: {e}")

        # Store table data
        if tables:
            content['tables'] = [
                {'rows': len(table), 'cols': len(table[0]) if table else 0}
                for table in tables[:5]  # Store info about first 5 tables
            ]

        # Calculate quality
        warnings = ["Document type could not be determined"]
        extracted_fields = 1 if text else 0
        quality = self.calculate_quality_score(3, extracted_fields, warnings)

        return GenericDocument(
            doc_type=DocumentType.UNKNOWN,
            source_url=source_url,
            extraction_timestamp=datetime.utcnow(),
            metadata=metadata,
            content=content,
            data_quality=quality,
            raw_text=text[:5000] if text else None
        )
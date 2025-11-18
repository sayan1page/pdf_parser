"""
Parser for bulk deal documents
"""
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime
import logging
import re
import sys
sys.path.append("..")
from .base_parser import BaseParser
from models.schemas import (
    BulkDealDocument,
    BulkDealRecord,
    BulkDealMetadata,
    DocumentType,
    DataQuality
)
from services.openai_service import OpenAIService

logger = logging.getLogger(__name__)


class BulkDealParser(BaseParser):
    """Parser for bulk deal transaction documents"""

    def __init__(self, openai_service: Optional[OpenAIService] = None):
        super().__init__(openai_service)
        self.required_fields = [
            'security_name', 'security_code', 'client_name',
            'transaction_type', 'quantity', 'price'
        ]

    def get_document_type(self) -> DocumentType:
        return DocumentType.BULK_DEAL

    def parse(self, pdf_path: Path, source_url: str) -> BulkDealDocument:
        """
        Parse bulk deal document

        Args:
            pdf_path: Path to PDF file
            source_url: Original source URL

        Returns:
            Parsed BulkDealDocument
        """
        logger.info(f"Parsing bulk deal document: {pdf_path}")

        # Extract text
        text = self.extract_text_from_pdf(pdf_path)

        # Extract tables
        tables = self.extract_tables_from_pdf(pdf_path)

        # Parse metadata
        metadata = self._parse_metadata(text)

        # Parse records from tables
        records = []
        warnings = []

        if tables:
            logger.info(f"Processing {len(tables)} tables")
            for table in tables:
                table_records = self._parse_table(table)
                records.extend(table_records)

        # If no records found, try AI extraction
        if not records and self.openai_service:
            logger.info("No records from tables, trying AI extraction")
            ai_data = self.extract_with_ai_fallback(text, DocumentType.BULK_DEAL.value)

            if ai_data.get('records'):
                records = [
                    self._dict_to_record(rec)
                    for rec in ai_data['records']
                ]

            if ai_data.get('metadata'):
                metadata = self._merge_metadata(metadata, ai_data['metadata'])

        # Validate records
        valid_records = []
        for record in records:
            if self._validate_record(record):
                valid_records.append(record)
            else:
                warnings.append(f"Invalid record skipped: {record}")

        # Calculate quality score
        total_fields = len(valid_records) * len(self.required_fields)
        extracted_fields = sum(
            1 for rec in valid_records
            for field in self.required_fields
            if getattr(rec, field, None) is not None
        )

        quality = self.calculate_quality_score(total_fields, extracted_fields, warnings)

        self.log_extraction_stats()

        return BulkDealDocument(
            doc_type=DocumentType.BULK_DEAL,
            source_url=source_url,
            extraction_timestamp=datetime.utcnow(),
            metadata=metadata,
            records=valid_records,
            data_quality=quality,
            raw_text=text[:5000] if text else None  # Store sample for debugging
        )

    def _parse_metadata(self, text: str) -> BulkDealMetadata:
        """Parse metadata from document text"""
        metadata = BulkDealMetadata()

        # Extract exchange
        if '上海' in text or 'Shanghai' in text or 'SSE' in text:
            metadata.exchange = 'SSE'
        elif '深圳' in text or 'Shenzhen' in text or 'SZSE' in text:
            metadata.exchange = 'SZSE'

        # Extract date
        date_str = self.extract_date_from_text(text)
        if date_str:
            try:
                from datetime import datetime
                metadata.report_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            except:
                pass

        # Currency is typically CNY for Chinese exchanges
        metadata.currency = 'CNY'
        metadata.language = 'zh-CN'

        return metadata

    def _parse_table(self, table: List[List[str]]) -> List[BulkDealRecord]:
        """Parse records from table data"""
        if not table or len(table) < 2:
            return []

        records = []

        # Try to identify header row
        header_row = table[0]
        header_map = self._map_headers(header_row)

        # Parse data rows
        for row in table[1:]:
            if not row or all(not cell for cell in row):
                continue

            record = self._parse_row(row, header_map)
            if record:
                records.append(record)
                self.extraction_stats["fields_extracted"] += len([
                    f for f in self.required_fields
                    if getattr(record, f, None) is not None
                ])

        return records

    def _map_headers(self, header_row: List[str]) -> Dict[str, int]:
        """Map header names to column indices"""
        header_map = {}

        # Common header patterns (Chinese and English)
        patterns = {
            'security_name': ['证券简称', '股票名称', 'security name', 'stock name'],
            'security_code': ['证券代码', '股票代码', 'security code', 'stock code'],
            'client_name': ['客户名称', '买方', '卖方', 'client', 'buyer', 'seller'],
            'transaction_type': ['交易类型', '买卖方向', 'type', 'direction'],
            'quantity': ['成交量', '数量', 'quantity', 'volume', '股'],
            'price': ['成交价', '价格', 'price', '元'],
            'transaction_date': ['日期', '交易日期', 'date', 'transaction date']
        }

        for idx, header in enumerate(header_row):
            if not header:
                continue

            header_lower = header.lower().strip()

            for field, keywords in patterns.items():
                if any(kw in header_lower for kw in keywords):
                    header_map[field] = idx
                    break

        return header_map

    def _parse_row(self, row: List[str], header_map: Dict[str, int]) -> Optional[BulkDealRecord]:
        """Parse a single data row"""
        try:
            record = BulkDealRecord()

            # Extract fields based on header map
            for field, idx in header_map.items():
                if idx < len(row):
                    value = row[idx]

                    if field == 'security_name':
                        record.security_name = self.clean_text(value)
                    elif field == 'security_code':
                        record.security_code = self.clean_text(value)
                    elif field == 'client_name':
                        record.client_name = self.clean_text(value)
                    elif field == 'transaction_type':
                        record.transaction_type = self._parse_transaction_type(value)
                    elif field == 'quantity':
                        record.quantity = self.parse_number(value)
                    elif field == 'price':
                        record.price = self.parse_number(value)
                    elif field == 'transaction_date':
                        date_str = self.extract_date_from_text(value)
                        if date_str:
                            from datetime import datetime
                            record.transaction_date = datetime.strptime(date_str, "%Y-%m-%d").date()

            return record

        except Exception as e:
            logger.warning(f"Error parsing row: {e}")
            self.extraction_stats["fields_failed"] += 1
            return None

    def _parse_transaction_type(self, value: str) -> Optional[str]:
        """Parse transaction type from text"""
        if not value:
            return None

        value_lower = value.lower().strip()

        if any(kw in value_lower for kw in ['买入', 'buy', '买']):
            return 'BUY'
        elif any(kw in value_lower for kw in ['卖出', 'sell', '卖']):
            return 'SELL'

        return None

    def _validate_record(self, record: BulkDealRecord) -> bool:
        """Validate bulk deal record"""
        # At minimum, should have security name or code and quantity
        has_security = record.security_name or record.security_code
        has_quantity = record.quantity is not None and record.quantity > 0

        return has_security and has_quantity

    def _dict_to_record(self, data: Dict[str, Any]) -> BulkDealRecord:
        """Convert dictionary to BulkDealRecord"""
        return BulkDealRecord(**data)

    def _merge_metadata(self, primary: BulkDealMetadata, secondary: Dict[str, Any]) -> BulkDealMetadata:
        """Merge metadata from AI with primary metadata"""
        for key, value in secondary.items():
            if value and not getattr(primary, key, None):
                try:
                    setattr(primary, key, value)
                except:
                    pass

        return primary
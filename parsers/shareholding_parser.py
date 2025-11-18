"""
Parser for shareholding pattern documents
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
    ShareholdingDocument,
    ShareholdingRecord,
    ShareholdingMetadata,
    DocumentType,
    DataQuality
)
from services.openai_service import OpenAIService

logger = logging.getLogger(__name__)


class ShareholdingParser(BaseParser):
    """Parser for shareholding pattern documents"""

    def __init__(self, openai_service: Optional[OpenAIService] = None):
        super().__init__(openai_service)
        self.required_fields = ['shareholder_name', 'shares_held']

    def get_document_type(self) -> DocumentType:
        return DocumentType.SHAREHOLDING_PATTERN

    def parse(self, pdf_path: Path, source_url: str) -> ShareholdingDocument:
        """
        Parse shareholding pattern document

        Args:
            pdf_path: Path to PDF file
            source_url: Original source URL

        Returns:
            Parsed ShareholdingDocument
        """
        logger.info(f"Parsing shareholding document: {pdf_path}")

        # Extract text and tables
        text = self.extract_text_from_pdf(pdf_path)
        tables = self.extract_tables_from_pdf(pdf_path)

        # Parse metadata
        metadata = self._parse_metadata(text)

        # Parse records from tables
        records = []
        warnings = []

        if tables:
            logger.info(f"Processing {len(tables)} tables for shareholding data")
            for table in tables:
                table_records = self._parse_table(table)
                records.extend(table_records)

        # Use AI if no records found or enhance existing records
        if self.openai_service:
            try:
                if not records:
                    logger.info("No records from tables, trying AI extraction")
                    ai_data = self.extract_with_ai_fallback(
                        text,
                        DocumentType.SHAREHOLDING_PATTERN.value
                    )

                    if ai_data.get('records'):
                        records = [
                            self._dict_to_record(rec)
                            for rec in ai_data['records']
                        ]

                    if ai_data.get('metadata'):
                        metadata = self._merge_metadata(metadata, ai_data['metadata'])
            except Exception as e:
                logger.warning(f"AI extraction failed: {e}")

        # Validate and filter records
        valid_records = []
        for record in records:
            if self._validate_record(record):
                valid_records.append(record)
            else:
                warnings.append(f"Invalid shareholding record skipped: {record.shareholder_name}")

        # Calculate total shares if not set
        if valid_records and not metadata.total_shares:
            metadata.total_shares = sum(
                rec.shares_held for rec in valid_records
                if rec.shares_held is not None
            )

        # Calculate quality score
        total_fields = len(valid_records) * len(self.required_fields)
        extracted_fields = sum(
            1 for rec in valid_records
            for field in self.required_fields
            if getattr(rec, field, None) is not None
        )

        if not valid_records:
            warnings.append("No shareholding records extracted")

        quality = self.calculate_quality_score(total_fields, extracted_fields, warnings)

        self.log_extraction_stats()

        return ShareholdingDocument(
            doc_type=DocumentType.SHAREHOLDING_PATTERN,
            source_url=source_url,
            extraction_timestamp=datetime.utcnow(),
            metadata=metadata,
            records=valid_records,
            data_quality=quality,
            raw_text=text[:5000] if text else None
        )

    def _parse_metadata(self, text: str) -> ShareholdingMetadata:
        """Parse metadata from text"""
        metadata = ShareholdingMetadata()

        # Extract company name
        company_patterns = [
            r'(?:公司名称|Company)[：:]\s*([^\n]+)',
            r'([^，。\n]+(?:股份)?有限公司)',
            r'([^，。\n]+(?:Corporation|Ltd|Limited))'
        ]

        for pattern in company_patterns:
            match = re.search(pattern, text)
            if match:
                metadata.company = self.clean_text(match.group(1))
                break

        # Extract company code
        code_patterns = [
            r'(?:证券代码|Stock Code|代码)[：:]\s*(\d{6})',
            r'$(\d{6})$'
        ]

        for pattern in code_patterns:
            match = re.search(pattern, text)
            if match:
                metadata.company_code = match.group(1)
                break

        # Extract reporting period
        period_patterns = [
            r'(\d{4}年\d{1,2}月\d{1,2}日)',
            r'(\d{4}-\d{2}-\d{2})',
            r'(?:截至|As of|报告期)[：:]\s*([^\n]+)'
        ]

        for pattern in period_patterns:
            match = re.search(pattern, text)
            if match:
                metadata.reporting_period = self.clean_text(match.group(1))
                break

        # Extract report date
        date_str = self.extract_date_from_text(text)
        if date_str:
            try:
                metadata.report_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            except:
                pass

        # Extract total shares
        total_shares_patterns = [
            r'(?:总股本|Total Shares)[：:]\s*([\d,]+)',
            r'(?:股份总数)[：:]\s*([\d,]+)'
        ]

        for pattern in total_shares_patterns:
            match = re.search(pattern, text)
            if match:
                metadata.total_shares = self.parse_number(match.group(1))
                break

        # Extract exchange
        if '上海' in text or 'Shanghai' in text or 'SSE' in text:
            metadata.exchange = 'SSE'
        elif '深圳' in text or 'Shenzhen' in text or 'SZSE' in text:
            metadata.exchange = 'SZSE'

        metadata.language = 'zh-CN'

        return metadata

    def _parse_table(self, table: List[List[str]]) -> List[ShareholdingRecord]:
        """Parse shareholding records from table"""
        if not table or len(table) < 2:
            return []

        records = []

        # Identify header row
        header_row = table[0]
        header_map = self._map_headers(header_row)

        if not header_map:
            logger.warning("Could not map table headers to shareholding fields")
            return []

        # Parse data rows
        for row in table[1:]:
            if not row or all(not cell for cell in row):
                continue

            # Skip summary/total rows
            row_text = ' '.join(str(cell) for cell in row).lower()
            if any(keyword in row_text for keyword in ['合计', 'total', '小计', 'subtotal']):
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

        # Header patterns (Chinese and English)
        patterns = {
            'shareholder_name': ['股东名称', '股东', 'shareholder', 'name', '持股人'],
            'shareholder_type': ['股东性质', '类型', 'type', 'category'],
            'shares_held': ['持股数', '股份数量', '持股数量', 'shares held', 'number of shares', '股数', '股'],
            'percentage': ['持股比例', '比例', 'percentage', '%', '占比'],
            'change_in_holding': ['变动', '增减', 'change', 'variation']
        }

        for idx, header in enumerate(header_row):
            if not header:
                continue

            header_lower = str(header).lower().strip()

            for field, keywords in patterns.items():
                if any(kw in header_lower for kw in keywords):
                    if field not in header_map:  # Avoid duplicate mappings
                        header_map[field] = idx
                    break

        logger.debug(f"Header mapping: {header_map}")
        return header_map

    def _parse_row(self, row: List[str], header_map: Dict[str, int]) -> Optional[ShareholdingRecord]:
        """Parse a single shareholding record row"""
        try:
            record = ShareholdingRecord()

            # Extract fields based on header map
            for field, idx in header_map.items():
                if idx >= len(row):
                    continue

                value = row[idx]

                if field == 'shareholder_name':
                    record.shareholder_name = self.clean_text(value)

                elif field == 'shareholder_type':
                    record.shareholder_type = self._parse_shareholder_type(value)

                elif field == 'shares_held':
                    record.shares_held = self.parse_number(value)

                elif field == 'percentage':
                    record.percentage = self.parse_number(value)
                    # Convert to decimal if it's a percentage
                    if record.percentage and record.percentage > 1:
                        record.percentage = record.percentage / 100

                elif field == 'change_in_holding':
                    record.change_in_holding = self.parse_number(value)

            return record

        except Exception as e:
            logger.warning(f"Error parsing shareholding row: {e}")
            self.extraction_stats["fields_failed"] += 1
            return None

    def _parse_shareholder_type(self, value: str) -> Optional[str]:
        """Parse and standardize shareholder type"""
        if not value:
            return None

        value_lower = str(value).lower().strip()

        # Map to standard types
        if any(kw in value_lower for kw in ['发起人', '控股', 'promoter', 'founder', 'controlling']):
            return 'Promoter'
        elif any(kw in value_lower for kw in ['机构', 'institution', 'fund', '基金']):
            return 'Institution'
        elif any(kw in value_lower for kw in ['个人', 'individual', 'personal']):
            return 'Individual'
        elif any(kw in value_lower for kw in ['公众', 'public', '流通']):
            return 'Public'
        elif any(kw in value_lower for kw in ['国有', 'state', 'government']):
            return 'State'
        else:
            return self.clean_text(value)

    def _validate_record(self, record: ShareholdingRecord) -> bool:
        """Validate shareholding record"""
        # Must have shareholder name
        if not record.shareholder_name:
            return False

        # Should have either shares held or percentage
        has_shares = record.shares_held is not None and record.shares_held >= 0
        has_percentage = record.percentage is not None and record.percentage >= 0

        return has_shares or has_percentage

    def _dict_to_record(self, data: Dict[str, Any]) -> ShareholdingRecord:
        """Convert dictionary to ShareholdingRecord"""
        try:
            return ShareholdingRecord(**data)
        except Exception as e:
            logger.warning(f"Error converting dict to ShareholdingRecord: {e}")
            # Create record with available fields
            record = ShareholdingRecord()
            for key, value in data.items():
                if hasattr(record, key):
                    try:
                        setattr(record, key, value)
                    except:
                        pass
            return record

    def _merge_metadata(self, primary: ShareholdingMetadata, secondary: Dict[str, Any]) -> ShareholdingMetadata:
        """Merge AI metadata with primary metadata"""
        for key, value in secondary.items():
            if value and not getattr(primary, key, None):
                try:
                    if key == 'report_date' and isinstance(value, str):
                        # Parse date string
                        from datetime import datetime
                        primary.report_date = datetime.strptime(value, "%Y-%m-%d").date()
                    else:
                        setattr(primary, key, value)
                except Exception as e:
                    logger.debug(f"Could not set metadata field {key}: {e}")

        return primary
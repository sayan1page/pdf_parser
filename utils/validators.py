"""
Data validation utilities
"""
from typing import Any, List, Dict, Optional
import logging
from datetime import date, datetime
from pydantic import ValidationError
import sys
sys.path.append("..")
from models.schemas import (
    ParsedDocument,
    BulkDealDocument,
    BoardMeetingDocument,
    ShareholdingDocument,
    GenericDocument,
    DocumentType
)

logger = logging.getLogger(__name__)


class ValidationResult:
    """Result of validation"""

    def __init__(self):
        self.is_valid = True
        self.errors: List[str] = []
        self.warnings: List[str] = []

    def add_error(self, message: str):
        """Add validation error"""
        self.errors.append(message)
        self.is_valid = False

    def add_warning(self, message: str):
        """Add validation warning"""
        self.warnings.append(message)

    def __str__(self):
        lines = []
        if self.errors:
            lines.append(f"Errors ({len(self.errors)}):")
            for error in self.errors:
                lines.append(f"  - {error}")

        if self.warnings:
            lines.append(f"Warnings ({len(self.warnings)}):")
            for warning in self.warnings:
                lines.append(f"  - {warning}")

        if self.is_valid and not self.warnings:
            lines.append("Validation passed with no issues")

        return "\n".join(lines)


def validate_output(parsed_doc: Any) -> ValidationResult:
    """
    Validate parsed document output

    Args:
        parsed_doc: Parsed document object

    Returns:
        ValidationResult object
    """
    result = ValidationResult()

    if parsed_doc is None:
        result.add_error("Document is None")
        return result

    # Check if it's a valid ParsedDocument type
    if not isinstance(parsed_doc, (
            BulkDealDocument,
            BoardMeetingDocument,
            ShareholdingDocument,
            GenericDocument
    )):
        result.add_error(f"Invalid document type: {type(parsed_doc)}")
        return result

    # Validate common fields
    _validate_common_fields(parsed_doc, result)

    # Validate type-specific fields
    if isinstance(parsed_doc, BulkDealDocument):
        _validate_bulk_deal(parsed_doc, result)
    elif isinstance(parsed_doc, BoardMeetingDocument):
        _validate_board_meeting(parsed_doc, result)
    elif isinstance(parsed_doc, ShareholdingDocument):
        _validate_shareholding(parsed_doc, result)
    elif isinstance(parsed_doc, GenericDocument):
        _validate_generic(parsed_doc, result)

    return result


def _validate_common_fields(doc: ParsedDocument, result: ValidationResult):
    """Validate fields common to all documents"""

    # Source URL
    if not doc.source_url:
        result.add_error("source_url is missing")
    elif not doc.source_url.startswith(('http://', 'https://')):
        result.add_warning(f"source_url may be invalid: {doc.source_url}")

    # Document type
    if not doc.doc_type:
        result.add_error("doc_type is missing")
    elif doc.doc_type not in [e.value for e in DocumentType]:
        result.add_error(f"Invalid doc_type: {doc.doc_type}")

    # Extraction timestamp
    if not doc.extraction_timestamp:
        result.add_error("extraction_timestamp is missing")
    elif not isinstance(doc.extraction_timestamp, datetime):
        result.add_error(f"extraction_timestamp is not a datetime: {type(doc.extraction_timestamp)}")

    # Metadata
    if not doc.metadata:
        result.add_error("metadata is missing")
    else:
        if hasattr(doc.metadata, 'language') and not doc.metadata.language:
            result.add_warning("metadata.language is not set")

    # Data quality
    if not doc.data_quality:
        result.add_error("data_quality is missing")
    else:
        if not isinstance(doc.data_quality.completeness_score, (int, float)):
            result.add_error("data_quality.completeness_score is not a number")
        elif doc.data_quality.completeness_score < 0 or doc.data_quality.completeness_score > 1:
            result.add_error(f"data_quality.completeness_score out of range: {doc.data_quality.completeness_score}")

        if doc.data_quality.completeness_score < 0.5:
            result.add_warning(f"Low completeness score: {doc.data_quality.completeness_score}")


def _validate_bulk_deal(doc: BulkDealDocument, result: ValidationResult):
    """Validate bulk deal specific fields"""

    # Check records
    if not doc.records:
        result.add_warning("No bulk deal records found")
        return

    if len(doc.records) == 0:
        result.add_warning("Empty records list")
        return

    # Validate each record
    for i, record in enumerate(doc.records):
        # Security information
        if not record.security_name and not record.security_code:
            result.add_error(f"Record {i}: Missing both security_name and security_code")

        # Transaction details
        if record.quantity is not None:
            if not isinstance(record.quantity, (int, float)):
                result.add_error(f"Record {i}: quantity is not a number")
            elif record.quantity <= 0:
                result.add_error(f"Record {i}: quantity must be positive")

        if record.price is not None:
            if not isinstance(record.price, (int, float)):
                result.add_error(f"Record {i}: price is not a number")
            elif record.price <= 0:
                result.add_error(f"Record {i}: price must be positive")

        if record.value is not None:
            if not isinstance(record.value, (int, float)):
                result.add_error(f"Record {i}: value is not a number")
            elif record.value <= 0:
                result.add_error(f"Record {i}: value must be positive")

        # Transaction type
        if record.transaction_type and record.transaction_type not in ['BUY', 'SELL']:
            result.add_error(f"Record {i}: Invalid transaction_type: {record.transaction_type}")

        # Date validation
        if record.transaction_date and not isinstance(record.transaction_date, date):
            result.add_error(f"Record {i}: transaction_date is not a date")

    # Metadata validation
    if doc.metadata.currency and doc.metadata.currency not in ['CNY', 'USD', 'HKD', 'EUR', 'GBP', 'JPY']:
        result.add_warning(f"Unusual currency: {doc.metadata.currency}")

    if doc.metadata.total_records and doc.metadata.total_records != len(doc.records):
        result.add_warning(
            f"Metadata total_records ({doc.metadata.total_records}) "
            f"doesn't match actual records ({len(doc.records)})"
        )


def _validate_board_meeting(doc: BoardMeetingDocument, result: ValidationResult):
    """Validate board meeting specific fields"""

    # Metadata validation
    if not doc.metadata.company and not doc.metadata.company_code:
        result.add_error("Missing both company and company_code in metadata")

    if doc.metadata.company_code:
        if not doc.metadata.company_code.isdigit() or len(doc.metadata.company_code) != 6:
            result.add_warning(f"company_code format may be invalid: {doc.metadata.company_code}")

    # Details validation
    if not doc.details:
        result.add_error("Meeting details are missing")
        return

    # Meeting date
    if not doc.details.meeting_date:
        result.add_warning("Meeting date not found")
    elif not isinstance(doc.details.meeting_date, date):
        result.add_error(f"meeting_date is not a date: {type(doc.details.meeting_date)}")

    # Meeting type
    if not doc.details.meeting_type:
        result.add_warning("Meeting type not specified")

    # Purpose
    if not doc.details.purpose:
        result.add_warning("Meeting purpose not found")
    elif len(doc.details.purpose) < 10:
        result.add_warning("Meeting purpose seems too short")

    # Resolutions
    if doc.details.resolutions:
        for i, resolution in enumerate(doc.details.resolutions):
            if not resolution.description:
                result.add_warning(f"Resolution {i}: Missing description")

            if resolution.status and resolution.status not in [
                'Proposed', 'Approved', 'Rejected', 'Pending', 'Withdrawn'
            ]:
                result.add_warning(f"Resolution {i}: Unusual status: {resolution.status}")


def _validate_shareholding(doc: ShareholdingDocument, result: ValidationResult):
    """Validate shareholding pattern specific fields"""

    # Check records
    if not doc.records:
        result.add_warning("No shareholding records found")
        return

    if len(doc.records) == 0:
        result.add_warning("Empty records list")
        return

    # Validate each record
    total_percentage = 0.0

    for i, record in enumerate(doc.records):
        # Shareholder name
        if not record.shareholder_name:
            result.add_error(f"Record {i}: Missing shareholder_name")

        # Shares held
        if record.shares_held is not None:
            if not isinstance(record.shares_held, (int, float)):
                result.add_error(f"Record {i}: shares_held is not a number")
            elif record.shares_held < 0:
                result.add_error(f"Record {i}: shares_held cannot be negative")

        # Percentage
        if record.percentage is not None:
            if not isinstance(record.percentage, (int, float)):
                result.add_error(f"Record {i}: percentage is not a number")
            elif record.percentage < 0 or record.percentage > 1:
                result.add_error(f"Record {i}: percentage out of range: {record.percentage}")
            else:
                total_percentage += record.percentage

        # Shareholder type
        if record.shareholder_type:
            valid_types = ['Promoter', 'Institution', 'Individual', 'Public', 'State']
            # Allow other types but warn
            if record.shareholder_type not in valid_types:
                result.add_warning(f"Record {i}: Unusual shareholder_type: {record.shareholder_type}")

    # Check if percentages add up (allow some tolerance)
    if total_percentage > 0:
        if total_percentage > 1.1:
            result.add_warning(f"Total shareholding percentage exceeds 100%: {total_percentage * 100:.2f}%")
        elif 0.5 < total_percentage < 0.95:
            result.add_warning(f"Total shareholding percentage seems incomplete: {total_percentage * 100:.2f}%")

    # Metadata validation
    if doc.metadata.total_shares:
        if not isinstance(doc.metadata.total_shares, (int, float)):
            result.add_error("metadata.total_shares is not a number")
        elif doc.metadata.total_shares <= 0:
            result.add_error("metadata.total_shares must be positive")

    if not doc.metadata.company and not doc.metadata.company_code:
        result.add_warning("Missing both company and company_code in metadata")


def _validate_generic(doc: GenericDocument, result: ValidationResult):
    """Validate generic document"""

    if not doc.content:
        result.add_warning("Generic document has no content")

    if isinstance(doc.content, dict):
        if not doc.content.get('has_text') and not doc.content.get('has_tables'):
            result.add_warning("Document appears to have neither text nor tables")


def validate_json_structure(data: Dict[str, Any]) -> ValidationResult:
    """
    Validate JSON structure without parsing into Pydantic models

    Args:
        data: Dictionary representing parsed document

    Returns:
        ValidationResult object
    """
    result = ValidationResult()

    # Check required top-level fields
    required_fields = ['doc_type', 'source_url', 'metadata', 'data_quality']

    for field in required_fields:
        if field not in data:
            result.add_error(f"Missing required field: {field}")

    # Validate doc_type
    if 'doc_type' in data:
        if data['doc_type'] not in [e.value for e in DocumentType]:
            result.add_error(f"Invalid doc_type: {data['doc_type']}")

    # Validate structure based on type
    if data.get('doc_type') == 'bulk_deal':
        if 'records' not in data:
            result.add_error("bulk_deal document missing 'records' field")

    elif data.get('doc_type') == 'board_meeting':
        if 'details' not in data:
            result.add_error("board_meeting document missing 'details' field")

    elif data.get('doc_type') == 'shareholding_pattern':
        if 'records' not in data:
            result.add_error("shareholding_pattern document missing 'records' field")

    return result


def validate_batch_output(documents: List[ParsedDocument]) -> Dict[str, Any]:
    """
    Validate multiple documents and return summary

    Args:
        documents: List of parsed documents

    Returns:
        Dictionary with validation summary
    """
    summary = {
        'total_documents': len(documents),
        'valid_documents': 0,
        'documents_with_warnings': 0,
        'invalid_documents': 0,
        'errors': [],
        'warnings': []
    }

    for i, doc in enumerate(documents):
        result = validate_output(doc)

        if result.is_valid:
            summary['valid_documents'] += 1
        else:
            summary['invalid_documents'] += 1
            summary['errors'].extend([f"Doc {i}: {e}" for e in result.errors])

        if result.warnings:
            summary['documents_with_warnings'] += 1
            summary['warnings'].extend([f"Doc {i}: {w}" for w in result.warnings])

    return summary


def quick_validate(parsed_doc: ParsedDocument) -> bool:
    """
    Quick validation - returns True if document is valid, False otherwise

    Args:
        parsed_doc: Parsed document

    Returns:
        True if valid, False otherwise
    """
    result = validate_output(parsed_doc)
    return result.is_valid
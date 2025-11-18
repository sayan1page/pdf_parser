"""
Data schemas for parsed documents
"""
from typing import List, Optional, Dict, Any, Literal
from pydantic import BaseModel, Field, HttpUrl, validator
from datetime import datetime, date
from enum import Enum


class DocumentType(str, Enum):
    """Document type enumeration"""
    BULK_DEAL = "bulk_deal"
    BOARD_MEETING = "board_meeting"
    SHAREHOLDING_PATTERN = "shareholding_pattern"
    UNKNOWN = "unknown"


class DataQuality(BaseModel):
    """Data quality metrics"""
    completeness_score: float = Field(ge=0.0, le=1.0)
    validation_warnings: List[str] = Field(default_factory=list)
    extraction_confidence: Optional[float] = Field(None, ge=0.0, le=1.0)


class BaseMetadata(BaseModel):
    """Base metadata for all documents"""
    exchange: Optional[str] = None
    language: str = "zh-CN"
    report_date: Optional[date] = None
    extraction_method: str = "hybrid"  # hybrid, table, text, ai


class BulkDealRecord(BaseModel):
    """Single bulk deal transaction record"""
    security_name: Optional[str] = None
    security_code: Optional[str] = None
    client_name: Optional[str] = None
    transaction_type: Optional[Literal["BUY", "SELL"]] = None
    quantity: Optional[float] = None
    price: Optional[float] = None
    value: Optional[float] = None
    transaction_date: Optional[date] = None

    @validator('value', always=True)
    def calculate_value(cls, v, values):
        """Calculate value if missing"""
        if v is None and values.get('quantity') and values.get('price'):
            return values['quantity'] * values['price']
        return v


class BulkDealMetadata(BaseMetadata):
    """Metadata specific to bulk deal reports"""
    currency: str = "CNY"
    total_records: Optional[int] = None


class BulkDealDocument(BaseModel):
    """Complete bulk deal document structure"""
    doc_type: Literal[DocumentType.BULK_DEAL] = DocumentType.BULK_DEAL
    source_url: str
    extraction_timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: BulkDealMetadata
    records: List[BulkDealRecord] = Field(default_factory=list)
    data_quality: DataQuality
    raw_text: Optional[str] = None  # For debugging


class Resolution(BaseModel):
    """Board meeting resolution"""
    resolution_number: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None


class BoardMeetingDetails(BaseModel):
    """Board meeting specific details"""
    meeting_date: Optional[date] = None
    meeting_type: Optional[str] = None
    purpose: Optional[str] = None
    venue: Optional[str] = None
    resolutions: List[Resolution] = Field(default_factory=list)
    attendees: List[str] = Field(default_factory=list)


class BoardMeetingMetadata(BaseMetadata):
    """Metadata for board meeting announcements"""
    company: Optional[str] = None
    company_code: Optional[str] = None
    announcement_date: Optional[date] = None


class BoardMeetingDocument(BaseModel):
    """Complete board meeting document structure"""
    doc_type: Literal[DocumentType.BOARD_MEETING] = DocumentType.BOARD_MEETING
    source_url: str
    extraction_timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: BoardMeetingMetadata
    details: BoardMeetingDetails
    data_quality: DataQuality
    raw_text: Optional[str] = None


class ShareholdingRecord(BaseModel):
    """Shareholding pattern record"""
    shareholder_name: Optional[str] = None
    shareholder_type: Optional[str] = None  # Promoter, Public, Institution
    shares_held: Optional[float] = None
    percentage: Optional[float] = None
    change_in_holding: Optional[float] = None


class ShareholdingMetadata(BaseMetadata):
    """Metadata for shareholding patterns"""
    company: Optional[str] = None
    company_code: Optional[str] = None
    reporting_period: Optional[str] = None
    total_shares: Optional[float] = None


class ShareholdingDocument(BaseModel):
    """Complete shareholding pattern document"""
    doc_type: Literal[DocumentType.SHAREHOLDING_PATTERN] = DocumentType.SHAREHOLDING_PATTERN
    source_url: str
    extraction_timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: ShareholdingMetadata
    records: List[ShareholdingRecord] = Field(default_factory=list)
    data_quality: DataQuality
    raw_text: Optional[str] = None


class GenericDocument(BaseModel):
    """Generic document structure for unknown types"""
    doc_type: Literal[DocumentType.UNKNOWN] = DocumentType.UNKNOWN
    source_url: str
    extraction_timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: BaseMetadata
    content: Dict[str, Any] = Field(default_factory=dict)
    data_quality: DataQuality
    raw_text: Optional[str] = None


# Union type for all document types
ParsedDocument = BulkDealDocument | BoardMeetingDocument | ShareholdingDocument | GenericDocument
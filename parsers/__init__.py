"""
PDF parsers module
"""
from .base_parser import BaseParser
from .bulk_deal_parser import BulkDealParser
from .board_meeting_parser import BoardMeetingParser
from .shareholding_parser import ShareholdingParser
from .generic_parser import GenericParser
from .pdf_parser_factory import PDFParserFactory

__all__ = [
    'BaseParser',
    'BulkDealParser',
    'BoardMeetingParser',
    'ShareholdingParser',
    'GenericParser',
    'PDFParserFactory'
]
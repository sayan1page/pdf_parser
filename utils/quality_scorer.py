"""
Data quality scoring utilities
"""
from typing import Dict, Any, List
import logging

logger = logging.getLogger(__name__)


class QualityScorer:
    """Calculate quality scores for extracted data"""

    @staticmethod
    def calculate_field_completeness(
            data: Dict[str, Any],
            required_fields: List[str],
            optional_fields: List[str] = None
    ) -> float:
        """
        Calculate completeness score based on filled fields

        Args:
            data: Data dictionary
            required_fields: List of required field names
            optional_fields: List of optional field names

        Returns:
            Completeness score between 0 and 1
        """
        if not required_fields:
            return 1.0

        filled_required = sum(
            1 for field in required_fields
            if field in data and data[field] is not None and data[field] != ''
        )

        required_score = filled_required / len(required_fields)

        # Bonus for optional fields
        if optional_fields:
            filled_optional = sum(
                1 for field in optional_fields
                if field in data and data[field] is not None and data[field] != ''
            )
            optional_score = filled_optional / len(optional_fields)

            # Weight: 80% required, 20% optional
            return 0.8 * required_score + 0.2 * optional_score

        return required_score

    @staticmethod
    def calculate_text_quality(text: str) -> float:
        """
        Calculate quality of extracted text

        Args:
            text: Extracted text

        Returns:
            Quality score between 0 and 1
        """
        if not text:
            return 0.0

        score = 0.0

        # Length check
        if len(text) > 100:
            score += 0.3
        elif len(text) > 50:
            score += 0.2
        elif len(text) > 10:
            score += 0.1

        # Character variety (not just repeated characters)
        unique_chars = len(set(text))
        if unique_chars > 50:
            score += 0.3
        elif unique_chars > 20:
            score += 0.2
        elif unique_chars > 10:
            score += 0.1

        # Contains meaningful content (not just symbols)
        alphanumeric_ratio = sum(c.isalnum() for c in text) / len(text)
        if alphanumeric_ratio > 0.5:
            score += 0.4
        elif alphanumeric_ratio > 0.3:
            score += 0.2

        return min(score, 1.0)

    @staticmethod
    def calculate_table_quality(table: List[List[Any]]) -> float:
        """
        Calculate quality of extracted table

        Args:
            table: Extracted table data

        Returns:
            Quality score between 0 and 1
        """
        if not table:
            return 0.0

        score = 0.0

        # Has multiple rows
        if len(table) > 2:
            score += 0.3
        elif len(table) > 1:
            score += 0.2

        # Has multiple columns
        if table and len(table[0]) > 2:
            score += 0.3
        elif table and len(table[0]) > 1:
            score += 0.2

        # Consistency in column count
        if table:
            col_counts = [len(row) for row in table]
            if len(set(col_counts)) == 1:
                score += 0.2

        # Has non-empty cells
        if table:
            non_empty = sum(
                1 for row in table
                for cell in row
                if cell is not None and str(cell).strip() != ''
            )
            total_cells = sum(len(row) for row in table)
            if total_cells > 0:
                fill_ratio = non_empty / total_cells
                score += 0.2 * fill_ratio

        return min(score, 1.0)
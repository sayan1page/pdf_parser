"""
OpenAI service for AI-enhanced document processing
"""
from openai import OpenAI
from typing import Dict, Any, Optional, List
import json
import logging
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)


class OpenAIService:
    """Service for interacting with OpenAI API"""

    def __init__(self, api_key: str, base_url: str):
        """Initialize OpenAI client"""
        self.client = OpenAI(
            base_url=base_url,
            api_key=api_key
        )
        self.model = "gpt-4o"

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    def detect_document_type(self, text: str, max_chars: int = 4000) -> str:
        """
        Detect document type using AI

        Args:
            text: Document text content
            max_chars: Maximum characters to send to API

        Returns:
            Document type as string
        """
        try:
            # Truncate text to save tokens
            sample_text = text[:max_chars]

            prompt = f"""Analyze this Chinese financial document and classify it into one of these types:
1. bulk_deal - Reports of large volume transactions with tabular data
2. board_meeting - Board meeting announcements and resolutions
3. shareholding_pattern - Ownership distribution reports
4. unknown - If none of the above fit

Document excerpt:
{sample_text}

Respond with only the document type (bulk_deal, board_meeting, shareholding_pattern, or unknown)."""

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system",
                     "content": "You are a financial document classifier specialized in Chinese stock exchange documents."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=50
            )

            doc_type = response.choices[0].message.content.strip().lower()
            logger.info(f"AI detected document type: {doc_type}")
            return doc_type

        except Exception as e:
            logger.error(f"Error in AI document type detection: {e}")
            return "unknown"

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    def extract_structured_data(
            self,
            text: str,
            doc_type: str,
            schema_hint: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Extract structured data from document using AI

        Args:
            text: Document text
            doc_type: Document type
            schema_hint: Optional JSON schema hint

        Returns:
            Extracted structured data
        """
        try:
            schema_prompts = {
                "bulk_deal": """Extract bulk deal transaction data. Return JSON with:
{
  "records": [
    {
      "security_name": "string",
      "security_code": "string",
      "client_name": "string",
      "transaction_type": "BUY or SELL",
      "quantity": number,
      "price": number,
      "transaction_date": "YYYY-MM-DD"
    }
  ],
  "metadata": {
    "report_date": "YYYY-MM-DD",
    "exchange": "string",
    "currency": "CNY"
  }
}""",
                "board_meeting": """Extract board meeting information. Return JSON with:
{
  "metadata": {
    "company": "string",
    "company_code": "string",
    "announcement_date": "YYYY-MM-DD"
  },
  "details": {
    "meeting_date": "YYYY-MM-DD",
    "meeting_type": "string",
    "purpose": "string",
    "resolutions": [
      {
        "resolution_number": "string",
        "description": "string",
        "status": "string"
      }
    ]
  }
}""",
                "shareholding_pattern": """Extract shareholding data. Return JSON with:
{
  "records": [
    {
      "shareholder_name": "string",
      "shareholder_type": "string",
      "shares_held": number,
      "percentage": number
    }
  ],
  "metadata": {
    "company": "string",
    "company_code": "string",
    "reporting_period": "string"
  }
}"""
            }

            schema = schema_prompts.get(doc_type, "Extract all structured data as JSON")

            prompt = f"""Extract structured data from this Chinese financial document.

{schema}

Document text (truncated if needed):
{text[:6000]}

Return only valid JSON, no explanations."""

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system",
                     "content": "You are a financial data extraction specialist. Always return valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=2000
            )

            content = response.choices[0].message.content.strip()

            # Try to parse JSON
            if content.startswith("```json"):
                content = content[7:]
            if content.startswith("```"):
                content = content[3:]
            if content.endswith("```"):
                content = content[:-3]

            data = json.loads(content.strip())
            logger.info(f"Successfully extracted structured data using AI")
            return data

        except json.JSONDecodeError as e:
            logger.error(f"AI returned invalid JSON: {e}")
            return {}
        except Exception as e:
            logger.error(f"Error in AI data extraction: {e}")
            return {}

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=2, max=5)
    )
    def translate_text(self, text: str, target_lang: str = "en") -> str:
        """
        Translate text using AI (optional feature)

        Args:
            text: Text to translate
            target_lang: Target language code

        Returns:
            Translated text
        """
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system",
                     "content": f"Translate the following text to {target_lang}. Return only the translation."},
                    {"role": "user", "content": text[:2000]}
                ],
                temperature=0.3,
                max_tokens=1000
            )

            return response.choices[0].message.content.strip()

        except Exception as e:
            logger.error(f"Error in translation: {e}")
            return text

    def enhance_table_data(self, table_data: List[List[str]], doc_type: str) -> Dict[str, Any]:
        """
        Use AI to enhance and structure extracted table data

        Args:
            table_data: Raw table data as list of rows
            doc_type: Document type

        Returns:
            Enhanced structured data
        """
        try:
            # Convert table to string representation
            table_str = "\n".join([" | ".join(row) for row in table_data[:50]])  # Limit rows

            prompt = f"""This is a table from a {doc_type} document. 
Convert it to the appropriate JSON structure.

Table:
{table_str}

Return structured JSON following the schema for {doc_type} documents."""

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system",
                     "content": "You are a data structuring specialist. Convert tables to structured JSON."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=2000
            )

            content = response.choices[0].message.content.strip()

            # Clean and parse JSON
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]

            return json.loads(content.strip())

        except Exception as e:
            logger.error(f"Error enhancing table data with AI: {e}")
            return {"records": []}
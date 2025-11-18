PDF Parsing Pipeline and Search System
A robust, AI-enhanced PDF parsing system that extracts structured data from heterogeneous financial documents from stock exchanges and financial institutions. The system combines traditional PDF parsing with OpenAI's GPT-4o for intelligent document classification and data extraction.

Python Version
License
Docker

🌟 Features
Intelligent Document Classification: Automatic detection of document types (bulk deals, board meetings, shareholding patterns)
Multi-Format Support: Handles tabular, semi-structured, and hybrid document layouts
AI-Enhanced Extraction: Leverages OpenAI GPT-4o for improved accuracy and fallback parsing
Multi-Language Support: Processes documents in Chinese and other languages
Parallel Processing: Efficient batch processing with configurable workers
Robust Error Handling: Retry logic, graceful degradation, and comprehensive logging
Data Validation: Built-in quality scoring and validation framework
Caching System: Intelligent PDF caching to avoid redundant downloads
Docker Support: Containerized deployment for consistency across environments
📋 Table of Contents
Prerequisites
Installation
Docker Installation (Recommended)
Local Installation
Quick Start
Usage
Configuration
Project Structure
Document Types
Output Schema
Testing
Troubleshooting
API Documentation
Contributing
License
🔧 Prerequisites
For Docker Installation
Docker Desktop 4.0+
Docker Compose 2.0+
4GB+ RAM available for containers
For Local Installation
Python 3.11 or higher
pip or poetry for package management
System dependencies:
Poppler (for PDF rendering)
Java Runtime (for tabula-py)
MuPDF library
📦 Installation
Docker Installation (Recommended)
Windows:

Clone the repository
powershell
response-action-icon
git clone https://github.com/yourusername/pdf-parsing-pipeline.git
cd pdf-parsing-pipeline
Setup environment
powershell
response-action-icon
# Create virtual environment
python -m venv venv

# Or manually
pip install -r requirements.txt

# Run parser
python parse_pdfs.py --urls data/documents.csv --output output/results.json --verbose
python .\parse_pdfs.py --urls Documents.csv --output parsed_results.json
Example Output
After processing, you'll find:

output/results.json - All parsed documents in a single file
output/individual/ - Individual JSON files per document
output/results_stats.json - Processing statistics
output/pdfs/ - Cached PDF files
logs/ - Detailed execution logs

Options:
  --urls PATH              Path to CSV file with document URLs [required]
  --output PATH           Path to output JSON file [required]
  --output-dir PATH       Directory for output files (default: output)
  --api-key TEXT          OpenAI API key
  --api-base-url TEXT     OpenAI base URL
  --max-workers INTEGER   Maximum parallel workers (default: 3)
  --no-parallel          Disable parallel processing
  --no-ai                Disable AI-enhanced parsing
  --verbose, -v          Enable verbose logging
  --help                 Show this message and exit
PowerShell Scripts (Windows)
Build Docker Image:

Python API
python
response-action-icon
from pathlib import Path
from src.parse_pdfs import PDFParsingPipeline

# Initialize pipeline
pipeline = PDFParsingPipeline(
    openai_api_key="your-api-key",
    openai_base_url="https://api.openai.com/v1/",
    output_dir=Path("output"),
    enable_ai=True,
    max_workers=3
)

# Load and process documents
urls = pipeline.load_urls_from_csv(Path("data/documents.csv"))parsed_docs = pipeline.process_documents(urls, parallel=True)

# Save results
pipeline.save_results(parsed_docs, Path("output/results.json"))
pipeline.print_summary()
⚙️ Configuration
Environment Variables
Create a .env file in the project root:

bash
response-action-icon
# OpenAI Configuration
OPENAI_API_KEY=your-api-key-here
OPENAI_BASE_URL=https://api.openai.com/v1/

# Application Settings
LOG_LEVEL=INFO
MAX_WORKERS=3
ENABLE_AI=true

# Output Settings
OUTPUT_DIR=output
CACHE_DIR=output/pdfs


yaml
response-action-icon
services:
  pdf-parser:
    environment:
      - MAX_WORKERS=5
      - LOG_LEVEL=DEBUG
    volumes:
      - ./custom-data:/app/data
      - ./custom-output:/app/output
📁 Project Structure
text
response-action-icon
pdf-parsing-pipeline/
├── src/
│   ├── __init__.py
│   ├── parse_pdfs.py              # Main CLI entry point
│   ├── models/
│   │   ├── __init__.py
│   │   └── schemas.py             # Pydantic data models
│   ├── parsers/
│   │   ├── __init__.py
│   │   ├── base_parser.py         # Abstract base parser
│   │   ├── bulk_deal_parser.py    # Bulk deal document parser
│   │   ├── board_meeting_parser.py # Board meeting parser
│   │   ├── shareholding_parser.py  # Shareholding pattern parser
│   │   ├── generic_parser.py      # Generic/unknown document parser
│   │   └── pdf_parser_factory.py  # Parser factory
│   ├── downloaders/
│   │   ├── __init__.py
│   │   └── pdf_downloader.py      # PDF download with retry logic
│   ├── services/
│   │   ├── __init__.py
│   │   └── openai_service.py      # OpenAI API integration
│   └── utils/
│       ├── __init__.py
│       ├── logger.py              # Logging configuration
│       ├── validators.py          # Data validation
│       └── quality_scorer.py      # Quality scoring utilities
├── tests/
│   ├── __init__.py
│   ├── test_parsers.py
│   └── test_integration.py
├── docs/
│   ├── ARCHITECTURE.md
│   ├── SEARCH_SYSTEM.md
│   └── API.md
├── data/
│   └── documents.csv              # Input CSV with URLs
├── output/
│   ├── pdfs/                      # Cached PDF files
│   ├── individual/                # Individual parsed documents
│   └── results.json               # Combined results
├── config/
│   └── parser_config.yaml
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
📄 Document Types
The system supports three primary document types:

1. Bulk Deal Reports
Transaction reports with details of large-volume trades.

Extracted Fields:

Security name and code
Client/trader information
Transaction type (BUY/SELL)
Quantity, price, and total value
Transaction date
2. Board Meeting Announcements
Corporate governance documents detailing board decisions.

Extracted Fields:

Company information
Meeting date and type
Meeting purpose
Resolutions and voting results
Attendees
3. Shareholding Patterns
Ownership distribution and changes in shareholding.

Extracted Fields:

Shareholder names and types
Number of shares held
Ownership percentage
Changes in holdings
Reporting period
4. Generic/Unknown Documents
Documents that don't fit the above categories are processed with a generic parser that extracts:

Full text content
Embedded tables
Basic metadata
AI-extracted structured data (when available)
📊 Output Schema
Bulk Deal Document
json
response-action-icon
{
  "doc_type": "bulk_deal",
  "source_url": "https://example.com/bulk_deal.pdf",
  "extraction_timestamp": "2025-01-15T10:30:00Z",
  "metadata": {
    "report_date": "2025-01-14",
    "exchange": "SSE",
    "currency": "CNY",
    "language": "zh-CN"
  },
  "records": [
    {
      "security_name": "华发股份",
      "security_code": "600325",
      "client_name": "ABC Capital",
      "transaction_type": "BUY",
      "quantity": 1000000,
      "price": 25.50,
      "value": 25500000.0,
      "transaction_date": "2025-01-14"
    }
  ],
  "data_quality": {
    "completeness_score": 0.95,
    "validation_warnings": [],
    "extraction_confidence": 0.90
  }
}
Board Meeting Document
json
response-action-icon
{
  "doc_type": "board_meeting",
  "source_url": "https://example.com/meeting.pdf",
  "extraction_timestamp": "2025-01-15T10:30:00Z",
  "metadata": {
    "company": "Tellus Holdings",
    "company_code": "002345",
    "announcement_date": "2025-01-14",
    "exchange": "SZSE"
  },
  "details": {
    "meeting_date": "2025-01-20",
    "meeting_type": "Board Meeting",
    "purpose": "Q4 results and dividend",
    "resolutions": [
      {
        "resolution_number": "2025-001",
        "description": "Approval of Q4 financials",
        "status": "Approved"
      }
    ]
  },
  "data_quality": {
    "completeness_score": 0.88,
    "validation_warnings": ["Venue not specified"]
  }
}
# Activate virtual environment first
pytest tests/ -v --cov=src --cov-report=html
Run Specific Tests
powershell
response-action-icon
# Test parsers only
pytest tests/test_parsers.py -v

# Test with specific markers
pytest -m "not slow" -v

# Test with coverage
pytest --cov=src --cov-report=term-missing
Integration Testing
python
response-action-icon
# Create test_custom.py
from pathlib import Path
from src.parse_pdfs import PDFParsingPipeline

def test_single_document():
    pipeline = PDFParsingPipeline(
        openai_api_key="test-key",
        openai_base_url="https://api.openai.com/v1/",
        output_dir=Path("test_output"),
        enable_ai=False
    )
    
    urls = ["https://example.com/test.pdf"]
    results = pipeline.process_documents(urls, parallel=False)
    
    assert len(results) == 1
    assert results[0].doc_type is not None
🔍 Troubleshooting
Common Issues
1. Docker Build Errors (brotlicffi)

powershell
response-action-icon
# Create Docker container
docker build -t pdf-parser .
docker run --rm -v "$(pwd)/output:/app/output" pdf-parser
2. CSV Parsing Issues

Your CSV should use url as the column header. If using document_urls, the code handles it automatically. For multiple URLs per row:

csv
response-action-icon
url
https://example.com/doc1.pdf
"[https://example.com/doc2.pdf,https://example.com/doc3.pdf]"
3. OpenAI API Errors

powershell
response-action-icon
# Verify API key in .env
Get-Content .env | Select-String "OPENAI_API_KEY"

For search we need to store in elastic search 
and visualize through kibana we put a fontend file
visualize.html for sample visualization

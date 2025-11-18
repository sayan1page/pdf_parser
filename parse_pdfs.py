"""
Main CLI entry point for PDF parsing pipeline
"""
import argparse
import csv
import json
import logging
import sys
from pathlib import Path
from typing import List, Dict, Any
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import traceback

from downloaders.pdf_downloader import PDFDownloader
from parsers.pdf_parser_factory import PDFParserFactory
from services.openai_service import OpenAIService
from utils.logger import setup_logger
from utils.validators import validate_output
from models.schemas import ParsedDocument

# Setup logging
logger = setup_logger(__name__)


class PDFParsingPipeline:
    """Main PDF parsing pipeline orchestrator"""

    def __init__(
            self,
            openai_api_key: str,
            openai_base_url: str,
            output_dir: Path,
            enable_ai: bool = True,
            max_workers: int = 3
    ):
        """
        Initialize the parsing pipeline

        Args:
            openai_api_key: OpenAI API key
            openai_base_url: OpenAI base URL
            output_dir: Directory for output files
            enable_ai: Whether to use AI-enhanced parsing
            max_workers: Maximum parallel workers
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Initialize services
        self.downloader = PDFDownloader(cache_dir=self.output_dir / "pdfs")

        self.openai_service = None
        if enable_ai:
            try:
                self.openai_service = OpenAIService(
                    api_key=openai_api_key,
                    base_url=openai_base_url
                )
                logger.info("✓ AI-enhanced parsing enabled")
            except Exception as e:
                logger.warning(f"Failed to initialize OpenAI service: {e}")
                logger.warning("Falling back to traditional parsing methods")

        self.parser_factory = PDFParserFactory(openai_service=self.openai_service)
        self.max_workers = max_workers

        # Statistics
        self.stats = {
            "total_documents": 0,
            "successful": 0,
            "failed": 0,
            "by_type": {},
            "start_time": None,
            "end_time": None
        }

    def load_urls_from_csv(self, csv_path: Path) -> List[str]:
        """
        Load document URLs from CSV file

        Args:
            csv_path: Path to CSV file

        Returns:
            List of URLs
        """
        urls = []
        try:
            with open(csv_path, 'r', encoding='utf-8') as f:
                for line in f:
                    urls.append(line.strip())

            logger.info(f"Loaded {len(urls)} URLs from {csv_path}")
            return urls

        except Exception as e:
            logger.error(f"Error reading CSV file: {e}")
            raise

    def process_single_document(self, url: str, index: int) -> Dict[str, Any]:
        """
        Process a single PDF document

        Args:
            url: Document URL
            index: Document index

        Returns:
            Processing result dictionary
        """
        result = {
            "url": url,
            "status": "failed",
            "document": None,
            "error": None,
            "processing_time": 0
        }

        start_time = datetime.now()

        try:
            logger.info(f"[{index}] Processing: {url}")

            # Step 1: Download PDF
            logger.info(f"[{index}] Downloading PDF...")
            pdf_path = self.downloader.download(url)

            if not pdf_path or not pdf_path.exists():
                raise Exception("Download failed")

            logger.info(f"[{index}] ✓ Downloaded to {pdf_path}")

            # Step 2: Parse document
            logger.info(f"[{index}] Parsing document...")
            parsed_doc = self.parser_factory.parse_document(pdf_path, url)

            if parsed_doc:
                logger.info(f"[{index}] ✓ Parsed as {parsed_doc.doc_type}")
                result["status"] = "success"
                result["document"] = parsed_doc
            else:
                raise Exception("Parsing returned None")

        except Exception as e:
            logger.error(f"[{index}] ✗ Error processing {url}: {e}")
            logger.debug(traceback.format_exc())
            result["error"] = str(e)

        finally:
            result["processing_time"] = (datetime.now() - start_time).total_seconds()

        return result

    def process_documents(
            self,
            urls: List[str],
            parallel: bool = True
    ) -> List[ParsedDocument]:
        """
        Process multiple documents

        Args:
            urls: List of document URLs
            parallel: Whether to process in parallel

        Returns:
            List of parsed documents
        """
        self.stats["total_documents"] = len(urls)
        self.stats["start_time"] = datetime.now()

        parsed_documents = []
        results = []

        logger.info(f"Starting to process {len(urls)} documents...")
        logger.info(f"Parallel processing: {parallel} (workers: {self.max_workers})")

        if parallel and len(urls) > 1:
            # Parallel processing
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                futures = {
                    executor.submit(self.process_single_document, url, i): (url, i)
                    for i, url in enumerate(urls, 1)
                }

                for future in as_completed(futures):
                    result = future.result()
                    results.append(result)

                    if result["status"] == "success":
                        parsed_documents.append(result["document"])
                        self.stats["successful"] += 1
                    else:
                        self.stats["failed"] += 1
        else:
            # Sequential processing
            for i, url in enumerate(urls, 1):
                result = self.process_single_document(url, i)
                results.append(result)

                if result["status"] == "success":
                    parsed_documents.append(result["document"])
                    self.stats["successful"] += 1
                else:
                    self.stats["failed"] += 1

        self.stats["end_time"] = datetime.now()

        # Update type statistics
        for doc in parsed_documents:
            doc_type = doc.doc_type
            self.stats["by_type"][doc_type] = self.stats["by_type"].get(doc_type, 0) + 1

        return parsed_documents

    def save_results(
            self,
            documents: List[ParsedDocument],
            output_file: Path
    ) -> None:
        """
        Save parsed documents to JSON file

        Args:
            documents: List of parsed documents
            output_file: Output file path
        """
        try:
            # Convert Pydantic models to dict
            output_data = []
            for doc in documents:
                doc_dict = doc.model_dump(mode='json', exclude_none=False)
                output_data.append(doc_dict)

            # Write to file with pretty formatting
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(output_data, f, indent=2, ensure_ascii=False, default=str)

            logger.info(f"✓ Saved {len(documents)} documents to {output_file}")

            # Also save individual files for easier inspection
            individual_dir = output_file.parent / "individual"
            individual_dir.mkdir(exist_ok=True)

            for i, doc in enumerate(documents, 1):
                individual_file = individual_dir / f"document_{i}_{doc.doc_type}.json"
                with open(individual_file, 'w', encoding='utf-8') as f:
                    json.dump(
                        doc.model_dump(mode='json', exclude_none=False),
                        f,
                        indent=2,
                        ensure_ascii=False,
                        default=str
                    )

            logger.info(f"✓ Individual files saved to {individual_dir}")

        except Exception as e:
            logger.error(f"Error saving results: {e}")
            raise

    def save_statistics(self, stats_file: Path) -> None:
        """
        Save processing statistics

        Args:
            stats_file: Statistics file path
        """
        try:
            duration = (self.stats["end_time"] - self.stats["start_time"]).total_seconds()

            stats_output = {
                **self.stats,
                "duration_seconds": duration,
                "average_time_per_document": duration / max(self.stats["total_documents"], 1),
                "success_rate": self.stats["successful"] / max(self.stats["total_documents"], 1),
                "start_time": self.stats["start_time"].isoformat(),
                "end_time": self.stats["end_time"].isoformat()
            }

            with open(stats_file, 'w', encoding='utf-8') as f:
                json.dump(stats_output, f, indent=2, default=str)

            logger.info(f"✓ Statistics saved to {stats_file}")

        except Exception as e:
            logger.error(f"Error saving statistics: {e}")

    def print_summary(self) -> None:
        """Print processing summary"""
        print("\n" + "=" * 60)
        print("PROCESSING SUMMARY")
        print("=" * 60)
        print(f"Total documents: {self.stats['total_documents']}")
        print(f"Successful: {self.stats['successful']} ✓")
        print(f"Failed: {self.stats['failed']} ✗")
        print(f"Success rate: {self.stats['successful'] / max(self.stats['total_documents'], 1) * 100:.1f}%")

        if self.stats["by_type"]:
            print("\nDocuments by type:")
            for doc_type, count in self.stats["by_type"].items():
                print(f"  - {doc_type}: {count}")

        if self.stats["start_time"] and self.stats["end_time"]:
            duration = (self.stats["end_time"] - self.stats["start_time"]).total_seconds()
            print(f"\nTotal time: {duration:.2f} seconds")
            print(f"Average per document: {duration / max(self.stats['total_documents'], 1):.2f} seconds")

        print("=" * 60 + "\n")


def main():
    """Main CLI entry point"""
    parser = argparse.ArgumentParser(
        description="PDF Parsing Pipeline for Financial Documents",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Basic usage
  python -m src.parse_pdfs --urls documents.csv --output parsed_results.json

  # With custom output directory
  python -m src.parse_pdfs --urls documents.csv --output results/output.json --output-dir results/

  # Sequential processing (no parallelization)
  python -m src.parse_pdfs --urls documents.csv --output output.json --no-parallel

  # Disable AI enhancement
  python -m src.parse_pdfs --urls documents.csv --output output.json --no-ai
        """
    )

    parser.add_argument(
        '--urls',
        type=str,
        required=True,
        help='Path to CSV file containing document URLs'
    )

    parser.add_argument(
        '--output',
        type=str,
        required=True,
        help='Path to output JSON file'
    )

    parser.add_argument(
        '--output-dir',
        type=str,
        default='output',
        help='Directory for output files and cache (default: output)'
    )

    parser.add_argument(
        '--api-key',
        type=str,
        default='a0Bfv000002VDSsEAO',
        help='OpenAI API key (default: provided key)'
    )

    parser.add_argument(
        '--api-base-url',
        type=str,
        default='https://47v4us7kyypinfb5lcligtc3x40ygqbs.lambda-url.us-east-1.on.aws/v1/',
        help='OpenAI base URL (default: provided URL)'
    )

    parser.add_argument(
        '--max-workers',
        type=int,
        default=3,
        help='Maximum parallel workers (default: 3)'
    )

    parser.add_argument(
        '--no-parallel',
        action='store_true',
        help='Disable parallel processing'
    )

    parser.add_argument(
        '--no-ai',
        action='store_true',
        help='Disable AI-enhanced parsing'
    )

    parser.add_argument(
        '--verbose',
        '-v',
        action='store_true',
        help='Enable verbose logging'
    )

    args = parser.parse_args()

    # Setup logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # Print banner
    print("\n" + "=" * 60)
    print("PDF PARSING PIPELINE")
    print("=" * 60)
    print(f"Input CSV: {args.urls}")
    print(f"Output file: {args.output}")
    print(f"Output directory: {args.output_dir}")
    print(f"AI enhancement: {'Disabled' if args.no_ai else 'Enabled'}")
    print(f"Parallel processing: {'Disabled' if args.no_parallel else f'Enabled ({args.max_workers} workers)'}")
    print("=" * 60 + "\n")

    try:
        # Initialize pipeline
        pipeline = PDFParsingPipeline(
            openai_api_key=args.api_key,
            openai_base_url=args.api_base_url,
            output_dir=Path(args.output_dir),
            enable_ai=not args.no_ai,
            max_workers=args.max_workers
        )

        # Load URLs
        urls = pipeline.load_urls_from_csv(Path(args.urls))

        if not urls:
            logger.error("No URLs found in CSV file")
            sys.exit(1)

        # Process documents
        parsed_documents = pipeline.process_documents(
            urls=urls,
            parallel=not args.no_parallel
        )

        # Save results
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        pipeline.save_results(parsed_documents, output_path)

        # Save statistics
        stats_file = output_path.parent / f"{output_path.stem}_stats.json"
        pipeline.save_statistics(stats_file)

        # Print summary
        pipeline.print_summary()

        # Exit with appropriate code
        if pipeline.stats["failed"] > 0:
            logger.warning(f"{pipeline.stats['failed']} documents failed to process")
            sys.exit(1)
        else:
            logger.info("All documents processed successfully!")
            sys.exit(0)

    except KeyboardInterrupt:
        logger.warning("\nProcessing interrupted by user")
        sys.exit(130)

    except Exception as e:
        logger.error(f"Fatal error: {e}")
        logger.debug(traceback.format_exc())
        sys.exit(1)


if __name__ == "__main__":
    main()
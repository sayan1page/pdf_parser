"""
PDF downloader with retry logic and caching
"""
import requests
from pathlib import Path
from typing import Optional
import logging
import hashlib
from urllib.parse import urlparse
import time
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)


class PDFDownloader:
    """Downloads PDF files from URLs with retry logic and caching"""

    def __init__(
            self,
            cache_dir: Path = Path("output/pdfs"),
            timeout: int = 30,
            max_retries: int = 3,
            verify_ssl: bool = True
    ):
        """
        Initialize PDF downloader

        Args:
            cache_dir: Directory to cache downloaded PDFs
            timeout: Request timeout in seconds
            max_retries: Maximum number of retry attempts
            verify_ssl: Whether to verify SSL certificates
        """
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        self.max_retries = max_retries
        self.verify_ssl = verify_ssl

        # Setup session with retry strategy
        self.session = self._create_session()

        logger.info(f"PDFDownloader initialized with cache_dir: {cache_dir}")

    def _create_session(self) -> requests.Session:
        """
        Create requests session with retry strategy

        Returns:
            Configured requests session
        """
        session = requests.Session()

        # Configure retry strategy
        retry_strategy = Retry(
            total=self.max_retries,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["HEAD", "GET", "OPTIONS"]
        )

        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("http://", adapter)
        session.mount("https://", adapter)

        # Set headers
        session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'application/pdf,application/x-pdf,*/*',
            'Accept-Language': 'en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7',
        })

        return session

    def _get_cache_path(self, url: str) -> Path:
        """
        Generate cache file path for URL

        Args:
            url: PDF URL

        Returns:
            Path to cached file
        """
        # Create hash of URL for unique filename
        url_hash = hashlib.md5(url.encode()).hexdigest()

        # Try to extract filename from URL
        parsed_url = urlparse(url)
        path_parts = parsed_url.path.split('/')

        # Get original filename if available
        original_filename = None
        for part in reversed(path_parts):
            if part.endswith('.pdf'):
                original_filename = part
                break

        if original_filename:
            # Use original filename with hash prefix to avoid collisions
            filename = f"{url_hash[:8]}_{original_filename}"
        else:
            filename = f"{url_hash}.pdf"

        return self.cache_dir / filename

    def download(self, url: str, force: bool = False) -> Optional[Path]:
        """
        Download PDF from URL

        Args:
            url: URL of the PDF to download
            force: Force re-download even if cached

        Returns:
            Path to downloaded PDF or None if download failed
        """
        try:
            # Check cache first
            cache_path = self._get_cache_path(url)

            if cache_path.exists() and not force:
                logger.info(f"Using cached PDF: {cache_path}")
                return cache_path

            logger.info(f"Downloading PDF from: {url}")

            # Download with retry logic
            response = self._download_with_retry(url)

            if not response:
                logger.error(f"Failed to download PDF from {url}")
                return None

            # Validate content type
            content_type = response.headers.get('content-type', '').lower()
            if 'pdf' not in content_type and 'octet-stream' not in content_type:
                logger.warning(f"Unexpected content type: {content_type}")
                # Continue anyway as some servers don't set correct content-type

            # Validate content (check PDF magic bytes)
            content = response.content
            if not self._is_valid_pdf(content):
                logger.error(f"Downloaded content is not a valid PDF")
                return None

            # Save to cache
            cache_path.write_bytes(content)
            logger.info(f"✓ Downloaded and cached PDF: {cache_path} ({len(content)} bytes)")

            return cache_path

        except Exception as e:
            logger.error(f"Error downloading PDF from {url}: {e}")
            return None

    def _download_with_retry(self, url: str) -> Optional[requests.Response]:
        """
        Download with exponential backoff retry

        Args:
            url: URL to download

        Returns:
            Response object or None
        """
        for attempt in range(self.max_retries):
            try:
                response = self.session.get(
                    url,
                    timeout=self.timeout,
                    verify=self.verify_ssl,
                    stream=True
                )

                response.raise_for_status()

                # Read content
                content = b''
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        content += chunk

                # Create a new response with content
                response._content = content

                return response

            except requests.exceptions.Timeout:
                logger.warning(f"Timeout on attempt {attempt + 1}/{self.max_retries}")
                if attempt < self.max_retries - 1:
                    time.sleep(2 ** attempt)  # Exponential backoff
                    continue
                else:
                    logger.error(f"Max retries reached for {url}")
                    return None

            except requests.exceptions.HTTPError as e:
                logger.error(f"HTTP error {e.response.status_code}: {e}")
                if e.response.status_code in [429, 503]:  # Rate limit or service unavailable
                    if attempt < self.max_retries - 1:
                        wait_time = 2 ** attempt
                        logger.info(f"Waiting {wait_time}s before retry...")
                        time.sleep(wait_time)
                        continue
                return None

            except requests.exceptions.ConnectionError as e:
                logger.error(f"Connection error: {e}")
                if attempt < self.max_retries - 1:
                    time.sleep(2 ** attempt)
                    continue
                return None

            except Exception as e:
                logger.error(f"Unexpected error: {e}")
                return None

        return None

    def _is_valid_pdf(self, content: bytes) -> bool:
        """
        Check if content is a valid PDF by checking magic bytes

        Args:
            content: File content

        Returns:
            True if valid PDF
        """
        if not content or len(content) < 5:
            return False

        # PDF files start with %PDF-
        return content[:5] == b'%PDF-'

    def download_batch(self, urls: list[str], skip_errors: bool = True) -> dict[str, Optional[Path]]:
        """
        Download multiple PDFs

        Args:
            urls: List of URLs to download
            skip_errors: Continue on errors

        Returns:
            Dictionary mapping URLs to downloaded file paths
        """
        results = {}

        for i, url in enumerate(urls, 1):
            logger.info(f"Downloading {i}/{len(urls)}: {url}")

            try:
                path = self.download(url)
                results[url] = path

                if not path and not skip_errors:
                    logger.error(f"Failed to download {url}, stopping batch download")
                    break

            except Exception as e:
                logger.error(f"Error downloading {url}: {e}")
                results[url] = None

                if not skip_errors:
                    break

        successful = sum(1 for p in results.values() if p is not None)
        logger.info(f"Batch download complete: {successful}/{len(urls)} successful")

        return results

    def clear_cache(self, older_than_days: Optional[int] = None) -> int:
        """
        Clear cached PDFs

        Args:
            older_than_days: Only clear files older than this many days (None = all)

        Returns:
            Number of files deleted
        """
        import time

        deleted = 0

        if not self.cache_dir.exists():
            return 0

        current_time = time.time()
        cutoff_time = current_time - (older_than_days * 86400) if older_than_days else 0

        for file_path in self.cache_dir.glob("*.pdf"):
            try:
                if older_than_days is None or file_path.stat().st_mtime < cutoff_time:
                    file_path.unlink()
                    deleted += 1
            except Exception as e:
                logger.warning(f"Could not delete {file_path}: {e}")

        logger.info(f"Cleared {deleted} cached PDFs")
        return deleted

    def get_cache_size(self) -> tuple[int, int]:
        """
        Get cache statistics

        Returns:
            Tuple of (file_count, total_size_bytes)
        """
        if not self.cache_dir.exists():
            return 0, 0

        files = list(self.cache_dir.glob("*.pdf"))
        total_size = sum(f.stat().st_size for f in files)

        return len(files), total_size

    def __del__(self):
        """Cleanup on deletion"""
        if hasattr(self, 'session'):
            self.session.close()
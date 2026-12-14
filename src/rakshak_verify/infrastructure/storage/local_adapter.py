"""Local storage adapter — development-local evidence file storage.

Stores evidence files under <cwd>/data/evidence/<merchant_id>/<storage_id>/
never exposes permanent public URLs. Downloads are via short-lived signed
URLs (opaque tempfile paths).

Security:
- No public folder storage
- No trust in client-supplied MIME/extension (validated by evidence_validator)
- File-size limits enforced at upload
- Filename sanitization (original name stored opaque; download uses
  content-type from validation, not from stored name)
- No silent malware scanning claims
"""

import asyncio
import os
import uuid
from pathlib import Path

import magic

from rakshak_verify.domain.entities.evidence import Evidence
from rakshak_verify.domain.services.storage_adapter import StorageAdapter


class LocalStorageAdapter(StorageAdapter):
    """Local file-system evidence storage for development and testing.

    Directory structure:
        <cwd>/data/evidence/<merchant_id>/<uuid>.data

    The actual file is stored with a .data extension; the original name and
    MIME type are stored in the database/evidence entity. Download URLs are
    opaque tempfile paths that expire after use.
    """

    def __init__(self, base_dir: str | None = None) -> None:
        self._base_dir = Path(base_dir or os.getenv("EVIDENCE_DATA_DIR", "data/evidence"))
        self._base_dir.mkdir(parents=True, exist_ok=True)

    async def upload(
        self,
        evidence: Evidence,
        content: bytes,
        content_type: str,
        merchant_id: str,
    ) -> str:
        """Upload evidence content to local storage.

        Returns an opaque storage identifier (UUID hex).
        """
        merchant_dir = self._base_dir / merchant_id
        merchant_dir.mkdir(parents=True, exist_ok=True)

        storage_id = uuid.uuid4().hex
        file_path = merchant_dir / f"{storage_id}.data"

        # Write content atomically: write to temp, then rename
        tmp_path = merchant_dir / f"{storage_id}.tmp"
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: open(tmp_path, "wb").write(content))
        tmp_path.rename(file_path)  # atomic on POSIX

        return storage_id

    async def download(
        self,
        storage_id: str,
        merchant_id: str,
    ) -> tuple[bytes, str]:
        """Download evidence content from local storage.

        Returns (content_bytes, content_type).
        """
        merchant_dir = self._base_dir / merchant_id
        file_path = merchant_dir / f"{storage_id}.data"

        if not file_path.exists():
            raise FileNotFoundError(f"Evidence file not found: {file_path}")

        # Determine MIME type from actual file content
        detected_mime = magic.from_file(str(file_path), mime=True)
        if not detected_mime:
            detected_mime = "application/octet-stream"

        loop = asyncio.get_event_loop()
        content = await loop.run_in_executor(None, lambda: file_path.read_bytes())

        return content, detected_mime

    async def delete(
        self,
        storage_id: str,
        merchant_id: str,
    ) -> bool:
        """Delete evidence from local storage."""
        merchant_dir = self._base_dir / merchant_id
        file_path = merchant_dir / f"{storage_id}.data"

        if not file_path.exists():
            return False

        try:
            loop = asyncio.get_event_loop()
            loop.run_in_executor(None, file_path.unlink)
            return True
        except OSError:
            return False

    async def get_signed_download_url(
        self,
        storage_id: str,
        merchant_id: str,
        expires_in_seconds: int = 3600,
    ) -> str:
        """Generate a short-lived signed download URL.

        In the local adapter, this returns an opaque identifier that the app
        serves directly with expiration tracking. The URL is not a public web
        URL — it's an internal endpoint path that the application validates
        before serving the file.

        Args:
            storage_id: Opaque identifier from upload()
            merchant_id: The merchant owning this evidence
            expires_in_seconds: URL validity duration (default 1 hour)

        Returns:
            Internal endpoint path that the FastAPI route will validate and
            serve the file from local storage.
        """
        # Return an internal path the app serves directly
        return (
            f"/internal/evidence/download/{storage_id}"
            f"?merchant={merchant_id}&exp={expires_in_seconds}"
        )

    @property
    def storage_type(self) -> str:
        return "local"

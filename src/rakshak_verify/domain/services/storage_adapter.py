"""Storage adapter abstraction — defines the interface for evidence file storage.

All implementations must be pure (no AI, no magic, no silent fallbacks).
The interface is the single source of truth for storage operations.
Concrete implementations (S3, local) must honor merchant scoping and
security constraints.

Never claim immutable storage, encryption-at-rest, or malware scanning
unless actually implemented and verified.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from rakshak_verify.domain.entities.evidence import Evidence


class StorageAdapter(ABC):
    """Abstract base class for evidence file storage adapters."""

    @abstractmethod
    async def upload(
        self,
        evidence: Evidence,
        content: bytes,
        content_type: str,
        merchant_id: str,
    ) -> str:
        """Upload evidence content and return a storage identifier.

        Args:
            evidence: The evidence entity (contains verification_id, etc.)
            content: The raw file bytes
            content_type: Detected MIME type (validated by evidence_validator)
            merchant_id: The merchant owning this evidence

        Returns:
            Opaque storage identifier (not a URL, not a path the client can guess)
            that can be used for later download via signed URL.

        Raises:
            ValueError: If the upload cannot be performed (quota, config, etc.)
        """
        ...

    @abstractmethod
    async def download(
        self,
        storage_id: str,
        merchant_id: str,
    ) -> tuple[bytes, str]:
        """Download evidence content and return (content, content_type).

        Args:
            storage_id: Opaque identifier from upload()
            merchant_id: The merchant owning this evidence

        Returns:
            (content_bytes, content_type) tuple

        Raises:
            FileNotFoundError: If the object does not exist or access denied
        """
        ...

    @abstractmethod
    async def delete(
        self,
        storage_id: str,
        merchant_id: str,
    ) -> bool:
        """Delete evidence from storage.

        Args:
            storage_id: Opaque identifier from upload()
            merchant_id: The merchant owning this evidence

        Returns:
            True if deletion succeeded, False if not found / already deleted

        Raises:
            PermissionError: If the merchant does not own this storage identifier
        """
        ...

    @abstractmethod
    async def get_signed_download_url(
        self,
        storage_id: str,
        merchant_id: str,
        expires_in_seconds: int = 3600,
    ) -> str:
        """Generate a short-lived signed URL for downloading.

        Args:
            storage_id: Opaque identifier from upload()
            merchant_id: The merchant owning this evidence
            expires_in_seconds: URL validity duration (default 1 hour)

        Returns:
            URL string that grants temporary download access

        Raises:
            FileNotFoundError: If the object does not exist
            PermissionError: If the merchant does not own this identifier
        """
        ...

    @property
    @abstractmethod
    def storage_type(self) -> str:
        """Return the storage adapter type identifier (e.g. 's3', 'local')."""
        ...

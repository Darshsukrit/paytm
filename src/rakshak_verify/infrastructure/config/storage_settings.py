"""Storage configuration — merchant-scoped storage backend selection and
credentials. Read at application startup; never contains secrets in code.

Used by: storage adapters, startup validation, orphaned-object cleanup.

Never commit real credentials to version control. Use environment variables
or a secrets manager (AWS Secrets Manager, HashiCorp Vault, etc.).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Literal, Optional


@dataclass
class StorageSettings:
    """Storage configuration for the application."""

    # Backend selection: "local" for dev/testing, "s3" for production
    backend: Literal["local", "s3"] = field(
        default="local",
        metadata="Storage backend: 'local' or 's3'. Defaults to 'local' for dev.",
    )

    # Local backend settings
    local_base_dir: str = field(
        default="data/evidence",
        metadata="Base directory for local evidence storage.",
    )

    # S3 backend settings — all optional; must be provided if backend="s3"
    s3_endpoint_url: Optional[str] = field(
        default=None,
        metadata="S3-compatible endpoint URL (e.g. MinIO http://localhost:9000). None for AWS S3.",
    )
    s3_access_key_id: Optional[str] = field(
        default=None,
        metadata="S3 access key ID. Required if backend='s3' and not using IAM role.",
    )
    s3_secret_access_key: Optional[str] = field(
        default=None,
        metadata="S3 secret access key. Required if backend='s3' and not using IAM role.",
    )
    s3_bucket_name: Optional[str] = field(
        default=None,
        metadata="S3 bucket name. Required if backend='s3'.",
    )
    s3_region: Optional[str] = field(
        default="us-east-1",
        metadata="S3 region. Override for non-US regions or MinIO.",
    )

    # URL signing settings
    signed_url_expires_seconds: int = field(
        default=900,
        metadata="Default signed download URL expiry in seconds (15 min). "
        "Never set to very large values — principle of least time.",
    )

    # Merchant evidence limits
    max_evidence_files_per_verification: int = field(
        default=5,
        metadata="Max evidence files allowed per verification request.",
    )
    max_evidence_file_size_bytes: int = field(
        default=10 * 1024 * 1024,
        metadata="Max evidence file size in bytes (10 MiB).",
    )

    @property
    def is_local(self) -> bool:
        return self.backend == "local"

    @property
    def is_s3(self) -> bool:
        return self.backend == "s3"

    @classmethod
    def from_environ(cls) -> "StorageSettings":
        """Create StorageSettings from environment variables.

        Environment variables (all optional, all have defaults):
        - STORAGE_BACKEND: "local" or "s3"
        - STORAGE_LOCAL_BASE_DIR: path for local backend
        - STORAGE_S3_ENDPOINT_URL: S3 endpoint URL
        - STORAGE_S3_ACCESS_KEY_ID: S3 access key
        - STORAGE_S3_SECRET_ACCESS_KEY: S3 secret key
        - STORAGE_S3_BUCKET_NAME: S3 bucket name
        - STORAGE_S3_REGION: S3 region (default: us-east-1)
        - STORAGE_SIGNED_URL_EXPIRES_SECONDS: signed URL expiry (default: 900)
        - STORAGE_MAX_EVIDENCE_FILES_PER_VERIFICATION: max files per verification
        - STORAGE_MAX_EVIDENCE_FILE_SIZE_BYTES: max file size in bytes

        Raises:
            ValueError: If backend="s3" but required S3 credentials are missing.
        """
        backend = os.getenv("STORAGE_BACKEND", "local")

        if backend == "s3":
            # Validate that required S3 credentials are present
            access_key = os.getenv("STORAGE_S3_ACCESS_KEY_ID")
            secret_key = os.getenv("STORAGE_S3_SECRET_ACCESS_KEY")
            bucket = os.getenv("STORAGE_S3_BUCKET_NAME")

            if not all([access_key, secret_key, bucket]):
                raise ValueError(
                    "S3 backend selected but missing required credentials: "
                    "STORAGE_S3_ACCESS_KEY_ID, STORAGE_S3_SECRET_ACCESS_KEY, "
                    "STORAGE_S3_BUCKET_NAME must all be set"
                )

        return cls(
            backend=backend,
            local_base_dir=os.getenv("STORAGE_LOCAL_BASE_DIR", "data/evidence"),
            s3_endpoint_url=os.getenv("STORAGE_S3_ENDPOINT_URL"),
            s3_access_key_id=os.getenv("STORAGE_S3_ACCESS_KEY_ID"),
            s3_secret_access_key=os.getenv("STORAGE_S3_SECRET_ACCESS_KEY"),
            s3_bucket_name=os.getenv("STORAGE_S3_BUCKET_NAME"),
            s3_region=os.getenv("STORAGE_S3_REGION", "us-east-1"),
            signed_url_expires_seconds=int(os.getenv("STORAGE_SIGNED_URL_EXPIRES_SECONDS", "900")),
            max_evidence_files_per_verification=int(
                os.getenv("STORAGE_MAX_EVIDENCE_FILES_PER_VERIFICATION", "5")
            ),
            max_evidence_file_size_bytes=int(
                os.getenv("STORAGE_MAX_EVIDENCE_FILE_SIZE_BYTES", str(10 * 1024 * 1024))
            ),
        )

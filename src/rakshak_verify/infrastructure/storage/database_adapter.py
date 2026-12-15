"""Private database evidence reads, bound to a tenant and a case.

Blobs and their metadata commit atomically. There are no public download URLs.
"""

import hashlib

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rakshak_verify.domain.entities.evidence import Evidence
from rakshak_verify.domain.services.storage_adapter import StorageAdapter
from rakshak_verify.infrastructure.database.models.case_evidence import CaseEvidenceModel


class DatabaseEvidenceStorage(StorageAdapter):
    def __init__(self, session: AsyncSession, case_id: str) -> None:
        self.session = session
        self.case_id = case_id

    async def download(self, storage_id: str, merchant_id: str) -> tuple[bytes, str]:
        row = (
            await self.session.execute(
                select(
                    CaseEvidenceModel.content,
                    CaseEvidenceModel.content_type,
                    CaseEvidenceModel.sha256,
                ).where(
                    CaseEvidenceModel.storage_id == storage_id,
                    CaseEvidenceModel.merchant_id == merchant_id,
                    CaseEvidenceModel.case_id == self.case_id,
                )
            )
        ).one_or_none()
        if row is None:
            raise FileNotFoundError("Evidence not found")
        content, mime, expected_hash = row
        if hashlib.sha256(content).hexdigest() != expected_hash:
            raise PermissionError("Evidence integrity validation failed")
        return content, mime

    async def upload(
        self, evidence: Evidence, content: bytes, content_type: str, merchant_id: str
    ) -> str:
        raise NotImplementedError("Uploads use the transactional case repository")

    async def delete(self, storage_id: str, merchant_id: str) -> bool:
        raise PermissionError("Evidence cannot be deleted through the extraction adapter")

    async def get_signed_download_url(
        self, storage_id: str, merchant_id: str, expires_in_seconds: int = 3600
    ) -> str:
        raise PermissionError("Private evidence has no public download URLs")

    @property
    def storage_type(self) -> str:
        return "database"

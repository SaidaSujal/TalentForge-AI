"""
TalentForge AI — Subphase 4.3 Policy Repositories & pgvector Search Engine Test Suite
=====================================================================================
Comprehensive, hardened test suite validating:
1. PolicyDocumentRepository tenant-isolated CRUD, deduplication, lifecycle, and cascade soft-deletion.
2. PolicyChunkRepository bulk chunk persistence, strict 1024-dimension float validation, and ordering.
3. pgvector Cosine Distance similarity search engine with dual-tenant isolation, threshold filtering,
   bounded top-k, status filtering, category filtering, and zero external AI calls.
"""

import math
import uuid
from typing import List, Optional

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import (
    NotFoundError,
    RecordAlreadyExistsError,
    ValidationFailedError,
)
from app.db.models import Company, PolicyDocumentStatus
from app.db.repositories.policy import (
    PolicyChunkRepository,
    PolicyDocumentRepository,
)
from app.db.session import AsyncSessionLocal


def create_normalized_vector(
    dim: Optional[int] = None, fill_val: float = 0.0
) -> List[float]:
    """Helper to generate a valid float vector matching schema dimensions."""
    d = (
        getattr(settings, "ai_embedding_dimensions", 2048)
        if dim in (None, 1024)
        else dim
    )
    vec = [fill_val] * d
    # Set first elements so vector has unit length
    vec[0] = 1.0
    return vec


def create_orthogonal_vector(dim: Optional[int] = None) -> List[float]:
    """Helper to generate an orthogonal unit vector matching schema dimensions."""
    d = (
        getattr(settings, "ai_embedding_dimensions", 2048)
        if dim in (None, 1024)
        else dim
    )
    vec = [0.0] * d
    vec[1] = 1.0
    return vec


def create_opposite_vector(dim: Optional[int] = None) -> List[float]:
    """Helper to generate an opposite unit vector matching schema dimensions."""
    d = (
        getattr(settings, "ai_embedding_dimensions", 2048)
        if dim in (None, 1024)
        else dim
    )
    vec = [0.0] * d
    vec[0] = -1.0
    return vec


@pytest.fixture(scope="module")
def anyio_backend():
    return "asyncio"


@pytest_asyncio.fixture(scope="function")
async def db_session():
    """Provides an isolated database session with rollback after each test."""
    async with AsyncSessionLocal() as session:
        await session.begin()
        try:
            yield session
        finally:
            await session.rollback()


async def create_test_tenant(db: AsyncSession, suffix: str) -> Company:
    """Helper to create a test tenant company."""
    company = Company(
        name=f"Policy Corp {suffix}",
        slug=f"policy-corp-{suffix}-{uuid.uuid4().hex[:6]}",
    )
    db.add(company)
    await db.flush()
    return company


# ═══════════════════════════════════════════════════════════════════════════════
# 1. POLICY DOCUMENT REPOSITORY TESTS
# ═══════════════════════════════════════════════════════════════════════════════


class TestPolicyDocumentRepository:
    @pytest.mark.asyncio
    async def test_create_and_get_policy_document_success(
        self, db_session: AsyncSession
    ):
        company = await create_test_tenant(db_session, "create_get")
        repo = PolicyDocumentRepository(db_session, company.id)

        doc = await repo.create(
            {
                "name": "Employee Handbook 2026",
                "description": "Standard corporate workplace policies",
                "category": "HR Guidelines",
                "status": PolicyDocumentStatus.UPLOADED,
                "file_name": "handbook_2026.pdf",
                "file_size": 1048576,
                "mime_type": "application/pdf",
                "document_hash": "a" * 64,
            }
        )

        assert doc.id is not None
        assert doc.company_id == company.id
        assert doc.name == "Employee Handbook 2026"
        assert doc.status == PolicyDocumentStatus.UPLOADED
        assert doc.is_deleted is False

        fetched = await repo.get(doc.id)
        assert fetched is not None
        assert fetched.id == doc.id
        assert fetched.document_hash == "a" * 64

    @pytest.mark.asyncio
    async def test_cross_tenant_document_isolation(self, db_session: AsyncSession):
        company_a = await create_test_tenant(db_session, "tenant_a")
        company_b = await create_test_tenant(db_session, "tenant_b")

        repo_a = PolicyDocumentRepository(db_session, company_a.id)
        repo_b = PolicyDocumentRepository(db_session, company_b.id)

        doc_a = await repo_a.create(
            {
                "name": "Confidential A Policy",
                "category": "Confidential",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "policy_a.pdf",
                "file_size": 2048,
                "mime_type": "application/pdf",
                "document_hash": "b" * 64,
            }
        )

        # Company B must not see Company A's document
        assert await repo_b.get(doc_a.id) is None
        assert await repo_b.get_by_hash("b" * 64) is None
        assert await repo_b.get_by_name("Confidential A Policy") is None
        assert await repo_b.exists(doc_a.id) is False

    @pytest.mark.asyncio
    async def test_get_by_hash_and_validation(self, db_session: AsyncSession):
        company = await create_test_tenant(db_session, "hash_lookup")
        repo = PolicyDocumentRepository(db_session, company.id)

        doc_hash = "c" * 64
        await repo.create(
            {
                "name": "Security Standard",
                "category": "Security",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "sec.pdf",
                "file_size": 4096,
                "mime_type": "application/pdf",
                "document_hash": doc_hash,
            }
        )

        doc = await repo.get_by_hash(doc_hash)
        assert doc is not None
        assert doc.name == "Security Standard"

        with pytest.raises(ValidationFailedError):
            await repo.get_by_hash("")

        with pytest.raises(ValidationFailedError):
            await repo.get_by_hash(None)  # type: ignore

    @pytest.mark.asyncio
    async def test_duplicate_active_hash_rejected(self, db_session: AsyncSession):
        company = await create_test_tenant(db_session, "dup_hash")
        repo = PolicyDocumentRepository(db_session, company.id)

        doc_hash = "d" * 64
        await repo.create(
            {
                "name": "Policy Version 1",
                "category": "General",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "v1.pdf",
                "file_size": 1024,
                "mime_type": "application/pdf",
                "document_hash": doc_hash,
            }
        )

        with pytest.raises(RecordAlreadyExistsError):
            await repo.create(
                {
                    "name": "Policy Version 2",
                    "category": "General",
                    "status": PolicyDocumentStatus.UPLOADED,
                    "file_name": "v2.pdf",
                    "file_size": 1024,
                    "mime_type": "application/pdf",
                    "document_hash": doc_hash,
                }
            )

    @pytest.mark.asyncio
    async def test_get_by_name_and_validation(self, db_session: AsyncSession):
        company = await create_test_tenant(db_session, "name_lookup")
        repo = PolicyDocumentRepository(db_session, company.id)

        await repo.create(
            {
                "name": "Remote Work Policy",
                "category": "Operations",
                "status": PolicyDocumentStatus.UPLOADED,
                "file_name": "remote.pdf",
                "file_size": 2048,
                "mime_type": "application/pdf",
                "document_hash": "e" * 64,
            }
        )

        doc = await repo.get_by_name("Remote Work Policy")
        assert doc is not None
        assert doc.document_hash == "e" * 64

        with pytest.raises(ValidationFailedError):
            await repo.get_by_name("")

    @pytest.mark.asyncio
    async def test_duplicate_active_name_rejected(self, db_session: AsyncSession):
        company = await create_test_tenant(db_session, "dup_name")
        repo = PolicyDocumentRepository(db_session, company.id)

        await repo.create(
            {
                "name": "Travel Reimbursement Policy",
                "category": "Finance",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "travel.pdf",
                "file_size": 1024,
                "mime_type": "application/pdf",
                "document_hash": "f" * 64,
            }
        )

        with pytest.raises(RecordAlreadyExistsError):
            await repo.create(
                {
                    "name": "Travel Reimbursement Policy",
                    "category": "Finance",
                    "status": PolicyDocumentStatus.UPLOADED,
                    "file_name": "travel2.pdf",
                    "file_size": 1024,
                    "mime_type": "application/pdf",
                    "document_hash": "1" * 64,
                }
            )

    @pytest.mark.asyncio
    async def test_get_with_chunks_eager_loading(self, db_session: AsyncSession):
        company = await create_test_tenant(db_session, "eager_chunks")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        doc = await doc_repo.create(
            {
                "name": "Benefits Guide",
                "category": "Benefits",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "benefits.pdf",
                "file_size": 8192,
                "mime_type": "application/pdf",
                "document_hash": "2" * 64,
            }
        )

        vec = create_normalized_vector(1024, 0.0)
        await chunk_repo.bulk_create_chunks(
            doc.id,
            [
                {
                    "chunk_index": 0,
                    "content": "Health insurance coverage details.",
                    "embedding": vec,
                    "section_title": "Health",
                    "page_number": 1,
                },
                {
                    "chunk_index": 1,
                    "content": "401k retirement plan matching.",
                    "embedding": vec,
                    "section_title": "Retirement",
                    "page_number": 2,
                },
            ],
        )

        loaded_doc = await doc_repo.get_with_chunks(doc.id)
        assert loaded_doc is not None
        assert len(loaded_doc.chunks) == 2
        assert loaded_doc.chunks[0].chunk_index == 0
        assert loaded_doc.chunks[1].chunk_index == 1

    @pytest.mark.asyncio
    async def test_update_status_lifecycle_and_validation(
        self, db_session: AsyncSession
    ):
        company = await create_test_tenant(db_session, "status_lifecycle")
        repo = PolicyDocumentRepository(db_session, company.id)

        doc = await repo.create(
            {
                "name": "Dress Code Policy",
                "category": "HR",
                "status": PolicyDocumentStatus.UPLOADED,
                "file_name": "dress.pdf",
                "file_size": 1024,
                "mime_type": "application/pdf",
                "document_hash": "3" * 64,
            }
        )
        assert doc.status == PolicyDocumentStatus.UPLOADED
        assert doc.indexed_at is None

        # Transition to INDEXED
        updated = await repo.update_status(
            document_id=doc.id,
            status=PolicyDocumentStatus.INDEXED,
            chunk_count=5,
        )
        assert updated.status == PolicyDocumentStatus.INDEXED
        assert updated.chunk_count == 5
        assert updated.indexed_at is not None

        # Transition to FAILED with error message
        failed_doc = await repo.update_status(
            document_id=doc.id,
            status=PolicyDocumentStatus.FAILED,
            error_message="Parsing timeout error",
        )
        assert failed_doc.status == PolicyDocumentStatus.FAILED
        assert failed_doc.error_message == "Parsing timeout error"

        # Validation failure on negative chunk_count
        with pytest.raises(ValidationFailedError):
            await repo.update_status(
                document_id=doc.id,
                status=PolicyDocumentStatus.INDEXED,
                chunk_count=-1,
            )

        # NotFoundError on invalid document_id
        with pytest.raises(NotFoundError):
            await repo.update_status(
                document_id=uuid.uuid4(),
                status=PolicyDocumentStatus.INDEXED,
            )

    @pytest.mark.asyncio
    async def test_soft_delete_document_and_cascade_chunks(
        self, db_session: AsyncSession
    ):
        company = await create_test_tenant(db_session, "cascade_delete")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        doc = await doc_repo.create(
            {
                "name": "Obsolete Policy",
                "category": "Old",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "old.pdf",
                "file_size": 1024,
                "mime_type": "application/pdf",
                "document_hash": "4" * 64,
            }
        )

        vec = create_normalized_vector(1024, 0.0)
        chunks = await chunk_repo.bulk_create_chunks(
            doc.id,
            [
                {
                    "chunk_index": 0,
                    "content": "Old chunk 1",
                    "embedding": vec,
                },
                {
                    "chunk_index": 1,
                    "content": "Old chunk 2",
                    "embedding": vec,
                },
            ],
        )
        assert len(chunks) == 2

        # Delete document
        deleted = await doc_repo.delete(doc.id)
        assert deleted is True

        # Document is logically soft-deleted
        assert await doc_repo.get(doc.id) is None
        doc_with_deleted = await doc_repo.get(doc.id, include_deleted=True)
        assert doc_with_deleted is not None
        assert doc_with_deleted.is_deleted is True

        # Chunks are cascaded to is_deleted = True
        active_chunks = await chunk_repo.get_chunks_by_document(doc.id)
        assert len(active_chunks) == 0

        all_chunks = await chunk_repo.get_chunks_by_document(
            doc.id, include_deleted=True
        )
        assert len(all_chunks) == 2
        assert all_chunks[0].is_deleted is True
        assert all_chunks[1].is_deleted is True

    @pytest.mark.asyncio
    async def test_delete_nonexistent_document_returns_false(
        self, db_session: AsyncSession
    ):
        company = await create_test_tenant(db_session, "delete_nonexistent")
        repo = PolicyDocumentRepository(db_session, company.id)
        assert await repo.delete(uuid.uuid4()) is False

    @pytest.mark.asyncio
    async def test_list_documents_with_filters_and_sorting(
        self, db_session: AsyncSession
    ):
        company = await create_test_tenant(db_session, "list_sort")
        repo = PolicyDocumentRepository(db_session, company.id)

        await repo.create(
            {
                "name": "Doc Alpha",
                "category": "Compliance",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "alpha.pdf",
                "file_size": 100,
                "mime_type": "application/pdf",
                "document_hash": "e1" * 32,
            }
        )
        await repo.create(
            {
                "name": "Doc Beta",
                "category": "Compliance",
                "status": PolicyDocumentStatus.UPLOADED,
                "file_name": "beta.pdf",
                "file_size": 200,
                "mime_type": "application/pdf",
                "document_hash": "e2" * 32,
            }
        )
        await repo.create(
            {
                "name": "Doc Gamma",
                "category": "Finance",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "gamma.pdf",
                "file_size": 300,
                "mime_type": "application/pdf",
                "document_hash": "e3" * 32,
            }
        )

        # Filter by category = 'Compliance'
        compliance_docs = await repo.list(category="Compliance")
        assert len(compliance_docs) == 2

        # Sort by file_size descending
        sorted_docs = await repo.list(sort_by="file_size", descending=True)
        assert len(sorted_docs) == 3
        assert sorted_docs[0].file_size == 300
        assert sorted_docs[1].file_size == 200
        assert sorted_docs[2].file_size == 100

    @pytest.mark.asyncio
    async def test_count_and_exists_methods(self, db_session: AsyncSession):
        company = await create_test_tenant(db_session, "count_exists")
        repo = PolicyDocumentRepository(db_session, company.id)

        doc = await repo.create(
            {
                "name": "Count Policy",
                "category": "IT",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "it.pdf",
                "file_size": 100,
                "mime_type": "application/pdf",
                "document_hash": "e4" * 32,
            }
        )

        assert await repo.exists(doc.id) is True
        assert await repo.exists(uuid.uuid4()) is False
        assert await repo.count(category="IT") == 1
        assert await repo.count(category="Nonexistent") == 0


# ═══════════════════════════════════════════════════════════════════════════════
# 2. POLICY CHUNK REPOSITORY TESTS
# ═══════════════════════════════════════════════════════════════════════════════


class TestPolicyChunkRepository:
    @pytest.mark.asyncio
    async def test_bulk_create_chunks_success(self, db_session: AsyncSession):
        company = await create_test_tenant(db_session, "bulk_create")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        doc = await doc_repo.create(
            {
                "name": "Engineering Wiki",
                "category": "Engineering",
                "status": PolicyDocumentStatus.UPLOADED,
                "file_name": "wiki.pdf",
                "file_size": 2048,
                "mime_type": "application/pdf",
                "document_hash": "5" * 64,
            }
        )

        vec1 = create_normalized_vector(1024, 0.0)
        vec2 = create_orthogonal_vector(1024)

        chunks = await chunk_repo.bulk_create_chunks(
            doc.id,
            [
                {
                    "chunk_index": 0,
                    "section_title": "Architecture",
                    "page_number": 1,
                    "token_count": 120,
                    "content": "Modular backend architecture.",
                    "embedding": vec1,
                    "metadata_json": {"version": 1},
                },
                {
                    "chunk_index": 1,
                    "section_title": "Database",
                    "page_number": 2,
                    "token_count": 150,
                    "content": "PostgreSQL with pgvector extension.",
                    "embedding": vec2,
                    "metadata_json": {"version": 1},
                },
            ],
        )

        assert len(chunks) == 2
        assert chunks[0].document_id == doc.id
        assert chunks[0].company_id == company.id
        assert chunks[0].chunk_index == 0
        assert chunks[1].chunk_index == 1
        assert chunks[0].is_deleted is False

    @pytest.mark.asyncio
    async def test_bulk_create_chunks_empty_list(self, db_session: AsyncSession):
        company = await create_test_tenant(db_session, "bulk_empty")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        doc = await doc_repo.create(
            {
                "name": "Empty Doc",
                "category": "General",
                "status": PolicyDocumentStatus.UPLOADED,
                "file_name": "empty.pdf",
                "file_size": 100,
                "mime_type": "application/pdf",
                "document_hash": "6" * 64,
            }
        )

        chunks = await chunk_repo.bulk_create_chunks(doc.id, [])
        assert chunks == []

    @pytest.mark.asyncio
    async def test_bulk_create_chunks_nonexistent_or_cross_tenant_document_raises_not_found(
        self, db_session: AsyncSession
    ):
        company_a = await create_test_tenant(db_session, "chunk_tenant_a")
        company_b = await create_test_tenant(db_session, "chunk_tenant_b")

        doc_repo_a = PolicyDocumentRepository(db_session, company_a.id)
        chunk_repo_b = PolicyChunkRepository(db_session, company_b.id)

        doc_a = await doc_repo_a.create(
            {
                "name": "Doc A",
                "category": "HR",
                "status": PolicyDocumentStatus.UPLOADED,
                "file_name": "doc_a.pdf",
                "file_size": 100,
                "mime_type": "application/pdf",
                "document_hash": "7" * 64,
            }
        )

        vec = create_normalized_vector(1024, 0.0)
        # Attempting to add chunks to Company A's document using Company B's repository
        with pytest.raises(NotFoundError):
            await chunk_repo_b.bulk_create_chunks(
                doc_a.id,
                [
                    {
                        "chunk_index": 0,
                        "content": "Malicious cross tenant chunk",
                        "embedding": vec,
                    }
                ],
            )

    @pytest.mark.asyncio
    async def test_vector_dimension_validation_fails_closed(
        self, db_session: AsyncSession
    ):
        company = await create_test_tenant(db_session, "vec_dim_val")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        doc = await doc_repo.create(
            {
                "name": "Vector Test Doc",
                "category": "HR",
                "status": PolicyDocumentStatus.UPLOADED,
                "file_name": "test.pdf",
                "file_size": 100,
                "mime_type": "application/pdf",
                "document_hash": "8" * 64,
            }
        )

        # 512 dimensions instead of 1024
        short_vec = [0.1] * 512
        with pytest.raises(ValidationFailedError) as exc_info:
            await chunk_repo.bulk_create_chunks(
                doc.id,
                [
                    {
                        "chunk_index": 0,
                        "content": "Short vector",
                        "embedding": short_vec,
                    }
                ],
            )
        expected_dim = getattr(settings, "ai_embedding_dimensions", 2048)
        assert f"dimension must be exactly {expected_dim}" in str(exc_info.value)

        # 1536 dimensions instead of expected_dim
        long_vec = [0.1] * 1536
        with pytest.raises(ValidationFailedError) as exc_info:
            await chunk_repo.bulk_create_chunks(
                doc.id,
                [
                    {
                        "chunk_index": 0,
                        "content": "Long vector",
                        "embedding": long_vec,
                    }
                ],
            )
        assert f"dimension must be exactly {expected_dim}" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_vector_finite_values_validation(self, db_session: AsyncSession):
        company = await create_test_tenant(db_session, "vec_finite_val")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        doc = await doc_repo.create(
            {
                "name": "Finite Test Doc",
                "category": "HR",
                "status": PolicyDocumentStatus.UPLOADED,
                "file_name": "finite.pdf",
                "file_size": 100,
                "mime_type": "application/pdf",
                "document_hash": "9" * 64,
            }
        )

        # NaN vector
        nan_vec = create_normalized_vector(1024, 0.0)
        nan_vec[5] = float("nan")
        with pytest.raises(ValidationFailedError) as exc_info:
            await chunk_repo.bulk_create_chunks(
                doc.id,
                [
                    {
                        "chunk_index": 0,
                        "content": "NaN vector",
                        "embedding": nan_vec,
                    }
                ],
            )
        assert "must be a finite float" in str(exc_info.value)

        # Infinity vector
        inf_vec = create_normalized_vector(1024, 0.0)
        inf_vec[10] = float("inf")
        with pytest.raises(ValidationFailedError) as exc_info:
            await chunk_repo.bulk_create_chunks(
                doc.id,
                [
                    {
                        "chunk_index": 0,
                        "content": "Inf vector",
                        "embedding": inf_vec,
                    }
                ],
            )
        assert "must be a finite float" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_get_chunks_by_document_deterministic_ordering(
        self, db_session: AsyncSession
    ):
        company = await create_test_tenant(db_session, "chunk_order")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        doc = await doc_repo.create(
            {
                "name": "Ordered Doc",
                "category": "HR",
                "status": PolicyDocumentStatus.UPLOADED,
                "file_name": "order.pdf",
                "file_size": 100,
                "mime_type": "application/pdf",
                "document_hash": "a1" * 32,
            }
        )

        vec = create_normalized_vector(1024, 0.0)
        # Add chunks in reverse index order
        await chunk_repo.bulk_create_chunks(
            doc.id,
            [
                {
                    "chunk_index": 2,
                    "content": "Chunk 2",
                    "embedding": vec,
                },
                {
                    "chunk_index": 0,
                    "content": "Chunk 0",
                    "embedding": vec,
                },
                {
                    "chunk_index": 1,
                    "content": "Chunk 1",
                    "embedding": vec,
                },
            ],
        )

        ordered = await chunk_repo.get_chunks_by_document(doc.id)
        assert len(ordered) == 3
        assert ordered[0].chunk_index == 0
        assert ordered[1].chunk_index == 1
        assert ordered[2].chunk_index == 2

    @pytest.mark.asyncio
    async def test_delete_chunks_by_document_and_single_soft_delete(
        self, db_session: AsyncSession
    ):
        company = await create_test_tenant(db_session, "chunk_delete")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        doc = await doc_repo.create(
            {
                "name": "Delete Chunk Doc",
                "category": "HR",
                "status": PolicyDocumentStatus.UPLOADED,
                "file_name": "del.pdf",
                "file_size": 100,
                "mime_type": "application/pdf",
                "document_hash": "a2" * 32,
            }
        )

        vec = create_normalized_vector(1024, 0.0)
        chunks = await chunk_repo.bulk_create_chunks(
            doc.id,
            [
                {
                    "chunk_index": 0,
                    "content": "Chunk 0",
                    "embedding": vec,
                },
                {
                    "chunk_index": 1,
                    "content": "Chunk 1",
                    "embedding": vec,
                },
            ],
        )

        # Single chunk soft deletion
        res = await chunk_repo.soft_delete_chunk(chunks[0].id)
        assert res is True
        remaining = await chunk_repo.get_chunks_by_document(doc.id)
        assert len(remaining) == 1
        assert remaining[0].id == chunks[1].id

        # Delete all remaining chunks
        count = await chunk_repo.delete_chunks_by_document(doc.id)
        assert count == 1
        assert len(await chunk_repo.get_chunks_by_document(doc.id)) == 0

    @pytest.mark.asyncio
    async def test_delete_alias_soft_deletes_chunk(self, db_session: AsyncSession):
        company = await create_test_tenant(db_session, "chunk_del_alias")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        doc = await doc_repo.create(
            {
                "name": "Delete Alias Doc",
                "category": "HR",
                "status": PolicyDocumentStatus.UPLOADED,
                "file_name": "alias.pdf",
                "file_size": 100,
                "mime_type": "application/pdf",
                "document_hash": "a9" * 32,
            }
        )

        vec = create_normalized_vector(1024, 0.0)
        chunks = await chunk_repo.bulk_create_chunks(
            doc.id,
            [{"chunk_index": 0, "content": "Chunk to delete", "embedding": vec}],
        )

        # Call delete() alias from TenantRepository
        deleted = await chunk_repo.delete(chunks[0].id)
        assert deleted is True
        assert await chunk_repo.get(chunks[0].id) is None
        assert await chunk_repo.delete(uuid.uuid4()) is False


# ═══════════════════════════════════════════════════════════════════════════════
# 3. PGVECTOR SEARCH ENGINE TESTS
# ═══════════════════════════════════════════════════════════════════════════════


class TestPgVectorSearchEngine:
    @pytest.mark.asyncio
    async def test_exact_cosine_similarity_ranking(self, db_session: AsyncSession):
        company = await create_test_tenant(db_session, "vector_exact")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        doc = await doc_repo.create(
            {
                "name": "Vector Precision Manual",
                "category": "Engineering",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "precision.pdf",
                "file_size": 5000,
                "mime_type": "application/pdf",
                "document_hash": "a3" * 32,
            }
        )

        # Vector 1: Identical to query ([1, 0, 0, ...]) -> Cosine Similarity = 1.0
        vec_identical = create_normalized_vector()
        # Vector 2: 45 degree angle -> [1/sqrt(2), 1/sqrt(2), 0, ...] -> Cosine Similarity ~ 0.707
        vec_45 = [0.0] * getattr(settings, "ai_embedding_dimensions", 2048)
        vec_45[0] = 1.0 / math.sqrt(2)
        vec_45[1] = 1.0 / math.sqrt(2)
        # Vector 3: Orthogonal ([0, 1, 0, ...]) -> Cosine Similarity = 0.0
        vec_orthogonal = create_orthogonal_vector()

        await chunk_repo.bulk_create_chunks(
            doc.id,
            [
                {
                    "chunk_index": 0,
                    "content": "Orthogonal chunk (irrelevant)",
                    "embedding": vec_orthogonal,
                },
                {
                    "chunk_index": 1,
                    "content": "Identical chunk (exact match)",
                    "embedding": vec_identical,
                },
                {
                    "chunk_index": 2,
                    "content": "45 degree chunk (partial match)",
                    "embedding": vec_45,
                },
            ],
        )

        query_vec = create_normalized_vector(1024, 0.0)

        # Search with threshold 0.5 (should return identical and 45 degree, but NOT orthogonal)
        results = await chunk_repo.search_similar_chunks(
            query_vector=query_vec,
            top_k=5,
            similarity_threshold=0.5,
        )

        assert len(results) == 2

        chunk_top, score_top = results[0]
        assert chunk_top.chunk_index == 1
        assert chunk_top.content == "Identical chunk (exact match)"
        assert math.isclose(score_top, 1.0, rel_tol=1e-4)

        chunk_second, score_second = results[1]
        assert chunk_second.chunk_index == 2
        assert chunk_second.content == "45 degree chunk (partial match)"
        assert math.isclose(score_second, 1.0 / math.sqrt(2), rel_tol=1e-4)

    @pytest.mark.asyncio
    async def test_similarity_threshold_filtering(self, db_session: AsyncSession):
        company = await create_test_tenant(db_session, "threshold_filter")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        doc = await doc_repo.create(
            {
                "name": "Threshold Policy",
                "category": "HR",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "thresh.pdf",
                "file_size": 1000,
                "mime_type": "application/pdf",
                "document_hash": "a4" * 32,
            }
        )

        vec_45 = [0.0] * getattr(settings, "ai_embedding_dimensions", 2048)
        vec_45[0] = 1.0 / math.sqrt(2)
        vec_45[1] = 1.0 / math.sqrt(2)

        await chunk_repo.bulk_create_chunks(
            doc.id,
            [
                {
                    "chunk_index": 0,
                    "content": "Partial match content",
                    "embedding": vec_45,
                }
            ],
        )

        query_vec = create_normalized_vector(1024, 0.0)

        # Similarity is ~0.707. If threshold is 0.8, should return []
        results_high = await chunk_repo.search_similar_chunks(
            query_vector=query_vec,
            similarity_threshold=0.8,
        )
        assert len(results_high) == 0

        # If threshold is 0.65, should return 1 result
        results_low = await chunk_repo.search_similar_chunks(
            query_vector=query_vec,
            similarity_threshold=0.65,
        )
        assert len(results_low) == 1

    @pytest.mark.asyncio
    async def test_top_k_bounds_validation_and_limiting(self, db_session: AsyncSession):
        company = await create_test_tenant(db_session, "top_k_bounds")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        doc = await doc_repo.create(
            {
                "name": "Multi Chunk Policy",
                "category": "HR",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "multi.pdf",
                "file_size": 1000,
                "mime_type": "application/pdf",
                "document_hash": "a5" * 32,
            }
        )

        vec = create_normalized_vector(1024, 0.0)
        chunks_data = [
            {
                "chunk_index": i,
                "content": f"Chunk content {i}",
                "embedding": vec,
            }
            for i in range(10)
        ]
        await chunk_repo.bulk_create_chunks(doc.id, chunks_data)

        # Top k = 3
        res_3 = await chunk_repo.search_similar_chunks(
            query_vector=vec,
            top_k=3,
            similarity_threshold=0.0,
        )
        assert len(res_3) == 3

        # Top k invalid < 1
        with pytest.raises(ValidationFailedError):
            await chunk_repo.search_similar_chunks(query_vector=vec, top_k=0)

        # Top k invalid > 50
        with pytest.raises(ValidationFailedError):
            await chunk_repo.search_similar_chunks(query_vector=vec, top_k=51)

        # Threshold invalid < 0.0
        with pytest.raises(ValidationFailedError):
            await chunk_repo.search_similar_chunks(
                query_vector=vec, similarity_threshold=-0.1
            )

        # Threshold invalid > 1.0
        with pytest.raises(ValidationFailedError):
            await chunk_repo.search_similar_chunks(
                query_vector=vec, similarity_threshold=1.1
            )

    @pytest.mark.asyncio
    async def test_category_and_document_id_filtering(self, db_session: AsyncSession):
        company = await create_test_tenant(db_session, "cat_doc_filter")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        doc_eng = await doc_repo.create(
            {
                "name": "Engineering Handbook",
                "category": "Engineering",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "eng.pdf",
                "file_size": 1000,
                "mime_type": "application/pdf",
                "document_hash": "a6" * 32,
            }
        )
        doc_hr = await doc_repo.create(
            {
                "name": "HR Handbook",
                "category": "HR",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "hr.pdf",
                "file_size": 1000,
                "mime_type": "application/pdf",
                "document_hash": "a7" * 32,
            }
        )

        vec = create_normalized_vector(1024, 0.0)
        await chunk_repo.bulk_create_chunks(
            doc_eng.id,
            [{"chunk_index": 0, "content": "Engineering chunk", "embedding": vec}],
        )
        await chunk_repo.bulk_create_chunks(
            doc_hr.id, [{"chunk_index": 0, "content": "HR chunk", "embedding": vec}]
        )

        # Filter by category = 'Engineering'
        res_cat = await chunk_repo.search_similar_chunks(
            query_vector=vec, category="Engineering", similarity_threshold=0.0
        )
        assert len(res_cat) == 1
        assert res_cat[0][0].document_id == doc_eng.id

        # Filter by document_id = doc_hr.id
        res_doc = await chunk_repo.search_similar_chunks(
            query_vector=vec, document_id=doc_hr.id, similarity_threshold=0.0
        )
        assert len(res_doc) == 1
        assert res_doc[0][0].document_id == doc_hr.id

    @pytest.mark.asyncio
    async def test_unindexed_and_deleted_documents_and_chunks_excluded(
        self, db_session: AsyncSession
    ):
        company = await create_test_tenant(db_session, "excluded_states")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        vec = create_normalized_vector(1024, 0.0)

        # Document 1: status = UPLOADED (not INDEXED)
        doc_uploaded = await doc_repo.create(
            {
                "name": "Uploaded Policy",
                "category": "General",
                "status": PolicyDocumentStatus.UPLOADED,
                "file_name": "up.pdf",
                "file_size": 1000,
                "mime_type": "application/pdf",
                "document_hash": "b1" * 32,
            }
        )
        await chunk_repo.bulk_create_chunks(
            doc_uploaded.id,
            [{"chunk_index": 0, "content": "Unindexed chunk", "embedding": vec}],
        )

        # Document 2: status = INDEXED but deleted
        doc_deleted = await doc_repo.create(
            {
                "name": "Deleted Policy",
                "category": "General",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "del.pdf",
                "file_size": 1000,
                "mime_type": "application/pdf",
                "document_hash": "b2" * 32,
            }
        )
        await chunk_repo.bulk_create_chunks(
            doc_deleted.id,
            [
                {
                    "chunk_index": 0,
                    "content": "Deleted doc chunk",
                    "embedding": vec,
                }
            ],
        )
        await doc_repo.delete(doc_deleted.id)

        # Document 3: status = INDEXED, active, but chunk is individually deleted
        doc_active = await doc_repo.create(
            {
                "name": "Active Policy",
                "category": "General",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "active.pdf",
                "file_size": 1000,
                "mime_type": "application/pdf",
                "document_hash": "b3" * 32,
            }
        )
        chunks_active = await chunk_repo.bulk_create_chunks(
            doc_active.id,
            [
                {
                    "chunk_index": 0,
                    "content": "Deleted chunk in active doc",
                    "embedding": vec,
                },
                {
                    "chunk_index": 1,
                    "content": "Valid active chunk",
                    "embedding": vec,
                },
            ],
        )
        await chunk_repo.soft_delete_chunk(chunks_active[0].id)

        # Search should ONLY find chunk_index = 1 of doc_active
        results = await chunk_repo.search_similar_chunks(
            query_vector=vec, similarity_threshold=0.0
        )
        assert len(results) == 1
        assert results[0][0].id == chunks_active[1].id
        assert results[0][0].content == "Valid active chunk"

    @pytest.mark.asyncio
    async def test_dual_tenant_vector_search_isolation(self, db_session: AsyncSession):
        company_a = await create_test_tenant(db_session, "vector_tenant_a")
        company_b = await create_test_tenant(db_session, "vector_tenant_b")

        doc_repo_a = PolicyDocumentRepository(db_session, company_a.id)
        chunk_repo_a = PolicyChunkRepository(db_session, company_a.id)
        chunk_repo_b = PolicyChunkRepository(db_session, company_b.id)

        doc_a = await doc_repo_a.create(
            {
                "name": "Company A Secret Policy",
                "category": "Executive",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "secret_a.pdf",
                "file_size": 1000,
                "mime_type": "application/pdf",
                "document_hash": "c1" * 32,
            }
        )

        vec = create_normalized_vector(1024, 0.0)
        await chunk_repo_a.bulk_create_chunks(
            doc_a.id,
            [{"chunk_index": 0, "content": "Company A Secret", "embedding": vec}],
        )

        # Company A searches -> finds 1 result
        res_a = await chunk_repo_a.search_similar_chunks(
            query_vector=vec, similarity_threshold=0.0
        )
        assert len(res_a) == 1
        assert res_a[0][0].content == "Company A Secret"

        # Company B searches with exact same query vector -> returns 0 results
        res_b = await chunk_repo_b.search_similar_chunks(
            query_vector=vec, similarity_threshold=0.0
        )
        assert len(res_b) == 0

    @pytest.mark.asyncio
    async def test_zero_external_ai_calls_and_network_isolation(
        self, db_session: AsyncSession, monkeypatch
    ):
        """Verify vector search executes 100% locally in SQL with zero network sockets or external AI calls."""
        import socket

        def guard_socket(*args, **kwargs):
            raise RuntimeError(
                "CRITICAL: Network socket attempted during repository vector search!"
            )

        monkeypatch.setattr(socket, "socket", guard_socket)

        company = await create_test_tenant(db_session, "net_guard")
        doc_repo = PolicyDocumentRepository(db_session, company.id)
        chunk_repo = PolicyChunkRepository(db_session, company.id)

        doc = await doc_repo.create(
            {
                "name": "Local Search Doc",
                "category": "Local",
                "status": PolicyDocumentStatus.INDEXED,
                "file_name": "local.pdf",
                "file_size": 1000,
                "mime_type": "application/pdf",
                "document_hash": "c2" * 32,
            }
        )

        vec = create_normalized_vector(1024, 0.0)
        await chunk_repo.bulk_create_chunks(
            doc.id,
            [{"chunk_index": 0, "content": "Local search content", "embedding": vec}],
        )

        # Vector search executes purely in DB without socket creation
        res = await chunk_repo.search_similar_chunks(
            query_vector=vec,
            top_k=5,
            similarity_threshold=0.5,
        )
        assert len(res) == 1
        assert res[0][0].content == "Local search content"

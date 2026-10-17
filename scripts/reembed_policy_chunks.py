#!/usr/bin/env python3
"""
TalentForge AI — Safe Policy Chunks Re-embedding CLI Script
===========================================================
Executes tenant-scoped batch re-embedding of policy chunks for NVIDIA NIM
migration from legacy 1024-dim models to 2048-dim Nemotron-3 embeddings.

Usage:
    python scripts/reembed_policy_chunks.py --company-id <UUID> [--batch-size 20] [--dry-run]
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Company
from app.db.session import AsyncSessionLocal
from app.services.policy_rag.reembedding import PolicyReembeddingService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("reembed_policy_chunks")


async def main() -> int:
    parser = argparse.ArgumentParser(
        description="Migrate and re-embed tenant policy chunks to 2048-dim vector space."
    )
    parser.add_argument(
        "--company-id",
        required=True,
        type=str,
        help="UUID of the tenant company to re-embed.",
    )
    parser.add_argument(
        "--model",
        default="nvidia/nemotron-3-embed-1b",
        help="Target embedding model (default: nvidia/nemotron-3-embed-1b).",
    )
    parser.add_argument(
        "--dimensions",
        default=2048,
        type=int,
        help="Target vector dimensions (default: 2048).",
    )
    parser.add_argument(
        "--batch-size",
        default=20,
        type=int,
        help="Batch size for embeddings (default: 20).",
    )
    parser.add_argument(
        "--max-chunks",
        default=None,
        type=int,
        help="Maximum chunks to process in this run.",
    )
    parser.add_argument(
        "--force-all",
        action="store_true",
        help="Force re-embedding of already migrated chunks.",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Only verify consistency without re-embedding.",
    )

    args = parser.parse_args()

    try:
        tenant_uuid = uuid.UUID(args.company_id)
    except ValueError:
        logger.error("Invalid company-id UUID: %s", args.company_id)
        return 1

    service = PolicyReembeddingService()

    async with AsyncSessionLocal() as session:
        # Verify tenant exists
        company_res = await session.execute(
            select(Company).where(Company.id == tenant_uuid)
        )
        company = company_res.scalar_one_or_none()
        if not company:
            logger.error("Tenant company %s not found in database.", tenant_uuid)
            return 1

        logger.info("Target tenant: %s (%s)", company.name, company.id)

        if args.verify_only:
            logger.info("Executing consistency scan...")
            is_consistent, report = await service.verify_tenant_vector_space_consistency(
                session, tenant_uuid, args.model, args.dimensions
            )
            logger.info(
                "Consistency report: consistent=%s, total=%d, inconsistencies=%d",
                is_consistent,
                report["total_chunks"],
                report["inconsistent_count"],
            )
            return 0 if is_consistent else 2

        logger.info(
            "Starting re-embedding run with model=%s, dimensions=%d, batch_size=%d...",
            args.model,
            args.dimensions,
            args.batch_size,
        )

        progress = await service.reembed_tenant_chunks(
            db=session,
            company_id=tenant_uuid,
            target_model=args.model,
            target_dimensions=args.dimensions,
            batch_size=args.batch_size,
            max_chunks=args.max_chunks,
            force_all=args.force_all,
        )

        logger.info("=" * 60)
        logger.info("Re-embedding summary for tenant %s:", tenant_uuid)
        logger.info("  Total chunks found:       %d", progress.total_chunks)
        logger.info("  Chunks processed:         %d", progress.processed_chunks)
        logger.info("  Chunks re-embedded:       %d", progress.reembedded_chunks)
        logger.info("  Chunks skipped:           %d", progress.skipped_chunks)
        logger.info("  Chunks failed:            %d", progress.failed_chunks)
        logger.info("  Batches executed:         %d", progress.batch_count)
        logger.info("  Success status:           %s", progress.is_success)
        logger.info("=" * 60)

        if not progress.is_success:
            for err in progress.errors[:5]:
                logger.error("  Error sample: %s", err)
            return 1

        await session.commit()
        return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

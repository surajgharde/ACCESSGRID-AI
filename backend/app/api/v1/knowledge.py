"""Source-backed civic knowledge retrieval and ingestion."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, require_platform_admin
from app.core.errors import ValidationError
from app.db.session import get_db
from app.models.enums import KnowledgeProvenance
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.schemas.common import Page
from app.schemas.knowledge import (
    KnowledgeCitationOut,
    KnowledgeDocumentOut,
    KnowledgeSearchOut,
)
from app.services.knowledge import ingest_knowledge_document, search_knowledge

router = APIRouter(tags=["civic knowledge"])


@router.get("/knowledge/search", response_model=KnowledgeSearchOut)
async def search_civic_knowledge(
    q: str = Query(min_length=3, max_length=300),
    limit: int = Query(5, ge=1, le=10),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSearchOut:
    result = await search_knowledge(db, q, limit=limit)
    citations = [
        KnowledgeCitationOut(
            document_id=str(item.document.id),
            title=item.document.title,
            publisher=item.document.publisher,
            source_url=item.document.source_url,
            published_at=item.document.published_at.isoformat()
            if item.document.published_at
            else None,
            provenance=item.document.provenance.value,
            chunk_index=item.chunk.chunk_index,
            relevance=item.score,
            excerpt=item.chunk.content[:1000],
        )
        for item in result.chunks
    ]
    if citations:
        answer = " ".join(
            f"{citation.excerpt.strip()} [{index}]"
            for index, citation in enumerate(citations[:3], start=1)
        )
    else:
        answer = (
            "Insufficient verified civic source material is available for this question. "
            "No answer was generated."
        )
    return KnowledgeSearchOut(
        query=q,
        evidence_status=result.evidence_status,
        note=result.note,
        answer=answer,
        citations=citations,
    )


@router.post("/admin/knowledge/documents", response_model=KnowledgeDocumentOut, status_code=201)
async def upload_knowledge_document(
    request: Request,
    title: Annotated[str, Form(min_length=3, max_length=300)],
    publisher: Annotated[str, Form(min_length=2, max_length=200)],
    source_url: Annotated[str, Form(min_length=8, max_length=1000)],
    provenance: Annotated[KnowledgeProvenance, Form()],
    file: Annotated[UploadFile, File()],
    published_at: Annotated[date | None, Form()] = None,
    is_demo: Annotated[bool, Form()] = False,
    principal: Principal = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeDocumentOut:
    data = await file.read()
    doc_type = "PDF" if (file.content_type or "").lower() == "application/pdf" or data[:4] == b"%PDF" else "TEXT"
    document = await ingest_knowledge_document(
        db,
        title=title,
        publisher=publisher,
        source_url=source_url,
        provenance=provenance,
        content=data,
        doc_type=doc_type,
        published_at=published_at,
        admin_id=principal.id,
        is_demo=is_demo,
        request_id=getattr(request.state, "request_id", None),
    )
    chunk_count = await db.scalar(
        select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.document_id == document.id)
    )
    return KnowledgeDocumentOut(
        id=document.id,
        title=document.title,
        source_url=document.source_url,
        publisher=document.publisher,
        published_at=document.published_at,
        doc_type=document.doc_type,
        provenance=document.provenance.value,
        is_demo=document.is_demo,
        created_at=document.created_at,
        chunk_count=int(chunk_count or 0),
    )


@router.get("/admin/knowledge/documents", response_model=Page[KnowledgeDocumentOut])
async def list_knowledge_documents(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: Principal = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> Page[KnowledgeDocumentOut]:
    total = await db.scalar(select(func.count(KnowledgeDocument.id)))
    rows = (
        await db.execute(
            select(KnowledgeDocument)
            .order_by(KnowledgeDocument.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    counts = {
        row[0]: int(row[1])
        for row in (
            await db.execute(
                select(KnowledgeChunk.document_id, func.count(KnowledgeChunk.id)).group_by(
                    KnowledgeChunk.document_id
                )
            )
        ).all()
    }
    items = [
        KnowledgeDocumentOut(
            id=doc.id,
            title=doc.title,
            source_url=doc.source_url,
            publisher=doc.publisher,
            published_at=doc.published_at,
            doc_type=doc.doc_type,
            provenance=doc.provenance.value,
            is_demo=doc.is_demo,
            created_at=doc.created_at,
            chunk_count=counts.get(doc.id, 0),
        )
        for doc in rows
    ]
    return Page[KnowledgeDocumentOut].build(items, page, page_size, int(total or 0))

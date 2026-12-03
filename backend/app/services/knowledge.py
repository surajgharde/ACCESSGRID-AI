"""Source-backed civic knowledge ingestion and RAG retrieval."""

from __future__ import annotations

import hashlib
import io
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import date

from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import GeminiGateway
from app.core.config import get_settings
from app.core.errors import AIUnavailableError, ValidationError
from app.models.enums import KnowledgeProvenance
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.services.audit import record_audit

logger = logging.getLogger(__name__)

CHUNK_SIZE = 900
CHUNK_OVERLAP = 120


@dataclass
class RetrievedChunk:
    chunk: KnowledgeChunk
    document: KnowledgeDocument
    score: float


@dataclass
class KnowledgeSearchResult:
    chunks: list[RetrievedChunk]
    evidence_status: str
    note: str

    def to_context(self) -> str:
        if not self.chunks:
            return "No verified reference material was retrieved."
        blocks = []
        for idx, item in enumerate(self.chunks, start=1):
            provenance = item.document.provenance.value if hasattr(item.document.provenance, "value") else item.document.provenance
            blocks.append(
                f"[{idx}] {item.document.title} — {item.document.publisher} "
                f"({item.document.source_url}, provenance={provenance})\n{item.chunk.content}"
            )
        return "\n\n".join(blocks)


def extract_text(content: bytes, doc_type: str) -> str:
    if doc_type.upper() == "PDF" or content[:4] == b"%PDF":
        try:
            reader = PdfReader(io.BytesIO(content))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception as exc:  # noqa: BLE001
            raise ValidationError("Could not extract text from PDF") from exc
    else:
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValidationError("Text documents must be UTF-8 encoded") from exc
    cleaned = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(cleaned) < 20:
        raise ValidationError("Document contains insufficient extractable text")
    return cleaned


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        if end < len(text):
            boundary = text.rfind("\n", start + chunk_size // 2, end)
            if boundary > start:
                end = boundary
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


async def ingest_knowledge_document(
    db: AsyncSession,
    *,
    title: str,
    publisher: str,
    source_url: str,
    provenance: KnowledgeProvenance,
    content: bytes,
    doc_type: str,
    published_at: date | None,
    admin_id: uuid.UUID,
    is_demo: bool = False,
    request_id: str | None = None,
) -> KnowledgeDocument:
    if not source_url.startswith(("http://", "https://")):
        raise ValidationError("A verifiable source URL is required")
    if provenance == KnowledgeProvenance.SYNTHETIC_DEMO and not is_demo:
        raise ValidationError("Synthetic documents must be explicitly marked as demo")
    settings = get_settings()
    if settings.gemini_embedding_dimensions != 768:
        raise ValidationError(
            "Knowledge embeddings require GEMINI_EMBEDDING_DIMENSIONS=768 for this deployment"
        )
    checksum = hashlib.sha256(content).hexdigest()
    existing = await db.execute(
        select(KnowledgeDocument).where(KnowledgeDocument.checksum == checksum)
    )
    if existing.scalar_one_or_none() is not None:
        raise ValidationError("This document has already been ingested", code="DOCUMENT_DUPLICATE")
    text = extract_text(content, doc_type)
    chunks = chunk_text(text)
    gateway = GeminiGateway(settings)
    embedding = await gateway.embed_texts(chunks, task_type="RETRIEVAL_DOCUMENT")
    document = KnowledgeDocument(
        title=title.strip()[:300],
        source_url=source_url.strip()[:1000],
        publisher=publisher.strip()[:200],
        published_at=published_at,
        doc_type=doc_type.upper()[:64],
        provenance=provenance,
        checksum=checksum,
        is_demo=is_demo,
        ingested_by=admin_id,
        document_metadata={"chunk_count": len(chunks), "embedding_mode": embedding.mode},
    )
    db.add(document)
    await db.flush()
    for index, (content_chunk, vector) in enumerate(zip(chunks, embedding.vectors, strict=True)):
        db.add(
            KnowledgeChunk(
                document_id=document.id,
                chunk_index=index,
                content=content_chunk,
                embedding=vector,
                token_count=max(1, len(content_chunk) // 4),
            )
        )
    await record_audit(
        db,
        action="KNOWLEDGE_INGESTED",
        entity_type="knowledge_document",
        entity_id=document.id,
        actor_user_id=admin_id,
        after={
            "title": document.title,
            "source_url": document.source_url,
            "provenance": provenance.value,
            "chunks": len(chunks),
        },
        request_id=request_id,
    )
    await db.commit()
    await db.refresh(document)
    return document


async def search_knowledge(
    db: AsyncSession, query: str, *, limit: int = 5, include_demo: bool = True
) -> KnowledgeSearchResult:
    if not query or len(query.strip()) < 3:
        return KnowledgeSearchResult([], "INSUFFICIENT_QUERY", "Query is too short")
    settings = get_settings()
    try:
        embedding = await GeminiGateway(settings).embed_texts(
            [query], task_type="RETRIEVAL_QUERY"
        )
    except AIUnavailableError as exc:
        return KnowledgeSearchResult(
            [], "EMBEDDING_UNAVAILABLE", f"Semantic retrieval unavailable: {exc.message}"
        )
    vector = embedding.vectors[0]
    distance = KnowledgeChunk.embedding.cosine_distance(vector)
    stmt = (
        select(KnowledgeChunk, KnowledgeDocument, distance.label("distance"))
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
        .where(KnowledgeChunk.embedding.is_not(None), KnowledgeDocument.provenance != KnowledgeProvenance.SYNTHETIC_DEMO)
        if not include_demo
        else select(KnowledgeChunk, KnowledgeDocument, distance.label("distance"))
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
        .where(KnowledgeChunk.embedding.is_not(None))
    )
    stmt = stmt.order_by(distance).limit(limit)
    rows = (await db.execute(stmt)).all()
    chunks: list[RetrievedChunk] = []
    for chunk, document, dist in rows:
        score = max(0.0, 1.0 - float(dist or 0.0))
        if score < 0.15:
            continue
        chunks.append(RetrievedChunk(chunk=chunk, document=document, score=round(score, 4)))
    if not chunks:
        return KnowledgeSearchResult(
            [],
            "INSUFFICIENT_EVIDENCE",
            "No sufficiently relevant verified civic source was found.",
        )
    return KnowledgeSearchResult(chunks, "SUPPORTED", "Citations are limited to ingested source documents.")

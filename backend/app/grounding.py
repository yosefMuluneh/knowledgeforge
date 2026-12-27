"""Build bounded, identifiable evidence for grounded answer generation."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Source:
    source_id: str
    chunk_id: UUID
    document_id: UUID
    filename: str
    page_number: int
    content: str


def build_sources(
    hits: list[dict],
    *,
    max_chars: int = 12000,
) -> list[Source]:
    if max_chars < 1:
        raise ValueError("max_chars must be positive")

    sources: list[Source] = []
    seen: set[UUID] = set()
    remaining = max_chars

    for hit in hits:
        chunk_id = UUID(str(hit["id"]))
        content = hit["content"].strip()

        if chunk_id in seen or not content:
            continue

        if len(content) > remaining:
            continue

        sources.append(
            Source(
                source_id=f"S{len(sources) + 1}",
                chunk_id=chunk_id,
                document_id=UUID(str(hit["document_id"])),
                filename=hit["filename"],
                page_number=hit["page_number"],
                content=content,
            )
        )
        seen.add(chunk_id)
        remaining -= len(content)

    return sources


def format_context(sources: list[Source]) -> str:
    return "\n\n".join(
        f"[{source.source_id}] {source.filename}, page {source.page_number}\n{source.content}"
        for source in sources
    )

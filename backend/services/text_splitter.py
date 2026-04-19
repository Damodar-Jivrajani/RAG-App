"""
Recursive character text splitter.
Splits text hierarchically: paragraphs → sentences → words → characters.
Mirrors the behaviour of LangChain's RecursiveCharacterTextSplitter.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any

_SEPARATORS = ["\n\n", "\n", ". ", "! ", "? ", "; ", ", ", " ", ""]


@dataclass
class Chunk:
    text: str
    metadata: dict = field(default_factory=dict)
    index: int = 0


def _merge_splits(
    splits: list[str],
    separator: str,
    chunk_size: int,
    chunk_overlap: int,
) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    sep_len = len(separator)

    for split in splits:
        split_len = len(split)
        addition = split_len + (sep_len if current else 0)

        if current_len + addition > chunk_size and current:
            chunk = separator.join(current).strip()
            if chunk:
                chunks.append(chunk)
            # Trim front until within overlap budget
            while current and current_len > chunk_overlap:
                current_len -= len(current[0]) + sep_len
                current.pop(0)

        current.append(split)
        current_len += split_len + (sep_len if len(current) > 1 else 0)

    if current:
        chunk = separator.join(current).strip()
        if chunk:
            chunks.append(chunk)

    return chunks


def _split_recursive(
    text: str,
    separators: list[str],
    chunk_size: int,
    chunk_overlap: int,
) -> list[str]:
    final_chunks: list[str] = []

    # Find the first separator present in the text
    separator = separators[-1]
    new_separators: list[str] = []
    for i, sep in enumerate(separators):
        if sep == "" or sep in text:
            separator = sep
            new_separators = separators[i + 1:]
            break

    splits = [s for s in text.split(separator) if s.strip()]
    good_splits: list[str] = []

    for split in splits:
        if len(split) < chunk_size:
            good_splits.append(split)
        else:
            if good_splits:
                final_chunks.extend(
                    _merge_splits(good_splits, separator, chunk_size, chunk_overlap)
                )
                good_splits = []

            if not new_separators:
                # Force-split by character
                for i in range(0, len(split), chunk_size - chunk_overlap):
                    final_chunks.append(split[i : i + chunk_size])
            else:
                final_chunks.extend(
                    _split_recursive(split, new_separators, chunk_size, chunk_overlap)
                )

    if good_splits:
        final_chunks.extend(
            _merge_splits(good_splits, separator, chunk_size, chunk_overlap)
        )

    return final_chunks


def split_document(
    text: str,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
    metadata: dict[str, Any] | None = None,
) -> list[Chunk]:
    """
    Split document text into overlapping chunks.

    Returns a list of Chunk objects, each with text, index, and merged metadata.
    """
    if not text or not text.strip():
        return []

    raw = _split_recursive(text.strip(), _SEPARATORS, chunk_size, chunk_overlap)

    base_meta = metadata or {}
    return [
        Chunk(
            text=chunk.strip(),
            metadata={**base_meta, "chunk_index": i, "chunk_size": len(chunk)},
            index=i,
        )
        for i, chunk in enumerate(raw)
        if chunk.strip()
    ]

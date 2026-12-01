from typing import List

CHUNK_SIZE = 900  # characters; keeps policy clauses together without huge context
CHUNK_OVERLAP = 120

def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> List[str]:
    text = "\n".join(line.strip() for line in text.replace("\r", "\n").split("\n") if line.strip())
    if not text:
        return []
    if size <= 0 or overlap < 0 or overlap >= size:
        raise ValueError("size must be positive and overlap must be between 0 and size")
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            # Prefer a paragraph or sentence boundary close to the target.
            boundary = max(text.rfind("\n", start, end), text.rfind(". ", start, end))
            if boundary > start + size // 2:
                end = boundary + (1 if text[boundary] == "\n" else 2)
        part = text[start:end].strip()
        if part:
            chunks.append(part)
        if end >= len(text):
            break
        start = max(start + 1, end - overlap)
    return chunks

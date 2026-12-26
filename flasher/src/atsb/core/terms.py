# Copyright (c) 2026 Rieger Gergő and the ATSB contributors
"""The liability text that the user accepts before the first write.

Its only source is the marked part of DISCLAIMER.md, so the window, Help, the command line and the repository cannot differ. Its
version is made of its date and its words: a changed text is asked again, also if somebody forgot to change the date."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .errors import ManagerError
from .fsutil import sha256_bytes

MARKED = re.compile(r"<!-- terms of (\d{4}-\d\d-\d\d):.*?-->\n(.*?)<!-- end of the terms -->", re.S)


@dataclass(frozen=True)
class Terms:
    paragraphs: tuple[str, ...]
    date: str

    @property
    def version(self) -> str:
        """What is recorded, and what the command line wants to have named."""
        return f"{self.date}-" + sha256_bytes("\n\n".join(self.paragraphs).encode())[:8]


def load_terms(file: Path) -> Terms:
    """Raise ManagerError without the text: then nothing may be written."""
    try:
        marked = MARKED.search(file.read_text("utf-8"))
    except (OSError, ValueError) as e:
        raise ManagerError("RESOURCE_CORRUPTED", f"{file.name}: {type(e).__name__}") from e
    paragraphs = tuple(" ".join(p.split()) for p in marked[2].split("\n\n") if p.strip()) if marked else ()
    if not paragraphs:
        raise ManagerError("RESOURCE_CORRUPTED", f"{file.name}: no terms")
    return Terms(paragraphs, marked[1])

# Intake Node

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path

from langgraph.runtime import Runtime
from app.domain import Account, DocType, Document, Issue, RawInput
from ..context import IngestContext
from ..state import IngestState


MIME_BY_EXT = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".pdf": "application/pdf",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
POLICY_NAME_RE = re.compile(
    r"(?<![a-z])sop(?![a-z])|diagram alir|prosedur|kebijakan|pedoman|panduan|q&a|(?<![a-z])faq(?![a-z])",
    re.IGNORECASE,
)


def guess_doc_type(name: str, mime: str) -> DocType | None:
    n = name.lower()
    if mime.startswith("image/"):
        return "bukti"
    if mime == "application/pdf" and "mutasi" in n:
        return "mutasi"
    if mime.endswith("spreadsheetml.sheet") and "cash report" in n:
        return "cash_report"
    if mime.endswith("wordprocessingml.document"):
        return "policy"
    if mime == "application/pdf" and POLICY_NAME_RE.search(n):
        return "policy"
    return None


BANK_NAME_PATTERNS: tuple[tuple[str, Account], ...] = (
    (r"(?<![a-z])jago(?![a-z])", "Bank Jago"),
    (r"(?<![a-z])bri(?![a-z])", "BRI"),
    (r"(?<![a-z])bni(?![a-z])", "BNI"),
    (r"(?<![a-z])(bank\s+)?nusantara(?![a-z])", "Bank Nusantara"),
    (r"(?<![a-z])(bank\s+)?swadaya(?![a-z])", "Bank Swadaya"),
)


def guess_account(name: str) -> Account | None:
    n = name.lower()
    for pattern, account in BANK_NAME_PATTERNS:
        if re.search(pattern, n):
            return account
    if "operasional" in n:
        return "Kas Operasional"
    return None


def normalize(raw: RawInput) -> Document:
    if "path" not in raw:
        raise ValueError("intake only accepts files for now")

    p = Path(raw["path"])
    if not p.is_file():
        raise ValueError(f"file not found: {p.name}")

    mime = MIME_BY_EXT.get(p.suffix.lower())
    if mime is None:
        raise ValueError(f"Unsupported format: {p.name}")

    doc_type = guess_doc_type(p.name, mime)
    if doc_type is None:
        raise ValueError(f"unknown document type: {p.name}")

    account = guess_account(p.name)
    if doc_type in ("mutasi", "cash_report") and account is None:
        raise ValueError(f"unknown account: {p.name}")

    with p.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()

    return Document(
        id=f"doc_{digest[:12]}",
        hash=digest,
        mime=mime,
        doc_type=doc_type,
        account=account,
        source=raw["source"],
        received_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        path=str(p),
        text=None,
    )


# Intake Node
def intake_node(state: IngestState, runtime: Runtime[IngestContext]) -> dict:
    px = runtime.context.px

    with px.node("intake", n_inputs=len(state["inputs"])) as span:
        documents: list[Document] = []
        issues: list[Issue] = []
        seen: dict[str, str] = {}

        for raw in state["inputs"]:
            name = Path(raw.get("path", "")).name or "(text)"
            try:
                doc = normalize(raw)
            except ValueError as e:
                issues.append(Issue(doc_id=None, code="rejected", message=str(e)))
                continue

            if doc["hash"] in seen:
                issues.append(
                    Issue(
                        doc_id=doc["id"],
                        code="duplicate_file",
                        message=f"{name} is identical to {seen[doc['hash']]}",
                    )
                )
                continue

            seen[doc["hash"]] = name
            documents.append(doc)

        span.set_attribute("ctb.n_documents", len(documents))
        span.set_attribute("ctb.n_issues", len(issues))

    return {"documents": documents, "issues": issues}

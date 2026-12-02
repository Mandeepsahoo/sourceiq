import re
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePath
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException, UploadFile
from sqlalchemy.engine import make_url

from app.config import REPOSITORY_ROOT, Settings


MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_REQUEST_BYTES = 30 * 1024 * 1024
MAX_FILES = 10
MAX_BODY_LENGTH = 200_000
MEDIA_TYPES = {
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".png": "image/png", ".txt": "text/plain", ".csv": "text/csv", ".eml": "message/rfc822",
}


@dataclass(frozen=True)
class Document:
    filename: str
    media_type: str
    content: bytes
    role: str = "supplier_response"

    @property
    def digest(self) -> str:
        return sha256(self.content).hexdigest()


@dataclass(frozen=True)
class EmailOriginal:
    sender: str
    recipient: str
    subject: str
    body: str
    message_id: str | None
    attachments: list[Document]


def _filename(value: str) -> str:
    name = PurePath(value.replace("\\", "/")).name
    if not name or len(name) > 255 or re.search(r"[\x00-\x1f\x7f]", name):
        raise HTTPException(422, "Document filenames must be readable and at most 255 characters.")
    return name


def validate_document(filename: str, content: bytes, role: str = "supplier_response") -> Document:
    name = _filename(filename)
    suffix = PurePath(name).suffix.lower()
    if suffix not in MEDIA_TYPES:
        raise HTTPException(415, f"{name} is unsupported. Use XLSX, CSV, PDF, DOCX, JPG, PNG, TXT or EML.")
    if not content:
        raise HTTPException(422, f"{name} is empty. Select the original supplier file.")
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(413, f"{name} is larger than the 10 MB per-file limit.")
    valid = True
    if suffix in {".xlsx", ".docx"}:
        required = "xl/workbook.xml" if suffix == ".xlsx" else "word/document.xml"
        try:
            with ZipFile(BytesIO(content)) as archive:
                names = set(archive.namelist())
                valid = required in names and "[Content_Types].xml" in names
        except BadZipFile:
            valid = False
    elif suffix == ".pdf":
        valid = content.startswith(b"%PDF-")
    elif suffix == ".png":
        valid = content.startswith(b"\x89PNG\r\n\x1a\n")
    elif suffix in {".jpg", ".jpeg"}:
        valid = content.startswith(b"\xff\xd8\xff")
    elif suffix in {".txt", ".csv"}:
        try:
            valid = "\0" not in content.decode("utf-8-sig")
        except UnicodeError:
            valid = False
    if not valid:
        raise HTTPException(415, f"{name} does not match its file type or is unreadable. Upload the original document.")
    return Document(name, MEDIA_TYPES[suffix], content, role)


def check_document_limits(documents: list[Document]) -> None:
    if len(documents) > MAX_FILES or sum(len(document.content) for document in documents) > MAX_REQUEST_BYTES:
        raise HTTPException(413, "A response can contain up to 10 files and 30 MB, including attachments inside email files.")


def read_uploads(files: list[UploadFile]) -> list[Document]:
    if len(files) > MAX_FILES:
        raise HTTPException(413, "Upload at most 10 documents per response.")
    documents = []
    for file in files:
        documents.append(validate_document(file.filename or "", file.file.read(MAX_FILE_BYTES + 1)))
        check_document_limits(documents)
    return documents


def read_email(original: Document) -> EmailOriginal:
    try:
        message = BytesParser(policy=policy.default).parsebytes(original.content)
        if not message.get("From") and not message.get("Subject"):
            raise ValueError("Email envelope missing")
        body_part = message.get_body(preferencelist=("plain", "html"))
        body = body_part.get_content() if body_part is not None else ""
        sender, recipient, subject = (str(message.get(name, "")) for name in ("From", "To", "Subject"))
        message_id = str(message.get("Message-ID", "")).strip() or None
        if len(body) > MAX_BODY_LENGTH:
            raise HTTPException(413, "The email body exceeds 200,000 characters. Submit a shorter response.")
        if len(sender) > 320 or len(recipient) > 320 or len(subject) > 300 or (message_id and len(message_id) > 255):
            raise HTTPException(422, "The original email has an envelope field that exceeds the supported length.")
        attachments = []
        for part in message.iter_attachments():
            name = part.get_filename()
            if name:
                data = part.get_payload(decode=True)
                if data is None:
                    raise ValueError("Attachment could not be decoded")
                attachments.append(validate_document(name, data, "email_attachment"))
                check_document_limits([original, *attachments])
        return EmailOriginal(sender, recipient, subject, body, message_id, attachments)
    except (LookupError, TypeError, ValueError) as exc:
        raise HTTPException(422, f"{original.filename} is unreadable. Upload the original EML message.") from exc


class DocumentStore:
    def __init__(self, settings: Settings):
        database = make_url(settings.database_url).database
        root = Path(database).resolve().parent if database and database != ":memory:" else REPOSITORY_ROOT / "backend/data"
        self.root = (settings.supplier_storage_dir or root / "supplier-objects").resolve()

    def path(self, digest: str) -> Path:
        if not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise HTTPException(503, "The document storage reference is unavailable.")
        path = (self.root / digest[:2] / digest).resolve()
        if not path.is_relative_to(self.root):
            raise HTTPException(503, "The document storage reference is unavailable.")
        return path

    def store(self, document: Document) -> str:
        digest = document.digest
        path = self.path(digest)
        temp_path = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                self.read(digest, len(document.content))
                return digest
            with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
                temp_path = Path(temp.name)
                temp.write(document.content)
            temp_path.replace(path)
        except OSError as exc:
            raise HTTPException(503, "Could not store the original documents. Keep the response and retry.") from exc
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
        return digest

    def read(self, digest: str, size: int) -> bytes:
        try:
            with self.path(digest).open("rb") as file:
                content = file.read(size + 1)
        except OSError as exc:
            raise HTTPException(503, "The original document is unavailable. Restore supplier storage and retry.") from exc
        if len(content) != size or sha256(content).hexdigest() != digest:
            raise HTTPException(503, "The stored document failed its integrity check. Restore the original and retry.")
        return content

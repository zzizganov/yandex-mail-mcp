import hashlib
import imaplib
import ssl
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from email import policy
from email.parser import BytesParser
from pathlib import Path
from threading import BoundedSemaphore
from time import sleep

from imapclient import IMAPClient
from pydantic import BaseModel, Field


class MessageRef(BaseModel):
    account: str
    folder: str = Field(min_length=1, max_length=512)
    uidvalidity: int = Field(gt=0, le=4294967295)
    uid: int = Field(gt=0, le=4294967295)


class Summary(BaseModel):
    reference: MessageRef
    subject: str
    sender: str
    recipient: str
    date: str
    message_id: str
    list_id: str


class Page(BaseModel):
    untrusted_messages: list[Summary]
    next_before_uid: int | None
    uidvalidity: int


class Message(BaseModel):
    untrusted_headers: Summary
    untrusted_body: str | None = None
    body_format: str | None = None


class Folder(BaseModel):
    name: str
    delimiter: str | None
    attributes: list[str]


class Mailbox:
    def __init__(self, login: str, password_file: Path) -> None:
        self.login = login
        self.password_file = password_file
        self.account = hashlib.sha256(login.encode()).hexdigest()
        self.slots = BoundedSemaphore(4)

    @contextmanager
    def connect(self) -> Iterator[IMAPClient]:
        if not self.slots.acquire(timeout=2):
            raise RuntimeError("Mailbox connection limit reached")
        client = None
        try:
            password = self.password_file.read_text().rstrip("\r\n")
            for attempt in range(3):
                try:
                    client = IMAPClient(
                        "imap.yandex.ru",
                        port=993,
                        ssl=True,
                        ssl_context=ssl.create_default_context(),
                        timeout=10,
                        use_uid=True,
                    )
                    break
                except ssl.SSLError:
                    raise RuntimeError("Mailbox TLS failed") from None
                except OSError:
                    if attempt == 2:
                        raise RuntimeError("Mailbox connection failed") from None
                    sleep(0.25 * 2**attempt)
            assert client is not None
            client.login(self.login, password)
            yield client
        except (OSError, imaplib.IMAP4.error, IMAPClient.Error, KeyError, ValueError):
            raise RuntimeError("Mailbox request failed") from None
        finally:
            try:
                if client is not None:
                    client.shutdown()
            except OSError:
                pass
            finally:
                self.slots.release()

    def folders(self) -> list[Folder]:
        with self.connect() as client:
            return [
                Folder(
                    name=name,
                    delimiter=delimiter.decode() if delimiter else None,
                    attributes=[flag.decode("ascii", "replace") for flag in flags],
                )
                for flags, delimiter, name in client.list_folders()
            ][:500]

    @staticmethod
    def _summary(reference: MessageRef, raw: bytes) -> Summary:
        parsed = BytesParser(policy=policy.default).parsebytes(raw, headersonly=True)
        return Summary(
            reference=reference,
            subject=str(parsed.get("Subject", ""))[:512],
            sender=str(parsed.get("From", ""))[:512],
            recipient=str(parsed.get("To", ""))[:512],
            date=str(parsed.get("Date", ""))[:128],
            message_id=str(parsed.get("Message-ID", ""))[:512],
            list_id=str(parsed.get("List-ID", ""))[:512],
        )

    def search(
        self,
        folder: str,
        criteria: list[str | date],
        limit: int,
        before_uid: int | None = None,
        uidvalidity: int | None = None,
    ) -> Page:
        with self.connect() as client:
            selected = client.select_folder(folder, readonly=True)
            validity = int(selected[b"UIDVALIDITY"])
            if before_uid is not None and uidvalidity != validity:
                raise RuntimeError("Mailbox UIDVALIDITY changed or missing")
            newest = min(int(selected[b"UIDNEXT"]), before_uid or 4294967296)
            if newest <= 1:
                return Page(
                    untrusted_messages=[], next_before_uid=None, uidvalidity=validity
                )
            oldest = max(1, newest - 2000)
            matches = client.search(
                ["UID", f"{oldest}:{newest - 1}", *criteria], charset="UTF-8"
            )
            chosen = sorted(matches, reverse=True)[:limit]
            messages = (
                client.fetch(chosen, ["BODY.PEEK[HEADER]<0.16384>"]) if chosen else {}
            )
            return Page(
                untrusted_messages=[
                    self._summary(
                        MessageRef(
                            account=self.account,
                            folder=folder,
                            uidvalidity=validity,
                            uid=uid,
                        ),
                        messages[uid][b"BODY[HEADER]<0>"],
                    )
                    for uid in chosen
                    if uid in messages and b"BODY[HEADER]<0>" in messages[uid]
                ],
                next_before_uid=chosen[-1]
                if len(matches) > limit
                else oldest
                if oldest > 1
                else None,
                uidvalidity=validity,
            )

    def get(self, reference: MessageRef, include_body: bool) -> Message:
        if reference.account != self.account:
            raise RuntimeError("Message belongs to another mailbox account")
        with self.connect() as client:
            selected = client.select_folder(reference.folder, readonly=True)
            if int(selected[b"UIDVALIDITY"]) != reference.uidvalidity:
                raise RuntimeError("Mailbox UIDVALIDITY changed")
            uid = reference.uid
            if not include_body:
                row = client.fetch([uid], ["BODY.PEEK[HEADER]<0.16384>"])[uid]
                return Message(
                    untrusted_headers=self._summary(reference, row[b"BODY[HEADER]<0>"])
                )
            size = client.fetch([uid], ["RFC822.SIZE"])[uid][b"RFC822.SIZE"]
            if size > 2_000_000:
                raise RuntimeError("Message exceeds the body retrieval limit")
            row = client.fetch([uid], ["BODY.PEEK[]<0.2000000>"])[uid]
            raw = row[b"BODY[]<0>"]
            parsed = BytesParser(policy=policy.default).parsebytes(raw)
            part = parsed.get_body(preferencelist=("plain", "html"))
            content = part.get_content(errors="replace") if part else None
            return Message(
                untrusted_headers=self._summary(reference, raw[:16384]),
                untrusted_body=content[:16000] if isinstance(content, str) else None,
                body_format=part.get_content_type() if part else None,
            )

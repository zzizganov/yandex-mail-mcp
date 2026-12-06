from contextlib import nullcontext
from email.message import EmailMessage
from unittest.mock import MagicMock

import pytest

from yandex_mail_mcp.mail import Mailbox, MessageRef


def test_bounded_search_and_cyrillic(monkeypatch, tmp_path):
    mailbox = Mailbox("mail@example.test", tmp_path / "unused")
    imap = MagicMock()
    monkeypatch.setattr(mailbox, "connect", lambda: nullcontext(imap))
    imap.select_folder.return_value = {b"UIDVALIDITY": 9, b"UIDNEXT": 5001}
    imap.search.return_value = [5000, 4999]
    message = EmailMessage()
    message["Subject"] = "Проверка почты"
    imap.fetch.return_value = {5000: {b"BODY[HEADER]<0>": message.as_bytes()}}
    page = mailbox.search("Счета", ["SUBJECT", "Проверка"], 1)
    assert page.next_before_uid == 5000
    assert page.untrusted_messages[0].subject == "Проверка почты"
    imap.select_folder.assert_called_once_with("Счета", readonly=True)
    imap.search.assert_called_once_with(
        ["UID", "3001:5000", "SUBJECT", "Проверка"], charset="UTF-8"
    )
    imap.fetch.assert_called_once_with([5000], ["BODY.PEEK[HEADER]<0.16384>"])
    with pytest.raises(RuntimeError, match="UIDVALIDITY"):
        mailbox.search("Счета", [], 1, before_uid=5000, uidvalidity=8)


def test_reject_stale_reference_before_fetch(monkeypatch, tmp_path):
    mailbox = Mailbox("mail@example.test", tmp_path / "unused")
    imap = MagicMock()
    monkeypatch.setattr(mailbox, "connect", lambda: nullcontext(imap))
    imap.select_folder.return_value = {b"UIDVALIDITY": 9}
    reference = MessageRef(
        account=mailbox.account, folder="INBOX", uidvalidity=8, uid=1
    )
    with pytest.raises(RuntimeError, match="UIDVALIDITY"):
        mailbox.get(reference, include_body=True)
    imap.fetch.assert_not_called()

"""CRUD on one local JSON file, safe against concurrent writers, crashes and bad data."""
from __future__ import annotations

import copy
import json
import os
import secrets
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from filelock import FileLock, Timeout

from .errors import AppError
from .text import clean

STATUSES = ("open", "in_progress", "fixed", "wont_fix")
MAX_REPORTS, MAX_AUDITS, MAX_APPROVALS = 200, 30, 100
APPROVAL_TTL = 600


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _empty() -> dict:
    return {"schema": 1, "next_report": 1, "audits": {}, "reports": {}, "approvals": {}}


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = FileLock(str(self.path) + ".lock", timeout=10)

    def _load(self) -> dict:
        try:
            raw = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return _empty()
        except (OSError, UnicodeDecodeError):
            raise self._corrupt() from None
        try:
            data = json.loads(raw)
            assert data["schema"] == 1 and isinstance(data["next_report"], int)
            assert all(isinstance(data[k], dict) for k in ("audits", "reports", "approvals"))
            assert all(isinstance(r, dict) and {"id", "version", "url", "score", "status", "findings"} <= r.keys() for r in data["reports"].values())
        except (ValueError, KeyError, TypeError, AssertionError, RecursionError):
            raise self._corrupt() from None
        return data

    def _corrupt(self) -> AppError:
        return AppError("STORAGE_CORRUPT", f"The report file '{self.path.name}' is damaged and was left untouched.",
                        "do not retry; tell the user to repair or move that file, then try again.", 500)

    def _save(self, data: dict) -> None:
        handle, temp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
                f.flush()
                os.fsync(f.fileno())
            for attempt in range(5):
                try:
                    os.replace(temp, self.path)
                    break
                except PermissionError:  # Windows: an editor or antivirus holds the file
                    if attempt == 4:
                        raise
                    time.sleep(0.1)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)

    @contextmanager
    def _open(self, write: bool = False):
        try:
            with self._lock:
                data = self._load()
                yield data
                if write:
                    self._save(data)
        except Timeout:
            raise AppError("STORAGE_BUSY", "Another process is using the report file.", "wait a few seconds and call the tool once more.", 503) from None
        except OSError as e:
            raise AppError("STORAGE_ERROR", f"The report file could not be written ({type(e).__name__}).", "do not retry; tell the user to check disk space and file permissions.", 500) from None

    # -- audits (results waiting to be saved) -------------------------------
    def add_audit(self, audit: dict) -> str:
        audit_id = "aud_" + secrets.token_hex(4)
        with self._open(write=True) as data:
            data["audits"][audit_id] = {**audit, "id": audit_id, "audited_at": now_iso()}
            for old in list(data["audits"])[:-MAX_AUDITS]:
                del data["audits"][old]
        return audit_id

    # -- CRUD ---------------------------------------------------------------
    @staticmethod
    def _missing(report_id: str, data: dict) -> AppError:
        known = ", ".join(list(data["reports"])[-5:]) or "none yet"
        return AppError("REPORT_NOT_FOUND", f"There is no report '{clean(report_id, 40)}'. Existing ids: {known}.",
                        "call read_reports with no arguments to list reports, then use an id from that list.", 404)

    def create(self, audit_id: str, title: str = "", note: str = "") -> dict:
        with self._open(write=True) as data:
            audit = data["audits"].get(str(audit_id).strip())
            if not audit:
                latest = next(reversed(data["audits"]), None)
                raise AppError("AUDIT_NOT_FOUND", f"There is no audit '{clean(audit_id, 40)}'." + (f" The newest audit is '{latest}'." if latest else ""),
                               "call audit_webpage first and pass the audit_id it returns.", 404)
            for report in data["reports"].values():
                if report["audit_id"] == audit["id"]:
                    raise AppError("DUPLICATE_REPORT", f"This audit is already saved as {report['id']}.",
                                   f"use update_report(report_id='{report['id']}') to change it, or show_dashboard to show it.", 409)
            if len(data["reports"]) >= MAX_REPORTS:
                raise AppError("STORE_FULL", f"The file already holds {MAX_REPORTS} reports.", "ask the user which old report to delete.", 409)
            report_id = f"R-{data['next_report']:04d}"
            data["next_report"] += 1
            stamp = now_iso()
            report = {
                **{k: copy.deepcopy(audit[k]) for k in ("url", "page_title", "score", "counts", "findings", "readability", "warnings", "audited_at")},
                "id": report_id, "audit_id": audit["id"], "version": 1, "status": "open",
                "title": clean(title, 120) or clean(audit["page_title"], 120) or clean(audit["url"], 120),
                "note": clean(note, 2000, multiline=True), "created_at": stamp, "updated_at": stamp,
            }
            data["reports"][report_id] = report
            return report

    def get(self, report_id: str) -> dict:
        with self._open() as data:
            report = data["reports"].get(str(report_id).strip().upper())
            if not report:
                raise self._missing(report_id, data)
            return report

    def all(self) -> list[dict]:
        with self._open() as data:
            return list(data["reports"].values())

    def update(self, report_id: str, *, title=None, status=None, note=None, expected_version=None) -> dict:
        if title is None and status is None and note is None:
            raise AppError("NOTHING_TO_UPDATE", "No field to change was given.", "pass at least one of title, status or note.")
        if status is not None and status not in STATUSES:
            raise AppError("INVALID_STATUS", f"'{clean(status, 30)}' is not a status.", "use one of: " + ", ".join(STATUSES) + ".")
        if title is not None and not clean(title, 120):
            raise AppError("INVALID_TITLE", "The title is blank.", "give a title with some text, or leave title out.")
        with self._open(write=True) as data:
            report = data["reports"].get(str(report_id).strip().upper())
            if not report:
                raise self._missing(report_id, data)
            if expected_version is not None and expected_version != report["version"]:
                raise AppError("VERSION_CONFLICT", f"{report['id']} is now version {report['version']}, not {expected_version}.",
                               "call read_reports for this id, check what changed, then retry with the new version.", 409)
            if title is not None:
                report["title"] = clean(title, 120)
            if status is not None:
                report["status"] = status
            if note is not None:
                report["note"] = clean(note, 2000, multiline=True)
            report["version"] += 1
            report["updated_at"] = now_iso()
            return report

    # -- delete, which needs a human ---------------------------------------
    @staticmethod
    def _expire(data: dict) -> None:
        for a in data["approvals"].values():
            if a["status"] == "pending" and time.time() > a["expires"]:
                a["status"] = "expired"

    def request_delete(self, report_id: str) -> dict:
        with self._open(write=True) as data:
            report = data["reports"].get(str(report_id).strip().upper())
            if not report:
                raise self._missing(report_id, data)
            self._expire(data)
            for a in data["approvals"].values():
                if a["status"] == "pending" and a["report_id"] == report["id"] and a["version"] == report["version"]:
                    return a
            if sum(a["status"] == "pending" for a in data["approvals"].values()) >= 10:
                raise AppError("TOO_MANY_PENDING", "Ten deletions are already waiting for approval.", "ask the user to approve or deny those first.", 429)
            approval_id = "apr_" + secrets.token_hex(8)
            approval = {"id": approval_id, "report_id": report["id"], "version": report["version"], "title": report["title"],
                        "status": "pending", "requested_at": now_iso(), "expires": time.time() + APPROVAL_TTL}
            data["approvals"][approval_id] = approval
            for old in list(data["approvals"])[:-MAX_APPROVALS]:
                del data["approvals"][old]
            return approval

    def approvals(self) -> list[dict]:
        with self._open() as data:
            self._expire(data)
            return list(data["approvals"].values())

    def approval(self, approval_id: str) -> dict:
        found = next((a for a in self.approvals() if a["id"] == approval_id), None)
        if not found:
            raise AppError("APPROVAL_NOT_FOUND", "There is no such approval request.", "call delete_report again to create one.", 404)
        return found

    def decide(self, approval_id: str, approve: bool) -> dict:
        """Called only from the owner's web page, never exposed as a tool."""
        with self._open(write=True) as data:
            self._expire(data)
            a = data["approvals"].get(approval_id)
            if not a:
                raise AppError("APPROVAL_NOT_FOUND", "There is no such approval request.", "reload the dashboard.", 404)
            if a["status"] != "pending":
                raise AppError("APPROVAL_CLOSED", f"This request is already {a['status']}.", "reload the dashboard.", 409)
            if not approve:
                a["status"] = "denied"
                return a
            report = data["reports"].get(a["report_id"])
            if not report or report["version"] != a["version"]:
                a["status"] = "stale"  # what the human was shown is no longer what would be deleted
                return a
            del data["reports"][a["report_id"]]
            a["status"] = "approved"
            return a

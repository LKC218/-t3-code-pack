"""Tool release metadata and per-user package versions."""

from contextlib import closing
from dataclasses import dataclass
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = (Path(sys._MEIPASS) if getattr(sys, "frozen", False) else ROOT / "文档") / "T3 Pack 版本记录.md"
PARTS = ("major", "minor", "patch")


def numbers(version):
    if isinstance(version, str) and re.fullmatch(
        r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", version
    ):
        fields = tuple(map(int, version.split(".")))
        if max(fields) <= 65535:
            return fields
    raise ValueError("请输入三段版本号，例如 1.2.3。每段为 0 到 65535 的整数，不加前导零。")


def bump(version, part):
    fields = list(numbers(version))
    i = PARTS.index(part)
    if fields[i] == 65535:
        raise ValueError("该段已达到 65535，无法继续递增。")
    fields[i] += 1
    fields[i + 1 :] = [0] * (2 - i)
    return ".".join(map(str, fields))


class PackageVersions:
    """One local preference per data source and unordered set of project IDs."""

    def __init__(self):
        local = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
        self.path = Path(local) / "T3 Pack" / "package-versions.sqlite3"

    @staticmethod
    def key(home, project_ids):
        # Store neither project identifiers nor the user's T3 directory in clear text.
        source = os.path.normcase(str(home.resolve()))
        scope = json.dumps([source, sorted(project_ids)], separators=(",", ":"))
        return hashlib.sha256(scope.encode("utf-8")).hexdigest()

    def load(self, home, project_ids):
        if not project_ids or not self.path.exists():
            return ""
        key = self.key(home, project_ids)
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            row = db.execute("SELECT version FROM packages WHERE scope = ?", (key,)).fetchone()
        if not row:
            return ""
        numbers(row[0])
        return row[0]

    def save(self, home, project_ids, version):
        if not project_ids:
            raise ValueError("请先选择项目。")
        if version != "":
            numbers(version)
        elif not self.path.exists():
            return
        key = self.key(home, project_ids)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS packages (scope TEXT PRIMARY KEY, version TEXT NOT NULL)")
            if version:
                db.execute(
                    "INSERT INTO packages(scope, version) VALUES(?, ?) "
                    "ON CONFLICT(scope) DO UPDATE SET version=excluded.version",
                    (key, version),
                )
            else:
                db.execute("DELETE FROM packages WHERE scope = ?", (key,))

    def advance(self, home, project_ids, packed_version):
        """Advance only the version used by the completed archive, preserving concurrent edits."""
        next_version = bump(packed_version, "patch")
        key = self.key(home, project_ids)
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=1)) as db, db:
            changed = db.execute(
                "UPDATE packages SET version = ? WHERE scope = ? AND version = ?",
                (next_version, key, packed_version),
            ).rowcount
            if not changed:
                raise ValueError("其他窗口已修改或清除包版本，已保留该设置。")
        return next_version


@dataclass(frozen=True)
class Release:
    version: str
    day: date
    notes: tuple[str, ...]


def parse_history(text):
    title, *entries = text.strip().split("\n## ")
    if title.strip() != "# T3 Pack 版本记录" or not entries:
        raise ValueError("缺少 T3 Pack 版本记录。")
    releases = []
    for entry in entries:
        heading, *lines = entry.splitlines()
        match = re.fullmatch(r"v(\S+) · ([0-9]{4}-[0-9]{2}-[0-9]{2})", heading)
        if not match:
            raise ValueError("版本记录标题无效，请使用 ## v1.2.3 · YYYY-MM-DD")
        version, day = match.groups()
        value = numbers(version)
        if releases and value >= numbers(releases[-1].version):
            raise ValueError("版本号必须从新到旧排列且不能重复。")
        lines = [line.strip() for line in lines if line.strip()]
        if not lines or any(not line.startswith("- ") for line in lines):
            raise ValueError("每个版本至少需要一条更新说明。")
        releases.append(Release(version, date.fromisoformat(day), tuple(line[2:].strip() for line in lines)))
    return tuple(releases)


HISTORY = parse_history(CHANGELOG.read_text(encoding="utf-8"))
VERSION = HISTORY[0].version

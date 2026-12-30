"""Local T3 Code V2 archive engine. Only the new export DB is writable."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
import time
import uuid
import zipfile
from dataclasses import dataclass, asdict, replace
from datetime import datetime
from pathlib import Path, PureWindowsPath

import pyzipper
import t3pack_version as versions

V2 = "orchestration_v2_projection_"
THREADS, MESSAGES = V2 + "threads", V2 + "messages"
FORMAT = "T3Pack/1"
CHUNK = 1024 * 1024
CACHE = frozenset(
    {
        "node_modules",
        ".venv",
        "__pycache__",
        ".next",
        ".nuxt",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".gradle",
        ".cache",
    }
)
ALREADY = {
    ".zip",
    ".rar",
    ".7z",
    ".gz",
    ".mp4",
    ".mp3",
    ".webm",
    ".mkv",
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".mov",
    ".ogg",
    ".woff2",
    ".m4a",
    ".avi",
}
DBNAME = "statev2.sqlite"


def human(size):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return (str(size) if unit == "B" else f"{size:.1f}") + " " + unit
        size /= 1024


def default_home():
    return Path(os.environ.get("T3CODE_HOME") or Path.home() / ".t3").resolve()


def dbfile(home):
    return home / "userdata" / DBNAME


def clean(name, n=56):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", name).strip()[:n].rstrip(". ")
    return name or "untitled"


def slug(uid):
    return hashlib.sha256(uid.encode()).hexdigest()[:12]


def raw(value):
    return json.dumps(value, ensure_ascii=False, indent=2).encode()


def linked(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 1024)


def disk_path(p):
    s = str(p.absolute())
    if os.name != "nt" or s.startswith("\\\\?\\"):
        return s
    return "\\\\?\\UNC\\" + s[2:] if s.startswith("\\\\") else "\\\\?\\" + s


@dataclass(frozen=True)
class Project:
    id: str
    title: str
    root: str
    updated: str
    threads: int
    archived: int
    messages: int

    @property
    def folder(self):
        return f"{clean(self.title)}_{slug(self.id)}"


@dataclass(frozen=True)
class Options:
    files: bool = True
    git: bool = True
    trim: bool = True
    chat: bool = True
    attachments: bool = True
    native: bool = True
    store: bool = False


class Cancelled(Exception):
    pass


class Job:
    def __init__(self, emit=lambda *a: None, cancelled=lambda: False):
        self.emit, self.cancelled = emit, cancelled
        self.last = 0

    def check(self):
        if self.cancelled():
            raise Cancelled()

    def report(self, stage, detail="", percent=-1, force=False):
        self.check()
        now = time.monotonic()
        if force or now - self.last > 0.1:
            self.emit(stage, str(detail), int(percent))
            self.last = now


def catalog(conn, prefix=""):
    rows = conn.execute(f"""
        WITH msg AS (
            SELECT thread_id,count(*) n FROM {prefix}{MESSAGES} GROUP BY thread_id
        )
        SELECT p.project_id,p.title,p.workspace_root,
               max(p.updated_at,coalesce(max(t.updated_at),'')) AS recent,
               count(t.thread_id),sum(t.archived_at IS NOT NULL),coalesce(sum(m.n),0)
        FROM {prefix}projection_projects p LEFT JOIN {prefix}{THREADS} t
          ON t.project_id=p.project_id AND t.deleted_at IS NULL
        LEFT JOIN msg m USING(thread_id)
        WHERE p.deleted_at IS NULL GROUP BY p.project_id
        ORDER BY recent DESC,p.title""")
    return [Project(*r) for r in rows]


def read_projects(home):
    file = dbfile(home)
    if not file.is_file():
        raise ValueError(f"未找到 T3 Code V2 数据库。请选择含 userdata 的 .t3 目录。\n{file}")
    with contextlib.closing(sqlite3.connect(file.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        try:
            return catalog(conn)
        except sqlite3.DatabaseError as e:
            raise ValueError(f"未能读取项目。请确认来源为 T3 Code V2，或退出 T3 后重试。\n{e}") from e


def native_copy(c, job):
    """Rebuild schema, never clone free pages or copy any unrelated project rows."""
    definitions = c.execute("""
        SELECT type,name,tbl_name,sql FROM src.sqlite_master
        WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' ORDER BY rowid""").fetchall()
    fts = {n for typ, n, _, sql in definitions if sql.upper().startswith("CREATE VIRTUAL TABLE")}
    if any(not re.search(r"\busing\s+fts5\s*\(", s, re.I) for typ, n, _, s in definitions if n in fts):
        raise ValueError("未知的虚拟表类型。请取消勾选独立数据库再导出。")

    def shadow(n):
        return any(n.startswith(base + "_") for base in fts)

    tables = [n for typ, n, _, s in definitions if typ == "table" and n not in fts and not shadow(n)]
    for typ, n, table, sql in definitions:
        if typ == "table" and not shadow(n):
            c.execute(sql)

    # Run only full-text insert triggers while copying. Other counters are already materialized.
    def search_trigger(n):
        return n in {"orchestration_v2_message_search_insert", "orchestration_v2_message_cjk_search_insert"}

    for typ, n, _, sql in definitions:
        if typ == "trigger" and search_trigger(n):
            c.execute(sql)
    filters = {
        "effect_sql_migrations": "1",
        "projection_projects": "project_id IN keep_projects",
        V2 + "metadata": "1",
        "orchestration_events": """(aggregate_kind='project' AND stream_id IN keep_projects)
                                   OR (aggregate_kind='thread' AND stream_id IN keep_threads)""",
        "orchestration_command_receipts": """(aggregate_kind='project' AND aggregate_id IN keep_projects)
                                   OR (aggregate_kind='thread' AND aggregate_id IN keep_threads)""",
        V2 + "context_transfers": "source_thread_id IN keep_threads AND target_thread_id IN keep_threads",
    }
    allowed = {
        "orchestration_v2_events",
        "orchestration_v2_command_receipts",
        "orchestration_v2_legacy_imports",
        "orchestration_v2_turn_item_positions",
        "projection_thread_pull_requests",
        "mcp_app_model_context",
    }
    for n in tables:
        if n not in filters and (n.startswith(V2) or n in allowed):
            if not re.fullmatch(r"\w+", n):
                raise ValueError("数据库含无法识别的表名")
            cols = {r[1] for r in c.execute(f'PRAGMA main.table_info("{n}")')}
            if "thread_id" in cols:
                filters[n] = "thread_id IN keep_threads"
            elif n.startswith(V2):
                raise ValueError(f"未识别的 T3 数据表 {n}，请取消独立数据库选项后重试。")
    order = [THREADS] + [n for n in tables if n in filters and n != THREADS]
    for i, n in enumerate(order):
        job.report("生成所选项目的独立数据库", n, 4 + 18 * i / len(order))
        c.execute(f'INSERT INTO main."{n}" SELECT * FROM src."{n}" WHERE {filters[n]}')
    if "orchestration_events" in tables:
        c.execute(
            "DELETE FROM main.sqlite_sequence WHERE name IN ('orchestration_events','orchestration_v2_events')"
        )
        c.execute("""INSERT INTO main.sqlite_sequence SELECT name,seq FROM src.sqlite_sequence
                     WHERE name IN ('orchestration_events','orchestration_v2_events')""")
    # Drop automatic pulls for a copy opened in a new environment.
    if "auto_pull" in {r[1] for r in c.execute("PRAGMA main.table_info('projection_projects')")}:
        c.execute("UPDATE main.projection_projects SET auto_pull=0")
    for typ, n, table, sql in definitions:
        if typ in {"index", "view", "trigger"} and not shadow(table) and not search_trigger(n):
            job.report("重建数据库索引", n, 23)
            c.execute(sql)
    for key in ("user_version", "application_id"):
        val = c.execute("PRAGMA src." + key).fetchone()[0]
        c.execute(f"PRAGMA main.{key}={int(val)}")


def get_assets(home, threads, ref_ids, notes, job):
    base = home / "userdata" / "attachments"
    by_id = {}
    if not base.is_dir() or linked(base.lstat()):
        notes.append("附件目录缺失或为链接，未导出附件。")
        return [], by_id
    prefixes = {re.sub(r"[^A-Za-z0-9_-]", "-", tid) for tid in threads}
    items = []
    for f in base.iterdir():
        job.check()
        # An attachment can be reused in a fork or have a sanitized MCP thread prefix.
        aid = f.name.split(".", 1)[0]
        owner = any(
            aid.startswith(tid + "-")
            and re.match(r"^[0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12}(?:-|$)", aid[len(tid) + 1 :])
            for tid in prefixes
        )
        if aid not in ref_ids and not owner:
            continue
        st = f.lstat()
        if linked(st) or not stat.S_ISREG(st.st_mode):
            continue
        path = "T3/userdata/attachments/" + f.name
        items.append(Entry(path, f, st.st_size, st.st_mtime_ns))
        if aid not in by_id or not f.name.endswith(".txt"):
            by_id[aid] = path
    for aid in sorted(ref_ids - by_id.keys()):
        notes.append("未找到消息附件 " + aid)
    return items, by_id


@dataclass
class Entry:
    name: str
    src: Path | bytes
    size: int
    stamp: int = 0

    @classmethod
    def data(cls, name, data):
        return cls(name, data, len(data))


def collect(home, ids, opts, tmp, notes, job):
    """One SQLite read transaction for the catalog, messages, files list and optional V2 subset."""
    out = tmp / DBNAME
    with contextlib.closing(sqlite3.connect(str(out), uri=True, timeout=8)) as c:
        c.set_progress_handler(lambda: int(job.cancelled()), 25000)
        c.execute("PRAGMA journal_mode=OFF")
        c.execute("PRAGMA synchronous=OFF")
        c.execute("ATTACH DATABASE ? AS src", (dbfile(home).as_uri() + "?mode=ro",))
        c.execute("BEGIN")
        projects = catalog(c, "src.")
        selected = [p for p in projects if p.id in ids]
        if not selected or len(selected) != len(set(ids)):
            raise ValueError("项目列表有变化，请刷新后重新选择。")
        c.execute("CREATE TEMP TABLE keep_projects(id TEXT PRIMARY KEY)")
        c.executemany("INSERT INTO keep_projects VALUES(?)", [(p.id,) for p in selected])
        c.execute("CREATE TEMP TABLE keep_threads(id TEXT PRIMARY KEY)")
        c.execute(f"""INSERT INTO keep_threads SELECT thread_id FROM src.{THREADS}
                      WHERE project_id IN keep_projects AND deleted_at IS NULL""")
        thread_rows = list(
            c.execute(f"""SELECT thread_id,project_id,title,created_at,archived_at,
            json_extract(payload_json,'$.worktreePath') FROM src.{THREADS}
            WHERE thread_id IN keep_threads ORDER BY created_at,thread_id""")
        )
        result, worktrees = [], {}
        if opts.files:
            for tid, pid, _, _, _, work in thread_rows:
                if work:
                    worktrees[work] = pid
            if "tracked_folders_json" in {
                row[1] for row in c.execute("PRAGMA src.table_info('projection_projects')")
            }:
                for title, folders in c.execute(
                    "SELECT title,tracked_folders_json FROM src.projection_projects WHERE project_id IN keep_projects"
                ):
                    for item in json.loads(folders or "[]"):
                        notes.append(f"{title} 另有跟踪目录，请核对是否需要另存 " + str(item.get("path", "")))
        if opts.chat:
            refs = set()
            if opts.attachments:
                refs = {
                    r[0]
                    for r in c.execute(f"""SELECT json_extract(a.value,'$.id')
                         FROM src.{MESSAGES} m, json_each(m.payload_json,'$.attachments') a
                         WHERE m.thread_id IN keep_threads""")
                    if r[0]
                }
                assets, links = get_assets(home, [r[0] for r in thread_rows], refs, notes, job)
                result += assets
            else:
                links = {}
            dirs = {p.id: p.folder for p in selected}
            for i, (tid, pid, title, created, archived, _) in enumerate(thread_rows):
                job.report("整理对话与附件", f"{i + 1} / {len(thread_rows)}", 3)
                lines = [f"# {title}", f"{created}  ·  {'已归档' if archived else '未归档'}", tid]
                for role, when, payload in c.execute(
                    f"""SELECT role,created_at,payload_json FROM src.{MESSAGES}
                         WHERE thread_id=? ORDER BY created_at,rowid""",
                    (tid,),
                ):
                    msg = json.loads(payload)
                    lines += [f"## {role}  ·  {when}", msg.get("text") or ""]
                    for att in msg.get("attachments") or []:
                        name = att.get("name") or "附件"
                        path = links.get(att.get("id"))
                        lines.append(f"[{name}](<../../{path}>)" if path else f"附件未包含 · {name}")
                name = f"对话/{dirs[pid]}/{clean(created[:10])}_{clean(title, 40)}_{slug(tid)}.md"
                data = "\n\n".join(lines).encode("utf-8")
                temp = tmp / (slug(tid) + ".md")
                temp.write_bytes(data)
                result.append(Entry(name, temp, len(data)))
            if opts.native:
                native_copy(c, job)
        c.commit()
        c.execute("DETACH DATABASE src")
        if opts.chat and opts.native:
            job.report("检查独立数据库", "SQLite quick_check", 24, True)
            if c.execute("PRAGMA quick_check").fetchone() != ("ok",) or catalog(c) != selected:
                raise ValueError("独立数据库未通过一致性检查。")
    if opts.chat and opts.native:
        result.append(Entry("T3/userdata/" + DBNAME, out, out.stat().st_size))
    return projects, selected, result, worktrees


def scan_folder(root, prefix, opts, blocked, job, notes, omitted):
    root = root.resolve()
    if root in blocked or root == Path(root.anchor):
        raise ValueError(f"不能打包整个磁盘、T3 数据目录或重叠项目\n{root}")
    if not root.is_dir():
        raise ValueError(f"找不到项目目录，请恢复路径或关闭项目文件选项。\n{root}")
    unity = (root / "ProjectSettings" / "ProjectVersion.txt").is_file()
    pending = [(root, prefix)]
    while pending:
        folder, dest = pending.pop()
        count = 0
        if linked(os.lstat(disk_path(folder))):
            raise ValueError(f"扫描过程中目录变为链接，请重试。\n{folder}")
        with os.scandir(disk_path(folder)) as it:
            for ent in it:
                job.check()
                p = folder / ent.name
                name = dest + "/" + ent.name
                st = ent.stat(follow_symlinks=False)
                low = ent.name.lower()
                if linked(st) or p in blocked or not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)):
                    notes.append("跳过链接、特殊文件或独立目录 " + name)
                    continue
                if (not opts.git and low == ".git") or (
                    opts.trim
                    and stat.S_ISDIR(st.st_mode)
                    and (
                        low in CACHE
                        or (unity and folder == root and low in {"library", "temp", "logs", "obj"})
                    )
                ):
                    omitted.append(name)
                    continue
                count += 1
                if stat.S_ISDIR(st.st_mode):
                    pending.append((p, name))
                else:
                    yield Entry(name, p, st.st_size, st.st_mtime_ns)
        if count == 0:
            yield Entry.data(dest + "/", b"")


def prepare(home, ids, opts, tmp, job, package_version=""):
    if package_version != "":
        versions.numbers(package_version)
    if not ids or not (opts.files or opts.chat):
        raise ValueError("请选择项目与打包内容。")
    opts = replace(
        opts,
        git=opts.git and opts.files,
        trim=opts.trim and opts.files,
        native=opts.native and opts.chat,
        attachments=opts.attachments and opts.chat,
    )
    notes, omitted, wt = [], [], []
    job.report("读取项目快照", "", 1, True)
    try:
        projects, chosen, entries, trees = collect(home, ids, opts, tmp, notes, job)
    except sqlite3.Error as e:
        job.check()
        raise ValueError(f"导出数据库失败。可以关闭独立数据库选项后重试。\n{e}") from e
    if opts.files:
        blocked = {home.resolve(), tmp.resolve()}
        roots = {Path(p.root).resolve() for p in projects if p.root}
        for p in chosen:
            if not p.root or not Path(p.root).is_absolute():
                raise ValueError("项目没有可识别的本地路径 " + p.title)
            root = Path(p.root).resolve()
            if root.is_relative_to(home.resolve()):
                raise ValueError("无法从 T3 私有目录读取项目文件 " + str(root))
            if any(Path(x.root).resolve() == root and x.id not in ids for x in projects):
                notes.append("多个项目共用同一文件目录 " + str(root))
            for item in scan_folder(
                root, "项目/" + p.folder, opts, blocked | (roots - {root}), job, notes, omitted
            ):
                entries.append(item)
                job.report("扫描项目文件", f"{p.title}  ·  {len(entries):,} 项", -1)
        for work, pid in trees.items():
            path = Path(work).resolve()
            if not path.is_relative_to(home / "worktrees") or not path.is_dir() or path == home / "worktrees":
                notes.append("未包含已移除或位于 T3 目录外的工作树 " + work)
                continue
            dest = "T3/" + path.relative_to(home).as_posix()
            if any(t["path"] == dest for t in wt):
                continue
            wt.append(dict(path=dest, original=work, project=pid))
            entries.extend(scan_folder(path, dest, opts, blocked | roots, job, notes, omitted))
    manifest = dict(
        format=FORMAT,
        tool_version=versions.VERSION,
        created=datetime.now().astimezone().isoformat(timespec="seconds"),
        options=asdict(opts),
        projects=[dict(asdict(p), folder=p.folder) for p in chosen],
        worktrees=wt,
        warnings=notes,
        excluded=omitted,
    )
    if package_version:
        manifest["package_version"] = package_version
    return entries, manifest


def version_summary(m):
    package = "v" + m["package_version"] if "package_version" in m else "未设置"
    tool = "v" + m["tool_version"] if "tool_version" in m else "未记录"
    return f"包版本  {package}    ·    打包工具  T3 Pack {tool}    ·    格式  {m['format']}"


def archive_name(package_version=""):
    tag = f"v{package_version}-" if package_version else ""
    return f"T3Pack-{tag}{datetime.now():%Y%m%d-%H%M%S}"


def info_text(m):
    opt = m["options"]
    lines = [
        "T3 Pack  /  手动迁移清单",
        version_summary(m),
        m["created"],
        "",
        "请保留原包。先在打包工具的「验包与解包」中校验，再解到本地新目录。",
        "只打开你信任的项目和数据库。文件、对话及 Git 历史可能含密钥和私人信息。",
        "",
    ]
    for p in m["projects"]:
        lines += [p["title"], "原路径  " + p["root"], "包内目录名  " + p["folder"], ""]
    if opt["files"]:
        lines.append("将「项目」下对应目录的内容放回各自原路径。隐藏文件也要保留。")
        lines.append("请查看 manifest.json 的 excluded、warnings 和 worktrees，核对跳过项与工作树。")
    if opt["chat"]:
        lines.append("「对话」中的 Markdown 可直接阅读。保持相对目录才能打开随附文件。")
        if opt["native"]:
            lines.extend(
                [
                    "T3/userdata 下是按项目重建的实验性 V2 库，不是官方导入文件。",
                    "仅在独立的新环境中测试，退出 T3 及后台服务后，将 T3 目录内容放到空的 .t3 目录。",
                    "不要替换或合并已有数据库，不要混用其他库的 -wal 和 -shm 文件。",
                    "建议先用原机同版本。重新配置提供商、登录账号，检查路径、历史、附件及续聊。",
                    "不含账号、运行中的服务、定时任务或完整提供商会话。运行中状态可能已过时。",
                ]
            )
    return ("\n".join(lines) + "\n").encode("utf-8-sig")


def check_name(name):
    parts = name.removesuffix("/").split("/")
    if (
        "\\" in name
        or len(name) > 30000
        or any(
            not p
            or p in (".", "..")
            or p.endswith((" ", "."))
            or re.search(r'[:<>"|?*\x00-\x1f]', p)
            or PureWindowsPath(p).is_reserved()
            for p in parts
        )
    ):
        raise ValueError("压缩包路径不适用于 Windows 或存在风险\n" + name[:300])
    return name.rstrip("/").casefold()


def check_dest(home, projects, opts, dest):
    dest = dest.resolve()
    if dest.is_relative_to(home.resolve()) or (
        opts.files and any(dest.is_relative_to(Path(p.root).resolve()) for p in projects)
    ):
        raise ValueError("请将 ZIP 保存到所选项目和 .t3 目录以外，例如移动硬盘。")
    if dest.exists():
        raise FileExistsError("目标文件已存在，请换个文件名。")


def zip_open(file, mode, password):
    if password:
        z = pyzipper.AESZipFile(file, mode, compression=zipfile.ZIP_DEFLATED, compresslevel=3)
        z.setpassword(password.encode("utf8"))
        if mode == "w":
            z.setencryption(pyzipper.WZ_AES, nbits=256)
        return z
    return zipfile.ZipFile(file, mode, compression=zipfile.ZIP_DEFLATED, compresslevel=3)


def write_entry(z, ent, job, progress, stored):
    sha = hashlib.sha256()
    isdir = ent.name.endswith("/")
    size = 0
    dt = time.localtime(ent.stamp / 1e9 if ent.stamp else time.time())
    cls = getattr(z, "zipinfo_cls", zipfile.ZipInfo)
    zi = cls(ent.name, dt[:6] if 1980 <= dt.tm_year <= 2107 else time.localtime()[:6])
    zi.file_size = ent.size
    zi.compress_type = (
        zipfile.ZIP_STORED
        if isdir or stored or Path(ent.name).suffix.lower() in ALREADY
        else zipfile.ZIP_DEFLATED
    )
    zi._compresslevel = 3
    if isdir:
        zi.external_attr = (0o40755 << 16) | 0x10
    if isinstance(ent.src, Path):
        path = disk_path(ent.src)
        st = os.lstat(path)
        if linked(st) or st.st_size != ent.size or (ent.stamp and st.st_mtime_ns != ent.stamp):
            raise ValueError("文件在扫描后发生变化，请暂停相关写入并重试。\n" + ent.name)
        src = open(path, "rb")
    else:
        src = io.BytesIO(ent.src)
    with src, z.open(zi, "w", force_zip64=ent.size >= 2**31 - 1) as out:
        while chunk := src.read(CHUNK):
            job.check()
            out.write(chunk)
            size += len(chunk)
            sha.update(chunk)
            progress(len(chunk))
        if size != ent.size or (ent.stamp and os.fstat(src.fileno()).st_mtime_ns != ent.stamp):
            raise ValueError("文件在写入期间发生变化，请重试。\n" + ent.name)
    return dict(path=ent.name, size=size, sha256=sha.hexdigest(), mtime=ent.stamp)


def measure(home, ids, opts, job, package_version=""):
    with tempfile.TemporaryDirectory(prefix="T3Pack-") as folder:
        rows, m = prepare(home, ids, opts, Path(folder), job, package_version)
        return dict(total=sum(e.size for e in rows), count=len(rows), manifest=m)


def pack(home, ids, opts, dest, password, job, package_version=""):
    home = home.resolve()
    current = [p for p in read_projects(home) if p.id in ids]
    check_dest(home, current, opts, dest)
    if password and len(password) < 8:
        raise ValueError("加密密码至少需要 8 个字符。")
    dest = dest.resolve()
    tmpzip = dest.with_name(".t3pack-" + uuid.uuid4().hex + ".part")
    with tempfile.TemporaryDirectory(prefix="T3Pack-") as scratch:
        entries, m = prepare(home, ids, opts, Path(scratch), job, package_version)
        check_dest(
            home,
            [Project(**{k: v for k, v in d.items() if k != "folder"}) for d in m["projects"]],
            opts,
            dest,
        )
        entries.append(Entry.data("迁移说明.txt", info_text(m)))
        total = sum(e.size for e in entries)
        if opts.store and shutil.disk_usage(dest.parent).free < total:
            raise ValueError("输出磁盘剩余空间不足，请换个位置。")
        seen = {"manifest.json"}
        done = 0

        def progress(n):
            nonlocal done
            done += n
            job.report(
                "写入压缩包",
                f"{human(done)} / {human(total)}   ·   {item.name}",
                25 + 50 * done / max(1, total),
            )

        try:
            m["files"] = []
            with tmpzip.open("xb") as output, zip_open(output, "w", password) as z:
                for item in entries:
                    job.check()
                    key = check_name(item.name)
                    if key in seen:
                        raise ValueError("发现重名文件\n" + item.name)
                    seen.add(key)
                    m["files"].append(write_entry(z, item, job, progress, opts.store))
                z.writestr("manifest.json", raw(m))
            verify(tmpzip, password, job, after_write=True)
            job.check()
            if dest.exists():
                raise FileExistsError("目标文件已存在，请换个文件名。")
            tmpzip.rename(dest)
        finally:
            tmpzip.unlink(missing_ok=True)
    return dict(manifest=m, path=dest, total=dest.stat().st_size, count=len(entries))


def verify(source, password, job, extract_parent=None, after_write=False):
    """Hash each stream while reading into a private new directory, never overwrite existing files."""
    work = None
    try:
        job.report("读取压缩包清单", "", 75 if after_write else 0, True)
        with zip_open(source, "r", password) as z:
            entries = z.infolist()
            if not entries or len(entries) > 2_000_000:
                raise ValueError("压缩包为空或项目过多。")
            if any(i.flag_bits & 1 for i in entries) and not password:
                raise ValueError("该压缩包已加密，请输入密码。")
            seen = set()
            for i in entries:
                key = check_name(i.filename)
                if key in seen or stat.S_ISLNK(i.external_attr >> 16):
                    raise ValueError("压缩包含重复路径或链接，已停止。")
                seen.add(key)
            if "manifest.json" not in z.namelist() or z.getinfo("manifest.json").file_size > 512 * 1024**2:
                raise ValueError("找不到有效的 T3 Pack 清单。请选择由本工具生成的 ZIP。")
            m = json.loads(z.read("manifest.json"))
            if m.get("format") != FORMAT or not isinstance(m.get("projects"), list):
                raise ValueError(f"不支持此压缩包格式。当前工具支持 {FORMAT}。")
            for key in ("tool_version", "package_version"):
                if key in m:
                    try:
                        versions.numbers(m[key])
                    except ValueError as exc:
                        raise ValueError(f"清单中的版本号无效（{key}）。") from exc
            if (
                not all(isinstance(m[k], list) for k in ("warnings", "excluded", "worktrees", "files"))
                or not all(isinstance(p["title"], str) and isinstance(p["root"], str) for p in m["projects"])
                or not all(isinstance(line, str) for k in ("warnings", "excluded") for line in m[k])
            ):
                raise ValueError("清单内容异常。")
            expected = {row["path"]: row for row in m["files"]}
            if len(expected) != len(m["files"]) or set(expected) != (set(z.namelist()) - {"manifest.json"}):
                raise ValueError("文件列表与清单不一致。")
            total = sum(i.file_size for i in entries if i.filename != "manifest.json")
            if extract_parent:
                if shutil.disk_usage(extract_parent).free < total + z.getinfo("manifest.json").file_size:
                    raise ValueError("解包位置的可用空间不足。")
                work = Path(tempfile.mkdtemp(prefix=".t3pack-", dir=extract_parent))
                (work / "manifest.json").write_bytes(raw(m))
            done = 0
            for i in entries:
                job.check()
                if i.filename == "manifest.json":
                    continue
                row = expected[i.filename]
                if i.file_size != row["size"] or (i.filename.endswith("/") and i.file_size):
                    raise ValueError("文件大小与清单不一致\n" + i.filename)
                sink = contextlib.nullcontext()
                if work:
                    target = work / i.filename
                    if not target.resolve().is_relative_to(work.resolve()):
                        raise ValueError("路径越界，已停止解包。")
                    if i.filename.endswith("/"):
                        os.makedirs(disk_path(target), exist_ok=True)
                    else:
                        os.makedirs(disk_path(target.parent), exist_ok=True)
                        sink = open(disk_path(target), "xb")
                sha = hashlib.sha256()
                with sink as out, z.open(i) as f:
                    while chunk := f.read(CHUNK):
                        sha.update(chunk)
                        if out:
                            out.write(chunk)
                        done += len(chunk)
                        pct = done / max(1, total)
                        job.report(
                            "校验并解包" if work else "校验 SHA-256",
                            f"{human(done)} / {human(total)}   ·   {i.filename}",
                            75 + 25 * pct if after_write else 100 * pct,
                        )
                if sha.hexdigest() != row["sha256"]:
                    raise ValueError("SHA-256 校验失败\n" + i.filename)
                if work and row.get("mtime") and not i.filename.endswith("/"):
                    stamp = int(row["mtime"])
                    os.utime(disk_path(target), ns=(stamp, stamp))
            final = source
            if work:
                job.check()
                final = Path(extract_parent) / (
                    archive_name(m.get("package_version")) + "-" + uuid.uuid4().hex[:5]
                )
                work.rename(final)
                work = None
            return dict(manifest=m, total=total, count=len(expected), path=final)
    except (
        RuntimeError,
        zipfile.BadZipFile,
        pyzipper.BadZipFile,
        KeyError,
        TypeError,
        AttributeError,
        NotImplementedError,
    ) as e:
        raise ValueError("无法校验，请检查密码和压缩包完整性。\n" + str(e)) from e
    finally:
        if work:
            shutil.rmtree(disk_path(work))

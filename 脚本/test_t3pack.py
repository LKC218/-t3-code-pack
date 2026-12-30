"""Offline integration tests with temporary, synthetic T3 V2 projects."""

import contextlib
import os
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import zipfile
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import t3pack_core as core
import t3pack_version as versions
from build_t3pack import bump_release, install_build
from t3pack_app import (
    Window,
    QApplication,
    QDialog,
    QLineEdit,
    QPushButton,
    QLabel,
    QFileDialog,
    QMessageBox,
    pack_and_advance,
)


class VersionTests(unittest.TestCase):
    def test_version_increments(self):
        self.assertEqual(versions.bump("1.9.12", "patch"), "1.9.13")
        self.assertEqual(versions.bump("1.9.12", "minor"), "1.10.0")
        self.assertEqual(versions.bump("1.9.12", "major"), "2.0.0")
        for value in ("v1.0.0", "1.0", "01.2.3", "-1.0.1", "65536.1.2", "1.2.3/..", [], None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                versions.numbers(value)
        with self.assertRaises(ValueError):
            versions.bump("0.0.65535", "patch")

    def test_release_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.md"
            start = "# T3 Pack 版本记录\n\n## v1.9.5 · 2026-01-01\n\n- 旧版\n"
            path.write_text(start, encoding="utf-8")
            for notes in ([], ["  "], ["a\n## b"]):
                with self.assertRaises(ValueError):
                    bump_release(path, "patch", notes)
            self.assertEqual(path.read_text(encoding="utf-8"), start)
            self.assertEqual(bump_release(path, "minor", ["新版", "第二条"]), "1.10.0")
            text = path.read_text(encoding="utf-8")
            current, old = versions.parse_history(text)
            self.assertEqual(current.notes, ("新版", "第二条"))
            self.assertEqual(old.version, "1.9.5")
            with self.assertRaises(ValueError):
                versions.parse_history(text.replace("1.10.0", "1.9.5"))

    def test_immutable_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            src, latest, archived = path / "new", path / "latest", path / "releases" / "v1"
            src.write_bytes(b"released")
            install_build(src, latest, archived)
            src.write_bytes(b"changed")
            with self.assertRaises(FileExistsError):
                install_build(src, latest, archived)
            self.assertEqual(latest.read_bytes(), b"released")
            install_build(src, latest)
            self.assertEqual(latest.read_bytes(), b"changed")
            self.assertEqual(archived.read_bytes(), b"released")


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="T3Pack-test-")
        self.root = Path(self.tmp.name)
        self.enterContext(patch.dict(os.environ, {"LOCALAPPDATA": str(self.root / "本地配置")}))
        self.home = self.root / "t3"
        self.a = self.root / "甲项目"
        self.b = self.a / "乙项目"
        self.b.mkdir(parents=True)
        for part in [".git", "node_modules", "空文件夹", "ProjectSettings", "Library"]:
            (self.a / part).mkdir()
        (self.a / "源码.txt").write_text("ABC", encoding="utf8")
        (self.a / ".git" / "HEAD").write_bytes(b"head")
        (self.a / "node_modules" / "foo").write_bytes(b"ignore")
        (self.a / "Library" / "asset").write_bytes(b"ignored")
        (self.a / "ProjectSettings" / "ProjectVersion.txt").touch()
        (self.b / "private.txt").write_bytes(b"private-B")
        self.wt = self.home / "worktrees" / "Test" / "fix"
        self.wt.mkdir(parents=True)
        (self.wt / "untracked.txt").write_bytes(b"working")
        assets = self.home / "userdata" / "attachments"
        assets.mkdir(parents=True)
        (assets / "ta-a.png").write_bytes(b"one")
        (assets / "tb-b.png").write_bytes(b"two")
        (assets / "ta-12345678-1234-5678-9abc-123456789abc-html.html").write_bytes(b"output")
        db = core.dbfile(self.home)
        with contextlib.closing(sqlite3.connect(db)) as c:
            c.executescript("""
            CREATE TABLE projection_projects(project_id TEXT PRIMARY KEY, title TEXT,workspace_root TEXT,updated_at TEXT,deleted_at TEXT,auto_pull INTEGER);
            CREATE TABLE orchestration_v2_projection_threads(thread_id TEXT PRIMARY KEY,project_id TEXT,title TEXT,updated_at TEXT,created_at TEXT,archived_at TEXT,deleted_at TEXT,payload_json TEXT);
            CREATE TABLE orchestration_v2_projection_messages(message_id TEXT PRIMARY KEY,thread_id TEXT,role TEXT,created_at TEXT,payload_json TEXT);
            CREATE TABLE orchestration_events(sequence INTEGER PRIMARY KEY AUTOINCREMENT,aggregate_kind TEXT,stream_id TEXT);
            CREATE TABLE scheduled_tasks(token TEXT);
            INSERT INTO scheduled_tasks VALUES('private-token');
            INSERT INTO orchestration_events(aggregate_kind,stream_id) VALUES ('project','A'),('project','B'),('thread','ta'),('thread','tb');
            """)
            for pid, t, root in [("A", "ta", self.a), ("B", "tb", self.b)]:
                c.execute(
                    "INSERT INTO projection_projects VALUES(?,?,?,'2026-01-01',NULL,1)",
                    (pid, root.name, str(root)),
                )
                c.execute(
                    "INSERT INTO orchestration_v2_projection_threads VALUES(?,?,?,'2026-01-01','2026-01-01','y',NULL,?)",
                    (
                        t,
                        pid,
                        "对话:*" + pid,
                        json.dumps({"worktreePath": str(self.wt) if pid == "A" else None}),
                    ),
                )
                msg = {
                    "text": "private-" + pid,
                    "attachments": [{"id": t + "-" + pid.lower(), "name": "pic.png"}],
                }
                c.execute(
                    "INSERT INTO orchestration_v2_projection_messages VALUES(?,?,'user','2026-01-01',?)",
                    (pid, t, json.dumps(msg)),
                )
            c.execute(
                "INSERT INTO orchestration_v2_projection_threads VALUES('td','A','deleted','0','0',NULL,'gone','{}')"
            )
            c.execute(
                "INSERT INTO orchestration_v2_projection_messages VALUES('D','td','user','0','{\"text\":\"deleted-secret\"}')"
            )
            c.commit()
        self.original = db.read_bytes()
        self.dest = self.root / "out.zip"

    def tearDown(self):
        self.assertEqual(self.original, core.dbfile(self.home).read_bytes())
        self.tmp.cleanup()

    def pack(self, opts=None, pwd="", job=None):
        return core.pack(self.home, {"A"}, opts or core.Options(), self.dest, pwd, job or core.Job())

    def test_selection_and_recovery(self):
        r = self.pack()
        self.assertEqual(1, len(r["manifest"]["projects"]))
        self.assertEqual(1, len(r["manifest"]["worktrees"]))
        self.assertTrue(r["manifest"]["warnings"])
        with zipfile.ZipFile(self.dest) as z:
            self.assertFalse(z.testzip())
            names = "\n".join(z.namelist())
            self.assertNotIn("private.txt", names)
            self.assertNotIn("node_modules", names)
            self.assertNotIn("Library", names)
            self.assertIn("untracked.txt", names)
            self.assertIn(".git/HEAD", names)
            self.assertIn("-html.html", names)
            self.assertIn("ta-a.png", names)
            self.assertNotIn("tb-b.png", names)
            msg = next(z.read(n) for n in z.namelist() if n.endswith(".md"))
            self.assertIn(b"private-A", msg)
            self.assertIn(b"../../T3/userdata/attachments/ta-a.png", msg)
            for n in z.namelist():
                data = z.read(n)
                self.assertNotIn(b"private-B", data)
                self.assertNotIn(b"private-token", data)
                self.assertNotIn(b"deleted-secret", data)
        folder = core.verify(self.dest, "", core.Job(), self.root)["path"]
        self.assertEqual(len(list(folder.rglob("空文件夹"))), 1)
        self.assertEqual(len(core.read_projects(folder / "T3")), 1)
        with contextlib.closing(sqlite3.connect(core.dbfile(folder / "T3"))) as c:
            self.assertEqual(c.execute("select auto_pull from projection_projects").fetchone(), (0,))
            self.assertEqual(c.execute("select count(*) from orchestration_events").fetchone(), (2,))
            self.assertEqual(c.execute("select count(*) from scheduled_tasks").fetchone(), (0,))
        self.assertNotEqual(folder, core.verify(self.dest, "", core.Job(), self.root)["path"])

    def test_encrypted(self):
        self.pack(core.Options(store=True), "example123")
        with self.assertRaises(ValueError):
            core.verify(self.dest, "", core.Job())
        with self.assertRaises(ValueError):
            core.verify(self.dest, "incorrect", core.Job())
        self.assertGreater(core.verify(self.dest, "example123", core.Job(), self.root)["count"], 5)

    def test_versioned_package(self):
        tag = "2.4.9"
        result = core.pack(self.home, {"A"}, core.Options(), self.dest, "example123", core.Job(), tag)
        self.assertEqual(result["manifest"]["tool_version"], versions.VERSION)
        restored = core.verify(self.dest, "example123", core.Job(), self.root)
        self.assertEqual(restored["manifest"]["package_version"], tag)
        self.assertTrue(restored["path"].name.startswith("T3Pack-v2.4.9-"))
        notes = (restored["path"] / "迁移说明.txt").read_text(encoding="utf-8-sig")
        self.assertIn(f"T3 Pack v{versions.VERSION}", notes)
        self.assertIn("v2.4.9", notes)
        self.assertIn(core.FORMAT, notes)

    def test_version_compatibility(self):
        result = self.pack()
        self.assertNotIn("package_version", result["manifest"])
        self.assertRegex(core.archive_name(), r"^T3Pack-[0-9]{8}-[0-9]{6}$")
        target = self.root / "other.zip"

        def rewrite(**metadata):
            with zipfile.ZipFile(self.dest) as src, zipfile.ZipFile(target, "w") as dest:
                for name in src.namelist():
                    if name != "manifest.json":
                        dest.writestr(name, src.read(name))
                m = json.loads(src.read("manifest.json"))
                m.pop("tool_version")
                dest.writestr("manifest.json", core.raw({**m, **metadata}))

        rewrite()
        legacy = core.verify(target, "", core.Job(), self.root)
        self.assertIn("未记录", core.version_summary(legacy["manifest"]))
        rewrite(tool_version="99.0.0")
        self.assertIn("v99.0.0", core.version_summary(core.verify(target, "", core.Job())["manifest"]))
        rewrite(format="T3Pack/2")
        with self.assertRaisesRegex(ValueError, "格式"):
            core.verify(target, "", core.Job())
        for bad in ("../", 1, "0.0", "12.4.5\n"):
            rewrite(package_version=bad)
            with self.assertRaisesRegex(ValueError, "版本号"):
                core.verify(target, "", core.Job(), self.root)

    def test_version_ui(self):
        w = Window(self.home)
        self.addCleanup(w.close)
        self.assertIn(versions.VERSION, w.windowTitle())
        self.assertEqual(w.version_btn.text(), "v" + versions.VERSION)
        self.assertFalse(w.package_btn.isEnabled())
        w.pick("A", True)

        def edit(dialog):
            field = dialog.findChild(QLineEdit)
            buttons = {b.text(): b for b in dialog.findChildren(QPushButton)}
            field.setText("1.x")
            self.assertFalse(buttons["确定"].isEnabled())
            field.setText("3.9.9")
            buttons["次版本 +1"].click()
            self.assertEqual(field.text(), "3.10.0")
            self.assertTrue(buttons["确定"].isEnabled())
            return QDialog.Accepted

        with patch.object(QDialog, "exec", edit):
            w.edit_version()
        self.assertEqual(w.package_version, "3.10.0")
        w.pick("B", True)
        self.assertEqual(w.package_version, "")
        w.pick("B", False)
        self.assertEqual(w.package_version, "3.10.0")
        with patch.object(w, "details") as details:
            w.measure()
            self.assertEqual(details.call_args.args[1]["manifest"]["package_version"], "3.10.0")

        def history(dialog):
            texts = [label.text() for label in dialog.findChildren(QLabel)]
            for release in versions.HISTORY:
                self.assertIn("v" + release.version, texts)
            return QDialog.Rejected

        with patch.object(QDialog, "exec", history):
            w.show_history()

    def version_window(self, *ids):
        window = Window(self.home)
        self.addCleanup(window.close)
        for pid in ids:
            window.pick(pid, True)
        return window

    def enter_version(self, window, text, accept=True):
        def edit(dialog):
            field = dialog.findChild(QLineEdit)
            self.assertEqual(field.text(), window.package_version)
            if text:
                field.setText(text)
            else:
                next(b for b in dialog.findChildren(QPushButton) if b.text() == "清除").click()
            return QDialog.Accepted if accept else QDialog.Rejected

        with patch.object(QDialog, "exec", edit):
            window.edit_version()

    def test_package_version_restart(self):
        win = self.version_window("A")
        self.assertFalse(win.package_versions.path.exists())
        self.enter_version(win, "1.2.3")
        win.pick("B", True)
        self.enter_version(win, "2.0.0")
        win.close()
        restored = self.version_window("B", "A")
        self.assertEqual(restored.package_btn.text(), "v2.0.0")
        restored.pick("B", False)
        self.assertEqual(restored.package_version, "1.2.3")
        self.enter_version(restored, "1.2.4")
        restored.clear()
        self.assertEqual(restored.package_version, "")
        self.assertEqual(self.version_window("A").package_version, "1.2.4")
        self.assertEqual(self.version_window("B").package_version, "")

    def test_package_version_cancel_clear(self):
        win = self.version_window("A")
        self.enter_version(win, "1.0.1", accept=False)
        self.assertFalse(win.package_versions.path.exists())
        self.enter_version(win, "1.0.1")
        self.enter_version(win, "", accept=False)
        self.assertEqual(self.version_window("A").package_version, "1.0.1")
        win.pick("B", True)
        self.enter_version(win, "3.0.0")
        win.pick("B", False)
        self.enter_version(win, "")
        self.assertEqual(self.version_window("A").package_version, "")
        self.assertEqual(self.version_window("A", "B").package_version, "3.0.0")

    def test_package_version_data_sources(self):
        win = self.version_window("A")
        self.enter_version(win, "7.8.9")
        other = self.root / "另一数据源"
        core.dbfile(other).parent.mkdir(parents=True)
        core.dbfile(other).write_bytes(self.original)
        with patch.object(QFileDialog, "getExistingDirectory", return_value=str(other)):
            win.choose_home()
        win.pick("A", True)
        self.assertEqual(win.package_version, "")
        self.enter_version(win, "0.0.1")
        with patch.object(QFileDialog, "getExistingDirectory", return_value=str(self.home / "userdata")):
            win.choose_home()
        win.pick("A", True)
        self.assertEqual(win.package_version, "7.8.9")
        self.assertEqual(win.package_versions.load(other, {"A"}), "0.0.1")

    def test_package_version_storage_errors(self):
        win = self.version_window("A")
        self.enter_version(win, "1.0.0")
        with (
            patch.object(win.package_versions, "save", side_effect=PermissionError()),
            patch.object(QMessageBox, "warning") as warning,
        ):
            self.enter_version(win, "1.0.1")
            warning.assert_called_once()
        self.assertEqual(win.package_version, "1.0.0")
        self.assertEqual(self.version_window("A").package_version, "1.0.0")
        with contextlib.closing(sqlite3.connect(win.package_versions.path)) as db:
            db.execute("UPDATE packages SET version = '../invalid'")
            db.commit()
        win.reload()
        self.assertEqual(win.package_version, "")
        self.assertIn("读取失败", win.note.text())
        self.enter_version(win, "2.0.0")
        self.assertFalse(win.version_error)
        self.assertEqual(self.version_window("A").package_version, "2.0.0")

    def test_package_version_privacy_and_refresh(self):
        one = self.version_window("A")
        two = self.version_window("A")
        one.password = "not-saved-password"
        self.enter_version(one, "5.6.7")
        two.reload()
        self.assertEqual(two.package_version, "5.6.7")
        self.assertEqual(two.password, "")
        data = one.package_versions.path.read_bytes()
        for secret in [one.password, str(self.home), self.a.name]:
            self.assertNotIn(secret.encode("utf-8"), data)
        self.assertEqual(
            two.package_versions.key(self.home, ["B", "A"]), two.package_versions.key(self.home, ["A", "B"])
        )
        self.assertNotEqual(
            two.package_versions.key(self.home, ["A,B"]), two.package_versions.key(self.home, ["A", "B"])
        )

    def test_automatic_version_sequence(self):
        win = self.version_window("A")
        self.enter_version(win, "1.2.9")
        other = self.version_window("A")
        store = win.package_versions
        store.save(self.home, {"A", "B"}, "4.5.6")

        def confirm(dialog):
            return next(b for b in dialog.buttons() if dialog.buttonRole(b) == QMessageBox.AcceptRole)

        for window, current, following, password in [
            (win, "1.2.9", "1.2.10", ""),
            (other, "1.2.10", "1.2.11", "example123"),
        ]:
            dest = self.root / f"custom-{current}.zip"
            window.password = password
            with (
                patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "")) as picker,
                patch.object(QMessageBox, "exec", return_value=0),
                patch.object(QMessageBox, "clickedButton", confirm),
                patch.object(QMessageBox, "warning") as warning,
                patch.object(window, "details") as details,
            ):
                window.pack()
            warning.assert_not_called()
            self.assertIn(f"T3Pack-v{current}-", picker.call_args.args[2])
            result = details.call_args.args[1]
            self.assertEqual(result["manifest"]["package_version"], current)
            self.assertEqual(result["next_version"], following)
            self.assertEqual(window.package_btn.text(), "v" + following)
            self.assertEqual(store.load(self.home, {"A"}), following)
            self.assertEqual(store.load(self.home, {"A", "B"}), "4.5.6")
            with core.zip_open(dest, "r", password) as z:
                manifest = json.loads(z.read("manifest.json"))
                self.assertEqual(manifest["package_version"], current)
                self.assertNotIn("next_version", manifest)
                self.assertIn("v" + current, z.read("迁移说明.txt").decode("utf-8-sig"))
        self.assertEqual(self.version_window("A").package_version, "1.2.11")

    def test_no_version_change_on_other_actions(self):
        win = self.version_window("A")
        self.enter_version(win, "1.0.0")
        core.pack(self.home, {"A"}, core.Options(), self.dest, "", core.Job(), "7.7.7")
        win.zip_path.setText(str(self.dest))
        with (
            patch.object(win, "details") as details,
            patch.object(QFileDialog, "getExistingDirectory", return_value=str(self.root)),
            patch.object(QFileDialog, "getSaveFileName", return_value=("", "")),
        ):
            win.measure()
            win.check_zip(False)
            win.check_zip(True)
            win.pack()
            self.assertEqual([call.args[0] for call in details.call_args_list], ["估算", "校验", "解包"])
        self.assertEqual(win.package_version, "1.0.0")
        self.assertEqual(win.package_versions.load(self.home, {"A"}), "1.0.0")

    def test_no_increment_after_failed_pack(self):
        store = versions.PackageVersions()
        store.save(self.home, {"A"}, "2.0.3")
        args = (store, self.home, {"A"}, core.Options(), self.dest, "", core.Job(), "2.0.3")
        for failure in (core.Cancelled(), ValueError("校验失败")):
            with patch.object(core, "verify", side_effect=failure), self.assertRaises(type(failure)):
                pack_and_advance(*args)
            self.assertFalse(self.dest.exists())
            self.assertEqual(store.load(self.home, {"A"}), "2.0.3")
        self.dest.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            pack_and_advance(*args)
        self.assertEqual(store.load(self.home, {"A"}), "2.0.3")
        self.assertFalse(list(store.path.parent.glob("*.lock")))

    def test_unversioned_pack_does_not_start_counter(self):
        store = versions.PackageVersions()
        result = pack_and_advance(store, self.home, {"A"}, core.Options(), self.dest, "", core.Job(), "")
        self.assertNotIn("next_version", result)
        self.assertNotIn("package_version", result["manifest"])
        self.assertFalse(store.path.exists())

    def test_version_conflict_does_not_overwrite_edits(self):
        store = versions.PackageVersions()
        store.save(self.home, {"A"}, "3.2.1")
        args = (store, self.home, {"A"}, core.Options(), self.dest, "", core.Job(), "3.2.1")
        original = core.pack

        def overlapping_export(*parameters):
            with self.assertRaisesRegex(ValueError, "正在打包"):
                pack_and_advance(*args)
            store.save(self.home, {"A"}, "4.0.0")
            return original(*parameters)

        with patch.object(core, "pack", overlapping_export):
            result = pack_and_advance(*args)
        self.assertIn("version_warning", result)
        self.assertTrue(self.dest.is_file())
        self.assertEqual(store.load(self.home, {"A"}), "4.0.0")
        with self.assertRaisesRegex(ValueError, "其他窗口"):
            pack_and_advance(*args)

    def test_completed_archive_survives_version_error(self):
        store = versions.PackageVersions()
        for current in ("2.3.4", "2.3.65535"):
            store.save(self.home, {"A"}, current)
            path = self.root / f"{current}.zip"
            error = patch.object(store, "advance", side_effect=sqlite3.OperationalError("busy"))
            with error if current == "2.3.4" else contextlib.nullcontext():
                result = pack_and_advance(
                    store, self.home, {"A"}, core.Options(), path, "", core.Job(), current
                )
            self.assertIn("version_warning", result)
            self.assertNotIn("next_version", result)
            self.assertEqual(core.verify(path, "", core.Job())["manifest"]["package_version"], current)
            self.assertEqual(store.load(self.home, {"A"}), current)

    def test_zip64(self):
        (self.a / "large.bin").write_bytes(os.urandom(128 * 1024))
        for i, pwd in enumerate(["", "example123"]):
            self.dest = self.root / f"out{i}.zip"
            with (
                patch.object(zipfile, "ZIP64_LIMIT", 2048),
                patch.object(core.pyzipper.zipfile, "ZIP64_LIMIT", 2048),
            ):
                r = self.pack(core.Options(native=False), pwd)
                self.assertEqual(r["count"], core.verify(self.dest, pwd, core.Job(), self.root)["count"])

    def test_missing_files(self):
        self.b.rename(self.root / "removed")
        with self.assertRaises(ValueError):
            core.pack(self.home, {"B"}, core.Options(), self.dest, "", core.Job())
        self.assertFalse(self.dest.exists())
        (self.home / "userdata" / "attachments" / "ta-a.png").unlink()
        r = self.pack(core.Options(files=False))
        self.assertTrue(any("ta-a" in x for x in r["manifest"]["warnings"]))

    def test_selection_multiple(self):
        r = core.pack(self.home, {"A", "B"}, core.Options(), self.dest, "", core.Job())
        self.assertEqual(len(r["manifest"]["projects"]), 2)
        with zipfile.ZipFile(self.dest) as z:
            self.assertEqual(len([n for n in z.namelist() if n.endswith("private.txt")]), 1)
            self.assertEqual(len([n for n in z.namelist() if n.endswith(".md")]), 2)

    def test_project_only(self):
        self.pack(core.Options(chat=False, git=False, trim=False))
        with zipfile.ZipFile(self.dest) as z:
            paths = "\n".join(z.namelist())
            self.assertIn("Library/asset", paths)
            self.assertIn("node_modules/foo", paths)
            self.assertNotIn(".git", paths)
            self.assertNotIn(".sqlite", paths)
            self.assertNotIn(".md", paths)
            self.assertNotIn("attachments", paths)

    def test_transcript_only(self):
        self.pack(core.Options(files=False, native=False, attachments=False))
        with zipfile.ZipFile(self.dest) as z:
            self.assertEqual(len(z.namelist()), 3)
            self.assertNotIn("private-B", str([z.read(n) for n in z.namelist()]))
            self.assertIn("private-A", str([z.read(n) for n in z.namelist()]))

    def test_bad_paths(self):
        for name in ("../x", "/abs", "a//b", "C:/x", r"a\..\b", "x:abc", "con.txt", "f/x. "):
            with self.assertRaises(ValueError):
                core.check_name(name)
        with zipfile.ZipFile(self.dest, "w") as z:
            z.writestr("../a.txt", "x")
        with self.assertRaises(ValueError):
            core.verify(self.dest, "", core.Job(), self.root)

    def test_corrupt(self):
        self.pack()
        broken = self.root / "bad.zip"
        with zipfile.ZipFile(self.dest) as before, zipfile.ZipFile(broken, "w") as after:
            for n in before.namelist():
                after.writestr(n, b"XXX" if n.endswith("源码.txt") else before.read(n))
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            core.verify(broken, "", core.Job(), self.root)
        self.assertFalse(list(self.root.glob(".t3pack-*")))

    def test_no_overwrite(self):
        self.dest.write_bytes(b"prior")
        with self.assertRaises(FileExistsError):
            self.pack()
        self.assertEqual(self.dest.read_bytes(), b"prior")
        self.dest = self.a / "bad.zip"
        with self.assertRaises(ValueError):
            self.pack()

    def test_cancellation(self):
        stop = False

        def progress(stage, *_):
            nonlocal stop
            if stage == "读取压缩包清单":
                stop = True

        with self.assertRaises(core.Cancelled):
            self.pack(job=core.Job(progress, lambda: stop))
        self.assertFalse(self.dest.exists())
        self.assertFalse(list(self.root.glob("*.part")))

    def test_ui(self):
        w = Window(self.home)
        w.show()
        self.app.processEvents()
        self.assertFalse(w.start.isEnabled())
        w.search.setText("乙项目")
        w.all.click()
        self.assertEqual(w.chosen, {"B"})
        w.search.clear()
        w.filter.setCurrentIndex(1)
        self.assertEqual(1, len([b for b in w.rows if not b.isHidden()]))
        w.order.setCurrentIndex(2)
        self.assertEqual(w.chosen, {"B"})
        w.settings["files"].click()
        self.assertFalse(w.options().git)
        w.settings["chat"].click()
        self.assertFalse(w.start.isEnabled())
        w.reset()
        w.toggle_theme()
        self.assertTrue(w.start.isEnabled())
        with patch.object(w, "details") as details:
            w.measure()
            self.assertTrue(details.called)
        w.clear()
        self.assertFalse(w.chosen)
        w.show_page(1)
        self.assertEqual(w.pages.currentIndex(), 1)
        w.close()


if __name__ == "__main__":
    unittest.main()

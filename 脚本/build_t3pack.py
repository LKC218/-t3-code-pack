"""Build Windows x64 T3 Pack and generate its local icon."""

import argparse
from datetime import date
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import t3pack_version as versions

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "中间产物" / "T3打包构建"
DEPS = WORK / "deps"
OUT = ROOT / "交付物" / "开发工具"
NAME = "T3 Code 项目打包工具"
ENTRY = ROOT / "脚本" / "t3pack_app.py"
RELEASES = OUT / "T3 Pack 版本库"


def run(*args):
    subprocess.run([sys.executable, *map(str, args)], check=True, cwd=ROOT)


def bump_release(path, part, notes):
    notes = [note.strip() for note in notes]
    if not notes or any(not note or len(note.splitlines()) != 1 for note in notes):
        raise ValueError("请用 --note 提供一行更新说明，可重复传入。")
    text = path.read_text(encoding="utf-8")
    current = versions.parse_history(text)[0]
    new = versions.bump(current.version, part)
    heading, history = text.split("\n## ", 1)
    bullets = "\n".join("- " + note for note in notes)
    updated = f"{heading.rstrip()}\n\n## v{new} · {date.today()}\n\n{bullets}\n\n## {history}"
    versions.parse_history(updated)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".md", delete=False) as f:
        temp = Path(f.name)
    try:
        temp.write_text(updated, encoding="utf-8")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return new


def version_resource():
    from PyInstaller.utils.win32 import versioninfo as vi

    version = versions.numbers(versions.VERSION) + (0,)
    strings = {
        "FileDescription": NAME,
        "FileVersion": versions.VERSION,
        "InternalName": "T3Pack",
        "OriginalFilename": NAME + ".exe",
        "ProductName": "T3 Pack",
        "ProductVersion": versions.VERSION,
    }
    table = vi.StringTable("080404B0", [vi.StringStruct(k, v) for k, v in strings.items()])
    info = vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=version, prodvers=version),
        kids=[vi.StringFileInfo([table]), vi.VarFileInfo([vi.VarStruct("Translation", [2052, 1200])])],
    )
    resource = WORK / "version.txt"
    resource.write_text(str(info), encoding="utf-8")
    return resource


def install_build(exe, target, snapshot=None):
    # Stage both copies beside the destination. Windows rename refuses an existing release.
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".t3pack-build-") as folder:
        staged = Path(folder) / target.name
        shutil.copy2(exe, staged)
        if snapshot:
            snapshot.parent.mkdir(exist_ok=True)
            if snapshot.exists():
                raise FileExistsError(snapshot)
            pending = Path(folder) / snapshot.name
            shutil.copy2(staged, pending)
            pending.rename(snapshot)
        try:
            staged.replace(target)
        except OSError:
            if snapshot:
                snapshot.unlink()
            raise


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--version", action="version", version=f"T3 Pack v{versions.VERSION}")
    mode.add_argument("--history", action="store_true", help="查看版本记录")
    mode.add_argument("--bump", choices=versions.PARTS, help="递增版本并写入更新记录，不构建")
    parser.add_argument("--note", action="append", help="更新说明，可重复使用")
    mode.add_argument("--release", action="store_true", help="测试、构建并保留带版本号的 EXE")
    mode.add_argument("--test", action="store_true", help="run tests only")
    mode.add_argument("--dev", action="store_true", help="start the unpackaged app")
    mode.add_argument("--shots", action="store_true", help="refresh local screenshots")
    args = parser.parse_args()
    if args.note and not args.bump:
        parser.error("--note 需与 --bump 一起使用。")
    if args.history:
        print(versions.CHANGELOG.read_text(encoding="utf-8"))
        return
    if args.bump:
        try:
            version = bump_release(versions.CHANGELOG, args.bump, args.note or [])
        except ValueError as exc:
            parser.error(str(exc))
        print(f"T3 Pack v{versions.VERSION} → v{version}，已更新记录。运行 --release 构建并归档。")
        return
    snapshot = RELEASES / f"{NAME}-v{versions.VERSION}.exe" if args.release else None
    if snapshot and snapshot.exists():
        parser.error(f"版本 v{versions.VERSION} 已归档，不会覆盖。普通重建可省略 --release。")
    WORK.mkdir(exist_ok=True, parents=True)
    OUT.mkdir(exist_ok=True, parents=True)
    if not all((DEPS / item).exists() for item in ("PySide6", "pyzipper", "shiboken6", "Cryptodome")):
        run(
            "-m",
            "pip",
            "install",
            "--target",
            DEPS,
            "--no-compile",
            "--only-binary=:all:",
            "PySide6-Essentials==6.8.3",
            "pyzipper==0.3.6",
            "pycryptodomex==3.23.0",
        )
    sys.path.insert(0, str(DEPS))
    os.environ["PYTHONPATH"] = os.pathsep.join([str(DEPS), str(ENTRY.parent)])
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    sys.dont_write_bytecode = True
    if args.dev:
        run(ENTRY)
        return
    if args.test or args.release:
        run(ROOT / "脚本" / "test_t3pack.py", "-v")
        if args.test:
            return
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from t3pack_app import LOGO, picture, QApplication, Window, QFontDatabase, QFont, QTimer

    app = QApplication([])
    icon = WORK / "pack.ico"
    if not picture(LOGO, 128, 128).save(str(icon), "ICO"):
        raise RuntimeError("icon failed")
    if args.shots:
        (ROOT / "素材" / "图片").mkdir(parents=True, exist_ok=True)
        for name in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf"):
            QFontDatabase.addApplicationFont(os.path.join(os.environ["WINDIR"], "Fonts", name))
        app.setStyle("Fusion")
        app.setFont(QFont("Microsoft YaHei UI", 10))
        win = Window()
        win.resize(1190, 800)
        win.show()

        def shot(name):
            app.processEvents()
            widget = app.activeModalWidget() or win
            if not widget.grab().save(str(ROOT / "素材" / "图片" / ("T3-Pack-" + name + ".png"))):
                raise RuntimeError("截图保存失败 " + name)
            if widget is not win:
                widget.reject()

        for row in win.rows[:2]:
            row.click()
        shot("项目选择")
        QTimer.singleShot(150, lambda: shot("包版本"))
        win.edit_version()
        QTimer.singleShot(150, lambda: shot("版本记录"))
        win.show_history()
        win.toggle_theme()
        shot("深色")
        win.resize(942, 654)
        shot("小窗口")
        win.show_page(1)
        shot("解包")
        return
    if importlib.util.find_spec("PyInstaller") is None:
        run("-m", "pip", "install", "--target", DEPS, "PyInstaller==6.21.0")
    dist = WORK / "dist"
    run(
        "-m",
        "PyInstaller",
        "--windowed",
        "--onefile",
        "--noconfirm",
        "--noupx",
        "--log-level",
        "WARN",
        "--name",
        NAME,
        "--specpath",
        WORK,
        "--workpath",
        WORK / "build",
        "--distpath",
        dist,
        "--version-file",
        version_resource(),
        "--add-data",
        f"{versions.CHANGELOG}{os.pathsep}.",
        "--icon",
        icon,
        "--paths",
        DEPS,
        "--collect-binaries",
        "Cryptodome",
        "--exclude-module",
        "PIL",
        "--exclude-module",
        "numpy",
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "IPython",
        "--exclude-module",
        "matplotlib",
        "--exclude-module",
        "pandas",
        "--exclude-module",
        "scipy",
        "--exclude-module",
        "torch",
        ENTRY,
    )
    exe = dist / (NAME + ".exe")
    from PyInstaller.utils.win32.versioninfo import read_version_info_from_executable

    info = read_version_info_from_executable(str(exe))
    major, minor, patch = versions.numbers(versions.VERSION)
    expected = ((major << 16) | minor, patch << 16)
    if (info.ffi.fileVersionMS, info.ffi.fileVersionLS) != expected or (
        info.ffi.productVersionMS,
        info.ffi.productVersionLS,
    ) != expected:
        raise RuntimeError("EXE 的版本号与版本记录不一致。")
    result = subprocess.run([str(exe), "--smoke-test"], cwd=ROOT, timeout=60)
    if result.returncode:
        raise RuntimeError(f"Smoke test failed: {result.returncode}")
    install_build(exe, OUT / exe.name, snapshot)
    print(f"OK  {exe.name}  v{versions.VERSION}  {exe.stat().st_size / 1024**2:.1f} MiB")
    if snapshot:
        print(f"已归档  {snapshot.name}")


if __name__ == "__main__":
    main()

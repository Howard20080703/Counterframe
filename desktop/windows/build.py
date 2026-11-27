"""Build the portable Windows x64 ZIP with Python 3, curl and Zig 0.14.1."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSION = "3.13.17"
PYTHON_URL = f"https://www.python.org/ftp/python/{VERSION}/python-{VERSION}-embed-amd64.zip"
PYTHON_SHA256 = "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38"
FONTTOOLS_WHEEL = "fonttools-4.69.1-py3-none-any.whl"
FONTTOOLS_URL = ("https://files.pythonhosted.org/packages/43/ef/"
                 "3575cacafe63d7d78b639e815bb3637cd0a66c6365efc5aed636a92cdb12/" + FONTTOOLS_WHEEL)
FONTTOOLS_SHA256 = "20e9dfac71694d9eeae48bb53c877bdf43b914794d69a769940728a1929cc835"
OUTPUT = ROOT / "release" / "3.3.4" / "Counterframe-Windows-x64.zip"


def compile_launchers(zig, rc, work, dest):
    info = json.loads(subprocess.check_output([zig, "env"]))
    if info["version"] != "0.14.1":
        raise RuntimeError("Use Zig 0.14.1 for reproducible Windows builds.")
    headers = Path(info["lib_dir"]) / "libc/include/any-windows-any"
    resource, obj = work / "launcher.res", work / "launcher.obj"
    compiler = [rc] if rc else [zig, "rc"]
    subprocess.run([*compiler, "/c65001", "/i", str(headers), "/fo", str(resource),
                    "launcher.rc"], cwd=HERE, check=True)
    target = ["-target", "x86_64-windows-gnu"]
    libraries = ["winhttp", "user32", "shell32", "shlwapi", "advapi32", "kernel32", "api-ms-win-core-path-l1-1-0"]
    for name, background in (("Counterframe.exe", 0), ("Counterframe-Background.exe", 1)):
        subprocess.run([zig, "cc", *target, "-Os", "-Werror", "-Wall", f"-DCOUNTERFRAME_BACKGROUND={background}",
                        "-c", "launcher.c", "-o", str(obj)], cwd=HERE, check=True)
        subprocess.run([zig, "build-exe", *target, "-O", "ReleaseSmall", "-fstrip",
                        "-fentry=WinMainCRTStartup", "--subsystem", "windows", str(obj), str(resource),
                        *["-l" + lib for lib in libraries], "-femit-bin=" + str(dest / name)], cwd=work, check=True)


def verified_archive(local_file, destination, url, sha256):
    source = local_file or destination
    if not local_file:
        subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "180", "-o", str(source), url], check=True)
    if hashlib.sha256(source.read_bytes()).hexdigest() != sha256:
        raise ValueError(f"{source.name} does not match the expected SHA-256.")
    return source


def package(opts, work):
    dest = work / "Counterframe"
    app, runtime = dest / "app", dest / "runtime"
    app.mkdir(parents=True)
    source = verified_archive(opts.python_zip, work / "embed.zip", PYTHON_URL, PYTHON_SHA256)
    with ZipFile(source) as archive:
        archive.extractall(runtime)
    wheel = verified_archive(opts.fonttools_wheel, work / FONTTOOLS_WHEEL, FONTTOOLS_URL, FONTTOOLS_SHA256)
    shutil.copyfile(wheel, runtime / FONTTOOLS_WHEEL)
    with ZipFile(wheel) as archive:
        for name in ("LICENSE", "LICENSE.external"):
            (dest / f"fontTools-{name}.txt").write_bytes(archive.read(f"fonttools-4.69.1.dist-info/licenses/{name}"))
    (runtime / "python313._pth").write_bytes(f"python313.zip\r\n.\r\n..\\app\r\n{FONTTOOLS_WHEEL}\r\n".encode("ascii"))
    sys.path.insert(0, str(ROOT))
    from counter import ASSETS
    for name in sorted({"counter.py", "hidden_studio.py", "instagram_counter.py", "youtube_channel.py", "windows_reader.py", "font_catalog.py", "board_fonts.py", *ASSETS.values()}):
        shutil.copyfile(ROOT / name, app / name)
    shutil.copyfile(ROOT / "LICENSE", dest / "LICENSE")
    shutil.copyfile(HERE / "使用說明.txt", dest / "使用說明.txt")
    compile_launchers(opts.zig, opts.rc, work, dest)
    output = opts.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    # Stabilize ZIP paths, order, timestamps and permissions across build hosts.
    with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".zip", delete=False) as temp:
        target = Path(temp.name)
    try:
        with ZipFile(target, "w") as archive:
            for path in sorted(dest.rglob("*")):
                if path.is_file():
                    entry = ZipInfo(path.relative_to(work).as_posix())
                    entry.create_system = 3
                    entry.external_attr = 0o100644 << 16
                    archive.writestr(entry, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
        target.chmod(0o644)
        os.replace(target, output)
    finally:
        target.unlink(missing_ok=True)
    print(output, hashlib.sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zig", default="zig", help="Zig 0.14.1 compiler")
    parser.add_argument("--rc", help="optional path to a compatible Windows resource compiler")
    parser.add_argument("--python-zip", type=Path, help="reuse a verified embeddable Python ZIP")
    parser.add_argument("--fonttools-wheel", type=Path, help="reuse the verified pure Python fontTools 4.69.1 wheel")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="destination ZIP path")
    with tempfile.TemporaryDirectory() as directory:
        package(parser.parse_args(), Path(directory).resolve())

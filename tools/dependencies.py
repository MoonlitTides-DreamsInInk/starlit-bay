"""Fetch pinned dependencies and lay out a disposable Windows x64 build tree.

Only Python 3.11's standard library is needed. No package installation or
repository, registry, PATH or user profile modifications are performed.
SPDX-License-Identifier: MPL-2.0
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import sys
import tempfile
from urllib.parse import urlsplit
import urllib.request
from zipfile import ZipFile, BadZipFile


LOCK = Path(__file__).with_name("dependencies.lock.json")
RUNTIME = "core/app/runtime"
VENDOR = "core/app/vendor"
DIRECTORIES = ("lib", RUNTIME, VENDOR)
HOSTS = {"cpython": "www.python.org", "webview2": "api.nuget.org",
         "wheel": "files.pythonhosted.org", "vendor": "files.pythonhosted.org"}
WEBVIEW = ("lib/net462/Microsoft.Web.WebView2.Core.dll",
           "lib/net462/Microsoft.Web.WebView2.WinForms.dll",
           "build/native/x64/WebView2Loader.dll", "LICENSE.txt", "NOTICE.txt")
PTH = b"python311.zip\r\nDLLs\r\nLib\\site-packages\r\n"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def regular(path, *, directory=False):
    """Reject junctions as well as symbolic links in the staging area."""
    info = path.lstat()
    require(not (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
            and (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode),
            f"Unexpected file type: {path}")


def safe_root(path):
    absolute = Path(os.path.abspath(path))
    require(absolute == absolute.resolve(), f"Redirected path: {path}")
    return absolute


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Upstream URL changed. Check the dependency lock.")


def download(spec, cache, offline):
    url, size = spec["url"], spec["bytes"]
    parts = urlsplit(url)
    name = parts.path.rsplit("/", 1)[-1]
    require(parts.scheme == "https" and parts.netloc == HOSTS[spec["kind"]]
            and not parts.fragment and not parts.query
            and re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*\.(zip|nupkg|whl)", name)
            and 0 < size < 100_000_000, "Invalid package in dependency lock")
    package = cache / name
    present = os.path.lexists(package)
    if present:
        regular(package)
        require(package.stat().st_size == size, f"Wrong cached size: {name}")
        data = package.read_bytes()
    else:
        require(not offline, f"Missing offline dependency: {name}")
        print(f"Downloading {name}", flush=True)
        with urllib.request.build_opener(NoRedirect).open(url, timeout=45) as response:
            require(response.status == 200, f"Unexpected response for {name}")
            data = response.read(size + 1)
    require(len(data) == size and hashlib.sha256(data).hexdigest() == spec["sha256"],
            f"Package hash or size mismatch: {name}")
    if not present:
        with tempfile.TemporaryDirectory(dir=cache) as temp:
            temp_file = Path(temp) / name
            temp_file.write_bytes(data)
            temp_file.replace(package)
    return data


def files(kind, archive):
    """Map only the NuGet desktop assets, private interpreter and runtime wheels."""
    if kind == "webview2":
        for name in WEBVIEW:
            yield "lib/" + name.rsplit("/", 1)[-1], archive.read(name)
        return
    for entry in archive.infolist():
        if entry.is_dir():
            continue
        name = entry.filename
        if kind == "cpython":
            if name in ("python.cat", "pythonw.exe", "_msi.pyd"):
                continue
            if name == "python311._pth":
                yield RUNTIME + "/" + name, PTH
                continue
            if name.endswith(".pyd") or name in ("libcrypto-3.dll", "libssl-3.dll",
                                                 "sqlite3.dll", "libffi-8.dll"):
                name = "DLLs/" + name
            prefix = RUNTIME
        else:
            prefix = VENDOR if kind == "vendor" else RUNTIME + "/Lib/site-packages"
        yield prefix + "/" + name, archive.read(entry)


def materialize(packages, cache, offline):
    entries = {}
    names = set()
    for spec in packages:
        archive_data = download(spec, cache, offline)
        with ZipFile(io.BytesIO(archive_data)) as archive:
            for name, data in files(spec["kind"], archive):
                parts = name.split("/")
                require(all(p not in ("", ".", "..") and not p.endswith((".", " "))
                            and not PureWindowsPath(p).is_reserved() for p in parts)
                        and not re.search(r'[\\:*?"<>|\x00-\x1f]', name)
                        and name.casefold() not in names,
                        f"Unsafe or duplicate dependency path: {name}")
                names.add(name.casefold())
                entries[name] = data
    return entries


def verify_digest(data, expected):
    # Pin the layout and every byte, including the interpreter search path.
    rows = "".join(f"{hashlib.sha256(data[k]).hexdigest()}  {k}\n" for k in sorted(data))
    require(hashlib.sha256(rows.encode("utf-8")).hexdigest() == expected,
            "Dependency file set or content differs from the lock")
    print(f"Verified {len(data)} dependency files")


def staged_files(base):
    data = {}
    for name in DIRECTORIES:
        path = base / name
        require(path.resolve() == path, f"Redirected directory: {name}")
        regular(path, directory=True)
        for leaf in path.rglob("*"):
            is_dir = leaf.is_dir()
            regular(leaf, directory=is_dir)
            if not is_dir:
                data[leaf.relative_to(base).as_posix()] = leaf.read_bytes()
    return data


def stage(base, entries):
    for name in DIRECTORIES:
        path = base / name
        require(path.resolve() == path and not os.path.lexists(path),
                f"Use a fresh staging directory. Existing or redirected path: {path}")
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base, prefix=".deps-") as folder:
        temp = Path(folder)
        for name, data in entries.items():
            path = temp / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(data)
        for name in DIRECTORIES:
            path = base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            (temp / name).rename(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, help="Fresh workbench staging root")
    parser.add_argument("--cache", type=Path, help="Build-only package cache")
    parser.add_argument("--offline", action="store_true", help="Fail on cache miss")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fetch-only", action="store_true", help="Only prepare the cache")
    mode.add_argument("--verify", action="store_true", help="Check staged files without network or cache")
    args = parser.parse_args()
    if not args.dest and not args.fetch_only:
        parser.error("--dest is required unless using --fetch-only")
    if not args.cache and not args.verify:
        parser.error("--cache is required unless using --verify")
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    if args.verify:
        verify_digest(staged_files(safe_root(args.dest)), lock["tree_sha256"])
        return
    cache = safe_root(args.cache)
    if not args.fetch_only:
        base = safe_root(args.dest)
        require(not cache.is_relative_to(base) and not base.is_relative_to(cache),
                "Staging and cache directories must be separate")
    if not args.offline:
        cache.mkdir(parents=True, exist_ok=True)
    regular(cache, directory=True)
    # An extracted offline runtime is acceptable only with the same complete tree pin.
    tree = cache / "verified-runtime"
    if args.offline and os.path.lexists(tree):
        regular(tree, directory=True)
        entries = staged_files(safe_root(tree))
    else:
        entries = materialize(lock["packages"], cache, args.offline)
    verify_digest(entries, lock["tree_sha256"])
    if not args.fetch_only:
        stage(base, entries)
        verify_digest(staged_files(base), lock["tree_sha256"])


if __name__ == "__main__":
    try:
        main()
    except (BadZipFile, KeyError, OSError, ValueError) as exc:
        print(f"Dependency error: {exc}", file=sys.stderr)
        sys.exit(1)

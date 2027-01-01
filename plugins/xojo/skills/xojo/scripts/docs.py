#!/usr/bin/env python3
"""Mirror the Xojo documentation site and convert it for agent use.

    sync    download https://documentation.xojo.com into assets/
    build   convert assets/ into Markdown and index files in references/

`sync` downloads the release archive Xojo publishes for each documentation
build, and is a cheap no-op when that archive has not changed. With
--live-site it then verifies every page against the live site: the site is a
Sphinx build served by plain Apache, so every file carries a real per-file
ETag and Last-Modified, which `sync` keeps in requests.tsv and replays as
conditional requests.

`sync` also downloads Xojo's sample projects from GitHub. They need no build.
"""

from __future__ import annotations

import argparse
import contextlib
import fnmatch
import hashlib
import json
import os
import re
import shutil
import sys
import time
import zipfile
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlsplit

import archive
from helptext import (
    HelpConfig,
    HelpfulParser,
    SECONDS_MAX,
    nonneg_float,
    nonneg_int,
)
from httpclient import RequestError, Session
from progress import Progress, megabytes
from convert import (
    DESCRIPTION_SECTIONS,
    ROLE_TEXT,
    SHARED,
    md_path,
    unquote,
    Counter,
    Page,
    Renderer,
    Resolver,
    parse_inventory_labels,
    parse_page,
    tables,
)

BASE_URL = "https://documentation.xojo.com"
SCRIPT_DIR = Path(__file__).resolve().parent
# Both trees live at the skill root, beside scripts/, following the Agent Skill
# layout: assets/ holds the downloaded mirror, references/ the material an agent
# reads. They resolve from the script, not the working directory, so the data
# always lands with the tool that manages it.
SKILL_DIR = SCRIPT_DIR.parent
# Each command owns one subfolder and writes nowhere else, so anything else kept
# in assets/ or references/ -- starter projects, notes -- is never touched.
DEFAULT_ASSETS = SKILL_DIR / "assets" / "documentation.xojo.com"
DEFAULT_REFERENCES = SKILL_DIR / "references" / "documentation"
DEFAULT_SAMPLES = SKILL_DIR / "assets" / "XojoProjectFormatReference"
SAMPLES_URL = "https://github.com/xojo/XojoProjectFormatReference/archive/refs/heads/main.zip"
# Far above the real size. Stops an archive that would fill the disk.
SAMPLES_MAX_BYTES = 100 * 1024 * 1024
DEFAULT_ABORT_AFTER = 5
MANIFEST_NAME = "requests.tsv"
# Hand-maintained deprecations the documentation does not state deterministically:
# language keywords, global functions, symbols the current docs no longer describe,
# and notes about semantics that changed alongside a rename.
OVERRIDES = SCRIPT_DIR / "deprecation-overrides.tsv"
# Names that the documentation gets wrong. Each was checked with the compiler
# and the framework of Xojo 2026r4.
CORRECTIONS = SCRIPT_DIR / "documentation-corrections.tsv"
SIGNATURES = SCRIPT_DIR / "signature-corrections.tsv"
# Members that a page has only in a sentence, or only in its summary table.
ADDITIONS = SCRIPT_DIR / "member-additions.tsv"
MANIFEST_HEADER = ("path", "date", "etag")
# Retries for the archive HEAD probes and download. The --retries flag governs
# only the per-page live-site pass.
ARCHIVE_RETRIES = 3
SYNC_STATE_NAME = "sync-state.json"
BUILD_STATE_NAME = "build-state.json"
SAMPLES_ETAG_NAME = "archive-etag.txt"

# What a user types from the skill root, which is where assets/ and
# references/ live and therefore where the defaults make sense.
DOCS_PROG = "python3 scripts/docs.py"
DOCS_COLOR_ENV = "XOJO_DOCS_COLOR"

DOCS_COMMAND_BLURBS = {
    "sync": "Download the documentation and samples into assets/",
    "build": "Convert the mirror into Markdown and indexes in references/",
}

DOCS_HELP = HelpConfig(
    prog=DOCS_PROG,
    command_blurbs=DOCS_COMMAND_BLURBS,
    root_examples=(
        "sync",
        "build",
        "sync --live-site",
    ),
    command_examples={
        "sync": (
            "sync",
            "sync --force-archive",
            "sync --live-site --delay 0.5",
            "sync ~/xojo-mirror",
        ),
        "build": (
            "build",
            "build ~/xojo-markdown --source ~/xojo-mirror",
        ),
    },
    learn_more=(
        "The two commands are ordered: sync downloads, then build converts.",
        "Both default to the skill's own assets/ and references/ folders,",
        "wherever you run the script from.",
    ),
    color_env=DOCS_COLOR_ENV,
)


class DocsParser(HelpfulParser):
    """The documentation CLI using the skills' shared help style."""

    help_config = DOCS_HELP


def release_arg(value: str) -> str:
    """A Xojo release like 2026r2, as used in the archive filename."""
    if not re.fullmatch(r"\d{4}r\d+", value.strip()):
        raise argparse.ArgumentTypeError(f"expected a release like 2026r2, got {value!r}")
    return value.strip()


def pos_float(value: str) -> float:
    """A timeout of 0 would put every socket in non-blocking mode."""
    try:
        number = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a number")
    if not 0 < number <= SECONDS_MAX:  # False for nan, on purpose
        raise argparse.ArgumentTypeError(
            "must be greater than zero, at most %d" % SECONDS_MAX
        )
    return number

# Site-level artifacts that are not listed in objects.inv. objects.inv is what
# enumerates the pages, so it is fetched first.
SITE_FILES = [
    "objects.inv",
    "llms.txt",
    "llms-full.txt",
]

# Apache's mod_deflate appends "-gzip" to the ETag when it compresses a
# response, but validates If-None-Match against the *uncompressed* tag, so
# echoing the suffixed value back never matches and every page re-downloads
# (Apache bug 45023). Record what the server sent; strip the suffix on replay.
GZIP_ETAG_SUFFIX = re.compile(r'-gzip("?)$')

NEW, UNCHANGED, MISSING, FAILED = "new", "unchanged", "missing", "failed"

# Pages `build` leaves out by default. `sync` still mirrors them, so the local
# copy of the site stays complete; these are simply not worth converting.
DEFAULT_EXCLUDES = (
    "404",           # the site's own not-found page
    "_Unpublished/",  # drafts, linked from nowhere
    "espanol/",      # Spanish translations of pages that exist in English
    "fine_print/",   # license and trademark boilerplate, not reference material
    "fullsearch",    # a raw HTML search widget, no prose
    "whitesands",    # a scratch page of docutils sample markup
)


class SyncAborted(RuntimeError):
    """Raised when the server stops answering and retrying is not helping."""


# ==========================================================================
# sync
# ==========================================================================


def local_path(root: Path, url: str) -> Path:
    """Where a fetched URL is stored.

    Keys are full URLs so the manifest can describe more than one host, but the
    on-disk name is the *decoded* path: the archive from files.xojo.com ships
    `+.rst.txt`, and a mirror that also wrote `%2B.rst.txt` would hold the same
    page twice.
    """
    return root / unquote(urlsplit(url).path).lstrip("/")


def safe_docnames(docnames: list[str]) -> list[str]:
    """Drop inventory entries that would escape the mirror root.

    A docname is joined onto a filesystem path and written to; the archive
    import rejects the same shape ("unsafe path in archive"), and the
    live-site path has to as well, or a hostile objects.inv writes outside
    the mirror.
    """
    safe = []
    for name in docnames:
        if (name.startswith("/") or "\\" in name
                or ".." in PurePosixPath(name).parts):
            print(f"  ignoring unsafe path: {name!r}", file=sys.stderr)
            continue
        safe.append(name)
    return safe


class Manifest:
    """url -> (date, etag), persisted as a tab-separated file."""

    def __init__(self, path: Path):
        self.path = path
        self.entries: dict[str, tuple[str, str]] = {}
        self.dirty = False
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        with self.path.open(encoding="utf-8") as handle:
            for lineno, line in enumerate(handle, 1):
                line = line.rstrip("\n")
                if not line:
                    continue
                fields = line.split("\t")
                if len(fields) != 3:
                    print(f"  warning: {self.path}:{lineno} malformed, ignored", file=sys.stderr)
                    continue
                if lineno == 1 and tuple(fields) == MANIFEST_HEADER:
                    continue
                self.entries[fields[0]] = (fields[1], fields[2])

    def get(self, path: str) -> tuple[str, str] | None:
        return self.entries.get(path)

    def set(self, path: str, date: str, etag: str) -> None:
        self.entries[path] = (date, etag)
        self.dirty = True

    def remove(self, path: str) -> None:
        if self.entries.pop(path, None) is not None:
            self.dirty = True

    def save(self) -> None:
        if not self.dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(f"{self.path.name}.{os.getpid()}.part")
        with tmp.open("w", encoding="utf-8") as handle:
            handle.write("\t".join(MANIFEST_HEADER) + "\n")
            for key in sorted(self.entries):
                date, etag = self.entries[key]
                handle.write(f"{key}\t{date}\t{etag}\n")
        os.replace(tmp, self.path)
        self.dirty = False


class Downloader:
    def __init__(
        self,
        root: Path,
        manifest: Manifest,
        delay: float,
        retries: int,
        timeout: float,
        abort_after: int = DEFAULT_ABORT_AFTER,
        base_url: str = BASE_URL,
        session: Session | None = None,
    ):
        self.root = root
        self.manifest = manifest
        self.delay = delay
        self.retries = retries
        self.timeout = timeout
        self.abort_after = abort_after
        self.base_url = base_url.rstrip("/")
        self.consecutive_failures = 0
        # A Session pools connections, so all 2000+ requests reuse a single
        # keep-alive socket instead of reconnecting (and re-doing the TLS
        # handshake) per file. It also pools per host, so the archive stage can
        # share it.
        self.session = session or Session()
        self._last_request = 0.0
        self.counts = {NEW: 0, UNCHANGED: 0, MISSING: 0, FAILED: 0}
        # Set to a Progress while one is drawn, so a missing or failed file is
        # reported without landing on top of the bar. See _log.
        self.progress = None

    def _log(self, text: str, stream=sys.stderr) -> None:
        if self.progress:
            self.progress.log(text, stream)
        else:
            print(text, file=stream)

    def _throttle(self) -> None:
        wait = self.delay - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()

    def _conditional_headers(self, url: str, local: Path) -> dict[str, str]:
        # Only replay validators when the local copy is actually on disk --
        # otherwise a 304 would leave us permanently without the file.
        if not local.exists():
            return {}
        entry = self.manifest.get(url)
        if not entry:
            return {}
        date, etag = entry
        if etag:
            return {"If-None-Match": GZIP_ETAG_SUFFIX.sub(r"\1", etag)}
        if date:
            return {"If-Modified-Since": date}
        return {}

    def fetch(self, path: str) -> str:
        """Fetch one path, tallying the outcome and tripping the abort guard.

        A file that cannot be fetched is reported and skipped; the sync keeps
        going, and because no manifest entry is written the next run retries it.
        But a run of consecutive failures means the server has stopped serving
        us, and grinding through thousands more requests helps nobody, so that
        aborts the sync.
        """
        status = self._fetch(path)
        self.counts[status] += 1

        if status != FAILED:
            self.consecutive_failures = 0
            return status

        self.consecutive_failures += 1
        if self.abort_after and self.consecutive_failures >= self.abort_after:
            raise SyncAborted(
                f"{self.consecutive_failures} files in a row failed after "
                f"{self.retries} retries each with exponential backoff. "
                f"The server has stopped answering. Giving up."
            )
        return status

    def _fetch(self, path: str) -> str:
        # The manifest is keyed by the full URL, so it can describe more than
        # one host. The path is quoted for the request; local_path decodes it
        # again for storage.
        url = f"{self.base_url}/{quote(path)}"
        local = local_path(self.root, url)
        headers = self._conditional_headers(url, local)

        for attempt in range(1, self.retries + 2):
            self._throttle()
            # The body read sits inside the same try as the request: a
            # connection that dies mid-transfer is the same kind of failure
            # as one that dies on connect, and earns the same retry.
            try:
                with self.session.get(
                    url, headers=headers, timeout=self.timeout
                ) as response:
                    if response.status_code == 304:
                        return UNCHANGED
                    if response.status_code == 404:
                        self._log(f"  missing {path}")
                        return MISSING
                    if response.status_code == 429 or response.status_code >= 500:
                        if attempt > self.retries:
                            self._log(f"  failed  {path}: HTTP {response.status_code}")
                            return FAILED
                        self._backoff(attempt, response.headers.get("Retry-After"))
                        continue
                    if response.status_code != 200:
                        self._log(f"  failed  {path}: HTTP {response.status_code}")
                        return FAILED
                    self._write(local, response)
            except RequestError as exc:
                if attempt > self.retries:
                    self._log(f"  failed  {path}: {exc}")
                    return FAILED
                self._backoff(attempt, None)
                continue

            self.manifest.set(
                url,
                response.headers.get("Last-Modified", ""),
                response.headers.get("ETag", ""),
            )
            return NEW

        return FAILED

    def _write(self, local: Path, response) -> None:
        # Write to a sibling .part and rename, so an interrupted transfer never
        # leaves a truncated file that the manifest claims is current.
        local.parent.mkdir(parents=True, exist_ok=True)
        tmp = local.with_name(f"{local.name}.{os.getpid()}.part")
        try:
            with tmp.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=65536):
                    handle.write(chunk)
            os.replace(tmp, local)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise

    def _backoff(self, attempt: int, retry_after: str | None) -> None:
        wait = 2.0 ** (attempt - 1)
        if retry_after:
            try:
                wait = max(wait, float(retry_after))
            except ValueError:
                pass
        time.sleep(wait)


def report_inventory_diff(sources: Path, docnames: list[str]) -> None:
    """Say what the inventory gained and lost, without touching either.

    Pages are never deleted: `build` enumerates from objects.inv, so a page
    dropped upstream is already excluded from the output, and leaving the file
    in place means nothing is ever lost to a bad inventory.
    """
    if not sources.is_dir():
        return
    on_disk = {
        p.relative_to(sources).as_posix().removesuffix(".rst.txt")
        for p in sources.rglob("*.rst.txt")
    }
    added = sorted(set(docnames) - on_disk)
    orphans = sorted(on_disk - set(docnames))

    if added:
        print(f"\nNew pages ({len(added)})")
        for docname in added[:20]:
            print(f"  {docname}")
        if len(added) > 20:
            print(f"  ... and {len(added) - 20} more")
    if orphans:
        print(f"\nNo longer in objects.inv ({len(orphans)}), left in place")
        for docname in orphans[:20]:
            print(f"  {docname}")
        if len(orphans) > 20:
            print(f"  ... and {len(orphans) - 20} more")


def mirror_is_usable(root: Path) -> bool:
    """Whether assets/ already holds a complete mirror."""
    inventory, sources = root / "objects.inv", root / "_sources"
    if not inventory.is_file() or not sources.is_dir():
        return False
    try:
        _, docnames = parse_inventory_labels(inventory)
    except Exception:
        return False
    names = {unquote(d) for d in docnames}
    if len(names) < 1000:
        return False
    present = sum(1 for name in names if (sources / f"{name}.rst.txt").is_file())
    return present >= 0.99 * len(names)


@contextlib.contextmanager
def download_folder(root: Path) -> Iterator[Path]:
    """A temporary folder beside `root`, so its files can be renamed into place."""
    # Named by process, so two syncs never share a download folder.
    for left in root.parent.glob(root.name + ".*download"):
        if left.stat().st_mtime < time.time() - 86400:  # from a killed sync
            shutil.rmtree(left, ignore_errors=True)
    work = root.with_name(f"{root.name}.{os.getpid()}.download")
    work.mkdir(parents=True, exist_ok=True)
    try:
        yield work
    finally:
        shutil.rmtree(work, ignore_errors=True)


def import_archive(
    session: Session, root: Path, manifest: Manifest, args: argparse.Namespace
) -> None:
    """Bring the mirror up to date from the newest release archive.

    The archive is rebuilt upstream from time to time, so its ETag and
    Last-Modified are recorded in the manifest and replayed as a conditional
    request: when the archive has not changed since the last sync, the whole
    step is one request that answers 304 and nothing is written.

    Raises ArchiveError / ArchiveUnavailable; the caller decides whether that
    is fatal. Nothing under `root` is touched until the staged copy validates.
    """
    forced = bool(args.force_archive or args.archive_release)
    current = archive.recorded_release(manifest.entries)
    kw = {"timeout": args.timeout, "retries": ARCHIVE_RETRIES}

    if args.archive_release:
        newest = archive.parse_release(args.archive_release)
        if not archive.probe(session, newest, **kw):
            raise archive.ArchiveError(f"{newest} is not published")
    elif current:
        newest = archive.walk_forward(session, current, **kw)
    else:
        newest = archive.find_newest(session, datetime.now(timezone.utc).year, **kw)

    # Validators are only replayed over a mirror that is really there, so a
    # deleted or gutted mirror can never be "current" by manifest alone.
    conditional: dict[str, str] = {}
    if not forced and mirror_is_usable(root):
        entry = manifest.get(newest.url)
        if entry:
            date, etag = entry
            if etag:
                conditional["If-None-Match"] = GZIP_ETAG_SUFFIX.sub(r"\1", etag)
            elif date:
                conditional["If-Modified-Since"] = date

    print(f"Archive {newest}")

    with download_folder(root) as work:
        staged = work / "staged"
        tgz = work / newest.filename
        with Progress("Downloading", 0) as bar:
            seen = [0]

            def progress(received: int, total: int) -> None:
                # download() retries a failed attempt from the beginning, so
                # the count can go backwards; say why rather than let the bar
                # slide back on its own. Content-Length is only known once the
                # response arrives, hence the late total.
                if received < seen[0]:
                    bar.log("  transfer restarted; downloading again from 0%")
                seen[0] = received
                bar.update(received, megabytes(received, total), total=total)

            result = archive.download(
                session, newest.url, tgz, timeout=args.timeout,
                retries=ARCHIVE_RETRIES, on_progress=progress,
                headers=conditional or None,
            )
        if result is None:
            print(f"  {newest.filename} is unchanged since the last sync\n")
            return
        date, etag = result
        print(f"  downloaded {tgz.stat().st_size // (1024 * 1024)} MB")

        seeded = archive.extract(tgz, staged, BASE_URL)
        archive.validate(staged, parse_inventory_labels)
        copied = archive.merge(staged, root)
        print(f"  imported {copied} files")

        if current and current != newest:
            manifest.remove(current.url)
        for url, value in seeded.items():
            manifest.set(url, *value)
        manifest.set(newest.url, date, etag)
        manifest.save()
    print()


def import_samples(session: Session, root: Path, timeout: float, force: bool = False) -> bool:
    """Replace `root` with Xojo's current sample projects. False when unchanged.

    `root` is replaced as a whole, and only by a complete archive.
    """
    etag_file = root / SAMPLES_ETAG_NAME
    headers = None
    if etag_file.is_file() and not force:
        headers = {"If-None-Match": etag_file.read_text(encoding="utf-8")}

    with download_folder(root) as work:
        path = work / "samples.zip"
        result = archive.download(
            session, SAMPLES_URL, path, timeout=timeout, retries=1, headers=headers
        )
        if result is None:
            return False

        staged = work / "staged"
        with zipfile.ZipFile(path) as zf:
            infos = zf.infolist()
            if sum(info.file_size for info in infos) > SAMPLES_MAX_BYTES:
                raise archive.ArchiveError("the sample archive is too large")
            if len(safe_docnames([info.filename for info in infos])) < len(infos):
                raise archive.ArchiveError("unsafe path in the sample archive")
            # zipfile never creates a link: it writes one as a small text file.
            zf.extractall(staged)

        # GitHub puts everything in one folder named after the branch.
        tops = list(staged.iterdir())
        if len(tops) != 1 or not (tops[0] / "LICENSE").is_file() \
                or not any(tops[0].rglob("*.xojo_project")):
            raise archive.ArchiveError("the sample archive is incomplete")
        (tops[0] / SAMPLES_ETAG_NAME).write_text(result[1], encoding="utf-8")

        old = work / "old"
        if root.exists():
            root.rename(old)
        try:
            tops[0].rename(root)
        except OSError:
            if old.exists():
                old.rename(root)
            raise
    return True


def sync_samples(root: Path, timeout: float, force: bool = False) -> None:
    """Update the sample projects, or warn and keep the copy that is there."""
    print(f"\nSample projects -> {root}")
    try:
        with Session() as session:
            updated = import_samples(session, root, timeout, force)
    except Exception as exc:  # The samples must never fail the documentation sync.
        kept = "Kept the earlier copy." if root.is_dir() else "There is no local copy."
        print(f"  warning: not updated ({exc}). {kept}", file=sys.stderr)
    else:
        print("  downloaded" if updated else "  unchanged since the last sync")


def write_sync_state(root: Path, manifest: Manifest, live_site: bool) -> None:
    """Record when sync last completed, for the skill's periodic refresh check."""
    release = archive.recorded_release(manifest.entries)
    state = {
        "synced": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "release": str(release) if release else None,
        "live_site": live_site,
    }
    path = root / SYNC_STATE_NAME
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def run_sync(args: argparse.Namespace) -> int:
    status = sync_documentation(args)
    # A mirror in a folder of the user's own gets no samples beside it.
    if status != 130 and Path(args.dest).expanduser().resolve() == DEFAULT_ASSETS.resolve():
        try:
            sync_samples(DEFAULT_SAMPLES, args.timeout, args.force_archive)
        except KeyboardInterrupt:
            print("\nInterrupted.", file=sys.stderr)
            return 130
    return status


def sync_documentation(args: argparse.Namespace) -> int:
    root = Path(args.dest).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    manifest = Manifest(root / MANIFEST_NAME)
    session = Session()
    downloader = Downloader(
        root, manifest, args.delay, args.retries, args.timeout, args.abort_after,
        session=session,
    )

    print(f"Syncing {BASE_URL} -> {root}")
    if args.live_site:
        print(
            f"  delay {args.delay}s, {args.retries} retries, {args.timeout}s "
            f"timeout, abort after {args.abort_after or 'never'}"
        )
    print()

    live_pass = args.live_site
    try:
        import_archive(session, root, manifest, args)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        manifest.save()
        return 130
    except (archive.ArchiveUnavailable, archive.ArchiveError) as exc:
        reason = (
            "host unreachable"
            if isinstance(exc, archive.ArchiveUnavailable)
            else "unusable"
        )
        print(f"Archive {reason} ({exc}).", file=sys.stderr)
        if not live_pass:
            if mirror_is_usable(root):
                print(
                    "The mirror was left as it is. Re-run sync later, or run "
                    "sync --live-site to update from the live site instead.",
                    file=sys.stderr,
                )
                manifest.save()
                return 1
            print("Bootstrapping from the live site instead.\n", file=sys.stderr)
            live_pass = True
    finally:
        manifest.save()

    if not live_pass:
        write_sync_state(root, manifest, live_site=False)
        print("Mirror is current. Run `build` to refresh references/.")
        return 0

    aborted = False
    try:
        print(f"Site files ({len(SITE_FILES)})")
        for path in SITE_FILES:
            print(f"  {downloader.fetch(path):9} {path}")

        inventory = root / "objects.inv"
        if not inventory.exists():
            print("\nobjects.inv missing: cannot enumerate pages.", file=sys.stderr)
            return 1

        try:
            _, inventory_names = parse_inventory_labels(inventory)
        except Exception as exc:
            print(f"\n{inventory} is unreadable ({exc}). Delete it and re-run "
                  "sync.", file=sys.stderr)
            return 1
        docnames = safe_docnames(sorted({unquote(d) for d in inventory_names}))
        report_inventory_diff(root / "_sources", docnames)

        print(f"\nPages from objects.inv ({len(docnames)})")
        try:
            with Progress("Pages", len(docnames)) as bar:
                downloader.progress = bar
                for index, docname in enumerate(docnames, 1):
                    status = downloader.fetch(f"_sources/{docname}.rst.txt")
                    bar.update(index, f"{index}/{len(docnames)}")
                    if status == NEW:
                        bar.log(f"  updated  {docname}")
                    if index % 100 == 0:
                        manifest.save()
        finally:
            # The bar is gone; later reports print for themselves again.
            downloader.progress = None
    except SyncAborted as exc:
        print(f"\n\nAborted: {exc}", file=sys.stderr)
        aborted = True
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
    finally:
        manifest.save()

    counts = downloader.counts
    print(
        f"\n{'Aborted' if aborted else 'Done'}. {counts[NEW]} downloaded, "
        f"{counts[UNCHANGED]} unchanged, {counts[MISSING]} missing, "
        f"{counts[FAILED]} failed."
    )
    print(f"Manifest: {manifest.path}")
    if aborted:
        print("Re-run sync to resume; completed files will answer 304.")
        return 2
    if counts[FAILED]:
        return 1
    write_sync_state(root, manifest, live_site=True)
    return 0


# ==========================================================================
# build
# ==========================================================================


def load_overrides() -> dict[str, tuple[str, str, str]]:
    """name -> (deprecated_in, replacement, note)."""
    if not OVERRIDES.exists():
        return {}
    rows: dict[str, tuple[str, str, str]] = {}
    for lineno, line in enumerate(OVERRIDES.read_text(encoding="utf-8").splitlines(), 1):
        fields = line.rstrip("\n").split("\t")
        if lineno == 1 or not line.strip():
            continue
        if len(fields) < 4:
            print(f"  warning: {OVERRIDES.name}:{lineno} needs 4 columns", file=sys.stderr)
            continue
        rows[fields[0]] = (fields[1], fields[2], fields[3])
    return rows


def load_corrections(path: Path | None = None) -> list[list[str]]:
    path = path or CORRECTIONS
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()[1:]
    return [line.split("\t") for line in lines if line.strip()]


def corrected(name: str, corrections: list[list[str]]) -> tuple[str, str]:
    """(the name Xojo uses, what to say about it)"""
    for documented, actual, note in corrections:
        tail = name[len(documented) :]
        if actual and name.startswith(documented) and tail[:1] in ("", "."):
            return actual + tail, f"The documentation calls this {name}."
        if not actual and fnmatch.fnmatchcase(name, documented):
            return name, note
    return name, ""


def correct_names(rows: list[tuple[str, ...]], flags_at: int, note_at: int) -> list[tuple[str, ...]]:
    """Apply CORRECTIONS to index rows, and drop exact duplicates."""
    corrections = load_corrections()
    result = []
    for row in map(list, rows):
        name, note = corrected(row[0], corrections)
        if note and "deprecated" not in row[flags_at]:
            row[0] = name
            row[note_at] = " ".join(filter(None, [row[note_at], note]))
        result.append(tuple(row))
    return list(dict.fromkeys(result))


# "Task.UpdateUI event", "Clipboard.MacData (use RawData) (2005r1)"
ITEM = re.compile(r"([A-Za-z_]\w*(?:\.\w+)+)(?: (?:event|method|property))?(?:,? ?[-(=].*|, use .*)?|([A-Za-z_]\w*)(?: ?\(.*)?")
CONTROL_EVENT = re.compile(r"(Desktop\w+) (\w+) event")
# Xojo's list says that these were removed, but Xojo 2026r4 compiles them.
NOT_REMOVED = {"toolbaritem"}


def listed_deprecations(page: Page | None) -> Iterator[tuple[str, str, str]]:
    """(name, status, release) from Xojo's release-by-release list."""
    for section in page.sections if page else ():
        release = re.fullmatch(r"(\d{4}) release (\d+(?:\.\d+)?)", section.key)
        if not release and section.key != "earlier releases":
            continue
        version = f"{release.group(1)}r{release.group(2)}" if release else ""
        for _, _, _, rows in tables(section.lines):
            for row in rows:
                if len(row) < 2 or row[1].strip() not in ("Deprecated", "Removed"):
                    continue
                text = ROLE_TEXT.sub(r"\1", row[0]).replace("`", "").strip()
                text = CONTROL_EVENT.sub(r"\1.\2 event", text)
                if item := ITEM.fullmatch(text):
                    yield item.group(1) or item.group(2), row[1].strip().lower(), version


def is_excluded(docname: str, prefixes: tuple[str, ...]) -> bool:
    return any(docname == p or docname.startswith(p) for p in prefixes)


def write_if_changed(path: Path, text: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")
    # Bytes, because a file an interrupted build cut short may not decode.
    if path.exists() and path.read_bytes() == data:
        return False
    path.write_bytes(data)
    return True


def join(lines: list[str]) -> str:
    """Collapse runs of blank lines and end with exactly one newline."""
    out: list[str] = []
    for line in lines:
        if not line.strip():
            if out and not out[-1]:
                continue
            out.append("")
        else:
            out.append(line.rstrip())
    while out and not out[0]:
        out.pop(0)
    while out and not out[-1]:
        out.pop()
    return "\n".join(out) + "\n"


def render_page(page: Page, renderer: Renderer) -> str:
    """The small file: prose and summary tables, no per-member detail."""
    title = renderer.inline(page.title, page.docname)
    lines = [f"# {title}", ""]
    if page.kind:
        lines += [f"*{page.kind}*", ""]

    if page.sections:
        # The first section is the page title itself; its body is intro content
        # (for a class, the superclass name) and belongs under the H1, not under
        # a heading of its own.
        intro, rest = page.sections[0], page.sections[1:]
        lines += renderer.block(intro.lines, page.docname)
    else:
        rest = []
        lines += renderer.block(page.preamble, page.docname)

    for section in rest:
        if section.key in DESCRIPTION_SECTIONS:
            continue
        level = min(max(section.level, 2), 6)
        heading = renderer.inline(section.title, page.docname)
        if section.anchor:
            lines += ["", f'<a id="{section.anchor}"></a>']
        lines += ["", "#" * level + f" {heading}", ""]
        lines += renderer.block(section.lines, page.docname, base_level=level)

    if page.has_members:
        target = md_path(posixpath_basename(page.docname) + ".members.md")
        lines += [
            "",
            "---",
            "",
            f"[Member details for {title}]({target}) "
            f"({len(page.members)} members)",
        ]
    return join(lines)


def render_members(page: Page, renderer: Renderer) -> str:
    """The large file: one section per member, each with an explicit anchor."""
    base = posixpath_basename(page.docname)
    title = renderer.inline(page.title, page.docname)
    lines = [
        f"# {title} members",
        "",
        f"[← back to {title}]({md_path(base + '.md')})",
        "",
    ]

    by_kind: dict[str, list] = {}
    for member in page.members:
        by_kind.setdefault(member.kind, []).append(member)

    for kind in ("property", "method", "event", "constant", "enumeration", "delegate"):
        members = by_kind.get(kind)
        if not members:
            continue
        lines += ["", f"## {kind.capitalize()} descriptions", ""]
        for member in members:
            signature = renderer.inline(member.signature, page.docname)
            lines += [
                "",
                f'<a id="{member.anchor}"></a>',
                "",
                f"### {renderer.inline(member.qualified, page.docname)}",
                "",
                f"**{member.name}**{joiner(signature)}",
                "",
            ]
            if member.flags:
                lines += [f"*{member.flags}*", ""]
            lines += renderer.block(member.body, page.docname, base_level=4)

    return join(lines)


def joiner(signature: str) -> str:
    """Method signatures start with "(" and want no space; "As Type" wants one."""
    if not signature:
        return ""
    return signature if signature.startswith("(") else " " + signature


def plain_signature(renderer: Renderer, signature: str, docname: str) -> str:
    """A signature as code: some have malformed roles or emphasis."""
    text = renderer.inline(signature, docname, plain=True)
    text = re.sub(r":?\b(?:doc|ref):`?([^`<]*?)\s*(?:<[^>]*>)?`", r"\1", text, flags=re.I)
    text = re.sub(r"<[^>]*>", "", text)
    return re.sub(r"\*+([^*]+)\*+", r"\1", text).replace("`", "").replace("\\(", "(")


def posixpath_basename(docname: str) -> str:
    return docname.rsplit("/", 1)[-1]


def tsv(path: Path, header: tuple[str, ...], rows: list[tuple[str, ...]]) -> None:
    def clean(value: str) -> str:
        return " ".join(str(value).split())

    text = "\t".join(header) + "\n"
    text += "".join("\t".join(clean(c) for c in row) + "\n" for row in rows)
    write_if_changed(path, text)


def first_sentence(page: Page, renderer: Renderer) -> str:
    for section in page.sections:
        if section.key != "description":
            continue
        for line in section.lines:
            stripped = line.strip()
            if not stripped or stripped.startswith(".."):
                continue
            text = renderer.inline(stripped, page.docname, plain=True)
            parts = text.split(". ")
            return (parts[0] + ".") if len(parts) > 1 else text
    return ""


def build_inputs(source: Path) -> str:
    """A digest of everything the output depends on.

    The mirror (the inventory plus the name, size, and mtime of every
    source page), the deprecation overrides, and the converter's own
    sources. A build whose digest matches the last one has nothing to do.
    """
    digest = hashlib.sha256()
    for path in [source / "objects.inv", OVERRIDES, CORRECTIONS, SIGNATURES, ADDITIONS, *sorted(SCRIPT_DIR.glob("*.py"))]:
        if path.name.startswith("test_"):
            continue
        digest.update(path.name.encode("utf-8"))
        digest.update(path.read_bytes() if path.is_file() else b"")
    sources = source / "_sources"
    for path in sorted(sources.rglob("*.rst.txt")):
        stat = path.stat()
        digest.update(f"{path.relative_to(sources).as_posix()}\0{stat.st_size}\0{stat.st_mtime_ns}\n".encode("utf-8"))
    return digest.hexdigest()


def read_build_state(dest: Path) -> dict:
    """The last build's record, or {} when it is missing or malformed.

    `files` drives deletion, so entries that are not Markdown paths inside
    `dest` are dropped.
    """
    try:
        state = json.loads((dest / BUILD_STATE_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(state, dict) or not isinstance(state.get("files"), list):
        return {}
    names = [n for n in state["files"] if isinstance(n, str) and n.endswith(".md")]
    state["files"] = safe_docnames(names)
    return state


def write_build_state(dest: Path, files: set[str], inputs: str = "", include_all: bool = False) -> None:
    """Record the pages `build` owns, and what they were built from.

    Empty `inputs` marks an unfinished build, which never counts as current.
    """
    state = {
        "inputs": inputs,
        "include_all": include_all,
        "written": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "files": sorted(files),
    }
    dest.mkdir(parents=True, exist_ok=True)
    (dest / BUILD_STATE_NAME).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def prune_stale(dest: Path, previous: set[str], expected: set[str]) -> int:
    """Delete pages an earlier build wrote and the current one did not.

    Both sets hold paths relative to `dest`. Only files in `previous` are
    candidates, so anything `build` did not write is never touched.
    Directories the pruning empties are removed with their files.

    Membership is compared casefolded, because the comparison is asymmetric
    in cost: on a case-insensitive filesystem (macOS APFS) an upstream
    docname case change leaves the on-disk file at its old case -- the build
    writes through it without renaming -- and an exact comparison would
    delete the just-written current page. On a case-sensitive filesystem the
    worst case is retaining a stale page that differs only in case, which is
    harmless.
    """
    folded = {name.casefold() for name in expected}
    pruned = 0
    for name in sorted(previous):
        path = dest / name
        if name.casefold() in folded or not path.is_file():
            continue
        path.unlink()
        pruned += 1
        folder = path.parent
        while folder != dest and not any(folder.iterdir()):
            folder.rmdir()
            folder = folder.parent
    return pruned


def run_build(args: argparse.Namespace) -> int:
    source = Path(args.source).expanduser()
    dest = Path(args.dest).expanduser()
    sources = source / "_sources"
    inventory = source / "objects.inv"

    if not inventory.exists() or not sources.is_dir():
        print(
            f"No mirror at {source}. Run `sync` first.",
            file=sys.stderr,
        )
        return 1

    inputs = build_inputs(source)
    state = read_build_state(dest)
    previous = set(state.get("files", ()))
    # Older versions kept no list. The default folder holds only generated
    # pages, so all of its Markdown counts as written by `build`.
    if not state and dest.resolve() == DEFAULT_REFERENCES.resolve():
        previous = {path.relative_to(dest).as_posix() for path in dest.rglob("*.md")}
    if (
        not args.force
        and state.get("inputs") == inputs
        and state.get("include_all") == bool(args.include_all)
        and all((dest / name).is_file() for name in ("classes.tsv", "members.tsv", *previous))
    ):
        print("references/ is already current; nothing to do (use --force to rebuild).")
        return 0

    print(f"Building {source} -> {dest}\n")

    # objects.inv is the authority on which pages exist, not the filesystem.
    # `sync` never deletes, so a page dropped upstream can linger in the mirror;
    # enumerating from the inventory keeps it out of the output.
    try:
        labels, docnames = parse_inventory_labels(inventory)
    except Exception as exc:
        print(f"{inventory} is unreadable ({exc}). Re-run sync.", file=sys.stderr)
        return 1
    docnames = safe_docnames(sorted({unquote(d) for d in docnames}))
    print(f"Parsing {len(docnames)} pages")

    excludes = () if args.include_all else DEFAULT_EXCLUDES
    pages: dict[str, Page] = {}
    skipped = 0
    absent: list[str] = []
    for docname in docnames:
        if is_excluded(docname, excludes):
            skipped += 1
            continue
        file = sources / f"{docname}.rst.txt"
        if not file.is_file():
            absent.append(docname)
            continue
        pages[docname] = parse_page(docname, file.read_text(encoding="utf-8", errors="replace"))

    # Attach kind and flags from each page's summary tables. The tables name
    # their rows with the same :ref: label the description block anchors on,
    # so this join is exact rather than name-matched.
    # A deprecated page's title is not reliable as a name. Some carry the
    # wrong class (desktoppopupmenu.selectrowwithvalue is titled
    # "DesktopListBox.SelectRowWithValue"), some a suffixed class
    # (database.commit is titled "Database_Class.Commit"), and some a full
    # signature (listbox.heading). The docname stem is the stable identity, so
    # the symbol comes from the stem; the titles only contribute casing.
    casing: dict[str, str] = {}
    for docname, page in pages.items():
        bare = page.title.removesuffix(" (deprecated)").strip()
        low = bare.lower()
        if low == docname.rpartition("/")[2] and (
            low not in casing or not docname.startswith("api/deprecated/")
        ):
            casing[low] = bare

    def deprecated_symbol(docname: str, title: str) -> str:
        """The symbol an api/deprecated/ page describes, stem first.

        Falls back to the title whenever the stem does not parse as a dotted
        identifier whose member part the title confirms -- disambiguator
        stems like thread.run_method keep their title-based names.
        """
        symbol = title.removesuffix(" (deprecated)").strip()
        stem = docname.rpartition("/")[2].split("(", 1)[0]
        if "." not in stem or symbol.lower() == stem:
            return symbol
        class_low, _, member_low = stem.rpartition(".")
        match = re.match(r"[A-Za-z_][A-Za-z0-9_.]*", symbol)
        member = match.group(0).split(".")[-1] if match else ""
        if member.lower() != member_low or class_low not in casing:
            return symbol
        return f"{casing[class_low]}.{member}"

    # A deprecated page names its own replacement. Some are whole classes
    # (ListBox -> DesktopListBox), some are single members with their own page
    # (ListBox.ActiveCell -> DesktopListBox.ActiveTextControl). Index both by
    # the symbol they describe so a member can pick the more specific one.
    replacements: dict[str, tuple[str, str]] = {}
    for docname, page in pages.items():
        if not docname.startswith("api/deprecated/"):
            continue
        page.deprecated = True
        symbol = deprecated_symbol(docname, page.title)
        if symbol and (page.deprecated_in or page.replacement):
            replacements[symbol] = (page.deprecated_in, page.replacement)

    for docname, page in pages.items():
        for member in page.members + page.enumerations + page.constants:
            entry = page.summaries.get(member.anchor.lower())
            # A constant shares the anchor of the member that describes it.
            if entry and member not in page.constants:
                member.kind, member.flags = entry.kind, entry.flags
            if member.kind in ("method", "property") and member.qualified.lower() in SHARED:
                member.flags = ",".join(filter(None, ["shared", member.flags]))
            if page.deprecated:
                member.deprecated = True
            if member.deprecated:
                member.flags = ",".join(filter(None, ["deprecated", member.flags]))
                # Most precise first: the member's own page, then its own text,
                # then the blanket notice on the class it belongs to.
                specific = replacements.get(member.qualified)
                if specific and specific[1]:
                    member.deprecated_in, member.replacement = specific
                elif not member.replacement:
                    member.deprecated_in = member.deprecated_in or page.deprecated_in
                    member.replacement = page.replacement

    stats: Counter = Counter()
    renderer = Renderer(Resolver(pages, labels), stats)

    overrides = load_overrides()
    used: set[str] = set()

    def apply_override(name: str, version: str, replacement: str) -> tuple[str, str, str]:
        """Hand-maintained rows win: they fix bad parses as well as fill gaps."""
        replacement = replacement.removesuffix(" *method")
        row = overrides.get(name)
        if not row:
            return version, replacement, ""
        used.add(name)
        return (row[0] or version, row[1] or replacement, row[2])

    class_rows: list[tuple[str, ...]] = []
    member_rows: list[tuple[str, ...]] = []
    written = 0
    expected = {f"{docname}.md" for docname in pages}
    expected |= {f"{docname}.members.md" for docname, page in pages.items() if page.has_members}
    # Until this build completes, the output is not current, and both the old
    # and the new pages are `build`'s to prune later.
    write_build_state(dest, previous | expected)
    bar = Progress("Converting", len(pages))

    for index, (docname, page) in enumerate(sorted(pages.items()), 1):
        if write_if_changed(dest / f"{docname}.md", render_page(page, renderer)):
            written += 1
        if page.has_members:
            if write_if_changed(dest / f"{docname}.members.md", render_members(page, renderer)):
                written += 1

        # "＃If" has a full-width sign on its page. Index what people type.
        title = renderer.inline(page.title, docname, plain=True).replace("＃", "#")
        if page.deprecated:
            # Substitute the stem-derived symbol only when it differs, so the
            # " (deprecated)" suffix keeps distinguishing pages such as the
            # deprecated ListBox class from the ListBox topic page.
            symbol = deprecated_symbol(docname, title)
            if symbol != title.removesuffix(" (deprecated)").strip():
                title = symbol
        # The prose-harvested version/replacement describe THIS page only when
        # the page itself is deprecated; a guide that merely quotes someone
        # else's deprecation notice must not gain a deprecated_in of its own.
        version, replacement, note = apply_override(
            title.removesuffix(" (deprecated)").strip(),
            page.deprecated_in if page.deprecated else "",
            page.replacement if page.deprecated else "",
        )
        class_rows.append(
            (
                title,
                page.kind,
                # A note-only override on a current page (empty version) is
                # advice, not a deprecation -- Redim's compatibility-shim
                # note must not flag Redim as deprecated.
                "deprecated" if (page.deprecated or version) else "",
                version,
                replacement,
                note,
                str(len(page.members)),
                f"{docname}.md",
                first_sentence(page, renderer),
            )
        )
        # A few pages list members that only a related class describes.
        described = {m.name.lower() for m in page.members}
        for label, summary in page.summaries.items():
            target = renderer.resolver.members.get(label, "")
            if summary.name.lower() not in described and target.endswith(".members.md") and page.symbol.startswith("DBKit."):
                for signature in summary.signatures:
                    member_rows.append(
                        (
                            f"{page.symbol}.{summary.name}",
                            summary.kind,
                            plain_signature(renderer, signature, docname),
                            summary.flags,
                            "", "", "",
                            f"{target}#{label}",
                        )
                    )
        for member in page.members + page.enumerations + page.constants:
            # As with the page rows above: the harvested version/replacement
            # describe the member only when the member itself is deprecated.
            # A current member whose body merely discusses a deprecation must
            # not carry that sentence's fragments as its own replacement.
            qualified = renderer.inline(member.qualified, docname, plain=True)
            array = "()" if member.name.endswith("()") else ""
            qualified = qualified.removesuffix("()")
            path = f"{docname}{member.suffix}#{member.anchor}"
            in_ide = docname.startswith("topics/build_automation/ide_scripting/")
            facts = apply_override(
                qualified,
                member.deprecated_in if member.deprecated else "",
                member.replacement if member.deprecated else "",
            )
            for signature in dict.fromkeys([member.signature, *member.overloads]):
                member_rows.append(
                    (
                        qualified,
                        f"ide script {member.kind}" if in_ide else member.kind,
                        " ".join(filter(None, [array, plain_signature(renderer, signature, docname)])),
                        member.flags,
                        *facts,
                        path,
                    )
                )
            for value in member.values:
                deprecated = member.deprecated or value.deprecated
                member_rows.append(
                    (
                        name := f"{qualified}.{value.name}",
                        "enum value",
                        f"= {value.number}" if value.number else "",
                        "deprecated" if deprecated else "",
                        *apply_override(
                            name,
                            member.deprecated_in if member.deprecated else "",
                            member.replacement if member.deprecated else "",
                        ),
                        path,
                    )
                )
        bar.update(index, f"{index}/{len(pages)}")
    bar.clear()

    # A symbol the documentation no longer describes at all still has to be
    # findable -- that is the whole reason the override file exists -- so any
    # row that matched nothing is added rather than dropped. This runs BEFORE
    # the files are written; it once ran after, which reported the rows as
    # added while never writing them.
    added = 0
    for name in sorted(set(overrides) - used):
        version, replacement, note = overrides[name]
        if "." in name:
            member_rows.append((name, "", "", "deprecated", version, replacement, note, ""))
        else:
            class_rows.append((name, "", "deprecated", version, replacement, note, "0", "", ""))
        added += 1

    # A deprecated member's page also lists constants that are still current.
    current = {row[0].lower() for row in member_rows if "deprecated" not in row[3]}
    member_rows = [
        row for row in member_rows
        if not (row[1] == "constant" and "deprecated" in row[3] and row[0].lower() in current)
    ]

    # Some old names have no page. The list gives only their release.
    known = {re.sub(r"\s*\(.*| Method$", "", row[0]).lower() for row in member_rows + class_rows}
    known |= {"xojo", "append"}  # a prefix, and a method that code defines itself
    removed = set()
    for name, status, release in listed_deprecations(pages.get("resources/deprecations")):
        if status == "removed" and name.lower() not in NOT_REMOVED:
            removed.add(name.lower())
        if name.lower() in known:
            continue
        known.add(name.lower())
        if "." in name:
            member_rows.append((name, "", "", status, release, "", "", "resources/deprecations.md"))
        else:
            class_rows.append((name, "", status, release, "", "", "0", "resources/deprecations.md", ""))
    for rows in (member_rows, class_rows):
        flags_at = 3 if rows is member_rows else 2
        for i, row in enumerate(rows):
            name = re.sub(r"\s*\(.*", "", row[0]).lower()
            if row[flags_at].startswith("deprecated") and name in removed:
                rows[i] = (*row[:flags_at], row[flags_at] + ",removed", *row[flags_at + 1 :])
    member_rows += [
        (name, kind, signature, "", "", "", "", path)
        for name, kind, signature, path in load_corrections(ADDITIONS)
    ]
    # Two pages of deprecated members can list the same constant.
    constants = {}
    for row in member_rows:
        if row[1] == "constant":
            constants.setdefault(row[0].lower(), row)
    member_rows = [row for row in member_rows if row[1] != "constant" or constants[row[0].lower()] is row]

    signatures = {(name, old): new for name, old, new in load_corrections(SIGNATURES)}
    for i, (name, kind, signature, *rest, note, path) in enumerate(member_rows):
        if new := signatures.get((name, " ".join(signature.split()))):
            remark = f"The documentation gives the signature as: {signature or 'none'}"
            member_rows[i] = (name, kind, new, *rest, " ".join(filter(None, [note, remark])), path)
    member_rows = correct_names(member_rows, flags_at=3, note_at=6)
    class_rows = correct_names(class_rows, flags_at=2, note_at=5)

    tsv(
        dest / "classes.tsv",
        ("name", "kind", "flags", "deprecated_in", "replacement", "note", "members", "path", "summary"),
        class_rows,
    )
    tsv(dest / "members.tsv", ("name", "kind", "signature", "flags", "deprecated_in", "replacement", "note", "path"), member_rows)

    # A page an earlier build wrote and this one did not -- dropped upstream,
    # newly excluded, or left over from a one-time --include-all build -- is
    # stale and can go. But only from a complete mirror: a page absent from a
    # half-synced mirror produced no output either, and pruning then would
    # mass-delete good pages. The same goes for a hollow inventory -- valid
    # zlib but zero parseable pages leaves both `absent` and `pages` empty,
    # and pruning against an empty `expected` would delete every page.
    pruned = 0
    if pages and not absent:
        pruned = prune_stale(dest, previous, expected)
        write_build_state(dest, expected, inputs, bool(args.include_all))

    print(f"\nDone. {len(pages)} pages, {len(member_rows)} members.")
    if skipped:
        print(f"  {skipped} pages excluded (--include-all keeps them)")
    if absent:
        print(f"  {len(absent)} pages in objects.inv are missing from the mirror; run sync")
        for docname in absent[:5]:
            print(f"    {docname}")
    if not pages:
        print("  the inventory listed no pages; pruning skipped, re-run sync", file=sys.stderr)
    print(f"  {written} files written or updated")
    if pruned:
        print(f"  {pruned} stale files pruned")
    print(f"  {dest / 'classes.tsv'}")
    print(f"  {dest / 'members.tsv'}")

    # A replacement is a symbol or a short phrase, never markup or a sentence.
    # Brackets, braces, angle brackets, or a sentence boundary mean the notice
    # carried junk the parser did not strip; say so instead of indexing it.
    suspect = re.compile(r"[\[\]{}<>]|\.\s")
    junk = [(row[0], row[4]) for row in class_rows if suspect.search(row[4])]
    junk += [(row[0], row[5]) for row in member_rows if suspect.search(row[5])]
    if junk:
        print(
            f"\n{len(junk)} replacement(s) look like unparsed markup; extend "
            f"the sanitizing in convert.py deprecation() or add an override:"
        )
        for name, value in junk[:10]:
            print(f"  {name}\t{value}")

    unresolved = renderer.resolver.unresolved
    if unresolved:
        total = sum(unresolved.values())
        print(
            f"\n{total} cross-references had no target page and were rendered as "
            f"plain text ({dict(unresolved)})."
        )

    if overrides:
        print(
            f"\n{len(used)}/{len(overrides)} deprecation overrides annotated an "
            f"existing symbol; {added} added a symbol the docs no longer describe."
        )

    if stats:
        print("\nUnhandled markup (passed through as text):")
        for key, count in stats.most_common(10):
            print(f"  {count:6}  {key}")
    return 0


# ==========================================================================
# CLI
# ==========================================================================


def build_parser() -> argparse.ArgumentParser:
    parser = DocsParser(
        prog="docs.py",
        description="Mirror the Xojo documentation site and convert it for agent use.",
        add_help=False,
    )
    parser.add_argument(
        "-h", "--help", action="help", help="show help for a command"
    )
    sub = parser.add_subparsers(
        dest="command", metavar="<command>", parser_class=DocsParser
    )

    sync = sub.add_parser(
        "sync",
        add_help=False,
        help="download the documentation and samples into assets/",
        description=(
            "Download the latest documentation from Xojo.\n"
            "\n"
            "The documentation lands in assets/ as one archive download, and "
            "a repeat run downloads nothing until the documentation changes "
            "upstream. With --live-site, sync then also checks every page of "
            "the live site, which finds changes newer than the archive; that "
            "pass takes several minutes.\n"
            "\n"
            "Xojo's sample projects are downloaded from GitHub too, unless "
            "you give a PATH. If that fails, sync only prints a warning."
        ),
    )
    sync.add_argument(
        "dest",
        nargs="?",
        default=DEFAULT_ASSETS,
        metavar="PATH",
        help="where to download (default: assets/documentation.xojo.com/)",
    )
    sync.add_argument(
        "--live-site", action="store_true",
        help=(
            "after the archive, also fetch every page from the live site "
            "with conditional requests (slow; several minutes)"
        ),
    )
    sync.add_argument(
        "--force-archive", action="store_true",
        help="download the documentation and samples even when they are unchanged",
    )
    sync.add_argument(
        "--archive-release", type=release_arg, metavar="YEARrN",
        help="import a specific release, e.g. 2026r1, instead of the newest",
    )
    sync.add_argument(
        "--timeout", type=pos_float, default=30.0, metavar="SECONDS",
        help="per-request timeout (default: 30)",
    )
    sync.add_argument(
        "--delay", type=nonneg_float, default=0.25, metavar="SECONDS",
        help="with --live-site: minimum seconds between page requests (default: 0.25)",
    )
    sync.add_argument(
        "--retries", type=nonneg_int, default=3, metavar="N",
        help=(
            "with --live-site: retries per page on network errors, 429 and "
            "5xx (default: 3)"
        ),
    )
    sync.add_argument(
        "--abort-after", type=nonneg_int, default=DEFAULT_ABORT_AFTER, metavar="N",
        help=(
            "with --live-site: give up once N pages in a row fail every "
            f"retry, e.g. when the server starts refusing requests (default: "
            f"{DEFAULT_ABORT_AFTER}; 0 to never abort)"
        ),
    )
    sync.add_argument("-h", "--help", action="help", help="show this help")
    sync.command_name = "sync"
    sync.set_defaults(func=run_sync)

    build = sub.add_parser(
        "build",
        add_help=False,
        help="convert the mirror into Markdown and index files in references/",
        description=(
            "Build agent-friendly copies of the Xojo documentation.\n"
            "\n"
            "Each synced page becomes two Markdown files: a small one with "
            "the prose and summary tables, and a large one with the "
            "per-member detail. The build also writes the classes.tsv and "
            "members.tsv indexes."
        ),
    )
    build.add_argument(
        "dest",
        nargs="?",
        default=DEFAULT_REFERENCES,
        metavar="PATH",
        help="where to write the output (default: references/documentation/)",
    )
    build.add_argument("--force", action="store_true", help="rebuild even when the output is already current")
    build.add_argument(
        "--include-all",
        action="store_true",
        help="also convert the pages excluded by default (%s)"
        % ", ".join(DEFAULT_EXCLUDES),
    )
    build.add_argument(
        "--source", default=DEFAULT_ASSETS, metavar="PATH",
        help="the mirror to read (default: assets/documentation.xojo.com/)",
    )
    build.add_argument("-h", "--help", action="help", help="show this help")
    build.command_name = "build"
    build.set_defaults(func=run_build)

    return parser


def main(argv: list[str]) -> int:
    parser = build_parser()
    if not argv:
        parser.print_help()
        return 0
    # An unrecognized flag after a known command is reported by the *root*
    # parser, so point its usage line at that command before parsing.
    if argv[0] in DOCS_COMMAND_BLURBS:
        parser.command_name = argv[0]
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

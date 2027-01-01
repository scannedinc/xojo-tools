#!/usr/bin/env python3
"""Download the MBS Xojo Plugins documentation and convert it for agent use.

    sync    download the newest documentation archive into assets/
    build   convert the archive into Markdown and index files in references/

Monkeybread Software publishes the documentation of every release as one zip
file, `MBS-Xojo-Plugins-docs<NNN>.zip`, in a plain directory listing. `sync`
reads that listing, picks the largest release number, and downloads the zip
only when it is newer than the one on disk. The documentation of a release
never changes after it ships, so there is nothing to revalidate: a repeat
`sync` is one small request for the listing. `build` reads the pages straight
out of the zip.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import os
import posixpath
import re
import sys
import time
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path

from helptext import HelpConfig, HelpfulParser, SECONDS_MAX
from httpclient import RequestError, Session
from progress import COLOR_ENV, Progress, megabytes
from mbsconvert import (
    ClassPage,
    ConstRow,
    FAMILIES,
    FAMILY_DIR,
    Item,
    KIND_HEADINGS,
    KIND_ORDER,
    Node,
    Renderer,
    Resolver,
    decode,
    escape_cell,
    first_sentence,
    frontmatter,
    member_anchor,
    normalize_kind,
    owner_of,
    platform_names,
    parse_blocks,
    parse_class_page,
    parse_const_page,
    parse_example_page,
    parse_html,
    parse_part_page,
    parse_plugin_page,
    parse_topic_page,
    relative,
    split_link,
    squash,
    text_of,
)

LISTING_URL = "https://www.monkeybreadsoftware.de/xojo/download/plugin/"
SITE_URL = "https://www.monkeybreadsoftware.net/"
ZIP_NAME = re.compile(r"^MBS-Xojo-Plugins-docs(\d+)\.zip$")
ZIP_LINK = re.compile(r'href="(MBS-Xojo-Plugins-docs(\d+)\.zip)"')
# The element, not the word: a member named undoMenuItemTitle must not match.
ITEM_TITLE = re.compile(rb'class="?ItemTitle')
ITEM_ANCHOR = re.compile(rb'class="?ItemTitle"?>(?:(?!</p>).)*?<a name="?([^"> ]+)', re.I | re.S)
SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
DEFAULT_ASSETS = SKILL_DIR / "assets" / "monkeybreadsoftware.de"
DEFAULT_REFERENCES = SKILL_DIR / "references" / "documentation"
SYNC_STATE_NAME = "sync-state.json"
BUILD_STATE_NAME = "build-state.json"
DOWNLOAD_RETRIES = 3
# Where the pages have sat in every archive so far. Nothing relies on the
# name: build uses whichever folder of the zip holds the most pages.
HTML_FOLDER = "HTML files/files/"
RELEASE_NOTES = "Release Notes.html"
# A real release holds over twelve thousand pages; fewer means a truncated zip.
MIN_PAGES = 1000
# Names that look like member pages: <topic>-<class>-<kind>[-<part>].
MEMBER_PAGE = re.compile(r"^[^-]+-[^-]+-(?:property|method|event|delegate|const|constgroup|shared\w*)(?:-\w+)?$")
INDEXES = ("classes.tsv", "members.tsv", "topics.tsv", "plugins.tsv", "faq.tsv")
EXAMPLES_INDEX = "examples.tsv"

DOCS_PROG = "python3 scripts/mbsdocs.py"
DOCS_COLOR_ENV = COLOR_ENV

DOCS_COMMAND_BLURBS = {
    "sync": "Download the newest documentation archive into assets/",
    "build": "Convert the archive into Markdown and indexes in references/",
}

DOCS_HELP = HelpConfig(
    prog=DOCS_PROG,
    command_blurbs=DOCS_COMMAND_BLURBS,
    root_examples=("sync", "build"),
    command_examples={
        "sync": ("sync", "sync --force", "sync --release 263"),
        "build": ("build", "build --force", "build --no-examples"),
    },
    learn_more=(
        "The two commands are ordered: sync downloads, then build converts.",
        "Both default to the skill's own assets/ and references/ folders,",
        "wherever you run the script from.",
    ),
    color_env=DOCS_COLOR_ENV,
)


class DocsParser(HelpfulParser):
    help_config = DOCS_HELP


def pos_float(value: str) -> float:
    try:
        number = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a number")
    if not 0 < number <= SECONDS_MAX:  # False for nan, on purpose
        raise argparse.ArgumentTypeError("must be greater than zero, at most %d" % SECONDS_MAX)
    return number


def pos_int(value: str) -> int:
    if not value.strip().isdigit() or int(value) < 1:
        raise argparse.ArgumentTypeError("must be a whole number of 1 or more")
    return int(value)


def release_arg(value: str) -> int:
    """The number in the archive name: 263 for version 26.3."""
    if not re.fullmatch(r"\d{2,4}", value.strip()):
        raise argparse.ArgumentTypeError(f"expected a release number like 263, got {value!r}")
    return int(value.strip())


def version_label(number: int) -> str:
    """263 -> '26.3': the archive number is the version without its dot."""
    return f"{number // 10}.{number % 10}"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ==========================================================================
# sync
# ==========================================================================


def newest_in_listing(html: str) -> tuple[int, str] | None:
    """The largest release number linked from the download listing."""
    best = None
    for match in ZIP_LINK.finditer(html):
        number = int(match.group(2))
        if best is None or number > best[0]:
            best = (number, match.group(1))
    return best


def local_archives(root: Path) -> list[tuple[int, Path]]:
    found = []
    for path in root.glob("MBS-Xojo-Plugins-docs*.zip"):
        match = ZIP_NAME.match(path.name)
        if match:
            found.append((int(match.group(1)), path))
    return sorted(found)


def newest_local(root: Path) -> tuple[int, Path] | None:
    archives = local_archives(root)
    return archives[-1] if archives else None


def unsafe_name(name: str) -> bool:
    """A zip entry whose name could escape the output folder when written."""
    return name.startswith("/") or "\\" in name or ".." in name.split("/")


def page_folder(names: list[str]) -> tuple[str, int]:
    """The zip directory holding the most .html entries, and how many: ('', 0) when none."""
    counts: dict[str, int] = {}
    for name in names:
        folder, _, base = name.rpartition("/")
        if base.lower().endswith(".html"):
            counts[folder] = counts.get(folder, 0) + 1
    if not counts:
        return "", 0
    folder = max(counts, key=lambda f: (counts[f], f))
    return folder, counts[folder]


def notes_entry(names: list[str]) -> str:
    """The shallowest entry named like the release notes, or ''."""
    found = [name for name in names if name.rpartition("/")[2] == RELEASE_NOTES]
    return min(found, key=lambda n: (n.count("/"), n)) if found else ""


def archive_problem(path: Path) -> str:
    """Why the zip is not a usable documentation archive, or '' when it is."""
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            if any(unsafe_name(name) for name in names):
                return "an entry name would escape the output folder"
            folder, pages = page_folder(names)
            if pages < MIN_PAGES:
                return f"only {pages} pages in its largest folder; a release has thousands"
            return "" if zf.testzip() is None else "a damaged entry"
    except (zlib.error, EOFError):
        return "a damaged entry"
    except (zipfile.BadZipFile, OSError) as exc:
        return f"not a zip file ({exc})"


def archive_is_usable(path: Path) -> bool:
    """A complete zip that holds the HTML documentation folder."""
    return not archive_problem(path)


def write_sync_state(root: Path, number: int, filename: str, rejected: str = "") -> None:
    """Record the check; `rejected` names a newer archive that was unusable."""
    state = {
        "checked": utc_now(),
        "release": number,
        "version": version_label(number),
        "file": filename,
    }
    if rejected:
        state["rejected"] = rejected
    (root / SYNC_STATE_NAME).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def fetch_listing(session: Session, timeout: float) -> str:
    last: Exception | None = None
    for attempt in range(1, DOWNLOAD_RETRIES + 2):
        try:
            with session.get(LISTING_URL, timeout=timeout) as response:
                if response.status_code == 200:
                    return b"".join(response.iter_content()).decode("utf-8", "replace")
                last = RequestError(f"HTTP {response.status_code}")
        except RequestError as exc:
            last = exc
        if attempt <= DOWNLOAD_RETRIES:
            time.sleep(2.0 ** (attempt - 1))
    raise RequestError(str(last) if last else "no response")


def download_archive(session: Session, url: str, target: Path, timeout: float) -> None:
    """Download to `target`, and leave no file behind on failure."""
    last: Exception | None = None
    complete = False
    try:
        for attempt in range(1, DOWNLOAD_RETRIES + 2):
            try:
                with session.get(url, timeout=timeout) as response:
                    if 400 <= response.status_code < 500:
                        # The answer is final: the archive is not published.
                        raise RequestError(f"HTTP {response.status_code}, {url} does not exist")
                    if response.status_code != 200:
                        raise RequestError(f"HTTP {response.status_code}")
                    total = int(response.headers.get("Content-Length") or 0)
                    received = 0
                    with Progress("Downloading", total) as bar, target.open("wb") as handle:
                        for chunk in response.iter_content(chunk_size=65536):
                            handle.write(chunk)
                            received += len(chunk)
                            bar.update(received, megabytes(received, total))
                    if total and received != total:
                        raise RequestError(f"short read: {received} of {total} bytes")
                complete = True
                return
            except RequestError as exc:
                last = exc
                if "does not exist" in str(exc):
                    break
                if attempt <= DOWNLOAD_RETRIES:
                    print(f"  download failed ({exc}); retrying", file=sys.stderr)
                    time.sleep(2.0 ** (attempt - 1))
        raise RequestError(str(last) if last else "download failed")
    finally:
        if not complete:
            target.unlink(missing_ok=True)


def run_sync(args: argparse.Namespace) -> int:
    root = Path(args.dest).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    session = Session()
    current = newest_local(root)

    print(f"Syncing {LISTING_URL} -> {root}\n")
    if args.release is not None:
        number, filename = args.release, f"MBS-Xojo-Plugins-docs{args.release}.zip"
    else:
        try:
            newest = newest_in_listing(fetch_listing(session, args.timeout))
        except RequestError as exc:
            print(f"Could not read the download listing ({exc}).", file=sys.stderr)
            if current:
                print(
                    f"The local archive {current[1].name} was left as it is; "
                    "re-run sync later.",
                    file=sys.stderr,
                )
            return 1
        if newest is None:
            print("The download listing names no documentation archive.", file=sys.stderr)
            return 1
        number, filename = newest
    print(f"Newest release: {version_label(number)} ({filename})")

    target = root / filename
    # Named by process, so two syncs never write to one file.
    part = root / f"{filename}.{os.getpid()}.part"
    for left in root.glob("MBS-Xojo-Plugins-docs*.part"):
        if left.stat().st_mtime < time.time() - 86400:  # from a killed sync
            left.unlink(missing_ok=True)
    if current and current[0] > number and not args.force and args.release is None:
        if archive_is_usable(current[1]):
            print(f"  a newer local archive exists ({current[1].name}); keeping it\n")
            write_sync_state(root, current[0], current[1].name)
            print("Archive is current. Run `build` to refresh references/.")
            return 0
        print(f"  {current[1].name} is not a usable documentation archive; replacing it")
    if not args.force and target.exists() and archive_is_usable(target):
        print(f"  {filename} is already downloaded")
    else:
        try:
            download_archive(session, LISTING_URL + filename, part, args.timeout)
            size = part.stat().st_size // (1024 * 1024)
            problem = archive_problem(part)
            if not problem:
                os.replace(part, target)
        except RequestError as exc:
            print(f"Download failed ({exc}).", file=sys.stderr)
            return 1
        except OSError as exc:
            print(f"Could not write {target} ({exc}).", file=sys.stderr)
            return 1
        finally:
            part.unlink(missing_ok=True)
        print(f"  downloaded {size} MB")
        if problem:
            print(f"{filename} is not a usable documentation archive ({problem}); deleted.", file=sys.stderr)
            if current and archive_is_usable(current[1]):
                # The old archive still serves; the weekly check retries in a week.
                write_sync_state(root, current[0], current[1].name, rejected=filename)
                print(f"Keeping {current[1].name}; the next weekly check will try again.", file=sys.stderr)
            return 1
    for _, other in local_archives(root):
        if other != target:
            other.unlink()
            print(f"  removed {other.name}")
    write_sync_state(root, number, filename)
    print("\nArchive is current. Run `build` to refresh references/.")
    return 0


# ==========================================================================
# build
# ==========================================================================

SKIP_PREFIXES = (
    "plugincontent-",   # every item of a plugin: derived from the pages we convert
    "redirect-",        # forwards to documentation.xojo.com
    "newinversion",     # per-release lists; every item carries its own version
    "screenshot",
    "license",
    "classes-",         # alphabetical and filtered class lists
    "examples-",        # per-plugin example lists; examples.tsv covers them
)


def classify(base: str) -> str:
    """Which kind of page a basename is; '' for pages the build skips."""
    if "-" not in base:
        return ""  # index and service pages
    if base.startswith(SKIP_PREFIXES):
        return ""
    family = base.split("-", 1)[0]
    if family in FAMILIES:
        if base.endswith("-const"):
            return "const"
        if base.endswith("-sharedmethods"):
            return ""
        return "class"
    if family == "topic":
        return "topic"
    if family == "global":
        return "global"
    if family == "faq":
        return "faq"
    if family == "example":
        return "example"
    if family == "plugins":
        return "plugin"
    if family == "pluginpart":
        return "part"
    return "member"


def write_if_changed(path: Path, text: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")
    # Bytes, because a file an interrupted build cut short may not decode.
    if path.exists() and path.read_bytes() == data:
        return False
    path.write_bytes(data)
    return True


def join(lines: list[str]) -> str:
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


def tsv(path: Path, header: tuple[str, ...], rows: list[tuple[str, ...]]) -> None:
    def clean(value: str) -> str:
        return " ".join(str(value).split())

    text = "\t".join(header) + "\n"
    text += "".join("\t".join(clean(c) for c in row) + "\n" for row in rows)
    write_if_changed(path, text)


def build_inputs(zip_path: Path) -> str:
    """A digest of the archive's identity and the converter's own sources."""
    stat = zip_path.stat()
    digest = hashlib.sha256(f"{zip_path.name}\0{stat.st_size}\0{stat.st_mtime_ns}\n".encode("utf-8"))
    for path in sorted(SCRIPT_DIR.glob("*.py")):
        if not path.name.startswith("test_"):
            digest.update(path.name.encode("utf-8"))
            digest.update(path.read_bytes())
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
    state["files"] = [
        n for n in state["files"]
        if isinstance(n, str) and n.endswith(".md") and not unsafe_name(n)
    ]
    return state


def write_build_state(dest: Path, files: set[str], release: int, examples: bool, inputs: str = "") -> None:
    """Record the pages `build` owns, and what they were built from.

    Empty `inputs` marks an unfinished build, which never counts as current.
    """
    state = {
        "release": release,
        "version": version_label(release),
        "examples": examples,
        "inputs": inputs,
        "built": utc_now(),
        "files": sorted(files),
    }
    dest.mkdir(parents=True, exist_ok=True)
    (dest / BUILD_STATE_NAME).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def prune_stale(dest: Path, previous: set[str], expected: set[str]) -> int:
    """Delete pages an earlier build wrote and the current one did not.

    Both sets hold paths relative to `dest`, compared casefolded: on a
    case-insensitive filesystem an exact comparison would delete a page
    whose name changed only in case.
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


def summary_of(body: list) -> str:
    """The first sentence of the description: the text before any block."""
    run = []
    for node in body:
        if isinstance(node, Node) and node.tag in ("fieldset", "p", "ul", "ol", "table", "div", "h3", "h4", "pre"):
            if run:
                break
            if node.tag == "p":
                run.append(node)
                break
            continue
        run.append(node)
    return first_sentence(text_of(run))


class Archive:
    """The documentation zip, addressed by lowercased page basename."""

    def __init__(self, path: Path):
        self.path = path
        self.zip = zipfile.ZipFile(path)
        self.pages: dict[str, zipfile.ZipInfo] = {}
        self.notes: zipfile.ZipInfo | None = None
        names = self.zip.namelist()
        self.folder, _ = page_folder(names)
        notes = notes_entry(names)
        for info in self.zip.infolist():
            name = info.filename
            if name.endswith("/"):
                continue
            if unsafe_name(name):
                raise ValueError(f"unsafe path in archive: {name}")
            folder, _, base = name.rpartition("/")
            if folder == self.folder and base.lower().endswith(".html"):
                self.pages[base[:-5].lower()] = info
            elif name == notes:
                self.notes = info

    def read(self, base: str) -> bytes:
        return self.zip.read(self.pages[base])

    def text(self, base: str) -> str:
        return decode(self.read(base))

    def close(self) -> None:
        self.zip.close()


class Build:
    def __init__(self, archive: Archive, dest: Path, release: int, examples: bool, jobs: int = 1):
        self.archive = archive
        self.dest = dest
        self.release = release
        self.with_examples = examples
        self.jobs = jobs
        # In a worker process: write() also records each file, so the parent
        # can account for it (see _take and _merge).
        self.capturing = False
        self.files: list[tuple[str, bool]] = []
        self.classes: dict[str, ClassPage] = {}
        self.const_pages: dict[str, list[ConstRow]] = {}
        self.topics: dict[str, object] = {}
        self.plugins: dict[str, object] = {}
        self.parts: dict[str, object] = {}
        self.member_pages: dict[str, list[str]] = {}    # owner -> pages
        self.unowned: list[str] = []
        self.globals: list[str] = []
        self.faqs: list[str] = []
        self.examples: list[str] = []
        self.console_unsafe: set[str] = set()
        self.pages: dict[str, str] = {}                 # base -> output path
        self.owners: dict[str, str] = {}
        self.class_rows: list[tuple[str, ...]] = []
        self.member_rows: list[tuple[str, ...]] = []
        self.topic_rows: list[tuple[str, ...]] = []
        self.plugin_rows: list[tuple[str, ...]] = []
        self.faq_rows: list[tuple[str, ...]] = []
        self.example_rows: list[tuple[str, ...]] = []
        self.blocks: dict[str, list[Item]] = {}          # global and FAQ pages
        self.expected: set[str] = set()     # pages written, relative to dest
        self.written = 0
        self.missing_blocks = 0
        self.empty_pages = 0
        self.orphan_members = 0     # member-named pages whose owner was not found
        self.blank_plugins = 0      # pages with a Plugin column that read as empty
        self.deprecated = 0
        # Everything a topic lists: (topic name) -> lists of rows.
        self.topic_classes: dict[str, list[tuple[str, str, str, str]]] = {}
        self.topic_globals: dict[str, list[tuple[str, str, str]]] = {}
        self.topic_extensions: dict[str, list[tuple[str, str, str]]] = {}
        self.renderer: Renderer | None = None

    # -- pass 1: classify and parse the small page families ----------------

    def scan(self) -> None:
        bases = sorted(self.archive.pages)
        anchors: dict[str, list[str]] = {}
        with Progress("Reading", len(bases)) as bar:
            for index, base in enumerate(bases, 1):
                kind = classify(base)
                # control-calayermbs.html documents Control.CALayerMBS: a page
                # named like a class page but holding member blocks.
                if kind == "class" and ITEM_TITLE.search(self.archive.read(base)):
                    kind = "member"
                if kind == "class":
                    page = parse_class_page(base, parse_html(self.archive.text(base)))
                    self.classes[base] = page
                    self.pages[base] = f"{FAMILY_DIR[page.family]}/{base.split('-', 1)[1]}.md"
                elif kind == "const":
                    self.const_pages[base] = parse_const_page(base, parse_html(self.archive.text(base)))
                elif kind == "topic":
                    self.topics[base] = parse_topic_page(base, parse_html(self.archive.text(base)))
                    self.pages[base] = f"topics/{base.split('-', 1)[1]}.md"
                elif kind == "plugin":
                    self.plugins[base] = parse_plugin_page(base, parse_html(self.archive.text(base)))
                    self.pages[base] = f"plugins/{base.split('-', 1)[1]}.md"
                elif kind == "part":
                    self.parts[base] = parse_part_page(base, parse_html(self.archive.text(base)))
                elif kind == "global":
                    self.globals.append(base)
                    self.pages[base] = f"globals/{base.split('-', 1)[1]}.md"
                elif kind == "faq":
                    self.faqs.append(base)
                    self.pages[base] = f"faq/{base.split('-', 1)[1]}.md"
                elif kind == "example":
                    if self.with_examples:
                        self.examples.append(base)
                        self.pages[base] = f"examples/{base.split('-', 1)[1]}.md"
                elif kind == "member":
                    data = self.archive.read(base)
                    anchors[base] = [a.decode("ascii", "replace") for a in ITEM_ANCHOR.findall(data)]
                    owner = owner_of(data)
                    if owner:
                        self.owners[base] = owner
                        self.member_pages.setdefault(owner, []).append(base)
                    else:
                        if MEMBER_PAGE.match(base):
                            self.orphan_members += 1
                        self.unowned.append(base)
                        self.pages[base] = f"globals/{base}.md"
                if index % 50 == 0 or index == len(bases):
                    bar.update(index, f"{index}/{len(bases)}")
        # A global or FAQ page without an item block gets no file. Decide that
        # now, before any link is resolved through self.pages.
        for base in sorted(self.globals) + sorted(self.unowned) + sorted(self.faqs):
            items = parse_blocks(base, parse_html(self.archive.text(base)))
            if items:
                self.blocks[base] = items
                anchors[base] = [item.anchor for item in items if item.anchor]
            else:
                self.pages.pop(base, None)
                self.empty_pages += 1
        self.globals = [b for b in self.globals if b in self.blocks]
        self.unowned = [b for b in self.unowned if b in self.blocks]
        self.faqs = [b for b in self.faqs if b in self.blocks]
        if "classes-unsafe" in self.archive.pages:
            root = parse_html(self.archive.text("classes-unsafe"))
            for a in root.find_all("a"):
                base = split_link(a.attrs.get("href", ""))[0]
                if base in self.classes:
                    self.console_unsafe.add(base)
        part_owner = {}
        for base in self.parts:
            for plugin_base, plugin in self.plugins.items():
                if any(source == base for _, source in plugin.parts):
                    part_owner[base] = plugin_base
                    break
        resolver = Resolver(self.pages, self.owners, part_owner)
        resolver.site_url = SITE_URL
        resolver.anchors = anchors
        # A delegate linked as delegate-<class>-<name>.html has its block on
        # a <topic>-<class>-<name>.html page; alias the link to that block.
        for base, page in self.classes.items():
            members_out = self.pages[base][: -len(".md")] + ".members.md"
            for ref in page.members:
                if ref.kind == "delegate":
                    alias = f"delegate-{base.split('-', 1)[1]}-{ref.name.lower()}"
                    resolver.aliases.setdefault(alias, (members_out, member_anchor(ref.page, ref.anchor)))
        self.renderer = Renderer(resolver)

    # -- pass 2: classes with their members ---------------------------------

    def convert_classes(self) -> None:
        self.run_jobs("Classes", [("class", base) for base in sorted(self.classes)])

    # -- parallel conversion --------------------------------------------------
    #
    # A class or an example depends only on the state scan() built, so worker
    # processes convert them side by side. The workers are forked copies of
    # this object; each writes its files itself and sends back what it
    # accumulated, which the parent merges in order.

    ACCUMULATORS = ("member_rows", "class_rows", "example_rows", "missing_blocks", "deprecated", "blank_plugins")

    def run_jobs(self, label: str, jobs: list[tuple[str, str]]) -> None:
        with Progress(label, len(jobs)) as bar:
            if self.jobs > 1 and len(jobs) > 1 and "fork" in multiprocessing.get_all_start_methods():
                global _WORKER
                _WORKER = self
                workers = min(self.jobs, len(jobs))
                with multiprocessing.get_context("fork").Pool(workers, initializer=_worker_init) as pool:
                    results = pool.imap(_convert_job, jobs, chunksize=4)
                    for index, taken in enumerate(results, 1):
                        self._merge(taken)
                        bar.update(index, f"{index}/{len(jobs)}")
                _WORKER = None
            else:
                for index, job in enumerate(jobs, 1):
                    self._convert(job)
                    bar.update(index, f"{index}/{len(jobs)}")

    def _convert(self, job: tuple[str, str]) -> None:
        kind, base = job
        if kind == "class":
            self.convert_class(self.classes[base])
        else:
            self.convert_example(base)

    def _take(self) -> dict:
        """Hand over everything accumulated since the last call, and start afresh."""
        renderer = self.renderer
        taken = {name: getattr(self, name) for name in self.ACCUMULATORS}
        for name in self.ACCUMULATORS:
            setattr(self, name, type(taken[name])())
        for name in ("topic_classes", "topic_extensions", "files"):
            taken[name] = getattr(self, name)
            setattr(self, name, type(taken[name])())
        taken["stats"], renderer.stats = renderer.stats, {}
        taken["unresolved"], renderer.resolver.unresolved = renderer.resolver.unresolved, {}
        taken["samples"], renderer.resolver.samples = renderer.resolver.samples, {}
        return taken

    def _merge(self, taken: dict) -> None:
        renderer = self.renderer
        for name in self.ACCUMULATORS:
            setattr(self, name, getattr(self, name) + taken[name])
        for name in ("topic_classes", "topic_extensions"):
            mine = getattr(self, name)
            for key, rows in taken[name].items():
                mine.setdefault(key, []).extend(rows)
        for key, count in taken["stats"].items():
            renderer.stats[key] = renderer.stats.get(key, 0) + count
        for key, count in taken["unresolved"].items():
            renderer.resolver.unresolved[key] = renderer.resolver.unresolved.get(key, 0) + count
        for key, sample in taken["samples"].items():
            renderer.resolver.samples.setdefault(key, sample)
        for out, changed in taken["files"]:
            self.expected.add(out)
            self.written += changed

    def convert_class(self, page: ClassPage) -> None:
        out = self.pages[page.source]
        from_dir = posixpath.dirname(out)
        members_out = out[: -len(".md")] + ".members.md"
        renderer = self.renderer

        # Every member block on the pages this class owns, keyed by (page, anchor).
        items: dict[tuple[str, str], Item] = {}
        for member_page in sorted(set(self.member_pages.get(page.source, []))):
            for item in parse_blocks(member_page, parse_html(self.archive.text(member_page))):
                if item.anchor:
                    items[(member_page, item.anchor)] = item
                else:
                    items[(member_page, f"x{len(items)}")] = item
        # name -> (row, the page it was read from); ConstRow.page is the member
        # page a listing links, which the dedup below needs.
        consts: dict[str, tuple[ConstRow, str]] = {}
        for const_page in page.const_pages:
            for row in self.const_pages.get(const_page, []):
                consts.setdefault(row.name.lower(), (row, const_page))
        for row in page.inline_consts:
            if (row.page, row.anchor) in items or row.name.lower() in consts:
                continue
            consts.setdefault(row.name.lower(), (row, page.source))

        # Merge what the class listing says with what the member page says.
        summaries: dict[tuple[str, str], str] = {}
        for ref in page.members:
            summaries[(ref.page, ref.anchor)] = ref.summary
            key = (ref.page, ref.anchor)
            if key not in items:
                self.missing_blocks += 1
                item = Item(page=ref.page, anchor=ref.anchor, title=ref.name + " " + squash(text_of(ref.rest_nodes)))
                item.title_nodes = [ref.name, *ref.rest_nodes]
                item.header.type = ref.kind
                item.flags = list(ref.flags)
                items[key] = item

        def sort_key(entry):
            item = entry[1]
            kind, _ = normalize_kind(item.kind)
            order = KIND_ORDER.index(kind) if kind in KIND_ORDER else len(KIND_ORDER)
            return (order, item.name.lower(), item.page, item.anchor)

        # A constant can appear as a block on a -const page, on a -constgroup
        # page, and as a row of the constant table; the first block wins and
        # the others' anchors point at it.
        ordered = []
        seen_consts: dict[str, list[str]] = {}
        for key, item in sorted(items.items(), key=sort_key):
            if normalize_kind(item.kind)[0] == "constant":
                name = item.name.lower()
                if name in seen_consts:
                    seen_consts[name].append(member_anchor(*key))
                    continue
                seen_consts[name] = []
            ordered.append((key, item))
        for name in list(consts):
            if name in seen_consts:
                del consts[name]
        rows_by_kind: dict[str, list[str]] = {}
        member_lines: list[str] = []
        title = f"{page.name} {page.family}"
        member_lines += [f"# {page.name} members", "", f"[← back to {page.name}]({relative(out, from_dir)})", ""]
        current_kind = None
        current_group = None
        names = {item.name.lower() for _, item in ordered}
        for (member_page, anchor), item in ordered:
            item.header.inherit(page.item.header)
            kind, extra = normalize_kind(item.kind)
            flags = list(dict.fromkeys(item.flags + extra))
            body_text = squash(text_of(item.body))
            if kind == "property" and "(read only property)" in body_text.lower() and "read-only" not in flags:
                flags.append("read-only")
            if page.extension and "extension" not in flags:
                flags.append("extension")
            if "deprecated" in flags:
                self.deprecated += 1
            if kind != current_kind:
                member_lines += ["", f"## {KIND_HEADINGS.get(kind, kind.capitalize() + 's')}", ""]
                if kind == "constant":
                    member_lines += ['<a id="constants"></a>', ""]
                current_kind = kind
                current_group = None
            if item.group and item.group != current_group:
                member_lines += [f"**{item.group}**", ""]
                current_group = item.group
            anchor_id = member_anchor(member_page, anchor)
            qualified = f"{page.name}.{item.name}"
            signature = strip_name(squash(renderer.inline(item.title_nodes, from_dir, plain=True)), item.name)
            if kind == "constant":
                signature = re.sub(r"^=\s*", "= ", signature)
            if item.replacement == "the non ANSI function":
                current = re.sub("ansi", "", item.name, flags=re.I)
                if current.lower() in names:
                    item.replacement = current
            linked = strip_name(squash(renderer.inline(item.title_nodes, from_dir)), item.name)
            aliases = seen_consts.get(item.name.lower(), []) if kind == "constant" else []
            member_lines += [
                f'<a id="{anchor_id}"></a>',
                *(f'<a id="{alias}"></a>' for alias in aliases),
                "",
                f"### {qualified}",
                "",
                f"**{item.name}** {linked}".strip(),
                "",
                renderer.meta_line(item.header, item.kind, flags, from_dir),
                "",
            ]
            member_lines += renderer.deprecation_lines(flags, item.replacement_nodes, from_dir)
            member_lines += renderer.blocks(item.body, from_dir, level=3)
            summary = summary_of(item.body) or summaries.get((member_page, anchor), "")
            path = f"{members_out}#{anchor_id}"
            source = f"{member_page}.html#{anchor}" if anchor else f"{member_page}.html"
            self.member_rows.append(
                (
                    qualified, kind, signature, item.header.topic, item.header.plugin, item.header.since,
                    item.header.platforms, item.header.targets, ",".join(flags), item.replacement,
                    path, source, summary,
                )
            )
            rows_by_kind.setdefault(kind, []).append(
                f"| [{item.name}]({relative(members_out, from_dir)}#{anchor_id}) | {escape_cell(signature)} | {escape_cell(summary)} |"
            )
            if page.extension and item.header.topic:
                self.topic_extensions.setdefault(item.header.topic, []).append((qualified, path, summary))
        if consts:
            if current_kind != "constant":
                member_lines += ["", "## Constants", "", '<a id="constants"></a>', ""]
            for name in sorted(consts, key=lambda n: consts[n][0].name.lower()):
                row, const_source = consts[name]
                anchor_id = f"const-{name}"
                description = " ".join(renderer.paragraph_lines(row.description_nodes, from_dir))
                heading = f" · {row.group}" if row.group else ""
                member_lines += [f'<a id="{anchor_id}"></a>', "", f"**{row.name}** = {row.value}{heading}", ""]
                if description:
                    member_lines += [description, ""]
                summary = first_sentence(text_of(row.description_nodes)) or row.group
                qualified = f"{page.name}.{row.name}"
                self.member_rows.append(
                    (
                        qualified, "constant", f"= {row.value}", page.item.header.topic, page.item.header.plugin, "",
                        page.item.header.platforms, page.item.header.targets, "", "",
                        f"{members_out}#{anchor_id}", f"{const_source}.html", summary,
                    )
                )
                rows_by_kind.setdefault("constant", []).append(
                    f"| [{row.name}]({relative(members_out, from_dir)}#{anchor_id}) | {escape_cell(row.value)} | {escape_cell(summary)} |"
                )

        count = sum(len(v) for v in rows_by_kind.values())

        # The class page itself.
        flags = list(page.flags)
        if page.extension:
            flags.append("extension")
        if page.source in self.console_unsafe:
            flags.append("console-unsafe")
        if "deprecated" in flags:
            self.deprecated += 1
        header = page.item.header
        if "Plugin" in header.labels and not header.plugin:
            self.blank_plugins += 1
        lines = frontmatter([
            ("name", page.name), ("kind", page.family), ("topic", header.topic), ("plugin", header.plugin),
            ("since", header.since), ("platforms", platform_names(header.platforms)), ("targets", header.targets),
            ("flags", flags), ("replacement", page.item.replacement), ("superclass", page.superclass),
            ("members", count), ("source", f"{page.source}.html"), ("url", self.public_url(page.source)),
        ])
        lines += [f"# {title}", ""]
        lines += renderer.deprecation_lines(flags, page.item.replacement_nodes, from_dir)
        if page.superclass:
            target = renderer.resolver.target(page.superclass_href, from_dir) if page.superclass_href else None
            lines += [f"Super class: [{page.superclass}]({target})" if target else f"Super class: {page.superclass}", ""]
        if page.extension:
            lines += [f"MBS extends the Xojo class {page.name} with the members below. The Xojo class itself is documented by the xojo skill.", ""]
        lines += renderer.blocks(page.item.body, from_dir, level=2)
        for kind in KIND_ORDER:
            rows = rows_by_kind.get(kind)
            if not rows:
                continue
            columns = "| Name | Value | Summary |" if kind == "constant" else "| Name | Signature | Summary |"
            lines += ["", f"## {KIND_HEADINGS[kind]} ({len(rows)})", "", columns, "| --- | --- | --- |", *rows, ""]
        for heading, links in (("Sub classes", page.subclasses), ("Interfaces", page.interfaces)):
            if links:
                lines += ["", f"## {heading}", ""]
                for name, href, depth in links:
                    target = renderer.resolver.target(href, from_dir)
                    lines.append("  " * depth + (f"- [{name}]({target})" if target else f"- {name}"))
                lines.append("")
        for heading, ul in page.sections:
            lines += ["", f"## {heading}", ""]
            lines += renderer.list_lines(ul, from_dir)
            lines.append("")
        if count:
            lines += ["", "---", "", f"[Member details for {page.name}]({relative(members_out, from_dir)}) ({count} members)"]
        self.write(out, join(lines))
        if count:
            member_lines = frontmatter([
                ("name", f"{page.name} members"), ("kind", "members"), ("class", page.name),
                ("topic", header.topic), ("plugin", header.plugin), ("members", count),
                ("source", f"{page.source}.html"), ("url", self.public_url(page.source)),
            ]) + member_lines
            self.write(members_out, join(member_lines))

        summary = summary_of(page.item.body)
        self.class_rows.append(
            (
                page.name, page.family, header.topic, header.plugin, header.since, header.platforms, header.targets,
                ",".join(flags), page.item.replacement, page.superclass, str(count), out, f"{page.source}.html", summary,
            )
        )
        if header.topic:
            self.topic_classes.setdefault(header.topic, []).append((page.family, page.name, out, summary))

    # -- globals, FAQ, examples ---------------------------------------------

    def convert_globals(self) -> None:
        renderer = self.renderer
        bases = sorted(self.globals) + sorted(self.unowned)
        with Progress("Globals", len(bases)) as bar:
            for index, base in enumerate(bases, 1):
                out = self.pages[base]
                from_dir = posixpath.dirname(out)
                items = self.blocks[base]
                title = items[0].name
                if len(items) > 1 and any(i.name != items[0].name for i in items):
                    title = base
                first = items[0].header
                lines = frontmatter([
                    ("name", title), ("kind", "global"), ("topic", first.topic), ("plugin", first.plugin),
                    ("since", first.since), ("platforms", platform_names(first.platforms)), ("targets", first.targets),
                    ("overloads", len(items)), ("source", f"{base}.html"), ("url", self.public_url(base)),
                ])
                lines += [f"# {title}", ""]
                for item in items:
                    kind, extra = normalize_kind(item.kind)
                    flags = list(dict.fromkeys(item.flags + extra))
                    anchor_id = item.anchor or "top"
                    signature = strip_name(squash(renderer.inline(item.title_nodes, from_dir, plain=True)), item.name)
                    lines += [
                        f'<a id="{anchor_id}"></a>',
                        "",
                        f"## {squash(renderer.inline(item.title_nodes, from_dir))}",
                        "",
                        renderer.meta_line(item.header, item.kind, flags, from_dir),
                        "",
                    ]
                    lines += renderer.deprecation_lines(flags, item.replacement_nodes, from_dir)
                    lines += renderer.blocks(item.body, from_dir, level=3)
                    summary = summary_of(item.body)
                    path = f"{out}#{anchor_id}"
                    self.member_rows.append(
                        (
                            item.name, kind or "global", signature, item.header.topic, item.header.plugin, item.header.since,
                            item.header.platforms, item.header.targets, ",".join(flags), item.replacement,
                            path, f"{base}.html#{item.anchor}" if item.anchor else f"{base}.html", summary,
                        )
                    )
                    if item.header.topic:
                        self.topic_globals.setdefault(item.header.topic, []).append((item.name, path, summary))
                self.write(out, join(lines))
                bar.update(index, f"{index}/{len(bases)}")

    def convert_faqs(self) -> None:
        renderer = self.renderer
        with Progress("FAQ", len(self.faqs)) as bar:
            for index, base in enumerate(sorted(self.faqs), 1):
                out = self.pages[base]
                from_dir = posixpath.dirname(out)
                items = self.blocks[base]
                lines = []
                for item in items:
                    question = squash(renderer.inline(item.title_nodes, from_dir, plain=True))
                    if not lines:
                        lines = frontmatter([
                            ("name", question), ("kind", "faq"), ("section", item.owner_name),
                            ("source", f"{base}.html"), ("url", self.public_url(base)),
                        ])
                    lines += [f"# {question}", ""]
                    if item.owner_name and item.owner_name.upper() != "FAQ":
                        lines += [f"*{item.owner_name}*", ""]
                    body = item.body
                    lines += renderer.blocks(body, from_dir, level=2)
                    self.faq_rows.append((question, item.owner_name, out, f"{base}.html"))
                self.write(out, join(lines))
                bar.update(index, f"{index}/{len(self.faqs)}")

    def convert_examples(self) -> None:
        self.run_jobs("Examples", [("example", base) for base in sorted(self.examples)])

    def convert_example(self, base: str) -> None:
        out = self.pages[base]
        page = parse_example_page(base, parse_html(self.archive.text(base)))
        lines = frontmatter([
            ("name", page.name or base), ("kind", "example"), ("plugins", page.plugins),
            ("modified", page.modified), ("source", f"{base}.html"), ("url", self.public_url(base)),
        ])
        lines += [f"# {page.name or base}", ""]
        if page.plugins:
            lines += [f"Required plugins: {page.plugins}", ""]
        if page.modified:
            lines += [f"Last modified: {page.modified}", ""]
        if page.download:
            lines += [f"Download: <{page.download}>", ""]
        if page.code:
            lines += ["```xojo", *page.code, "```", ""]
        self.write(out, join(lines))
        self.example_rows.append((page.name or base, page.plugins, page.modified, out, f"{base}.html"))

    # -- topics and plugins --------------------------------------------------

    def convert_topics(self) -> None:
        renderer = self.renderer
        for base in sorted(self.topics):
            topic = self.topics[base]
            out = self.pages[base]
            from_dir = posixpath.dirname(out)
            lines = [f"# {topic.name}", ""]
            lines += renderer.blocks(topic.description_nodes, from_dir, level=2)
            classes = self.topic_classes.get(topic.name, [])
            globals_ = self.topic_globals.get(topic.name, [])
            extensions = self.topic_extensions.get(topic.name, [])
            for family in FAMILIES:
                rows = [c for c in classes if c[0] == family]
                if not rows:
                    continue
                heading = {"class": "Classes", "control": "Controls", "module": "Modules", "interface": "Interfaces"}[family]
                lines += ["", f"## {heading} ({len(rows)})", ""]
                for _, name, path, summary in sorted(rows, key=lambda r: r[1].lower()):
                    lines.append(f"- [{name}]({relative(path, from_dir)})" + (f": {summary}" if summary else ""))
                lines.append("")
            if extensions:
                lines += ["", f"## Extension methods ({len(extensions)})", ""]
                for name, path, summary in sorted(extensions, key=lambda r: r[0].lower()):
                    lines.append(f"- [{name}]({relative(path, from_dir)})" + (f": {summary}" if summary else ""))
                lines.append("")
            if globals_:
                lines += ["", f"## Global methods ({len(globals_)})", ""]
                for name, path, summary in sorted(globals_, key=lambda r: r[0].lower()):
                    lines.append(f"- [{name}]({relative(path, from_dir)})" + (f": {summary}" if summary else ""))
                lines.append("")
            for heading, ul in topic.sections:
                lines += ["", f"## {heading}", "", *renderer.list_lines(ul, from_dir), ""]
            lines = frontmatter([
                ("name", topic.name), ("kind", "topic"), ("classes", len(classes)),
                ("functions", len(globals_) + len(extensions)), ("source", f"{base}.html"), ("url", self.public_url(base)),
            ]) + lines
            self.write(out, join(lines))
            self.topic_rows.append(
                (topic.name, str(len(classes)), str(len(globals_) + len(extensions)), out, f"{base}.html",
                 first_sentence(text_of(topic.description_nodes)))
            )

    def convert_plugins(self) -> None:
        renderer = self.renderer
        for base in sorted(self.plugins):
            plugin = self.plugins[base]
            out = self.pages[base]
            from_dir = posixpath.dirname(out)
            lines = frontmatter([
                ("name", plugin.name), ("kind", "plugin"), ("platforms", platform_names(plugin.platforms)),
                ("parts", len(plugin.parts)), ("source", f"{base}.html"), ("url", self.public_url(base)),
            ])
            lines += [f"# {plugin.name}", ""]
            for heading, ul in plugin.sections:
                lines += ["", f"## {heading}", ""]
                lines += renderer.list_lines(ul, from_dir)
                lines.append("")
            if plugin.parts:
                lines += ["", f"## Parts ({len(plugin.parts)})", ""]
            for name, source in plugin.parts:
                part = self.parts.get(source)
                lines += [f'<a id="{source}"></a>', "", f"### {name}", ""]
                if part is not None:
                    safety = "Console safe" if part.console_safe else ("Not console safe" if part.console_safe is False else "")
                    detail = ", ".join(x for x in (safety, f"{part.entry_points} entry points" if part.entry_points else "") if x)
                    if detail:
                        lines += [f"*{detail}*", ""]
                    for label, target_base in part.entries:
                        target = renderer.resolver.target(target_base + ".html", from_dir)
                        lines.append(f"- [{label}]({target})" if target else f"- {label}")
                    lines.append("")
            self.write(out, join(lines))
            self.plugin_rows.append((plugin.name, plugin.platforms, str(len(plugin.parts)), out, f"{base}.html"))

    def convert_release_notes(self) -> None:
        info = self.archive.notes
        if info is None:
            return
        renderer = self.renderer
        root = parse_html(decode(self.archive.zip.read(info)))
        body = root.find("body") or root
        lines = frontmatter([
            ("name", "MBS Xojo Plugins release notes"), ("kind", "release-notes"),
            ("version", version_label(self.release)), ("source", RELEASE_NOTES),
        ])
        lines += ["# MBS Xojo Plugins release notes", ""]
        started = False
        for node in body.children:
            if not isinstance(node, Node):
                continue
            if node.tag == "a" and node.find("h3") is not None:
                started = True
                continue
            if not started:
                continue
            if node.tag == "h3":
                lines += ["", f"## {squash(text_of(node))}", ""]
            elif node.tag in ("ul", "ol"):
                lines += renderer.list_lines(node, "")
                lines.append("")
            elif node.tag == "p":
                lines += renderer.paragraph_lines(node.children, "")
                lines.append("")
        self.write("release-notes.md", join(lines))

    # -- output ---------------------------------------------------------------

    def planned(self) -> set[str]:
        """Every page the conversion may write, known once scan() has run."""
        files = {*self.pages.values(), "release-notes.md"}
        files |= {self.pages[base][: -len(".md")] + ".members.md" for base in self.classes}
        return files

    def public_url(self, base: str) -> str:
        return f"{SITE_URL}{base}.shtml"

    def write(self, out: str, text: str) -> None:
        changed = write_if_changed(self.dest / out, text)
        if self.capturing:
            self.files.append((out, changed))
            return
        self.expected.add(out)
        self.written += changed

    def write_indexes(self) -> None:
        self.class_rows.sort(key=lambda r: (r[0].lower(), r[1]))
        self.member_rows.sort(key=lambda r: (r[0].lower(), r[10]))
        tsv(
            self.dest / "classes.tsv",
            ("name", "kind", "topic", "plugin", "since", "platforms", "targets", "flags", "replacement",
             "superclass", "members", "path", "source", "summary"),
            self.class_rows,
        )
        tsv(
            self.dest / "members.tsv",
            ("name", "kind", "signature", "topic", "plugin", "since", "platforms", "targets", "flags",
             "replacement", "path", "source", "summary"),
            self.member_rows,
        )
        tsv(self.dest / "topics.tsv", ("name", "classes", "functions", "path", "source", "summary"), sorted(self.topic_rows))
        tsv(self.dest / "plugins.tsv", ("name", "platforms", "parts", "path", "source"), sorted(self.plugin_rows))
        tsv(self.dest / "faq.tsv", ("question", "section", "path", "source"), sorted(self.faq_rows))
        if self.with_examples:
            tsv(self.dest / EXAMPLES_INDEX, ("name", "plugins", "modified", "path", "source"), sorted(self.example_rows))
        else:
            (self.dest / EXAMPLES_INDEX).unlink(missing_ok=True)


def strip_name(rendered: str, name: str) -> str:
    """The signature after the member name, when the name is plain or a link."""
    if rendered.startswith(name):
        return rendered[len(name):].strip()
    match = re.match(r"\[" + re.escape(name) + r"\]\([^)]*\)", rendered)
    if match:
        return rendered[match.end():].strip()
    return rendered


_WORKER: Build | None = None


def _worker_init() -> None:
    """Runs in each forked worker: the build is inherited, the zip is reopened.

    The inherited zip handle shares its file offset with the parent, and
    reads seek, so every process needs a handle of its own.
    """
    _WORKER.archive = Archive(_WORKER.archive.path)
    _WORKER.capturing = True
    # Whatever the parent had merged before forking is its own; the worker
    # reports only what it converts.
    _WORKER._take()


def _convert_job(job: tuple[str, str]) -> dict:
    _WORKER._convert(job)
    return _WORKER._take()


def run_build(args: argparse.Namespace) -> int:
    source = Path(args.source).expanduser()
    dest = Path(args.dest).expanduser()
    newest = newest_local(source)
    if newest is None:
        print(f"No documentation archive in {source}. Run `sync` first.", file=sys.stderr)
        return 1
    number, zip_path = newest
    examples = not args.no_examples
    inputs = build_inputs(zip_path)
    state = read_build_state(dest)
    previous = set(state.get("files", ()))
    indexes = (*INDEXES, EXAMPLES_INDEX) if examples else INDEXES
    if (
        not args.force
        and state.get("inputs") == inputs
        and state.get("examples") == examples
        and all((dest / name).is_file() for name in (*indexes, *previous))
    ):
        print(f"references/ already holds version {version_label(number)}; nothing to do (use --force to rebuild).")
        return 0
    if not archive_is_usable(zip_path):
        print(f"{zip_path} is not a usable documentation archive. Run `sync --force`.", file=sys.stderr)
        return 1

    print(f"Building {zip_path.name} (version {version_label(number)}) -> {dest}\n")
    archive = Archive(zip_path)
    try:
        build = Build(archive, dest, number, examples, jobs=args.jobs)
        build.scan()
        print(
            f"  {len(build.classes)} class pages, {len(build.owners)} member pages, "
            f"{len(build.globals) + len(build.unowned)} global pages, {len(build.faqs)} FAQ pages, "
            f"{len(build.examples)} examples"
        )
        if not build.classes:
            print(f"{zip_path.name} yielded no class pages; the page layout may have changed. Nothing was written.", file=sys.stderr)
            return 1
        # Until this build completes, the output is not current, and both the
        # old and the new pages are `build`'s to prune later.
        write_build_state(dest, previous | build.planned(), number, examples)
        build.convert_classes()
        build.convert_globals()
        build.convert_faqs()
        if examples:
            build.convert_examples()
        build.convert_topics()
        build.convert_plugins()
        build.convert_release_notes()
        build.write_indexes()
    finally:
        archive.close()

    pruned = prune_stale(dest, previous, build.expected)
    write_build_state(dest, build.expected, number, examples, inputs)
    print(f"\nDone. {len(build.class_rows)} classes, {len(build.member_rows)} members.")
    print(f"  {build.written} files written or updated")
    if build.missing_blocks:
        print(f"  {build.missing_blocks} members are listed on a class page but have no description block")
    if build.empty_pages:
        print(f"  {build.empty_pages} global or FAQ pages have no item block and got no file")
    if pruned:
        print(f"  {pruned} stale files pruned")
    # Silent drift in the page template shows up here, not as an error.
    if not build.deprecated:
        print("  warning: no deprecated item was found; the deprecation markup may have changed", file=sys.stderr)
    if not any(page.superclass for page in build.classes.values()):
        print("  warning: no class names a superclass; the superclass markup may have changed", file=sys.stderr)
    if build.orphan_members:
        print(f"  warning: {build.orphan_members} member pages name no owning class and were filed under globals/", file=sys.stderr)
    if build.blank_plugins:
        print(f"  warning: {build.blank_plugins} class pages have a Plugin column that read as empty", file=sys.stderr)
    if archive.notes is None:
        print(f"  warning: the archive has no {RELEASE_NOTES}; release-notes.md was not written", file=sys.stderr)
    print(f"  {dest / 'classes.tsv'}")
    print(f"  {dest / 'members.tsv'}")
    unresolved = build.renderer.resolver.unresolved
    if unresolved:
        total = sum(unresolved.values())
        print(f"\n{total} links had no local page and were rendered as plain text:")
        for key, count in sorted(unresolved.items(), key=lambda kv: -kv[1])[:8]:
            print(f"  {count:6}  {key}-*  e.g. {build.renderer.resolver.samples[key]}")
    if build.renderer.stats:
        print("\nUnhandled markup (passed through as text):")
        for key, count in sorted(build.renderer.stats.items(), key=lambda kv: -kv[1])[:10]:
            print(f"  {count:6}  {key}")
    return 0


# ==========================================================================
# CLI
# ==========================================================================


def build_parser() -> argparse.ArgumentParser:
    parser = DocsParser(
        prog="mbsdocs.py",
        description="Download the MBS Xojo Plugins documentation and convert it for agent use.",
        add_help=False,
    )
    parser.add_argument("-h", "--help", action="help", help="show help for a command")
    sub = parser.add_subparsers(dest="command", metavar="<command>", parser_class=DocsParser)

    sync = sub.add_parser(
        "sync",
        add_help=False,
        help="download the newest documentation archive into assets/",
        description=(
            "Download the newest MBS Xojo Plugins documentation archive.\n"
            "\n"
            "sync reads the download listing, picks the newest release, and "
            "downloads its zip when it is newer than the one in assets/. A "
            "repeat run is one small request. Nothing is extracted: build "
            "reads the pages from the zip."
        ),
    )
    sync.add_argument(
        "dest", nargs="?", default=DEFAULT_ASSETS, metavar="PATH",
        help="where to download (default: assets/monkeybreadsoftware.de/)",
    )
    sync.add_argument(
        "--force", action="store_true",
        help="download the listing's newest archive even when it is already on disk; any other archive in PATH, a newer one included, is removed",
    )
    sync.add_argument(
        "--release", type=release_arg, metavar="NNN",
        help="download a specific release by archive number, e.g. 263 for 26.3, instead of the newest",
    )
    sync.add_argument(
        "--timeout", type=pos_float, default=60.0, metavar="SECONDS",
        help="per-request timeout (default: 60)",
    )
    sync.add_argument("-h", "--help", action="help", help="show this help")
    sync.command_name = "sync"
    sync.set_defaults(func=run_sync)

    build = sub.add_parser(
        "build",
        add_help=False,
        help="convert the archive into Markdown and index files in references/",
        description=(
            "Build agent-friendly copies of the MBS Xojo Plugins documentation.\n"
            "\n"
            "Each class becomes two Markdown files, a small one with the "
            "description and member tables and a large one with every "
            "member's detail. Globals, topics, plugins, FAQ entries, and "
            "example projects each get a file, and the build writes the "
            "tab-separated indexes."
        ),
    )
    build.add_argument(
        "dest", nargs="?", default=DEFAULT_REFERENCES, metavar="PATH",
        help="where to write the output (default: references/documentation/)",
    )
    build.add_argument(
        "--source", default=DEFAULT_ASSETS, metavar="PATH",
        help="the folder holding the archive (default: assets/monkeybreadsoftware.de/)",
    )
    build.add_argument("--force", action="store_true", help="rebuild even when the output is already current")
    build.add_argument("--no-examples", action="store_true", help="leave out the example project listings")
    build.add_argument(
        "--jobs", type=pos_int, default=os.cpu_count() or 1, metavar="N",
        help="convert classes and examples in N processes (default: one per CPU); 1 converts them in turn",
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
    if argv[0] in DOCS_COMMAND_BLURBS:
        parser.command_name = argv[0]
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 0
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
    except OSError as exc:
        where = f" {exc.filename}" if exc.filename else ""
        print(f"Could not read or write{where} ({exc.strerror or exc}).", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

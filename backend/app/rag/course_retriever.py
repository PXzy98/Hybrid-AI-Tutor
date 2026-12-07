"""Versioned per-course retrieval core; the v4 worker and privacy profile are injected by Z4/Z11.

This is not an API or upload handler. Callers must authorize course/module membership.
Without an explicitly provided document scanner, publishing an index fails closed.
Implements the `app.rag.course.CourseRetriever` protocol.

Old index versions hold the text of every file that was indexed at the time, so they are deleted:
`rebuild` keeps only the new version and the one still in use, `prune` (called after the database
`index_version` is updated) keeps only the version in use, and `delete_index` removes everything
(a deleted course, the end of term).
"""
import asyncio
import json
import os
import re
import shutil
import tempfile
import textwrap
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import RLock

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.core.schemas import Chunk
from app.rag.documents import SUFFIXES, DocumentError, extract_text
from app.rag.medical_hybrid import _chunk_section, _segments, _slide_sections
from app.rag.query_text import Vocabulary, analyze, expand_question
from app.rag.tables import split_tables

MAX_COURSE_CHARS = 2_000_000
MAX_FILES = 500
# In module-scoped retrieval, course-level files (syllabus, homework, exams) compete with the module's own
# material; their scores are weighted down so they win only when they match clearly better. Chosen on the
# eight open course packs (eval/course-rag-packs, S11): scoped hit@1 0.82 -> 0.92 and hit@4 0.94 -> 0.97,
# with logistics questions asked from inside a module unchanged (hit@4 0.87 at weights 1.0 to 0.55).
COURSE_LEVEL_WEIGHT = 0.55
# Logistics questions search the course-level files first (T5): the weight above is not applied and their
# scores are multiplied by this boost. Chosen on the same packs with the question types of S11.
LOGISTICS_COURSE_LEVEL_BOOST = 1.5

# S14: a question without a module ("course-wide") is mostly a concept question; the lectures explain it,
# while homework and exam files repeat its words in problems. Their scores are multiplied by this weight.
# Chosen on the eight open course packs (eval/course-rag-packs): course-wide hit@1 0.72 -> 0.75 at 0.8.
ASSESSMENT_WEIGHT = 0.8
_ASSESSMENT_FILE = re.compile(r"homework|assignment|pset|problem[_ ]?set|exam|quiz|midterm|final[_ ]project",
                              re.IGNORECASE)
# Semantic step (only with an embedder): cosine similarity above SEMANTIC_FLOOR adds SEMANTIC_WEIGHT times
# the excess to the lexical score, and a passage at SEMANTIC_ACCEPT or above is a candidate without any
# shared word. Chosen on the packs (S14 report).
# Logistics synonyms count less than the student's own words (scored apart, then added with this weight).
SYNONYM_WEIGHT = 0.3
SEMANTIC_WEIGHT = 0.2
SEMANTIC_FLOOR = 0.2
SEMANTIC_ACCEPT = 0.4

# A page that continues the previous slide carries the previous page's last sentence, at most this many
# characters
CONTINUED_CONTEXT_CHARS = 300
# ... and takes the last place of the results when it scores at least this share of the page it continues
CONTINUATION_SHARE = 0.8
_TITLE_WORD = re.compile(r"[^\W\d_]{3,}")
_LEADING_MARK = re.compile(r"^[^\w(\[\"'$]+")
_LAST_SENTENCE = re.compile(r"(?<=[.!?;:])\s+|\s+[•▪●➢‣⁃◦]\s*")


def _lines(page: str) -> list[str]:
    return [" ".join(line.split()) for line in page.splitlines() if line.strip()]


def with_continued_context(pages: list[str]) -> list[str]:
    """PDF pages or slides of one file, where a page that continues the previous slide gets the previous
    page's last sentence after its title, as one line "(continued) ...".

    Slides split one list over several pages: "all biopotential amplifiers must meet certain basic
    requirements" ends one slide, the next lists them ("They must have high input impedance ... at least
    10 MΩ") without the words of the question, so a question about "the basic requirements" missed it
    (acceptance m-28). A page continues the previous one when both start with the same title lines, after a
    page number and the lines found on most pages of the file (school, course name), the title has words, and
    each page has more than that title; the carried text must be a sentence. Such a page leaves out its page
    number and those common lines, which hold no content; other pages are unchanged."""
    lines = [_lines(page) for page in pages]
    counts: dict[str, int] = {}
    for page in lines:
        for line in set(page):
            counts[line] = counts.get(line, 0) + 1
    common = {line for line, n in counts.items() if len(pages) >= 3 and n > len(pages) / 2}

    def start(page: list[str]) -> int:
        i = 0
        while i < len(page) and (page[i] in common or page[i].isdecimal()):
            i += 1
        return i

    out = list(pages)
    for n in range(1, len(pages)):
        at_before, at_now = start(lines[n - 1]), start(lines[n])
        before, now = lines[n - 1][at_before:], lines[n][at_now:]
        shared = 0
        while shared < min(len(before), len(now)) and before[shared] == now[shared]:
            shared += 1
        # a title has words ("Biopotential Amplifiers"); labels of a figure repeated on both pages ("A B",
        # "VS VS") are not one
        if (not shared or shared >= len(now) or shared >= len(before)
                or not any(len(_TITLE_WORD.findall(line)) >= 2 for line in now[:shared])):
            continue
        parts = [part for part in _LAST_SENTENCE.split(" ".join(before[shared:])) if part.strip()]
        last = _LEADING_MARK.sub("", parts[-1]).strip()[-CONTINUED_CONTEXT_CHARS:] if parts else ""
        if len(last) < 20 or not last.endswith((".", "!", "?", ":", ";")):  # a sentence, not figure text
            continue
        # the page number and the lines of most pages give way to the context line, so the page stays one
        # passage as before (its content is unchanged)
        out[n] = "\n".join([*now[:shared], f"(continued) {last}", *now[shared:]])
    return out


def _page_key(chunk: Chunk, offset: int = 0) -> tuple[str, str, int] | None:
    for kind in ("page", "slide"):
        number = chunk.metadata.get(kind)
        if type(number) is int:
            return chunk.source, kind, number + offset
    return None


def _top_with_continuation(passages: list[Chunk], scored: list[tuple[int, float]],
                           k: int) -> list[tuple[int, float]]:
    """The k best passages, where the page that continues one of the first k - 1 (`continues`, see
    `with_continued_context`) takes the last place when it is not in them and scores at least
    CONTINUATION_SHARE of the passage it continues: a list split over two slides is found together
    (acceptance m-28). At most one such exchange, so the answer still sees other material."""
    ranked = sorted(scored, key=lambda item: (-item[1], item[0]))
    top = ranked[:k]
    if len(top) < 2 or len(ranked) <= k:
        return top
    chosen = {i for i, _ in top}
    for i, score in top[:-1]:
        lead = _page_key(passages[i], 1)
        if lead is None:
            continue
        follow = next(((j, s) for j, s in ranked[k:] if passages[j].metadata.get("continues")
                       and _page_key(passages[j]) == lead and j not in chosen), None)
        if follow is not None and follow[1] >= CONTINUATION_SHARE * score:
            return [*top[:-1], follow]
    return top


# Z11 will supply a wrapper around scan_document(text, privacy_profile(course_type)).
# It returns True only when the full extracted document is accepted for indexing.
DocumentScanner = Callable[[str], bool]
IndexVersion = Callable[[int], int]
# S14: texts -> one unit vector per text (the sentence encoder the app already ships). Optional: without it
# retrieval is lexical only.
Embedder = Callable[[list[str]], np.ndarray]
# Z4 supplies the course's KC catalog: (course_id, module_id, passage text) -> (kc_ids, level).
KcTagger = Callable[[int, int | None, str], tuple[list[str], str | None]]


@dataclass
class _Snapshot:
    version: int
    passages: list[Chunk]
    word: TfidfVectorizer | None = None
    vocabulary: Vocabulary | None = None
    char: TfidfVectorizer | None = None
    word_matrix: object = None
    char_matrix: object = None
    dense: np.ndarray | None = None  # one row per passage; None when the index has no embeddings


class IndexedCourseRetriever:
    """Standalone v4 per-course index core behind the Z-owned upload and job interfaces.

    The object never reads accounts, class membership or learner data. The API layer must
    call require_course_role before retrieval; a document scan must precede index publication.
    """

    def __init__(self, data_root: Path, *, scan: DocumentScanner | None = None,
                 index_version: IndexVersion | None = None, kc_tagger: KcTagger | None = None,
                 embedder: Embedder | None = None) -> None:
        self.data_root = Path(data_root)
        self.scan = scan
        self.index_version = index_version
        self.kc_tagger = kc_tagger
        self.embedder = embedder
        self._cache: dict[int, _Snapshot] = {}
        self._locks: dict[int, RLock] = {}
        self._locks_guard = RLock()

    def _lock(self, course_id: int) -> RLock:
        # One lock per course: rebuilding one course never blocks retrieval in another.
        with self._locks_guard:
            return self._locks.setdefault(course_id, RLock())

    def _folder(self, course_id: int) -> Path:
        if type(course_id) is not int or course_id <= 0:
            raise ValueError("course_id must be a positive integer")
        return self.data_root / "courses" / str(course_id)

    def _manifest_version(self, course_id: int) -> int:
        path = self._folder(course_id) / "index" / "current.json"
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
            version = obj["index_version"]
            return version if type(version) is int and version > 0 else 0
        except (FileNotFoundError, ValueError, KeyError, TypeError):
            return 0

    def _current_version(self, course_id: int) -> int:
        version = self.index_version(course_id) if self.index_version else self._manifest_version(course_id)
        return version if type(version) is int and version > 0 else 0

    def _materials(self, course_id: int):
        root = self._folder(course_id) / "materials"
        if not root.is_dir() or root.is_symlink():
            return
        count = 0
        for folder in sorted(root.iterdir()):
            if not folder.is_dir() or folder.is_symlink():
                continue
            name = folder.name
            if name == "_course":
                module_id = None
            elif name.isascii() and name.isdecimal() and int(name) > 0:
                module_id = int(name)
            else:
                continue
            for path in sorted(folder.iterdir()):
                if not path.is_file() or path.is_symlink() or path.suffix.lower() not in SUFFIXES:
                    continue
                count += 1
                if count > MAX_FILES:
                    raise DocumentError("A course can index at most 500 documents.")
                yield module_id, path

    def _passages(self, course_id: int) -> list[Chunk]:
        if self.scan is None:
            raise DocumentError("Course material indexing requires the document privacy scanner.")
        passages: list[Chunk] = []
        total = 0
        for position, (module_id, path) in enumerate(self._materials(course_id), 1):
            suffix = path.suffix.lower()
            pdf, pptx = suffix == ".pdf", suffix == ".pptx"
            # PowerPoint support is supplied by S2; do not require it for existing text uploads.
            content = extract_text(path, preserve_slide_numbers=True) if pptx else (
                extract_text(path, preserve_pdf_pages=pdf)
            )
            # Scan before writing *any* extracted text to persistent index storage.
            if self.scan(content) is not True:
                # Rule 1: no file name in the message (a name like "roster_<student>.pdf" is personal data).
                where = "course-level material" if module_id is None else f"module {module_id}"
                raise DocumentError(f"Privacy scan rejected course material: document {position} ({where}).")
            total += len(content.replace("\f", ""))
            if total > MAX_COURSE_CHARS:
                raise DocumentError("The course exceeds the two-million-character text budget.")
            raw_pages = content.split("\f") if pdf or pptx else [content]
            pages = with_continued_context(raw_pages) if pdf or pptx else raw_pages
            for number, body in enumerate(pages, 1):
                continues = body != raw_pages[number - 1]
                rows: list[tuple[str, str]] = []
                if not (pdf or pptx):
                    body, rows = split_tables(body)  # one passage per table row, with its column names
                sections = _slide_sections(body) if pptx else _segments(body, course_headings=True)
                texts = []
                for heading, sentences in sections:
                    wrapped = [line for sentence in sentences for line in textwrap.wrap(
                        sentence, width=650, break_long_words=True, break_on_hyphens=False,
                    )]
                    texts += _chunk_section(heading, wrapped, min_chars=1)
                texts += [f"{heading}\n{row}" for heading, row in rows]
                for text in texts:
                    meta = {"course_id": course_id, "module_id": module_id, "origin": "uploaded"}
                    if pdf:
                        meta["page"] = number
                    elif pptx:
                        meta["slide"] = number
                    if continues:
                        meta["continues"] = True  # retrieval lets it share the score of the page it continues
                    source_module = str(module_id) if module_id is not None else "_course"
                    kc_ids, level = (self.kc_tagger(course_id, module_id, text)
                                     if self.kc_tagger else ([], None))
                    passages.append(Chunk(
                        text=text, source=f"course/{course_id}/{source_module}/{path.name}",
                        topic=f"course:{course_id}", score=0, metadata=meta,
                        kc_ids=list(kc_ids), level=level,
                    ))
        return passages

    def rebuild(self, course_id: int) -> int:
        """Index on the worker thread and atomically publish a complete version; return its version.

        Z4 owns the database index_version update and job status. The caller must increment
        the database version only *after* this method returns successfully.
        """
        base = self._folder(course_id) / "index"
        # Extract and scan outside the lock: retrieval in this course keeps using the old version meanwhile.
        passages = self._passages(course_id)  # fails closed before publishing
        # No materials left (the last one was deleted) still publishes a new, empty version, so readers
        # drop the old text and prune() can delete it (course-structure.md F2).
        with self._lock(course_id):
            active = self._current_version(course_id)
            # Higher than every version on disk and in the database, so no version in use is overwritten.
            version = max([self._manifest_version(course_id), active, *self._versions_on_disk(course_id)]) + 1
            base.mkdir(parents=True, exist_ok=True)
            staging = Path(tempfile.mkdtemp(dir=base, prefix=".build-"))
            try:
                (staging / "passages.json").write_text(
                    json.dumps([p.model_dump() for p in passages], ensure_ascii=False),
                    encoding="utf-8",
                )
                self._write_embeddings(staging, passages)
                os.replace(staging, base / f"v{version}")
                pointer = base / f".current-{version}.json"
                pointer.write_text(json.dumps({"index_version": version}), encoding="utf-8")
                os.replace(pointer, base / "current.json")
            finally:
                if staging.exists():
                    shutil.rmtree(staging)
            self._cache.pop(course_id, None)
            # Without a database signal the new version is in use at once; otherwise keep the active one
            # until the caller updates the database and calls prune().
            self._delete_versions(course_id, keep={version, self._current_version(course_id)})
            return version

    def _write_embeddings(self, folder: Path, passages: list[Chunk]) -> None:
        """Embed every passage next to passages.json; an encoder that is not available leaves the index
        lexical only (the same files, the same results as before S14)."""
        if self.embedder is None or not passages:
            return
        try:
            dense = np.asarray(self.embedder([p.text for p in passages]), dtype=np.float32)
            if dense.shape[0] != len(passages) or not np.isfinite(dense).all():
                return
            np.save(folder / "embeddings.npy", dense.astype(np.float16))
            meta = {"encoder": self._encoder_identity(), "dim": int(dense.shape[1])}
            (folder / "embeddings.json").write_text(json.dumps(meta), encoding="utf-8")
        except Exception:  # noqa: BLE001 - missing model files, memory: index without embeddings
            return

    def _encoder_identity(self) -> str:
        return str(getattr(self.embedder, "identity", "") or "")

    def _versions_on_disk(self, course_id: int) -> list[int]:
        base = self._folder(course_id) / "index"
        if not base.is_dir():
            return []
        return [int(d.name[1:]) for d in base.iterdir()
                if d.is_dir() and d.name.startswith("v") and d.name[1:].isdecimal()]

    def _delete_versions(self, course_id: int, *, keep: set[int]) -> None:
        base = self._folder(course_id) / "index"
        for version in self._versions_on_disk(course_id):
            if version not in keep:
                shutil.rmtree(base / f"v{version}", ignore_errors=True)
        if base.is_dir():
            for leftover in base.glob(".build-*"):
                shutil.rmtree(leftover, ignore_errors=True)

    def prune(self, course_id: int) -> None:
        """Delete every index version except the one in use (after the database version was updated)."""
        with self._lock(course_id):
            self._delete_versions(course_id, keep={self._current_version(course_id)})

    def delete_index(self, course_id: int) -> None:
        """Delete all indexed text of a course (course deleted, end of term); uploads are not touched."""
        with self._lock(course_id):
            shutil.rmtree(self._folder(course_id) / "index", ignore_errors=True)
            self._cache.pop(course_id, None)

    async def rebuild_in_worker(self, course_id: int) -> int:
        """Allow the Z4 job worker to build without blocking FastAPI's event loop."""
        return await asyncio.to_thread(self.rebuild, course_id)

    def _snapshot(self, course_id: int) -> _Snapshot:
        version = self._current_version(course_id)
        cached = self._cache.get(course_id)
        if cached and cached.version == version:
            return cached
        result = _Snapshot(version=version, passages=[])
        if version:
            path = self._folder(course_id) / "index" / f"v{version}" / "passages.json"
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                result.passages = [Chunk.model_validate(obj) for obj in raw]
                if any(p.metadata.get("course_id") != course_id for p in result.passages):
                    raise ValueError("course ID mismatch")
            except (OSError, ValueError, TypeError):
                result.passages = []  # corrupted/missing versions fail closed
        if result.passages and self.embedder is not None:
            folder = self._folder(course_id) / "index" / f"v{version}"
            try:
                # Embeddings of another encoder live in another space: lexical only until the next rebuild.
                meta = json.loads((folder / "embeddings.json").read_text(encoding="utf-8"))
                dense = np.load(folder / "embeddings.npy")
                if (meta.get("encoder") == self._encoder_identity() and dense.ndim == 2
                        and dense.shape[0] == len(result.passages) and meta.get("dim") == dense.shape[1]):
                    result.dense = dense.astype(np.float32)
            except (OSError, ValueError, AttributeError):
                pass  # an index built without embeddings
        if result.passages:
            corpus = [p.text for p in result.passages]
            result.word = TfidfVectorizer(analyzer=analyze, sublinear_tf=True)
            result.char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
            result.word_matrix = result.word.fit_transform(corpus)
            doc_freq = (result.word_matrix > 0).sum(axis=0).A1
            names = result.word.get_feature_names_out().tolist()
            result.vocabulary = Vocabulary(dict(zip(names, doc_freq.tolist(), strict=True)))
            result.char_matrix = result.char.fit_transform(corpus)
        self._cache[course_id] = result
        return result

    def in_order(self, course_id: int) -> list[Chunk]:
        """Every passage of the current index in the order of the files (instructor drafts from chosen
        files, when ranking by a request finds nothing)."""
        try:
            with self._lock(course_id):
                return list(self._snapshot(course_id).passages)
        except (OSError, ValueError, TypeError):
            return []

    def _semantic(self, snap: _Snapshot, query: str) -> np.ndarray | None:
        """Cosine similarity of the question to every passage, or None without embeddings or encoder."""
        if snap.dense is None or self.embedder is None:
            return None
        try:
            vector = np.asarray(self.embedder([query]), dtype=np.float32).reshape(-1)
            return snap.dense @ vector if vector.shape[0] == snap.dense.shape[1] else None
        except Exception:  # noqa: BLE001 - encoder failure: lexical only
            return None

    def retrieve(self, course_id: int, module_id: int | None, query: str, k: int = 4,
                 question_kind: str = "concept") -> list[Chunk]:
        """Retrieve only from this course and, when selected, the active module + course-level files.

        A `logistics` question (deadlines, grading, schedule; T5) is about the course itself: its course-level
        files are not weighted down and get LOGISTICS_COURSE_LEVEL_BOOST, with or without a chosen module."""
        if k <= 0 or not query.strip():
            return []
        if module_id is not None and (type(module_id) is not int or module_id <= 0):
            return []
        try:
            with self._lock(course_id):
                snap = self._snapshot(course_id)
                if not snap.passages or snap.word is None or snap.char is None:
                    return []
                asked, synonyms = expand_question(query, snap.vocabulary)
                word = cosine_similarity(snap.word.transform([asked]), snap.word_matrix).ravel()
                if synonyms:
                    word = word + SYNONYM_WEIGHT * cosine_similarity(
                        snap.word.transform([synonyms]), snap.word_matrix).ravel()
                char = cosine_similarity(snap.char.transform([query]), snap.char_matrix).ravel()
                sem = self._semantic(snap, query)
                accepted = []
                for i, chunk in enumerate(snap.passages):
                    belongs = module_id is None or chunk.metadata["module_id"] in (None, module_id)
                    close = sem is not None and sem[i] >= SEMANTIC_ACCEPT
                    if belongs and (word[i] > 0.001 or char[i] >= 0.70 or close):
                        score = 0.75 * word[i] + 0.25 * char[i]
                        if sem is not None:
                            score += SEMANTIC_WEIGHT * max(0.0, float(sem[i]) - SEMANTIC_FLOOR)
                        if chunk.metadata["module_id"] is None:
                            if question_kind == "logistics":
                                score *= LOGISTICS_COURSE_LEVEL_BOOST
                            elif module_id is not None:
                                score *= COURSE_LEVEL_WEIGHT  # the chosen module's own material first
                            elif _ASSESSMENT_FILE.search(chunk.source.rsplit("/", 1)[-1]):
                                score *= ASSESSMENT_WEIGHT  # course-wide: lectures before homework and exams
                        accepted.append((i, score))
                ranked = _top_with_continuation(snap.passages, accepted, k)
                return [snap.passages[i].model_copy(update={"score": round(float(score), 6)})
                        for i, score in ranked]
        except (OSError, ValueError, TypeError):
            return []

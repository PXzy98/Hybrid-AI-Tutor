"""Stand-in v4 per-course retriever tests; no real course files or student data."""
import pytest

from app.rag.course_retriever import ASSESSMENT_WEIGHT, COURSE_LEVEL_WEIGHT, IndexedCourseRetriever
from app.rag.documents import DocumentError


def _material(root, cid, module, name, body):
    path = root / "courses" / str(cid) / "materials" / str(module) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def _fictional(tmp_path):
    _material(tmp_path, 101, "_course", "syllabus.md",
              "# Course Syllabus\nQuartzzyme defines the invented course-wide assessment policy.")
    _material(tmp_path, 101, 7, "lecture.md",
              "# Module Seven\nZephyrlens describes a fictional measuring technique in module seven.")
    _material(tmp_path, 101, 8, "lecture.md",
              "# Module Eight\nHeliometric is an imaginary project submission technique in module eight.")
    _material(tmp_path, 202, "_course", "syllabus.md",
              "# Different Syllabus\nOthercourseword is exclusive to the different course.")


def test_cannot_index_without_privacy_scanner_and_reader_fails_closed(tmp_path):
    _fictional(tmp_path)
    rag = IndexedCourseRetriever(tmp_path)
    assert rag.retrieve(101, None, "Quartzzyme", 4) == []
    with pytest.raises(DocumentError, match="requires the document privacy scanner"):
        rag.rebuild(101)
    assert not (tmp_path / "courses" / "101" / "index" / "current.json").exists()


def test_module_and_course_isolation_and_source_metadata(tmp_path):
    _fictional(tmp_path)
    rag = IndexedCourseRetriever(tmp_path, scan=lambda _: True)
    assert rag.rebuild(101) == 1
    assert rag.rebuild(202) == 1
    module_hits = rag.retrieve(101, 7, "Zephyrlens fictional measuring", 4)
    assert module_hits and module_hits[0].source == "course/101/7/lecture.md"
    assert module_hits[0].metadata == {"course_id": 101, "module_id": 7, "origin": "uploaded"}
    assert not any("Heliometric" in x.text for x in rag.retrieve(101, 7, "Heliometric", 4))
    assert rag.retrieve(202, None, "Zephyrlens", 4) == []
    assert rag.retrieve(101, None, "Othercourseword", 4) == []
    course_hits = rag.retrieve(101, 7, "Quartzzyme assessment policy", 4)
    assert any(x.metadata["module_id"] is None for x in course_hits)
    all_modules = rag.retrieve(101, None, "Heliometric", 4)
    assert any(x.metadata["module_id"] == 8 for x in all_modules)


def test_rebuild_publishes_new_version_and_other_reader_reloads(tmp_path):
    _fictional(tmp_path)
    writer = IndexedCourseRetriever(tmp_path, scan=lambda _: True)
    reader = IndexedCourseRetriever(tmp_path)
    assert writer.rebuild(101) == 1
    assert any("Zephyrlens" in x.text for x in reader.retrieve(101, 7, "Zephyrlens", 4))
    _material(tmp_path, 101, 7, "lecture.md",
              "# Updated Lecture\nAstrometric replaces the old fictional term.")
    assert writer.rebuild(101) == 2
    assert not (tmp_path / "courses" / "101" / "index" / "v1").exists()  # old text is deleted
    assert (tmp_path / "courses" / "101" / "index" / "v2" / "passages.json").exists()
    assert any("Astrometric" in x.text for x in reader.retrieve(101, 7, "Astrometric", 4))
    assert not any("Zephyrlens" in x.text for x in reader.retrieve(101, 7, "Zephyrlens", 4))


def test_rejected_replacement_cannot_publish_new_index(tmp_path):
    path = _material(tmp_path, 101, "_course", "safe.md",
                     "# Fictional Guide\nQuartzzyme is safe fictional content.")
    def scan(text):
        return "PrivateRoster" not in text
    rag = IndexedCourseRetriever(tmp_path, scan=scan)
    assert rag.rebuild(101) == 1
    path.write_text("# Private Data\nPrivateRoster contains a simulated roster entry.", encoding="utf-8")
    with pytest.raises(DocumentError, match="Privacy scan rejected") as rejected:
        rag.rebuild(101)
    assert "safe.md" not in str(rejected.value)  # rule 1: no file name in error messages
    assert "document 1 (course-level material)" in str(rejected.value)
    assert rag._manifest_version(101) == 1
    assert not (tmp_path / "courses" / "101" / "index" / "v2").exists()
    assert not any("PrivateRoster" in x.text for x in rag.retrieve(101, None, "PrivateRoster", 4))


def test_database_version_signal_prevents_early_read(tmp_path):
    _material(tmp_path, 101, "_course", "syllabus.md",
              "# Fictional Policy\nQuartzzyme is a demo-only syllabus token.")
    authoritative = {101: 0}
    rag = IndexedCourseRetriever(tmp_path, scan=lambda _: True, index_version=lambda cid: authoritative[cid])
    assert rag.rebuild(101) == 1
    assert rag.retrieve(101, None, "Quartzzyme", 4) == []
    authoritative[101] = 1
    assert rag.retrieve(101, None, "Quartzzyme", 4)


@pytest.mark.asyncio
async def test_worker_rebuild_does_not_require_api_threads(tmp_path):
    _material(tmp_path, 101, "_course", "demo.md",
              "# Fake Course\nQuartzzyme is a fictional learner exercise.")
    rag = IndexedCourseRetriever(tmp_path, scan=lambda _: True)
    assert await rag.rebuild_in_worker(101) == 1
    assert len(rag.retrieve(101, None, "Quartzzyme", 1)) == 1


def test_invalid_course_and_module_ids_do_not_cross_courses(tmp_path):
    rag = IndexedCourseRetriever(tmp_path)
    assert rag.retrieve(-1, None, "private", 4) == []
    assert rag.retrieve(1, -1, "private", 4) == []
    assert rag.retrieve(1, None, "  ", 4) == []


def _indexed_text(root, course_id):
    index = root / "courses" / str(course_id) / "index"
    return "".join(p.read_text(encoding="utf-8") for p in index.rglob("*.json"))


def test_a_removed_file_leaves_no_text_in_any_index_version(tmp_path):
    _material(tmp_path, 101, "_course", "syllabus.md", "# Policy\nQuartzzyme is a demo-only syllabus token.")
    roster = _material(tmp_path, 101, "_course", "roster.md", "# Roster\nZephyrlens Fictionalname attends.")
    rag = IndexedCourseRetriever(tmp_path, scan=lambda _: True)
    assert rag.rebuild(101) == 1
    roster.unlink()
    assert rag.rebuild(101) == 2
    assert "Zephyrlens" not in _indexed_text(tmp_path, 101)
    assert sorted(d.name for d in (tmp_path / "courses" / "101" / "index").iterdir() if d.is_dir()) == ["v2"]
    assert rag.retrieve(101, None, "Quartzzyme")  # k defaults to 4 as in the CourseRetriever protocol


def test_database_mode_keeps_the_active_version_until_prune(tmp_path):
    _material(tmp_path, 101, "_course", "syllabus.md", "# Policy\nQuartzzyme is a demo-only syllabus token.")
    authoritative = {101: 0}
    rag = IndexedCourseRetriever(tmp_path, scan=lambda _: True, index_version=lambda cid: authoritative[cid])
    authoritative[101] = rag.rebuild(101)
    assert rag.rebuild(101) == 2
    assert rag.retrieve(101, None, "Quartzzyme")  # still served from v1 until the database moves on
    authoritative[101] = 2
    rag.prune(101)
    assert sorted(d.name for d in (tmp_path / "courses" / "101" / "index").iterdir() if d.is_dir()) == ["v2"]
    assert rag.retrieve(101, None, "Quartzzyme")


def test_a_database_version_ahead_of_disk_is_never_overwritten(tmp_path):
    _material(tmp_path, 101, "_course", "syllabus.md", "# Policy\nQuartzzyme is a demo-only syllabus token.")
    rag = IndexedCourseRetriever(tmp_path, scan=lambda _: True, index_version=lambda cid: 5)
    assert rag.rebuild(101) == 6


def test_delete_index_removes_all_indexed_text(tmp_path):
    _material(tmp_path, 101, "_course", "syllabus.md", "# Policy\nQuartzzyme is a demo-only syllabus token.")
    rag = IndexedCourseRetriever(tmp_path, scan=lambda _: True)
    rag.rebuild(101)
    rag.delete_index(101)
    assert not (tmp_path / "courses" / "101" / "index").exists()
    assert rag.retrieve(101, None, "Quartzzyme") == []


def test_course_passages_carry_kc_tags_from_the_catalog(tmp_path):
    _material(tmp_path, 101, 7, "lecture.md", "# Module\nZephyrlens is a fictional measuring technique.")
    calls = []

    def tagger(course_id, module_id, text):
        calls.append((course_id, module_id))
        return (["KC-7"], "basic") if "Zephyrlens" in text else ([], None)

    rag = IndexedCourseRetriever(tmp_path, scan=lambda _: True, kc_tagger=tagger)
    rag.rebuild(101)
    hit = rag.retrieve(101, 7, "Zephyrlens")[0]
    assert (hit.kc_ids, hit.level) == (["KC-7"], "basic") and calls[0] == (101, 7)


def test_deleting_the_last_material_publishes_an_empty_version(tmp_path):
    last = _material(tmp_path, 101, "_course", "syllabus.md", "# Policy\nQuartzzyme is a demo-only token.")
    rag = IndexedCourseRetriever(tmp_path, scan=lambda _: True)
    assert rag.rebuild(101) == 1 and rag.retrieve(101, None, "Quartzzyme")
    last.unlink()
    assert rag.rebuild(101) == 2
    assert rag.retrieve(101, None, "Quartzzyme") == []
    assert "Quartzzyme" not in _indexed_text(tmp_path, 101)


def test_title_only_slides_are_course_passages(tmp_path):
    from pptx import Presentation

    deck = Presentation()
    for title in ("Week 3: Quartzzyme sampling", "Week 4: Zephyrlens filters"):
        deck.slides.add_slide(deck.slide_layouts[5]).shapes.title.text = title
    path = tmp_path / "courses" / "101" / "materials" / "7" / "dividers.pptx"
    path.parent.mkdir(parents=True)
    deck.save(path)
    rag = IndexedCourseRetriever(tmp_path, scan=lambda _: True)
    rag.rebuild(101)
    hit = rag.retrieve(101, 7, "Zephyrlens filters")[0]
    assert "Zephyrlens" in hit.text and hit.metadata["slide"] == 2


def test_scoped_retrieval_prefers_the_module_over_equal_course_level_text(tmp_path):
    same = "Glimmerwave sampling explained with a worked example."
    _material(tmp_path, 303, "_course", "homework.md", f"# Homework\n{same}")
    _material(tmp_path, 303, 9, "lecture.md", f"# Lecture\n{same}")
    rag = IndexedCourseRetriever(tmp_path, scan=lambda _: True)
    rag.rebuild(303)
    scoped = rag.retrieve(303, 9, "Glimmerwave sampling", 2)
    assert [x.source for x in scoped] == ["course/303/9/lecture.md", "course/303/_course/homework.md"]
    whole = {x.source: x.score for x in rag.retrieve(303, None, "Glimmerwave sampling", 2)}
    homework = "course/303/_course/homework.md"
    unweighted = whole[homework] / ASSESSMENT_WEIGHT  # course-wide, a homework file is weighted (S14)
    assert scoped[1].score == pytest.approx(unweighted * COURSE_LEVEL_WEIGHT, abs=1e-5)  # weighted down
    assert whole[homework] > 0.7 * whole["course/303/9/lecture.md"]  # course-wide: only the S14 weight


# m-28 (acceptance 2026-12-07): one list split over two slides. Fictional slides; the PDF text is stubbed.
SLIDES = [
    "1\nInvented Institute\nGlimmer Amplifiers\n- A glimmer amplifier boosts a faint glow signal.\n"
    "- To be useful, every glimmer amplifier must meet certain basic requirements.",
    "2\nInvented Institute\nGlimmer Amplifiers\n- They must have a high quorbit rating of at least 12 zems.\n"
    "- A low rating distorts the glow.",
    "3\nInvented Institute\nDrift Meters\n- A drift meter counts slow pulses of the invented kind.",
    "4\nInvented Institute\nWobble Lamps\n- A wobble lamp flickers at a fictional rate.",
]


def test_a_slide_that_continues_the_previous_one_carries_its_last_sentence():
    from app.rag.course_retriever import with_continued_context

    out = with_continued_context(SLIDES)
    assert out[0] == SLIDES[0] and out[2] == SLIDES[2] and out[3] == SLIDES[3]  # new titles: unchanged
    # the page number and the line on every page give way; the title and the content stay
    assert out[1].splitlines() == [
        "Glimmer Amplifiers",
        "(continued) To be useful, every glimmer amplifier must meet certain basic requirements.",
        "- They must have a high quorbit rating of at least 12 zems.", "- A low rating distorts the glow."]


def test_the_continuation_of_a_found_slide_is_returned_with_it(tmp_path, monkeypatch):
    import app.rag.course_retriever as core

    path = tmp_path / "courses" / "101" / "materials" / "7" / "slides.pdf"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"%PDF stub")
    monkeypatch.setattr(core, "extract_text", lambda *_a, **_k: "\f".join(SLIDES))
    rag = IndexedCourseRetriever(tmp_path, scan=lambda _: True)
    rag.rebuild(101)
    continued = [c for c in rag.in_order(101) if c.metadata.get("page") == 2]
    assert continued and all(c.metadata.get("continues") for c in continued)
    assert not any(c.metadata.get("continues") for c in rag.in_order(101) if c.metadata.get("page") != 2)
    hits = rag.retrieve(101, 7, "What are the basic requirements of a glimmer amplifier?", 2)
    assert [c.metadata["page"] for c in hits] == [1, 2]
    assert "12 zems" in hits[1].text


def test_a_continuation_takes_only_the_last_place_and_only_when_it_scores_close():
    from app.core.schemas import Chunk
    from app.rag.course_retriever import _top_with_continuation

    def page(n, continues=False):
        meta = {"page": n, **({"continues": True} if continues else {})}
        return Chunk(text=f"p{n}", source="course/1/7/s.pdf", topic="t", score=0, metadata=meta)

    passages = [page(1), page(2, True), page(5), page(6), page(9)]
    scored = [(0, 1.0), (2, 0.9), (3, 0.85), (1, 0.82), (4, 0.1)]
    assert [i for i, _ in _top_with_continuation(passages, scored, 3)] == [0, 2, 1]  # page 2 replaces page 6
    far = [(0, 1.0), (2, 0.9), (3, 0.85), (1, 0.5)]
    assert [i for i, _ in _top_with_continuation(passages, far, 3)] == [0, 2, 3]  # not close enough

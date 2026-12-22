"""m6 tests — transcript robustness against non-object JSONL lines.

The v0.1.0 defect (verified on tag v0.1.0): a transcript line that is valid
JSON but not an object (a bare string / number) crashed every command —
``_iter_jsonl`` only guarded ``json.JSONDecodeError``, so
``parse_session``'s ``obj.get("type")`` raised a raw
``AttributeError: 'str' object has no attribute 'get'`` traceback and the
CLI's friendly ``TranscriptError`` handler never fired.

These tests pin the fixed contract: such a line raises ``TranscriptError``
carrying ``path:lineno``, the CLI prints the clean one-line error, and
well-formed transcripts keep parsing unchanged.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from patchmem.transcript import TranscriptError, find_session, parse_session

FIXTURE = Path(__file__).parent / "fixtures" / "sample_session.jsonl"

_WELLFORMED_LINE = json.dumps(
    {
        "type": "user",
        "parentUuid": None,
        "uuid": "u1",
        "message": {"role": "user", "content": "hi"},
    }
)


def _corrupted(tmp_path: Path, bad_line: str) -> Path:
    p = tmp_path / "corrupted.jsonl"
    p.write_text(
        _WELLFORMED_LINE + "\n" + bad_line + "\n" + _WELLFORMED_LINE + "\n",
        encoding="utf-8",
    )
    return p


def test_bare_json_string_line_raises_transcript_error_with_lineno(tmp_path):
    p = _corrupted(tmp_path, '"a stray json string line"')
    with pytest.raises(TranscriptError, match=r"corrupted\.jsonl:2.*not a JSON object"):
        parse_session(p)


def test_bare_json_number_line_raises_transcript_error(tmp_path):
    p = _corrupted(tmp_path, "42")
    with pytest.raises(TranscriptError, match=r":2:"):
        parse_session(p)


def test_invalid_json_still_raises_transcript_error(tmp_path):
    # Regression guard: the pre-existing invalid-JSON path is unchanged.
    p = _corrupted(tmp_path, "{not json")
    with pytest.raises(TranscriptError, match="invalid JSON"):
        parse_session(p)


def test_wellformed_fixture_still_parses():
    messages = parse_session(FIXTURE)
    assert len(messages) == 10


def test_cli_reports_friendly_error_for_corrupted_transcript(tmp_path):
    p = _corrupted(tmp_path, '"a stray json string line"')
    result = subprocess.run(
        [sys.executable, "-m", "patchmem.cli", "view", str(p)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 1
    combined = result.stdout + result.stderr
    assert "Traceback" not in combined
    assert "not a JSON object" in combined
    assert "error:" in combined


# --- v0.5.0 m17: nonexistent explicit session path --------------------------


def _projects(tmp_path: Path) -> Path:
    projects = tmp_path / "projects"
    proj = projects / "p"
    proj.mkdir(parents=True)
    (proj / "abc123.jsonl").write_text(_WELLFORMED_LINE + "\n", encoding="utf-8")
    return projects


def test_find_session_missing_explicit_path_raises(tmp_path):
    projects = _projects(tmp_path)
    with pytest.raises(TranscriptError, match="session file not found") as excinfo:
        find_session("/nonexistent/abc.jsonl", projects_dir=projects)
    assert "/nonexistent/abc.jsonl" in str(excinfo.value)


def test_find_session_missing_path_never_resolves_exact_stem(tmp_path):
    projects = _projects(tmp_path)
    p2 = projects / "p2"
    p2.mkdir()
    (p2 / "abc.jsonl").write_text(_WELLFORMED_LINE + "\n", encoding="utf-8")
    with pytest.raises(TranscriptError, match="session file not found"):
        find_session("/nonexistent/abc.jsonl", projects_dir=projects)


def test_find_session_missing_path_whose_stem_matches_nothing(tmp_path):
    projects = _projects(tmp_path)
    with pytest.raises(TranscriptError, match="session file not found"):
        find_session("/nonexistent/zzz999.jsonl", projects_dir=projects)


def test_find_session_existing_explicit_path_still_resolves(tmp_path):
    projects = _projects(tmp_path)
    sess = projects / "p" / "abc123.jsonl"
    assert find_session(str(sess), projects_dir=projects).resolve() == sess.resolve()


def test_find_session_bare_id_and_unique_prefix_still_resolve(tmp_path):
    projects = _projects(tmp_path)
    sess = (projects / "p" / "abc123.jsonl").resolve()
    assert find_session("abc123", projects_dir=projects).resolve() == sess
    assert find_session("abc12", projects_dir=projects).resolve() == sess


def test_find_session_substring_is_no_longer_a_match(tmp_path):
    projects = _projects(tmp_path)
    with pytest.raises(TranscriptError, match="no session matching"):
        find_session("123", projects_dir=projects)


# --- v0.5.0 m19: malformed tool_use/text block fields -----------------------


def _assistant_block_file(tmp_path: Path, block: dict) -> Path:
    p = tmp_path / "badblock.jsonl"
    line = json.dumps(
        {
            "type": "assistant",
            "parentUuid": None,
            "uuid": "a1",
            "message": {"role": "assistant", "content": [block]},
        }
    )
    p.write_text(_WELLFORMED_LINE + "\n" + line + "\n", encoding="utf-8")
    return p


@pytest.mark.parametrize(
    ("block", "needle"),
    [
        ({"type": "tool_use", "id": None, "name": "Bash", "input": {}}, "malformed tool_use block"),
        ({"type": "tool_use", "id": "t1", "name": 1, "input": {}}, "malformed tool_use block"),
        ({"type": "tool_use", "id": "t1", "name": "Bash", "input": "ls"}, "malformed tool_use block"),
        ({"type": "text", "text": None}, "malformed text block"),
    ],
)
def test_malformed_block_raises_clean_transcript_error(tmp_path, block, needle):
    p = _assistant_block_file(tmp_path, block)
    with pytest.raises(TranscriptError, match=rf":2: {needle}") as excinfo:
        parse_session(p)
    assert "ValidationError" not in str(excinfo.value)

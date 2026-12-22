"""m4/m5 tests — `patchmem edit` editor spawning and patch-buffer parsing.

m4 (verified on tag v0.1.0): `open_editor` passed the whole `$EDITOR` string
as one argv element, so any editor carrying a flag (``code --wait``,
``vim -f``, ``cat -u``) crashed with a raw ``FileNotFoundError`` traceback.

m5 (verified on tag v0.1.0): `parse_buffer` stripped every ``#``-prefixed
line from the operator-authored patch body, silently deleting markdown
headings from the working-memory payload — the scaffold comments live
entirely outside the ``--- patch ---`` / ``--- end ---`` markers, so the
filter only ever destroyed authored content.

These tests pin the fixed contracts for both.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from patchmem.models import Patch, TextBlock
from patchmem.patch import (
    PatchError,
    author_patch,
    open_editor,
    parse_buffer,
    prefill_buffer,
    read_patch_md,
    write_patch_md,
)
from patchmem.transcript import parse_session

FIXTURE = Path(__file__).parent / "fixtures" / "sample_session.jsonl"


@pytest.fixture(autouse=True)
def _no_visual_env(monkeypatch):
    # VISUAL must not shadow EDITOR in these tests.
    monkeypatch.delenv("VISUAL", raising=False)


def test_open_editor_accepts_editor_command_with_flags(monkeypatch):
    # Fail-before on v0.1.0: FileNotFoundError: 'cat -u' (the whole string
    # was one argv element). After the fix the flag is split off and `cat`
    # runs, leaving the buffer untouched for the round-trip read.
    monkeypatch.setenv("EDITOR", "cat -u")
    assert open_editor("hello\npatchmem buffer\n") == "hello\npatchmem buffer\n"


def test_open_editor_missing_editor_raises_patcherror(monkeypatch):
    monkeypatch.setenv("EDITOR", "patchmem-no-such-editor-xyz")
    with pytest.raises(PatchError, match="patchmem-no-such-editor-xyz"):
        open_editor("buffer")


def test_open_editor_plain_editor_still_works(monkeypatch):
    monkeypatch.setenv("EDITOR", "cat")
    assert open_editor("plain roundtrip") == "plain roundtrip"


def test_open_editor_nonzero_exit_raises_patcherror(monkeypatch):
    # `false` exits 1 without touching the buffer — the operator aborted.
    monkeypatch.setenv("EDITOR", "false")
    with pytest.raises(PatchError, match="exited with status"):
        open_editor("buffer")


# ---------- m5: the authored patch body is kept verbatim ----------


def _buffer(body: str, anchor: str = "msg-0002") -> str:
    return (
        "--- patch ---\n"
        f"anchor_uuid: {anchor}\n"
        "rationale: correct the plan\n"
        "---\n"
        f"{body}\n"
        "--- end ---\n"
    )


def test_parse_buffer_keeps_markdown_headings_verbatim():
    # Fail-before on v0.1.0: every '#' line was silently dropped.
    body = "# Corrected Plan\n\n1. verify JWT is HS256\n2. run make test"
    parsed = parse_buffer(_buffer(body))
    assert parsed.block_text == body


def test_parse_buffer_keeps_indented_hash_and_separator_lines():
    body = "  # indented heading\n---\nplain line\n# another heading"
    parsed = parse_buffer(_buffer(body))
    # No authored line is dropped — only whole-body edge whitespace is
    # normalised (pre-existing behaviour shared with read_patch_md).
    assert parsed.block_text == body.strip()
    assert "# indented heading" in parsed.block_text
    assert "---" in parsed.block_text
    assert "# another heading" in parsed.block_text


def test_parse_buffer_still_rejects_empty_body():
    with pytest.raises(PatchError, match="block text is empty"):
        parse_buffer(_buffer("   \n  \n"))


def test_prefill_note_no_longer_claims_hash_lines_are_ignored():
    messages = parse_session(FIXTURE)
    note = prefill_buffer(messages)
    assert "Lines starting with '#' are ignored" not in note


def test_write_read_patch_md_roundtrips_markdown_body(tmp_path):
    body = "# Corrected Plan\n\n- step one\n---\n- step two\n"
    patch = Patch(
        anchor_uuid="msg-0002",
        block=TextBlock(text=body),
        rationale="audit note",
    )
    out = write_patch_md(patch, tmp_path / "patch.md")
    assert read_patch_md(out).block.text == body.strip()


def test_author_patch_flow_preserves_markdown_through_editor(tmp_path, monkeypatch):
    # End-to-end m4+m5 repro of the verified v0.1.0 defect: a scripted editor
    # (a command WITH an argument) authors a markdown plan; on v0.1.0 this
    # crashed with FileNotFoundError before the body was even parsed.
    editor = tmp_path / "fake-editor.py"
    editor.write_text(
        "import sys\n"
        "p = sys.argv[1]\n"
        "buf = open(p, encoding='utf-8').read()\n"
        "buf = buf.replace(\n"
        "    '<one operator line — why this patch>',\n"
        "    'correct the plan')\n"
        "buf = buf.replace(\n"
        "    '<your corrected plan / scratchpad content here>',\n"
        "    '# Corrected Plan\\n\\n1. verify JWT is HS256\\n2. run make test')\n"
        "open(p, 'w', encoding='utf-8').write(buf)\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("EDITOR", f"{sys.executable} {editor}")
    messages = parse_session(FIXTURE)
    patch = author_patch(messages)
    assert patch.block.text == (
        "# Corrected Plan\n\n1. verify JWT is HS256\n2. run make test"
    )
    assert patch.rationale == "correct the plan"


# ---------- v0.5.0 m16: non-UTF-8 editor buffer ------------------------------


def _write_script(path: Path, body: str) -> Path:
    path.write_text(body, encoding="utf-8")
    return path


def _kept_path(msg: str) -> Path:
    """Extract the temp buffer path a PatchError reports as kept, and unlink it."""
    kept = Path(re.search(r"kept at (\S+?)\)", msg).group(1))
    kept.unlink(missing_ok=True)
    return kept


def test_open_editor_rejects_non_utf8_buffer_and_keeps_it(tmp_path, monkeypatch):
    editor = _write_script(
        tmp_path / "gbk_editor.py",
        "import sys\n"
        "p = sys.argv[1]\n"
        "open(p, 'wb').write('rationale: 中文\\n---\\n正文\\n'.encode('gbk'))\n",
    )
    monkeypatch.setenv("EDITOR", f"{sys.executable} {editor}")
    with pytest.raises(PatchError) as excinfo:
        open_editor("initial buffer")
    msg = str(excinfo.value)
    assert "not valid UTF-8" in msg
    assert re.search(r"byte 0x[0-9a-f]{2} at offset \d+", msg)
    kept = Path(re.search(r"buffer (\S+) is not valid UTF-8", msg).group(1))
    try:
        assert kept.exists()
        assert kept.read_bytes() == "rationale: 中文\n---\n正文\n".encode("gbk")
    finally:
        kept.unlink(missing_ok=True)


def test_author_patch_non_utf8_buffer_raises_clean_patcherror(tmp_path, monkeypatch):
    editor = _write_script(
        tmp_path / "gbk_editor.py",
        "import sys\n"
        "p = sys.argv[1]\n"
        "open(p, 'wb').write('rationale: 中文\\n---\\n正文\\n'.encode('gbk'))\n",
    )
    monkeypatch.setenv("EDITOR", f"{sys.executable} {editor}")
    messages = parse_session(FIXTURE)
    with pytest.raises(PatchError, match="not valid UTF-8"):
        author_patch(messages)


# ---------- v0.5.0 m18: unchanged / placeholder buffer -----------------------


def test_author_patch_rejects_unchanged_buffer(monkeypatch):
    monkeypatch.setenv("EDITOR", "cat")
    messages = parse_session(FIXTURE)
    with pytest.raises(PatchError, match="unchanged"):
        author_patch(messages)


def test_author_patch_rejects_placeholder_rationale(tmp_path, monkeypatch):
    editor = _write_script(
        tmp_path / "body_only_editor.py",
        "import sys\n"
        "p = sys.argv[1]\n"
        "buf = open(p, encoding='utf-8').read()\n"
        "buf = buf.replace(\n"
        "    '<your corrected plan / scratchpad content here>',\n"
        "    '# Corrected Plan\\n\\n1. verify JWT is HS256')\n"
        "open(p, 'w', encoding='utf-8').write(buf)\n",
    )
    monkeypatch.setenv("EDITOR", f"{sys.executable} {editor}")
    messages = parse_session(FIXTURE)
    with pytest.raises(PatchError, match="rationale") as excinfo:
        author_patch(messages)
    _kept_path(str(excinfo.value))


def test_author_patch_rejects_placeholder_body(tmp_path, monkeypatch):
    editor = _write_script(
        tmp_path / "rationale_only_editor.py",
        "import sys\n"
        "p = sys.argv[1]\n"
        "buf = open(p, encoding='utf-8').read()\n"
        "buf = buf.replace(\n"
        "    '<one operator line — why this patch>',\n"
        "    'correct the plan')\n"
        "open(p, 'w', encoding='utf-8').write(buf)\n",
    )
    monkeypatch.setenv("EDITOR", f"{sys.executable} {editor}")
    messages = parse_session(FIXTURE)
    with pytest.raises(PatchError, match="placeholder") as excinfo:
        author_patch(messages)
    _kept_path(str(excinfo.value))


def test_author_patch_malformed_markers_keeps_buffer_and_reports_path(
    tmp_path, monkeypatch
):
    editor = _write_script(
        tmp_path / "broken_editor.py",
        "import sys\n"
        "p = sys.argv[1]\n"
        "open(p, 'w', encoding='utf-8').write('no markers here')\n",
    )
    monkeypatch.setenv("EDITOR", f"{sys.executable} {editor}")
    messages = parse_session(FIXTURE)
    with pytest.raises(PatchError) as excinfo:
        author_patch(messages)
    msg = str(excinfo.value)
    assert "could not find" in msg
    assert "editor buffer kept at" in msg
    _kept_path(msg)

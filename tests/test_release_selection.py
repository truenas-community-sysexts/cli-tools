"""Unit tests for the approved-for-train release selection.

get.sh, scripts/install.sh and scripts/uninstall.sh each carry a verbatim
copy of the shared block between the BEGIN/END approved-release sentinels
(all three are self-contained curl|bash scripts). The Python between the
BEGIN/END release-selection sentinels is extracted verbatim and run as
`python3 -` with the snippet on stdin and canned GitHub releases JSON in the
file named by RELEASES_FILE, exactly how the scripts run it; the shell
functions are run under bash with stubbed commands."""
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from release_fixtures import R11, release, tag

ROOT = Path(__file__).resolve().parents[1]
GET_SH = ROOT / "get.sh"
INSTALL_SH = ROOT / "scripts" / "install.sh"
UNINSTALL_SH = ROOT / "scripts" / "uninstall.sh"
TRACKED = ROOT / ".github" / "tracked-versions.json"
REPO = "truenas-community-sysexts/cli-tools"


def between(path, begin, end):
    text = path.read_text()
    return text[text.index(begin):text.index(end)]


def shared_block(path):
    return between(path, "# BEGIN approved-release", "# END approved-release")


def selection_snippet():
    return between(GET_SH, "# BEGIN release-selection", "# END release-selection")


def run_selection_raw(text, version, train):
    with tempfile.TemporaryDirectory() as d:
        releases = Path(d, "releases.json")
        releases.write_text(text, encoding="utf-8")
        return subprocess.run(
            ["python3", "-"], input=selection_snippet(),
            capture_output=True, text=True,
            env={"VERSION": version, "TRAIN": train, "REPO": REPO,
                 "RELEASES_FILE": str(releases), "PATH": os.environ["PATH"]})


def run_selection(releases, version, train):
    return run_selection_raw(json.dumps(releases), version, train)


def run_block(commands, env=None):
    """Run the shared block from get.sh, then `commands`, under bash."""
    script = f"REPO={REPO}\n{shared_block(GET_SH)}\n{commands}\n"
    return subprocess.run(["bash", "-c", script], capture_output=True,
                          text=True, env=dict(os.environ, **(env or {})))


def train_key(version):
    p = run_block(f'truenas_train_key "{version}"')
    return p.stdout.strip() if p.returncode == 0 else None


STABLE = ("25.10.7", "25.10")
BETA = ("26.0.0-BETA.3", "26")


class SharedCopies(unittest.TestCase):
    def test_block_is_identical_in_get_sh_install_sh_and_uninstall_sh(self):
        self.assertEqual(shared_block(GET_SH), shared_block(INSTALL_SH))
        self.assertEqual(shared_block(GET_SH), shared_block(UNINSTALL_SH))

    def test_nothing_is_fetched_from_githubs_latest(self):
        # Latest is cosmetic now: it follows the newest release approved for
        # a stable train, which need not be approved for this box's train.
        for path in (GET_SH, INSTALL_SH, UNINSTALL_SH):
            self.assertNotIn("releases/latest", path.read_text(), path.name)


class Approval(unittest.TestCase):
    def test_marker_for_the_train_is_approved(self):
        rels = [release(tag(12), trains=["26"]), release(R11)]
        p = run_selection(rels, *BETA)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout, tag(12))

    def test_marker_for_another_train_only_is_rejected(self):
        # A 26 sign-off says nothing about 25.10: those boxes keep r11.
        rels = [release(tag(12), trains=["26"]), release(R11)]
        p = run_selection(rels, *STABLE)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout, R11)

    def test_grandfathered_full_release_is_approved_for_every_train(self):
        rels = [release(R11), release("v2026.08.19-r10", prerelease=True)]
        for version, train in (STABLE, BETA, ("25.04.2.6", "25.04")):
            p = run_selection(rels, version, train)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(p.stdout, R11, train)

    def test_prerelease_without_marker_is_rejected(self):
        rels = [release(tag(12), prerelease=True), release(R11)]
        for version, train in (STABLE, BETA):
            p = run_selection(rels, version, train)
            self.assertEqual(p.stdout, R11, train)

    def test_prerelease_with_marker_is_approved(self):
        # The marker is the approval; the prerelease flag does not veto it
        # (per-kernel repos keep signed-off preview builds as prereleases).
        rels = [release(tag(12), prerelease=True, trains=["26"]), release(R11)]
        p = run_selection(rels, *BETA)
        self.assertEqual(p.stdout, tag(12))

    def test_draft_is_rejected(self):
        rels = [release(tag(13), draft=True, trains=["25.10"]),
                release(tag(12), draft=True), release(R11)]
        p = run_selection(rels, *STABLE)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout, R11)

    def test_newest_approved_release_wins(self):
        rels = [release(tag(12), trains=["25.10"]), release(tag(14), trains=["25.10"]),
                release(tag(13), trains=["25.10"]), release(tag(15), prerelease=True)]
        p = run_selection(rels, *STABLE)
        self.assertEqual(p.stdout, tag(14))

    def test_newest_is_by_publication_date_not_list_order(self):
        rels = [release(R11, published="2026-09-19T00:00:00Z"),
                release(tag(12), trains=["25.10"], published="2026-09-20T00:00:00Z")]
        p = run_selection(list(reversed(rels)), *STABLE)
        self.assertEqual(p.stdout, tag(12))

    def test_marker_must_start_a_line(self):
        # A changelog line quoting a marker (a PR title, say) is not an
        # approval: promote.yml writes the marker on a line of its own.
        body = "## Changelog\n* ci: add <!-- verified-train: 25.10 --> by @x\n"
        rels = [release(tag(12), prerelease=True, body=body), release(R11)]
        p = run_selection(rels, *STABLE)
        self.assertEqual(p.stdout, R11)

    def test_marker_spacing_and_crlf_are_tolerated(self):
        body = "notes\r\n\r\n<!--verified-train:26-->\r\n"
        rels = [release(tag(12), body=body), release(R11)]
        p = run_selection(rels, *BETA)
        self.assertEqual(p.stdout, tag(12))

    def test_marker_does_not_match_a_longer_train_key(self):
        rels = [release(tag(12), trains=["25.1"]), release(R11)]
        p = run_selection(rels, *STABLE)
        self.assertEqual(p.stdout, R11)

    def test_beta_tagged_full_release_is_not_grandfathered(self):
        # Mirrors the preview lock in the per-kernel repos; this repo's
        # v<date>-r<run> tags never carry BETA/RC.
        rels = [release("v26.0.0-BETA.1-r5")]
        p = run_selection(rels, *STABLE)
        self.assertNotEqual(p.returncode, 0)


class NoCandidate(unittest.TestCase):
    def test_no_approved_release_fails_clearly(self):
        rels = [release(tag(12), prerelease=True), release(tag(13), prerelease=True),
                release(tag(14), trains=["25.10"])]
        p = run_selection(rels, *BETA)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")
        self.assertIn("No release is approved for TrueNAS train 26 yet", p.stderr)
        self.assertIn("26.0.0-BETA.3", p.stderr)
        # Newest first, drafts left out.
        self.assertLess(p.stderr.index(tag(14)), p.stderr.index(tag(12)))
        self.assertIn(f"https://github.com/{REPO}/issues?q=is%3Aissue+is%3Aopen"
                      "+label%3Ahardware-test%2Cpreview-hardware-test", p.stderr)

    def test_every_box_is_pointed_at_both_labels(self):
        # A 27 RC box is on the stable 27 train, whose issues are labelled
        # hardware-test, so the version alone cannot pick one label.
        for version, train in (STABLE, ("27.0.0-RC.1", "27"), ("27.0.1", "27")):
            with self.subTest(version=version):
                p = run_selection([release(tag(12), prerelease=True)], version, train)
                self.assertNotEqual(p.returncode, 0)
                self.assertIn("+label%3Ahardware-test%2Cpreview-hardware-test", p.stderr)

    def test_empty_release_list(self):
        p = run_selection([], *STABLE)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("No release is approved", p.stderr)


class Pagination(unittest.TestCase):
    def test_concatenated_pages_are_merged(self):
        page1 = [release(tag(n), prerelease=True) for n in range(200, 100, -1)]
        page2 = [release(R11)]
        text = json.dumps(page1) + "\n" + json.dumps(page2) + "\n"
        p = run_selection_raw(text, *STABLE)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout, R11)

    def test_api_error_object_on_any_page_is_reported(self):
        text = json.dumps([]) + "\n" + json.dumps(
            {"message": "API rate limit exceeded for 1.2.3.4"}) + "\n"
        p = run_selection_raw(text, *STABLE)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("rate limit", p.stderr)

    def test_empty_input_is_a_parse_error(self):
        p = run_selection_raw("", *STABLE)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Failed to parse", p.stderr)

    def test_fetch_loop_reads_every_page(self):
        # The shell loop asks for the next page only after a full one, and
        # the selection sees the releases of every page.
        with tempfile.TemporaryDirectory() as d:
            pages = [[release(tag(n), prerelease=True) for n in range(200, 100, -1)],
                     [release(R11)]]
            for i, page in enumerate(pages, 1):
                Path(d, f"page{i}.json").write_text(json.dumps(page))
            stub = f"""
curl() {{
    local url="${{*: -1}}" n
    n="${{url##*page=}}"
    echo "$n" >> "{d}/calls"
    cat "{d}/page$n.json" 2>/dev/null || echo '[]'
}}
midclt() {{ echo '{{"version": "25.10.7"}}'; }}
approved_release_tag
"""
            p = run_block(stub)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(p.stdout.strip(), R11)
            self.assertEqual(Path(d, "calls").read_text().split(), ["1", "2"])
            self.assertIn(f"TrueNAS 25.10.7 (train 25.10): newest approved release is {R11}",
                          p.stderr)

    def test_api_failure_is_an_error_not_a_fallback(self):
        p = run_block("""
curl() { return 7; }
midclt() { echo '{"version": "26.0.0-BETA.3"}'; }
approved_release_tag
""")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")
        self.assertIn("Failed to query GitHub releases", p.stderr)


class TrainKey(unittest.TestCase):
    def test_before_26_the_train_is_major_minor(self):
        self.assertEqual(train_key("25.10.7"), "25.10")
        self.assertEqual(train_key("25.10.4"), "25.10")
        self.assertEqual(train_key("25.04.2.6"), "25.04")
        self.assertEqual(train_key("25.10-RC.1"), "25.10")

    def test_from_26_the_train_is_the_major(self):
        self.assertEqual(train_key("26.0.0-BETA.3"), "26")
        self.assertEqual(train_key("26.1.0"), "26")
        self.assertEqual(train_key("26.1.2"), "26")
        self.assertEqual(train_key("27.0.0-RC.1"), "27")

    def test_garbage_has_no_train(self):
        for v in ("", "abc", "25", "25.", "x25.10"):
            self.assertIsNone(train_key(v), v)


class TrackedTrains(unittest.TestCase):
    # build.yml writes <!-- train: KEY --> from tracked-versions.json and
    # promote.yml turns it into the verified-train marker the selection
    # matches against truenas_train_key's output: a key that function can
    # never produce would approve releases for no box at all.
    def test_every_tracked_key_is_a_real_train_key(self):
        for t in json.loads(TRACKED.read_text())["trains"]:
            self.assertEqual(train_key(t["key"] + ".0"), t["key"], t)


def inline_programs(text):
    """The quoted text after every `-c` in a shell script (python3 -c,
    python3 -I -c, bash -c, ...): each is one argument to the command."""
    for m in re.finditer(r"(?<![\w-])-c\s*([\"'])", text):
        i = j = m.end()
        if m.group(1) == "'":
            j = text.index("'", i)
        else:
            while text[j] != '"':
                j += 2 if text[j] == "\\" else 1
        yield text[i:j]


class SudoArgumentLimit(unittest.TestCase):
    """sudo's log_subcmds, on in TrueNAS 24.10 to 25.10, kills any command
    with a single argument of 4096 bytes or more."""

    SCRIPTS = [GET_SH, *sorted((ROOT / "scripts").glob("*.sh"))]

    def test_selection_runs_from_a_quoted_heredoc(self):
        # Quoted, so bash expands nothing and production runs the exact text
        # the other tests run.
        for path in (GET_SH, INSTALL_SH, UNINSTALL_SH):
            lines = path.read_text().splitlines()
            begin = lines.index("# BEGIN release-selection (extracted verbatim "
                                "by tests/test_release_selection.py;")
            end = lines.index("# END release-selection")
            self.assertTrue(lines[begin - 1].endswith("python3 - <<'PY'"),
                            path.name)
            self.assertEqual(lines[end + 1], "PY", path.name)
            self.assertNotIn("PY", lines[begin:end + 1], path.name)

    def test_no_inline_program_nears_the_limit(self):
        found = 0
        for path in self.SCRIPTS:
            for body in inline_programs(path.read_text()):
                found += 1
                self.assertLessEqual(len(body.encode()), 2048,
                                     f"{path.name}: {body[:60]!r}")
        self.assertGreater(found, 0)


if __name__ == "__main__":
    unittest.main()

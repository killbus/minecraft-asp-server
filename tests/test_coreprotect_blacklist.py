"""CoreProtect blacklist baseline: vendored bytes, manifest entry and trim policy."""

import hashlib
import json
import unittest
from pathlib import Path

from tests.test_instance_context import BASELINE

BLACKLIST_REL = "plugins/CoreProtect/blacklist.txt"
BLACKLIST_PATH = BASELINE / "config" / BLACKLIST_REL
LOCK_PATH = BASELINE / "config.lock.json"

# CoreProtect CE 25.0 ConfigHandler.loadBlacklist: strip spaces, lowercase,
# cut at the first ";" (the only comment syntax), skip empties, then split on
# "@" — one part is a plain blacklist entry, otherwise object@user pair.
COMMENT_SEPARATOR = ";"
FILTER_SEPARATOR = "@"

EXPECTED_PLAIN = ("#guardian", "#cramming", "#bonemeal")
EXPECTED_FILTERED_PAIRS = 271
EXPECTED_FILTER_KEYS = 79
REMOVED_OBJECTS = (
    "minecraft:iron_golem",
    "minecraft:wandering_trader",
    "minecraft:trader_llama",
)
REMOVED_PLAIN = ("#gravity", "#hopper", "#dispenser")


def load_blacklist_lines(path=BLACKLIST_PATH):
    """Parse the file with CoreProtect's line rules, keeping provenance separate."""
    entries = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        body = raw.replace(" ", "").lower().split(COMMENT_SEPARATOR)[0]
        if body:
            entries.append((raw, body))
    return entries


def load_blacklist(path=BLACKLIST_PATH):
    plain = []
    filtered = []
    for _, body in load_blacklist_lines(path):
        key, separator, value = body.partition(FILTER_SEPARATOR)
        if separator:
            filtered.append((key, value))
        else:
            plain.append(key)
    return plain, filtered


class BlacklistTrimPolicyTests(unittest.TestCase):
    """The baseline file parses under CoreProtect semantics and keeps the trim policy."""

    def test_plain_entries_are_exactly_the_kept_non_player_causes(self):
        plain, _ = load_blacklist()
        # The exact-set assertion rejects any added plain entry, including a
        # reintroduced player name or a removed #gravity/#hopper/#dispenser.
        self.assertEqual(list(EXPECTED_PLAIN), plain)

    def test_non_entry_lines_use_only_semicolon_comments(self):
        # ";" starts a comment; a leading "#" would be a live blacklist entry,
        # so every line contributing no entry must be blank or a ";" comment.
        for raw in BLACKLIST_PATH.read_text(encoding="utf-8").splitlines():
            body = raw.replace(" ", "").lower().split(COMMENT_SEPARATOR)[0]
            if not body:
                self.assertTrue(
                    not raw.strip() or raw.lstrip().startswith(COMMENT_SEPARATOR),
                    f"blank-body line is not a ';' comment: {raw!r}",
                )

    def test_removed_valuable_mob_filters_stay_removed(self):
        _, filtered = load_blacklist()
        keys = {key for key, _ in filtered}
        for object_id in REMOVED_OBJECTS:
            self.assertNotIn(object_id, keys, object_id)

    def test_no_duplicate_normalized_entries(self):
        plain, filtered = load_blacklist()
        self.assertEqual(len(plain), len(set(plain)))
        self.assertEqual(len(filtered), len(set(filtered)))

    def test_filters_are_namespaced_with_nonempty_cause(self):
        _, filtered = load_blacklist()
        for key, value in filtered:
            with self.subTest(pair=f"{key}{FILTER_SEPARATOR}{value}"):
                self.assertTrue(key.startswith("minecraft:"), key)
                self.assertTrue(value.startswith("#"), value)

    def test_entry_counts_match_the_reviewed_trim(self):
        plain, filtered = load_blacklist()
        self.assertEqual(EXPECTED_PLAIN, tuple(plain))
        self.assertEqual(EXPECTED_FILTERED_PAIRS, len(filtered))
        self.assertEqual(EXPECTED_FILTER_KEYS, len({key for key, _ in filtered}))


class BlacklistManifestTests(unittest.TestCase):
    """The manifest describes the vendored file exactly."""

    def test_lock_declares_the_blacklist_as_untemplated_source(self):
        manifest = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        entries = [entry for entry in manifest["files"] if entry["path"] == BLACKLIST_REL]
        self.assertEqual(1, len(entries))
        entry = entries[0]
        self.assertEqual("source", entry["class"])
        self.assertEqual([], entry["placeholders"])

    def test_lock_sha256_matches_the_exact_file_bytes(self):
        manifest = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        entry = next(e for e in manifest["files"] if e["path"] == BLACKLIST_REL)
        self.assertEqual(
            hashlib.sha256(BLACKLIST_PATH.read_bytes()).hexdigest(),
            entry["sha256"],
        )


if __name__ == "__main__":
    unittest.main()

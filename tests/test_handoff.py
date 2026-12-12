from datetime import datetime, timezone
from pathlib import Path
import unittest

from handoff import InvalidHandoff, parse_handoff


def fixture(timestamp='"2026-12-10T12:30:00+02:00"'):
    return f"""---
description: "Supplier automation"
state: waiting
last_worked_on: {timestamp}
last_assistant: Claude
---

## Status
Mai urmează ședința.”
Another line.

## Next action
Maintainer to confirm the mapping.
"""


class HandoffTests(unittest.TestCase):
    def test_project_handoff(self):
        path = Path(__file__).resolve().parents[1] / "HANDOFF.md"
        handoff = parse_handoff(path.read_text(encoding="utf-8"))
        self.assertIn("dashboard", handoff.description)
        self.assertTrue(handoff.next_action)
        self.assertIsNotNone(handoff.last_worked_on.utcoffset())

    def test_valid_forms_and_multiline_crlf(self):
        for timestamp in ('"2026-12-10T12:30:00+02:00"', "2026-12-10T12:30:00+02:00"):
            with self.subTest(timestamp=timestamp):
                note = parse_handoff(fixture(timestamp).replace("\n", "\r\n"))
                self.assertEqual(note.last_worked_on, datetime(2026, 12, 10, 10, 30, tzinfo=timezone.utc))
                self.assertEqual(note.status, "Mai urmează ședința.”\nAnother line.")
                self.assertEqual(note.state, "waiting")
                self.assertEqual(note.last_assistant, "Claude")
                self.assertEqual(note.next_action, "Maintainer to confirm the mapping.")

    def test_named_assistants_are_not_limited_to_a_fixed_list(self):
        for name in ("Codex", "Claude", "Gemini", "Grok", "GitHub Copilot", "Cursor", "ChatGPT", "Local Model"):
            with self.subTest(name=name):
                note = parse_handoff(fixture().replace("Claude", f'"  {name}  "'))
                self.assertEqual(note.last_assistant, name)

    def test_missing_or_unknown_assistant_keeps_the_handoff_readable(self):
        for field in ("", "last_assistant:", 'last_assistant: "  "', "last_assistant: unknown"):
            with self.subTest(field=field):
                note = parse_handoff(fixture().replace("last_assistant: Claude", field))
                self.assertEqual(note.last_assistant, "AI assistant")
                self.assertEqual(note.next_action, "Maintainer to confirm the mapping.")

    def test_assistant_must_be_one_name(self):
        with self.assertRaises(InvalidHandoff):
            parse_handoff(fixture().replace("Claude", "[Gemini, Grok]"))

    def test_naive_timestamp_and_date_are_invalid(self):
        for timestamp in ("2026-12-10T12:30:00", "2026-12-10", '"2026-12-10"'):
            with self.subTest(timestamp=timestamp), self.assertRaises(InvalidHandoff):
                parse_handoff(fixture(timestamp))

    def test_quoted_impossible_date_and_time(self):
        for timestamp in ("2026-12-10T25:00:00+02:00", "2026-02-30T12:00:00+02:00"):
            with self.subTest(timestamp=timestamp), self.assertRaises(InvalidHandoff):
                parse_handoff(fixture(f'"{timestamp}"'))

    def test_unquoted_impossible_date_and_time(self):
        for timestamp in ("2026-12-10T25:00:00+02:00", "2026-02-30T12:00:00+02:00"):
            with self.subTest(timestamp=timestamp), self.assertRaises(InvalidHandoff):
                parse_handoff(fixture(timestamp))

    def test_bad_header_or_missing_section(self):
        for text in (
            fixture().replace('description: "Supplier automation"', "description: ["),
            fixture().split("## Next action")[0],
            fixture().replace("state: waiting", "state: blocked"),
        ):
            with self.subTest(text=text), self.assertRaises(InvalidHandoff):
                parse_handoff(text)

    def test_repeated_status_is_invalid(self):
        with self.assertRaises(InvalidHandoff):
            parse_handoff(fixture() + "\n## Status\nOld status.\n")

    def test_repeated_next_action_is_invalid(self):
        with self.assertRaises(InvalidHandoff):
            parse_handoff(fixture() + "\n## Next action\nOld action.\n")

    def test_extra_history_section_is_accepted(self):
        note = parse_handoff(fixture() + "\n## History\nOld action.\n")
        self.assertEqual(note.next_action, "Maintainer to confirm the mapping.")

from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
from unittest import TestCase
from unittest.mock import patch

from github_reader import GitHubReadError, device_code, list_repositories, read_handoff
from handoff import InvalidHandoff


def result(stdout=b"", stderr=b"", code=0):
    return CompletedProcess([], code, stdout, stderr)


NOT_FOUND = result(stderr=b"gh: Not Found (HTTP 404)\n", code=1)


class GitHubReaderTests(TestCase):
    @patch("github_reader.subprocess.run")
    def test_list_includes_collaborators_and_organizations_across_pages(self, run):
        run.return_value = result(b"TeamOne/Shared\nTeamTwo/Shared\nOrg/Third\nteamone/shared\n")
        self.assertEqual(list_repositories(), ["TeamOne/Shared", "TeamTwo/Shared", "Org/Third"])
        command = run.call_args.args[0]
        self.assertIn("--paginate", command)
        self.assertTrue(command[-1].startswith("user/repos?"))
        self.assertNotIn("affiliation=owner&", command[-1])

    @patch("github_reader.subprocess.run")
    def test_owner_with_underscore_does_not_break_other_repositories(self, run):
        run.return_value = result(b"acme/app\nmona_acme/notes\n")
        self.assertEqual(list_repositories(), ["acme/app", "mona_acme/notes"])

    @patch("github_reader.subprocess.run")
    def test_a_failed_later_page_does_not_offer_partial_results(self, run):
        run.return_value = result(b"TeamOne/Shared\n", b"gh: Bad Gateway (HTTP 502)", 1)
        with self.assertRaisesRegex(GitHubReadError, "502"):
            list_repositories()

    @patch("github_reader.subprocess.run")
    def test_empty_list_and_invalid_response_are_distinct(self, run):
        run.return_value = result()
        self.assertEqual(list_repositories(), [])
        run.return_value = result(b"teamone/repo\nmalformed\n")
        with self.assertRaises(GitHubReadError):
            list_repositories()

    def test_device_code_is_extracted_only_from_the_login_prompt(self):
        self.assertEqual(device_code(b"! First copy your one-time code: ABCD-1234\n"), "ABCD-1234")
        self.assertIsNone(device_code(b"unrelated output ABCD-1234"))
        self.assertIsNone(device_code(b"! First copy your one-time code: ABCD-1234-more"))

    @patch("github_reader.subprocess.run")
    def test_packaged_reader_uses_its_own_cli(self, run):
        run.return_value = result(b"file")
        with patch("sys.frozen", True, create=True):
            self.assertEqual(read_handoff("owner", "repo"), "file")
        self.assertEqual(Path(run.call_args.args[0][0]), Path(__file__).resolve().parents[1] / "gh.exe")

    @patch("github_reader.subprocess.run")
    def test_collaborator_reads_owner_default_branch(self, run):
        content = "Urmează și ține cont de textul ”"
        for bom in (b"", b"\xef\xbb\xbf"):
            with self.subTest(bom=bom):
                run.return_value = result(bom + content.encode("utf-8"))
                self.assertEqual(read_handoff("example-owner", "sample-project"), content)
                command = run.call_args.args[0]
                self.assertEqual(command[-1], "repos/example-owner/sample-project/contents/HANDOFF.md")
                self.assertNotIn("--field", command)
                self.assertNotIn("--raw-field", command)

    @patch("github_reader.subprocess.run")
    def test_invalid_utf8_is_invalid_content(self, run):
        run.return_value = result(b"\xff")
        with self.assertRaises(InvalidHandoff):
            read_handoff("owner", "repo")

    @patch("github_reader.subprocess.run")
    def test_missing_handoff_identifies_default_branch(self, run):
        run.side_effect = [NOT_FOUND, result(b'{"default_branch":"trunk"}')]
        with self.assertRaisesRegex(GitHubReadError, r"No HANDOFF\.md on trunk.*maintainer"):
            read_handoff("owner", "repo")

    @patch("github_reader.subprocess.run")
    def test_missing_repository_identifies_access_problem(self, run):
        run.side_effect = [NOT_FOUND, NOT_FOUND]
        with self.assertRaisesRegex(GitHubReadError, "Repository not found or not accessible"):
            read_handoff("owner", "repo")

    @patch("github_reader.subprocess.run")
    def test_lookup_failure_surfaces_authentication(self, run):
        run.side_effect = [NOT_FOUND, result(stderr=b"gh: Unauthorized (HTTP 401)", code=1)]
        with self.assertRaisesRegex(GitHubReadError, "Sign in to GitHub"):
            read_handoff("owner", "repo")

    @patch("github_reader.subprocess.run", side_effect=TimeoutExpired("gh", 15))
    def test_timeout_remains_a_fetch_error(self, run):
        with self.assertRaisesRegex(GitHubReadError, "timed out"):
            read_handoff("owner", "repo")

import collections
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import recomplauncher as launcher


class CatalogIntegrity(unittest.TestCase):
    def test_every_exe_name_identifies_its_own_entry(self):
        for entry in launcher.KNOWN_RECOMPS:
            for name in entry["names"]:
                with self.subTest(name=name):
                    self.assertIs(launcher.identify_exe(f"/games/any/{name}"), entry)

    def test_no_pattern_is_shadowed_by_an_earlier_entry(self):
        for entry in launcher.KNOWN_RECOMPS:
            for pattern in entry.get("patterns", []):
                with self.subTest(pattern=pattern):
                    self.assertIs(
                        launcher.identify_exe(f"/games/{pattern}/game.exe"), entry)

    def test_exe_names_and_repos_are_unique(self):
        names = collections.Counter(n for e in launcher.KNOWN_RECOMPS for n in e["names"])
        self.assertEqual([n for n, c in names.items() if c > 1], [])
        repos = collections.Counter(e["github_repo"].lower()
                                    for e in launcher.KNOWN_RECOMPS if e["github_repo"])
        self.assertEqual([r for r, c in repos.items() if c > 1], [])

    def test_every_entry_has_the_required_fields(self):
        for entry in launcher.KNOWN_RECOMPS:
            with self.subTest(entry=entry.get("platform")):
                for field in ("names", "patterns", "title", "platform", "search",
                              "github_repo", "tags"):
                    self.assertIn(field, entry)
                self.assertTrue(entry["names"] or entry["patterns"])
                self.assertEqual(entry["names"], [n.lower() for n in entry["names"]])

    def test_catalog_does_not_point_at_moved_repositories(self):
        repos = {e["github_repo"].lower() for e in launcher.KNOWN_RECOMPS}
        self.assertEqual(repos & set(launcher.REPO_MOVES), set())


class MovedRepositories(unittest.TestCase):
    def test_saved_games_follow_a_moved_repository(self):
        game = launcher.migrate_game({"title": "MM", "github_repo": "HarbourMasters/2ship2harkinian"})
        self.assertEqual(game["github_repo"], "2ship2harkinian/2ship2harkinian")

    def test_other_repositories_are_left_alone(self):
        game = launcher.migrate_game({"title": "OoT", "github_repo": "HarbourMasters/Shipwright"})
        self.assertEqual(game["github_repo"], "HarbourMasters/Shipwright")


if __name__ == "__main__":
    unittest.main()

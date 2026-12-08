import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import recomplauncher as launcher


class _Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def game(self, folder, manifest, files=()):
        d = self.root / folder
        d.mkdir(parents=True, exist_ok=True)
        if manifest is not None:
            text = manifest if isinstance(manifest, str) else json.dumps(manifest)
            (d / "recomplauncher.json").write_text(text, encoding="utf-8")
        for f in files:
            (d / f).parent.mkdir(parents=True, exist_ok=True)
            (d / f).write_bytes(b"")
        return d


EMERALD = {
    "format": 1, "name": "Pokémon Emerald (Recompiled)",
    "start": {"program": ["EmeraldRecomp.exe", "EmeraldRecomp.AppImage", "EmeraldRecomp"],
              "args": ["--rom", "{game}"]},
}


class ReadingManifests(_Folder):
    def test_reads_name_repo_programs_and_args(self):
        d = self.game("g", {**EMERALD, "repo": "mstan/EmeraldRecomp"})
        m = launcher.read_manifest(d)
        self.assertEqual(m["name"], "Pokémon Emerald (Recompiled)")
        self.assertEqual(m["repo"], "mstan/EmeraldRecomp")
        self.assertEqual(m["programs"][0], "EmeraldRecomp.exe")

    def test_unusable_files_are_ignored(self):
        for i, bad in enumerate(("{not json", {"format": 2, "start": {"program": ["a.exe"]}},
                                 {"format": 1}, {"format": 1, "start": {"program": []}}, [])):
            with self.subTest(bad=bad):
                self.assertIsNone(launcher.read_manifest(self.game(f"bad{i}", bad)))

    def test_a_repo_that_is_not_owner_slash_name_is_dropped(self):
        d = self.game("g", {**EMERALD, "repo": "git.example.com/a/b"})
        self.assertEqual(launcher.read_manifest(d)["repo"], "")

    def test_programs_cannot_point_outside_the_folder(self):
        d = self.game("g", {"format": 1, "start": {"program": ["../../evil.exe", "ok.exe"]}})
        paths = launcher.manifest_program_paths(launcher.read_manifest(d))
        self.assertEqual([p.name for p in paths], ["ok.exe"])


class LaunchArguments(_Folder):
    def args(self, args):
        d = self.game("g", {"format": 1, "start": {"program": ["a.exe"], "args": args}})
        return launcher.manifest_launch_args(launcher.read_manifest(d)), d

    def test_flag_with_an_unknown_value_is_left_out_as_a_pair(self):
        self.assertEqual(self.args(["--rom", "{game}", "--fullscreen"])[0], ["--fullscreen"])

    def test_unknown_inputs_are_left_out(self):
        self.assertEqual(self.args(["--dump={input:game}", "--data={data}", "-v"])[0], ["-v"])

    def test_install_folder_is_filled_in(self):
        args, d = self.args(["--root={install}"])
        self.assertEqual(args, [f"--root={d}"])


class IdentifyingByManifest(_Folder):
    def test_unknown_project_is_identified_by_its_manifest(self):
        d = self.game("Whatever", {"format": 1, "name": "Cool Recomp", "repo": "me/cool",
                                   "start": {"program": ["cool.exe"]}}, ["cool.exe"])
        match = launcher.identify_exe(str(d / "cool.exe"))
        self.assertEqual((match["title"], match["github_repo"]), ("Cool Recomp", "me/cool"))
        self.assertTrue(match["from_manifest"])

    def test_catalog_entry_with_the_same_repo_wins_and_gets_the_args(self):
        d = self.game("x", {**EMERALD, "repo": "mstan/EmeraldRecomp",
                            "start": {"program": ["EmeraldRecomp.exe"], "args": ["--rom", "{game}", "-w"]}},
                      ["EmeraldRecomp.exe"])
        match = launcher.identify_exe(str(d / "EmeraldRecomp.exe"))
        self.assertEqual(match["title"], "Pokémon Emerald")
        self.assertEqual(match["launch_args"], ["-w"])
        self.assertNotIn("launch_args", next(e for e in launcher.KNOWN_RECOMPS
                                             if e["github_repo"] == "mstan/EmeraldRecomp"))

    def test_manifest_settles_a_shared_exe_name(self):
        # Mega Man 64's build may be named like Majora's Mask's
        d = self.game("mm64", {"format": 1, "repo": "MegaMan64Recomp/MegaMan64Recompiled",
                               "start": {"program": ["Zelda64Recompiled.exe"]}},
                      ["Zelda64Recompiled.exe"])
        self.assertEqual(launcher.identify_exe(str(d / "Zelda64Recompiled.exe"))["title"],
                         "Mega Man 64")

    def test_program_in_a_subfolder_finds_the_manifest_above_it(self):
        d = self.game("sw", {"format": 1, "name": "Sub", "start": {"program": ["build/sub.exe"]}},
                      ["build/sub.exe"])
        self.assertEqual(launcher.identify_exe(str(d / "build" / "sub.exe"))["title"], "Sub")

    def test_an_exe_the_manifest_does_not_list_falls_back_to_the_catalog(self):
        d = self.game("oot", {"format": 1, "name": "Other", "start": {"program": ["other.exe"]}},
                      ["soh.exe", "other.exe"])
        self.assertEqual(launcher.identify_exe(str(d / "soh.exe"))["platform"],
                         "Ship of Harkinian")


class ScanningWithManifests(_Folder):
    def test_only_the_manifest_program_is_listed_from_its_folder(self):
        self.game("g", {**EMERALD}, ["EmeraldRecomp.exe", "crashpad_handler.exe",
                                     "tools/extract.exe", "EmeraldRecomp.AppImage"])
        self.game("plain", None, ["soh.exe"])
        found = [p.name for p in launcher.find_game_executables(self.root, "win32")]
        self.assertEqual(found, ["EmeraldRecomp.exe", "soh.exe"])

    def test_linux_prefers_a_non_exe_program(self):
        self.game("g", {**EMERALD}, ["EmeraldRecomp.exe", "EmeraldRecomp.AppImage"])
        found = [p.name for p in launcher.find_game_executables(self.root, "linux")]
        self.assertEqual(found, ["EmeraldRecomp.AppImage"])

    def test_manifest_whose_programs_are_missing_does_not_hide_the_folder(self):
        self.game("g", {"format": 1, "start": {"program": ["gone.exe"]}}, ["soh.exe"])
        found = [p.name for p in launcher.find_game_executables(self.root, "win32")]
        self.assertEqual(found, ["soh.exe"])


if __name__ == "__main__":
    unittest.main()

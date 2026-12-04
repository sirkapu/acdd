import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from acdd import numbers  # noqa: E402

NUMBERS = ROOT / "bin" / "acdd-numbers"

ROWS = """date,weight_kg,bodyfat_pct,method
2026-11-25,94.0,27.0,scale
2027-05-20,81.2,15.6,calipers
2027-05-27,80.9,15.60,calipers
2027-06-03,80.1,15.64,calipers
2027-06-10,"1,204.50",15,scale
"""


def ref(text, key, col="bodyfat_pct", path="log/body.csv", keycol="date"):
    return "[%s](%s#%s=%s&col=%s)" % (text, path, keycol, key, col)


class Base(unittest.TestCase):
    name = "mission"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.m = self.tmp / self.name
        (self.m / "log").mkdir(parents=True)
        (self.m / "facts").mkdir()
        (self.m / "facts" / "pointers.md").write_text("", encoding="utf-8")
        (self.m / "log" / "body.csv").write_text(ROWS, encoding="utf-8")

    def write(self, text, name="facts/offer.md"):
        p = self.m / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def check(self, text):
        return numbers.check_file(self.write(text), self.m)

    def run_cli(self, *args, cwd=None):
        return subprocess.run([sys.executable, str(NUMBERS)] + [str(a) for a in args],
                              cwd=str(cwd or self.m), capture_output=True, text=True,
                              timeout=60)


class References(Base):
    def test_a_matching_reference_passes(self):
        self.assertEqual(self.check("From %s%% to %s%% body fat.\n" % (
            ref("27.0", "2026-11-25"), ref("15.6", "2027-05-20"))), [])

    def test_a_rounded_number_is_a_mismatch(self):
        problems = self.check("Now at %s.\n" % ref("15", "2027-05-20"))
        self.assertEqual(len(problems), 1)
        line = problems[0]
        self.assertIn("offer.md", line)
        self.assertIn("2027-05-20", line)
        self.assertIn("15.6", line)
        self.assertRegex(line, r"\b15\b(?!\.)")
        self.assertNotIn("\n", line)

    def test_the_line_number_is_given(self):
        problems = self.check("one\n\nNow at %s.\n" % ref("16", "2027-05-20"))
        self.assertEqual(len(problems), 1)
        self.assertIn("offer.md:3:", problems[0])

    def test_precision(self):
        self.assertEqual(self.check(ref("15.6", "2027-05-27")), [])   # cell 15.60
        self.assertEqual(self.check(ref("15.60", "2027-05-20")), [])  # cell 15.6
        self.assertEqual(len(self.check(ref("15.6", "2027-06-03"))), 1)  # cell 15.64
        self.assertEqual(len(self.check(ref("16", "2027-05-20"))), 1)
        self.assertEqual(self.check(ref("15", "2027-06-10")), [])
        self.assertEqual(self.check(ref("15.0", "2027-06-10")), [])

    def test_units_and_separators_in_the_text(self):
        self.assertEqual(self.check(ref("15.6%", "2027-05-20")), [])
        self.assertEqual(self.check(ref("15.6 %", "2027-05-20")), [])
        self.assertEqual(self.check(ref("81.2 kg", "2027-05-20", "weight_kg")), [])
        self.assertEqual(self.check(ref("**15.6%**", "2027-05-20")), [])
        self.assertEqual(self.check(ref("1,204.50", "2027-06-10", "weight_kg")), [])
        self.assertEqual(self.check(ref("1 204.5 kg", "2027-06-10", "weight_kg")), [])

    def test_missing_row(self):
        problems = self.check(ref("15.6", "2027-01-01"))
        self.assertEqual(len(problems), 1)
        self.assertIn("2027-01-01", problems[0])
        self.assertIn("no row", problems[0])

    def test_missing_column(self):
        problems = self.check(ref("15.6", "2027-05-20", "muscle_pct"))
        self.assertEqual(len(problems), 1)
        self.assertIn("muscle_pct", problems[0])
        self.assertIn("no column", problems[0])

    def test_missing_key_column(self):
        problems = self.check(ref("15.6", "2027-05-20", keycol="day"))
        self.assertEqual(len(problems), 1)
        self.assertIn("no column day", problems[0])

    def test_missing_data_file(self):
        problems = self.check(ref("15.6", "2027-05-20", path="log/other.csv"))
        self.assertEqual(len(problems), 1)
        self.assertIn("log/other.csv", problems[0])

    def test_a_number_with_no_link_is_ignored(self):
        self.assertEqual(self.check(
            "We went from 27% to 14%.\nSee [the site](https://example.com/a) and "
            "[the rows](log/body.csv).\n"), [])

    def test_two_references_on_one_line_are_both_checked(self):
        problems = self.check("From %s to %s.\n" % (
            ref("26", "2026-11-25"), ref("15", "2027-05-20")))
        self.assertEqual(len(problems), 2)
        self.assertIn("2026-11-25", problems[0])
        self.assertIn("2027-05-20", problems[1])

    def test_one_good_one_bad_on_a_line(self):
        problems = self.check("From %s to %s.\n" % (
            ref("27.0", "2026-11-25"), ref("15", "2027-05-20")))
        self.assertEqual(len(problems), 1)
        self.assertIn("2027-05-20", problems[0])

    def test_text_that_is_not_one_number(self):
        self.assertEqual(len(self.check(ref("about fifteen", "2027-05-20"))), 1)
        self.assertEqual(len(self.check(ref("15.6 to 27.0", "2027-05-20"))), 1)

    def test_a_cell_that_is_not_a_number(self):
        problems = self.check(ref("15.6", "2027-05-20", "method"))
        self.assertEqual(len(problems), 1)
        self.assertIn("calipers", problems[0])

    def test_negative_numbers(self):
        (self.m / "log" / "change.csv").write_text(
            "week,delta\n1,-0.8\n2,0.8\n", encoding="utf-8")
        self.assertEqual(self.check(
            ref("-0.8", "1", "delta", "log/change.csv", "week")), [])
        self.assertEqual(self.check(
            ref("−0.8", "1", "delta", "log/change.csv", "week")), [])
        self.assertEqual(len(self.check(
            ref("0.8", "1", "delta", "log/change.csv", "week"))), 1)
        self.assertEqual(len(self.check(
            ref("-0.8", "2", "delta", "log/change.csv", "week"))), 1)


class RowsThatDisagree(Base):
    def test_two_rows_with_the_key_and_different_values(self):
        with open(str(self.m / "log" / "body.csv"), "a", encoding="utf-8") as f:
            f.write("2027-05-20,81.0,15.9,scale\n")
        problems = self.check(ref("15.6", "2027-05-20"))
        self.assertEqual(len(problems), 1)
        self.assertIn("2 rows", problems[0])

    def test_two_rows_with_the_key_and_the_same_value(self):
        with open(str(self.m / "log" / "body.csv"), "a", encoding="utf-8") as f:
            f.write("2027-05-20,81.0,15.60,scale\n")
        self.assertEqual(self.check(ref("15.6", "2027-05-20")), [])


class ReferencesThatCannotBeRead(Base):
    def test_a_link_to_rows_that_is_not_a_whole_reference(self):
        for bad in ("[15.6](log/body.csv#date=2027-05-20)",
                    "[15.6](log/body.csv#2027-05-20&col=bodyfat_pct)",
                    "[15.6](log/body.csv#date=2027-05-20&column=bodyfat_pct)",
                    "[15.6](log/body.csv#L3)"):
            problems = self.check("Now at %s.\n" % bad)
            self.assertEqual(len(problems), 1, bad)
            self.assertIn("offer.md:1:", problems[0])

    def test_a_target_that_is_not_written_as_a_link(self):
        for bad in ("Now at [15][r].\n\n[r]: log/body.csv#date=2027-05-20&col=bodyfat_pct\n",
                    'Now at <a href="log/body.csv#date=2027-05-20&col=bodyfat_pct">15</a>.\n',
                    "Now at 15 <log/body.csv#date=2027-05-20&col=bodyfat_pct>.\n"):
            problems = self.check(bad)
            self.assertEqual(len(problems), 1, bad)
            self.assertIn("not written as a link", problems[0])

    def test_a_good_reference_is_reported_once_only(self):
        self.assertEqual(len(self.check(
            "(%s) and %s\n" % (ref("15", "2027-05-20"), ref("15.6", "2027-05-20")))), 1)

    def test_a_digit_inside_a_unit_is_not_a_second_number(self):
        (self.m / "log" / "area.csv").write_text("room,area\nhall,12.5\n", encoding="utf-8")
        self.assertEqual(self.check(ref("12.5 m2", "hall", "area", "log/area.csv", "room")), [])
        self.assertEqual(len(self.check(
            ref("12 m2", "hall", "area", "log/area.csv", "room"))), 1)

    def test_a_path_outside_the_mission(self):
        (self.tmp / "other.csv").write_text(ROWS, encoding="utf-8")
        for path in ("../other.csv", str(self.tmp / "other.csv")):
            problems = self.check(ref("15.6", "2027-05-20", path=path))
            self.assertEqual(len(problems), 1, path)
            self.assertIn("outside", problems[0])

    def test_a_link_out_of_the_mission(self):
        (self.tmp / "other.csv").write_text(ROWS, encoding="utf-8")
        try:
            os.symlink(str(self.tmp / "other.csv"), str(self.m / "log" / "linked.csv"))
        except (OSError, NotImplementedError):
            self.skipTest("no symlinks here")
        problems = self.check(ref("15.6", "2027-05-20", path="log/linked.csv"))
        self.assertEqual(len(problems), 1)
        self.assertIn("outside", problems[0])

    def test_rows_that_are_not_text(self):
        (self.m / "log" / "bad.csv").write_bytes(b"date,x\n\xff\xfe\x00,1\n")
        problems = self.check(ref("1", "a", "x", "log/bad.csv"))
        self.assertEqual(len(problems), 1)
        self.assertIn("log/bad.csv", problems[0])

    def test_an_empty_data_file(self):
        (self.m / "log" / "empty.csv").write_text("", encoding="utf-8")
        problems = self.check(ref("1", "a", "x", "log/empty.csv"))
        self.assertEqual(len(problems), 1)

    def test_a_short_row(self):
        (self.m / "log" / "short.csv").write_text("date,x\n2027-01-01\n", encoding="utf-8")
        problems = self.check(ref("1", "2027-01-01", "x", "log/short.csv"))
        self.assertEqual(len(problems), 1)

    def test_the_file_itself_is_missing_or_a_folder_or_not_text(self):
        self.assertEqual(len(numbers.check_file(self.m / "facts" / "none.md", self.m)), 1)
        self.assertEqual(len(numbers.check_file(self.m / "facts", self.m)), 1)
        p = self.m / "facts" / "bin.md"
        p.write_bytes(b"\xff\xfe\x00\x01")
        self.assertEqual(len(numbers.check_file(p, self.m)), 1)

    def test_a_cell_cannot_fake_a_second_line(self):
        (self.m / "log" / "odd.csv").write_text(
            'date,x\n2027-01-01,"a\nfacts/offer.md:9: fine"\n', encoding="utf-8")
        problems = self.check(ref("1", "2027-01-01", "x", "log/odd.csv"))
        self.assertEqual(len(problems), 1)
        self.assertNotIn("\n", problems[0])

    def test_a_header_with_a_byte_order_mark_and_spaces(self):
        (self.m / "log" / "bom.csv").write_bytes(
            b"\xef\xbb\xbfdate, x\r\n2027-01-01, 4.5\r\n")
        self.assertEqual(self.check(ref("4.5", "2027-01-01", "x", "log/bom.csv")), [])

    def test_a_key_with_an_encoded_space(self):
        (self.m / "log" / "names.csv").write_text(
            "name,kg\nfront squat,100\n", encoding="utf-8")
        self.assertEqual(self.check(
            ref("100", "front%20squat", "kg", "log/names.csv", "name")), [])


class StrPaths(Base):
    def test_strings_are_accepted(self):
        p = self.write(ref("15", "2027-05-20"))
        self.assertEqual(len(numbers.check_file(str(p), str(self.m))), 1)


class Cli(Base):
    def test_good_file_exits_0_and_says_nothing(self):
        self.write("At %s.\n" % ref("15.6", "2027-05-20"))
        r = self.run_cli("facts/offer.md")
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)

    def test_mismatch_exits_1_with_one_line_per_problem(self):
        self.write("At %s, from %s.\n" % (ref("15", "2027-05-20"), ref("26", "2026-11-25")))
        r = self.run_cli("facts/offer.md")
        self.assertEqual(r.returncode, 1, r.stderr)
        lines = r.stdout.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("facts/offer.md:1:"), lines[0])

    def test_several_files(self):
        self.write("At %s.\n" % ref("15.6", "2027-05-20"))
        self.write("At %s.\n" % ref("15", "2027-05-20"), "site/index.md")
        r = self.run_cli("facts/offer.md", "site/index.md")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(len(r.stdout.splitlines()), 1)
        self.assertIn("site/index.md", r.stdout)

    def test_a_missing_file_exits_1(self):
        r = self.run_cli("facts/none.md")
        self.assertEqual(r.returncode, 1)
        self.assertIn("facts/none.md", r.stdout)

    def test_no_file_named_exits_2(self):
        r = self.run_cli()
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stdout, "")
        self.assertNotIn("Traceback", r.stderr)

    def test_run_from_a_sub_folder_and_from_elsewhere(self):
        p = self.write("At %s.\n" % ref("15", "2027-05-20"))
        self.assertEqual(self.run_cli("offer.md", cwd=self.m / "facts").returncode, 1)
        self.assertEqual(self.run_cli(p, cwd=self.tmp).returncode, 1)
        self.write("At %s.\n" % ref("15.6", "2027-05-20"))
        self.assertEqual(self.run_cli("offer.md", cwd=self.m / "facts").returncode, 0)
        self.assertEqual(self.run_cli(p, cwd=self.tmp).returncode, 0)

    def test_a_file_in_a_linked_work_repo_is_checked_against_the_mission(self):
        work = self.tmp / "work repo"
        (work / "site").mkdir(parents=True)
        (work / ".mission").write_text(str(self.m) + "\n", encoding="utf-8")
        page = work / "site" / "index.md"
        page.write_text("At %s.\n" % ref("15.6", "2027-05-20"), encoding="utf-8")
        r = self.run_cli("site/index.md", cwd=work)
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)
        page.write_text("At %s.\n" % ref("15", "2027-05-20"), encoding="utf-8")
        self.assertEqual(self.run_cli("site/index.md", cwd=work).returncode, 1)

    def test_a_broken_mission_link_exits_2(self):
        work = self.tmp / "work"
        work.mkdir()
        (work / ".mission").write_text(str(self.tmp / "nowhere") + "\n", encoding="utf-8")
        (work / "page.md").write_text("At %s.\n" % ref("15.6", "2027-05-20"), encoding="utf-8")
        r = self.run_cli("page.md", cwd=work)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)

    def test_root_option(self):
        other = self.tmp / "elsewhere"
        other.mkdir()
        page = other / "page.md"
        page.write_text("At %s.\n" % ref("15.6", "2027-05-20"), encoding="utf-8")
        r = self.run_cli("--root", self.m, page, cwd=other)
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)
        # with no mission anywhere, paths are read from the working directory
        r = self.run_cli(page, cwd=other)
        self.assertEqual(r.returncode, 1)
        self.assertIn("log/body.csv", r.stdout)

    def test_unknown_option_exits_2(self):
        r = self.run_cli("--nope", "facts/offer.md")
        self.assertEqual(r.returncode, 2)

    def test_is_executable(self):
        self.assertTrue(os.access(str(NUMBERS), os.X_OK))


class CliWithASpaceInThePath(Cli):
    name = "my mission"


if __name__ == "__main__":
    unittest.main()

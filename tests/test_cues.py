import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.cues import build


ROOT = Path(__file__).resolve().parents[1]


def convert(*rows):
    table = io.StringIO("\n".join(["版本,开始,结束,意见", *rows]))
    return build(table, "cut2", "00:00:18.500")


def cli(example, out):
    return subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts/cues.py"),
         str(ROOT / "examples" / example), "--version", "cut2",
         "--duration", "00:00:18.500", "--out", str(out)],
        capture_output=True,
        timeout=15,
    )


class CueTests(unittest.TestCase):
    def test_exact_milliseconds_adjacency_and_sort(self):
        self.assertEqual(
            convert("cut2,00:00:01.01,00:00:18.5,乙", "cut2,00:00:00.001,00:00:01.010,甲"),
            "1\n00:00:00,001 --> 00:00:01,010\n[cut2 #3] 甲\n\n"
            "2\n00:00:01,010 --> 00:00:18,500\n[cut2 #2] 乙\n",
        )

    def test_overlap_even_when_nested(self):
        with self.assertRaises(ValueError) as caught:
            convert("cut2,00:00:01,00:00:10,甲", "cut2,00:00:02,00:00:03,乙",
                    "cut2,00:00:08,00:00:11,丙")
        self.assertEqual(str(caught.exception).count("重叠"), 2)

    def test_reject_bad_ranges(self):
        for start, end in [("00:00:02", "00:00:02"), ("00:00:12", "00:00:11"),
                           ("00:00:01", "00:00:18.501"), ("00:00:00", "00:00:60"),
                           ("00:00:01.0001", "00:00:11"), ("00:00:00:15", "00:00:11")]:
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                convert(f"cut2,{start},{end},检查")

    def test_reject_old_edit(self):
        with self.assertRaisesRegex(ValueError, "版本"):
            convert("cut1,00:00:01,00:00:03,旧版")

    def test_empty_or_markup(self):
        with self.assertRaises(ValueError):
            convert()
        for note in ["", "   ", "第一行\n第二行", "<i>标题</i>", "{\\an8}位置", "a\\Nb"]:
            with self.subTest(note=note), self.assertRaises(ValueError):
                convert(f'cut2,00:00:02,00:00:04,"{note}"')

    def test_example_writes_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "review.srt"
            self.assertEqual(cli("cut2.csv", output).returncode, 0)
            text = output.read_bytes().decode("utf-8")
            self.assertEqual(text.count(" --> "), 3)
            self.assertIn("\r\n[cut2 #3] 看左上角", text)
            output.write_bytes(b"saved")
            self.assertEqual(cli("cut2.csv", output).returncode, 2)
            self.assertEqual(output.read_bytes(), b"saved")

    def test_invalid_example_leaves_no_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "review.srt"
            self.assertEqual(cli("mixed.csv", output).returncode, 2)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()

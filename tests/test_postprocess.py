from __future__ import annotations

import unittest

from fusha_dictation import postprocess as pp

CFG = {"normalize_punctuation": True, "drop_hallucinations": True, "collapse_repetitions": True}


class TestPostprocess(unittest.TestCase):
    def test_arabic_punctuation(self):
        self.assertEqual(pp.process("نعم, سأفعل ذلك ?", CFG), "نعم، سأفعل ذلك؟")

    def test_mixed_arabic_and_english_punctuation(self):
        self.assertEqual(pp.process("هل تستخدم Python?", CFG), "هل تستخدم Python؟")
        self.assertEqual(pp.process("Hello, world?", CFG), "Hello, world?")

    def test_space_before_punctuation_removed(self):
        self.assertEqual(pp.process("هل أنت هنا ؟", CFG), "هل أنت هنا؟")

    def test_space_after_arabic_comma(self):
        self.assertEqual(pp.process("نعم،سأفعل", CFG), "نعم، سأفعل")

    def test_hallucination_dropped(self):
        self.assertEqual(pp.process("ترجمة نانسي قنقر", CFG), "")
        self.assertEqual(pp.process("شكراً للمشاهدة.", CFG), "")

    def test_normal_text_kept(self):
        self.assertEqual(pp.process("شكراً لك على مساعدتك.", CFG), "شكراً لك على مساعدتك.")

    def test_collapse_repetitions(self):
        self.assertEqual(pp.process("نعم نعم نعم نعم سأذهب", CFG), "نعم سأذهب")
        self.assertEqual(pp.process("أهلاً جداً جداً", CFG), "أهلاً جداً جداً")

    def test_spoken_punctuation(self):
        cfg = {**CFG, "spoken_punctuation": True}
        self.assertEqual(pp.process("كيف حالك علامة استفهام", cfg), "كيف حالك؟")
        self.assertEqual(pp.process("أنا هنا فاصلة وأنت هناك", cfg), "أنا هنا، وأنت هناك")
        self.assertEqual(pp.process("السطر الأول سطر جديد السطر الثاني", cfg), "السطر الأول\nالسطر الثاني")

    def test_custom_replacements(self):
        cfg = {**CFG, "custom_replacements": {"ايش": "ماذا"}}
        self.assertEqual(pp.process("ايش تريد", cfg), "ماذا تريد")

    def test_digits_and_diacritics(self):
        self.assertEqual(pp.process("١٢٣", {**CFG, "digits": "western"}), "123")
        self.assertEqual(pp.process("123", {**CFG, "digits": "eastern"}), "١٢٣")
        self.assertEqual(pp.process("كَتَبَ", {**CFG, "strip_diacritics": True}), "كتب")


if __name__ == "__main__":
    unittest.main()

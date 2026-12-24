"""
Kiểm thử phần không cần giao diện của gui/markdown_view.py: đổi LaTeX sang chữ Unicode,
chuẩn hóa dấu công thức, tính độ rộng hiển thị (cho bảng).
Phần vẽ vào widget Text được kiểm thử trong tests/test_gui_smoke.py (MarkdownRendererTests).

Chạy:  python -m unittest tests.test_markdown_view -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

# pylint: disable=wrong-import-position
from gui.markdown_view import display_width, latex_to_text, normalize_math_delimiters


class LatexToTextTests(unittest.TestCase):
    def test_common_cases(self):
        cases = {
            r"\frac{a+b}{2}": "(a+b)/2",
            r"\frac{1}{2}": "1/2",
            r"x^2 + y_1": "x² + y₁",
            r"\alpha \beta \pi": "α β π",
            r"\sqrt{2}": "√2",
            r"\sqrt{x^2+1}": "√(x²+1)",
            r"\sqrt[3]{8}": "∛8",
            r"a \le b \ne c \times d": "a ≤ b ≠ c × d",
            r"\sum_{i=1}^{n} i": "∑ᵢ₌₁ⁿ i",
            r"\text{tốc độ} = 5": "tốc độ = 5",
            r"\binom{n}{k}": "C(n, k)",
        }
        for src, expected in cases.items():
            with self.subTest(src=src):
                self.assertEqual(latex_to_text(src), expected)

    def test_unknown_command_does_not_crash(self):
        self.assertIn("x", latex_to_text(r"\khonglenh{x} + x"))

    def test_superscript_fallback(self):
        # Chữ không có dạng chỉ số trên Unicode -> dùng ^(...)
        self.assertEqual(latex_to_text(r"e^{qy}"), "e^(qy)")


class HelperTests(unittest.TestCase):
    def test_normalize_math_delimiters_skips_code(self):
        text = r"Công thức \(x\) và \[y\] nhưng `\(giữ\)`"
        self.assertEqual(normalize_math_delimiters(text), r"Công thức $x$ và $$y$$ nhưng `\(giữ\)`")

    def test_display_width(self):
        self.assertEqual(display_width("abc"), 3)
        self.assertEqual(display_width("Việt"), 4)       # chữ có dấu vẫn rộng 1
        self.assertEqual(display_width("中文"), 4)        # chữ CJK rộng 2


if __name__ == "__main__":
    unittest.main()

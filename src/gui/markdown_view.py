"""
Hiển thị Markdown (câu trả lời của Chatbot) trong widget Text của Tk, KHÔNG để lộ ký tự
định dạng như **, ##, ```, $...$.

Hỗ trợ:
    - Tiêu đề (#, ##...), **đậm**, *nghiêng*, ***đậm nghiêng***, ~~gạch~~, `code`
    - Danh sách gạch đầu dòng / đánh số, lồng nhiều cấp
    - Khối code ```python ... ``` (phông đơn cách, nền riêng, nhãn ngôn ngữ)
    - Bảng | a | b | -> bảng kẻ khung, căn cột theo độ rộng chữ (kể cả chữ CJK)
    - Trích dẫn (> ...), đường kẻ ngang (---), liên kết [chữ](url) bấm được (chỉ http/https)
    - Công thức LaTeX $...$, $$...$$, \\(...\\), \\[...\\] -> ký hiệu Unicode
      (\\frac{a}{b} -> a/b, x^2 -> x², \\alpha -> α, \\sum -> ∑, \\sqrt{x} -> √x ...)
    - Số trích nguồn [1], [2] được tô màu

Cách dùng (luồng giao diện):
    renderer = MarkdownRenderer(text_widget)   # tk.Text (CTkTextbox thì truyền ._textbox)
    renderer.render("**Xin chào**")            # chèn vào cuối widget
    renderer.apply_style(scaling=1.25, mode="dark")   # khi đổi DPI / chế độ sáng tối
    renderer.truncate("moc")                   # xóa từ mốc tới cuối (vẽ lại câu trả lời đang stream)
    renderer.action("Sao chép", ham)           # chữ bấm được ngay trong khung
    renderer.clear()                           # xóa hết, kể cả tag của liên kết/nút

Không dùng phông theo "point" của CustomTkinter vì tag của Text không tự co giãn;
cỡ chữ tính bằng điểm ảnh (cỡ âm) theo tỉ lệ DPI, giống gui.theme.table_font().
"""
from __future__ import annotations

import logging
import re
import unicodedata
import webbrowser
from dataclasses import dataclass, replace
from typing import Callable, Dict, List, Optional, Tuple

from markdown_it import MarkdownIt
from mdit_py_plugins.dollarmath import dollarmath_plugin

logger = logging.getLogger(__name__)

SANS_FAMILY = "Segoe UI"        # phông chữ thường (đủ dấu tiếng Việt trên Windows)
MONO_FAMILY = "Consolas"        # code, bảng
MATH_FAMILY = "Cambria"         # công thức ("Cambria Math" có chiều cao dòng quá lớn)
BASE_PIXELS = 14                # cỡ chữ ở tỉ lệ 100%
INDENT_PIXELS = 20              # thụt lề mỗi cấp danh sách / trích dẫn
BULLETS = "•◦▪"

PALETTE = {
    "light": {"muted": "#6b7280", "code_bg": "#eef0f3", "code_fg": "#1f2937", "link": "#1a73e8",
              "math": "#6d28d9", "cite": "#2563eb", "quote": "#4b5563", "border": "#9ca3af",
              "user": "#2980b9", "warn": "#c0392b", "heading": "#111827", "bot": "#0f766e",
              "bubble": "#dcebf9"},
    "dark": {"muted": "#9ca3af", "code_bg": "#2b2d31", "code_fg": "#e5e7eb", "link": "#8ab4f8",
             "math": "#c4b5fd", "cite": "#93c5fd", "quote": "#cbd5e1", "border": "#6b7280",
             "user": "#5dade2", "warn": "#f1948a", "heading": "#f9fafb", "bot": "#5eead4",
             "bubble": "#24394d"},
}

_CITE = re.compile(r"\[\d+(?:\s*[,–-]\s*\d+)*\]")


# =========================================================================== #
# LaTeX -> chữ Unicode (đủ dùng cho công thức thường gặp trong câu trả lời)
# =========================================================================== #
_SYMBOLS = {
    # chữ Hy Lạp
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ",
    "eta": "η", "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν",
    "xi": "ξ", "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "upsilon": "υ", "phi": "φ", "varphi": "φ",
    "chi": "χ", "psi": "ψ", "omega": "ω", "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ",
    "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    # phép toán, quan hệ
    "times": "×", "cdot": "·", "div": "÷", "pm": "±", "mp": "∓", "ast": "∗", "star": "⋆", "circ": "∘",
    "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "neq": "≠", "ne": "≠", "approx": "≈", "equiv": "≡",
    "sim": "∼", "simeq": "≃", "cong": "≅", "propto": "∝", "ll": "≪", "gg": "≫",
    "infty": "∞", "partial": "∂", "nabla": "∇", "forall": "∀", "exists": "∃", "neg": "¬", "lnot": "¬",
    "land": "∧", "wedge": "∧", "lor": "∨", "vee": "∨", "in": "∈", "notin": "∉", "ni": "∋",
    "subset": "⊂", "subseteq": "⊆", "supset": "⊃", "supseteq": "⊇", "cup": "∪", "cap": "∩",
    "emptyset": "∅", "varnothing": "∅", "setminus": "∖",
    "sum": "∑", "prod": "∏", "coprod": "∐", "int": "∫", "iint": "∬", "iiint": "∭", "oint": "∮",
    "rightarrow": "→", "to": "→", "leftarrow": "←", "gets": "←", "Rightarrow": "⇒", "implies": "⇒",
    "Leftarrow": "⇐", "Leftrightarrow": "⇔", "iff": "⇔", "leftrightarrow": "↔", "mapsto": "↦",
    "uparrow": "↑", "downarrow": "↓", "longrightarrow": "⟶", "Longrightarrow": "⟹",
    "ldots": "…", "dots": "…", "cdots": "⋯", "vdots": "⋮", "ddots": "⋱",
    "degree": "°", "angle": "∠", "perp": "⊥", "parallel": "∥", "mid": "∣", "triangle": "△",
    "lfloor": "⌊", "rfloor": "⌋", "lceil": "⌈", "rceil": "⌉", "langle": "⟨", "rangle": "⟩",
    "prime": "′", "hbar": "ℏ", "ell": "ℓ", "Re": "ℜ", "Im": "ℑ", "aleph": "ℵ", "therefore": "∴",
    "because": "∵", "checkmark": "✓",
    # ký tự thoát
    "{": "{", "}": "}", "%": "%", "$": "$", "&": "&", "#": "#", "_": "_", "|": "‖",
    # khoảng trắng
    ",": " ", ";": " ", ":": " ", "!": "", " ": " ", "quad": "  ", "qquad": "    ",
}
_FUNCTIONS = {"sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh",
              "log", "ln", "lg", "exp", "lim", "max", "min", "sup", "inf", "det", "gcd", "deg", "dim", "arg", "mod"}
_TEXT_COMMANDS = {"text", "textrm", "textbf", "textit", "mathrm", "mathbf", "mathit", "mathsf", "mathtt",
                  "operatorname", "mbox", "boldsymbol", "mathbb", "mathcal", "displaystyle", "textstyle"}
_ACCENTS = {"bar": "\u0305", "overline": "\u0305", "hat": "\u0302", "widehat": "\u0302", "tilde": "\u0303",
            "widetilde": "\u0303", "vec": "\u20d7", "dot": "\u0307", "ddot": "\u0308", "underline": "\u0332"}
_SUP = dict(zip("0123456789+-=()niabcdefghjklmoprstuvwxyzABDEGHIJKLMNOPRTUVW",
                "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱᵃᵇᶜᵈᵉᶠᵍʰʲᵏˡᵐᵒᵖʳˢᵗᵘᵛʷˣʸᶻᴬᴮᴰᴱᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾᴿᵀᵁⱽᵂ"))
_SUB = dict(zip("0123456789+-=()aehijklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ"))
_SUP["*"] = "*"
_SUP["′"] = "′"


def _script(text: str, table: Dict[str, str], marker: str) -> str:
    """Đổi chuỗi sang chỉ số trên/dưới Unicode; ký tự nào không có thì dùng ^(...) / _(...)."""
    text = text.strip()
    if text and all(c in table for c in text):
        return "".join(table[c] for c in text)
    return f"{marker}{text}" if len(text) == 1 else f"{marker}({text})"


def _wrap(text: str) -> str:
    """Thêm ngoặc khi biểu thức nhiều thành phần: a+b -> (a+b); 2 hay x giữ nguyên."""
    text = text.strip()
    if len(text) <= 1 or re.fullmatch(r"[\w.]+|\(.*\)", text):
        return text
    return f"({text})"


class _LatexParser:
    def __init__(self, src: str):
        self.s = src
        self.i = 0

    def parse(self, end: Optional[str] = None) -> str:
        out: List[str] = []
        s = self.s
        while self.i < len(s):
            c = s[self.i]
            if end and c == end:
                self.i += 1
                return "".join(out)
            self.i += 1
            if c == "\\":
                out.append(self._command())
            elif c == "{":
                out.append(self.parse("}"))
            elif c == "}":
                continue
            elif c == "^":
                out.append(_script(self._argument(), _SUP, "^"))
            elif c == "_":
                out.append(_script(self._argument(), _SUB, "_"))
            elif c == "&":
                out.append("  ")
            elif c == "~":
                out.append(" ")
            elif c in "\r\n\t":
                out.append(" ")
            else:
                out.append(c)
        return "".join(out)

    def _name(self) -> str:
        s = self.s
        if self.i >= len(s):
            return ""
        start = self.i
        if s[self.i].isalpha():
            while self.i < len(s) and s[self.i].isalpha():
                self.i += 1
        else:
            self.i += 1
        return s[start:self.i]

    def _skip_spaces(self) -> None:
        while self.i < len(self.s) and self.s[self.i] == " ":
            self.i += 1

    def _argument(self) -> str:
        """Một đối số: {nhóm}, \\lệnh, hoặc một ký tự."""
        self._skip_spaces()
        if self.i >= len(self.s):
            return ""
        c = self.s[self.i]
        self.i += 1
        if c == "{":
            return self.parse("}")
        if c == "\\":
            return self._command()
        return c

    def _optional(self) -> Optional[str]:
        self._skip_spaces()
        if self.i < len(self.s) and self.s[self.i] == "[":
            self.i += 1
            return self.parse("]")
        return None

    def _command(self) -> str:
        name = self._name()
        if name == "\\":                       # \\ = xuống dòng trong ma trận/cases
            return "; "
        if name in ("frac", "dfrac", "tfrac", "cfrac"):
            num, den = self._argument(), self._argument()
            return f"{_wrap(num)}/{_wrap(den)}"
        if name == "binom":
            n, k = self._argument(), self._argument()
            return f"C({n.strip()}, {k.strip()})"
        if name == "sqrt":
            degree = self._optional()
            body = self._argument().strip()
            # √2, √x, √10 giữ nguyên; còn lại thêm ngoặc để khỏi đọc nhầm: √(x²) chứ không phải √x²
            if not (len(body) <= 1 or body.isdigit() or re.fullmatch(r"\(.*\)", body)):
                body = f"({body})"
            root = {"3": "∛", "4": "∜"}.get((degree or "").strip(), "√")
            prefix = _script(degree, _SUP, "^") if degree and root == "√" else ""
            return f"{prefix}{root}{body}"
        if name in _ACCENTS:
            body = self._argument()
            return "".join(ch + _ACCENTS[name] for ch in body) if len(body) <= 3 else body
        if name in _TEXT_COMMANDS:
            return self._argument()
        if name in ("left", "right", "big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr"):
            self._skip_spaces()
            if self.i < len(self.s) and self.s[self.i] == ".":    # \left. = không có ngoặc
                self.i += 1
                return ""
            return ""                                            # ngoặc phía sau giữ nguyên
        if name in ("begin", "end"):
            self._argument()                                     # bỏ tên môi trường (matrix, cases...)
            return " " if name == "begin" else ""
        if name in ("limits", "nolimits", "nonumber", "notag"):
            return ""
        if name in _FUNCTIONS:
            return name
        if name in _SYMBOLS:
            return _SYMBOLS[name]
        return name                                               # lệnh lạ: giữ tên, bỏ dấu \


def latex_to_text(src: str) -> str:
    """Công thức LaTeX -> chuỗi Unicode dễ đọc. Ví dụ: r'\\frac{a+b}{2}' -> '(a+b)/2'."""
    try:
        text = _LatexParser(src or "").parse()
    except RecursionError:
        return src
    return re.sub(r"[ ]{2,}", "  ", text).strip()


_FENCE_OR_CODE = re.compile(r"(```.*?```|~~~.*?~~~|`[^`\n]*`)", re.S)


def normalize_math_delimiters(text: str) -> str:
    """\\( \\) -> $ $ và \\[ \\] -> $$ $$ (ngoài khối code), để bộ đọc Markdown nhận ra công thức."""
    parts = _FENCE_OR_CODE.split(text)
    for idx in range(0, len(parts), 2):           # phần chẵn: ngoài code
        part = re.sub(r"\\\[(.+?)\\\]", lambda m: f"$${m.group(1)}$$", parts[idx], flags=re.S)
        parts[idx] = re.sub(r"\\\((.+?)\\\)", lambda m: f"${m.group(1)}$", part, flags=re.S)
    return "".join(parts)


def display_width(text: str) -> int:
    """Độ rộng hiển thị theo ô chữ đơn cách: chữ CJK = 2, dấu kết hợp = 0."""
    width = 0
    for ch in text:
        if unicodedata.combining(ch):
            continue
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def build_markdown() -> MarkdownIt:
    # html=False: thẻ HTML trong câu trả lời hiện dạng chữ, không được diễn giải
    md = MarkdownIt("commonmark", {"breaks": True, "html": False})
    md.enable(["table", "strikethrough"])
    md.use(dollarmath_plugin, allow_space=True, double_inline=True)
    return md


# =========================================================================== #
# Vẽ vào widget Text
# =========================================================================== #
@dataclass(frozen=True)
class _Style:
    heading: int = 0
    bold: bool = False
    italic: bool = False
    mono: bool = False
    math: bool = False
    code: bool = False
    strike: bool = False
    link: Optional[str] = None
    small: bool = False


class MarkdownRenderer:
    """Chèn Markdown đã định dạng vào cuối một tk.Text. Mọi hàm chạy trên luồng giao diện."""

    def __init__(self, text_widget, scaling: float = 1.0, mode: str = "light"):
        self.text = text_widget
        self.md = build_markdown()
        self.scaling = max(0.4, float(scaling))
        self.mode = "dark" if str(mode).lower() == "dark" else "light"
        self._fonts: Dict[str, Tuple[str, int, int, bool, bool]] = {}   # tag -> (family, extra px, ...)
        self._margins: Dict[str, Tuple[int, bool, int]] = {}            # tag -> (cấp, treo, thêm px)
        self._links: Dict[str, str] = {}                                # URL -> tag (dùng lại khi vẽ lại)
        self._dynamic_tags: List[str] = []                              # tag tạo theo nội dung, clear() sẽ xóa
        self._tag_count = 0
        self._list_stack: List[Dict] = []
        self._quote = 0
        self._pending_prefix: Optional[str] = None
        self._item_paragraphs = 0
        self.apply_style()

    # ------------------------------------------------------------ phông & màu
    def _px(self, value: float) -> int:
        return max(1, round(value * self.scaling))

    def _font_value(self, family: str, extra: int, bold: bool, italic: bool):
        size = -max(8, round((BASE_PIXELS + extra) * self.scaling))
        weight = " ".join(w for w, on in (("bold", bold), ("italic", italic)) if on)
        return (family, size, weight) if weight else (family, size)

    def apply_style(self, scaling: Optional[float] = None, mode: Optional[str] = None) -> None:
        """Cấu hình (lại) mọi tag theo tỉ lệ DPI và chế độ sáng/tối."""
        if scaling is not None:
            self.scaling = max(0.4, float(scaling))
        if mode is not None:
            self.mode = "dark" if str(mode).lower() == "dark" else "light"
        colors = PALETTE[self.mode]
        t = self.text
        for tag, (family, extra, bold, italic) in self._fonts.items():
            t.tag_configure(tag, font=self._font_value(family, extra, bold, italic))
        for tag, (level, hanging, extra) in self._margins.items():
            self._configure_margin(tag, level, hanging, extra)
        t.tag_configure("md_code", background=colors["code_bg"], foreground=colors["code_fg"])
        t.tag_configure("md_codeblock", background=colors["code_bg"], foreground=colors["code_fg"],
                        lmargin1=self._px(10), lmargin2=self._px(10), rmargin=self._px(10))
        t.tag_configure("md_muted", foreground=colors["muted"])
        t.tag_configure("md_link", foreground=colors["link"], underline=True)
        t.tag_configure("md_math", foreground=colors["math"])
        t.tag_configure("md_cite", foreground=colors["cite"])
        t.tag_configure("md_quote", foreground=colors["quote"])
        t.tag_configure("md_border", foreground=colors["border"])
        t.tag_configure("md_heading", foreground=colors["heading"])
        t.tag_configure("md_user", foreground=colors["user"])
        t.tag_configure("md_warn", foreground=colors["warn"])
        t.tag_configure("md_bot", foreground=colors["bot"])
        t.tag_configure("md_action", foreground=colors["link"])
        # Câu hỏi của người dùng: khối nền màu, lùi vào bên phải để phân biệt với câu trả lời
        t.tag_configure("md_bubble", background=colors["bubble"], lmargin1=self._px(10), lmargin2=self._px(10),
                        rmargin=self._px(10), spacing1=self._px(3), spacing3=self._px(3))
        t.tag_configure("md_strike", overstrike=True)
        # Khung bảng ghép từ ký tự kẻ: khoảng cách dòng phải bằng 0 để nét dọc liền nhau
        t.tag_configure("md_table", wrap="none", spacing1=0, spacing2=0, spacing3=0)
        t.tag_configure("md_center", justify="center")
        # Tag màu nằm TRÊN tag phông/lề để không bị che
        for tag in ("md_code", "md_codeblock", "md_muted", "md_link", "md_math", "md_cite", "md_quote",
                    "md_border", "md_user", "md_warn", "md_bot", "md_action", "md_bubble"):
            t.tag_raise(tag)
        t.tag_raise("sel")          # phần đang bôi đen luôn nhìn thấy, kể cả trên nền màu

    def _font_tag(self, style: _Style) -> str:
        if style.mono or style.code:
            family = MONO_FAMILY        # trong bảng kể cả công thức cũng dùng phông đều để thẳng cột
        elif style.math:
            family = MATH_FAMILY
        else:
            family = SANS_FAMILY
        extra = {1: 8, 2: 5, 3: 3}.get(style.heading, 1 if style.heading else 0)
        if style.small:
            extra -= 2
        bold = style.bold or style.heading > 0
        italic = style.italic or (style.math and not style.heading)
        tag = f"mdf_{family.split()[0]}_{extra}_{int(bold)}{int(italic)}"
        if tag not in self._fonts:
            self._fonts[tag] = (family, extra, bold, italic)
            self.text.tag_configure(tag, font=self._font_value(family, extra, bold, italic))
            self.text.tag_lower(tag)
        return tag

    def _configure_margin(self, tag: str, level: int, hanging: bool, extra: int) -> None:
        base = self._px(INDENT_PIXELS * level + extra)
        self.text.tag_configure(tag, lmargin1=base, lmargin2=base + (self._px(18) if hanging else 0))

    def _margin_tag(self, hanging: bool = False, extra: int = 0) -> Optional[str]:
        level = len(self._list_stack) + self._quote
        if level == 0 and not extra:
            return None
        # Mục danh sách: dòng đầu bắt đầu ở cột dấu đầu dòng, dòng xuống hàng thụt vào cột chữ
        lvl = level - 1 if (hanging and self._list_stack) else level
        tag = f"mdm_{lvl}_{int(hanging)}_{extra}"
        if tag not in self._margins:
            self._margins[tag] = (lvl, hanging, extra)
            self._configure_margin(tag, lvl, hanging, extra)
            self.text.tag_lower(tag)
        return tag

    # ------------------------------------------------------------ chèn chữ
    def insert(self, text: str, *tags: Optional[str]) -> None:
        """Chèn chữ thường (không phân tích Markdown) với các tag cho trước."""
        self.text.insert("end", text, tuple(tag for tag in tags if tag))

    def write(self, text: str, *tags: Optional[str], bold: bool = False, small: bool = False) -> None:
        """Chèn chữ thường bằng phông chuẩn của khung chat (nhãn "Bạn", nguồn, cảnh báo...)."""
        self.insert(text, self._font_tag(_Style(bold=bold, small=small)), *tags)

    def gap(self) -> None:
        """Khoảng trống thấp giữa hai tin nhắn."""
        self._gap()

    def bubble(self, text: str) -> None:
        """Câu hỏi của người dùng trong khối nền màu (giữ nguyên chữ, không phân tích Markdown)."""
        self.insert(f"{text}\n", self._font_tag(_Style()), "md_bubble")

    def action(self, label: str, command: Callable[[], None]) -> None:
        """Chữ bấm được trong khung (ví dụ "Sao chép", "Thử lại"), không xuống dòng."""
        tag = self._new_tag("mdact")
        self._bind_click(tag, lambda _event: command())
        self.insert(label, self._font_tag(_Style(small=True)), "md_action", tag)

    # ------------------------------------------------------------ xóa / đánh dấu
    def clear(self) -> None:
        """Xóa toàn bộ nội dung và các tag gắn với nội dung (liên kết, nút, khối)."""
        self.text.delete("1.0", "end")
        if self._dynamic_tags:
            self.text.tag_delete(*self._dynamic_tags)
        self._dynamic_tags.clear()
        self._links.clear()
        self.text.configure(cursor="")

    def truncate(self, index: str) -> None:
        """
        Xóa từ `index` tới cuối.
        Phải xóa tới "end-1c", KHÔNG phải "end": khi vị trí đầu nằm ở đầu dòng, Tk coi delete(..., "end") là
        xóa trọn các dòng nên xóa luôn dấu xuống dòng PHÍA TRƯỚC -> chữ vẽ sau đó dính vào dòng trên
        (lỗi câu trả lời dính liền với chữ "Chatbot").
        """
        self.text.delete(index, "end-1c")

    def begin_block(self) -> str:
        """Vị trí hiện tại, dùng cho end_block()."""
        return self.text.index("end-1c")

    def end_block(self, start: str) -> str:
        """Gắn một tag cho đoạn từ `start` tới cuối; trả tên tag (dùng với block_text)."""
        tag = self._new_tag("mdblock")
        self.text.tag_add(tag, start, "end-1c")
        return tag

    def block_text(self, tag: str) -> str:
        """Chữ đang hiển thị của một khối (đã bỏ ký tự Markdown)."""
        ranges = self.text.tag_ranges(tag)
        return self.text.get(ranges[0], ranges[-1]).strip() if ranges else ""

    def _new_tag(self, prefix: str) -> str:
        self._tag_count += 1
        tag = f"{prefix}_{self._tag_count}"
        self._dynamic_tags.append(tag)
        return tag

    def _bind_click(self, tag: str, handler: Callable) -> None:
        self.text.tag_bind(tag, "<Button-1>", handler)
        self.text.tag_bind(tag, "<Enter>", lambda _e: self.text.configure(cursor="hand2"))
        self.text.tag_bind(tag, "<Leave>", lambda _e: self.text.configure(cursor=""))

    def _put(self, text: str, style: _Style, block_tags: Tuple[str, ...] = ()) -> None:
        if not text:
            return
        tags = [self._font_tag(style), *block_tags]
        if style.code:
            tags.append("md_code")
        if style.math:
            tags.append("md_math")
        if style.strike:
            tags.append("md_strike")
        if style.heading:
            tags.append("md_heading")
        if style.link:
            tags += ["md_link", self._link_tag(style.link)]
        if style.code or style.math or style.mono or style.link:
            self.insert(text, *tags)
            return
        # Tô màu số trích nguồn [1], [2-3]
        pos = 0
        for match in _CITE.finditer(text):
            self.insert(text[pos:match.start()], *tags)
            self.insert(match.group(0), *tags, "md_cite")
            pos = match.end()
        self.insert(text[pos:], *tags)

    def _link_tag(self, url: str) -> str:
        """Tag bấm mở liên kết. Mỗi URL một tag: câu trả lời đang stream được vẽ lại nhiều lần mỗi giây."""
        if url in self._links:
            return self._links[url]
        tag = self._links[url] = self._new_tag("mdlink")
        if re.match(r"^https?://", url or "", re.I):
            self._bind_click(tag, lambda _e, u=url: webbrowser.open(u))
        return tag

    # ------------------------------------------------------------ inline
    def _inline(self, children, base: _Style, block_tags: Tuple[str, ...] = ()) -> None:
        stack = [base]
        link_urls: List[str] = []
        for tok in children or []:
            cur = stack[-1]
            kind = tok.type
            if kind == "text":
                self._put(tok.content, cur, block_tags)
            elif kind in ("softbreak", "hardbreak"):
                self._put("\n", cur, block_tags)
            elif kind == "strong_open":
                stack.append(replace(cur, bold=True))
            elif kind == "em_open":
                stack.append(replace(cur, italic=True))
            elif kind == "s_open":
                stack.append(replace(cur, strike=True))
            elif kind == "link_open":
                url = tok.attrGet("href") or ""
                link_urls.append(url)
                stack.append(replace(cur, link=url))
            elif kind in ("strong_close", "em_close", "s_close", "link_close"):
                if len(stack) > 1:
                    stack.pop()
            elif kind == "code_inline":
                self._put(f" {tok.content} ", replace(cur, code=True), block_tags)
            elif kind in ("math_inline", "math_inline_double"):
                self._put(latex_to_text(tok.content), replace(cur, math=True), block_tags)
            elif kind == "image":
                alt = tok.content or (tok.attrGet("alt") or "")
                self._put(f"[Hình: {alt}]", replace(cur, italic=True), block_tags + ("md_muted",))
            elif kind == "html_inline":
                self._put(tok.content, cur, block_tags)
            else:
                if tok.content:
                    self._put(tok.content, cur, block_tags)

    @staticmethod
    def _plain(children) -> str:
        """Chữ thuần của một đoạn inline (để tính độ rộng cột bảng)."""
        out = []
        for tok in children or []:
            if tok.type in ("text", "html_inline"):
                out.append(tok.content)
            elif tok.type == "code_inline":
                out.append(f" {tok.content} ")
            elif tok.type in ("math_inline", "math_inline_double"):
                out.append(latex_to_text(tok.content))
            elif tok.type in ("softbreak", "hardbreak"):
                out.append(" ")
            elif tok.type == "image":
                out.append(f"[Hình: {tok.content}]")
        return "".join(out)

    # ------------------------------------------------------------ block
    def _gap(self) -> None:
        """Một dòng trống thấp giữa các khối."""
        self.insert("\n", self._font_tag(_Style(small=True)))

    def _flush_prefix(self) -> None:
        if self._pending_prefix is not None:
            self._put(self._pending_prefix, _Style(), tuple(t for t in (self._margin_tag(hanging=True),) if t))
            self._pending_prefix = None

    def render(self, markdown_text: str, base_tags: Tuple[str, ...] = ()) -> None:
        """Phân tích `markdown_text` và chèn vào cuối widget."""
        text = normalize_math_delimiters((markdown_text or "").replace("\r\n", "\n"))
        try:
            tokens = self.md.parse(text)
        except Exception:  # pylint: disable=broad-except
            logger.exception("Không phân tích được Markdown; hiển thị dạng chữ thường")
            self.insert(text + "\n", self._font_tag(_Style()), *base_tags)
            return
        self._list_stack, self._quote, self._pending_prefix = [], 0, None
        i = 0
        while i < len(tokens):
            i = self._block(tokens, i, base_tags)

    def _block(self, tokens, i: int, base_tags: Tuple[str, ...]) -> int:   # noqa: C901 – một bảng phân nhánh
        tok = tokens[i]
        kind = tok.type
        quote_tags = ("md_quote",) if self._quote else ()

        if kind == "heading_open":
            level = int(tok.tag[1]) if tok.tag[1:].isdigit() else 1
            self._flush_prefix()
            inline = tokens[i + 1]
            margin = self._margin_tag()
            tags = tuple(t for t in (margin,) if t) + base_tags + quote_tags
            self._inline(inline.children, _Style(heading=level), tags)
            self.insert("\n", self._font_tag(_Style(heading=level)), *tags)
            return i + 3

        if kind == "paragraph_open":
            in_list = bool(self._list_stack)
            first_in_item = in_list and self._item_paragraphs == 0
            if in_list:
                self._item_paragraphs += 1
            margin = self._margin_tag(hanging=first_in_item) if in_list else self._margin_tag()
            if first_in_item:
                self._flush_prefix()
            tags = tuple(t for t in (margin,) if t) + base_tags + quote_tags
            if self._quote:                              # vạch đánh dấu đoạn trích dẫn
                self.insert("▍ ", self._font_tag(_Style()), "md_border", *tags)
            self._inline(tokens[i + 1].children, _Style(), tags)
            self.insert("\n", self._font_tag(_Style()), *tags)
            if not tok.hidden and not in_list:          # đoạn văn thường: cách một dòng thấp
                self._gap()
            return i + 3

        if kind in ("bullet_list_open", "ordered_list_open"):
            if self._pending_prefix is not None:        # mục chứa ngay một danh sách con
                self._flush_prefix()
                self.insert("\n")
            start = int(tok.attrGet("start") or 1) if kind == "ordered_list_open" else 1
            self._list_stack.append({"ordered": kind == "ordered_list_open", "n": start})
            return i + 1

        if kind in ("bullet_list_close", "ordered_list_close"):
            self._list_stack.pop()
            if not self._list_stack:
                self._gap()
            return i + 1

        if kind == "list_item_open":
            info = self._list_stack[-1] if self._list_stack else {"ordered": False, "n": 1}
            depth = len(self._list_stack) - 1
            if info["ordered"]:
                number = tok.info if (tok.info or "").isdigit() else str(info["n"])
                self._pending_prefix = f"{number}. "
                info["n"] = int(number) + 1
            else:
                self._pending_prefix = f"{BULLETS[depth % len(BULLETS)]} "
            self._item_paragraphs = 0
            return i + 1

        if kind == "list_item_close":
            if self._pending_prefix is not None:        # mục rỗng
                self._flush_prefix()
                self.insert("\n")
            return i + 1

        if kind == "blockquote_open":
            self._flush_prefix()
            self._quote += 1
            return i + 1

        if kind == "blockquote_close":
            self._quote = max(0, self._quote - 1)
            return i + 1

        if kind in ("fence", "code_block"):
            self._flush_prefix()
            if self._list_stack or self._quote:
                self.insert("\n")
            margin = self._margin_tag()
            lang = (tok.info or "").strip().split(" ")[0]
            if lang:
                self._put(f"{lang}\n", _Style(small=True), tuple(t for t in (margin, "md_muted") if t))
            code = tok.content.rstrip("\n")
            tags = tuple(t for t in (margin,) if t) + ("md_codeblock",)
            for line in code.split("\n"):
                self.insert(f" {line}\n", self._font_tag(_Style(mono=True)), *tags)
            self._gap()
            return i + 1

        if kind == "math_block":
            self._flush_prefix()
            self._put(latex_to_text(tok.content), _Style(math=True, heading=0),
                      ("md_center",) + base_tags)
            self.insert("\n", self._font_tag(_Style()))
            self._gap()
            return i + 1

        if kind == "hr":
            self._flush_prefix()
            self.insert("─" * 48 + "\n", self._font_tag(_Style()), "md_border", "md_center")
            return i + 1

        if kind == "table_open":
            self._flush_prefix()
            return self._table(tokens, i)

        if kind == "html_block":
            self._put(tok.content, _Style(), base_tags)
            return i + 1

        if kind == "inline":                            # inline đứng riêng (hiếm)
            self._inline(tok.children, _Style(), base_tags)
            self.insert("\n")
            return i + 1

        return i + 1

    # ------------------------------------------------------------ bảng
    def _table(self, tokens, i: int) -> int:
        rows: List[Tuple[bool, List]] = []
        aligns: List[str] = []
        header = False
        current: Optional[List] = None
        i += 1
        while i < len(tokens) and tokens[i].type != "table_close":
            tok = tokens[i]
            if tok.type == "thead_open":
                header = True
            elif tok.type == "thead_close":
                header = False
            elif tok.type == "tr_open":
                current = []
            elif tok.type == "tr_close" and current is not None:
                rows.append((header, current))
                current = None
            elif tok.type in ("th_open", "td_open") and current is not None:
                style = tok.attrGet("style") or ""
                align = "center" if "center" in style else "right" if "right" in style else "left"
                if header:
                    aligns.append(align)
                current.append((tokens[i + 1].children, align))
            i += 1
        if not rows:
            return i + 1
        ncols = max(len(cells) for _h, cells in rows)
        widths = [0] * ncols
        for _h, cells in rows:
            for c, (children, _a) in enumerate(cells):
                widths[c] = max(widths[c], display_width(self._plain(children)), 1)

        margin = self._margin_tag()
        border_font = self._font_tag(_Style(mono=True))
        line_tags = tuple(t for t in (margin, "md_table") if t)

        def border(left: str, mid: str, right: str) -> None:
            self.insert(left + mid.join("─" * (w + 2) for w in widths) + right + "\n",
                        border_font, "md_border", *line_tags)

        border("┌", "┬", "┐")
        for r, (is_header, cells) in enumerate(rows):
            self.insert("│", border_font, "md_border", *line_tags)
            for c in range(ncols):
                children, align = cells[c] if c < len(cells) else ([], "left")
                pad = widths[c] - display_width(self._plain(children))
                left = pad // 2 if align == "center" else pad if align == "right" else 0
                self.insert(" " + " " * left, border_font, *line_tags)
                self._inline(children, _Style(mono=True, bold=is_header), line_tags)
                self.insert(" " * (pad - left) + " ", border_font, *line_tags)
                self.insert("│", border_font, "md_border", *line_tags)
            self.insert("\n", border_font, *line_tags)
            if is_header and r + 1 < len(rows) and not rows[r + 1][0]:
                border("├", "┼", "┤")
        border("└", "┴", "┘")
        self._gap()
        return i + 1

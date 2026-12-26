# Hiển thị Markdown và máy khách Chatbot

Hai tệp này đứng sau trang Trò chuyện. `markdown_view.py` biến câu trả lời Markdown của Chatbot (đậm, danh sách, bảng, code, công thức LaTeX) thành chữ có định dạng trong widget `Text` của Tk, bằng thư viện `markdown-it-py`. `chatbot_client.py` là máy khách HTTP gọi máy chủ Chatbot (địa chỉ `CHATBOT_API_URL` trong `.env`), gửi token phiên đăng nhập của phần mềm, nhận câu trả lời dạng stream (Server-Sent Events) và đổi mọi lỗi mạng/HTTP thành lỗi tiếng Việt có phân loại. Trang gọi hai tệp này được giải thích ở `08a_gui_tro_chuyen.md`.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/gui/markdown_view.py`](../../src/gui/markdown_view.py) | 745 | `MarkdownRenderer`: dựng Markdown, công thức, bảng vào ô `Text` của Tk |
| [`src/services/chatbot_client.py`](../../src/services/chatbot_client.py) | 540 | `ChatbotClient`: gọi REST API Chatbot, stream SSE, lớp lỗi `Chatbot*` |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/gui/markdown_view.py`

**Vai trò.** Biến văn bản Markdown mà Chatbot trả về thành chữ có định dạng (đậm, nghiêng, danh sách, bảng kẻ khung, khối code, công thức) bên trong widget `Text` của Tk, để người dùng không thấy các ký tự thô như `**`, `##`. Lớp `MarkdownRenderer` được [`src/gui/chat_window.py`](../../src/gui/chat_window.py) tạo một lần (`self.md = MarkdownRenderer(self._text, ...)`) rồi gọi `render`, `write`, `bubble`, `action`, `truncate`, `clear`, `apply_style`. Tệp dựa vào thư viện `markdown-it-py` (bộ phân tích Markdown) và `mdit-py-plugins` (plugin công thức `$...$`). Hai thư viện này cần có trong `requirements`/gói cài đặt; nếu thiếu, việc `import gui.markdown_view` lỗi, tức trang Trò chuyện không mở được (nó nạp lười qua `_load_chat_page` trong [`src/gui/navigation.py`](../../src/gui/navigation.py), và `src/main.py` gọi thử các `frame_loader` khi kiểm tra đóng gói).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Hằng số, `PALETTE`, `_CITE` | 40–58 | Phông, cỡ chữ, bảng màu sáng/tối, mẫu nhận số trích nguồn |
| `_SYMBOLS` ... `_SUB` | 64–103 | Bảng đổi lệnh LaTeX sang ký hiệu Unicode |
| `_script`, `_wrap` | 106–119 | Chỉ số trên/dưới, thêm ngoặc cho biểu thức nhiều thành phần |
| `_LatexParser` | 122–231 | Bộ đọc công thức LaTeX đệ quy |
| `latex_to_text`, `normalize_math_delimiters`, `display_width`, `build_markdown` | 234–270 | Hàm phụ ở mức module |
| `_Style` | 276–286 | Kiểu chữ bất biến (đậm, nghiêng, code...) |
| `MarkdownRenderer` phông/màu | 289–390 | Dựng tag Tk cho phông, màu, lề |
| `insert`, `write`, `bubble`, `action`, `clear`, `truncate`, `*_block` | 393–447 | Giao diện công khai cho trang chat |
| `_put`, `_link_tag`, `_inline`, `_plain` | 460–546 | Vẽ chữ trong dòng |
| `render`, `_block` | 553–686 | Vẽ các khối: tiêu đề, đoạn, danh sách, trích dẫn, code, công thức |
| `_table` | 689–745 | Vẽ bảng bằng ký tự kẻ khung |

### Dòng 1–25 — Docstring đầu tệp

````python
# ◄ mô tả các thành phần Markdown được hỗ trợ và cách dùng; lưu ý các dòng 3 và 8 chứa ba dấu backtick liền nhau nên khối này được bọc bằng hàng rào bốn dấu backtick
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
````

Điều đáng chú ý ở docstring: cỡ chữ tính bằng điểm ảnh âm theo tỉ lệ DPI. Tk quy ước cỡ phông âm là "pixel", không âm là "point"; tag của widget `Text` không tự co theo DPI như phông CustomTkinter, nên tệp tự nhân với tỉ lệ.

### Dòng 26–38 — Import và logger

```python
from __future__ import annotations  # ◄ cho phép kiểu gợi ý trỏ tới lớp khai báo sau

import logging  # ◄ ghi nhật ký khi không phân tích được Markdown
import re  # ◄ biểu thức chính quy cho số trích nguồn và LaTeX
import unicodedata  # ◄ `unicodedata`: nhận biết dấu kết hợp và chữ rộng hai ô
import webbrowser  # ◄ `webbrowser.open` mở liên kết trong trình duyệt mặc định
from dataclasses import dataclass, replace  # ◄ `dataclass(frozen=True)` và `replace` (tạo bản sao đã đổi một vài trường)
from typing import Callable, Dict, List, Optional, Tuple  # ◄ các kiểu gợi ý

from markdown_it import MarkdownIt  # ◄ bộ phân tích Markdown (thư viện `markdown-it-py`)
from mdit_py_plugins.dollarmath import dollarmath_plugin  # ◄ plugin hiểu công thức `$...$` và `$$...$$`

logger = logging.getLogger(__name__)  # ◄ logger của tệp
```

### Dòng 40–58 — Hằng số, bảng màu, mẫu số trích nguồn

```python
SANS_FAMILY = "Segoe UI"        # phông chữ thường (đủ dấu tiếng Việt trên Windows)  # ◄ phông chữ thường của Windows, có đủ dấu tiếng Việt
MONO_FAMILY = "Consolas"        # code, bảng  # ◄ phông đơn cách cho code và bảng (mỗi ký tự cùng bề rộng nên cột thẳng hàng)
MATH_FAMILY = "Cambria"         # công thức ("Cambria Math" có chiều cao dòng quá lớn)  # ◄ phông công thức
BASE_PIXELS = 14                # cỡ chữ ở tỉ lệ 100%  # ◄ cỡ chữ cơ sở (pixel) ở tỉ lệ 100%
INDENT_PIXELS = 20              # thụt lề mỗi cấp danh sách / trích dẫn  # ◄ mỗi cấp danh sách/trích dẫn lùi 20 pixel
BULLETS = "•◦▪"  # ◄ ba ký hiệu đầu dòng luân phiên theo cấp lồng

PALETTE = {  # ◄ bảng màu theo chế độ giao diện; khóa là tên vai trò màu
    "light": {"muted": "#6b7280", "code_bg": "#eef0f3", "code_fg": "#1f2937", "link": "#1a73e8",
              "math": "#6d28d9", "cite": "#2563eb", "quote": "#4b5563", "border": "#9ca3af",
              "user": "#2980b9", "warn": "#c0392b", "heading": "#111827", "bot": "#0f766e",
              "bubble": "#dcebf9"},
    "dark": {"muted": "#9ca3af", "code_bg": "#2b2d31", "code_fg": "#e5e7eb", "link": "#8ab4f8",
             "math": "#c4b5fd", "cite": "#93c5fd", "quote": "#cbd5e1", "border": "#6b7280",
             "user": "#5dade2", "warn": "#f1948a", "heading": "#f9fafb", "bot": "#5eead4",
             "bubble": "#24394d"},
}

_CITE = re.compile(r"\[\d+(?:\s*[,–-]\s*\d+)*\]")  # ◄ mẫu số trích nguồn như `[1]`, `[2, 3]`, `[4-6]`
```

### Dòng 61–92 — `_SYMBOLS`: bảng ký hiệu LaTeX sang Unicode

```python
# ◄ ba dòng chú thích phân vùng; từ đây tới dòng 262 là phần đổi công thức LaTeX sang chữ thường để hiển thị trong ô Text (Tk không vẽ được công thức thật)
# =========================================================================== #
# LaTeX -> chữ Unicode (đủ dùng cho công thức thường gặp trong câu trả lời)
# =========================================================================== #
_SYMBOLS = {  # ◄ từ tên lệnh LaTeX (không có dấu `\`) sang ký hiệu Unicode
    # chữ Hy Lạp  # ◄ nhóm chữ Hy Lạp
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ",
    "eta": "η", "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν",
    "xi": "ξ", "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "upsilon": "υ", "phi": "φ", "varphi": "φ",
    "chi": "χ", "psi": "ψ", "omega": "ω", "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ",
    "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    # phép toán, quan hệ  # ◄ nhóm phép toán và quan hệ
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
    # ký tự thoát  # ◄ nhóm ký tự thoát của LaTeX, ví dụ `\%` -> `%`
    "{": "{", "}": "}", "%": "%", "$": "$", "&": "&", "#": "#", "_": "_", "|": "‖",
    # khoảng trắng  # ◄ nhóm khoảng trắng (`\,`, `\quad`...)
    ",": " ", ";": " ", ":": " ", "!": "", " ": " ", "quad": "  ", "qquad": "    ",
}
```

### Dòng 93–103 — Hàm số, lệnh chữ, dấu phụ, chỉ số trên/dưới

```python
# ◄ tên hàm (sin, log...) giữ nguyên chữ
_FUNCTIONS = {"sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh",
              "log", "ln", "lg", "exp", "lim", "max", "min", "sup", "inf", "det", "gcd", "deg", "dim", "arg", "mod"}
# ◄ lệnh chỉ đổi kiểu chữ (đậm, nghiêng): chỉ lấy nội dung bên trong
_TEXT_COMMANDS = {"text", "textrm", "textbf", "textit", "mathrm", "mathbf", "mathit", "mathsf", "mathtt",
                  "operatorname", "mbox", "boldsymbol", "mathbb", "mathcal", "displaystyle", "textstyle"}
# ◄ tên dấu phụ -> dấu Unicode kết hợp (thêm sau chữ gốc)
_ACCENTS = {"bar": "\u0305", "overline": "\u0305", "hat": "\u0302", "widehat": "\u0302", "tilde": "\u0303",
            "widetilde": "\u0303", "vec": "\u20d7", "dot": "\u0307", "ddot": "\u0308", "underline": "\u0332"}
_SUP = dict(zip("0123456789+-=()niabcdefghjklmoprstuvwxyzABDEGHIJKLMNOPRTUVW",  # ◄ bảng chữ thường ký tự -> chỉ số trên Unicode (¹²³...); `zip` ghép hai chuỗi cùng độ dài thành cặp
                "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱᵃᵇᶜᵈᵉᶠᵍʰʲᵏˡᵐᵒᵖʳˢᵗᵘᵛʷˣʸᶻᴬᴮᴰᴱᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾᴿᵀᵁⱽᵂ"))
_SUB = dict(zip("0123456789+-=()aehijklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ"))  # ◄ bảng chỉ số dưới
_SUP["*"] = "*"  # ◄ thêm dấu sao
_SUP["′"] = "′"  # ◄ thêm dấu phẩy trên
```

### Dòng 106–119 — `_script` và `_wrap`

```python
def _script(text: str, table: Dict[str, str], marker: str) -> str:  # ◄ đổi chuỗi thành chỉ số trên hoặc dưới
    """Đổi chuỗi sang chỉ số trên/dưới Unicode; ký tự nào không có thì dùng ^(...) / _(...)."""
    text = text.strip()  # ◄ bỏ khoảng trắng hai đầu
    if text and all(c in table for c in text):  # ◄ mọi ký tự đều có trong bảng
        return "".join(table[c] for c in text)  # ◄ ghép thành chuỗi Unicode, ví dụ "2" -> "²"
    return f"{marker}{text}" if len(text) == 1 else f"{marker}({text})"  # ◄ không đổi hết được thì giữ dạng `^n` hoặc `^(biểu thức)`


def _wrap(text: str) -> str:  # ◄ thêm ngoặc cho biểu thức
    """Thêm ngoặc khi biểu thức nhiều thành phần: a+b -> (a+b); 2 hay x giữ nguyên."""
    text = text.strip()  # ◄ bỏ khoảng trắng
    if len(text) <= 1 or re.fullmatch(r"[\w.]+|\(.*\)", text):  # ◄ ngắn, hoặc là một từ/số, hoặc đã có ngoặc: giữ nguyên
        return text
    return f"({text})"  # ◄ ngược lại bọc ngoặc: `a+b` -> `(a+b)`
```

### Dòng 122–154 — `_LatexParser`: khởi tạo và `parse`

```python
class _LatexParser:  # ◄ bộ đọc đệ quy: mỗi `{...}` là một lần gọi `parse` lồng
    def __init__(self, src: str):  # ◄ nhận chuỗi nguồn
        self.s = src  # ◄ lưu chuỗi
        self.i = 0  # ◄ vị trí đang đọc

    def parse(self, end: Optional[str] = None) -> str:  # ◄ đọc tới ký tự kết thúc `end` hoặc hết chuỗi
        out: List[str] = []  # ◄ các mẩu kết quả
        s = self.s
        while self.i < len(s):  # ◄ vòng đọc từng ký tự
            c = s[self.i]  # ◄ ký tự hiện tại
            if end and c == end:  # ◄ gặp ký tự kết thúc
                self.i += 1
                return "".join(out)  # ◄ trả chuỗi đã ghép
            self.i += 1  # ◄ đi tới ký tự kế
            if c == "\\":  # ◄ dấu `\` bắt đầu một lệnh
                out.append(self._command())
            elif c == "{":  # ◄ dấu `{` mở nhóm: đọc đệ quy tới `}`
                out.append(self.parse("}"))
            elif c == "}":  # ◄ dấu `}` thừa thì bỏ qua
                continue
            elif c == "^":  # ◄ `^` chỉ số trên: lấy một đối số
                out.append(_script(self._argument(), _SUP, "^"))
            elif c == "_":  # ◄ `_` chỉ số dưới
                out.append(_script(self._argument(), _SUB, "_"))
            elif c == "&":  # ◄ `&` (ngăn cột ma trận) thành hai dấu cách
                out.append("  ")
            elif c == "~":  # ◄ `~` là dấu cách không ngắt
                out.append(" ")
            elif c in "\r\n\t":  # ◄ xuống dòng, tab thành dấu cách
                out.append(" ")
            else:
                out.append(c)  # ◄ ký tự thường giữ nguyên
        return "".join(out)
```

### Dòng 156–190 — `_name`, `_skip_spaces`, `_argument`, `_optional`

```python
    def _name(self) -> str:  # ◄ đọc tên lệnh sau dấu `\`
        s = self.s
        if self.i >= len(s):  # ◄ hết chuỗi
            return ""
        start = self.i  # ◄ nhớ vị trí đầu
        if s[self.i].isalpha():  # ◄ lệnh chữ cái (`\alpha`) lấy hết dãy chữ cái
            while self.i < len(s) and s[self.i].isalpha():
                self.i += 1
        else:  # ◄ lệnh ký hiệu (`\%`, `\\`) chỉ một ký tự
            self.i += 1
        return s[start:self.i]  # ◄ trả tên lệnh

    def _skip_spaces(self) -> None:  # ◄ bỏ qua dấu cách
        while self.i < len(self.s) and self.s[self.i] == " ":
            self.i += 1

    def _argument(self) -> str:  # ◄ một đối số
        """Một đối số: {nhóm}, \\lệnh, hoặc một ký tự."""
        self._skip_spaces()  # ◄ bỏ dấu cách
        if self.i >= len(self.s):  # ◄ hết chuỗi thì rỗng
            return ""
        c = self.s[self.i]  # ◄ ký tự đầu của đối số
        self.i += 1
        if c == "{":  # ◄ đối số nhóm `{...}`
            return self.parse("}")
        if c == "\\":  # ◄ đối số là một lệnh
            return self._command()
        return c  # ◄ đối số là một ký tự

    def _optional(self) -> Optional[str]:  # ◄ đối số tùy chọn trong `[...]` (ví dụ bậc căn)
        self._skip_spaces()
        if self.i < len(self.s) and self.s[self.i] == "[":  # ◄ có dấu `[`
            self.i += 1
            return self.parse("]")  # ◄ đọc tới `]`
        return None
```

### Dòng 192–231 — `_command`: xử lý từng lệnh LaTeX

```python
    def _command(self) -> str:  # ◄ xử lý một lệnh
        name = self._name()
        if name == "\\":                       # \\ = xuống dòng trong ma trận/cases  # ◄ `\\` là xuống dòng trong ma trận
            return "; "
        if name in ("frac", "dfrac", "tfrac", "cfrac"):  # ◄ phân số: `\frac{a+b}{2}` -> `(a+b)/2`
            num, den = self._argument(), self._argument()
            return f"{_wrap(num)}/{_wrap(den)}"
        if name == "binom":
            n, k = self._argument(), self._argument()  # ◄ tổ hợp `\binom{n}{k}` -> `C(n, k)`
            return f"C({n.strip()}, {k.strip()})"
        if name == "sqrt":  # ◄ căn thức
            degree = self._optional()  # ◄ bậc căn tùy chọn
            body = self._argument().strip()
            # √2, √x, √10 giữ nguyên; còn lại thêm ngoặc để khỏi đọc nhầm: √(x²) chứ không phải √x²
            if not (len(body) <= 1 or body.isdigit() or re.fullmatch(r"\(.*\)", body)):  # ◄ thêm ngoặc cho biểu thức dài để khỏi đọc nhầm √x² và √(x²)
                body = f"({body})"
            root = {"3": "∛", "4": "∜"}.get((degree or "").strip(), "√")  # ◄ căn bậc 3 và 4 có ký hiệu riêng, còn lại dùng `√`
            prefix = _script(degree, _SUP, "^") if degree and root == "√" else ""  # ◄ căn bậc khác thì in bậc thành chỉ số trên
            return f"{prefix}{root}{body}"
        if name in _ACCENTS:  # ◄ dấu phụ (hat, bar...): thêm dấu Unicode vào từng chữ nếu thân ngắn
            body = self._argument()
            return "".join(ch + _ACCENTS[name] for ch in body) if len(body) <= 3 else body
        if name in _TEXT_COMMANDS:  # ◄ lệnh chỉ đổi kiểu chữ: lấy nội dung
            return self._argument()
        if name in ("left", "right", "big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr"):  # ◄ `\left`, `\right`, `\big`...: bỏ lệnh, ngoặc phía sau giữ nguyên
            self._skip_spaces()
            if self.i < len(self.s) and self.s[self.i] == ".":    # \left. = không có ngoặc
                self.i += 1
                return ""
            return ""                                            # ngoặc phía sau giữ nguyên
        if name in ("begin", "end"):  # ◄ `\begin{...}`/`\end{...}`: bỏ tên môi trường
            self._argument()                                     # bỏ tên môi trường (matrix, cases...)
            return " " if name == "begin" else ""
        if name in ("limits", "nolimits", "nonumber", "notag"):  # ◄ lệnh không in gì
            return ""
        if name in _FUNCTIONS:  # ◄ tên hàm (sin...) in nguyên chữ
            return name
        if name in _SYMBOLS:  # ◄ ký hiệu có trong bảng
            return _SYMBOLS[name]
        return name                                               # lệnh lạ: giữ tên, bỏ dấu \  # ◄ lệnh lạ: in tên lệnh, bỏ dấu `\`
```

**Vì sao viết như vậy.** Bộ đọc không hoàn chỉnh theo chuẩn LaTeX mà "đủ dùng" cho công thức thường gặp trong câu trả lời (phân số, căn, mũ, chỉ số, chữ Hy Lạp). Ví dụ `\frac{a+b}{2}` cho `(a+b)/2`, `x^2` cho `x²`, `\sqrt{x+1}` cho `√(x+1)`. Công thức lồng sâu quá làm Python tràn ngăn xếp đệ quy; lỗi đó được `latex_to_text` bắt.

### Dòng 234–252 — `latex_to_text` và `normalize_math_delimiters`

````python
def latex_to_text(src: str) -> str:  # ◄ hàm công khai đổi LaTeX sang chữ
    """Công thức LaTeX -> chuỗi Unicode dễ đọc. Ví dụ: r'\\frac{a+b}{2}' -> '(a+b)/2'."""
    try:  # ◄ thử đọc
        text = _LatexParser(src or "").parse()  # ◄ `src or ""` chịu được `None`
    except RecursionError:  # ◄ công thức lồng quá sâu
        return src  # ◄ trả nguyên văn công thức
    return re.sub(r"[ ]{2,}", "  ", text).strip()  # ◄ gộp các dấu cách thừa


_FENCE_OR_CODE = re.compile(r"(```.*?```|~~~.*?~~~|`[^`\n]*`)", re.S)  # ◄ mẫu nhận diện khối code (hàng rào ba dấu `~` hoặc backtick, hoặc code trong dòng) để KHÔNG đụng tới công thức bên trong code


def normalize_math_delimiters(text: str) -> str:  # ◄ đổi `\( \)` và `\[ \]` sang `$ $` và `$$ $$` để plugin dollarmath nhận ra
    """\\( \\) -> $ $ và \\[ \\] -> $$ $$ (ngoài khối code), để bộ đọc Markdown nhận ra công thức."""
    parts = _FENCE_OR_CODE.split(text)  # ◄ tách văn bản thành các mảnh xen kẽ: ngoài code, code, ngoài code...
    for idx in range(0, len(parts), 2):           # phần chẵn: ngoài code  # ◄ chỉ số chẵn là phần ngoài code
        part = re.sub(r"\\\[(.+?)\\\]", lambda m: f"$${m.group(1)}$$", parts[idx], flags=re.S)  # ◄ `\[...\]` thành `$$...$$`
        parts[idx] = re.sub(r"\\\((.+?)\\\)", lambda m: f"${m.group(1)}$", part, flags=re.S)  # ◄ `\(...\)` thành `$...$`
    return "".join(parts)  # ◄ ghép lại
````

### Dòng 255–270 — `display_width` và `build_markdown`

```python
def display_width(text: str) -> int:  # ◄ độ rộng hiển thị tính theo ô chữ đơn cách
    """Độ rộng hiển thị theo ô chữ đơn cách: chữ CJK = 2, dấu kết hợp = 0."""
    width = 0  # ◄ tổng độ rộng
    for ch in text:  # ◄ duyệt ký tự
        if unicodedata.combining(ch):  # ◄ dấu kết hợp (dấu thanh tiếng Việt tách rời) không chiếm ô
            continue
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1  # ◄ chữ CJK (rộng, toàn chiều rộng) chiếm 2 ô, ký tự khác 1
    return width


def build_markdown() -> MarkdownIt:  # ◄ dựng bộ phân tích Markdown
    # html=False: thẻ HTML trong câu trả lời hiện dạng chữ, không được diễn giải  # ◄ `html=False`: thẻ HTML thành chữ thường, không bị diễn giải (an toàn)
    md = MarkdownIt("commonmark", {"breaks": True, "html": False})  # ◄ cấu hình `commonmark`; `breaks=True`: xuống dòng đơn trong đoạn thành xuống dòng thật
    md.enable(["table", "strikethrough"])  # ◄ bật thêm bảng và gạch ngang
    md.use(dollarmath_plugin, allow_space=True, double_inline=True)  # ◄ bật công thức `$...$`
    return md  # ◄ trả bộ phân tích
```

### Dòng 273–287 — `_Style`: kiểu chữ bất biến

```python
# ◄ ba dòng chú thích phân vùng "Vẽ vào widget Text"
# =========================================================================== #
# Vẽ vào widget Text
# =========================================================================== #
@dataclass(frozen=True)  # ◄ `frozen=True`: không sửa được sau khi tạo; đổi bằng `dataclasses.replace(...)`, nên có thể đẩy vào ngăn xếp và dùng làm khóa
class _Style:  # ◄ một tổ hợp kiểu chữ
    heading: int = 0  # ◄ cấp tiêu đề (0 = không phải tiêu đề)
    bold: bool = False  # ◄ in đậm
    italic: bool = False  # ◄ in nghiêng
    mono: bool = False  # ◄ phông đơn cách
    math: bool = False  # ◄ công thức
    code: bool = False  # ◄ code trong dòng
    strike: bool = False  # ◄ gạch ngang
    link: Optional[str] = None  # ◄ URL nếu là liên kết
    small: bool = False  # ◄ chữ nhỏ hơn hai điểm

```

### Dòng 289–306 — `MarkdownRenderer.__init__`

```python
class MarkdownRenderer:  # ◄ bộ vẽ Markdown vào một `tk.Text`
    """Chèn Markdown đã định dạng vào cuối một tk.Text. Mọi hàm chạy trên luồng giao diện."""  # ◄ mọi hàm chạy trên luồng giao diện (Tk không an toàn đa luồng)

    def __init__(self, text_widget, scaling: float = 1.0, mode: str = "light"):  # ◄ `scaling` tỉ lệ DPI, `mode` "light"/"dark"
        self.text = text_widget  # ◄ ô Text đích
        self.md = build_markdown()  # ◄ bộ phân tích riêng của bộ vẽ này
        self.scaling = max(0.4, float(scaling))  # ◄ tỉ lệ tối thiểu 0,4 để cỡ chữ không về 0
        self.mode = "dark" if str(mode).lower() == "dark" else "light"  # ◄ chuẩn hóa chế độ
        # ◄ tag phông đã tạo: tên tag -> (họ, thêm px, đậm, nghiêng); cần để cấu hình lại khi đổi DPI
        self._fonts: Dict[str, Tuple[str, int, int, bool, bool]] = {}   # tag -> (family, extra px, ...)
        # ◄ tag lề đã tạo
        self._margins: Dict[str, Tuple[int, bool, int]] = {}            # tag -> (cấp, treo, thêm px)
        # ◄ URL -> tag liên kết (dùng lại)
        self._links: Dict[str, str] = {}                                # URL -> tag (dùng lại khi vẽ lại)
        # ◄ tag tạo theo nội dung, `clear()` xóa
        self._dynamic_tags: List[str] = []                              # tag tạo theo nội dung, clear() sẽ xóa
        self._tag_count = 0  # ◄ bộ đếm để đặt tên tag duy nhất
        self._list_stack: List[Dict] = []  # ◄ ngăn xếp danh sách đang lồng
        self._quote = 0  # ◄ độ sâu trích dẫn
        self._pending_prefix: Optional[str] = None  # ◄ dấu đầu dòng chờ in ra cùng đoạn đầu của mục
        self._item_paragraphs = 0  # ◄ số đoạn đã vẽ trong mục danh sách hiện tại
        self.apply_style()  # ◄ dựng các tag lần đầu
```

### Dòng 308–315 — `_px` và `_font_value`

```python
    # ------------------------------------------------------------ phông & màu
    def _px(self, value: float) -> int:  # ◄ đổi số theo tỉ lệ DPI, tối thiểu 1 pixel
        return max(1, round(value * self.scaling))  # ◄ làm tròn

    def _font_value(self, family: str, extra: int, bold: bool, italic: bool):  # ◄ giá trị phông cho Tk
        size = -max(8, round((BASE_PIXELS + extra) * self.scaling))  # ◄ kích thước âm = pixel, tối thiểu 8
        weight = " ".join(w for w, on in (("bold", bold), ("italic", italic)) if on)  # ◄ chuỗi kiểu chữ "bold italic" hoặc rỗng
        return (family, size, weight) if weight else (family, size)  # ◄ Tk nhận (họ, cỡ) hoặc (họ, cỡ, kiểu)
```

### Dòng 317–354 — `apply_style`: cấu hình lại mọi tag

```python
    def apply_style(self, scaling: Optional[float] = None, mode: Optional[str] = None) -> None:  # ◄ gọi lúc khởi tạo và mỗi khi đổi DPI hay sáng/tối (từ `ChatPage._set_scaling`/`_set_appearance_mode`)
        """Cấu hình (lại) mọi tag theo tỉ lệ DPI và chế độ sáng/tối."""
        if scaling is not None:  # ◄ có tỉ lệ mới
            self.scaling = max(0.4, float(scaling))
        if mode is not None:  # ◄ có chế độ mới
            self.mode = "dark" if str(mode).lower() == "dark" else "light"
        colors = PALETTE[self.mode]  # ◄ bảng màu hiện tại
        t = self.text  # ◄ viết tắt ô Text
        for tag, (family, extra, bold, italic) in self._fonts.items():  # ◄ cấu hình lại tag phông đã tạo theo tỉ lệ mới
            t.tag_configure(tag, font=self._font_value(family, extra, bold, italic))
        for tag, (level, hanging, extra) in self._margins.items():  # ◄ cấu hình lại tag lề
            self._configure_margin(tag, level, hanging, extra)
        t.tag_configure("md_code", background=colors["code_bg"], foreground=colors["code_fg"])  # ◄ chữ code trong dòng
        t.tag_configure("md_codeblock", background=colors["code_bg"], foreground=colors["code_fg"],  # ◄ khối code: nền riêng, lề trái/phải 10 pixel
                        lmargin1=self._px(10), lmargin2=self._px(10), rmargin=self._px(10))
        t.tag_configure("md_muted", foreground=colors["muted"])  # ◄ các tag màu chữ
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
        # Câu hỏi của người dùng: khối nền màu, lùi vào bên phải để phân biệt với câu trả lời  # ◄ câu hỏi của người dùng là khối nền màu có lề
        t.tag_configure("md_bubble", background=colors["bubble"], lmargin1=self._px(10), lmargin2=self._px(10),
                        rmargin=self._px(10), spacing1=self._px(3), spacing3=self._px(3))
        t.tag_configure("md_strike", overstrike=True)  # ◄ gạch ngang
        # Khung bảng ghép từ ký tự kẻ: khoảng cách dòng phải bằng 0 để nét dọc liền nhau
        t.tag_configure("md_table", wrap="none", spacing1=0, spacing2=0, spacing3=0)  # ◄ khung bảng: không giãn dòng để nét dọc liền nhau, và không tự xuống dòng (`wrap="none"`)
        t.tag_configure("md_center", justify="center")  # ◄ canh giữa
        # Tag màu nằm TRÊN tag phông/lề để không bị che
        # ◄ tag màu nằm TRÊN tag phông/lề để màu không bị che (thứ tự ưu tiên của tag Tk theo thứ tự tạo, `tag_raise` nâng lên)
        for tag in ("md_code", "md_codeblock", "md_muted", "md_link", "md_math", "md_cite", "md_quote",
                    "md_border", "md_user", "md_warn", "md_bot", "md_action", "md_bubble"):
            t.tag_raise(tag)  # ◄ nâng từng tag
        t.tag_raise("sel")          # phần đang bôi đen luôn nhìn thấy, kể cả trên nền màu  # ◄ vùng đang bôi đen luôn nhìn thấy
```

### Dòng 356–390 — `_font_tag` và hai hàm lề

```python
    def _font_tag(self, style: _Style) -> str:  # ◄ lấy (hoặc tạo) tag phông cho một kiểu chữ
        if style.mono or style.code:  # ◄ code hoặc bảng dùng phông đơn cách
            family = MONO_FAMILY        # trong bảng kể cả công thức cũng dùng phông đều để thẳng cột
        elif style.math:  # ◄ công thức dùng phông công thức
            family = MATH_FAMILY
        else:  # ◄ còn lại phông thường
            family = SANS_FAMILY
        extra = {1: 8, 2: 5, 3: 3}.get(style.heading, 1 if style.heading else 0)  # ◄ tiêu đề cấp 1/2/3 lớn hơn 8/5/3 pixel; cấp khác +1
        if style.small:  # ◄ chữ nhỏ
            extra -= 2
        bold = style.bold or style.heading > 0  # ◄ tiêu đề luôn đậm
        italic = style.italic or (style.math and not style.heading)  # ◄ công thức mặc định nghiêng
        tag = f"mdf_{family.split()[0]}_{extra}_{int(bold)}{int(italic)}"  # ◄ tên tag duy nhất theo tổ hợp (họ, thêm px, đậm, nghiêng)
        if tag not in self._fonts:  # ◄ tag chưa tồn tại
            self._fonts[tag] = (family, extra, bold, italic)  # ◄ ghi nhận
            self.text.tag_configure(tag, font=self._font_value(family, extra, bold, italic))  # ◄ cấu hình phông
            self.text.tag_lower(tag)  # ◄ hạ xuống đáy thứ tự ưu tiên để tag màu đè lên
        return tag

    def _configure_margin(self, tag: str, level: int, hanging: bool, extra: int) -> None:  # ◄ đặt lề cho một tag
        base = self._px(INDENT_PIXELS * level + extra)  # ◄ lề cơ sở theo cấp thụt và phần cộng thêm
        # ◄ `lmargin1` lề dòng đầu, `lmargin2` lề dòng nối tiếp; mục danh sách "treo" thêm 18 pixel
        self.text.tag_configure(tag, lmargin1=base, lmargin2=base + (self._px(18) if hanging else 0))

    def _margin_tag(self, hanging: bool = False, extra: int = 0) -> Optional[str]:  # ◄ lấy tag lề phù hợp
        level = len(self._list_stack) + self._quote  # ◄ cấp thụt = số cấp danh sách + số cấp trích dẫn
        if level == 0 and not extra:  # ◄ không thụt và không thêm thì không cần tag
            return None
        # Mục danh sách: dòng đầu bắt đầu ở cột dấu đầu dòng, dòng xuống hàng thụt vào cột chữ  # ◄ mục danh sách: dòng đầu từ cột dấu đầu dòng, dòng nối tiếp thụt vào cột chữ
        lvl = level - 1 if (hanging and self._list_stack) else level  # ◄ mục treo trừ một cấp (dấu đầu dòng nằm ở cấp ngoài)
        tag = f"mdm_{lvl}_{int(hanging)}_{extra}"  # ◄ tên tag theo (cấp, treo, thêm)
        if tag not in self._margins:  # ◄ chưa có
            self._margins[tag] = (lvl, hanging, extra)  # ◄ ghi nhận
            self._configure_margin(tag, lvl, hanging, extra)  # ◄ cấu hình
            self.text.tag_lower(tag)  # ◄ hạ ưu tiên
        return tag  # ◄ trả tag
```

### Dòng 392–413 — Chèn chữ: `insert`, `write`, `gap`, `bubble`, `action`

```python
    # ------------------------------------------------------------ chèn chữ
    def insert(self, text: str, *tags: Optional[str]) -> None:  # ◄ chèn chữ thường có tag
        """Chèn chữ thường (không phân tích Markdown) với các tag cho trước."""
        self.text.insert("end", text, tuple(tag for tag in tags if tag))  # ◄ lọc tag rỗng rồi chèn vào cuối

    # ◄ chèn chữ bằng phông chuẩn (nhãn "Bạn", nguồn, cảnh báo)
    def write(self, text: str, *tags: Optional[str], bold: bool = False, small: bool = False) -> None:
        """Chèn chữ thường bằng phông chuẩn của khung chat (nhãn "Bạn", nguồn, cảnh báo...)."""
        self.insert(text, self._font_tag(_Style(bold=bold, small=small)), *tags)  # ◄ tag phông theo `bold`/`small` rồi tag người gọi truyền

    def gap(self) -> None:  # ◄ khoảng trống thấp giữa hai tin
        """Khoảng trống thấp giữa hai tin nhắn."""
        self._gap()

    def bubble(self, text: str) -> None:  # ◄ câu hỏi người dùng trong khối nền màu, giữ nguyên chữ (không phân tích Markdown)
        """Câu hỏi của người dùng trong khối nền màu (giữ nguyên chữ, không phân tích Markdown)."""
        self.insert(f"{text}\n", self._font_tag(_Style()), "md_bubble")  # ◄ thêm xuống dòng cuối

    def action(self, label: str, command: Callable[[], None]) -> None:  # ◄ chữ bấm được (như "Sao chép", "Thử lại")
        """Chữ bấm được trong khung (ví dụ "Sao chép", "Thử lại"), không xuống dòng."""
        tag = self._new_tag("mdact")  # ◄ tag duy nhất cho nút
        self._bind_click(tag, lambda _event: command())  # ◄ gắn xử lý bấm chuột trái
        self.insert(label, self._font_tag(_Style(small=True)), "md_action", tag)  # ◄ chèn chữ với tag màu và tag riêng
```

### Dòng 415–447 — Xóa, đánh dấu khối

```python
    # ------------------------------------------------------------ xóa / đánh dấu
    def clear(self) -> None:  # ◄ xóa hết
        """Xóa toàn bộ nội dung và các tag gắn với nội dung (liên kết, nút, khối)."""
        self.text.delete("1.0", "end")  # ◄ xóa toàn bộ nội dung
        if self._dynamic_tags:  # ◄ có tag động
            self.text.tag_delete(*self._dynamic_tags)  # ◄ xóa các tag đó (cùng cách gắn sự kiện)
        self._dynamic_tags.clear()  # ◄ xóa danh sách
        self._links.clear()  # ◄ xóa bảng liên kết
        self.text.configure(cursor="")  # ◄ trả con trỏ chuột về mặc định

    def truncate(self, index: str) -> None:  # ◄ xóa từ một chỉ số tới cuối
        """
        Xóa từ `index` tới cuối.
        Phải xóa tới "end-1c", KHÔNG phải "end": khi vị trí đầu nằm ở đầu dòng, Tk coi delete(..., "end") là
        xóa trọn các dòng nên xóa luôn dấu xuống dòng PHÍA TRƯỚC -> chữ vẽ sau đó dính vào dòng trên
        (lỗi câu trả lời dính liền với chữ "Chatbot").
        """
        self.text.delete(index, "end-1c")  # ◄ xóa tới `end-1c`, không phải `end`, để khỏi nuốt dấu xuống dòng phía trước

    def begin_block(self) -> str:  # ◄ vị trí hiện tại, dùng cho `end_block`
        """Vị trí hiện tại, dùng cho end_block()."""
        return self.text.index("end-1c")  # ◄ chỉ số cuối (trước ký tự xuống dòng cuối)

    def end_block(self, start: str) -> str:  # ◄ gắn tag cho một đoạn
        """Gắn một tag cho đoạn từ `start` tới cuối; trả tên tag (dùng với block_text)."""
        tag = self._new_tag("mdblock")  # ◄ tag mới
        self.text.tag_add(tag, start, "end-1c")  # ◄ gắn từ `start` tới cuối
        return tag  # ◄ trả tên tag

    def block_text(self, tag: str) -> str:  # ◄ chữ hiển thị của một khối (không có ký tự Markdown)
        """Chữ đang hiển thị của một khối (đã bỏ ký tự Markdown)."""
        ranges = self.text.tag_ranges(tag)  # ◄ các khoảng đã gắn tag
        return self.text.get(ranges[0], ranges[-1]).strip() if ranges else ""  # ◄ lấy từ đầu khoảng đầu tới cuối khoảng cuối
```

**Vì sao viết như vậy.** Chú thích dài ở `truncate` ghi lại một lỗi thật: xóa tới `"end"` khi vị trí đầu ở đầu dòng làm Tk xóa luôn dấu xuống dòng ngay phía trước, nên chữ vẽ lại dính vào nhãn "Chatbot". `ChatPage._replace_answer` gọi `truncate(mark)` rồi vẽ lại, nên điểm này quyết định việc stream hiển thị đúng.

### Dòng 449–492 — `_new_tag`, `_bind_click`, `_put`, `_link_tag`

```python
    def _new_tag(self, prefix: str) -> str:  # ◄ tạo tên tag duy nhất
        self._tag_count += 1  # ◄ tăng bộ đếm
        tag = f"{prefix}_{self._tag_count}"  # ◄ ghép tên
        self._dynamic_tags.append(tag)  # ◄ ghi vào danh sách để `clear()` dọn
        return tag  # ◄ trả tên

    def _bind_click(self, tag: str, handler: Callable) -> None:  # ◄ gắn chuột lên một tag
        self.text.tag_bind(tag, "<Button-1>", handler)  # ◄ bấm trái chạy `handler`
        self.text.tag_bind(tag, "<Enter>", lambda _e: self.text.configure(cursor="hand2"))  # ◄ rê vào: con trỏ bàn tay
        self.text.tag_bind(tag, "<Leave>", lambda _e: self.text.configure(cursor=""))  # ◄ rời ra: con trỏ thường

    def _put(self, text: str, style: _Style, block_tags: Tuple[str, ...] = ()) -> None:  # ◄ chèn một mẩu chữ theo kiểu
        if not text:  # ◄ chữ rỗng thì thôi
            return
        tags = [self._font_tag(style), *block_tags]  # ◄ tag phông cộng tag khối
        if style.code:  # ◄ code
            tags.append("md_code")
        if style.math:  # ◄ công thức
            tags.append("md_math")
        if style.strike:  # ◄ gạch ngang
            tags.append("md_strike")
        if style.heading:  # ◄ tiêu đề
            tags.append("md_heading")
        if style.link:  # ◄ liên kết
            tags += ["md_link", self._link_tag(style.link)]
        if style.code or style.math or style.mono or style.link:  # ◄ code, công thức, đơn cách, liên kết không tô số trích nguồn
            self.insert(text, *tags)
            return
        # Tô màu số trích nguồn [1], [2-3]  # ◄ tô màu số trích nguồn `[1]`
        pos = 0
        for match in _CITE.finditer(text):  # ◄ tìm từng số trích nguồn
            self.insert(text[pos:match.start()], *tags)
            self.insert(match.group(0), *tags, "md_cite")
            pos = match.end()
        self.insert(text[pos:], *tags)  # ◄ chèn phần chữ còn lại sau số trích nguồn cuối

    def _link_tag(self, url: str) -> str:  # ◄ lấy hoặc tạo tag bấm mở liên kết; mỗi URL một tag vì câu đang stream vẽ lại nhiều lần mỗi giây
        """Tag bấm mở liên kết. Mỗi URL một tag: câu trả lời đang stream được vẽ lại nhiều lần mỗi giây."""
        if url in self._links:  # ◄ đã có
            return self._links[url]
        tag = self._links[url] = self._new_tag("mdlink")  # ◄ tạo và nhớ
        if re.match(r"^https?://", url or "", re.I):  # ◄ chỉ cho bấm với `http`/`https`, ngăn các giao thức khác (`file:`, `javascript:`...)
            self._bind_click(tag, lambda _e, u=url: webbrowser.open(u))  # ◄ `u=url` buộc giá trị của lần lặp vào lambda; mở trình duyệt mặc định
        return tag
```

### Dòng 494–529 — `_inline`: vẽ chữ trong dòng

```python
    # ------------------------------------------------------------ inline
    def _inline(self, children, base: _Style, block_tags: Tuple[str, ...] = ()) -> None:  # ◄ duyệt các token inline của markdown-it
        stack = [base]  # ◄ ngăn xếp kiểu chữ; phần tử cuối là kiểu hiện tại
        link_urls: List[str] = []  # ◄ danh sách URL đã gặp
        for tok in children or []:  # ◄ duyệt token
            cur = stack[-1]  # ◄ kiểu hiện tại
            kind = tok.type  # ◄ loại token
            if kind == "text":  # ◄ chữ thường
                self._put(tok.content, cur, block_tags)
            elif kind in ("softbreak", "hardbreak"):  # ◄ xuống dòng mềm/cứng
                self._put("\n", cur, block_tags)
            elif kind == "strong_open":  # ◄ mở đậm: đẩy bản sao kiểu có `bold=True`
                stack.append(replace(cur, bold=True))
            elif kind == "em_open":  # ◄ mở nghiêng
                stack.append(replace(cur, italic=True))
            elif kind == "s_open":  # ◄ mở gạch ngang
                stack.append(replace(cur, strike=True))
            elif kind == "link_open":  # ◄ mở liên kết
                url = tok.attrGet("href") or ""  # ◄ lấy địa chỉ
                link_urls.append(url)
                stack.append(replace(cur, link=url))  # ◄ đẩy kiểu có liên kết
            elif kind in ("strong_close", "em_close", "s_close", "link_close"):  # ◄ đóng: bỏ phần tử trên cùng, trừ kiểu nền
                if len(stack) > 1:
                    stack.pop()
            elif kind == "code_inline":  # ◄ code trong dòng: thêm dấu cách hai bên cho dễ nhìn
                self._put(f" {tok.content} ", replace(cur, code=True), block_tags)
            elif kind in ("math_inline", "math_inline_double"):  # ◄ công thức trong dòng
                self._put(latex_to_text(tok.content), replace(cur, math=True), block_tags)  # ◄ đổi LaTeX sang chữ rồi vẽ
            elif kind == "image":  # ◄ ảnh: Tk không hiện ảnh nên ghi "[Hình: ...]" nghiêng, mờ
                alt = tok.content or (tok.attrGet("alt") or "")
                self._put(f"[Hình: {alt}]", replace(cur, italic=True), block_tags + ("md_muted",))
            elif kind == "html_inline":  # ◄ HTML trong dòng: hiện như chữ (vì `html=False` thường không tới đây)
                self._put(tok.content, cur, block_tags)
            else:  # ◄ loại token khác: hiện nội dung nếu có
                if tok.content:
                    self._put(tok.content, cur, block_tags)
```

### Dòng 531–546 — `_plain`

```python
    @staticmethod  # ◄ `staticmethod`: không cần `self`
    def _plain(children) -> str:  # ◄ chữ thuần của một đoạn inline
        """Chữ thuần của một đoạn inline (để tính độ rộng cột bảng)."""  # ◄ dùng tính độ rộng cột bảng; phải cho cùng kết quả với `_inline` để bảng thẳng cột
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
```

### Dòng 548–570 — `_gap`, `_flush_prefix`, `render`

```python
    # ------------------------------------------------------------ block
    def _gap(self) -> None:  # ◄ một dòng trống thấp
        """Một dòng trống thấp giữa các khối."""
        self.insert("\n", self._font_tag(_Style(small=True)))  # ◄ ký tự xuống dòng với phông nhỏ (thấp)

    def _flush_prefix(self) -> None:  # ◄ in dấu đầu dòng đang chờ
        if self._pending_prefix is not None:  # ◄ có dấu chờ
            # ◄ in dấu (số hoặc ký hiệu) với lề "treo"
            self._put(self._pending_prefix, _Style(), tuple(t for t in (self._margin_tag(hanging=True),) if t))
            self._pending_prefix = None  # ◄ xóa dấu chờ

    def render(self, markdown_text: str, base_tags: Tuple[str, ...] = ()) -> None:  # ◄ hàm công khai: phân tích rồi vẽ vào cuối
        """Phân tích `markdown_text` và chèn vào cuối widget."""
        text = normalize_math_delimiters((markdown_text or "").replace("\r\n", "\n"))  # ◄ chuẩn hóa dấu công thức và xuống dòng `\r\n`
        try:  # ◄ thử phân tích
            tokens = self.md.parse(text)  # ◄ `parse` trả danh sách token phẳng
        except Exception:  # pylint: disable=broad-except  # ◄ thư viện lỗi thì rơi về hiện chữ thô
            logger.exception("Không phân tích được Markdown; hiển thị dạng chữ thường")  # ◄ ghi cả traceback để dễ gỡ
            self.insert(text + "\n", self._font_tag(_Style()), *base_tags)  # ◄ chèn nguyên văn
            return
        self._list_stack, self._quote, self._pending_prefix = [], 0, None  # ◄ đặt lại trạng thái lồng
        i = 0  # ◄ chỉ số token
        while i < len(tokens):  # ◄ vẽ lần lượt từng khối
            i = self._block(tokens, i, base_tags)  # ◄ `_block` trả chỉ số token kế tiếp
```

### Dòng 572–602 — `_block`: tiêu đề và đoạn văn

```python
    # ◄ vẽ một khối bắt đầu từ token `i`, trả vị trí token kế tiếp
    def _block(self, tokens, i: int, base_tags: Tuple[str, ...]) -> int:   # noqa: C901 – một bảng phân nhánh
        tok = tokens[i]  # ◄ token hiện tại
        kind = tok.type  # ◄ loại
        quote_tags = ("md_quote",) if self._quote else ()  # ◄ trong trích dẫn thì thêm tag màu trích dẫn

        if kind == "heading_open":  # ◄ tiêu đề `h1`..`h6`
            level = int(tok.tag[1]) if tok.tag[1:].isdigit() else 1  # ◄ cấp từ tên thẻ
            self._flush_prefix()  # ◄ in dấu chờ nếu có
            inline = tokens[i + 1]  # ◄ token ngay sau là `inline` chứa nội dung
            margin = self._margin_tag()  # ◄ tag lề
            tags = tuple(t for t in (margin,) if t) + base_tags + quote_tags  # ◄ các tag chung cho dòng
            self._inline(inline.children, _Style(heading=level), tags)  # ◄ vẽ chữ tiêu đề
            self.insert("\n", self._font_tag(_Style(heading=level)), *tags)  # ◄ xuống dòng
            return i + 3  # ◄ bỏ 3 token (mở, inline, đóng)

        if kind == "paragraph_open":  # ◄ đoạn văn
            in_list = bool(self._list_stack)  # ◄ đang trong danh sách
            first_in_item = in_list and self._item_paragraphs == 0  # ◄ đoạn đầu tiên của mục
            if in_list:  # ◄ tính số đoạn
                self._item_paragraphs += 1
            margin = self._margin_tag(hanging=first_in_item) if in_list else self._margin_tag()  # ◄ đoạn đầu của mục thì lề "treo"
            if first_in_item:  # ◄ đoạn đầu in dấu đầu dòng
                self._flush_prefix()
            tags = tuple(t for t in (margin,) if t) + base_tags + quote_tags  # ◄ tag chung
            if self._quote:                              # vạch đánh dấu đoạn trích dẫn  # ◄ trong trích dẫn có vạch dọc
                self.insert("▍ ", self._font_tag(_Style()), "md_border", *tags)  # ◄ in vạch "▍"
            self._inline(tokens[i + 1].children, _Style(), tags)  # ◄ vẽ chữ
            self.insert("\n", self._font_tag(_Style()), *tags)  # ◄ xuống dòng
            if not tok.hidden and not in_list:          # đoạn văn thường: cách một dòng thấp  # ◄ đoạn văn thường (không ẩn, ngoài danh sách) cách một dòng thấp
                self._gap()
            return i + 3  # ◄ bỏ 3 token
```

### Dòng 604–643 — `_block`: danh sách, mục, trích dẫn

```python
        if kind in ("bullet_list_open", "ordered_list_open"):  # ◄ mở danh sách
            if self._pending_prefix is not None:        # mục chứa ngay một danh sách con  # ◄ mục chứa ngay danh sách con: in dấu của nó rồi xuống dòng
                self._flush_prefix()
                self.insert("\n")
            start = int(tok.attrGet("start") or 1) if kind == "ordered_list_open" else 1  # ◄ số bắt đầu của danh sách đánh số
            self._list_stack.append({"ordered": kind == "ordered_list_open", "n": start})  # ◄ đẩy thông tin danh sách vào ngăn xếp
            return i + 1

        if kind in ("bullet_list_close", "ordered_list_close"):  # ◄ đóng danh sách
            self._list_stack.pop()  # ◄ bỏ khỏi ngăn xếp
            if not self._list_stack:  # ◄ danh sách ngoài cùng đóng thì cách một dòng thấp
                self._gap()
            return i + 1

        if kind == "list_item_open":  # ◄ mở mục
            info = self._list_stack[-1] if self._list_stack else {"ordered": False, "n": 1}  # ◄ thông tin danh sách hiện tại
            depth = len(self._list_stack) - 1  # ◄ độ sâu
            if info["ordered"]:  # ◄ danh sách đánh số
                number = tok.info if (tok.info or "").isdigit() else str(info["n"])  # ◄ lấy số từ token nếu hợp lệ, không thì dùng bộ đếm
                self._pending_prefix = f"{number}. "  # ◄ dấu chờ "1. "
                info["n"] = int(number) + 1  # ◄ tăng bộ đếm
            else:
                self._pending_prefix = f"{BULLETS[depth % len(BULLETS)]} "  # ◄ danh sách gạch đầu dòng: ký hiệu theo độ sâu
            self._item_paragraphs = 0  # ◄ bắt đầu đếm đoạn của mục
            return i + 1

        if kind == "list_item_close":  # ◄ đóng mục
            if self._pending_prefix is not None:        # mục rỗng  # ◄ mục rỗng
                self._flush_prefix()
                self.insert("\n")
            return i + 1

        if kind == "blockquote_open":  # ◄ mở trích dẫn
            self._flush_prefix()
            self._quote += 1  # ◄ tăng độ sâu
            return i + 1

        if kind == "blockquote_close":  # ◄ đóng trích dẫn
            self._quote = max(0, self._quote - 1)  # ◄ giảm, không xuống dưới 0
            return i + 1
```

### Dòng 645–686 — `_block`: code, công thức, đường kẻ, bảng, khác

```python
        if kind in ("fence", "code_block"):  # ◄ khối code
            self._flush_prefix()  # ◄ in dấu chờ
            if self._list_stack or self._quote:  # ◄ code trong danh sách/trích dẫn thì xuống dòng trước
                self.insert("\n")
            margin = self._margin_tag()  # ◄ lề
            lang = (tok.info or "").strip().split(" ")[0]  # ◄ nhãn ngôn ngữ (từ dòng ba backtick)
            if lang:  # ◄ có nhãn
                # ◄ in nhãn nhỏ mờ
                self._put(f"{lang}\n", _Style(small=True), tuple(t for t in (margin, "md_muted") if t))
            code = tok.content.rstrip("\n")  # ◄ bỏ xuống dòng cuối
            tags = tuple(t for t in (margin,) if t) + ("md_codeblock",)  # ◄ tag khối code
            for line in code.split("\n"):  # ◄ từng dòng code
                self.insert(f" {line}\n", self._font_tag(_Style(mono=True)), *tags)  # ◄ mỗi dòng có một dấu cách đầu cho thoáng, phông đơn cách
            self._gap()  # ◄ khoảng trống
            return i + 1  # ◄ bỏ 1 token

        if kind == "math_block":  # ◄ công thức khối `$$...$$`
            self._flush_prefix()
            self._put(latex_to_text(tok.content), _Style(math=True, heading=0),  # ◄ đổi sang chữ và canh giữa
                      ("md_center",) + base_tags)
            self.insert("\n", self._font_tag(_Style()))  # ◄ xuống dòng
            self._gap()
            return i + 1

        if kind == "hr":  # ◄ đường kẻ ngang `---`
            self._flush_prefix()
            self.insert("─" * 48 + "\n", self._font_tag(_Style()), "md_border", "md_center")  # ◄ 48 ký tự kẻ
            return i + 1

        if kind == "table_open":  # ◄ bảng
            self._flush_prefix()
            return self._table(tokens, i)  # ◄ giao cho `_table`

        if kind == "html_block":  # ◄ khối HTML: hiện như chữ
            self._put(tok.content, _Style(), base_tags)
            return i + 1

        if kind == "inline":                            # inline đứng riêng (hiếm)  # ◄ inline đứng riêng (hiếm)
            self._inline(tok.children, _Style(), base_tags)
            self.insert("\n")
            return i + 1

        return i + 1  # ◄ loại không biết: bỏ qua, đi tiếp
```

### Dòng 688–727 — `_table`: gom dữ liệu và tính độ rộng cột

```python
    # ------------------------------------------------------------ bảng
    def _table(self, tokens, i: int) -> int:  # ◄ vẽ bảng bằng ký tự kẻ khung; trả vị trí token kế
        rows: List[Tuple[bool, List]] = []  # ◄ danh sách (có phải hàng tiêu đề, danh sách ô)
        aligns: List[str] = []  # ◄ căn lề các cột
        header = False  # ◄ đang ở phần tiêu đề
        current: Optional[List] = None  # ◄ hàng đang gom
        i += 1  # ◄ bỏ qua token `table_open`
        while i < len(tokens) and tokens[i].type != "table_close":  # ◄ duyệt tới `table_close`
            tok = tokens[i]
            if tok.type == "thead_open":  # ◄ mở phần tiêu đề
                header = True
            elif tok.type == "thead_close":  # ◄ đóng
                header = False
            elif tok.type == "tr_open":  # ◄ mở hàng
                current = []
            elif tok.type == "tr_close" and current is not None:  # ◄ đóng hàng: lưu
                rows.append((header, current))
                current = None
            elif tok.type in ("th_open", "td_open") and current is not None:  # ◄ ô tiêu đề hoặc ô dữ liệu
                style = tok.attrGet("style") or ""  # ◄ kiểu căn lề của markdown-it nằm trong thuộc tính `style`
                align = "center" if "center" in style else "right" if "right" in style else "left"  # ◄ `center`, `right` hoặc `left`
                if header:  # ◄ chỉ ghi nhận từ hàng tiêu đề
                    aligns.append(align)
                current.append((tokens[i + 1].children, align))  # ◄ lưu (token inline, căn lề)
            i += 1
        if not rows:  # ◄ bảng rỗng
            return i + 1
        ncols = max(len(cells) for _h, cells in rows)  # ◄ số cột lớn nhất
        widths = [0] * ncols  # ◄ bề rộng mỗi cột
        for _h, cells in rows:  # ◄ duyệt từng ô
            for c, (children, _a) in enumerate(cells):
                widths[c] = max(widths[c], display_width(self._plain(children)), 1)  # ◄ bề rộng cột = ô rộng nhất (theo `display_width`, tối thiểu 1)

        margin = self._margin_tag()  # ◄ lề
        border_font = self._font_tag(_Style(mono=True))  # ◄ phông viền
        line_tags = tuple(t for t in (margin, "md_table") if t)  # ◄ tag của mọi dòng bảng

        def border(left: str, mid: str, right: str) -> None:  # ◄ hàm vẽ một đường viền ngang
            self.insert(left + mid.join("─" * (w + 2) for w in widths) + right + "\n",  # ◄ mỗi cột có rộng+2 ký tự "─" (để chừa một dấu cách hai bên)
                        border_font, "md_border", *line_tags)
```

### Dòng 729–745 — `_table`: vẽ từng hàng

```python
        border("┌", "┬", "┐")  # ◄ viền trên
        for r, (is_header, cells) in enumerate(rows):  # ◄ từng hàng
            self.insert("│", border_font, "md_border", *line_tags)  # ◄ viền trái
            for c in range(ncols):  # ◄ từng cột
                children, align = cells[c] if c < len(cells) else ([], "left")  # ◄ hàng thiếu ô thì điền ô rỗng
                pad = widths[c] - display_width(self._plain(children))  # ◄ số dấu cách cần bù
                left = pad // 2 if align == "center" else pad if align == "right" else 0  # ◄ canh giữa, phải hoặc trái
                self.insert(" " + " " * left, border_font, *line_tags)  # ◄ dấu cách đầu và phần bù trái
                self._inline(children, _Style(mono=True, bold=is_header), line_tags)  # ◄ vẽ nội dung ô bằng phông đơn cách, đậm nếu là tiêu đề
                self.insert(" " * (pad - left) + " ", border_font, *line_tags)  # ◄ bù phải
                self.insert("│", border_font, "md_border", *line_tags)  # ◄ viền phải
            self.insert("\n", border_font, *line_tags)  # ◄ xuống dòng
            if is_header and r + 1 < len(rows) and not rows[r + 1][0]:  # ◄ sau hàng tiêu đề là đường kẻ ngăn
                border("├", "┼", "┤")
        border("└", "┴", "┘")  # ◄ viền dưới
        self._gap()  # ◄ khoảng trống
        return i + 1  # ◄ trả vị trí token kế (bỏ `table_close`)
```

**Tóm tắt luồng chạy**
- `ChatPage.__init__` tạo `MarkdownRenderer(ô Text, scaling, mode)`; `__init__` gọi `apply_style` dựng mọi tag.
- Câu trả lời đang stream: `ChatPage._redraw_stream` gọi `truncate(mốc)` rồi `render(văn bản)` nhiều lần.
- `render`: `normalize_math_delimiters` -> `MarkdownIt.parse` ra danh sách token -> vòng lặp `_block` theo từng khối.
- `_block` gọi `_inline` cho chữ trong khối; `_inline` gọi `_put`, và `_put` chèn chữ kèm tag phông, màu, lề.
- Công thức đi qua `latex_to_text` rồi vẽ như chữ thường; bảng đi qua `_table` bằng ký tự `┌─┬┐│`.
- Đổi DPI hoặc sáng/tối: `ChatPage` gọi `apply_style(...)`, mọi tag được cấu hình lại, nội dung giữ nguyên.

**Lưu ý khi sửa tệp này**
- Thêm kiểu chữ mới vào `_Style` thì phải thêm vào `_font_tag` (tên tag) nếu nó đổi phông, nếu không các kiểu khác nhau sẽ dùng chung một tag.
- Tag màu phải được `tag_raise` ở cuối `apply_style`, nếu không tag phông/lề che mất màu.
- `_plain` và `_inline` phải cho cùng độ dài chữ; lệch nhau làm bảng lệch cột.
- Tag động (`mdlink_`, `mdact_`, `mdblock_`) chỉ được dọn trong `clear()`; `truncate()` không xóa chúng nên mỗi lần vẽ lại câu đang stream có thể để lại tag mồ côi cho tới lần `clear()` kế tiếp.


## `src/services/chatbot_client.py`

**Vai trò.** Máy khách (client) gọi REST API của máy chủ Chatbot thay mặt người dùng đang đăng nhập. Địa chỉ máy chủ lấy từ biến `CHATBOT_API_URL` trong `.env` (đọc bằng `env_text` của [`src/core/env.py`](../../src/core/env.py)); mỗi lệnh gọi gửi kèm token phiên đăng nhập của phần mềm trong header `Authorization: Bearer <token>`. Người gọi duy nhất là trang Trò chuyện [`src/gui/chat_window.py`](../../src/gui/chat_window.py), luôn chạy ở luồng nền qua `BasePage.run_async`. Tệp còn chạy được độc lập (`python -m services.chatbot_client`) để thử nhanh địa chỉ cấu hình; hướng dẫn cho người dùng ở `docs/HUONG_DAN_CHATBOT.md`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Hằng số | 48–54 | Tiền tố API, các mức timeout |
| Các lớp lỗi `Chatbot*` | 60–89 | Phân loại lỗi để giao diện xử lý khác nhau |
| `normalize_url`, `chatbot_url`, `is_internal_host`, `_read_timeout` | 95–145 | Đọc và chuẩn hóa cấu hình |
| `ChatbotClient.__init__`, `from_env` | 159–178 | Tạo phiên HTTP |
| `_headers`, `_detail`, `_raise_for`, `_send`, `_request`, `_body` | 181–287 | Gửi yêu cầu, đổi lỗi mạng/HTTP thành lỗi tiếng Việt |
| `health`, `connect`, `me` | 299–342 | Kiểm tra máy chủ và token |
| `list_conversations` ... `admin_get_conversation` | 344–375 | Các lệnh quản lý cuộc trò chuyện |
| `ask_stream`, `cancel`, `_dispatch` | 378–473 | Hỏi dạng stream (SSE), ngắt giữa chừng |
| `_socket_of`, `_shorten`, `_sse_events`, `main` | 482–540 | Hàm phụ, tách luồng SSE, chạy thử |

### Dòng 1–30 — Docstring đầu tệp

```python
# ◄ mô tả cách đổi máy chủ (CHATBOT_API_URL), cách xác thực bằng token phiên, các loại lỗi
"""
Client gọi REST API của Chatbot (dự án AI_chatbot, endpoint /api/v1).

ĐỔI MÁY CHỦ CHATBOT: chỉ sửa MỘT dòng trong .env của app rồi mở lại app
    CHATBOT_API_URL=http://<máy chủ>:<cổng>
    Hướng dẫn đầy đủ: docs/HUONG_DAN_CHATBOT.md. Thử nhanh địa chỉ đang cấu hình (không cần đăng nhập):
        cd src && python -m services.chatbot_client

XÁC THỰC
    Mọi lệnh gọi gửi kèm header "Authorization: Bearer <token>", trong đó token là
    token phiên đăng nhập của CHÍNH app này (AuthSession.token). Server Chatbot băm
    token bằng SHA-256 rồi tra trong CSDL của app (procedure dbo.usp_Chatbot_ResolveSession)
    để biết người dùng là ai -> mỗi người chỉ thấy cuộc trò chuyện của mình. App KHÔNG gửi
    user_id: server bỏ qua user_id do client gửi.

CẤU HÌNH (.env của app)
    CHATBOT_API_URL=http://172.16.34.250:8090     (thiếu http:// hay thừa /api/v1 đều tự sửa)
    CHATBOT_TIMEOUT=300                            (tùy chọn: giây chờ tối đa giữa hai lần nhận dữ liệu)

LỖI (đều là ChatbotError, thông báo tiếng Việt hiển thị thẳng cho người dùng được)
    ChatbotConfigError   : địa chỉ sai / không phải máy chủ Chatbot / server chưa bật chế độ cần thiết
    ChatbotAuthError     : 401 – token sai/hết hạn/đã đăng xuất -> người dùng cần đăng nhập lại
    ChatbotUnavailable   : không kết nối được / quá thời gian chờ / server báo 502, 503, 504 -> thử lại được
    ChatbotInterrupted   : (là ChatbotUnavailable) mất kết nối khi câu trả lời mới về một phần
    ChatbotNotFound      : 404 – cuộc trò chuyện không còn
    ChatbotClosed        : 410 – cuộc trò chuyện đã lưu trữ/hết hạn, cần tạo cuộc mới
    KHÔNG ghi token hay nội dung hội thoại vào log.

Mọi hàm ở đây GỌI MẠNG -> chỉ gọi trong luồng nền (BasePage.run_async). Riêng cancel() gọi được từ mọi luồng.
"""
```

Ý nghĩa xác thực: phần mềm **không gửi `user_id`**. Máy chủ Chatbot băm token bằng SHA-256 rồi tra trong CSDL của app (procedure `dbo.usp_Chatbot_ResolveSession`) để biết là ai, nên người này không thể xem hội thoại của người kia dù sửa client.

### Dòng 31–54 — Import và hằng số

```python
from __future__ import annotations  # ◄ cho phép gợi ý kiểu dùng tên khai báo sau

import ipaddress  # ◄ `ipaddress` phân loại địa chỉ IP riêng/công cộng
import json  # ◄ đọc/ghi JSON của sự kiện stream
import logging  # ◄ ghi nhật ký (không ghi token hay nội dung hội thoại)
import re  # ◄ biểu thức chính quy
import socket  # ◄ `socket` dùng khi ngắt kết nối giữa chừng
import threading  # ◄ `threading.Lock` bảo vệ phản hồi đang stream
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple  # ◄ các kiểu gợi ý
from urllib.parse import urlsplit  # ◄ `urlsplit` tách địa chỉ thành phần

import requests  # ◄ thư viện HTTP `requests`

from core.env import env_text  # ◄ đọc biến môi trường (đã nạp các tệp .env)

logger = logging.getLogger(__name__)  # ◄ logger của tệp

API_PREFIX = "/api/v1"  # ◄ tiền tố mọi đường dẫn API
CONNECT_TIMEOUT = 5          # giây chờ kết nối tới server  # ◄ chờ kết nối tối đa 5 giây
HEALTH_READ_TIMEOUT = 10     # giây chờ /health (không đụng tới CSDL nên phải nhanh)  # ◄ `/health` không đụng CSDL nên phải trả nhanh
SHORT_READ_TIMEOUT = 30      # giây chờ các lệnh thường (danh sách, đổi tên...)  # ◄ lệnh thường (danh sách, đổi tên) chờ tối đa 30 giây
DEFAULT_READ_TIMEOUT = 300   # giây chờ dữ liệu khi hỏi (một câu trả lời của LLM có thể khá lâu)  # ◄ hỏi thì chờ dữ liệu tối đa 300 giây vì LLM có thể nghĩ lâu
MAX_DETAIL = 300             # cắt bớt thông báo lỗi dài của server  # ◄ cắt thông báo lỗi dài của server còn 300 ký tự
LOG_HINT = "Chi tiết lỗi xem trong logs\\<ngày>\\api.log trên máy chạy Chatbot."  # ◄ gợi ý người dùng xem nhật ký trên máy Chatbot (ghi `logs\<ngày>\api.log`)
```

### Dòng 57–89 — Các lớp lỗi

```python
# ◄ ba dòng chú thích phân vùng "Lỗi"
# --------------------------------------------------------------------------- #
# Lỗi
# --------------------------------------------------------------------------- #
class ChatbotError(RuntimeError):  # ◄ gốc của mọi lỗi Chatbot, kế thừa `RuntimeError`
    """Lỗi khi gọi Chatbot; `status` là mã HTTP (0 = không có phản hồi HTTP)."""

    def __init__(self, message: str, status: int = 0):  # ◄ `status` là mã HTTP; 0 nghĩa là không có phản hồi HTTP
        super().__init__(message)
        self.status = status  # ◄ lưu mã để giao diện ghi nhật ký


class ChatbotConfigError(ChatbotError):  # ◄ sai cấu hình: thử lại không giúp được
    """Cấu hình sai (địa chỉ hoặc server): thử lại không giúp được, phải sửa cấu hình."""


class ChatbotAuthError(ChatbotError):  # ◄ token không hợp lệ (HTTP 401)
    """Token không hợp lệ / hết hạn: người dùng cần đăng nhập lại."""


class ChatbotUnavailable(ChatbotError):  # ◄ máy chủ không trả lời hoặc tạm thời không phục vụ
    """Server Chatbot không trả lời hoặc tạm thời không phục vụ được: thử lại sau."""


class ChatbotInterrupted(ChatbotUnavailable):  # ◄ kế thừa `ChatbotUnavailable`: đứt kết nối giữa chừng khi đang nhận câu trả lời
    """Kết nối đứt khi câu trả lời mới về một phần."""


class ChatbotNotFound(ChatbotError):  # ◄ cuộc trò chuyện không còn (HTTP 404)
    """Cuộc trò chuyện không tồn tại (đã xóa hoặc của người khác)."""


class ChatbotClosed(ChatbotError):  # ◄ cuộc trò chuyện đã lưu trữ hoặc hết hạn (HTTP 410)
    """Cuộc trò chuyện đã lưu trữ / hết hạn: phải hỏi trong cuộc mới."""
```

Cây kế thừa này giúp `ChatPage._handle_error` dùng `isinstance` để chọn cách xử lý: `ChatbotAuthError` thì nút Đăng xuất; `ChatbotConfigError` thì nút Kiểm tra lại; `ChatbotUnavailable` (kể cả `ChatbotInterrupted`) thì tự thử kết nối lại.

### Dòng 92–132 — `normalize_url`, `chatbot_url`, `is_internal_host`

```python
# ◄ ba dòng chú thích phân vùng "Địa chỉ máy chủ"
# --------------------------------------------------------------------------- #
# Địa chỉ máy chủ
# --------------------------------------------------------------------------- #
def normalize_url(raw: Optional[str]) -> Optional[str]:  # ◄ chuẩn hóa địa chỉ do người dùng điền trong `.env`
    """
    Chuẩn hóa giá trị CHATBOT_API_URL do người dùng điền. None nếu để trống.

    Chấp nhận các cách ghi hay gặp: thiếu "http://", thừa "/" hoặc "/api/v1" ở cuối, dán cả địa chỉ
    "/docs", bọc trong dấu nháy. Sai hẳn (cổng không phải số, giao thức lạ...) -> ChatbotConfigError.
    """
    text = (raw or "").strip().strip("\"'").strip()  # ◄ bỏ khoảng trắng và dấu nháy thừa; `raw or ""` chịu được `None`
    if not text:  # ◄ rỗng thì coi là chưa cấu hình
        return None  # ◄ trả `None`
    if "://" not in text:  # ◄ thiếu giao thức thì thêm `http://`
        text = f"http://{text}"  # ◄ ghép
    try:  # ◄ thử tách địa chỉ
        parts = urlsplit(text)  # ◄ `urlsplit` tách scheme, host, port, path
        # ◄ `.port` ném `ValueError` nếu cổng không phải số hợp lệ
        host, port = parts.hostname, parts.port            # .port ném ValueError nếu cổng không hợp lệ
    except ValueError:
        host, port, parts = None, None, None  # ◄ lỗi thì đánh dấu không hợp lệ
    # ◄ giao thức lạ, thiếu tên máy hoặc có khoảng trắng đều là địa chỉ sai
    if parts is None or parts.scheme.lower() not in ("http", "https") or not host or re.search(r"\s", text):
        # ◄ thông báo kèm ví dụ đúng (giá trị trong ví dụ là địa chỉ mẫu)
        raise ChatbotConfigError(f"CHATBOT_API_URL không hợp lệ: {raw!r}. Ví dụ đúng: http://172.16.34.250:8090. "
                                 "Sửa trong tệp .env của app rồi mở lại app.")
    # ◄ bỏ phần `/api/v1...`, `/docs`, `/redoc` do người dùng dán thừa, và dấu `/` cuối
    path = re.sub(r"(?:/api/v1(?:/.*)?|/docs|/redoc)/*$", "", parts.path.rstrip("/"), flags=re.I).rstrip("/")
    shown_host = f"[{host}]" if ":" in host else host      # IPv6  # ◄ IPv6 phải bọc `[...]`
    return f"{parts.scheme.lower()}://{shown_host}{f':{port}' if port else ''}{path}"  # ◄ ghép lại thành `scheme://host[:port][path]`; bỏ query, fragment và thông tin đăng nhập nhúng trong địa chỉ


def chatbot_url() -> Optional[str]:  # ◄ địa chỉ đã chuẩn hóa từ `.env`
    """Địa chỉ Chatbot trong .env, đã chuẩn hóa. None nếu chưa điền; ChatbotConfigError nếu điền sai."""
    return normalize_url(env_text("CHATBOT_API_URL"))  # ◄ `env_text` đọc và `normalize_url` kiểm tra


def is_internal_host(url: str) -> bool:  # ◄ máy trong mạng nội bộ?
    """Máy trong mạng nội bộ (IP riêng, localhost, tên máy không có dấu chấm)?"""
    host = urlsplit(url).hostname or ""  # ◄ lấy tên máy
    try:  # ◄ thử hiểu là IP
        address = ipaddress.ip_address(host)
        return address.is_private or address.is_loopback or address.is_link_local  # ◄ IP riêng, vòng lặp hoặc link-local đều là nội bộ
    except ValueError:  # ◄ không phải IP thì là tên
        return "." not in host or host.endswith((".local", ".lan", ".internal"))  # ◄ tên không có dấu chấm (như `server01`) hoặc đuôi `.local`/`.lan`/`.internal` là nội bộ
```

### Dòng 135–145 — `_read_timeout`

```python
def _read_timeout() -> float:  # ◄ thời gian chờ đọc từ `CHATBOT_TIMEOUT`
    """CHATBOT_TIMEOUT (giây); giá trị sai hoặc <= 0 thì dùng mặc định."""
    raw = env_text("CHATBOT_TIMEOUT")  # ◄ giá trị chuỗi
    try:  # ◄ thử đổi sang số
        value = float(raw) if raw else DEFAULT_READ_TIMEOUT  # ◄ không điền thì dùng mặc định
    except ValueError:
        value = 0  # ◄ chữ không phải số thì coi là không hợp lệ
    if not 0 < value < 24 * 3600:                          # loại cả nan/inf  # ◄ phải dương và nhỏ hơn 24 giờ; `nan`/`inf` cũng không qua được phép so sánh này
        logger.warning("CHATBOT_TIMEOUT không hợp lệ; dùng mặc định %s giây", DEFAULT_READ_TIMEOUT)  # ◄ ghi cảnh báo
        return DEFAULT_READ_TIMEOUT  # ◄ dùng mặc định
    return value  # ◄ trả giá trị hợp lệ
```

### Dòng 148–178 — `ChatbotClient`: khởi tạo

```python
# ◄ ba dòng chú thích phân vùng "Client"
# --------------------------------------------------------------------------- #
# Client
# --------------------------------------------------------------------------- #
class ChatbotClient:  # ◄ lớp client
    """
    Gọi REST API của Chatbot thay mặt người dùng đang đăng nhập.

    # ◄ `token_provider` là hàm trả token hiện tại, gọi lại mỗi lần để đăng nhập lại là dùng token mới
    token_provider: hàm trả token hiện tại (thường là lambda: context.session.token). Đọc lại mỗi lần
    gọi để khi người dùng đăng nhập lại thì client dùng ngay token mới.
    """

    def __init__(self, base_url: str, token_provider: Callable[[], Optional[str]],  # ◄ `http` cho phép truyền phiên giả khi kiểm thử
                 read_timeout: float = DEFAULT_READ_TIMEOUT, http: Optional[requests.Session] = None):
        url = normalize_url(base_url)  # ◄ chuẩn hóa địa chỉ
        if not url:  # ◄ không có địa chỉ
            # ◄ lỗi cấu hình
            raise ChatbotConfigError("Chưa cấu hình địa chỉ máy chủ Chatbot. Điền CHATBOT_API_URL trong tệp .env của "
                                     "app rồi mở lại app.")
        self.base_url = url  # ◄ địa chỉ gốc
        self.token_provider = token_provider  # ◄ hàm lấy token
        self.read_timeout = read_timeout  # ◄ thời gian chờ đọc cho câu hỏi
        if http is None:  # ◄ tự tạo phiên khi không được truyền
            http = requests.Session()  # ◄ `requests.Session` giữ kết nối (keep-alive) giữa các lệnh
            # Máy nội bộ: không đi qua proxy của Windows (proxy công ty thường không tới được IP nội bộ)
            http.trust_env = not is_internal_host(url)  # ◄ máy nội bộ thì `trust_env=False` để KHÔNG đi qua proxy Windows (proxy công ty hay không tới được IP nội bộ)
        self.http = http  # ◄ lưu phiên
        self._active_lock = threading.Lock()  # ◄ khóa bảo vệ `_active`, vì `cancel()` gọi từ luồng khác
        self._active: Optional[requests.Response] = None    # phản hồi đang stream (để cancel())  # ◄ phản hồi đang stream

    @classmethod  # ◄ `classmethod`: hàm dựng thay thế, gọi bằng `ChatbotClient.from_env(...)`
    def from_env(cls, token_provider: Callable[[], Optional[str]]) -> "ChatbotClient":
        return cls(chatbot_url() or "", token_provider, _read_timeout())  # ◄ đọc địa chỉ và timeout từ `.env`
```

### Dòng 180–201 — `_headers` và `_detail`

```python
    # ------------------------------------------------------------------ nội bộ
    def _headers(self, stream: bool = False) -> Dict[str, str]:  # ◄ tạo header cho một lệnh gọi
        token = self.token_provider()  # ◄ lấy token mới nhất
        if not token:  # ◄ không có token
            # ◄ lỗi 401 giả lập để giao diện hiện nút đăng nhập lại
            raise ChatbotAuthError("Phiên đăng nhập hiện tại không có token. Hãy đăng xuất và đăng nhập lại.", 401)
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}  # ◄ header chuẩn
        # ◄ stream thì yêu cầu không nén
        if stream:                                          # không nén: nén làm chữ bị gom lại, hết hiện dần
            # ◄ `Accept-Encoding: identity`: nén làm chữ bị gom lại, mất hiệu ứng hiện dần
            headers.update({"Accept": "text/event-stream, application/json", "Accept-Encoding": "identity"})
        return headers

    @staticmethod  # ◄ `staticmethod`: không cần `self`
    def _detail(response: requests.Response) -> str:  # ◄ lấy lời giải thích lỗi từ server
        """Nội dung lỗi server gửi về: {"detail": "..."} hoặc danh sách lỗi kiểm tra dữ liệu của FastAPI."""
        try:
            body = response.json()  # ◄ thử đọc JSON
        except ValueError:
            body = None  # ◄ không phải JSON
        detail = body.get("detail") if isinstance(body, dict) else None  # ◄ `detail` là khóa lỗi của FastAPI
        if isinstance(detail, list):                        # 422: [{"loc": [...], "msg": "..."}]  # ◄ lỗi kiểm tra dữ liệu (422) là danh sách
            # ◄ ghép tối đa 3 thông điệp
            detail = "; ".join(str(item.get("msg") if isinstance(item, dict) else item) for item in detail[:3])
        text = detail.strip() if isinstance(detail, str) else ""  # ◄ chỉ chấp nhận chuỗi
        return _shorten(text) if text else f"HTTP {response.status_code}"  # ◄ rút gọn, hoặc "HTTP 500" nếu không có lời giải thích
```

### Dòng 203–232 — `_raise_for`: mã HTTP thành lỗi

```python
    def _raise_for(self, response: requests.Response) -> None:  # ◄ đổi mã lỗi HTTP thành ngoại lệ tiếng Việt
        """Đổi mã HTTP lỗi thành ngoại lệ có thông báo tiếng Việt."""
        status = response.status_code  # ◄ mã HTTP
        if status < 300:  # ◄ thành công: không làm gì
            return
        # ◄ 3xx: không tự theo chuyển hướng để không gửi token sang nơi khác
        if status < 400:                                    # không tự đi theo: tránh gửi token sang nơi khác
            target = (getattr(response, "headers", None) or {}).get("Location", "địa chỉ khác")  # ◄ lấy địa chỉ đích để báo
            raise ChatbotConfigError(f"Máy chủ Chatbot chuyển hướng sang {_shorten(str(target))}. "  # ◄ báo người dùng điền đúng địa chỉ mới
                                     "Hãy điền thẳng địa chỉ mới vào CHATBOT_API_URL.", status)
        detail = self._detail(response)  # ◄ lời giải thích của server
        if status == 401:  # ◄ 401
            # ◄ server đang chạy chế độ `api_key`, không nhận token của app: lỗi cấu hình
            if "api key" in detail.lower():                 # server chạy chế độ api_key, không nhận token của app
                raise ChatbotConfigError(WRONG_AUTH_MODE, status)
            # ◄ token hết hạn hoặc bị thu hồi
            raise ChatbotAuthError("Phiên đăng nhập đã hết hạn hoặc bị thu hồi. Hãy đăng xuất và đăng nhập lại.",
                                   status)
        if status == 403:  # ◄ 403: không đủ quyền
            raise ChatbotError(f"Bạn không có quyền thực hiện thao tác này trên Chatbot ({detail}).", status)
        if status == 404:  # ◄ 404: không có cuộc trò chuyện
            raise ChatbotNotFound("Không tìm thấy cuộc trò chuyện (có thể đã bị xóa).", status)
        if status == 410:  # ◄ 410: đã lưu trữ
            raise ChatbotClosed(detail, status)             # đã vô hiệu hóa: server giải thích lý do
        if status == 413:  # ◄ 413: câu hỏi quá dài
            raise ChatbotError("Câu hỏi quá dài so với giới hạn của máy chủ. Hãy rút gọn rồi gửi lại.", status)
        if status == 429:  # ◄ 429: quá nhiều yêu cầu, thử lại được
            raise ChatbotUnavailable("Chatbot đang nhận quá nhiều yêu cầu. Hãy đợi một lát rồi thử lại.", status)
        if status in (502, 503, 504):  # ◄ 502, 503, 504: máy chủ tạm không phục vụ
            raise ChatbotUnavailable(f"Chatbot tạm thời không phục vụ được: {detail}", status)
        if status >= 500:  # ◄ lỗi 5xx khác là lỗi nội bộ
            raise ChatbotError(f"Chatbot gặp lỗi nội bộ ({detail}). {LOG_HINT}", status)
        raise ChatbotError(f"Chatbot báo lỗi: {detail}", status)  # ◄ mã lỗi còn lại
```

### Dòng 234–259 — `_send`: gửi và đổi lỗi mạng

```python
    def _send(self, method: str, url: str, **kwargs) -> requests.Response:  # ◄ gửi yêu cầu, chưa xét mã HTTP
        """Gửi yêu cầu và đổi lỗi mạng thành ngoại lệ tiếng Việt (chưa xét mã HTTP)."""
        # ◄ chú thích giải thích vì sao chỉ GET được thử lại: kết nối keep-alive có thể đã bị server đóng, còn POST/PATCH thử lại có thể làm hỏi hai lần
        # GET không đổi dữ liệu nên được thử lại một lần: kết nối giữ sẵn (keep-alive) có thể đã bị server
        # đóng khi khởi động lại. POST/PATCH thì KHÔNG: có thể hỏi hai lần cùng một câu.
        attempts = 2 if method == "GET" else 1  # ◄ GET thử tối đa 2 lần, còn lại 1 lần
        for attempt in range(1, attempts + 1):  # ◄ vòng thử
            try:
                return self.http.request(method, url, allow_redirects=False, **kwargs)  # ◄ `allow_redirects=False` để không gửi token theo chuyển hướng
            except requests.exceptions.SSLError as exc:  # ◄ lỗi chứng chỉ HTTPS (kiểm tra trước vì là lớp con của `ConnectionError`)
                raise ChatbotConfigError(f"Chứng chỉ HTTPS của {self.base_url} không hợp lệ. "
                                         "Kiểm tra chứng chỉ, hoặc dùng http:// nếu máy chủ không bật HTTPS.") from exc
            except requests.ConnectTimeout as exc:  # ◄ hết thời gian kết nối
                raise ChatbotUnavailable(self._unreachable()) from exc
            except requests.Timeout as exc:  # ◄ hết thời gian chờ đọc
                raise ChatbotUnavailable("Chatbot trả lời quá lâu (hết thời gian chờ). Hãy thử lại.") from exc
            except requests.ConnectionError as exc:  # ◄ lỗi kết nối
                if attempt < attempts:  # ◄ còn lượt thì thử lại
                    continue
                # Không ghi chi tiết exc: có thể chứa URL nội bộ; chỉ ghi loại lỗi
                logger.warning("Không kết nối được Chatbot (%s)", type(exc).__name__)  # ◄ chỉ ghi loại lỗi, không ghi chi tiết (có thể chứa địa chỉ nội bộ)
                raise ChatbotUnavailable(self._unreachable()) from exc
            # ◄ lỗi khác của `requests` hoặc lỗi mã hóa tên máy
            except (requests.RequestException, UnicodeError) as exc:       # URL/tên máy không hợp lệ...
                logger.warning("Không gửi được yêu cầu tới Chatbot (%s)", type(exc).__name__)
                raise ChatbotConfigError(f"Không gửi được yêu cầu tới {self.base_url}. "  # ◄ coi là cấu hình sai
                                         "Kiểm tra CHATBOT_API_URL trong tệp .env.") from exc
        raise ChatbotUnavailable(self._unreachable())        # không tới được đây; giữ cho rõ ràng  # ◄ không bao giờ tới đây; giữ cho chương trình rõ ràng
```

### Dòng 261–274 — `_unreachable`, `_request`

```python
    def _unreachable(self) -> str:  # ◄ thông báo không kết nối được
        return (f"Không kết nối được máy chủ Chatbot tại {self.base_url}. "
                "Kiểm tra mạng, máy chủ Chatbot đã chạy và địa chỉ trong CHATBOT_API_URL.")

    # ◄ gửi một lệnh tới API
    def _request(self, method: str, path: str, *, stream: bool = False, **kwargs) -> requests.Response:
        # ◄ thời gian chờ: (kết nối, đọc); đọc dài khi stream
        timeout = (CONNECT_TIMEOUT, self.read_timeout if stream else min(SHORT_READ_TIMEOUT, self.read_timeout))
        # ◄ đường dẫn đầy đủ gồm `base_url`, `/api/v1` và đường dẫn lệnh
        response = self._send(method, f"{self.base_url}{API_PREFIX}{path}", headers=self._headers(stream),
                              timeout=timeout, stream=stream, **kwargs)
        if response.status_code >= 300:  # ◄ mã lỗi thì đổi thành ngoại lệ
            try:  # ◄ `try/finally` đảm bảo luôn đóng phản hồi lỗi (trả kết nối về hồ)
                self._raise_for(response)
            finally:
                response.close()
        return response  # ◄ trả phản hồi thành công
```

### Dòng 276–296 — `_body`, `_json`, `_items`

```python
    @staticmethod  # ◄ `staticmethod`
    def _body(response: requests.Response) -> Dict[str, Any]:  # ◄ lấy JSON dạng từ điển
        """JSON dạng {...}; khác đi nghĩa là không phải API Chatbot."""
        try:
            data = response.json()  # ◄ đọc JSON
        except (ValueError, requests.RequestException) as exc:  # ◄ lỗi giải mã hoặc mạng khi đọc
            raise ChatbotError("Chatbot trả dữ liệu không đúng định dạng.") from exc  # ◄ báo dữ liệu không đúng định dạng (có thể không phải API Chatbot)
        finally:  # ◄ luôn đóng phản hồi
            response.close()
        if not isinstance(data, dict):  # ◄ JSON không phải từ điển cũng là sai
            raise ChatbotError("Chatbot trả dữ liệu không đúng định dạng.")
        return data  # ◄ trả dữ liệu

    def _json(self, method: str, path: str, **kwargs) -> Dict[str, Any]:  # ◄ gửi và lấy JSON luôn
        return self._body(self._request(method, path, **kwargs))

    @staticmethod
    def _items(data: Dict[str, Any]) -> List[Dict[str, Any]]:  # ◄ lọc danh sách cuộc trò chuyện
        """Danh sách cuộc trò chuyện hợp lệ (bỏ mục thiếu mã để giao diện không vỡ)."""
        items = data.get("items")  # ◄ khóa `items`
        # ◄ giữ mục là từ điển có `id`
        return [item for item in items if isinstance(item, dict) and item.get("id")] if isinstance(items, list) else []
```

### Dòng 298–326 — `health` và `_not_chatbot`

```python
    # ------------------------------------------------------------------ kiểm tra máy chủ
    def health(self) -> Dict[str, Any]:  # ◄ kiểm tra máy chủ không cần token
        """
        # ◄ địa chỉ này có đúng là máy chủ Chatbot và sẵn sàng lưu hội thoại không
        GET /health (không cần token): địa chỉ này có đúng là máy chủ Chatbot và đã sẵn sàng lưu hội thoại không.
        """
        # ◄ gọi `/health` không kèm token
        response = self._send("GET", f"{self.base_url}{API_PREFIX}/health", headers={"Accept": "application/json"},
                              timeout=(CONNECT_TIMEOUT, HEALTH_READ_TIMEOUT))
        if response.status_code in (404, 405):  # ◄ 404 hoặc 405 nghĩa là đây không phải API Chatbot
            response.close()
            raise ChatbotConfigError(self._not_chatbot(), response.status_code)  # ◄ lỗi cấu hình
        if response.status_code >= 300:  # ◄ mã lỗi khác
            try:
                self._raise_for(response)
            finally:
                response.close()
        try:  # ◄ đọc nội dung
            data = self._body(response)
        except ChatbotError as exc:  # ◄ nội dung không phải JSON thì cũng không phải Chatbot
            raise ChatbotConfigError(self._not_chatbot()) from exc
        if "ok" not in data:  # ◄ thiếu khóa `ok`
            raise ChatbotConfigError(self._not_chatbot())
        if data.get("chat_store") is False:  # ◄ `chat_store` sai: máy chủ chưa bật lưu hội thoại
            raise ChatbotConfigError("Máy chủ Chatbot chưa bật lưu hội thoại. "
                                     "Đặt CHAT_STORE_ENABLED=true trong .env của Chatbot rồi khởi động lại API.")
        return data

    def _not_chatbot(self) -> str:  # ◄ thông báo chung
        return (f"Địa chỉ {self.base_url} có phản hồi nhưng không phải API Chatbot. "
                "Kiểm tra lại máy chủ và cổng trong CHATBOT_API_URL.")
```

### Dòng 328–337 — `connect`

```python
    def connect(self) -> Dict[str, Any]:  # ◄ kiểm tra trọn đường kết nối (hàm `ChatPage.connect` gọi ở luồng nền)
        """
        Kiểm tra trọn đường kết nối: đúng máy chủ -> đúng chế độ xác thực -> token còn hiệu lực.
        Trả về kết quả /me. Mỗi bước sai cho một thông báo riêng, dễ biết phải sửa ở đâu.
        """
        self.health()  # ◄ bước 1: đúng máy chủ
        info = self.me()  # ◄ bước 2: token còn hiệu lực
        if info.get("mode") == "api_key" or not isinstance(info.get("user"), dict):  # ◄ máy chủ ở chế độ `api_key` hoặc thiếu thông tin người dùng
            raise ChatbotConfigError(WRONG_AUTH_MODE)  # ◄ báo sai chế độ xác thực
        return info  # ◄ trả kết quả `/me`
```

### Dòng 339–375 — Các lệnh API: `me`, cuộc trò chuyện

```python
    # ------------------------------------------------------------------ API  # ◄ nhóm lệnh API
    def me(self) -> Dict[str, Any]:  # ◄ kiểm tra token
        """Kiểm tra token: server trả {mode, admin_view, user: {user_id, email, name, privilege, owner}}."""
        return self._json("GET", "/me")  # ◄ `GET /me`

    # ◄ danh sách cuộc trò chuyện của mình
    def list_conversations(self, include_disabled: bool = False, limit: int = 100) -> List[Dict[str, Any]]:
        return self._items(self._json("GET", "/conversations",  # ◄ lọc các mục hợp lệ
                                      # ◄ `include_disabled` được viết thường ("true"/"false") theo FastAPI; tối đa 100 mục
                                      params={"include_disabled": str(include_disabled).lower(), "limit": limit}))

    def create_conversation(self, title: Optional[str] = None) -> Dict[str, Any]:  # ◄ tạo cuộc trò chuyện
        conv = self._json("POST", "/conversations", json={"title": title, "channel": "desktop"})  # ◄ `channel: desktop` cho server biết kênh nào
        if not conv.get("id"):  # ◄ thiếu mã
            raise ChatbotError("Chatbot không trả về mã cuộc trò chuyện mới.")
        return conv

    # ◄ lấy một cuộc, có thể chỉ các lượt cuối
    def get_conversation(self, conversation_id: str, last_turns: Optional[int] = None) -> Dict[str, Any]:
        params = {"last_turns": last_turns} if last_turns else None  # ◄ `last_turns` rỗng thì không gửi
        return self._json("GET", f"/conversations/{conversation_id}", params=params)  # ◄ `GET /conversations/<id>`

    def rename(self, conversation_id: str, title: str) -> Dict[str, Any]:  # ◄ đổi tên
        return self._json("PATCH", f"/conversations/{conversation_id}", json={"title": title})  # ◄ `PATCH` với tiêu đề mới

    def disable(self, conversation_id: str, reason: str = "Người dùng lưu trữ") -> Dict[str, Any]:  # ◄ lưu trữ (vô hiệu hóa)
        # ◄ `POST .../disable` kèm lý do
        return self._json("POST", f"/conversations/{conversation_id}/disable", json={"reason": reason})

    # ----- chế độ admin xem toàn bộ (server chỉ cho khi CHAT_ADMIN_VIEW=true và tài khoản là Admin)  # ◄ nhóm lệnh admin (server chỉ cho khi `CHAT_ADMIN_VIEW=true` và tài khoản là Admin)
    def admin_list_conversations(self, include_disabled: bool = True, limit: int = 300,  # ◄ danh sách mọi cuộc, mặc định gồm đã lưu trữ, tối đa 300
                                 owner: Optional[str] = None) -> List[Dict[str, Any]]:
        params: Dict[str, Any] = {"include_disabled": str(include_disabled).lower(), "limit": limit}  # ◄ tham số truy vấn
        if owner:  # ◄ có lọc theo chủ
            params["owner"] = owner
        return self._items(self._json("GET", "/admin/conversations", params=params))

    # ◄ xem một cuộc của bất kỳ ai, chỉ đọc
    def admin_get_conversation(self, conversation_id: str, last_turns: Optional[int] = None) -> Dict[str, Any]:
        """Xem (chỉ đọc) cuộc trò chuyện của bất kỳ ai."""
        params = {"last_turns": last_turns} if last_turns else None  # ◄ `last_turns` rỗng thì không gửi
        return self._json("GET", f"/admin/conversations/{conversation_id}", params=params)  # ◄ `GET /admin/conversations/<id>`
```

### Dòng 377–405 — `ask_stream`: mở luồng

```python
    # ------------------------------------------------------------------ hỏi (stream)
    def ask_stream(self, conversation_id: str, question: str,  # ◄ hỏi dạng stream
                   on_event: Callable[[str, Dict[str, Any]], None],  # ◄ `on_event(kind, data)` được gọi từ luồng nền
                   should_stop: Callable[[], bool] = lambda: False) -> Optional[Dict[str, Any]]:  # ◄ `should_stop()` hỏi xem có bị yêu cầu dừng không
        """
        Hỏi tiếp trong cuộc trò chuyện, nhận câu trả lời dạng stream (Server-Sent Events).

        on_event(kind, data) được gọi (TỪ LUỒNG NỀN) cho mỗi sự kiện:
            status : {"text": "Đang tìm trong tài liệu..."}
            delta  : {"text": "mẩu chữ mới"}  -> nối vào câu trả lời
            reset  : {"text": "toàn bộ chữ"}  -> thay toàn bộ câu trả lời
            done   : kết quả cuối {"answer", "sources", "warnings", "turn", ...}
        should_stop(): trả True để ngừng đọc (người dùng bấm Dừng, trang đã đóng). Kèm cancel() để ngắt ngay.
        Trả về dict của sự kiện "done"; None nếu bị dừng theo should_stop().
        Luồng kết thúc mà KHÔNG có "done" (server tắt, mạng đứt) -> ChatbotInterrupted, để không nhầm câu
        trả lời dở với câu trả lời hoàn chỉnh.
        """
        response = self._request("POST", f"/conversations/{conversation_id}/messages", stream=True,  # ◄ gửi câu hỏi với `stream=True`; yêu cầu server trả Server-Sent Events
                                 json={"question": question, "stream": True})
        with self._active_lock:  # ◄ `with` khóa: bảo đảm thao tác trong khối là nguyên tử với luồng khác
            self._active = response  # ◄ ghi nhớ phản hồi để `cancel()` biết đóng cái nào
        try:  # ◄ `try/finally` đảm bảo luôn dọn
            if should_stop():  # ◄ đã bị dừng trước khi đọc
                return None
            # ◄ lấy `Content-Type`
            content_type = str((getattr(response, "headers", None) or {}).get("Content-Type", "")).lower()
            # ◄ server không hỗ trợ stream: trả JSON một lần
            if "application/json" in content_type:          # server không hỗ trợ stream: trả một lần
                final = self._body(response)  # ◄ đọc toàn bộ
                on_event("done", final)  # ◄ báo sự kiện "done"
                return final  # ◄ trả luôn
```

### Dòng 406–432 — `ask_stream`: đọc sự kiện, xử lý lỗi, dọn

```python
            for event, raw in _sse_events(response):  # ◄ duyệt từng sự kiện SSE
                if should_stop():  # ◄ bấm Dừng thì thôi
                    return None
                final = self._dispatch(event, raw, on_event)  # ◄ chuyển cho giao diện; trả từ điển khi là `done`
                if final is not None:  # ◄ đã có kết quả cuối
                    return final  # ◄ trả về
        except requests.Timeout as exc:  # ◄ hết thời gian chờ
            if should_stop():  # ◄ đã dừng thì không coi là lỗi
                return None
            raise ChatbotInterrupted(STREAM_TIMEOUT) from exc  # ◄ báo hết thời gian chờ giữa luồng
        except (requests.RequestException, OSError, AttributeError, ValueError) as exc:  # ◄ lỗi đọc, hoặc socket bị đóng từ luồng khác khi bấm Dừng
            # OSError/AttributeError/ValueError: socket bị đóng từ luồng khác khi người dùng bấm Dừng
            if should_stop():  # ◄ dừng thì im lặng
                return None
            # ◄ `requests` đôi khi báo hết thời gian dưới dạng `ConnectionError`
            if "timed out" in str(exc).lower():             # requests báo hết giờ giữa luồng là ConnectionError
                raise ChatbotInterrupted(STREAM_TIMEOUT) from exc
            logger.warning("Mất kết nối khi đang nhận câu trả lời (%s)", type(exc).__name__)  # ◄ ghi cảnh báo (chỉ tên lỗi)
            raise ChatbotInterrupted("Mất kết nối với Chatbot khi đang nhận câu trả lời.") from exc  # ◄ báo mất kết nối giữa chừng
        finally:  # ◄ dọn dù thành công hay lỗi
            with self._active_lock:  # ◄ khóa
                # ◄ chỉ bỏ nếu vẫn là phản hồi này (có thể đã có câu hỏi mới)
                if self._active is response:                # có thể đã hỏi câu mới (bấm Dừng rồi gửi ngay)
                    self._active = None
            response.close()  # ◄ đóng phản hồi, trả kết nối về hồ
        if should_stop():  # ◄ luồng hết mà không có lỗi
            return None  # ◄ dừng thì trả `None`
        logger.warning("Luồng trả lời kết thúc mà không có sự kiện 'done'")  # ◄ ghi cảnh báo
        raise ChatbotInterrupted("Chatbot ngắt kết nối trước khi trả lời xong.")  # ◄ luồng kết thúc mà không có `done`: không coi câu trả lời dở là hoàn chỉnh
```

**Vì sao viết như vậy.** Câu trả lời chỉ được coi là xong khi nhận sự kiện `done`; luồng đứt giữa chừng thì ném `ChatbotInterrupted`. Nhờ vậy giao diện không nhầm một câu trả lời cụt với một câu trả lời đầy đủ, và vẫn giữ được phần đã nhận cùng nút "Thử lại".

### Dòng 434–454 — `cancel`

```python
    def cancel(self) -> None:  # ◄ ngắt câu trả lời đang nhận, gọi được từ luồng giao diện
        """
        Ngắt câu trả lời đang nhận (gọi được từ luồng giao diện, không chờ). Đọc đang bị chặn (Chatbot còn
        đang nghĩ, chưa gửi gì) cũng kết thúc ngay. Không có gì đang chạy thì bỏ qua.
        """
        with self._active_lock:  # ◄ lấy ổ cắm (socket) của phản hồi đang stream, trong khóa
            sock = _socket_of(self._active)
        if sock is None:  # ◄ không có thì thôi
            return                                          # không có: luồng nền tự dừng ở sự kiện kế tiếp
        # ◄ chú thích gốc: trên Windows phải ĐÓNG hẳn socket thì lần đọc đang chờ mới được đánh thức
        # Phải ĐÓNG hẳn socket. Trên Windows chỉ shutdown() (kể cả HTTPResponse.shutdown của urllib3) không đánh
        # thức lần đọc đang chờ; còn response.close() thì chính nó lại chờ lần đọc đó.
        try:  # ◄ thử ngắt hai chiều
            # ◄ `shutdown` báo cho server dừng sinh câu trả lời
            sock.shutdown(socket.SHUT_RDWR)                 # báo cho server biết để ngừng sinh câu trả lời
        except OSError:                                     # server đã đóng trước  # ◄ server đã đóng trước
            pass
        try:  # ◄ thử đóng hẳn
            handle = sock.detach()  # ◄ `detach()` lấy mã handle ra khỏi đối tượng socket (đối tượng thành đóng)
            if handle >= 0:  # ◄ handle hợp lệ
                socket.close(handle)  # ◄ `socket.close(handle)` đóng handle ở mức hệ điều hành, làm lần đọc đang chờ ở luồng nền ném lỗi
        except OSError:
            pass
```

### Dòng 456–473 — `_dispatch`

```python
    @staticmethod  # ◄ `staticmethod`
    def _dispatch(event: str, raw: str, on_event) -> Optional[Dict[str, Any]]:  # ◄ xử lý một sự kiện SSE
        """Chuyển một sự kiện cho giao diện. Trả dict nếu là "done"; sự kiện "error" -> ngoại lệ."""
        try:  # ◄ thử đọc JSON
            data = json.loads(raw)
        except ValueError:  # ◄ dữ liệu hỏng
            data = None
        if not isinstance(data, dict):  # ◄ không phải từ điển thì bỏ sự kiện
            logger.warning("Bỏ qua sự kiện stream sai định dạng (%s)", event)
            return None
        if event == "error":  # ◄ sự kiện `error` từ server giữa luồng
            status = data.get("status") if isinstance(data.get("status"), int) else 500  # ◄ lấy mã trạng thái nếu là số nguyên, mặc định 500
            detail = _shorten(str(data.get("detail") or "không rõ"))  # ◄ nội dung lỗi rút gọn
            if status in (502, 503, 504):  # ◄ máy chủ quá tải tạm thời
                raise ChatbotUnavailable(f"Chatbot tạm thời không phục vụ được: {detail}", status)
            raise ChatbotError(f"Chatbot gặp lỗi khi trả lời: {detail}. {LOG_HINT}", status)  # ◄ lỗi khác
        on_event(event, data)  # ◄ báo cho giao diện
        return data if event == "done" else None  # ◄ chỉ trả từ điển cho sự kiện `done`
```

### Dòng 476–493 — Hằng số thông báo, `_socket_of`, `_shorten`

```python
WRONG_AUTH_MODE = ("Máy chủ Chatbot chưa bật đăng nhập bằng tài khoản của app. "  # ◄ thông báo sai chế độ xác thực của máy chủ
                   "Đặt API_AUTH_MODE=app_session trong .env của Chatbot rồi khởi động lại API.")

STREAM_TIMEOUT = "Chatbot ngừng gửi dữ liệu quá lâu (hết thời gian chờ)."  # ◄ thông báo hết thời gian trong luồng


def _socket_of(response: Optional[requests.Response]) -> Optional[socket.socket]:  # ◄ tìm socket của một phản hồi
    # ◄ trả `None` khi đã đọc xong hoặc thư viện đổi cấu trúc
    """Socket của phản hồi đang stream; None nếu đã đọc xong (hoặc thư viện đổi cấu trúc bên trong)."""
    found: Any = response  # ◄ bắt đầu từ phản hồi
    # ◄ đi sâu qua các thuộc tính nội bộ của `requests` -> `urllib3` -> `http.client` -> `SocketIO` -> socket; tên có thể đổi theo phiên bản thư viện
    for name in ("raw", "_fp", "fp", "raw", "_sock"):       # requests -> urllib3 -> http.client -> SocketIO
        found = getattr(found, name, None)  # ◄ `getattr(..., None)` an toàn khi thiếu
    return found if isinstance(found, socket.socket) else None  # ◄ chỉ chấp nhận nếu đúng là socket


def _shorten(text: str) -> str:  # ◄ rút gọn chuỗi
    text = " ".join(text.split())  # ◄ gộp khoảng trắng
    return text if len(text) <= MAX_DETAIL else text[:MAX_DETAIL - 1] + "…"  # ◄ cắt bớt nếu dài

```

### Dòng 495–517 — `_sse_events`: tách luồng Server-Sent Events

```python
def _sse_events(response) -> Iterator[Tuple[str, str]]:  # ◄ bộ sinh (generator): mỗi lần `yield` trả một sự kiện, chạy tiếp khi nhận được sự kiện mới
    """  # ◄ tách luồng thành (loại, dữ liệu)
    Tách luồng Server-Sent Events thành (loại, dữ liệu).
    Đọc theo BYTE rồi mới giải mã từng dòng: nếu để requests giải mã trước, nó cắt dòng cả ở các ký tự
    Unicode như U+2028, U+0085 nằm TRONG câu trả lời -> JSON bị xé đôi và mất chữ.
    """
    # ◄ chú thích gốc: phản hồi "chunked" đọc tới đâu trả tới đó; không chunked phải đọc từng byte, nếu không sẽ chờ đủ 512 byte
    # Phản hồi "chunked" (uvicorn): mỗi mẩu về tới đâu đọc tới đó. Không chunked (qua một số proxy): đọc 512 byte
    # sẽ CHỜ cho đủ 512 rồi mới trả, câu trả lời không hiện dần được -> phải đọc từng byte.
    encoding = str((getattr(response, "headers", None) or {}).get("Transfer-Encoding", "")).lower()  # ◄ lấy `Transfer-Encoding`
    event, data_lines = "message", []  # ◄ sự kiện đang gom
    for raw in response.iter_lines(chunk_size=512 if "chunked" in encoding else 1):  # ◄ đọc theo dòng bằng bytes, 512 byte nếu chunked, 1 byte nếu không
        line = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else (raw or "")  # ◄ giải mã UTF-8 từng dòng, ký tự lỗi thành dấu thay thế
        if not line:                                        # dòng trống = hết một sự kiện  # ◄ dòng trống là hết một sự kiện
            if data_lines:  # ◄ có dữ liệu
                yield event, "\n".join(data_lines)  # ◄ trả sự kiện
            event, data_lines = "message", []  # ◄ đặt lại
        elif line.startswith("event:"):  # ◄ dòng `event:`
            event = line[6:].strip()  # ◄ lấy tên sự kiện
        elif line.startswith("data:"):  # ◄ dòng `data:`
            data_lines.append(line[5:].lstrip())  # ◄ gom dòng dữ liệu
        # dòng bắt đầu bằng ":" là giữ kết nối (keep-alive) -> bỏ qua
    if data_lines:  # ◄ hết luồng còn dữ liệu chưa trả
        yield event, "\n".join(data_lines)  # ◄ trả nốt
```

### Dòng 520–540 — `main`: chạy thử từ dòng lệnh

```python
def main() -> int:  # ◄ chạy thử `python -m services.chatbot_client`
    """Thử địa chỉ Chatbot đang cấu hình (không cần đăng nhập): python -m services.chatbot_client"""
    try:  # ◄ bắt `ChatbotError`
        client = ChatbotClient.from_env(lambda: None)  # ◄ token luôn `None` vì `/health` không cần
        print(f"Địa chỉ : {client.base_url}")  # ◄ in địa chỉ
        info = client.health()  # ◄ gọi `/health`
    except ChatbotError as exc:
        print(f"[LỖI] {exc}")  # ◄ lỗi thì in
        return 1  # ◄ mã thoát 1
    print(f"[ OK ] Máy chủ Chatbot trả lời (tài liệu: {info.get('collection', '?')}, "  # ◄ in kết quả
          f"lưu hội thoại: {'có' if info.get('chat_store') else 'không rõ'}).")
    print("Bước tiếp theo: mở app, đăng nhập và vào trang Trò chuyện để kiểm tra đăng nhập.")  # ◄ gợi ý bước tiếp theo
    return 0


if __name__ == "__main__":  # ◄ chỉ chạy khi chạy trực tiếp
    import sys  # ◄ `sys` chỉ cần ở đây
    # ◄ cửa sổ lệnh Windows: bật UTF-8 để in tiếng Việt
    for _stream in (sys.stdout, sys.stderr):                # cửa sổ lệnh Windows: in được tiếng Việt
        if hasattr(_stream, "reconfigure"):  # ◄ có `reconfigure` mới gọi
            _stream.reconfigure(encoding="utf-8", errors="replace")  # ◄ `errors="replace"` không để lỗi mã hóa làm dừng chương trình
    sys.exit(main())  # ◄ thoát bằng mã trả về của `main`
```

**Tóm tắt luồng chạy**
- `ChatPage.connect` -> `ChatbotClient.from_env(token_provider)` đọc `CHATBOT_API_URL` và `CHATBOT_TIMEOUT`.
- `connect()` ở luồng nền: `health()` (không token) rồi `me()` (có token); sai chỗ nào ném lỗi riêng chỗ đó.
- Mở danh sách/cuộc trò chuyện: các lệnh `list_conversations`, `get_conversation` qua `_json` -> `_request` -> `_send`.
- Hỏi: `create_conversation` (nếu cuộc mới) rồi `ask_stream`; `_sse_events` tách sự kiện, `_dispatch` chuyển `status`/`delta`/`reset` cho `on_event`, `done` kết thúc.
- Bấm Dừng: giao diện gọi `cancel()` (đóng socket), luồng nền thấy lỗi đọc và `should_stop()` nên trả `None`.

**Lưu ý khi sửa tệp này**
- Không thêm lệnh gọi mạng ở luồng giao diện; mọi hàm ở đây có thể chặn tới 300 giây.
- `_socket_of` phụ thuộc cấu trúc nội bộ của `requests`/`urllib3`; sau khi nâng cấp thư viện cần thử lại nút Dừng khi Chatbot chưa gửi chữ nào.
- Không ghi token hay nội dung hội thoại vào nhật ký; các `logger.warning` hiện chỉ ghi tên lớp lỗi.
- Thêm mã HTTP mới ở `_raise_for` phải chọn đúng lớp lỗi vì giao diện xử lý theo lớp, không theo mã số.

"""
Kiểm tra bộ tài liệu "giải thích mã nguồn" (các tệp .md cạnh tệp này) có còn KHỚP với mã nguồn không.

Vì sao cần: tài liệu chép lại từng đoạn mã kèm chú thích `# ◄ ...`. Khi bạn sửa mã, đoạn chép trong tài liệu
sẽ cũ đi. Chạy tệp này để biết đoạn nào đã lệch:

    python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py              kiểm tra mọi tệp .md
    python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py 01_core.md   chỉ kiểm tra một tệp

Quy ước mà tài liệu phải theo (xem README.md cùng thư mục):

    ## `src/core/env.py`                 <- tiêu đề cấp 2 có đường dẫn tệp (tính từ gốc dự án) trong dấu `
    ### Dòng 12–40 — `load_env_files()`   <- tiêu đề cấp 3 trở xuống, bắt đầu bằng "Dòng A–B"
    ```python                             <- khối mã ngay sau đó phải đúng là các dòng A..B của tệp
    value = os.environ.get(name)          # ◄ phần sau dấu "# ◄" là chú thích, được bỏ đi trước khi so
    # ◄ một dòng chỉ có chú thích cũng được bỏ đi
    ```

Kết quả: mã thoát 0 = khớp hết; 1 = có đoạn lệch (in ra tệp, dòng và chỗ khác nhau đầu tiên).
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

# ===================== THÔNG SỐ - sửa ở đây rồi chạy tệp =====================
# True: đoạn mã còn nguyên nội dung nhưng đã lệch số dòng (do bạn thêm/bớt dòng ở chỗ khác)
#       -> tự ghi lại số dòng mới vào tiêu đề "Dòng A–B" trong tài liệu.
TU_SUA_SO_DONG = False
# True: báo cả những dòng mã chưa được đoạn nào trong tài liệu giải thích.
KIEM_TRA_DO_PHU = True
# Không mở các tệp này (tài liệu vẫn được viết về chúng, chỉ là không so tự động).
TEP_KHONG_DOC = ("src/services/email_service.py",)
# ==============================================================================

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[1]

FILE_HEADING = re.compile(r"^##\s+(?!#).*?`([^`\n]+)`")
# Chữ trong dấu ` trông như đường dẫn tệp (có thư mục và đuôi tệp), dùng để nhận ra tệp đã bị đổi tên/xóa
LOOKS_LIKE_PATH = re.compile(r"^[\w.\-]+(?:/[\w.\- ]+)+\.\w+$")
BLOCK_HEADING = re.compile(r"^(#{3,6}\s+Dòng\s+)(\d+)(?:(\s*[–-]\s*)(\d+))?")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
ANNOTATION = re.compile(r"\s*(?:#|--|//)\s?◄.*$")


@dataclass
class Block:
    """Một khối mã trong tài liệu, kèm khoảng dòng mà tiêu đề của nó khai báo."""
    source: str             # Đường dẫn tệp mã nguồn (tính từ gốc dự án)
    start: int
    end: int
    heading_index: int      # Vị trí dòng tiêu đề trong tài liệu (để sửa số dòng)
    code: List[str] = field(default_factory=list)


def strip_annotations(lines: List[str]) -> List[str]:
    """Bỏ chú thích `# ◄ ...`; dòng chỉ gồm chú thích thì bỏ cả dòng."""
    result = []
    for line in lines:
        cleaned = ANNOTATION.sub("", line).rstrip()
        if cleaned == "" and ANNOTATION.search(line):
            continue
        result.append(cleaned)
    return result


def parse_document(lines: List[str]) -> List[Block]:
    """Tìm các khối mã có tiêu đề "Dòng A–B" đứng trước, theo tệp đang được nói tới."""
    blocks: List[Block] = []
    source: Optional[str] = None
    pending: Optional[Tuple[int, int, int]] = None      # (start, end, vị trí tiêu đề)
    index = 0
    while index < len(lines):
        line = lines[index].rstrip("\r\n")
        fence = FENCE.match(line)
        if fence:
            marker = fence.group(1)
            body: List[str] = []
            index += 1
            while index < len(lines):
                inner = lines[index].rstrip("\r\n")
                stripped = inner.strip()
                if stripped and set(stripped) == {marker[0]} and len(stripped) >= len(marker):
                    break
                body.append(inner)
                index += 1
            if pending and source:
                blocks.append(Block(source, pending[0], pending[1], pending[2], body))
            pending = None
        elif line.startswith("#"):
            pending = None
            file_match = FILE_HEADING.match(line)
            block_match = BLOCK_HEADING.match(line)
            if file_match:
                candidate = file_match.group(1).strip().replace("\\", "/")
                # Đường dẫn không còn tệp (đã đổi tên/xóa) vẫn được ghi nhận, để check() báo [THIẾU TỆP]. Bỏ qua nó
                # thì các khối bên dưới bị so nhầm với tệp đứng trước, hoặc bị bỏ qua mà không có lời báo nào.
                if (PROJECT_ROOT / candidate).is_file() or LOOKS_LIKE_PATH.match(candidate):
                    source = candidate
            elif block_match:
                start = int(block_match.group(2))
                end = int(block_match.group(4) or start)
                pending = (start, end, index)
        index += 1
    return blocks


def locate(code: List[str], source_lines: List[str], expected_start: int) -> Optional[int]:
    """Tìm đoạn `code` trong tệp nguồn; trả dòng bắt đầu (từ 1) gần `expected_start` nhất, không có thì None."""
    size = len(code)
    if size == 0:
        return None
    found = [pos + 1 for pos in range(len(source_lines) - size + 1) if source_lines[pos:pos + size] == code]
    return min(found, key=lambda value: abs(value - expected_start)) if found else None


def first_difference(code: List[str], expected: List[str]) -> str:
    """Mô tả chỗ khác nhau đầu tiên giữa đoạn trong tài liệu và đoạn trong tệp nguồn."""
    for offset, (doc_line, src_line) in enumerate(zip(code, expected)):
        if doc_line != src_line:
            return f"lệch ở dòng thứ {offset + 1} của khối:\n      tài liệu: {doc_line!r}\n      mã nguồn: {src_line!r}"
    return f"khối trong tài liệu có {len(code)} dòng, khoảng dòng khai báo có {len(expected)} dòng"


def ranges(numbers: List[int]) -> str:
    """[1, 2, 3, 7, 8] -> '1–3, 7–8'."""
    parts: List[str] = []
    for number in numbers:
        if parts and parts[-1][1] == number - 1:
            parts[-1][1] = number
        else:
            parts.append([number, number])
    return ", ".join(f"{a}" if a == b else f"{a}–{b}" for a, b in parts)


def check(documents: List[Path]) -> int:
    """Kiểm tra các tài liệu; trả số lỗi."""
    problems = 0
    covered: Dict[str, Set[int]] = {}
    sources: Dict[str, List[str]] = {}
    absent: Set[Tuple[str, str]] = set()        # (tài liệu, tệp nguồn không còn) đã báo
    for document in documents:
        raw = document.read_text(encoding="utf-8")
        lines = raw.splitlines(keepends=True)
        changed = False
        blocks = parse_document(lines)
        for block in blocks:
            if block.source in TEP_KHONG_DOC:
                continue
            if block.source not in sources:
                if not (PROJECT_ROOT / block.source).is_file():
                    if (document.name, block.source) not in absent:
                        absent.add((document.name, block.source))
                        problems += 1
                        print(f"[THIẾU TỆP] {document.name}: `{block.source}` không còn trong dự án (đã đổi tên "
                              "hoặc xóa?) -> sửa đường dẫn ở tiêu đề cấp 2, hoặc bỏ phần này khỏi tài liệu")
                    continue
                text = (PROJECT_ROOT / block.source).read_text(encoding="utf-8-sig")
                sources[block.source] = [item.rstrip() for item in text.splitlines()]
            source_lines = sources[block.source]
            code = strip_annotations(block.code)
            expected = source_lines[block.start - 1:block.end]
            where = f"{document.name}: `{block.source}` dòng {block.start}–{block.end}"
            # Vế sau dành cho tệp mà CHÍNH MÃ NGUỒN có chứa dấu "◄" (ví dụ tệp này, ở phần docstring nêu ví dụ):
            # dòng đó trong tài liệu cũng bị coi là chú thích và bị bỏ, nên so với mã nguồn đã bỏ theo cùng cách
            if code == expected or code == strip_annotations(expected):
                covered.setdefault(block.source, set()).update(range(block.start, block.end + 1))
                continue
            actual = locate(code, source_lines, block.start)
            if actual is None:
                problems += 1
                print(f"[KHÁC NỘI DUNG] {where}\n    {first_difference(code, expected)}")
                continue
            actual_end = actual + len(code) - 1
            covered.setdefault(block.source, set()).update(range(actual, actual_end + 1))
            if TU_SUA_SO_DONG:
                heading = lines[block.heading_index]
                match = BLOCK_HEADING.match(heading)
                separator = match.group(3) or "–"
                new_range = f"{actual}" if actual == actual_end and not match.group(4) else f"{actual}{separator}{actual_end}"
                lines[block.heading_index] = match.group(1) + new_range + heading[match.end():]
                changed = True
                print(f"[ĐÃ SỬA SỐ DÒNG] {where} -> {actual}–{actual_end}")
            else:
                problems += 1
                print(f"[LỆCH SỐ DÒNG] {where}: nội dung đúng nhưng nay nằm ở dòng {actual}–{actual_end} "
                      "(đặt TU_SUA_SO_DONG = True để tự sửa)")
        if changed:
            document.write_text("".join(lines), encoding="utf-8", newline="")
        if not blocks:
            print(f"[GHI CHÚ] {document.name}: không có khối mã nào gắn với tiêu đề 'Dòng A–B'")

    if KIEM_TRA_DO_PHU:
        for source, source_lines in sorted(sources.items()):
            missing = [number for number, text in enumerate(source_lines, start=1)
                       if text.strip() and number not in covered.get(source, set())]
            if missing:
                problems += 1
                print(f"[CHƯA GIẢI THÍCH] `{source}`: {len(missing)} dòng chưa có trong tài liệu: {ranges(missing)}")
    return problems


def main() -> int:
    """Điểm vào: không tham số = mọi tài liệu .md trong thư mục này; có tham số = chỉ các tệp được nêu."""
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            stream.reconfigure(encoding="utf-8", errors="replace")
    names = sys.argv[1:]
    # README.md là trang mục lục, không chép mã nguồn nên không có gì để so
    everything = sorted(path for path in HERE.glob("*.md") if path.name != "README.md")
    documents = [HERE / name for name in names] if names else everything
    missing = [str(path) for path in documents if not path.is_file()]
    if missing:
        print("Không thấy tệp: " + ", ".join(missing))
        return 2
    problems = check(documents)
    print(f"\nĐã kiểm tra {len(documents)} tài liệu: " + ("KHỚP HẾT." if problems == 0 else f"{problems} vấn đề."))
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

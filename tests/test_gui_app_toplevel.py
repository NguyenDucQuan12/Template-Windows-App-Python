"""
Kiểm thử lớp cửa sổ phụ dùng chung `AppToplevel` và hộp hỏi một dòng chữ `AppInputDialog`
(src/gui/app_toplevel.py).

Điều cần giữ: một cửa sổ phụ chỉ HIỆN MỘT LẦN (không hiện - ẩn - hiện lại), nằm đúng chỗ, mang icon của
ứng dụng (không bị CustomTkinter đè icon sau 200 ms), và ô được chọn giữ được con trỏ nhập liệu.

Chạy:  python -m unittest tests.test_gui_app_toplevel -v      (cần màn hình Windows)
"""
import os
import tkinter
from unittest import mock

import customtkinter as ctk

from tests.test_gui_smoke import GuiTestCase

from gui import app_toplevel
from gui.app_toplevel import CTK_DEFAULT_ICON, AppInputDialog, AppToplevel
from utils.constants import IMAGE


class SampleDialog(AppToplevel):
    """Hộp thoại mẫu, dựng như các hộp thoại thật; đếm số lần cửa sổ được hiện và bị ẩn."""

    def __init__(self, master, *, show=True, focus_entry=False, **present_options):
        super().__init__(master)
        self.maps = 0
        self.unmaps = 0
        self.bind("<Map>", lambda event: self._count(event, "maps"), add="+")
        self.bind("<Unmap>", lambda event: self._count(event, "unmaps"), add="+")
        self.title("Hộp thoại mẫu")
        self.resizable(False, False)
        self.entry = ctk.CTkEntry(self, width=260)
        self.entry.pack(padx=30, pady=(30, 10))
        ctk.CTkButton(self, text="Đồng ý").pack(padx=30, pady=(0, 30))
        if focus_entry:
            present_options["focus"] = self.entry
        self.present_options = present_options
        if show:
            self.present(**present_options)

    def _count(self, event, name):
        if event.widget is self:            # sự kiện của widget con cũng đi qua cửa sổ: không đếm
            setattr(self, name, getattr(self, name) + 1)

    def alpha(self) -> float:
        return float(self.attributes("-alpha"))


class AppToplevelTests(GuiTestCase):
    def open(self, **options) -> SampleDialog:
        dialog = SampleDialog(self.root, **options)
        self.addCleanup(self.close, dialog)
        return dialog

    @staticmethod
    def close(dialog):
        try:
            dialog.destroy()
        except tkinter.TclError:
            pass

    def wait_until_shown(self, dialog):
        self.assertTrue(self.pump(lambda: dialog.alpha() == 1.0), "cửa sổ phải hiện rõ sau khi vẽ xong")

    def owner_of(self, dialog) -> str:
        return str(self.root.tk.call("wm", "transient", dialog))

    # ------------------------------------------------------------------ hiện đúng một lần
    def test_window_stays_hidden_until_present_is_called(self):
        dialog = self.open(show=False)
        self.settle(0.35)               # qua các mốc 5 ms, 10 ms và 200 ms của CustomTkinter
        self.assertEqual(dialog.state(), "withdrawn")
        self.assertEqual(dialog.maps, 0, "cửa sổ không được hiện khi nội dung còn đang dựng")

        dialog.present(center_on=self.root)
        self.wait_until_shown(dialog)
        self.assertEqual(dialog.state(), "normal")
        self.assert_no_tk_errors()

    def test_window_is_shown_exactly_once(self):
        dialog = self.open(center_on=self.root)
        self.settle(0.5)
        self.assertEqual((dialog.maps, dialog.unmaps), (1, 0),
                         "cửa sổ phải hiện một lần và không bị ẩn đi rồi hiện lại")
        self.assertEqual(dialog.state(), "normal")
        self.assert_no_tk_errors()

    def test_window_is_transparent_until_its_content_has_been_painted(self):
        dialog = self.open(center_on=self.root)
        self.assertEqual(dialog.alpha(), 0.0, "vừa mở thì chưa vẽ gì: cửa sổ còn trong suốt")
        self.wait_until_shown(dialog)
        self.assert_no_tk_errors()

    def test_window_appears_even_when_no_paint_request_arrives(self):
        """Không có <Expose> (cửa sổ bị che kín...): hẹn giờ dự phòng vẫn phải cho cửa sổ hiện."""
        with mock.patch.object(app_toplevel, "REVEAL_TIMEOUT_MS", 60), \
                mock.patch.object(AppToplevel, "_on_first_expose", lambda self, event=None: None):
            dialog = self.open(center_on=self.root)
            self.wait_until_shown(dialog)
        self.assert_no_tk_errors()

    def test_closing_before_the_reveal_cancels_the_pending_callbacks(self):
        dialog = self.open(center_on=self.root)
        jobs = list(dialog._reveal_jobs)  # pylint: disable=protected-access
        self.assertTrue(jobs)
        dialog.destroy()
        pending = self.root.tk.splitlist(self.root.tk.call("after", "info"))
        self.assertFalse(set(jobs) & set(pending), "lệnh hẹn của cửa sổ đã đóng phải được hủy")
        self.settle(0.4)
        self.assert_no_tk_errors()

    # ------------------------------------------------------------------ icon
    def test_application_icon_is_set_and_the_library_icon_is_refused(self):
        with mock.patch.object(tkinter.Wm, "wm_iconbitmap", autospec=True) as set_icon:
            dialog = self.open(center_on=self.root)
            self.settle(0.35)           # CustomTkinter tự đặt icon của nó ở mốc 200 ms
            dialog.iconbitmap(os.path.join("thu_muc", CTK_DEFAULT_ICON))
            # Chỉ xét các lần đặt icon cho chính hộp thoại (cửa sổ gốc của bộ kiểm thử cũng tự đặt icon)
            names = [os.path.basename(str(call.args[1])) for call in set_icon.call_args_list
                     if call.args[0] is dialog]
            self.assertEqual(names, [os.path.basename(IMAGE["ICO_IMG"].replace("\\", "/"))])

            dialog.iconbitmap("icon_khac.ico")      # icon do người lập trình tự đặt thì vẫn được nhận
            self.assertEqual(os.path.basename(str(set_icon.call_args.args[1])), "icon_khac.ico")

    # ------------------------------------------------------------------ vị trí
    def test_dialog_sits_over_its_visible_owner(self):
        dialog = self.open(center_on=self.root)
        self.wait_until_shown(dialog)
        self.settle(0.1)
        self.assertEqual(self.owner_of(dialog), str(self.root), "hộp thoại phải là cửa sổ con của cửa sổ chính")
        dialog_centre = dialog.winfo_rootx() + dialog.winfo_width() / 2
        owner_centre = self.root.winfo_rootx() + self.root.winfo_width() / 2
        self.assertLess(abs(dialog_centre - owner_centre), 24)     # sai lệch = độ dày viền cửa sổ
        self.assertGreaterEqual(dialog.winfo_rooty(), self.root.winfo_rooty())

    def test_hidden_owner_gives_a_standalone_window_in_the_middle_of_the_screen(self):
        hidden = tkinter.Toplevel(self.root)
        hidden.withdraw()
        self.addCleanup(hidden.destroy)
        dialog = self.open(center_on=hidden)
        self.wait_until_shown(dialog)
        self.settle(0.1)
        self.assertEqual(self.owner_of(dialog), "", "cửa sổ mốc đang ẩn thì hộp thoại phải đứng độc lập")
        dialog_centre = dialog.winfo_rootx() + dialog.winfo_width() / 2
        self.assertLess(abs(dialog_centre - dialog.winfo_screenwidth() / 2), 24)

    # ------------------------------------------------------------------ quyền nhập liệu
    def test_modal_dialog_keeps_the_grab_and_the_chosen_field_keeps_the_focus(self):
        other = ctk.CTkEntry(self.root)
        other.place(x=10, y=10)
        self.addCleanup(other.destroy)
        other.focus_force()             # như người dùng đang đứng ở một ô của cửa sổ chính
        self.settle(0.1)

        dialog = self.open(center_on=self.root, modal=True, focus_entry=True)
        self.wait_until_shown(dialog)
        self.settle(0.2)                # qua mốc 10 ms: CustomTkinter không được trả con trỏ về ô cũ
        self.assertEqual(str(self.root.grab_current()), str(dialog))
        self.assertEqual(str(dialog.focus_lastfor()), str(dialog.entry._entry))  # pylint: disable=protected-access
        self.assert_no_tk_errors()


class AppInputDialogTests(GuiTestCase):
    def ask(self, act, **options):
        """Mở hộp thoại, chạy `act(dialog)` khi nó đã hiện, trả về kết quả của get_input()."""
        dialog = AppInputDialog(self.root, title="Đổi tên", text="Tên mới:", **options)
        self.addCleanup(AppToplevelTests.close, dialog)
        self.root.after(150, lambda: act(dialog))
        # get_input() chờ tới khi hộp thoại đóng: tự đóng sau 5 giây để một lỗi không làm treo cả bộ kiểm thử
        failsafe = self.root.after(5000, lambda: AppToplevelTests.close(dialog))
        try:
            return dialog.get_input()
        finally:
            self.root.after_cancel(failsafe)

    def test_typed_text_is_returned_when_the_user_presses_enter(self):
        def act(dialog):
            dialog.entry.insert("end", "Tên mới")
            dialog.event_generate("<Return>")

        self.assertEqual(self.ask(act), "Tên mới")
        self.assert_no_tk_errors()

    def test_initial_value_is_prefilled_selected_and_the_dialog_is_modal(self):
        seen = {}

        def act(dialog):
            seen["text"] = dialog.entry.get()
            seen["selected"] = bool(dialog.entry._entry.selection_present())  # pylint: disable=protected-access
            seen["grab"] = str(self.root.grab_current())
            seen["focus"] = str(dialog.focus_lastfor())
            seen["expected"] = (str(dialog), str(dialog.entry._entry))  # pylint: disable=protected-access
            dialog._accept()  # pylint: disable=protected-access

        self.assertEqual(self.ask(act, initial_value="Tên cũ"), "Tên cũ")
        self.assertEqual(seen["text"], "Tên cũ")
        self.assertTrue(seen["selected"], "chữ điền sẵn phải được bôi đen để gõ là thay luôn")
        self.assertEqual((seen["grab"], seen["focus"]), seen["expected"])
        self.assert_no_tk_errors()

    def test_cancel_escape_and_the_close_button_all_return_none(self):
        ways = {
            "nút Hủy": lambda dialog: dialog._cancel(),  # pylint: disable=protected-access
            "phím Esc": lambda dialog: dialog.event_generate("<Escape>"),
            "nút X": lambda dialog: dialog.tk.call(dialog.protocol("WM_DELETE_WINDOW")),
        }
        for name, close in ways.items():
            with self.subTest(name):
                def act(dialog, close=close):
                    dialog.entry.insert("end", "đã gõ nhưng không lưu")
                    close(dialog)

                self.assertIsNone(self.ask(act))
        self.assert_no_tk_errors()

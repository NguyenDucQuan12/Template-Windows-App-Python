# Báo cáo rà soát lỗi vận hành

Ngày rà soát: 26/12/2026. Phạm vi: toàn bộ mã trong `src/`, `update_app/`, `update_server/`, `tools/`, script SQL trong
`docs/database/`, bộ kiểm thử, các công cụ của skill Claude (`.claude/skills/.../scripts`) và các tài liệu hướng dẫn.

## Tóm tắt

- **Cách làm.** Đọc từng tệp mã nguồn (cũng là lúc viết bộ tài liệu giải thích từng dòng), ghi lại mọi chỗ có thể sai
  khi phần mềm chạy thật, rồi chạy thử những chỗ rõ ràng. Lỗi nào chắc chắn và sửa gọn được thì đã sửa kèm kiểm thử.
- **Kết quả.** 40 lỗi có sẵn trong mã và tài liệu đã được sửa (mục 2.1 tới 2.5), cùng 8 lỗi trong các công cụ của
  skill Claude (mục 2.7). 26 lỗi trong phần mới viết ở đợt này được tìm ra khi rà soát lại và sửa trước khi bàn
  giao (mục 2.6). 33 điểm đã xác nhận bằng cách đọc mã nhưng **chưa sửa**, kèm lý do và hướng xử lý (mục 3).
  76 dòng nghi vấn **chưa kiểm chứng**, phần lớn ở các trang sao lưu/giám sát SQL Server và ở script SQL (mục 4).
  Sau khi bàn giao, 1 lỗi giao diện do người dùng báo đã được sửa (mục 2.8), và việc đăng xuất từ xa được làm cho có
  tác dụng ngay với phần mềm đang mở, kèm khung xem phiên đăng nhập ở trang chủ (mục 2.9). Tiếp đó, thông báo của
  chuông được lưu vào CSDL tối đa 30 ngày và phần mềm tự báo năm việc đáng biết, trong đó có "đã cập nhật lên phiên
  bản mới" (mục 2.10).
- **Việc bạn cần tự làm** vì tôi không làm thay được: mục 1.
- **Trạng thái kiểm thử sau khi sửa:** xem mục 6.

Mức độ dùng trong báo cáo:

| Mức | Nghĩa |
|---|---|
| Nặng | Một chức năng chính không dùng được, hoặc lộ dữ liệu bí mật |
| Vừa | Sai trong tình huống có thể gặp khi vận hành bình thường; có cách tránh |
| Thấp | Hiếm gặp, hoặc chỉ gây khó chịu / thông báo sai |

---

## 1. Việc cần bạn tự làm

### 1.1. Đổi mật khẩu đã lọt vào lịch sử git (Nặng)

Hai giá trị bí mật đã được commit lên repo công khai. Tôi đã thay chúng trong bản hiện tại, nhưng **các commit cũ vẫn
chứa giá trị gốc**, ai tải repo về cũng đọc được:

| Tệp | Thứ đã lọt | Việc nên làm |
|---|---|---|
| `docs/database/06_seed_admin_user.sql` (commit `27af471`) | Tên, email cá nhân, mã băm scrypt và muối của mật khẩu một tài khoản Admin thật | Đổi mật khẩu tài khoản Admin đó trên mọi CSDL đã chạy script này. Mã băm scrypt không đảo ngược trực tiếp được, nhưng mật khẩu yếu vẫn dò ra được khi có cả mã băm lẫn muối |
| `src/services/test_database_load.py` (các commit trước bản này) | Mật khẩu của một tài khoản SQL, viết thẳng trong mã | Đổi mật khẩu login SQL đó nếu nó có thật trên máy chủ nào |

Tôi **không viết lại lịch sử git**: việc đó thay đổi mã băm của mọi commit, làm hỏng mọi bản sao đã tải về, và cần bạn
quyết định. Đổi mật khẩu là đủ để các giá trị cũ thành vô dụng. Nếu vẫn muốn xóa khỏi lịch sử, công cụ thường dùng là
`git filter-repo`, sau đó phải `git push --force` và mọi người phải tải lại repo.

### 1.2. Cấp khóa OTP riêng trước khi triển khai (Vừa)

Chưa cấp `OTP_HMAC_KEY` thì phần mềm dùng một khóa mặc định viết sẵn trong mã nguồn công khai (và ghi cảnh báo vào
log). Tạo một khóa ngẫu nhiên rồi nhúng hoặc cấp cho máy theo [HUONG_DAN_KHOA_BI_MAT.md](HUONG_DAN_KHOA_BI_MAT.md), mục 6.

### 1.3. Chạy lại một script SQL trên CSDL đang dùng (Vừa)

Bản sửa cho lỗi "tài khoản liên kết cả Google lẫn Facebook không đăng nhập được" gồm hai phần. Phần Python có hiệu lực
ngay với CSDL hiện tại. Phần SQL, [`docs/database/13_proc_user_login_external.sql`](database/13_proc_user_login_external.sql),
mới được **kiểm tra cú pháp**, chưa chạy trên CSDL nào. Khi tiện, hãy chạy lại tệp này bằng SSMS trên CSDL thử nghiệm
trước, rồi tới CSDL thật.

### 1.4. Thử cấp quyền SQL tối thiểu trên CSDL thử nghiệm (Thấp)

Hướng dẫn cấp quyền hẹp cho tài khoản SQL của phần mềm (mục 4.1 của `HUONG_DAN_KHOA_BI_MAT.md` và mục 7.3 của
`HUONG_DAN_CO_SO_DU_LIEU.md`) được viết từ việc đọc mã: liệt kê đúng các bảng mà Python đọc/ghi trực tiếp. Tôi chưa
chạy phần mềm với một tài khoản bị giới hạn như vậy. Hãy thử trên CSDL thử nghiệm trước khi áp dụng.

### 1.5. Thử và chạy lại lệnh cấp cấu hình cho máy (Vừa)

Lệnh `--provision-db` và `--provision-secrets` được sửa trong đợt này (mục 2.1, ba dòng cuối bảng). Bước đổi **chủ sở
hữu** của thư mục và tệp chỉ chạy được bằng quyền Administrator. Phiên làm việc của tôi không có quyền đó, nên bước
này mới được kiểm thử bằng giả lập; bước khóa quyền đọc/ghi (kể cả gỡ quyền cấp riêng) thì đã chạy thật trên một
thư mục tạm. Việc cần làm:

1. Trên một máy thử, mở Command Prompt bằng *Run as administrator*, chạy `--provision-db` (và `--provision-secrets`
   nếu dùng), rồi `--show-machine-db`. Lệnh cấp phải in "Đã ghi cấu hình chung ..." và không có dòng `LỖI`; lệnh xem
   không được in dòng `CẢNH BÁO`.
2. Chạy lại lệnh cấp một lần trên các máy đã cấp bằng bản cũ: bản cũ có thể đã báo thành công dù không khóa được
   thư mục, và không gỡ quyền mà một tài khoản khác đã tự thêm trên thư mục. Sau đó `icacls "C:\ProgramData\<app>"`
   phải chỉ còn ba dòng: SYSTEM, Administrators, Users.
3. Khi mọi máy đã chạy lại, đặt `IGNORE_UNTRUSTED_MACHINE_CONFIG = True` trong `src/services/db_machine_config.py`.
   Từ đó `database.json` do một người dùng thường đặt sẵn bị bỏ qua hẳn; hiện nó mới chỉ bị ghi cảnh báo (mục 3.3).

Giải thích đầy đủ: [HUONG_DAN_KHOA_BI_MAT.md](HUONG_DAN_KHOA_BI_MAT.md), mục 8.4.

### 1.6. Những điều nên biết

- Repo đang chứa địa chỉ mạng nội bộ và tên thư mục chia sẻ thật của bạn (`data/update_information.json`,
  `update_app/run_publish.py`, các ví dụ về Chatbot). Đây là địa chỉ riêng, bên ngoài không truy cập được, nên rủi ro
  thấp; tôi giữ nguyên vì đó là cấu hình đang dùng của bạn.
- Mật khẩu nhúng trong exe chỉ được **làm rối**, không phải mã hóa an toàn tuyệt đối. Luôn dùng tài khoản quyền tối
  thiểu cho mọi thứ nhúng vào exe.

### 1.7. Chạy script 07 và thử đăng xuất từ xa trên hai máy (Thấp)

Phần bổ sung ở mục 2.9 chạy được ngay với CSDL hiện tại. Hai việc cần bạn làm khi tiện:

- Chạy [`docs/database/07_table_auth_session_activity.sql`](database/07_table_auth_session_activity.sql) bằng SSMS, trên
  CSDL thử nghiệm trước rồi tới CSDL thật. Tệp chỉ tạo một bảng mới, không sửa bảng nào. Chưa chạy thì trang chủ
  không biết phiên nào đang mở phần mềm; mọi thứ khác vẫn hoạt động.
- Thử trên hai máy thật: đăng nhập một tài khoản thường ở máy A, đăng nhập Admin ở máy B, bấm "Đăng xuất thiết bị đã
  chọn"; máy A phải về màn hình đăng nhập trong khoảng 5 giây. Tôi mới thử việc này với CSDL giả lập.

Máy còn chạy bản phần mềm cũ không tự thoát khi bị đăng xuất từ xa; hãy phát hành bản mới để mọi máy cập nhật.
Chi tiết: [HUONG_DAN_PHIEN_DANG_NHAP.md](HUONG_DAN_PHIEN_DANG_NHAP.md).

### 1.8. Chạy script 08 để thông báo được lưu (Thấp)

Phần bổ sung ở mục 2.10 chạy được ngay với CSDL hiện tại, nhưng khi đó thông báo chỉ nằm trong bộ nhớ như trước. Để
thông báo được lưu, đi theo tài khoản sang máy khác và gửi được cho người khác:

- Chạy [`docs/database/08_table_user_notifications.sql`](database/08_table_user_notifications.sql) bằng SSMS, trên CSDL
  thử nghiệm trước rồi tới CSDL thật. Tệp chỉ tạo một bảng mới và một chỉ mục, không sửa bảng nào. Phần mềm đang mở tự
  nhận ra bảng sau tối đa 10 phút.
- Thử trên hai máy thật: đăng ký một tài khoản mới ở máy A; quản trị viên đang mở phần mềm ở máy B phải thấy thông báo
  "Tài khoản mới chờ kích hoạt" trên chuông trong khoảng 30 giây. Tôi mới thử việc này với CSDL giả lập.

Chi tiết: [HUONG_DAN_THONG_BAO.md](HUONG_DAN_THONG_BAO.md), mục 4 và 5.

---

## 2. Đã sửa

Cột "Kiểm thử" ghi tệp có kiểm thử cho bản sửa. Ô để trống là thay đổi không có kiểm thử tự động (ảnh, câu chữ, chú
thích).

### 2.1. Bảo mật và an toàn dữ liệu

| # | Mức | Vấn đề | Đã sửa thế nào | Kiểm thử |
|---|---|---|---|---|
| 1 | Nặng | `06_seed_admin_user.sql` chứa dữ liệu của một tài khoản Admin thật | Trả về chuỗi giữ chỗ (xem thêm mục 1.1) | |
| 2 | Nặng | `test_database_load.py` viết cứng mật khẩu SQL | Bỏ giá trị; script hỏi mật khẩu khi chạy (xem thêm mục 1.1) | |
| 3 | Vừa | Trang "Lập lịch sao lưu": tệp `.cmd` tạm (có thể chứa mật khẩu Windows) nằm lại trong `TEMP` nếu đóng cửa sổ bằng nút X | Tệp tự xóa **trước** khi dừng chờ phím | `test_safety_guards` |
| 4 | Vừa | Dọn tệp sao lưu cũ: gõ đuôi `bak` (thiếu dấu chấm) khớp cả tệp không phải bản sao lưu, và thao tác là xóa vĩnh viễn | Chuẩn hóa đuôi tệp, luôn có dấu chấm; có một mục không hợp lệ thì từ chối cả lệnh | `test_safety_guards` |
| 5 | Vừa | Trang chủ không chặn Admin tự khóa, tự xóa, tự hạ quyền hay tự thu hồi phiên của chính mình. Một Admin lỡ tay là không còn ai quản trị | Chặn các thao tác đó với tài khoản đang đăng nhập; nhờ vậy luôn còn ít nhất một Admin | `test_gui_home` |
| 6 | Thấp | Đổi quyền nhận bất kỳ chuỗi nào | Chỉ nhận quyền có trong `LIST_PERMISSION` | `test_safety_guards`, `test_gui_home` |
| 7 | Thấp | Lệnh cấp/xóa cấu hình CSDL của máy (`--provision-db`, `--remove-machine-db`) in nguyên traceback khi ổ đĩa lỗi, tệp bị khóa hoặc Windows không mã hóa được | In một dòng `LỖI: ...`, mã thoát 1 | `test_db_machine_config` |
| 8 | Vừa | `--provision-db` báo thành công cả khi **không khóa được** thư mục cấu hình của máy: lệnh `icacls` được gọi kèm `/C`, mà có `/C` thì `icacls` trả mã thoát 0 dù thất bại (đã chạy thử) | Bỏ `/C`; không khóa được thì in `LỖI: ...`, mã thoát 1, không ghi cấu hình | `test_db_machine_config` |
| 9 | Vừa | Lệnh khóa quyền chạy `icacls /T` bằng quyền Administrator trên một thư mục trong `C:\ProgramData` mà người dùng thường tạo sẵn được. `icacls /T` đi xuyên qua liên kết thư mục (đã chạy thử), nên một liên kết đặt sẵn bên trong làm quản trị viên đổi quyền của cả một cây thư mục ở nơi khác | Chỉ đổi quyền của chính thư mục; thư mục không do quản trị viên tạo ra (hoặc là liên kết) thì bị đổi tên sang một bên, tạo thư mục mới | `test_db_machine_config` |
| 10 | Vừa | Thư mục cấu hình của máy do người dùng thường tạo sẵn vẫn được dùng lại khi cấp. Quyền họ tự thêm cho mình trên thư mục đó còn nguyên (đã chạy thử: `icacls /inheritance:r /grant:r` không gỡ quyền cấp riêng của tài khoản khác), nên họ sửa được `database.json` sau khi quản trị viên đã cấp | Như dòng trên: thư mục đó bị gạt sang một bên (`<tên>.khong-tin-cay`), lệnh in `CẢNH BÁO` kèm tên tệp cấu hình bị bỏ lại. Thư mục được giữ thì bị gỡ mọi quyền cấp riêng (`icacls /reset`) trước khi khóa; khóa xong kiểm tra lại, thư mục bị tráo thành liên kết thì dừng | `test_db_machine_config` |

### 2.2. Đăng nhập và tài khoản

| # | Mức | Vấn đề | Đã sửa thế nào | Kiểm thử |
|---|---|---|---|---|
| 11 | Nặng | Tài khoản liên kết **cả Google lẫn Facebook** không đăng nhập bằng Google/Facebook được: thủ tục trả hai dòng, Python chỉ nhận một nên báo "máy chủ không sẵn sàng" | Thủ tục lọc đúng liên kết đang dùng; Python cũng tự chọn đúng dòng nên chạy được với CSDL chưa cập nhật (xem mục 1.3) | `test_auth_adapter` |
| 12 | Vừa | Đăng ký xong, phần mềm mời "Hãy đăng nhập" trong khi tài khoản mới còn chờ Admin kích hoạt, đăng nhập sẽ bị từ chối | Câu thông báo nói rõ cần chờ kích hoạt | `test_gui_login_flows` |
| 13 | Vừa | Sau một lần đăng nhập Google lỗi, lần đăng nhập bằng mật khẩu kế tiếp có thể bị hủy lặng lẽ khi bấm vào dòng trạng thái | Xóa cờ "đang chờ Google" khi lần đó kết thúc | `test_gui_login_flows` |
| 14 | Vừa | Đăng nhập Google ở màn hình đăng nhập chỉ chờ 30 giây: chọn tài khoản hoặc xác minh hai bước lâu hơn là báo thất bại | Chờ 120 giây, bằng trang chủ | |
| 15 | Vừa | Đăng nhập Google thất bại không để lại nguyên nhân trong log | Ghi tên loại lỗi (không ghi nội dung, vì có thể chứa URL callback) | |
| 16 | Vừa | Tệp cấu hình đăng nhập kiểu cũ lưu sai bảng mã (không phải UTF-8) làm phần mềm không mở được | Báo "cấu hình hỏng" và tiếp tục; tệp có BOM đọc được bình thường | `test_safety_guards` |
| 17 | Thấp | Quên mật khẩu: mật khẩu mới quá dài bị từ chối **sau khi** mã OTP đã bị dùng, phải xin mã khác | Kiểm tra độ dài trước khi dùng mã | `test_gui_login_flows` |
| 18 | Thấp | Quên mật khẩu với email chưa đăng ký: hiện câu lỗi chung "liên hệ IT" thay vì "chưa được đăng ký" | Nhận đúng mã `NOT_FOUND` | `test_gui_login_flows` |
| 19 | Thấp | Mã OTP: chú thích và README nói 8 ký tự, mã sinh ra 10 | Độ dài và bảng ký tự thành hằng số, chú thích khớp với mã | |
| 20 | Thấp | Mở phần mềm lần hai khi bản đang chạy có quyền quản trị: lỗi lạ, không vào log | Hiểu đúng là "đã có một bản đang chạy" | `test_safety_guards` |
| 21 | Thấp | Mã lỗi 51118 của thủ tục gỡ liên kết chưa có câu thông báo riêng | Thêm câu "Dữ liệu vừa bị thay đổi ở nơi khác; hãy tải lại rồi thử lại." | |
| 22 | Vừa | Quên mật khẩu: hạn của mã OTP tính theo đồng hồ máy người dùng, còn SQL Server chỉ nhận hạn nằm trong 0–15 phút tới theo giờ máy chủ. Máy chạy nhanh hơn máy chủ quá 5 phút, hoặc chậm từ 10 phút, không xin được mã (lỗi 51300); lệch ít hơn thì mã sống ngắn hoặc dài hơn 10 phút | Phần mềm chỉ gửi **thời lượng**; SQL Server tự cộng vào giờ của nó. Câu lệnh nằm trong mã Python nên không phải chạy lại script SQL nào. Câu lệnh mới đã được kiểm tra cú pháp và thử các giá trị biên trên SQL Server; chưa chạy trọn luồng quên mật khẩu với CSDL thật | `test_safety_guards` |

### 2.3. Cửa sổ chính và trang chủ

| # | Mức | Vấn đề | Đã sửa thế nào | Kiểm thử |
|---|---|---|---|---|
| 23 | Vừa | Cấu hình CSDL bị khóa mà hỏng: phần mềm dừng với lỗi "application has been destroyed", log ghi "Lỗi chưa được xử lý" | Thoát gọn với mã 1 sau khi đã báo cho người dùng | `test_app_smoke` |
| 24 | Vừa | Bản vá khẩn tải xong lúc đang ở màn hình đăng nhập: không báo gì, hai phút sau phần mềm tự khởi động lại | Hiện hộp thoại báo trước khi không có biểu tượng khay để báo | `test_app_smoke` |
| 25 | Vừa | Lựa chọn giao diện sáng/tối không được nhớ; mỗi lần mở lại về "Dark" | Lưu lựa chọn theo người dùng Windows | `test_appearance` |
| 26 | Vừa | Mở trang chủ không tự tải danh sách tài khoản; phải bấm "Làm mới" | Tự tải ở lần mở đầu | `test_gui_home` |
| 27 | Thấp | Cửa sổ chính lỗi khi khởi tạo: phần mềm tắt im lặng, chỉ có log | Hiện hộp thoại "Không thể khởi động phần mềm" kèm loại lỗi | `test_app_smoke` |
| 28 | Thấp | Updater không nhận việc cài đặt nhưng cờ "đang chờ khởi động lại" vẫn bật, nên không hẹn lại | Xóa cờ khi không khởi động lại được | |
| 29 | Thấp | Biểu tượng "Đăng xuất" bản tối là nét đen, gần như vô hình trên nền tối; màn hình đăng nhập dùng một ảnh nền cho cả hai giao diện | Vẽ lại biểu tượng; thêm ảnh nền riêng cho giao diện sáng | |
| 30 | Vừa | Liên kết Google cho một tài khoản làm mọi phiên đã cấp cho tài khoản đó hết hiệu lực (thủ tục tăng `AuthVersion`) mà không báo: trang "Trò chuyện" và việc ghi nhớ đăng nhập ngừng chạy cho tới khi đăng nhập lại | Hộp thoại kết quả nói rõ: với chính mình thì cần đăng xuất rồi đăng nhập lại, với tài khoản khác thì người đó sẽ phải đăng nhập lại. Phần mềm chưa tự cấp phiên mới (mục 3.2) | `test_gui_home` |

### 2.4. Công cụ phát hành và cập nhật

| # | Mức | Vấn đề | Đã sửa thế nào | Kiểm thử |
|---|---|---|---|---|
| 31 | Vừa | Kiểm tra tệp nhạy cảm trong bản build: gõ sai thư mục thì công cụ in "Không phát hiện tệp nhạy cảm" (mã 0), dễ tưởng bản build sạch | Thư mục không tồn tại là lỗi, mã thoát 2 | `update_app/tests/test_audit.py` |
| 32 | Vừa | Tạo khóa ký có mật khẩu bảo vệ, nhấn Enter hai lần: khóa bí mật được ghi không mã hóa, không cảnh báo | Từ chối mật khẩu trống | `update_app/tests/test_run_scripts.py` |
| 33 | Thấp | Nhấp đúp một tệp công cụ, gặp lỗi ngoài dự kiến: cửa sổ đóng ngay, không đọc được lỗi | In lỗi rồi vẫn chờ Enter | `update_app/tests/test_run_scripts.py` |
| 34 | Vừa | Hướng dẫn gửi email bảo đặt cấu hình relay vào `data/email.json` rồi đóng gói kèm exe, nhưng bước soát bản build coi `email.json` là tệp nhạy cảm và **dừng phát hành**: làm theo hướng dẫn thì không phát hành được | Hướng dẫn chuyển sang nhúng cấu hình relay bằng `tools/embed_secrets.py` (không có mật khẩu nào trong đó) và nêu rõ không đóng gói `data/email.json` | |

### 2.5. Môi trường và chú thích sai

| # | Mức | Vấn đề | Đã sửa thế nào |
|---|---|---|---|
| 35 | Vừa | Môi trường ảo `.venv_source` trên máy này thiếu ba thư viện Markdown dù `requirements.txt` có: trang "Trò chuyện" không mở được, 4 kiểm thử lỗi | Cài đúng phiên bản. Máy khác gặp lỗi tương tự: chạy lại `pip install -r requirements.txt` |
| 36 | Thấp | `04_table_user_otp.sql` ghi mã OTP được băm SHA-256; thực tế là HMAC-SHA256 có khóa | Sửa chú thích |
| 37 | Thấp | Chú thích trong `verify_and_consume_otp()` nói ngược với mã (mã đúng mới bị ghi "đã dùng", không phải mã sai) | Sửa chú thích |
| 38 | Thấp | Hằng số màu `TRANSPARENT_COLOR` có giá trị mà Tk không nhận (chưa nơi nào dùng) | Đổi thành `"transparent"` |
| 39 | Thấp | Chú thích trong `paths.py`, `db_embedded_config.py`, `.gitignore` và README nói thư mục `data` được đóng gói nguyên vào exe; cấu hình đóng gói thực tế chỉ lấy `data/update_information.json` | Sửa cho đúng. Lời khuyên "không để mật khẩu trong `data/`" vẫn giữ |
| 40 | Thấp | Chú thích ở nút "Lấy OTP" (`login_gui.py`) nói máy chủ tự sinh và gửi mã; thực tế mã được sinh trong phần mềm, CSDL chỉ giữ bản băm | Sửa chú thích |

### 2.6. Phần mới viết trong đợt này cũng được rà soát lại

Chuông thông báo, kho khóa bí mật, các chức năng mới của trang chủ và các công cụ chạy bằng thông số trong tệp được
viết trong đợt này. Chúng được đọc lại theo đúng cách đã làm với mã cũ; 26 lỗi dưới đây được tìm ra và sửa trước khi
bàn giao, nên chưa từng có trong bản nào bạn đã dùng. Liệt kê để bạn biết những tình huống đã được thử.

| Phần | Tình huống đã sửa | Kiểm thử |
|---|---|---|
| Notification Server | API tốt nhưng cổng WebSocket hỏng: nối lại vài giây một lần mãi mãi và báo lỗi đỏ. Nay hỏng 3 lần liên tiếp thì hỏi định kỳ 5 phút rồi thử lại, không báo đỏ | `test_notification_service` |
| Notification Server | Đồng hồ máy người dùng chạy nhanh hơn máy chủ làm lỡ thông báo tức thời. Nay con trỏ sự kiện lấy theo giờ máy chủ | `test_notification_service` |
| Notification Server | Vừa bấm "đã đọc" có thể bật lại thành chưa đọc; gửi lỗi một lần là thao tác mất. Nay kho nhớ thao tác tới khi máy chủ xác nhận, lỗi tạm thời thì gửi lại (tối đa 3 lần), máy chủ từ chối tài khoản thì giữ lại | `test_notification_service` |
| Notification Server | `NOTIFICATION_VERIFY_TLS=0` không có tác dụng với `wss://` | `test_notification_service` |
| Notification Server | Sai tài khoản dịch vụ: mỗi lần bấm "đã đọc" làm phần mềm đăng nhập lại ngay, dễ bị máy chủ khóa tài khoản | `test_notification_service` |
| Notification Server | Sổ ghi thứ tự thông báo lớn dần theo thời gian chạy; thời điểm bất thường làm việc đổi múi giờ ném lỗi | `test_notification_service` |
| Chuông | Bấm "Hiện thêm" làm danh sách nhảy cóc | `test_gui_notifications` |
| Chuông | Lỗi của tác vụ tự động (có thể chứa tên máy chủ, đường dẫn) hiện cho mọi người dùng, kể cả người đăng nhập sau. Nay chỉ báo cho người mở được trang "Lập lịch" | `test_app_smoke` |
| Kho khóa bí mật | Tệp kho bị hỏng thì lần lưu kế tiếp ghi đè, mất mọi khóa cũ. Nay báo lỗi, không ghi đè | `test_secret_store` |
| Kho khóa bí mật | Windows không mã hóa được (DPAPI lỗi) thì khóa bị lưu dạng thường mà không ai biết. Nay từ chối lưu | `test_secret_store` |
| Kho khóa bí mật | Lệnh cấp khóa in traceback khi DPAPI lỗi; lệnh xóa kho báo "không có gì để xóa" dù vừa xóa tệp hỏng | `test_secret_store` |
| Kho khóa bí mật | Người dùng thường tự tạo được `secrets.json` trong `C:\ProgramData` trước khi quản trị viên cấp khóa, và phần mềm của mọi người dùng chung máy sẽ lấy giá trị trong đó (ví dụ địa chỉ máy chủ thông báo). Nay kho của máy chỉ được dùng khi tệp và thư mục có chủ sở hữu là Administrators/SYSTEM; kho đặt sẵn không được gộp, không được sửa từng khóa, và lệnh xem in cảnh báo | `test_secret_store`, `test_db_machine_config` |
| Cấu hình của máy | Lệnh cấp gạt thư mục lạ sang một bên mang theo cả tệp của loại kia (`database.json` và `secrets.json` nằm chung thư mục) mà không báo. Nay in tên tệp bị bỏ lại và lệnh cần chạy để cấp lại | `test_db_machine_config` |
| Cấu hình của máy | Lệnh xem cấu hình gặp tệp hỏng chỉ in `LỖI`, không in cảnh báo về chủ sở hữu. Nay cảnh báo được in trước khi đọc tệp | `test_db_machine_config` |
| Cấu hình của máy | Thư mục lạ cho đổi tên nhưng không cho đọc bên trong (đã chạy thử với quyền NTFS như vậy): lệnh cấp dừng sau khi đã gạt thư mục cũ đi mà chưa tạo thư mục mới, phải chạy lần hai. Nay lệnh chạy trọn trong một lần | `test_db_machine_config` |
| Trang chủ | Sau một thao tác thành công, nếu lượt tải lại lỗi thì bảy nút thao tác bị khóa tới khi chọn dòng khác | `test_gui_home` |
| Trang chủ | Kết quả tạo tài khoản về muộn đóng nhầm hộp thoại mới mở thay vì hộp thoại đã gửi yêu cầu | `test_gui_home` |
| Trang chủ | Ngày giờ bất thường (trước 1970) làm việc lọc/sắp xếp danh sách dừng giữa chừng | `test_home_helpers` |
| Trang chủ | Hộp thoại tạo tài khoản đếm độ dài mật khẩu khác với tầng CSDL (biểu tượng cảm xúc tính 1 thay vì 2) | `test_gui_home` |
| Công cụ phát hành | Bật "hỏi lại trước khi phát hành" nhưng chạy ở nơi không có bàn phím thì công cụ phát hành luôn. Nay không hỏi được thì dừng | `update_app/tests/test_publish_cli.py` |
| Công cụ trong `tools/` | `Ctrl+C` in traceback và đóng cửa sổ ngay | `test_secret_tools` |
| Tài liệu | Hướng dẫn khóa bí mật chỉ `GRANT EXECUTE`, thiếu quyền trên ba bảng mà Python dùng trực tiếp: làm theo thì không đăng nhập được. Đã sửa cho khớp với mã (xem mục 1.4) | |
| Tài liệu | Kiểm thử ví dụ của tài liệu nạp đè lên trang cùng tên mà dự án đã chép vào `src/` | `test_gui_doc_examples` |
| Tài liệu | Máy kiểm tra tài liệu bỏ qua lặng lẽ các khối của một tệp mã nguồn đã đổi tên hoặc xóa. Nay báo `[THIẾU TỆP]` | |
| Công cụ của skill | Tạo app mới từ một thư mục không phải kho git có thể chép theo kho khóa nhúng và tệp nguồn cấp khóa (`_embedded_secrets.py`, `secrets_provision*.json`, `secrets.json`); bước kiểm tra chưa cấm `secrets.json` nằm trong git. Nay cả hai danh sách đã đủ (đã thử tạo app từ một bản chép có đặt sẵn tệp bí mật giả) | |
| Phụ thuộc | Nhận thông báo tức thời cần thư viện `websockets` nhưng chưa khai báo trong `requirements.txt` | |

### 2.7. Công cụ của skill Claude

Các script trong `.claude/skills/python-windows-app-template/scripts` đã có từ trước; chúng được đọc từng dòng trong đợt
này. Cột cuối ghi cách bản sửa đã được thử (các script này không có kiểm thử tự động).

| # | Mức | Vấn đề | Đã sửa thế nào | Đã thử |
|---|---|---|---|---|
| 41 | Vừa | `check_sql_conflicts.py` không nhận ra migration sửa/xóa đối tượng của mẫu: `ALTER TABLE dbo.Users ...` hay `DROP PROCEDURE dbo.usp_User_Get` vẫn được báo "OK" | Báo LỖI với `ALTER`/`DROP`/`TRUNCATE` và tạo/xóa chỉ mục trên đối tượng của mẫu, kể cả tên kèm CSDL và lệnh xóa nhiều tên. `sp_rename` và lệnh sửa dữ liệu vẫn phải tự soát | Chạy trên migration thử: 17 dạng lệnh cho kết quả đúng |
| 42 | Vừa | `run_checks.py --only <tên>` gõ sai tên: không chạy kiểm thử nào mà vẫn báo ĐẠT, mã thoát 0 | Tên không có là LỖI, mã thoát 1 | Chạy thử |
| 43 | Vừa | Dự án nằm dưới một thư mục cha tên `.claude` (ví dụ git worktree của Claude Code) hoặc `tests`: `new_app.py` không xóa tệp bí mật nào, `check_sql_conflicts.py` bỏ qua các tệp, đều không có lời báo | Chỉ xét phần đường dẫn bên trong dự án | Chạy thử cả hai trường hợp |
| 44 | Vừa | App tạo bằng `new_app.py --hide-nav ...` không qua được `test_app_smoke`: kịch bản viết cứng bốn trang | Kịch bản lấy danh sách trang từ `build_nav_items()`; trang mới thêm cũng tự được mở thử | Tạo app thử với `--hide-nav database,chat`: `run_checks.py --level full` ĐẠT (497 kiểm thử) |
| 45 | Vừa | App mới nối tới CSDL tên `--db`, nhưng script tạo CSDL trong `docs/database` của nó vẫn tạo `DucQuanApp` | Đổi tên CSDL trong `docs/database` khi tạo app | Cùng lần thử trên: 30 tệp được đổi, không còn chữ `DucQuanApp` |
| 46 | Thấp | `--live-check` báo "XUNG ĐỘT" giả khi một procedure được hai migration định nghĩa (migration sau sửa bằng `CREATE OR ALTER`) | Đối tượng hợp lệ khi bất kỳ migration nào định nghĩa nó đã được ghi nhận | Câu SQL sinh ra qua được kiểm tra cú pháp trên SQL Server; chưa chạy trên CSDL có migration thật |
| 47 | Thấp | Git thất bại (sai địa chỉ, mất mạng, sai commit): `new_app.py` và `template_changes.py` chỉ hiện traceback "exit status 128"; đường dẫn có dấu còn làm hỏng việc đọc lời báo | In lời báo của git, mã thoát 1 | Chạy thử, kể cả đường dẫn có dấu |
| 48 | Thấp | `template_changes.py`: tệp có dấu cách hoặc chữ có dấu trong tên hiện diff "0 dòng" | Lấy danh sách tệp ở dạng không bọc nháy | Chạy trên một kho git thử |

### 2.8. Sửa sau khi bàn giao: cửa sổ phụ "nháy" khi mở

Lỗi do người dùng báo sau đợt rà soát. Số đo trước và sau khi sửa nằm ở mục `src/gui/app_toplevel.py` của
[giai_thich_ma_nguon/04_gui_ha_tang.md](giai_thich_ma_nguon/04_gui_ha_tang.md).

| # | Mức | Vấn đề | Đã sửa thế nào | Kiểm thử |
|---|---|---|---|---|
| 49 | Thấp | Bấm "Thêm tài khoản" ở trang chủ: một cửa sổ kiểu Tk (thanh tiêu đề sáng, icon lông vũ) hiện ra ở chỗ Windows tự chọn, biến mất, rồi hiện lại giữa cửa sổ chính với icon CustomTkinter, sau đó mới đổi sang icon của ứng dụng. Hộp thoại cấu hình CSDL, cửa sổ đăng nhập và hộp "Đổi tên cuộc trò chuyện" (`CTkInputDialog`, nút ghi "Ok"/"Cancel") bị cùng kiểu. Nguyên nhân: `CTkToplevel` của CustomTkinter 5.2.2 tự cho cửa sổ hiện sau 5 ms, ẩn rồi hiện lại sau mỗi lệnh `resizable()`, và tự đặt icon của nó sau 200 ms | Bốn cửa sổ dùng lớp chung `AppToplevel` (`src/gui/app_toplevel.py`; hộp đổi tên dùng `AppInputDialog` cùng tệp): cửa sổ ẩn cho tới khi dựng xong, `present()` cho hiện một lần, đã vẽ đủ nội dung, đúng vị trí và màu thanh tiêu đề; icon của thư viện bị từ chối. `main.py` đặt icon của ứng dụng làm icon mặc định cho mọi cửa sổ phụ | `test_gui_app_toplevel`, `test_gui_chat` |

### 2.9. Bổ sung sau khi bàn giao: đăng xuất từ xa có tác dụng ngay, xem phiên đăng nhập

Xuất phát từ câu hỏi của người dùng: bấm "Đăng xuất mọi thiết bị" thì người đang dùng có bị đưa ra ngay không.
Hướng dẫn sử dụng: [HUONG_DAN_PHIEN_DANG_NHAP.md](HUONG_DAN_PHIEN_DANG_NHAP.md).

| # | Mức | Vấn đề | Đã sửa thế nào | Kiểm thử |
|---|---|---|---|---|
| 50 | Vừa | "Đăng xuất mọi thiết bị", khóa tài khoản, đổi quyền, đổi mật khẩu chỉ ghi vào CSDL. Phần mềm **đang mở** ở máy khác không kiểm tra lại phiên, nên người dùng vẫn làm việc tiếp cho tới khi tự đóng phần mềm; chỉ lần mở sau mới bị từ chối | Luồng nền `SessionWatcher` hỏi CSDL 5 giây một lần (`check_session()`). Phiên hết hiệu lực thì phần mềm về màn hình đăng nhập kèm lý do. Mất kết nối CSDL không làm ai bị đăng xuất; hộp thoại đang mở không bị cắt ngang | `tests/test_login_sessions.py`, kịch bản `remote-logout` của `tests/test_app_smoke.py`. Đo trên phần mềm thật với CSDL giả lập: về màn hình đăng nhập sau khoảng 3 giây |
| 51 | Thấp | Cột `DeviceInfo` của phiên chỉ ghi "Remember" hoặc "Session", không cho biết phiên thuộc máy nào | Ghi tên máy, người dùng Windows, hệ điều hành, cách đăng nhập; SQL Server nối thêm địa chỉ IP của kết nối | `DeviceInfoTests`, `CreateSessionDeviceTests`; biểu thức SQL đã chạy thử (chỉ đọc) trên SQL Server cục bộ |
| 52 | Thấp | Lỗi 229 của SQL Server (thiếu quyền) hiện thành "Không thể xử lý cơ sở dữ liệu." | Thêm mã `PERMISSION_DENIED` với câu báo riêng | `TouchSessionTests` |
| 53 | Thấp | Admin tự đổi mật khẩu hoặc tự đặt lại quyền của chính mình thì phiên của mình hết hiệu lực mà không được báo trước (trước đây nằm ở mục 3.1) | Hộp xác nhận thêm câu "làm xong, phần mềm sẽ quay về màn hình đăng nhập"; câu báo sau khi liên kết Google cho chính mình cũng được sửa cho đúng | `SelfProtectionTests` |

Chức năng mới đi kèm: khung "Phiên đăng nhập" ở trang chủ (tài khoản nào đang đăng nhập ở máy nào, lịch sử đăng nhập,
nút "Đăng xuất thiết bị đã chọn") và bảng tùy chọn `dbo.AuthSessionActivity` để biết phiên nào đang mở phần mềm.

Những gì **chưa** được thử: script [`07_table_auth_session_activity.sql`](database/07_table_auth_session_activity.sql)
chưa chạy trên CSDL nào, và câu `MERGE` ghi nhịp mới được biên dịch và chạy thử trên một bảng tạm trong bộ nhớ. Hai máy
thật đăng xuất lẫn nhau qua SQL Server thật cũng chưa được thử. Xem mục 1.7.

### 2.10. Bổ sung sau khi bàn giao: thông báo được lưu, phần mềm tự báo các việc đáng biết

Xuất phát từ yêu cầu của người dùng: cập nhật lên phiên bản mới thì phải có thông báo; các tác vụ khác cũng gửi được
thông báo; thông báo từ phần mềm và từ Notification Server được lưu vào một bảng, tối đa 30 ngày.
Hướng dẫn sử dụng: [HUONG_DAN_THONG_BAO.md](HUONG_DAN_THONG_BAO.md), mục 3.5, 4 và 5.

| # | Mức | Vấn đề | Đã sửa thế nào | Kiểm thử |
|---|---|---|---|---|
| 54 | Vừa | Thông báo của chuông chỉ nằm trong bộ nhớ: thoát phần mềm là mất, kể cả thông báo chưa đọc; đăng nhập ở máy khác không thấy | Bảng tùy chọn `dbo.UserNotifications` (script `08_`) và luồng nền `NotificationStore`: nạp lại lúc đăng nhập, ghi phần thay đổi, hỏi CSDL 30 giây một lần, ghi nốt khi đăng xuất hoặc thoát | `tests/test_notification_store.py`, kịch bản `notifications` của `test_app_smoke` |
| 55 | Vừa | Thông báo không có hạn: phần mềm mở nhiều tuần giữ mãi thông báo cũ | Kho chỉ giữ 30 ngày (`NOTIFICATION_KEEP_DAYS`), lọc cả lúc đọc; dòng quá hạn trong CSDL bị xóa lúc đăng nhập và mỗi ngày một lần | `NotificationCenterTests`, `NotificationStoreTests` |
| 56 | Vừa | Mã tự sinh của thông báo nội bộ đếm lại từ 1 mỗi lần mở phần mềm; khi thông báo được lưu thì thông báo mới sẽ đè lên thông báo cũ cùng mã | Mã tự sinh là chuỗi ngẫu nhiên; thông báo cần chống lặp thì truyền mã cố định | `test_generated_ids_do_not_repeat_between_runs` |
| 57 | Thấp | Phần mềm cập nhật ngầm xong không cho người dùng biết đã lên bản nào, có gì mới | Nhật ký phiên bản `update_journal.json` trên máy; sau khi đăng nhập, mỗi tài khoản được báo một lần trong 7 ngày, kèm ghi chú phát hành | `UpdateJournalTests`, `UpdateNoticeTests` |
| 58 | Thấp | Bản mới đã tải nhưng phần mềm nằm dưới khay nhiều ngày không thoát nên không bao giờ được cài, người dùng không biết | Sau 24 giờ có một thông báo (không lưu vào CSDL) nhắc thoát hẳn phần mềm | `UpdateNoticeTests`, kịch bản `restart-notice` |
| 59 | Thấp | Tài khoản tự đăng ký nằm chờ cho tới khi quản trị viên tình cờ mở Trang chủ | Mọi quản trị viên nhận thông báo "Tài khoản mới chờ kích hoạt"; một người kích hoạt xong thì thông báo của những người còn lại tự thành đã đọc | `AccountNoticeTests`, `test_auth_adapter`, `test_gui_login_flows`, `test_gui_home` |
| 60 | Thấp | Tài khoản đăng nhập ở một máy lạ, chủ tài khoản không hay biết | Thông báo "Đăng nhập trên thiết bị mới" khi tên máy chưa có trong lịch sử đăng nhập của tài khoản | `NewDeviceNoticeTests`, `test_own_login_devices` |
| 61 | Thấp | Tác vụ tự động chạy mỗi giờ mà lỗi suốt sinh một thông báo cho mỗi lần chạy | Mã thông báo gồm tên tác vụ và ngày: mỗi tác vụ tối đa một thông báo lỗi và một thông báo lỡ giờ mỗi ngày | `SchedulerNoticeTests` |

Thông báo lấy từ Notification Server cũng được lưu vào cùng bảng (cột `Source` = `server`) và được giữ làm lịch sử khi
máy chủ không còn trả về, tới khi quá 30 ngày.

Đã thử trên SQL Server 2022 cục bộ mà không tạo hay sửa đối tượng nào: các câu lệnh mới của `MyDatabase` (`MERGE` lưu
thông báo, `INSERT ... SELECT` gửi thông báo, các câu đọc, đánh dấu, xóa, và câu đọc lịch sử đăng nhập) được chạy đúng
nguyên văn, với tham số do chính các hàm đó sinh ra, trên những biến bảng có cùng cột khai báo ngay trong lô lệnh. 16
tình huống đều cho kết quả đúng. Script `08_` qua bước kiểm tra cú pháp (`SET PARSEONLY ON`, không chạy).

Những gì **chưa** được thử:

- Script [`08_table_user_notifications.sql`](database/08_table_user_notifications.sql) chưa chạy trên CSDL nào: bảng
  thật, khóa ngoại và chỉ mục chưa được tạo lần nào.
- Gợi ý khóa `HOLDLOCK` / `UPDLOCK` không dùng được trên biến bảng nên phải bỏ đi khi thử. Việc hai máy cùng ghi một
  thông báo ở cùng một lúc mà không sinh dòng trùng vì vậy chưa được kiểm bằng phép thử.
- Hai máy thật gửi thông báo cho nhau qua SQL Server thật. Xem mục 1.8.

---

## 3. Đã xác nhận, chưa sửa

Các điểm này tôi đã đọc kỹ mã và tin là đúng, nhưng không sửa vì một trong ba lý do: cần bạn quyết định cách xử lý,
thay đổi đụng tới bảng/thủ tục có sẵn của CSDL, hoặc nằm trong tệp mà cấu hình bảo mật của máy bạn không cho tôi thao
tác bằng dòng lệnh (`email_service.py`).

### 3.1. Đăng nhập và phiên

| Mức | Chỗ | Vấn đề | Hướng xử lý |
|---|---|---|---|
| Vừa | `auth_adapter.py` | Kết quả của bước ghi nhận đăng nhập (`record_local_login`) không được kiểm tra. Tài khoản bị khóa đúng lúc đang đăng nhập vẫn vào được phiên đó, không có token | Kiểm tra `success` và từ chối đăng nhập |
| Vừa | `login_gui.py` | Lỗi lạ khi đăng nhập được ghép nguyên văn vào câu báo cho người dùng và vào log | Chỉ ghi tên loại lỗi |
| Vừa | Thiết kế | Không khóa tạm khi nhập sai mật khẩu nhiều lần. Mã OTP giới hạn 5 lần thử mỗi mã nhưng không giới hạn số lần xin mã mới | Thêm bộ đếm ở CSDL (thay đổi bảng, cần bạn quyết định) |
| Thấp | `login_gui.py` | Hủy lúc đang chờ Google: luồng chờ và cổng tạm vẫn sống tới 120 giây; bấm lại nhiều lần thì dồn nhiều luồng | Thêm hàm hủy cho dịch vụ Google |
| Thấp | `login_gui.py` | Xác nhận Google sát giây thứ 120 trên mạng chậm có thể bị báo hết giờ | Nới thời gian chờ phía giao diện thêm vài giây |
| Thấp | `database_service.py` | Bảy chỗ ghi nguyên văn lỗi của ODBC vào log ngay trước khi gọi `_failure()`, trái với quy ước của chính tệp này (không ghi nội dung lỗi ODBC, vì có thể chứa email hoặc giá trị trùng khóa) | Chỉ ghi tên loại lỗi và mã lỗi |
| Thấp | CSDL | Cột `AuthSessions.UserEmail` (256 ký tự) ngắn hơn `Users.Email` (320) | Cần `ALTER` bảng có sẵn: bạn quyết định |
| Thấp | CSDL | Chỉ mục `IX_AuthSession_UserActive` theo `UserEmail` trong khi Python lọc theo `UserId` | Thêm chỉ mục mới qua script migration nếu bảng lớn |

### 3.2. Cửa sổ chính và trang chủ

| Mức | Chỗ | Vấn đề | Hướng xử lý |
|---|---|---|---|
| Vừa | `main.py` | Thoát từ khay hoặc khởi động lại khẩn chỉ chờ tác vụ tự động đang chạy 2 giây rồi cắt | Tác vụ quan trọng nên tự ghi lại tiến độ để chạy tiếp được; hoặc tăng thời gian chờ |
| Thấp | `main.py` | Mở exe lần hai trong lúc lần đầu còn đang khởi tạo: lần hai thoát im lặng, cửa sổ lần đầu không được đưa lên | Chấp nhận được; người dùng thấy cửa sổ sau vài giây |
| Thấp | `home_window.py` | Sau khi tự liên kết Google cho chính mình, phiên đang dùng không được cấp lại: phải đăng xuất rồi đăng nhập (đã có câu báo, mục 2.3) | Cấp phiên mới ngay sau khi liên kết thành công |
| Thấp | `home_window.py` | Xuất CSV ghi tệp trên luồng giao diện; ổ mạng chậm thì cửa sổ khựng | Chuyển sang `run_async` |
| Thấp | `navigation.py` | Trang ném lỗi khi khởi tạo để lại một khung dở dang không ai hủy (tới khi đăng xuất) | Hủy khung trong nhánh xử lý lỗi của `create_page()` |

### 3.3. Kho khóa bí mật và tiện ích

| Mức | Chỗ | Vấn đề | Hướng xử lý |
|---|---|---|---|
| Vừa | `db_machine_config.py` | Trên máy **chưa từng được cấp**, người dùng thường tạo sẵn được `C:\ProgramData\<app>\database.json`, và phần mềm của mọi người dùng chung máy sẽ nối tới máy chủ SQL ghi trong đó. Bản này đã nhận ra tệp như vậy (qua chủ sở hữu) nhưng mặc định chỉ **ghi cảnh báo** và vẫn dùng, để không làm gián đoạn máy đã cấp bằng bản cũ | Làm ba bước ở mục 1.5 rồi bật `IGNORE_UNTRUSTED_MACHINE_CONFIG`. Máy đã được cấp và khóa quyền thì không bị ảnh hưởng |
| Thấp | `db_machine_config.py` | Máy đã cấp bằng **bản cũ** mà thư mục do người dùng thường tạo sẵn: quyền họ tự thêm vẫn còn **cho tới khi chạy lại lệnh cấp bằng bản này**. Việc kiểm tra chủ sở hữu lúc phần mềm đọc tệp không thấy được quyền thêm tay này | Chạy lại lệnh cấp trên mọi máy (mục 1.5, bước 2); `icacls "C:\ProgramData\<app>"` phải chỉ có SYSTEM, Administrators, Users (hướng dẫn mục 8.4) |
| Thấp | `secure_session_store.py` | Ghi tệp nguyên tử không thử lại khi tệp đích đang bị chương trình khác mở (`PermissionError`) | Thử lại vài lần với khoảng nghỉ ngắn |
| Thấp | `secret_box.py` | DPAPI lỗi: tệp bị ghi lại ở mỗi lần đọc, log vẫn ghi "Đã mã hóa" | Sửa câu log và bỏ việc ghi lại |
| Thấp | `secure_session_store.py` | Một lớp ctypes khai báo bên trong hàm làm bộ nhớ tăng vài KB mỗi lần gọi | Đưa lớp ra ngoài hàm |

### 3.4. Phát hành và cập nhật

| Mức | Chỗ | Vấn đề | Hướng xử lý |
|---|---|---|---|
| Vừa | `publish.py` | Nếu ghi `latest.json` lỗi sau khi tệp chữ ký đã được thay, mọi máy báo sai chữ ký cho tới lần phát hành sau, và phát hành lại cùng số phiên bản bị chặn | Phát hành lại với số phiên bản cao hơn. Sửa gốc: ghi cả hai tệp ra tên tạm rồi đổi tên |
| Vừa | `build_exe.py` | Đổi `KEY_FILE` sang khóa khác thì `Setup.exe` vẫn đóng khóa công khai cũ (luôn đọc `keys/public_key.txt`) | Giữ tên tệp khóa mặc định, hoặc sửa để đọc theo `KEY_FILE` |
| Thấp | `publish.py` | Ký nhầm khóa chỉ bị cảnh báo (không chặn) khi tắt `COPY_SETUP` | Luôn bật `COPY_SETUP`, hoặc đổi cảnh báo thành lỗi |
| Thấp | `publish.py` | Hai người phát hành cùng lúc có thể làm `latest.json` và chữ ký lệch nhau | Chỉ một người/một máy phát hành |
| Thấp | `publish.py` | Bước tự kiểm tra bản build bị treo có thể giữ việc phát hành lâu hơn 120 giây | Đóng cửa sổ và chạy lại |
| Thấp | `data/update_information.json` | Số phiên bản viết sai định dạng làm phần mềm in traceback thay vì câu báo | Kiểm tra định dạng khi đọc |

### 3.5. Gửi email (`email_service.py`)

| Mức | Vấn đề | Hướng xử lý |
|---|---|---|
| Vừa | Tệp đính kèm 18–25 MB qua được bước kiểm tra nhưng phình khoảng 37% khi mã hóa, máy chủ từ chối (lỗi 552) | Hạ giới hạn kiểm tra xuống khoảng 18 MB |
| Vừa | Cấu hình trong `.env` hợp lệ nhưng `email.json` hỏng: vẫn báo "Cấu hình email không hợp lệ" | Bỏ qua lỗi của nguồn yếu khi nguồn mạnh đã đủ |
| Vừa | Tệp đính kèm bị bỏ (quá lớn, không đọc được) mà kết quả gửi vẫn báo thành công | Trả thêm danh sách tệp bị bỏ, hoặc coi là thất bại |
| Vừa | Thư lớn trên đường truyền chậm bị ngắt sau 20 giây rồi gửi lại tới 3 lần | Tính thời gian chờ theo kích thước thư |
| Thấp | Có thể gửi trùng khi câu xác nhận của máy chủ tới muộn | Không tự gửi lại sau khi dữ liệu đã đi hết |
| Thấp | `send_email_async()` nhận người nhận là generator: trả `True` nhưng thư luôn hỏng | Đổi thành danh sách ngay khi nhận |
| Thấp | Mật khẩu có dấu tiếng Việt: lỗi khó hiểu, log có thể lộ một ký tự của mật khẩu | Kiểm tra trước và báo rõ |
| Thấp | Gửi OTP có thể vượt mốc 45 giây mà giao diện chờ | Hạ tổng thời gian thử lại |
| Thấp | `InternalEmailSender(email_service="internal")` báo thiếu `SMTP_HOST` | Sửa nhánh xử lý tên dịch vụ |

### 3.6. Thiết kế cần biết (không phải lỗi)

- Phần mềm đăng nhập Notification Server bằng **một tài khoản dịch vụ dùng chung**: mọi người dùng thấy cùng thông báo
  và dùng chung trạng thái "đã đọc". Cách làm mỗi người một hộp thư: `HUONG_DAN_THONG_BAO.md`, mục 7.3.
- Thông báo chỉ nằm trong bộ nhớ (tối đa 200), xóa khi đăng xuất.
- Thủ tục `usp_User_*` không tự kiểm tra người gọi có phải Admin; việc đó do giao diện làm. Ai có mật khẩu kết nối
  CSDL đều gọi được các thủ tục này (`HUONG_DAN_CO_SO_DU_LIEU.md`, mục 7.2).
- Bảng thông báo đang cuộn giữa chừng mà có thông báo mới chèn lên đầu thì nội dung trong khung dịch xuống đúng bằng
  mục vừa thêm.

---

## 4. Nghi vấn chưa kiểm chứng

Các điểm dưới đây do đọc mã mà ra, **chưa chạy thử**, nên có thể có điểm không đúng. Chúng nằm chủ yếu ở các trang
minh họa quản trị SQL Server (sao lưu, khôi phục, giám sát). Nếu bạn dùng các trang đó trên máy chủ thật, hãy ưu tiên
kiểm tra những dòng mức Vừa. Số dòng là của mã tại thời điểm rà soát.

### 4.1. Khôi phục và giám sát sao lưu

| Mức | Chỗ | Nghi vấn |
|---|---|---|
| Vừa | `restore_frame.py:586` | Script khôi phục là một lô lệnh không có `TRY/CATCH`: lệnh giữa chừng lỗi thì CSDL có thể kẹt ở `SINGLE_USER` hoặc `RESTORING` |
| Vừa | `restore_frame.py:535` | Khôi phục sang CSDL đích khác tên (`WITH REPLACE`) lỗi nếu đích đang có kết nối: lệnh `SINGLE_USER` chỉ được sinh khi đích trùng nguồn |
| Vừa | `restore_frame.py:338` | Chọn bản DIFF bằng cách so `differential_base_lsn` với `first_lsn` của bản FULL (đúng ra là `checkpoint_lsn`): bản DIFF có thể không bao giờ được chọn |
| Vừa | `restore_frame.py:350` | Bản LOG bao trùm thời điểm cần khôi phục nhưng chạy qua nửa đêm bị bỏ |
| Thấp | `restore_frame.py:286` | Thời điểm khôi phục có múi giờ (`Z`, `+07:00`) gây `TypeError` khi so sánh |
| Thấp | `restore_frame.py:511` | Tệp full-text/filestream bị đặt đuôi `.mdf`/`.ndf` khi đổi vị trí |
| Thấp | `restore_frame.py:392` | Đường dẫn `https://` vẫn sinh `DISK = N'https://...'` |
| Thấp | `restore_frame.py:269` | Kết quả của lượt tải cũ mở lại nút khi lượt mới chưa xong |
| Thấp | `monitor_frame.py:259` | Lượt tải đầu lỗi thì thẻ không tự thử lại khi quay lại |
| Thấp | `monitor_frame.py:821` | Bộ lọc thời gian nhật ký lấy mốc theo đồng hồ máy khách |

### 4.2. Giám sát SQL Server (`sql_server_monitor.py`)

| Mức | Chỗ | Nghi vấn |
|---|---|---|
| Vừa | `:1410`, `:918`, `:1007`, `:707` | "Tuổi" của bản sao lưu và ngưỡng quá hạn so đồng hồ máy khách với giờ máy chủ SQL |
| Vừa | `:1404-1426`, `:1775` | Mỗi lần làm mới Dashboard đọc đồng bộ tới ba tệp error log, mỗi tệp có thể chờ tới 120 giây |
| Thấp | `:968`, `:780` | Hai bản sao lưu quanh nửa đêm (23:55 và 00:05) bị coi là không đều |
| Thấp | `:1148` | Tác vụ Windows đã tắt hoặc bị người dùng dừng bị tính là lỗi |
| Thấp | `:1246-1261` | Task Scheduler chỉ được đọc trên máy chạy phần mềm, không phải máy chủ SQL |
| Thấp | `:630` | Lỗi đọc maintenance plan bị nuốt |
| Thấp | `:966`, `:1017` | Từ 20 bản LOG trở lên luôn được coi là sao lưu tự động |

### 4.3. Lập lịch sao lưu, quản trị CSDL, kết nối

| Mức | Chỗ | Nghi vấn |
|---|---|---|
| Vừa | `schedule_frame.py:1595`, `:1721` | Tệp `sqlcred_*.tmp` (mật khẩu SQL đã mã hóa theo máy) bị bỏ lại khi từ chối UAC, đóng cửa sổ, hoặc chỉ bấm "Hiển thị lệnh" |
| Vừa | `connection_frame.py:226` | Bấm "Kết nối" lại mà thất bại thì xóa luôn kết nối đang tốt |
| Vừa | `app_config.py:62` | Mật khẩu Task Scheduler bị ghi dạng thường vào `scheduler.json` khi DPAPI lỗi |
| Thấp | `schedule_frame.py:414`, `:1483` | Mật khẩu chứa dấu `"` làm hỏng lệnh `schtasks` |
| Thấp | `schedule_frame.py:1668` | "Đang tạo task" không phản ánh kết quả thật của lệnh chạy bằng quyền quản trị |
| Thấp | `schedule_frame.py:1440`, `:1565` | Một tệp `.ps1` dùng chung, bị ghi đè không hỏi |
| Thấp | `schedule_frame.py:1127` | Dấu `/` trong tên CSDL bị đổi thành `\` |
| Thấp | `dashboard_frame.py:207` | Chuỗi lỗi rỗng gây `IndexError` |
| Thấp | `database_admin_frame.py:577` | Số ngày giữ lại bằng 0 được chấp nhận (có hộp xác nhận trước khi xóa) |
| Thấp | `database_admin_frame.py:61` | Người dùng `WITHOUT LOGIN` bị báo nhầm là orphan user |
| Thấp | `database_admin_frame.py:458` | Lệnh xóa qua `xp_cmdshell` ghép đường dẫn, chỉ thoát dấu `"` |
| Thấp | `sql_server_session.py:117` | Hết thời gian truy vấn bị báo thành "không kết nối được máy chủ" |
| Thấp | `sql_server_session.py:146` | Một nhánh `except ProgrammingError: pass` có thể nuốt lỗi SQL thật |
| Thấp | `sql_server_session.py:81` | `TrustServerCertificate=yes` luôn bật |
| Thấp | `db_concurrency.py:94` | Luồng quên kết thúc phép đo làm lần đo kế tiếp ném `RuntimeError` |
| Thấp | `sql_agent_jobs.py:243` | Thủ tục sao lưu vẫn được cài vào `master` khi tạo job thất bại; tên job có thể vượt 128 ký tự |
| Thấp | `sql_agent_jobs.py:73` | Hai lượt sao lưu trùng giây ghi nối vào cùng một tệp |
| Thấp | `app_config.py:64` | Không giải mã được thì giá trị thành rỗng và lần lưu sau ghi đè giá trị cũ |
| Thấp | `connection_frame.py:170` | Mật khẩu SQL bị cắt khoảng trắng đầu/cuối |
| Thấp | `connection_frame.py:190` | Thông số sai vẫn được lưu trước khi biết kết nối có thành công |
| Thấp | `app_config.py:111`, `database_window.py:277` | Lỗi `TypeError` khi ghi JSON không được bắt |
| Thấp | `schedule_window.py:231` | Một lần làm mới ném lỗi thì bảng ngừng tự làm mới |
| Thấp | `logs_frame.py:177`, `:195` | Kết quả lượt cũ không được kiểm tra; bản sao lưu dưới 1 MB hiện "0 MB" |
| Thấp | `databases_frame.py:27` | Không chuyển tiếp sự kiện ẩn trang xuống khung con |

### 4.4. Trò chuyện

| Mức | Chỗ | Nghi vấn |
|---|---|---|
| Vừa | `chatbot_client.py:394` | Bấm "Dừng" khi máy chủ chưa trả phần đầu phản hồi thì không ngắt được; luồng nền chờ tới 300 giây |
| Thấp | `chat_window.py:704` | Phép thay dấu phẩy bằng dấu chấm áp lên cả câu thông báo |
| Thấp | `chatbot_client.py:412` | Lỗi trong hàm nhận sự kiện bị báo nhầm thành "Mất kết nối với Chatbot" |
| Thấp | `chatbot_client.py:449` | Đóng socket từ luồng khác có thể tranh chấp; phụ thuộc chi tiết nội bộ của thư viện |
| Thấp | `chat_widgets.py:37` | Giờ lệch múi nếu máy chủ trả thời gian không kèm múi giờ |
| Thấp | `markdown_view.py:558`, `:449` | Ngoại lệ khi vẽ một khối không được bắt; thẻ định dạng động tăng dần |

### 4.5. Đăng nhập Google / Facebook

| Mức | Chỗ | Nghi vấn |
|---|---|---|
| Vừa | `google_auth.py:117` | Một kết nối tới cổng tạm mà không gửi dữ liệu (trình duyệt mở sẵn kết nối) có thể giữ luồng lâu hơn thời gian chờ; trong lúc đó trang chủ báo "Lần xác thực Google trước chưa kết thúc" |
| Vừa | `facebook_auth.py:135` | (Mã chưa bật) vòng chờ có thể chặn mãi, không xét hạn chót |
| Thấp | `facebook_auth.py:26`, `:113`, `:144` | (Mã chưa bật) cổng dùng lại địa chỉ; nhánh lỗi xét trước khi đối chiếu `state`; bỏ qua kết quả mở trình duyệt |

### 4.6. Khay hệ thống, màn hình chờ, công cụ đo tải

| Mức | Chỗ | Nghi vấn |
|---|---|---|
| Thấp | `tray_icon.py:80` | Nạp biểu tượng khay hỏng: nút X của cửa sổ không còn tác dụng |
| Thấp | `tray_icon.py:83` | Windows chưa sẵn sàng lúc tự khởi động: cửa sổ ẩn mà không có biểu tượng khay |
| Thấp | `modal_loading.py:247`, `:93` | Hai màn hình chờ chồng nhau: cái sau đóng thì cái trước mất khả năng chặn; gọi từ luồng nền có thể kẹt |
| Thấp | `loading_gif.py:292` | Chạy thử theo chú thích trong tệp báo thiếu module `core` |
| Vừa | `test_database_load.py:435` | Bảng "ServerRequests" gồm cả truy vấn của chính công cụ giám sát |
| Vừa | `test_database_load.py:392` | `Ctrl+C` có thể không dừng ngay |
| Thấp | `test_database_load.py` | Sáu điểm nhỏ: ví dụ trong chú thích gọi hàm không tồn tại (`:1069`, `:42`), thiếu trình điều khiển ODBC in traceback (`:739`), bước kiểm tra trước thất bại vẫn thoát mã 0 (`:820`), cột `sqlstate` sai khi thiếu quyền (`:488`), một lỗi giám sát làm mất phần còn lại (`:484`), chú thích lệch giá trị (`:55`) |

### 4.7. Script SQL trong `docs/database/`

Các script này được đọc từng dòng nhưng không được chạy trên CSDL nào trong đợt này (chỉ `13_...` được kiểm tra cú
pháp). Sửa chúng là sửa bảng và thủ tục có sẵn, nên phần này để bạn quyết định.

| Mức | Chỗ | Nghi vấn |
|---|---|---|
| Vừa | `24_proc_user_deactivate.sql`, `15_proc_user_delete.sql` | Thủ tục không chặn việc khóa hoặc xóa Admin cuối cùng; chỉ giao diện chặn thao tác với chính mình. Hai Admin khóa lẫn nhau cùng lúc, hoặc gọi thủ tục trực tiếp, có thể làm hệ thống không còn Admin |
| Vừa | `30_create_login_and_user.sql` | Sau khi khôi phục CSDL sang máy chủ khác, USER còn nhưng không gắn với LOGIN mới. Script không nối lại (`ALTER USER ... WITH LOGIN`), nên phần mềm không kết nối được dù script báo xong |
| Vừa | `41_proc_chatbot_resolve_session.sql` | Lần chạy đầu bị ngắt giữa chừng có thể để lại trạng thái mà mọi lần chạy sau đều báo "xung đột"; hai lần đọc trong thủ tục không nằm trong cùng một transaction |
| Thấp | `30_create_login_and_user.sql` | Không dùng tên CSDL mà `99_run_all.sql` đặt trong `SESSION_CONTEXT`; mật khẩu ghép vào lệnh không có tiền tố `N`; in "thành công" cả khi một lệnh phía trước lỗi; đổi công tắc quyền từ 1 về 0 không gỡ role đã cấp |
| Thấp | `31_permissions_grant_deny_revoke.sql` | Quyền `EXECUTE` cấp trên cả schema, rộng hơn mức phần mềm cần |
| Thấp | `32_query_permissions.sql` | Không liệt kê quyền nhận qua nhóm Windows |
| Thấp | `11_proc_user_list.sql` | Phân trang có thể lặp hoặc bỏ sót dòng khi có từ 200 tài khoản trở lên |
| Thấp | `12_proc_user_register_local.sql` và các thủ tục có kiểm tra email | Phép kiểm tra trùng email dùng cách so khác với ràng buộc `UQ_Users_Email`: trên máy chủ không phân biệt dấu, hai email chỉ khác dấu bị báo lỗi thô 2627 thay vì 51106. Biểu thức `LOWER(LTRIM(RTRIM(Email)))` làm quét cả bảng trong lúc giữ khóa chung |
| Thấp | `13_proc_user_login_external.sql`, `16_proc_user_link_external.sql` | Mẫu kiểm tra email lỏng; `ProviderEmail` bị ghi đè bằng NULL khi nhà cung cấp không trả email |
| Thấp | `05_table_user_external_login.sql` | Thiếu ràng buộc UNIQUE trên (`UserId`, `Provider`): một tài khoản có thể có hai liên kết cùng nhà cung cấp |
| Thấp | `01_table_users.sql` | Ràng buộc đã có được nhận ra theo tên, không theo nội dung |
| Thấp | `99_run_all.sql` | Dừng vì lỗi thì tên CSDL còn nằm lại trong `SESSION_CONTEXT` của phiên SSMS đó |
| Thấp | `17_proc_user_unlink_external.sql` | Cờ "chưa có mật khẩu" được xét không giống các thủ tục khác |

### 4.8. Bộ kiểm thử và công cụ

| Mức | Chỗ | Nghi vấn |
|---|---|---|
| Thấp | `tests/test_update_server.py:113`, `tests/test_secret_tools.py:187`, `update_app/tests/test_run_scripts.py:46`, `:120`, `:253` | Các ca này so với thông số mặc định viết trong tệp công cụ. Khi bạn điền thông số thật vào các tệp đó, một số ca có thể đỏ dù mã không sai |
| Thấp | `tests/test_gui_smoke.py:126` (`assert_no_tk_errors`) | Không thấy những lỗi chỉ được ghi log bởi `core.ui_dispatcher`; chỉ kiểm thử trang Trò chuyện nghe cả log |
| Thấp | `tests/test_gui_smoke.py:508` | Ca "đổi tỉ lệ màn hình khi trang đang ẩn" có thể không đi qua đúng nhánh đó |
| Thấp | `assets/pyinstaller/exe_config.json:82` | Ép đóng gói `pandas` dù mã trong `src/` của mẫu không dùng: exe lớn hơn cần thiết |
| Thấp | `docs/vi_du/them_trang/report_window.py:79` | Trang ví dụ gọi lại CSDL nếu được mở lại trước khi lượt tải đầu xong (vô hại) |
| Thấp | `new_app.py` | Phép thay tên CSDL cũng đổi giá trị mặc định của `application_name` (chỉ là tên hiển thị trong SQL Server) |

---

## 5. Kiểm thử đã thêm trong đợt này

| Tệp | Số kiểm thử | Nội dung |
|---|---|---|
| `tests/test_notification_service.py` | 68 | Kho thông báo, lời gọi API, luồng nền, WebSocket, đồng bộ "đã đọc"; hạn giữ 30 ngày, nạp lại thông báo đã lưu (mục 2.10) |
| `tests/test_secret_store.py` | 46 | Kho khóa bí mật: bốn nguồn, DPAPI, tệp hỏng, chủ sở hữu kho của máy, lệnh cấp khóa |
| `tests/test_gui_home.py` | 27 | Trang chủ: tự tải, tìm, lọc, xuất, chốt tự bảo vệ, tạo tài khoản, liên kết Google, báo trước khi thao tác làm mất phiên của chính mình; kích hoạt xong thì dọn thông báo "chờ kích hoạt" (mục 2.10) |
| `tests/test_secret_tools.py` | 20 | Công cụ nhúng khóa và cấu hình CSDL |
| `tests/test_safety_guards.py` | 22 | Các chốt an toàn ở mục 2.1 và 2.2, hạn dùng của mã OTP |
| `tests/test_home_helpers.py` | 15 | Hàm tính toán của trang chủ |
| `tests/test_appearance.py` | 12 | Nhớ giao diện sáng/tối |
| `tests/test_gui_notifications.py` | 11 | Chuông, bảng thông báo, thanh trên cùng |
| `tests/test_auth_adapter.py` | 10 | Đăng nhập ngoài với tài khoản liên kết nhiều nhà cung cấp; tài khoản mới chờ duyệt thì báo quản trị viên (mục 2.10) |
| `tests/test_gui_login_flows.py` | 6 | Đăng ký, quên mật khẩu, lỗi Google |
| `tests/test_gui_doc_examples.py` | 4 | Ví dụ đi kèm tài liệu |
| `tests/test_gui_app_toplevel.py` | 12 | Cửa sổ phụ hiện một lần, đúng chỗ, đúng icon, giữ con trỏ nhập liệu; hộp hỏi một dòng chữ (mục 2.8) |
| `tests/test_gui_chat.py` | +1 | Hộp đổi tên được điền sẵn tiêu đề cũ (mục 2.8) |
| `tests/test_login_sessions.py` | 50 | Mô tả thiết bị, ba hàm CSDL của phiên, luồng tự kiểm tra phiên, chữ hiển thị (mục 2.9) |
| `tests/test_gui_home_sessions.py` | 29 | Khung "Phiên đăng nhập": liệt kê, lọc, tự nạp lại, đăng xuất từng thiết bị (mục 2.9) |
| `tests/test_app_smoke.py` | +5 | Khởi động lỗi, cấu hình bị khóa, báo trước khi khởi động lại, phiên bị thu hồi từ máy khác (mục 2.9), thông báo được lưu và nạp lại (mục 2.10) |
| `tests/test_notification_store.py` | 41 | Các hàm CSDL của thông báo, luồng nền lưu và đồng bộ thông báo giữa các máy (mục 2.10) |
| `tests/test_app_notices.py` | 36 | Năm thông báo phần mềm tự tạo và nhật ký phiên bản: nội dung, người nhận, không báo lặp (mục 2.10) |
| `tests/test_update_server.py` | +4 | Máy chủ cập nhật chạy bằng thông số trong tệp |
| `tests/test_db_machine_config.py` | +20 | Cấu hình của máy: lỗi đĩa, chủ sở hữu tệp và thư mục, thư mục lạ bị gạt sang bên, lệnh `icacls` thật trên thư mục tạm |
| `update_app/tests/` | +30 | Công cụ chạy bằng thông số trong tệp (tệp mới `test_run_scripts.py`), hỏi lại trước khi phát hành, kiểm tra bản build |

---

## 6. Cách kiểm tra lại

```powershell
# Toàn bộ: biên dịch, quét mật khẩu, mọi kiểm thử của phần mềm và của update_app
python .claude\skills\python-windows-app-template\scripts\run_checks.py

# Tài liệu giải thích mã nguồn còn khớp với mã không
python docs\giai_thich_ma_nguon\kiem_tra_tai_lieu.py
```

Kết quả lần chạy cuối (26/12/2026, Windows 11, Python 3.12; sau phần bổ sung ở mục 2.10, trên một bản tải mới từ GitHub):

| Bước | Kết quả |
|---|---|
| Biên dịch `src`, `tests`, `tools` | Đạt |
| Quét mật khẩu viết cứng và tệp cấu hình theo máy nằm trong git | Đạt |
| `unittest` mức full (30 module) | 684 kiểm thử, đạt hết |
| `pytest` của `update_app` | 97 đạt |
| Đối chiếu tài liệu giải thích mã nguồn với mã | 41 tài liệu, khớp hết |

Ngoài ra, trước các bản sửa ở mục 2.8, 2.9 và 2.10, đã thử tạo một app mới bằng `new_app.py` từ bản mã lúc đó (ẩn hai trang demo) rồi chạy
`run_checks.py --level full` trong app đó: đạt, 497 kiểm thử. Phần kiểm thử của `update_app` không chạy trong lần thử
này vì app thử chưa có môi trường ảo riêng của `update_app`.

Những gì kiểm thử tự động **không** bao phủ, cần thử tay khi có điều kiện:

- Đăng nhập Google thật trên trình duyệt; gửi email thật.
- Chạy phần mềm với SQL Server thật bằng tài khoản quyền tối thiểu (mục 1.4), và script SQL ở mục 1.3.
- Kết nối tới một Notification Server thật (đã thử với máy chủ WebSocket giả lập tại chỗ, chưa thử với máy chủ của bạn).
- Bản exe đã đóng gói: cài bằng `Setup.exe`, tự cập nhật qua thư mục chia sẻ và qua máy chủ HTTP.
- Lệnh `--provision-db` / `--provision-secrets` chạy bằng quyền Administrator trên một máy thật (mục 1.5).
- Các lệnh cài dịch vụ, mở tường lửa, Task Scheduler trong hướng dẫn máy chủ cập nhật.
- Câu lệnh tạo mã OTP mới (mục 2.2) và các script SQL trong `docs/database/` (mục 4.7) với một CSDL thật.
- Đăng xuất từ xa giữa hai máy thật qua SQL Server thật, và script `07_` (mục 1.7).
- Lưu và gửi thông báo giữa hai máy thật qua SQL Server thật, và script `08_` (mục 1.8).
- Các phần chưa có kiểm thử nào nhắc tới theo tên: đăng nhập Google/Facebook (`google_auth.py`, `facebook_auth.py`),
  biểu tượng khay (`tray_icon.py`), màn hình chờ (`modal_loading.py`), `db_concurrency.py`, và các khung
  `connection_frame`, `logs_frame`, `restore_frame`, `databases_frame`, `dashboard_frame` của trang Cơ sở dữ liệu.
  Phần lớn nghi vấn ở mục 4 nằm đúng trong các tệp này.

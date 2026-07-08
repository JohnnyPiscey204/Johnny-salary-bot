# 🤖 Sổ Cái Trợ Lý Johnny (Johnny Salary Bot) - Lịch Sử Phát Triển Toàn Tập

Chào mừng sếp đã đến với trang nhật ký phát triển của **Trợ lý Johnny**. Đây là tệp tài liệu ghi lại toàn bộ lịch sử tiến hóa, các đợt nâng cấp tính năng và những pha "diệt bug" từ phiên bản chấm công sơ khai nhất cho đến hệ thống quản lý tài chính toàn diện.

Hệ thống được thiết kế dựa trên sự kết hợp giữa **Telegram Bot API (PyTelegramBotAPI)**, **Google Sheets API (Gspread)** và nền tảng đám mây **Render**.

---

## 🚀 Chi Tiết Các Phiên Bản Cập Nhật (Changelog)

### 👑 v3.0.0 - "Giám Đốc Tài Chính" Johnny: Quản Lý Mục Tiêu & Báo Cáo Đa Chiều
*Nâng tầm từ ghi chép thu chi đơn thuần sang phân tích tài chính chiến lược dựa trên Hashtag và Mục tiêu (Goals).*

* **[FEATURE] Hệ Thống Hashtag Đa Năng: Hỗ trợ gắn thẻ #hashtag cho mọi khoản chi (Dự chi... #hashtag). Tự động quét và phân loại từ cả hai nguồn Budget và Goals.
* **[FEATURE] Quản Lý Mục Tiêu (Goals Management):
Cú pháp mục tiêu [#hashtag] [Số tiền] [Tên dự án] để khởi tạo mục tiêu.
Bot tự động theo dõi tiến độ chi tiêu thực tế dựa trên các khoản đã gắn #hashtag.
Tự động đánh dấu ✅ Đã xong trong Sheet Goals khi tiến độ đạt 100%.
* **[FEATURE] Báo Cáo Thống Kê Đa Chiều:
Thống kê năm: Báo cáo tổng thu nhập và chi phí thực tế theo năm.
Thống kê tháng: Menu chọn tháng trực quan để xem nhanh tình hình tài chính theo kỳ.
Thống kê Hashtag: Trực quan hoá tiến độ mục tiêu bằng thanh Progress Bar phong cách Cyberpunk, phân biệt rõ giữa "Mục tiêu tài chính" và "Chi tiêu phát sinh/tự do" (như #khac, #Spay).
* **[FEATURE] Thông Minh Hóa Gạch Nợ (Smart Pay):
xong [Mã ID] [Số tiền thực tế]: Bot tự động cập nhật số tiền chi tiêu thực tế, lưu vết lịch sử nếu chênh lệch với dự kiến, và thông báo ngay lập tức khoản tiết kiệm được hoặc vượt ngân sách.
* **[FIX BUG] Đột Phá Regex: Nâng cấp bộ quét tiền "Vạn năng", không còn phụ thuộc vị trí đầu/cuối câu. Tách biệt hoàn toàn giữa Mã ID và Số tiền, xoá bỏ tình trạng nhầm lẫn lệnh.
* **[FIX BUG] Tối Ưu UX: Khắc phục lỗi hiển thị Markdown (xung đột dấu gạch dưới _ với Telegram entities), bịt lỗi báo cáo HTML khi Google Sheets quá tải, và sửa lỗi "rơi" biến percent khi thống kê mục tiêu.

---

### 🌟 v2.0.0 - Kỷ Nguyên Tương Tác: Ultimate Wizard & Phân Trang (Bản Cập Nhật Hiện Tại)
*Thay đổi toàn bộ kiến trúc UI/UX, chuyển từ gõ lệnh thủ công sang hệ thống Menu thông minh tương tác đa luồng.*

* **[FEATURE] Bộ Lọc Phân Trang Động:** Tự động gom nhóm các tháng có trong `Budget`, hiển thị tối đa 6 tháng/trang. Tích hợp thanh điều hướng `⬅️ Trước`, `Sau ➡️` và cơ chế mở thẳng vào trang chứa tháng hiện tại.
* **[FEATURE] Wizard Xóa Khoản Chi Trực Quan:** Đổi nút `🗑️ Xoá Ngày Nhầm` thành `🗑️ Xoá Khoản Chi`. Hỗ trợ quy trình 3 bước: Chọn tháng -> Xem danh sách đầy đủ `[Mã] Tên - Tiền` -> Bấm để xóa và tự động sắp xếp lại bảng.
* **[FEATURE] Đồng Bộ Nút Tình Hình Thu Chi:** Áp dụng hệ thống phân trang thông minh cho nút xem báo cáo thu chi, cho phép lật ngược thời gian dễ dàng.
* **[FEATURE] Trạng Thái Chờ (Loading State):** Bổ sung hiệu ứng `⏳ Đợi em xíu...` cho mọi thao tác bấm nút (Xem, Xóa, Ghi đè, Tạo mới) để chống lag và chống spam bấm đúp.
* **[FIX BUG] Sự Cố "Điếc Đột Xuất":** Sửa lỗi bot không phản hồi lệnh xóa do xung đột Emoji `🗑️` và sự khác biệt dấu câu (`xóa` vs `xoá`).
* **[FIX BUG] Lỗi Sập Polling:** Khắc phục lỗi `missing 1 required positional argument: 'page'` do đặt sai vị trí hàm logic, đồng thời cấu hình lại `infinity_polling(timeout=10)` để chống sập khi rớt mạng Render.
* **[UPDATE] Đại Tu Sổ Tay Hướng Dẫn:** Quy hoạch lại lệnh `hướng dẫn` thành 4 mục khoa học, trực quan, cập nhật đầy đủ các lệnh mới nhất.

---

### 💎 v1.5.0 - Trí Tuệ Nhân Tạo: Bộ Đọc Tiền Hệ "Tỷ Phú" & Nhận Diện Thời Gian
*Nâng cấp bộ não phân tích cú pháp (Regex Parser) để giải phóng giới hạn nhập liệu.*

* **[FEATURE] Từ Điển Tiền Lóng:** Nâng cấp hàm `parse_money` để tự dịch thuật ngữ dân dã: `củ/tr`, `lít/loét`, `k`, hệ siêu giàu `tỷ`, và hỗ trợ đọc số thập phân đuôi `rưỡi` (VD: 1 củ rưỡi = 1.500.000).
* **[FEATURE] Vượt Thời Gian (Future Parsing):** Cho phép `dự chi` kèm năm độc lập (VD: `t7/2028`). Mã ID tự động nhảy đầu số theo năm (`2807-01` thay vì ép cứng vào năm hiện tại).
* **[FIX BUG] Khoảng Trắng Tiền Tệ (Lỗi 100 tỷ):** Sửa lỗi bot đọc xịt khi gõ dấu cách giữa số và đơn vị (VD: `100 tỷ`). Thêm Regex "keo 502" tự động ép dính `100 tỷ` thành `100tỷ` trước khi xử lý.
* **[FIX BUG] Cắt Nhầm Tên Khoản Chi (Lỗi L1):** Khắc phục tình trạng bot thấy chữ `L1` (Lần 1) trong tên khoản chi liền tưởng là số tiền 1 VND rồi tự động gọt mất chữ của người dùng khi dùng lệnh sửa.

---

### 📈 v1.1.0 - Tối Ưu UX: Nút Bấm Cuốn Chiếu & Quản Lý Lương Thực Nhận
*Cải tiến trải nghiệm điều khiển hàng ngày và bổ sung luồng nghiệp vụ chốt sổ cái.*

* **[FEATURE] 3 Nút Bấm Cuốn Chiếu:** Nút xem `Tình Hình Thu Chi` được nâng cấp thành menu động, tự động đọc tháng trên Dashboard để tạo 3 nút: `Kỳ trước`, `Hiện tại`, `Kỳ sau`. Tự động nhảy số khi sang tháng mới mà không cần sửa code.
* **[FEATURE] Xử Lý Trùng Lặp Khoản Chi:** Khi thêm một khoản trùng Tên và Tháng, bot sẽ bật Menu cảnh báo với 3 lựa chọn Inline: `📝 Ghi đè`, `➕ Tạo mới`, hoặc `❌ Huỷ`.
* **[FEATURE] Quản Lý Lương Thực Nhận:** Thêm tính năng chốt lương (VD: `lương thực nhận t5: 10tr`). Tự động tính ngày mùng 10 trả lương, cập nhật trạng thái `Chờ ting ting` hoặc `Đã xong`. 
* **[FIX BUG] Ảo Giác Bảng Chấm Công (Lỗi t5 = 5h sáng):** Vá lỗ hổng Regex khiến bot đọc lướt `lương t5:` thành giờ đi làm `05:00` sáng và ghi nhầm vào Sheet Data.
* **[UI TWEAK] Tự Động Hóa Màu Sắc (Bên Google Sheets):** Thiết lập Conditional Formatting dùng hàm `MONTH()` kết hợp `ISODD`/`ISEVEN` (sử dụng dấu `;` chuẩn Locale VN) để tự động tô dải màu Vàng/Xanh so le cho các cụm tháng khác nhau.

---

### 🧱 v1.0.0 - Mở Rộng: Kế Hoạch Thu Chi Sơ Khai
*Nâng cấp từ tool chấm công thành trợ lý tài chính cơ bản.*

* **[FEATURE] Thêm Kế Hoạch Chi Tiêu:** Ra mắt cú pháp `dự chi t[X] [Tên khoản] [Số tiền]`. Dữ liệu được đẩy thẳng vào tab Budget.
* **[FEATURE] Auto-Generate Mã ID:** Các khoản chi được cấp mã định danh duy nhất dạng `[YY][MM]-[STT]` (VD: `2606-01`).
* **[FEATURE] Sửa & Gạch Nợ:** Hỗ trợ lệnh `sửa [ID] thành [Tên mới] [Tiền mới]` và lệnh `xong [ID]` để đổi trạng thái thành "Đã xong ✅".
* **[FEATURE] Thuật Toán Cuốn Chiếu (`reindex_budget_sheet`):** Tính năng dọn dẹp cốt lõi. Khi xóa thủ công một dòng (`xoá [ID]`), bot tự động quét và đánh lại STT cho các khoản còn lại để không bị đứt gãy mã ID.

---

### 🌱 v0.1.0 - Khởi Nguyên: Tool Chấm Công Nhỏ Gọn
*Phiên bản sơ khai nhất, đặt nền móng kiến trúc luồng Flask webserver trên Render để duy trì trạng thái Keep-alive.*

* **[FEATURE] Chấm Công Hàng Ngày:** Nhận diện giờ đi/về linh hoạt (VD: `8h đi 17h30 về`).
* **[FEATURE] Quản Lý Nghỉ Phép:** Xử lý các lệnh `nghỉ phép năm`, `nghỉ lễ`, `nghỉ phép thường` kèm theo lý do.
* **[FEATURE] Ghi Chú Thông Minh:** Gắn thẻ `note: [nội dung]` vào ngày công. Hỗ trợ lệnh `note: xoá`.
* **[FEATURE] Sắp Xếp Tự Động:** Hàm `sort` tự động kích hoạt sau mỗi lệnh để bảng tính `Data` luôn chuẩn thứ tự thời gian.
* **[FEATURE] Xóa Ngày Nhầm:** Lệnh text đơn giản `xoá [Ngày/Tháng]` để dọn dẹp các dòng nhập sai.
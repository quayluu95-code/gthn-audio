# Kho giọng đọc cố định – Ôn Tập GTHN

Kho này chứa file MP3 cho **7 594 câu và từ** trong web Ôn Tập GTHN (Quyển 4 bài 15–25, Quyển 5 bài 1–7 trừ bài 4), đọc bằng 4 giọng cố định:

| Mã | Giọng | Đặc điểm |
|---|---|---|
| f1 | zh-CN-XiaoxiaoNeural (Hiểu Hiểu) | Nữ, chuẩn, ấm, rõ – mặc định |
| f2 | zh-CN-XiaoyiNeural (Hiểu Y) | Nữ, trẻ, nhẹ nhàng |
| m1 | zh-CN-YunyangNeural (Vân Dương) | Nam, giọng phát thanh viên chuẩn |
| m2 | zh-CN-YunxiNeural (Vân Hi) | Nam, trẻ, tự nhiên |

Âm thanh được GitHub tự tạo bằng dịch vụ đọc của Microsoft Edge (gói `edge-tts`), không cần cài gì trên máy.

## Các bước (làm một lần)
1. Tạo kho mới trên GitHub, đặt tên ví dụ `gthn-audio`, chọn **Public**.
2. Bấm **Add file → Upload files**, kéo toàn bộ nội dung đã giải nén của file zip này vào (gồm thư mục `.github`, `scripts`, `audio`, file `texts.json`, `.nojekyll`, `README.md`) rồi **Commit**.
   - Nếu không thấy thư mục `.github` khi kéo thả (thư mục ẩn), vào **Add file → Create new file**, gõ tên `.github/workflows/tts.yml` và dán nội dung file đó.
3. Vào tab **Actions** → chọn **Tạo giọng đọc** → **Run workflow**. Chờ khoảng 1–3 giờ (GitHub tự chạy, thầy tắt máy cũng được).
4. Vào **Settings → Pages** → Source: **Deploy from a branch**, Branch: **main / (root)** → **Save**.
5. Địa chỉ kho giọng đọc sẽ là `https://<tên-tài-khoản>.github.io/gthn-audio/`. Gửi địa chỉ này để gắn cố định vào web.

## Khi thêm bài mới
Thay file `texts.json` bằng bản mới → Actions tự chạy và chỉ tạo thêm câu còn thiếu.

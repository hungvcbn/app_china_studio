# China Video Studio AI — bản Windows 0.4

Ứng dụng web cục bộ tiếng Việt, không cần tài khoản, không cần API key.
1. Giải nén toàn bộ ZIP. Cài Python 3.11 (https://www.python.org/downloads/) và FFmpeg có libx264, libass, ffprobe (https://ffmpeg.org/download.html), thêm thư mục bin vào PATH. 
2. Chạy START-WINDOWS.bat, mở http://127.0.0.1:8765 nếu trình duyệt không tự mở. Không cần cài AI nếu chỉ chỉnh sửa video. 
3. Muốn nhận diện, dịch và tạo giọng: chạy INSTALL-AI.bat một lần (cần Internet và tải gói/mô hình). Sau đó chạy START-WINDOWS.bat. Faster-Whisper tải mô hình small lần đầu; Argos tải mô hình Trung–Việt hoặc Trung–Anh và Anh–Việt nếu có; chất lượng dịch pivot cần tự kiểm tra. 
4. OCR: cài Tesseract 5 và dữ liệu chi_sim từ https://github.com/tesseract-ocr/tessdata, thêm tesseract.exe vào PATH; kiểm tra tesseract --list-langs. OCR chỉ nhận diện khung hình đang xem.
5. Tùy chọn AI tạo metadata/kiểm tra chữ: cài Ollama từ https://ollama.com, chạy ollama pull qwen2.5:3b; bật Ollama. Có thể đặt OLLAMA_MODEL trong môi trường. Checklist và mẫu metadata chạy không cần Ollama.
6. Chọn video có quyền sử dụng. Nhận diện, dịch, chỉnh phụ đề, chọn tỷ lệ và đoạn cắt; nhập âm thanh lồng tiếng hoặc tạo bằng Edge TTS, giảm âm lượng gốc nếu cần; xuất MP4.
7. Lồng tiếng là đọc lời dẫn liên tục, không tự căn giọng theo từng câu, không clone giọng. Ảnh bìa là ảnh chụp khung hình có phụ đề. MP4 dùng letterbox giữ toàn bộ nội dung.
8. Edge TTS là thư viện miễn phí dùng dịch vụ giọng nói trực tuyến của Microsoft, không phải dịch vụ cam kết SLA; lời dẫn được gửi qua Internet. Nếu lỗi, dùng giọng hệ thống để nghe thử hoặc nhập file audio tự tạo. Máy chủ chỉ bind loopback và chấp nhận POST cùng origin; không mở port ra internet.
9. Khám phá: nhập từ khóa, chọn nền tảng và khoảng thời gian, bấm Tìm video trên web để mở kết quả Google Video trong tab mới; Bing Video và Sao chép link là phương án dự phòng. Từ khóa phổ biến có gợi ý tiếng Trung. Không cần API hoặc đăng nhập ứng dụng. Kết quả trực tiếp từ công cụ tìm kiếm; chỉ mục Google/Bing không bảo đảm đầy đủ hoặc theo độ hot. Liên kết tìm kiếm/nguồn xếp hạng chính thức cho Douyin, Kuaishou, Bilibili, Xiaohongshu, Weibo. Không tự scrape, không tự tải hoặc giả lập lượt xem. Hai chủ đề Douyin là snapshot ngày 20/12/2026; mở nguồn để xem hiện tại. Một số trang có thể yêu cầu tài khoản hoặc giới hạn khu vực.
10. Kiểm tra nội dung là checklist/ngôn ngữ, không phải xét duyệt chính thức, không dò bản quyền tự động toàn bộ video. Chỉ dùng video được phép; không giúp né kiểm duyệt.
11. Bản web không có server cục bộ: chỉ các tính năng trình duyệt. Xuất trình duyệt phụ thuộc MediaRecorder/captureStream và chạy theo thời lượng thật. Để MP4 tin cậy, dùng bản Windows.

## Mã nguồn & thư viện tham khảo
- https://github.com/SYSTRAN/faster-whisper (MIT)
- https://github.com/argosopentech/argos-translate (xem giấy phép upstream và các mô hình)
- https://github.com/rany2/edge-tts (LGPL-3.0; dịch vụ trực tuyến có điều khoản riêng)
- https://github.com/tesseract-ocr/tesseract (Apache-2.0)
- https://github.com/FFmpeg/FFmpeg (giấy phép tùy cấu hình bản build)
- https://github.com/ollama/ollama (MIT)
Các công cụ được cài riêng, không đóng gói mô hình hay binary của bên thứ ba.

## Lồng tiếng tự động (0.3)
- Có lời Trung: chọn tự xác định hoặc dịch giọng Trung; Faster-Whisper lấy mốc, Argos dịch, Edge TTS đọc từng câu rồi FFmpeg căn nhịp. 
- Không lời: cài Ollama và chạy `ollama pull qwen2.5vl:3b` (mô hình hình ảnh khoảng 3,2 GB), chọn “Video không lời: AI viết thuyết minh”. App lấy tối đa 12 khung hình, yêu cầu Ollama viết lời dẫn Việt theo thời gian; cần tự duyệt lời dẫn do AI có thể hiểu nhầm hình ảnh.
- Có phụ đề Việt: dùng chế độ phụ đề đã có để tạo giọng đọc đồng bộ, không cần Whisper/Argos/Ollama. 
- Tắt toàn bộ tiếng gốc mặc định, gồm cả nhạc và hiệu ứng; chưa có model tách riêng giọng Trung khỏi nhạc. Bỏ tích nếu muốn giữ âm thanh gốc. 
- Edge TTS cần mạng; chỉ gửi văn bản lời dẫn để tổng hợp. Giới hạn video tự động 10 phút / 150 câu; câu quá dài so với mốc cần rút gọn. Khi cắt video, giọng đọc đồng bộ được cắt tương ứng. 
- Để chỉnh phụ đề sau khi đã tạo giọng, chọn chế độ “Dùng các câu phụ đề tiếng Việt đã có” và tạo lại giọng. Sau khi nghe thử, xuất MP4.

## Giọng thật của bạn (0.4)
- Sau khi nhập video, mở Studio biên tập → Giọng thật của bạn → Upload tệp thu âm. Chọn MP3, WAV, M4A, AAC, OGG, FLAC hoặc WebM. App dùng tệp này thay giọng AI; nghe lại ngay trong trình phát.
- Hoặc nhấn Bắt đầu thu âm, cho phép micro. Tùy chọn mặc định phát đoạn video đã chọn (tắt tiếng video trong lúc thu), dừng khi hết đoạn hoặc bấm Dừng. Bản thu bắt đầu ở đầu đoạn cắt; nếu đổi mốc cắt hãy thu lại cho đúng nhịp.
- Tải bản thu để giữ tệp, hoặc quay lại dùng bản thu mới nhất sau khi thử giọng AI. Bản ghi chỉ lưu tạm trong trình duyệt cho đến khi tải; không gửi đến Edge TTS.
- Tắt tiếng gốc mặc định khi chọn giọng thật, kể cả nhạc. Muốn giữ hiệu ứng/nhạc gốc thì điều chỉnh âm lượng. Xuất trong trình duyệt ghép cả giọng lồng và âm lượng nguồn (MP4 tùy hỗ trợ; nếu không thì WebM). Giữ tab mở trong thời gian xuất. FFmpeg ở bản Windows xuất MP4 ổn định hơn. Micro cần localhost hoặc HTTPS và quyền trình duyệt.

## v0.5 — Kênh & lịch đăng (Windows)

1. Chạy `INSTALL-PUBLISH.bat`, sau đó `START-WINDOWS.bat`. Mở Kênh & lịch đăng.
2. YouTube: tạo OAuth Client ID dạng Desktop app trong Google Cloud, bật YouTube Data API v3, cấu hình OAuth consent/test user nếu cần, tải JSON về và chọn trong app; cấp quyền Google ở trình duyệt. Tải MP4 lên ngay hoặc chọn Công khai và giờ tương lai để gửi lịch gốc YouTube. API dự án chưa được xác minh có thể bị hạn chế video riêng tư. Shorts do YouTube phân loại. Chọn đúng đối tượng trẻ em, khai báo AI/nội dung tổng hợp tại Studio khi cần.
3. Facebook: cần Meta app, Page access token hợp lệ và các quyền phù hợp như pages_manage_posts, pages_read_engagement, pages_show_list; nhập Page ID và token, không nhập mật khẩu Facebook. App gửi Reels công khai tại thời điểm đã chọn nếu có đủ quyền. Lịch cục bộ cần máy chạy.
4. TikTok: cần ứng dụng được cấp quyền Content Posting API (video.upload), access token của tài khoản có user.info.basic. Chỉ chuyển bản nháp, không tự đăng công khai. Mở hộp thư TikTok để hoàn tất; tiêu đề/hashtag phải nhập lại. Giới hạn phiên bản này 64 MB; YouTube/Facebook 500 MB. Không phải cách vượt kiểm duyệt.
5. Token được lưu bằng keyring của OS; không lưu trong browser/cloud hoặc ghi vào log. Token Facebook/TikTok hết hạn cần cấp lại thủ công. Ngắt kết nối xóa token cục bộ và hủy lịch chưa chạy; thu hồi quyền tại nền tảng nếu cần. Chỉ một kênh mỗi nền tảng ở phiên bản này.
6. Hàng đợi SQLite lưu tại `%USERPROFILE%\.china-video-studio\publish`. Giữ máy chạy và Internet kết nối để xử lý lịch; YouTube có thể tự đăng theo lịch gốc sau khi nền tảng xác nhận. Lịch quá hạn YouTube bị chặn; Facebook/TikTok gửi khi máy chạy lại. Trạng thái “Nền tảng đã nhận” không khẳng định video đã công khai; kiểm tra Studio. Nếu lỗi/gián đoạn, app không tự gửi lại để tránh trùng. Chỉ hủy lịch chưa chạy; hủy video/lịch YouTube đã gửi trong Studio. File tác vụ lỗi giữ lại trên máy để kiểm tra; file gửi thành công hoặc hủy được xóa khỏi hàng đợi.
7. Không cần đăng nhập ứng dụng; cấp quyền kênh là tùy chọn. Không có quyền API thì dùng liên kết Studio chính thức. API thực tế chưa được xác nhận trên tài khoản thật; cần quyền/kiểm duyệt API của nền tảng và cấu hình dự án của chính bạn.

## v0.6 — ChatGPT AI Studio

- Chạy INSTALL-CHATGPT.bat rồi START-WINDOWS.bat. Vào tab ChatGPT AI Studio. Bấm Continue with ChatGPT, chọn tài khoản/workspace và cấp phép dùng gói. Tải model từ danh sách được cấp quyền. Chỉ gửi nội dung khi bạn chọn tác vụ và xác nhận.
- Dùng phương thức Sign in with ChatGPT chính thức cho ứng dụng cá nhân chạy cục bộ (https://developers.openai.com/siwc/token-sharing-open-source). Đây không phải cookie, mật khẩu, API Key hay truy cập lịch sử chat. Tài khoản cần được phép; workspace có thể hạn chế. Không tự chuyển sang API trả phí. Xem hạn mức và quyền trong ChatGPT Settings.
- Windows lưu hồ sơ/phiên mã hóa bằng Windows DPAPI dưới tài khoản Windows hiện tại. Hỗ trợ nhiều đăng ký tài khoản, chọn lại và ngắt kết nối. Người dùng có thể thu hồi quyền ở ChatGPT Settings. Bản web chỉ mở ChatGPT trình duyệt, không đồng bộ token. Không lưu lịch sử câu hỏi/câu trả lời lên server Studio.
- Có 7 tác vụ: ý tưởng YouTube, kịch bản, dịch, metadata, thumbnail (ý tưởng/prompt, không sinh ảnh), rà soát, hỏi tự do. Kết quả có thể đưa sang lời dẫn, nội dung đăng hoặc thay văn bản phụ đề nếu số dòng khớp. Tác vụ nghiên cứu không có nguồn tìm kiếm trực tuyến trực tiếp, không báo xu hướng thật khi chưa có dữ liệu nguồn.
- Ollama vẫn có thể dùng không đăng nhập: cài Ollama, chạy ollama pull qwen2.5:3b, chọn Ollama trong tab. Chế độ trình duyệt sao chép prompt và cho phép dán câu trả lời thủ công.
- OAuth và inference theo tài liệu chính thức, chưa kiểm thử tài khoản thật trong môi trường này. Các kiểm tra cục bộ không tạo chi phí hoặc sử dụng gói ChatGPT.

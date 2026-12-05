# Telegram Hybrid Sales Bot + Web Admin Dashboard (VPS Ready)

Hệ thống Bot bán hàng Telegram **All-in-One** chạy gọn nhẹ trong 1 tiến trình thống nhất (**Python 3.12 + aiogram 3 + FastAPI + SQLAlchemy 2 Async**), tối ưu cho VPS từ 1GB RAM.

## Tính năng chính

### 1. Mô hình bán hàng kết hợp (Hybrid)
- **Sản phẩm số giao tự động (`digital_auto`)**: Nạp kho bằng text hoặc file `.txt` (tự lọc trùng SHA-256), khóa tồn kho atomic chống trùng hàng, giao ngay trong 1 giây, tự động xuất file `.txt` khi mua số lượng lớn (>10 dòng).
- **Dịch vụ / Đơn xử lý thủ công (`manual_service`)**: Yêu cầu khách nhập thông tin (email, link, SĐT, địa chỉ...), đẩy thẻ thông báo kèm nút **Nhận xử lý / Giao kết quả / Hoàn tiền** ngay trên Telegram Admin và Web Dashboard.

### 2. Thanh toán VietQR tự động + Duyệt tay dự phòng
- Sinh ảnh **VietQR động** theo từng lệnh nạp (`NAP10001`) + hỗ trợ **mã nạp nhanh cá nhân** (`NAPU<id>`).
- Tích hợp sẵn Webhook tự động (chống cộng trùng idempotent):
  - **SePay**: `POST /webhooks/sepay` (header `Authorization: Apikey <SEPAY_API_KEY>`)
  - **PayOS**: `POST /webhooks/payos` (xác thực chữ ký `HMAC-SHA256` với `PAYOS_CHECKSUM_KEY`)
  - **Casso**: `POST /webhooks/casso` (header `secure-token: <CASSO_SECURE_TOKEN>`)
- **Duyệt tay dự phòng**: Khách gửi ảnh biên lai -> Admin bấm 1 chạm Duyệt / Từ chối trên Telegram hoặc Web Dashboard.

### 3. Tính năng tăng doanh thu & vận hành
- **Giỏ hàng đa sản phẩm**, **Mã giảm giá (Coupon)** theo `%` hoặc tiền mặt, giới hạn lượt/user & đơn tối thiểu.
- **Ví nội bộ + Sổ cái kiểm toán (`wallet_transactions`)** chống chi tiêu âm / double-spend.
- **Hệ thống Cộng tác viên (Referral / Affiliate)**: Chia `%` hoa hồng tự động khi F1 mua hàng + bảng xếp hạng.
- **Ticket Hỗ trợ / Bảo hành** 2 chiều giữa Telegram khách và Admin (trả lời từ Web đẩy thẳng tới Telegram khách).
- **Full Admin Panel trên Telegram** (`/admin`, `/backup`) + **Web Admin Dashboard** (`/admin` với biểu đồ doanh thu 14 ngày, quản kho, broadcast, backup SQLite WAL-safe).
- Chống spam (rate limit), Ban/Unban, Chế độ bảo trì, Bắt buộc tham gia kênh (Force-Sub).

---

## Chạy thử trên máy cá nhân (Local)

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
# Điền BOT_TOKEN, ADMIN_IDS, BANK_* vào .env

# (Tùy chọn) Tạo dữ liệu sản phẩm mẫu để test ngay:
python -m scripts.seed_demo

# Khởi chạy Bot + Web Dashboard (http://localhost:8080/admin):
python -m app.main
```

Chạy bộ test kiểm thử tự động:
```bash
pytest -v
```

---

## Triển khai lên VPS Ubuntu/Debian

### Cách 1: Docker Compose + Caddy tự động HTTPS (Khuyên dùng)
1. Trỏ DNS bản ghi `A` của tên miền (VD `shop.yourdomain.com`) về IP VPS.
2. Upload mã nguồn lên VPS (ví dụ `/opt/botbanhang`) và chạy:
   ```bash
   chmod +x deploy/install_vps.sh
   sudo ./deploy/install_vps.sh
   ```
3. Mở `.env` điền đầy đủ:
   - `BOT_TOKEN`, `ADMIN_IDS`, `ADMIN_WEB_PASSWORD`
   - `PUBLIC_BASE_URL=https://shop.yourdomain.com`
   - `DOMAIN=shop.yourdomain.com`
   - `WEB_COOKIE_SECURE=true`
   - `BANK_ID`, `BANK_ACCOUNT_NO`, `BANK_ACCOUNT_NAME`
   - Khóa webhook cổng thanh toán bạn dùng (`SEPAY_API_KEY`, `PAYOS_CHECKSUM_KEY` hoặc `CASSO_SECURE_TOKEN`).
4. Khởi chạy:
   ```bash
   docker compose --profile https up -d --build
   docker compose logs -f bot
   ```
   > **Lưu ý:** Nếu dùng PostgreSQL cho shop cực lớn, đổi `DATABASE_URL` trong `.env` và chạy:
   > `docker compose --profile https --profile postgres up -d --build`

### Cách 2: Chạy trực tiếp bằng `systemd` + Nginx (Không dùng Docker)
```bash
sudo useradd -r -m -d /opt/botbanhang botshop
# Copy code vào /opt/botbanhang, tạo .venv và cài requirements.txt
sudo cp deploy/botbanhang.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now botbanhang
sudo systemctl status botbanhang
```
Sau đó copy `deploy/nginx.conf` vào `/etc/nginx/sites-available/botbanhang`, symlink sang `sites-enabled`, rồi chạy `sudo certbot --nginx -d shop.yourdomain.com`.

---

## Cấu hình Webhook Thanh toán tự động
- **SePay** (`my.sepay.vn` -> Tích hợp Webhook):
  - URL: `https://shop.yourdomain.com/webhooks/sepay`
  - Chứng thực: `API Key` (trùng `SEPAY_API_KEY` trong `.env`)
  - Sự kiện: Tiền vào (`In`)
- **PayOS** (`my.payos.vn` -> Kênh thanh toán -> Webhook):
  - URL: `https://shop.yourdomain.com/webhooks/payos`
  - Điền `PAYOS_CHECKSUM_KEY` trong `.env`
- **Casso** (`my.casso.vn` -> Webhook):
  - URL: `https://shop.yourdomain.com/webhooks/casso`
  - Secure Token: trùng `CASSO_SECURE_TOKEN` trong `.env`

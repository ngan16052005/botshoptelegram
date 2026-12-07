# Telegram Hybrid Sales Bot + Mini App + Web Admin Dashboard

Hệ thống thương mại điện tử Telegram **All-in-One** chạy gọn nhẹ trong 1 tiến trình thống nhất (**Python 3.12 + aiogram 3 + FastAPI + SQLAlchemy 2 Async**), song ngữ **Tiếng Việt / English**, tối ưu cho VPS từ 1GB RAM.

## Tính năng chính

### 1. Storefront & Telegram Mini App (`/app`)
- **Telegram Web App (Mini App)** chạy trực tiếp trong Telegram, xác thực `initData` chuẩn **HMAC-SHA256 `WebAppData`**, tự nhận diện theme Dark/Light của Telegram.
- **Mô hình bán hàng kết hợp (Hybrid)**:
  - `digital_auto`: nạp kho text hoặc file `.txt` (chống trùng SHA-256), khóa tồn kho atomic chống giao trùng, giao tức thì, tự xuất `.txt` khi mua số lượng lớn.
  - `manual_service`: thu ghi chú khách hàng, đẩy thẻ xử lý cho Admin (Nhận xử lý / Giao kết quả / Hoàn tiền).
- **Giá sỉ theo bậc số lượng (`ProductPriceTier`)**: tự động giảm đơn giá khi mua số lượng lớn, hiển thị bảng bậc giá trên thẻ sản phẩm và khớp từng đồng khi thanh toán.
- **Inline Mode & Affiliate Deep-Link**: gõ `@your_bot <từ khóa>` chia sẻ thẻ sản phẩm ở bất kỳ chat nào kèm link `?start=buy_<pid>_ref_<tg_id>`.
- **Hạng VIP, Điểm danh & Đánh giá**: hạng thành viên tự động (`Member / Silver / Gold / Diamond`), chuỗi điểm danh 7 ngày (`+3` điểm thưởng), danh sách yêu thích, thông báo có hàng (Restock Alert), đánh giá đã xác thực mua hàng.

### 2. Thanh toán, Gift Code & Sổ cái kiểm toán
- **VietQR động** (`NAP<id>`) + **mã nạp cá nhân** (`NAPU<user_id>`) + Webhook tự động chống cộng trùng:
  - **SePay**: `POST /webhooks/sepay`
  - **PayOS**: `POST /webhooks/payos` (`HMAC-SHA256`)
  - **Casso**: `POST /webhooks/casso`
- **Duyệt tay dự phòng**: khách gửi ảnh biên lai -> Admin duyệt / nhập số tiền thực nhận / từ chối kèm lý do.
- **Prepaid Gift Code (`/redeem`)**: tạo lô mã nạp tiền ví hoặc điểm thưởng nguyên tử (chống double-redeem).
- **Cộng tác viên thưởng điểm (Affiliate Points)**: cộng điểm khi đăng ký + theo đơn hàng, đổi điểm sang số dư ví.

### 3. Quản trị & Tự động vận hành
- **Bot Admin (`/admin`) & Web Admin Dashboard (`/admin`)** song ngữ VI/EN đầy đủ: thống kê 14 ngày, quản lý danh mục/sản phẩm/bậc giá sỉ, nhập/xóa kho, xem payload đơn hàng & xuất CSV (UTF-8 BOM, chống formula injection), quản lý coupon & lô Gift Code, duyệt nạp & sổ cái điểm, hồ sơ khách hàng, ticket hỗ trợ 2 chiều, broadcast.
- **Ops Scheduler chạy nền**: tự hủy lệnh nạp quá hạn (>30 phút), gửi báo cáo doanh thu cuối ngày (giờ VN) cho admin, và backup SQLite WAL-safe xoay vòng 7 ngày tại `data/backups/`.
- **Global Error Shield**: bắt ngoại lệ toàn cục trên Bot, tắt spinner callback và ghi log sạch.

---

## Cấu trúc thư mục

```text
Botbanhang/
├── app/
│   ├── main.py                      # Entrypoint FastAPI + aiogram + Ops Scheduler
│   ├── config.py                    # Cấu hình biến môi trường (Pydantic Settings)
│   ├── database.py                  # Async Engine (SQLite WAL / PostgreSQL) + auto-migration
│   ├── models.py                    # ORM Models (User, Product, PriceTier, GiftCode, Order...)
│   ├── i18n.py                      # Từ điển song ngữ lõi (VI/EN)
│   ├── bot/
│   │   ├── loader.py                # Khởi tạo Bot, Dispatcher, Middleware & Error Shield
│   │   ├── middlewares.py           # DB session, Rate-Limit, Force-Sub, Deep-Link Referral
│   │   ├── error_handler.py         # Global dp.errors handler
│   │   ├── notifications.py         # Đẩy thông báo đơn, nạp, ticket, restock
│   │   ├── states.py                # FSM States
│   │   ├── utils.py                 # Format tiền tệ, thời gian, HTML escape
│   │   ├── i18n/                    # Từ điển Bot tách theo phân hệ (admin, buyer, storefront, pro)
│   │   ├── keyboards/               # Inline & Reply Keyboards (common, buyer)
│   │   └── handlers/                # 12 Router độc lập (start, shop, cart, wallet, orders,
│   │                                # reviews, affiliate, tickets, inline, profile, giftcode, admin)
│   ├── services/                    # 14 Business Services độc lập (catalog, order, payment,
│   │                                # pricing, engagement, ops_scheduler, stock, ticket...)
│   └── web/
│       ├── i18n.py                  # Từ điển Web Admin (VI/EN)
│       ├── security/                # Session/CSRF Admin Auth & Telegram Mini App HMAC Auth
│       ├── routes/                  # FastAPI Routers (admin, miniapp, webhook)
│       ├── static/                  # CSS & JS (admin, miniapp)
│       └── templates/
│           ├── admin/               # 11 Jinja2 templates cho Web Admin Dashboard
│           └── miniapp/             # Template cho Telegram Mini App (/app)
├── deploy/                          # Cấu hình Docker/Caddy/Nginx/systemd/Nodaroo VPS
├── scripts/                         # Tiện ích khởi tạo dữ liệu mẫu (seed_demo.py)
├── tests/
│   ├── core/                        # Test dịch vụ lõi, thanh toán, giá sỉ, gift code, ops
│   ├── bot/                         # Test 12 router Bot, Inline, Profile, Gift Code, Admin Bot
│   └── web/                         # Test Telegram Mini App & Web Admin Dashboard
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
└── requirements.txt
```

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

# (Tùy chọn) Tạo dữ liệu sản phẩm mẫu:
python -m scripts.seed_demo

# Khởi chạy Bot + Mini App (/app) + Web Admin (/admin):
python -m app.main
```

Chạy toàn bộ bộ kiểm thử tự động:
```bash
pytest -v
```

---

## Triển khai lên VPS

### Cách 1: Nodaroo Docker-VPS (Supervisor + ngrok Static Domain)
```bash
cd ~/botbanhang
git pull
bash deploy/run_nodaroo.sh restart
bash deploy/run_nodaroo.sh status
```

### Cách 2: Docker Compose + Caddy tự động HTTPS
```bash
chmod +x deploy/install_vps.sh
sudo ./deploy/install_vps.sh
# Điền đầy đủ biến môi trường trong .env (PUBLIC_BASE_URL=https://shop.yourdomain.com, WEB_COOKIE_SECURE=true)
docker compose --profile https up -d --build
docker compose logs -f bot
```

### Cách 3: `systemd` + Nginx
```bash
sudo cp deploy/botbanhang.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now botbanhang
```

### Kích hoạt Inline Mode & Menu Mini App trên `@BotFather`
- `/setinline` -> chọn bot -> nhập gợi ý tìm kiếm (VD: `Tìm sản phẩm...`).
- `/setmenubutton` -> chọn bot -> dán `https://<your-https-domain>/app` -> đặt tên nút `🛍️ Shop`.

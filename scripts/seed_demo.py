"""Optional demo data seeder for quick testing of digital & manual catalog."""
from __future__ import annotations

import asyncio

from app.database import dispose_db, get_session_factory, init_db
from app.services.catalog_service import create_category, create_product, list_categories
from app.services.coupon_service import CouponError, create_coupon
from app.services.stock_service import bulk_import_stock


async def seed() -> None:
    await init_db()
    factory = get_session_factory()
    async with factory() as session:
        existing = await list_categories(session, active_only=False)
        if existing:
            print("Database đã có danh mục — bỏ qua bước seed để không ghi đè dữ liệu thật.")
            return

        cat_digital = await create_category(
            session,
            name="Tài khoản & Key bản quyền",
            emoji="🔑",
            description="Giao tự động 24/7 trong 1 giây sau khi thanh toán",
            sort_order=1,
        )
        cat_service = await create_category(
            session,
            name="Dịch vụ & Nâng cấp chính chủ",
            emoji="🛠️",
            description="Admin tiếp nhận và xử lý nhanh 5–30 phút",
            sort_order=2,
        )

        p1 = await create_product(
            session,
            category_id=cat_digital.id,
            name="Key Canva Pro 1 Tháng (Tự động)",
            price=25000,
            original_price=49000,
            product_type="digital_auto",
            description="Nhận ngay mã mời / tài khoản sau khi bấm thanh toán.",
            warranty_note="Bảo hành trọn 30 ngày lỗi 1 đổi 1",
        )
        await bulk_import_stock(
            session,
            p1.id,
            "CANVA-DEMO-KEY-0001\nCANVA-DEMO-KEY-0002\nCANVA-DEMO-KEY-0003\nCANVA-DEMO-KEY-0004\nCANVA-DEMO-KEY-0005",
        )

        p2 = await create_product(
            session,
            category_id=cat_digital.id,
            name="Tài khoản ChatGPT Plus Shared",
            price=69000,
            original_price=99000,
            product_type="digital_auto",
            description="Định dạng giao hàng: email|password|2fa",
            warranty_note="Bảo hành 1 đổi 1 trong 30 ngày",
        )
        await bulk_import_stock(
            session,
            p2.id,
            "gpt1@demo.local|Pass1234|2FA-AAA1\ngpt2@demo.local|Pass5678|2FA-BBB2\ngpt3@demo.local|Pass9012|2FA-CCC3",
        )

        await create_product(
            session,
            category_id=cat_service.id,
            name="Nâng cấp YouTube Premium Chính Chủ 6 Tháng",
            price=189000,
            original_price=249000,
            product_type="manual_service",
            description="Nâng trực tiếp trên Gmail cá nhân, không cần mật khẩu.",
            input_prompt="Nhập địa chỉ Gmail bạn muốn nâng cấp YouTube Premium:",
            warranty_note="Bảo hành full 6 tháng",
        )

        await create_product(
            session,
            category_id=cat_service.id,
            name="Gói Thiết Kế Banner / Landing Page Theo Yêu Cầu",
            price=350000,
            product_type="manual_service",
            description="Bàn giao file gốc + chỉnh sửa miễn phí 2 lần.",
            input_prompt="Nhập yêu cầu thiết kế + Zalo/SĐT liên hệ:",
            warranty_note="Hỗ trợ chỉnh sửa miễn phí",
        )

        try:
            await create_coupon(
                session,
                code="WELCOME10",
                discount_type="percent",
                discount_value=10,
                max_discount=50000,
                min_order_amount=20000,
                max_uses=500,
            )
        except CouponError:
            pass

        await session.commit()
        print("✅ Seed dữ liệu mẫu thành công (2 danh mục, 4 sản phẩm, kho mẫu, mã WELCOME10)!")

    await dispose_db()


if __name__ == "__main__":
    asyncio.run(seed())

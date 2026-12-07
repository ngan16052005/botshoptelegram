"use strict";

(function initMiniApp() {
  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;

  const I18N = {
    vi: {
      nav_shop: "Cửa hàng",
      nav_cart: "Giỏ hàng",
      nav_orders: "Đơn hàng",
      nav_profile: "Ví & Hồ sơ",
      loading_title: "Đang kết nối cửa hàng...",
      loading_desc: "Vui lòng chờ trong giây lát",
      outside_tg_title: "Mở trong Telegram",
      outside_tg_desc: "Vui lòng mở Mini App trực tiếp từ nút Cửa hàng trong Bot Telegram của bạn.",
      maint_title: "Hệ thống đang bảo trì",
      maint_desc: "Cửa hàng đang nâng cấp tạm thời. Vui lòng quay lại sau ít phút!",
      banned_title: "Tài khoản bị hạn chế",
      auth_err_title: "Không thể xác thực phiên Telegram",
      retry: "Thử lại",
      checkin_btn: "Điểm danh",
      checkin_done: "Đã điểm danh",
      checkin_streak: "Chuỗi {n} ngày",
      checkin_success: "Điểm danh thành công! +{pts} điểm (chuỗi {streak} ngày)",
      checkin_already: "Bạn đã điểm danh hôm nay rồi (chuỗi {streak} ngày)",
      search_placeholder: "Tìm kiếm sản phẩm, dịch vụ...",
      filter_all: "✨ Tất cả",
      filter_bestsellers: "🔥 Bán chạy",
      filter_deals: "⚡ Flash Sale",
      filter_favorites: "❤️ Yêu thích",
      cat_all: "Tất cả danh mục",
      type_auto: "⚡ Giao ngay",
      type_manual: "🛠️ Dịch vụ",
      stock_left: "Còn {n}",
      stock_oos: "Hết hàng",
      stock_service: "Theo yêu cầu",
      sold_label: "Đã bán {n}",
      no_reviews: "Chưa đánh giá",
      add_cart: "+ Giỏ",
      add_cart_full: "🛒 Thêm vào giỏ",
      buy_now: "⚡ Mua",
      buy_now_full: "⚡ Mua ngay",
      notify_restock: "🔔 Báo khi có hàng",
      restock_done: "✅ Đã đăng ký báo hàng",
      restock_subscribed_ok: "Đã bật thông báo! Bot sẽ nhắn bạn ngay khi có hàng.",
      restock_already: "Bạn đã đăng ký nhận thông báo cho sản phẩm này.",
      fav_added: "Đã thêm vào yêu thích ❤️",
      fav_removed: "Đã bỏ khỏi yêu thích",
      shop_empty: "Không tìm thấy sản phẩm phù hợp.",
      reset_filters: "Xem tất cả sản phẩm",
      detail_warranty: "🛡️ Bảo hành",
      detail_input_prompt: "📝 Yêu cầu thông tin",
      detail_qty: "Số lượng",
      detail_quick_checkout: "Thanh toán nhanh",
      detail_confirm_pay: "✅ Xác nhận thanh toán",
      detail_back: "Quay lại",
      cart_empty_title: "Giỏ hàng đang trống",
      cart_empty_desc: "Hãy chọn vài sản phẩm số hoặc dịch vụ từ Cửa hàng nhé.",
      cart_go_shop: "🛍️ Khám phá cửa hàng",
      cart_title: "Giỏ hàng ({n})",
      cart_clear: "Xóa sạch",
      cart_cleared: "Đã dọn sạch giỏ hàng",
      cart_added: "Đã thêm vào giỏ hàng",
      cart_stock_warn: "⚠️ Kho chỉ còn {n} sản phẩm",
      coupon_label: "🎟️ Mã giảm giá",
      coupon_placeholder: "Nhập mã coupon...",
      coupon_apply: "Áp dụng",
      coupon_remove: "Bỏ mã",
      coupon_applied: "Đã áp mã {code}: -{amt}",
      note_label: "📝 Thông tin xử lý dịch vụ",
      note_placeholder: "Nhập tài khoản, link hoặc ghi chú cho Admin...",
      subtotal: "Tạm tính",
      vip_discount: "Ưu đãi VIP ({tier} -{pct}%)",
      coupon_discount: "Mã giảm giá ({code})",
      total_due: "Tổng thanh toán",
      wallet_balance: "Số dư ví hiện tại",
      shortfall_msg: "Thiếu {amt} để thanh toán đơn này.",
      topup_now: "💳 Nạp thêm ví",
      checkout_btn: "✅ Thanh toán ngay",
      processing: "Đang xử lý...",
      delivery_title: "🎉 Thanh toán thành công!",
      delivery_order_code: "Mã đơn hàng",
      delivery_paid: "Đã thanh toán",
      delivery_balance: "Số dư còn lại",
      delivery_keys_title: "⚡ Sản phẩm số đã bàn giao",
      delivery_manual_notice: "⏳ Đơn dịch vụ của bạn đã chuyển tới Admin. Hệ thống sẽ nhắn Telegram ngay khi hoàn tất!",
      copy: "📋 Copy",
      copy_all: "📋 Copy tất cả",
      copied: "Đã sao chép!",
      view_orders: "📦 Xem đơn hàng",
      continue_shop: "🛍️ Tiếp tục mua",
      orders_title: "Đơn hàng gần đây",
      orders_refresh: "🔄 Làm mới",
      orders_empty_title: "Bạn chưa có đơn hàng nào",
      orders_empty_desc: "Mọi đơn hàng mua qua Bot hoặc Mini App sẽ hiển thị tại đây.",
      order_note_yours: "Ghi chú của bạn",
      order_note_admin: "Kết quả từ Admin",
      status_completed: "✅ Hoàn thành",
      status_pending: "⏳ Chờ xử lý",
      status_processing: "⚙️ Đang xử lý",
      status_refunded: "↩️ Đã hoàn tiền",
      status_cancelled: "❌ Đã hủy",
      profile_balance: "Số dư ví",
      profile_points: "Điểm thưởng",
      profile_spent: "Đã chi tiêu",
      vip_progress_next: "Chi thêm {amt} để lên hạng tiếp theo",
      vip_progress_max: "Bạn đang ở hạng VIP cao nhất!",
      topup_title: "💳 Nạp tiền VietQR tự động",
      topup_min_hint: "Tối thiểu {amt} — cộng ví tự động sau 3–10 giây",
      topup_no_bank: "Cửa hàng chưa cấu hình tài khoản ngân hàng. Vui lòng liên hệ hỗ trợ.",
      topup_amount_ph: "Nhập số tiền (VNĐ)...",
      topup_create_btn: "Tạo mã VietQR",
      topup_bank: "Ngân hàng",
      topup_acc_no: "Số tài khoản",
      topup_acc_name: "Chủ tài khoản",
      topup_amount: "Số tiền",
      topup_memo: "Nội dung chuyển khoản (bắt buộc)",
      topup_auto_note: "Chuyển đúng số tiền & nội dung trên, ví sẽ tự cộng trong 3–10 giây.",
      topup_refresh_bal: "🔄 Kiểm tra lại số dư",
      points_title: "🌟 Điểm danh & Đổi điểm",
      points_value_hint: "1 điểm = {rate} • Tối thiểu {min} điểm • Hiện có ≈ {val}",
      points_input_ph: "Số điểm muốn đổi (để trống = đổi hết)",
      points_redeem_btn: "💸 Đổi điểm sang Ví",
      points_redeem_ok: "Đã đổi {pts} điểm → +{vnd} vào Ví!",
      ref_title: "🎁 Giới thiệu bạn bè",
      ref_invited: "Đã mời: {n} bạn",
      ref_code_label: "Mã nạp nhanh cá nhân",
      ref_link_label: "Link giới thiệu của bạn",
      ref_link_unavailable: "Mở mục Cộng tác viên trong Bot để lấy link giới thiệu.",
      support_title: "💬 Hỗ trợ & Ngôn ngữ",
      support_btn: "Nhắn hỗ trợ @{u}",
      lang_switched: "Đã chuyển sang Tiếng Việt",
      balance_refreshed: "Đã cập nhật số dư mới nhất",
    },
    en: {
      nav_shop: "Shop",
      nav_cart: "Cart",
      nav_orders: "Orders",
      nav_profile: "Wallet",
      loading_title: "Connecting to store...",
      loading_desc: "Please wait a moment",
      outside_tg_title: "Open in Telegram",
      outside_tg_desc: "Please launch this Mini App directly from your Telegram Shop Bot.",
      maint_title: "Under Maintenance",
      maint_desc: "The store is being upgraded. Please check back in a few minutes!",
      banned_title: "Account Restricted",
      auth_err_title: "Telegram authentication failed",
      retry: "Retry",
      checkin_btn: "Check-in",
      checkin_done: "Checked in",
      checkin_streak: "{n}-day streak",
      checkin_success: "Check-in complete! +{pts} pts ({streak}-day streak)",
      checkin_already: "Already checked in today ({streak}-day streak)",
      search_placeholder: "Search products & services...",
      filter_all: "✨ All",
      filter_bestsellers: "🔥 Bestsellers",
      filter_deals: "⚡ Flash Deals",
      filter_favorites: "❤️ Favorites",
      cat_all: "All Categories",
      type_auto: "⚡ Instant",
      type_manual: "🛠️ Service",
      stock_left: "{n} left",
      stock_oos: "Sold out",
      stock_service: "On demand",
      sold_label: "{n} sold",
      no_reviews: "No reviews",
      add_cart: "+ Cart",
      add_cart_full: "🛒 Add to Cart",
      buy_now: "⚡ Buy",
      buy_now_full: "⚡ Buy Now",
      notify_restock: "🔔 Notify Me",
      restock_done: "✅ Alert Enabled",
      restock_subscribed_ok: "Subscribed! Bot will ping you as soon as it restocks.",
      restock_already: "You are already subscribed for this product.",
      fav_added: "Saved to Favorites ❤️",
      fav_removed: "Removed from Favorites",
      shop_empty: "No products match your filter.",
      reset_filters: "Show all products",
      detail_warranty: "🛡️ Warranty",
      detail_input_prompt: "📝 Required Info",
      detail_qty: "Quantity",
      detail_quick_checkout: "Quick Checkout",
      detail_confirm_pay: "✅ Confirm Payment",
      detail_back: "Back",
      cart_empty_title: "Your cart is empty",
      cart_empty_desc: "Browse the Shop to add instant digital items or services.",
      cart_go_shop: "🛍️ Browse Shop",
      cart_title: "Shopping Cart ({n})",
      cart_clear: "Clear",
      cart_cleared: "Cart cleared",
      cart_added: "Added to cart",
      cart_stock_warn: "⚠️ Only {n} left in stock",
      coupon_label: "🎟️ Coupon Code",
      coupon_placeholder: "Enter coupon code...",
      coupon_apply: "Apply",
      coupon_remove: "Remove",
      coupon_applied: "Coupon {code} applied: -{amt}",
      note_label: "📝 Service Order Details",
      note_placeholder: "Enter account, link, or notes for Admin...",
      subtotal: "Subtotal",
      vip_discount: "VIP Tier ({tier} -{pct}%)",
      coupon_discount: "Coupon ({code})",
      total_due: "Total Due",
      wallet_balance: "Wallet Balance",
      shortfall_msg: "Short by {amt} to complete this order.",
      topup_now: "💳 Top-up Wallet",
      checkout_btn: "✅ Checkout Now",
      processing: "Processing...",
      delivery_title: "🎉 Payment Successful!",
      delivery_order_code: "Order Code",
      delivery_paid: "Total Paid",
      delivery_balance: "Remaining Balance",
      delivery_keys_title: "⚡ Delivered Digital Items",
      delivery_manual_notice: "⏳ Your service order has been sent to Admin. We will message you on Telegram once fulfilled!",
      copy: "📋 Copy",
      copy_all: "📋 Copy All",
      copied: "Copied to clipboard!",
      view_orders: "📦 View Orders",
      continue_shop: "🛍️ Keep Shopping",
      orders_title: "Recent Orders",
      orders_refresh: "🔄 Refresh",
      orders_empty_title: "No orders yet",
      orders_empty_desc: "Orders placed via Bot or Mini App will appear here.",
      order_note_yours: "Your Note",
      order_note_admin: "Admin Delivery",
      status_completed: "✅ Completed",
      status_pending: "⏳ Pending",
      status_processing: "⚙️ Processing",
      status_refunded: "↩️ Refunded",
      status_cancelled: "❌ Cancelled",
      profile_balance: "Balance",
      profile_points: "Points",
      profile_spent: "Total Spent",
      vip_progress_next: "Spend {amt} more to unlock next VIP tier",
      vip_progress_max: "You have reached the highest VIP tier!",
      topup_title: "💳 Instant VietQR Top-Up",
      topup_min_hint: "Minimum {amt} — auto-credited in 3–10 seconds",
      topup_no_bank: "Store bank account is not configured yet. Please contact support.",
      topup_amount_ph: "Enter amount (VND)...",
      topup_create_btn: "Generate VietQR",
      topup_bank: "Bank",
      topup_acc_no: "Account No",
      topup_acc_name: "Account Name",
      topup_amount: "Amount",
      topup_memo: "Transfer Memo (required)",
      topup_auto_note: "Transfer the exact amount and memo above; your wallet auto-credits in 3–10s.",
      topup_refresh_bal: "🔄 Refresh Balance",
      points_title: "🌟 Check-in & Reward Points",
      points_value_hint: "1 pt = {rate} • Min {min} pts • Worth ≈ {val}",
      points_input_ph: "Points to redeem (blank = all)",
      points_redeem_btn: "💸 Redeem to Wallet",
      points_redeem_ok: "Redeemed {pts} pts → +{vnd} to Wallet!",
      ref_title: "🎁 Invite & Earn",
      ref_invited: "Invited: {n} friends",
      ref_code_label: "Personal Fast Top-Up Code",
      ref_link_label: "Your Referral Link",
      ref_link_unavailable: "Open Affiliate in the Bot to copy your referral link.",
      support_title: "💬 Support & Language",
      support_btn: "Chat with @{u}",
      lang_switched: "Switched to English",
      balance_refreshed: "Balance refreshed",
    },
  };

  const state = {
    initData: tg && typeof tg.initData === "string" ? tg.initData : "",
    lang: "vi",
    activeTab: "shop",
    data: null,
    orders: [],
    ordersLoaded: false,
    ordersLoading: false,
    searchQuery: "",
    smartFilter: "all", // all | bestsellers | deals | favorites
    selectedCategoryId: null,
    couponCode: "",
    couponPreview: null,
    customerNote: "",
    depositAmount: "",
    activeDeposit: null,
    redeemInput: "",
    busy: false,
    sheetProductId: null,
    sheetQty: 1,
    sheetQuickMode: false,
    sheetCouponCode: "",
    sheetCouponPreview: null,
    sheetCustomerNote: "",
  };

  // --- Safe DOM Helpers ---
  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs && typeof attrs === "object") {
      for (const [key, val] of Object.entries(attrs)) {
        if (val === null || val === undefined || val === false) {
          continue;
        }
        if (key === "className") {
          node.className = String(val);
        } else if (key === "text") {
          node.textContent = String(val);
        } else if (key === "dataset" && typeof val === "object") {
          for (const [dk, dv] of Object.entries(val)) {
            node.dataset[dk] = String(dv);
          }
        } else if (key === "on" && typeof val === "object") {
          for (const [ev, fn] of Object.entries(val)) {
            if (typeof fn === "function") {
              node.addEventListener(ev, fn);
            }
          }
        } else if (key === "style" && typeof val === "object") {
          for (const [sk, sv] of Object.entries(val)) {
            node.style[sk] = String(sv);
          }
        } else if (key === "value") {
          node.value = String(val);
        } else if (key === "disabled") {
          node.disabled = Boolean(val);
        } else if (key === "hidden") {
          node.hidden = Boolean(val);
        } else if (key === "type" || key === "placeholder" || key === "inputMode" || key === "aria-label" || key === "role" || key === "alt" || key === "target" || key === "rel" || key === "loading" || key === "id" || key === "rows") {
          node.setAttribute(key, String(val));
        }
      }
    }
    if (children !== undefined && children !== null) {
      const list = Array.isArray(children) ? children : [children];
      for (const child of list) {
        if (child === null || child === undefined || child === false) {
          continue;
        }
        if (typeof child === "string" || typeof child === "number") {
          node.appendChild(document.createTextNode(String(child)));
        } else if (child instanceof Node) {
          node.appendChild(child);
        }
      }
    }
    return node;
  }

  function safeHttpUrl(raw) {
    if (!raw || typeof raw !== "string") {
      return "";
    }
    try {
      const parsed = new URL(raw.trim(), window.location.origin);
      if (parsed.protocol === "https:" || parsed.protocol === "http:") {
        return parsed.href;
      }
    } catch (_) {
      return "";
    }
    return "";
  }

  function tr(key, vars) {
    const dict = I18N[state.lang] || I18N.vi;
    let text = dict[key] !== undefined ? dict[key] : (I18N.vi[key] || key);
    if (vars && typeof vars === "object") {
      for (const [k, v] of Object.entries(vars)) {
        text = text.split("{" + k + "}").join(String(v));
      }
    }
    return text;
  }

  function fmtMoney(amount) {
    const num = Math.round(Number(amount || 0));
    if (state.lang === "en") {
      return num.toLocaleString("en-US") + " VND";
    }
    return num.toLocaleString("vi-VN") + "đ";
  }

  function fmtDate(iso) {
    if (!iso) {
      return "-";
    }
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) {
      return String(iso);
    }
    return d.toLocaleString(state.lang === "en" ? "en-GB" : "vi-VN", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function haptic(kind) {
    if (!tg || !tg.HapticFeedback) {
      return;
    }
    try {
      if (kind === "success" || kind === "error" || kind === "warning") {
        tg.HapticFeedback.notificationOccurred(kind);
      } else {
        tg.HapticFeedback.impactOccurred(kind || "light");
      }
    } catch (_) {
      // Ignore unsupported client versions
    }
  }

  function showToast(message, type) {
    const container = document.getElementById("toast-container");
    if (!container) {
      return;
    }
    const cls = type === "err" ? "ma-toast ma-toast-err" : type === "ok" ? "ma-toast ma-toast-ok" : "ma-toast";
    const toast = el("div", { className: cls, text: message });
    container.appendChild(toast);
    window.setTimeout(() => {
      if (toast.parentNode) {
        toast.parentNode.removeChild(toast);
      }
    }, 3000);
  }

  async function copyText(text) {
    const clean = String(text || "");
    if (!clean) {
      return;
    }
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(clean);
      } else {
        const ta = document.createElement("textarea");
        ta.value = clean;
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.focus();
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
      }
      haptic("success");
      showToast(tr("copied"), "ok");
    } catch (_) {
      showToast("Copy failed", "err");
    }
  }

  // --- API Client ---
  async function apiFetch(path, options) {
    const opts = options || {};
    const headers = Object.assign(
      {
        "Accept": "application/json",
        "X-Telegram-Init-Data": state.initData,
      },
      opts.headers || {}
    );
    const fetchOpts = {
      method: opts.method || "GET",
      headers,
    };
    if (opts.body !== undefined) {
      headers["Content-Type"] = "application/json";
      fetchOpts.body = JSON.stringify(opts.body);
    }

    const res = await fetch(path, fetchOpts);
    let payload = null;
    try {
      payload = await res.json();
    } catch (_) {
      payload = null;
    }

    if (!res.ok) {
      const err = new Error((payload && payload.detail) || ("HTTP " + res.status));
      err.status = res.status;
      err.payload = payload;
      throw err;
    }
    return payload;
  }

  // --- State Screen Helper ---
  function showStatePanel(title, desc, opts) {
    const panel = document.getElementById("app-state-panel");
    const main = document.getElementById("app-main");
    const spinner = panel.querySelector(".ma-spinner");
    const titleEl = document.getElementById("app-state-title");
    const descEl = document.getElementById("app-state-desc");
    const retryBtn = document.getElementById("btn-retry-bootstrap");

    const o = opts || {};
    panel.hidden = false;
    main.hidden = true;
    spinner.hidden = !o.loading;
    titleEl.textContent = title;
    descEl.textContent = desc || "";
    retryBtn.textContent = tr("retry");
    retryBtn.hidden = !o.canRetry;
  }

  function showMainContent() {
    document.getElementById("app-state-panel").hidden = true;
    document.getElementById("app-main").hidden = false;
  }

  // --- Header & Navigation Render ---
  function renderHeader() {
    if (!state.data) {
      return;
    }
    const { shop_name: shopName, user, announcement_banner: banner } = state.data;
    document.title = shopName + " — Mini App";
    document.getElementById("hdr-shop-name").textContent = shopName;

    const vipPill = document.getElementById("hdr-vip-pill");
    const vip = user.vip_tier;
    if (vip) {
      const vipName = state.lang === "en" ? vip.name_en : vip.name_vi;
      const pctSuffix = vip.discount_percent > 0 ? " (-" + vip.discount_percent + "%)" : "";
      vipPill.textContent = vip.emoji + " " + vipName + pctSuffix;
      vipPill.hidden = false;
    } else {
      vipPill.hidden = true;
    }

    document.getElementById("btn-lang-toggle").textContent =
      state.lang === "en" ? "🌐 EN" : "🌐 VI";
    document.getElementById("hdr-balance").textContent = fmtMoney(user.balance);

    const checkinBtn = document.getElementById("btn-header-checkin");
    const checkinLbl = document.getElementById("hdr-checkin-label");
    if (user.checked_in_today) {
      checkinBtn.classList.add("is-done");
      checkinLbl.textContent = tr("checkin_done") + " (" + user.checkin_streak + "d)";
    } else {
      checkinBtn.classList.remove("is-done");
      checkinLbl.textContent = user.checkin_streak > 0
        ? tr("checkin_btn") + " · " + user.checkin_streak + "d"
        : tr("checkin_btn");
    }

    const bannerEl = document.getElementById("announcement-banner");
    if (banner) {
      bannerEl.textContent = "📢 " + banner;
      bannerEl.hidden = false;
    } else {
      bannerEl.hidden = true;
    }

    renderBottomNav();
  }

  function renderBottomNav() {
    const labels = {
      shop: tr("nav_shop"),
      cart: tr("nav_cart"),
      orders: tr("nav_orders"),
      profile: tr("nav_profile"),
    };
    document.querySelectorAll(".ma-nav-item").forEach((btn) => {
      const tab = btn.dataset.tab;
      const active = tab === state.activeTab;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
      const lbl = btn.querySelector("[data-i18n-nav]");
      if (lbl && labels[tab]) {
        lbl.textContent = labels[tab];
      }
    });

    const badge = document.getElementById("nav-cart-badge");
    const totalQty = state.data && state.data.cart ? Number(state.data.cart.total_qty || 0) : 0;
    if (totalQty > 0) {
      badge.textContent = totalQty > 99 ? "99+" : String(totalQty);
      badge.hidden = false;
    } else {
      badge.hidden = true;
    }
  }

  function switchTab(tab) {
    state.activeTab = tab;
    haptic("light");
    document.querySelectorAll(".ma-tab-pane").forEach((pane) => {
      pane.hidden = pane.dataset.pane !== tab;
    });
    renderBottomNav();
    if (tab === "shop") {
      renderShopTab();
    } else if (tab === "cart") {
      renderCartTab();
    } else if (tab === "orders") {
      renderOrdersTab();
      if (!state.ordersLoaded && !state.ordersLoading) {
        loadOrders();
      }
    } else if (tab === "profile") {
      renderProfileTab();
    }
  }

  // --- Filtered Products Helper ---
  function getFilteredProducts() {
    if (!state.data || !Array.isArray(state.data.products)) {
      return [];
    }
    let list = state.data.products.slice();
    if (state.selectedCategoryId !== null) {
      list = list.filter((p) => p.category_id === state.selectedCategoryId);
    }
    if (state.smartFilter === "deals") {
      list = list.filter((p) => p.discount_percent > 0);
      list.sort((a, b) => b.discount_percent - a.discount_percent || b.sold_count - a.sold_count);
    } else if (state.smartFilter === "favorites") {
      list = list.filter((p) => p.is_favorite);
    } else if (state.smartFilter === "bestsellers") {
      list.sort((a, b) => b.sold_count - a.sold_count || a.id - b.id);
    }

    const q = state.searchQuery.trim().toLowerCase();
    if (q) {
      list = list.filter((p) => {
        const hay = (p.name + " " + p.description + " " + p.category_name).toLowerCase();
        return hay.includes(q);
      });
    }
    return list;
  }

  // --- Tab 1: Shop ---
  function buildProductMedia(prod, isHero) {
    const cls = isHero ? "ma-detail-hero" : "ma-prod-media";
    const box = el("div", { className: cls });
    const safeUrl = safeHttpUrl(prod.image_url);
    const fallbackEmoji = el("span", {
      className: "ma-prod-emoji",
      text: prod.category_emoji || "📦",
    });

    if (safeUrl) {
      const img = el("img", {
        className: "ma-prod-img",
        alt: prod.name,
        loading: "lazy",
      });
      img.src = safeUrl;
      img.addEventListener("error", () => {
        if (img.parentNode) {
          img.replaceWith(fallbackEmoji);
        }
      });
      box.appendChild(img);
    } else {
      box.appendChild(fallbackEmoji);
    }
    return box;
  }

  function renderProductGridInto(container) {
    const filtered = getFilteredProducts();
    container.replaceChildren();

    if (filtered.length === 0) {
      container.appendChild(
        el("div", { className: "ma-empty-box" }, [
          el("div", { className: "ma-empty-icon", text: "🔎" }),
          el("p", { className: "ma-card-title", text: tr("shop_empty") }),
          el("button", {
            className: "ma-btn ma-btn-secondary",
            type: "button",
            text: tr("reset_filters"),
            on: {
              click: () => {
                state.searchQuery = "";
                state.smartFilter = "all";
                state.selectedCategoryId = null;
                renderShopTab();
              },
            },
          }),
        ])
      );
      return;
    }

    const grid = el("div", { className: "ma-product-grid" });
    for (const prod of filtered) {
      const media = buildProductMedia(prod, false);
      media.addEventListener("click", () => openProductSheet(prod.id, false));

      if (prod.discount_percent > 0) {
        media.appendChild(
          el("span", {
            className: "ma-badge-sale",
            text: "-" + prod.discount_percent + "%",
          })
        );
      }

      const favBtn = el("button", {
        className: "ma-fav-btn",
        type: "button",
        "aria-label": "Toggle favorite",
        text: prod.is_favorite ? "❤️" : "🤍",
        on: {
          click: (ev) => {
            ev.stopPropagation();
            handleToggleFavorite(prod.id);
          },
        },
      });
      media.appendChild(favBtn);

      const isDigital = prod.product_type === "digital_auto";
      const typeTag = el("span", {
        className: isDigital ? "ma-tag ma-tag-auto" : "ma-tag ma-tag-manual",
        text: isDigital ? tr("type_auto") : tr("type_manual"),
      });

      let stockText = tr("stock_service");
      let stockCls = "ma-tag ma-tag-stock";
      if (isDigital) {
        if (prod.available_stock > 0) {
          stockText = tr("stock_left", { n: prod.available_stock });
        } else {
          stockText = tr("stock_oos");
          stockCls = "ma-tag ma-tag-oos";
        }
      }

      const ratingEl = prod.rating_count > 0
        ? el("span", {
            className: "ma-rating",
            text: "★ " + prod.rating_avg.toFixed(1) + " (" + prod.rating_count + ")",
          })
        : el("span", { text: tr("no_reviews") });

      const priceRow = el("div", { className: "ma-price-row" }, [
        el("span", { className: "ma-price", text: fmtMoney(prod.price) }),
        prod.original_price && prod.original_price > prod.price
          ? el("span", { className: "ma-price-orig", text: fmtMoney(prod.original_price) })
          : null,
      ]);

      const actionsWrap = el("div", {
        className: prod.in_stock ? "ma-prod-actions" : "ma-prod-actions is-single",
      });

      if (prod.in_stock) {
        actionsWrap.appendChild(
          el("button", {
            className: "ma-btn ma-btn-sm ma-btn-secondary",
            type: "button",
            text: tr("add_cart"),
            on: {
              click: () => handleAddToCart(prod.id, Math.max(1, prod.min_qty)),
            },
          })
        );
        actionsWrap.appendChild(
          el("button", {
            className: "ma-btn ma-btn-sm ma-btn-primary",
            type: "button",
            text: tr("buy_now"),
            on: {
              click: () => openProductSheet(prod.id, true),
            },
          })
        );
      } else {
        actionsWrap.appendChild(
          el("button", {
            className: prod.is_restock_subscribed
              ? "ma-btn ma-btn-sm ma-btn-secondary"
              : "ma-btn ma-btn-sm ma-btn-warning",
            type: "button",
            text: prod.is_restock_subscribed ? tr("restock_done") : tr("notify_restock"),
            on: {
              click: () => handleRestockSubscribe(prod.id),
            },
          })
        );
      }

      const card = el("article", { className: "ma-prod-card" }, [
        media,
        el("div", { className: "ma-prod-body" }, [
          el("div", { className: "ma-prod-tags" }, [
            typeTag,
            el("span", { className: stockCls, text: stockText }),
          ]),
          el("h3", {
            className: "ma-prod-title",
            text: prod.name,
            on: { click: () => openProductSheet(prod.id, false) },
          }),
          el("div", { className: "ma-prod-meta" }, [
            ratingEl,
            el("span", { text: tr("sold_label", { n: prod.sold_count }) }),
          ]),
          priceRow,
          actionsWrap,
        ]),
      ]);
      grid.appendChild(card);
    }
    container.appendChild(grid);
  }

  function renderShopTab() {
    if (!state.data) {
      return;
    }
    const pane = document.getElementById("tab-shop");
    const gridHost = el("div", { id: "shop-grid-host" });

    // Search Bar
    const clearBtn = el("button", {
      className: "ma-search-clear",
      type: "button",
      "aria-label": "Clear search",
      text: "✕",
      hidden: !state.searchQuery,
      on: {
        click: () => {
          state.searchQuery = "";
          searchInput.value = "";
          clearBtn.hidden = true;
          renderProductGridInto(gridHost);
          searchInput.focus();
        },
      },
    });
    const searchInput = el("input", {
      className: "ma-search-input",
      type: "search",
      placeholder: tr("search_placeholder"),
      value: state.searchQuery,
      on: {
        input: (ev) => {
          state.searchQuery = ev.target.value;
          clearBtn.hidden = !state.searchQuery;
          renderProductGridInto(gridHost);
        },
      },
    });
    const searchWrap = el("div", { className: "ma-search-wrap" }, [
      el("span", { className: "ma-search-icon", text: "🔎" }),
      searchInput,
      clearBtn,
    ]);

    // Smart Filter Row
    const smartFilters = [
      { key: "all", label: tr("filter_all") },
      { key: "bestsellers", label: tr("filter_bestsellers") },
      { key: "deals", label: tr("filter_deals") },
      { key: "favorites", label: tr("filter_favorites") },
    ];
    const smartRow = el("div", { className: "ma-pills-row" });
    for (const sf of smartFilters) {
      smartRow.appendChild(
        el("button", {
          className: "ma-pill" + (state.smartFilter === sf.key ? " is-active" : ""),
          type: "button",
          text: sf.label,
          on: {
            click: () => {
              state.smartFilter = sf.key;
              haptic("light");
              renderShopTab();
            },
          },
        })
      );
    }

    // Category Row
    const catRow = el("div", { className: "ma-pills-row" });
    catRow.appendChild(
      el("button", {
        className: "ma-pill" + (state.selectedCategoryId === null ? " is-active" : ""),
        type: "button",
        text: tr("cat_all"),
        on: {
          click: () => {
            state.selectedCategoryId = null;
            haptic("light");
            renderShopTab();
          },
        },
      })
    );
    for (const cat of state.data.categories) {
      catRow.appendChild(
        el("button", {
          className: "ma-pill" + (state.selectedCategoryId === cat.id ? " is-active" : ""),
          type: "button",
          on: {
            click: () => {
              state.selectedCategoryId = cat.id;
              haptic("light");
              renderShopTab();
            },
          },
        }, [
          cat.emoji + " " + cat.name,
          el("span", { className: "ma-pill-count", text: "(" + cat.product_count + ")" }),
        ])
      );
    }

    renderProductGridInto(gridHost);
    pane.replaceChildren(searchWrap, smartRow, catRow, gridHost);
  }

  // --- Product Detail & Quick Buy Bottom Sheet ---
  function findProduct(productId) {
    if (!state.data || !Array.isArray(state.data.products)) {
      return null;
    }
    return state.data.products.find((p) => p.id === productId) || null;
  }

  function openProductSheet(productId, quickMode) {
    const prod = findProduct(productId);
    if (!prod) {
      return;
    }
    haptic("light");
    state.sheetProductId = productId;
    state.sheetQty = Math.max(1, prod.min_qty);
    state.sheetQuickMode = Boolean(quickMode && prod.in_stock);
    state.sheetCouponCode = "";
    state.sheetCouponPreview = null;
    state.sheetCustomerNote = "";
    renderProductSheet();
    document.getElementById("sheet-overlay").hidden = false;
  }

  function closeProductSheet() {
    document.getElementById("sheet-overlay").hidden = true;
    state.sheetProductId = null;
  }

  function renderProductSheet() {
    const prod = findProduct(state.sheetProductId);
    if (!prod || !state.data) {
      closeProductSheet();
      return;
    }

    document.getElementById("sheet-title").textContent = prod.name;
    const body = document.getElementById("sheet-body");
    body.replaceChildren();

    const isDigital = prod.product_type === "digital_auto";
    const maxAllowed = isDigital
      ? Math.max(prod.min_qty, Math.min(prod.max_qty, prod.available_stock))
      : prod.max_qty;

    if (!state.sheetQuickMode) {
      body.appendChild(buildProductMedia(prod, true));

      const tagsRow = el("div", { className: "ma-prod-tags" }, [
        el("span", {
          className: isDigital ? "ma-tag ma-tag-auto" : "ma-tag ma-tag-manual",
          text: isDigital ? tr("type_auto") : tr("type_manual"),
        }),
        el("span", {
          className: prod.in_stock ? "ma-tag ma-tag-stock" : "ma-tag ma-tag-oos",
          text: isDigital
            ? (prod.available_stock > 0 ? tr("stock_left", { n: prod.available_stock }) : tr("stock_oos"))
            : tr("stock_service"),
        }),
        el("span", {
          className: "ma-muted",
          text: prod.category_emoji + " " + prod.category_name,
        }),
      ]);
      body.appendChild(tagsRow);

      const priceRow = el("div", { className: "ma-price-row" }, [
        el("span", { className: "ma-price", text: fmtMoney(prod.price) }),
        prod.original_price && prod.original_price > prod.price
          ? el("span", { className: "ma-price-orig", text: fmtMoney(prod.original_price) })
          : null,
        prod.discount_percent > 0
          ? el("span", { className: "ma-tag ma-tag-oos", text: "-" + prod.discount_percent + "%" })
          : null,
      ]);
      body.appendChild(priceRow);

      const metaRow = el("div", { className: "ma-prod-meta" }, [
        prod.rating_count > 0
          ? el("span", {
              className: "ma-rating",
              text: "★ " + prod.rating_avg.toFixed(1) + " (" + prod.rating_count + ")",
            })
          : el("span", { text: tr("no_reviews") }),
        el("span", { text: tr("sold_label", { n: prod.sold_count }) }),
      ]);
      body.appendChild(metaRow);

      if (prod.description) {
        body.appendChild(el("p", { className: "ma-detail-desc", text: prod.description }));
      }
      if (prod.warranty_note) {
        body.appendChild(
          el("div", { className: "ma-alert-box ma-alert-ok" }, [
            el("strong", { text: tr("detail_warranty") + ": " }),
            prod.warranty_note,
          ])
        );
      }
      if (!isDigital && prod.input_prompt) {
        body.appendChild(
          el("div", { className: "ma-note-prompt-list" }, [
            el("strong", { text: tr("detail_input_prompt") }),
            el("span", { text: prod.input_prompt }),
          ])
        );
      }

      if (prod.in_stock) {
        const qtyRow = el("div", { className: "ma-card-head" }, [
          el("span", { className: "ma-card-title", text: tr("detail_qty") }),
          el("div", { className: "ma-stepper" }, [
            el("button", {
              className: "ma-stepper-btn",
              type: "button",
              text: "−",
              disabled: state.sheetQty <= prod.min_qty,
              on: {
                click: () => {
                  state.sheetQty = Math.max(prod.min_qty, state.sheetQty - 1);
                  renderProductSheet();
                },
              },
            }),
            el("span", { className: "ma-stepper-val", text: String(state.sheetQty) }),
            el("button", {
              className: "ma-stepper-btn",
              type: "button",
              text: "+",
              disabled: state.sheetQty >= maxAllowed,
              on: {
                click: () => {
                  state.sheetQty = Math.min(maxAllowed, state.sheetQty + 1);
                  renderProductSheet();
                },
              },
            }),
          ]),
        ]);
        body.appendChild(qtyRow);
      }

      // Action bar
      const favToggleBtn = el("button", {
        className: "ma-btn ma-btn-secondary",
        type: "button",
        text: prod.is_favorite ? "❤️" : "🤍",
        "aria-label": "Toggle favorite",
        on: {
          click: async () => {
            await handleToggleFavorite(prod.id);
            renderProductSheet();
          },
        },
      });

      if (prod.in_stock) {
        body.appendChild(
          el("div", { className: "ma-field-row" }, [
            favToggleBtn,
            el("button", {
              className: "ma-btn ma-btn-secondary",
              type: "button",
              style: { flex: "1" },
              text: tr("add_cart_full"),
              on: {
                click: async () => {
                  const ok = await handleAddToCart(prod.id, state.sheetQty);
                  if (ok) {
                    closeProductSheet();
                  }
                },
              },
            }),
            el("button", {
              className: "ma-btn ma-btn-primary",
              type: "button",
              style: { flex: "1" },
              text: tr("buy_now_full"),
              on: {
                click: () => {
                  state.sheetQuickMode = true;
                  renderProductSheet();
                },
              },
            }),
          ])
        );
      } else {
        body.appendChild(
          el("div", { className: "ma-field-row" }, [
            favToggleBtn,
            el("button", {
              className: prod.is_restock_subscribed
                ? "ma-btn ma-btn-secondary"
                : "ma-btn ma-btn-warning",
              type: "button",
              style: { flex: "1" },
              text: prod.is_restock_subscribed ? tr("restock_done") : tr("notify_restock"),
              on: {
                click: async () => {
                  await handleRestockSubscribe(prod.id);
                  renderProductSheet();
                },
              },
            }),
          ])
        );
      }
      return;
    }

    // Quick Checkout mode inside sheet
    const subtotal = prod.price * state.sheetQty;
    const vip = state.data.user.vip_tier;
    const vipDiscount = Math.floor((subtotal * (vip ? vip.discount_percent : 0)) / 100);
    const couponDiscount = state.sheetCouponPreview ? state.sheetCouponPreview.coupon_discount : 0;
    const totalDiscount = Math.min(subtotal, vipDiscount + couponDiscount);
    const totalDue = Math.max(0, subtotal - totalDiscount);
    const missing = Math.max(0, totalDue - state.data.user.balance);

    body.appendChild(
      el("div", { className: "ma-card" }, [
        el("div", { className: "ma-card-head" }, [
          el("span", { className: "ma-card-title", text: tr("detail_quick_checkout") }),
          el("button", {
            className: "ma-btn ma-btn-sm ma-btn-secondary",
            type: "button",
            text: tr("detail_back"),
            on: {
              click: () => {
                state.sheetQuickMode = false;
                renderProductSheet();
              },
            },
          }),
        ]),
        el("div", { className: "ma-card-head" }, [
          el("span", { text: prod.name + " ×" + state.sheetQty }),
          el("div", { className: "ma-stepper" }, [
            el("button", {
              className: "ma-stepper-btn",
              type: "button",
              text: "−",
              disabled: state.sheetQty <= prod.min_qty,
              on: {
                click: () => {
                  state.sheetQty = Math.max(prod.min_qty, state.sheetQty - 1);
                  state.sheetCouponPreview = null;
                  renderProductSheet();
                },
              },
            }),
            el("span", { className: "ma-stepper-val", text: String(state.sheetQty) }),
            el("button", {
              className: "ma-stepper-btn",
              type: "button",
              text: "+",
              disabled: state.sheetQty >= maxAllowed,
              on: {
                click: () => {
                  state.sheetQty = Math.min(maxAllowed, state.sheetQty + 1);
                  state.sheetCouponPreview = null;
                  renderProductSheet();
                },
              },
            }),
          ]),
        ]),
      ])
    );

    // Coupon input
    const couponInput = el("input", {
      className: "ma-input",
      type: "text",
      placeholder: tr("coupon_placeholder"),
      value: state.sheetCouponCode,
      on: {
        input: (ev) => {
          state.sheetCouponCode = ev.target.value;
        },
      },
    });
    body.appendChild(
      el("div", { className: "ma-field-row" }, [
        couponInput,
        el("button", {
          className: "ma-btn ma-btn-secondary",
          type: "button",
          text: state.sheetCouponPreview ? tr("coupon_remove") : tr("coupon_apply"),
          on: {
            click: async () => {
              if (state.sheetCouponPreview) {
                state.sheetCouponPreview = null;
                state.sheetCouponCode = "";
                renderProductSheet();
                return;
              }
              const code = state.sheetCouponCode.trim();
              if (!code) {
                return;
              }
              try {
                const res = await apiFetch("/api/miniapp/coupon/preview", {
                  method: "POST",
                  body: {
                    coupon_code: code,
                    quick_item: { product_id: prod.id, quantity: state.sheetQty },
                  },
                });
                state.sheetCouponPreview = res;
                state.sheetCouponCode = res.code;
                haptic("success");
                showToast(tr("coupon_applied", { code: res.code, amt: fmtMoney(res.coupon_discount) }), "ok");
                renderProductSheet();
              } catch (err) {
                haptic("error");
                showToast(err.message, "err");
              }
            },
          },
        }),
      ])
    );

    // Customer Note if manual service
    if (!isDigital) {
      body.appendChild(
        el("div", { className: "ma-card" }, [
          el("span", { className: "ma-card-title", text: tr("note_label") }),
          prod.input_prompt
            ? el("div", { className: "ma-note-prompt-list" }, [prod.input_prompt])
            : null,
          el("textarea", {
            className: "ma-textarea",
            placeholder: tr("note_placeholder"),
            value: state.sheetCustomerNote,
            on: {
              input: (ev) => {
                state.sheetCustomerNote = ev.target.value;
              },
            },
          }),
        ])
      );
    }

    // Price Breakdown
    const vipName = vip ? (state.lang === "en" ? vip.name_en : vip.name_vi) : "";
    const summaryRows = [
      el("div", { className: "ma-summary-row" }, [
        el("span", { text: tr("subtotal") }),
        el("span", { className: "ma-summary-val", text: fmtMoney(subtotal) }),
      ]),
    ];
    if (vipDiscount > 0) {
      summaryRows.push(
        el("div", { className: "ma-summary-row is-discount" }, [
          el("span", { text: tr("vip_discount", { tier: vipName, pct: vip.discount_percent }) }),
          el("span", { className: "ma-summary-val", text: "-" + fmtMoney(vipDiscount) }),
        ])
      );
    }
    if (couponDiscount > 0 && state.sheetCouponPreview) {
      summaryRows.push(
        el("div", { className: "ma-summary-row is-discount" }, [
          el("span", { text: tr("coupon_discount", { code: state.sheetCouponPreview.code }) }),
          el("span", { className: "ma-summary-val", text: "-" + fmtMoney(couponDiscount) }),
        ])
      );
    }
    summaryRows.push(
      el("div", { className: "ma-summary-row is-total" }, [
        el("span", { text: tr("total_due") }),
        el("span", { className: "ma-summary-val", text: fmtMoney(totalDue) }),
      ]),
      el("div", { className: "ma-summary-row" }, [
        el("span", { text: tr("wallet_balance") }),
        el("span", { className: "ma-summary-val", text: fmtMoney(state.data.user.balance) }),
      ])
    );
    body.appendChild(el("div", { className: "ma-summary-list" }, summaryRows));

    if (missing > 0) {
      body.appendChild(
        el("div", { className: "ma-alert-box ma-alert-warn" }, [
          tr("shortfall_msg", { amt: fmtMoney(missing) }),
        ])
      );
      body.appendChild(
        el("button", {
          className: "ma-btn ma-btn-warning ma-btn-block",
          type: "button",
          text: tr("topup_now"),
          on: {
            click: () => {
              state.depositAmount = String(Math.max(missing, state.data.min_deposit_amount));
              closeProductSheet();
              switchTab("profile");
            },
          },
        })
      );
    } else {
      body.appendChild(
        el("button", {
          className: "ma-btn ma-btn-success ma-btn-block",
          type: "button",
          disabled: state.busy,
          text: state.busy ? tr("processing") : tr("detail_confirm_pay"),
          on: {
            click: async () => {
              await handleCheckout({
                coupon_code: state.sheetCouponCode.trim() || null,
                customer_note: state.sheetCustomerNote.trim() || null,
                quick_item: { product_id: prod.id, quantity: state.sheetQty },
              });
            },
          },
        })
      );
    }
  }

  // --- Tab 2: Cart ---
  function renderCartTab() {
    if (!state.data) {
      return;
    }
    const pane = document.getElementById("tab-cart");
    pane.replaceChildren();

    const cart = state.data.cart;
    if (!cart || !cart.items || cart.items.length === 0) {
      pane.appendChild(
        el("div", { className: "ma-empty-box" }, [
          el("div", { className: "ma-empty-icon", text: "🛒" }),
          el("h2", { className: "ma-card-title", text: tr("cart_empty_title") }),
          el("p", { className: "ma-muted", text: tr("cart_empty_desc") }),
          el("button", {
            className: "ma-btn ma-btn-primary",
            type: "button",
            text: tr("cart_go_shop"),
            on: { click: () => switchTab("shop") },
          }),
        ])
      );
      return;
    }

    // Items card
    const itemsCard = el("div", { className: "ma-card" }, [
      el("div", { className: "ma-card-head" }, [
        el("h2", { className: "ma-card-title", text: tr("cart_title", { n: cart.total_qty }) }),
        el("button", {
          className: "ma-btn ma-btn-sm ma-btn-danger-ghost",
          type: "button",
          text: tr("cart_clear"),
          on: { click: handleClearCart },
        }),
      ]),
    ]);

    for (const line of cart.items) {
      const isDigital = line.product_type === "digital_auto";
      const stockIssue = isDigital && line.quantity > line.available_stock;
      const lineNode = el("div", { className: "ma-cart-line" }, [
        el("div", { className: "ma-cart-line-top" }, [
          el("div", {}, [
            el("div", { className: "ma-cart-line-name", text: line.name }),
            el("span", {
              className: "ma-muted",
              text: fmtMoney(line.price) + " / " + (isDigital ? tr("type_auto") : tr("type_manual")),
            }),
          ]),
          el("span", { className: "ma-price", text: fmtMoney(line.line_total) }),
        ]),
        stockIssue
          ? el("div", {
              className: "ma-alert-box ma-alert-danger",
              text: tr("cart_stock_warn", { n: line.available_stock }),
            })
          : null,
        el("div", { className: "ma-cart-line-bottom" }, [
          el("span", {
            className: "ma-muted",
            text: isDigital ? tr("stock_left", { n: line.available_stock }) : tr("stock_service"),
          }),
          el("div", { className: "ma-stepper" }, [
            el("button", {
              className: "ma-stepper-btn",
              type: "button",
              text: "−",
              on: { click: () => handleUpdateCart(line.product_id, -1) },
            }),
            el("span", { className: "ma-stepper-val", text: String(line.quantity) }),
            el("button", {
              className: "ma-stepper-btn",
              type: "button",
              text: "+",
              on: { click: () => handleUpdateCart(line.product_id, 1) },
            }),
          ]),
        ]),
      ]);
      itemsCard.appendChild(lineNode);
    }
    pane.appendChild(itemsCard);

    // Coupon Card
    const couponInput = el("input", {
      className: "ma-input",
      type: "text",
      placeholder: tr("coupon_placeholder"),
      value: state.couponCode,
      on: {
        input: (ev) => {
          state.couponCode = ev.target.value;
        },
      },
    });
    const couponCard = el("div", { className: "ma-card" }, [
      el("span", { className: "ma-card-title", text: tr("coupon_label") }),
      el("div", { className: "ma-field-row" }, [
        couponInput,
        el("button", {
          className: "ma-btn ma-btn-secondary",
          type: "button",
          text: state.couponPreview ? tr("coupon_remove") : tr("coupon_apply"),
          on: {
            click: async () => {
              if (state.couponPreview) {
                state.couponPreview = null;
                state.couponCode = "";
                renderCartTab();
                return;
              }
              const code = state.couponCode.trim();
              if (!code) {
                return;
              }
              try {
                const res = await apiFetch("/api/miniapp/coupon/preview", {
                  method: "POST",
                  body: { coupon_code: code },
                });
                state.couponPreview = res;
                state.couponCode = res.code;
                haptic("success");
                showToast(tr("coupon_applied", { code: res.code, amt: fmtMoney(res.coupon_discount) }), "ok");
                renderCartTab();
              } catch (err) {
                haptic("error");
                showToast(err.message, "err");
              }
            },
          },
        }),
      ]),
      state.couponPreview
        ? el("div", {
            className: "ma-alert-box ma-alert-ok",
            text: tr("coupon_applied", {
              code: state.couponPreview.code,
              amt: fmtMoney(state.couponPreview.coupon_discount),
            }),
          })
        : null,
    ]);
    pane.appendChild(couponCard);

    // Auto-shown Customer Note Box for manual_service items
    if (cart.needs_customer_note) {
      const promptList = el("div", { className: "ma-note-prompt-list" });
      for (const promptText of cart.input_prompts || []) {
        promptList.appendChild(el("div", { text: "• " + promptText }));
      }
      pane.appendChild(
        el("div", { className: "ma-card" }, [
          el("span", { className: "ma-card-title", text: tr("note_label") }),
          cart.input_prompts && cart.input_prompts.length > 0 ? promptList : null,
          el("textarea", {
            className: "ma-textarea",
            placeholder: tr("note_placeholder"),
            value: state.customerNote,
            on: {
              input: (ev) => {
                state.customerNote = ev.target.value;
              },
            },
          }),
        ])
      );
    }

    // Checkout Summary Card
    const subtotal = Number(cart.subtotal || 0);
    const vipDiscount = Number(cart.vip_discount_preview || 0);
    const couponDiscount =
      state.couponPreview && state.couponPreview.subtotal === subtotal
        ? Number(state.couponPreview.coupon_discount || 0)
        : 0;
    const totalDiscount = Math.min(subtotal, vipDiscount + couponDiscount);
    const finalTotal = Math.max(0, subtotal - totalDiscount);
    const balance = Number(state.data.user.balance || 0);
    const missing = Math.max(0, finalTotal - balance);
    const vip = state.data.user.vip_tier;
    const vipName = vip ? (state.lang === "en" ? vip.name_en : vip.name_vi) : "";

    const rows = [
      el("div", { className: "ma-summary-row" }, [
        el("span", { text: tr("subtotal") }),
        el("span", { className: "ma-summary-val", text: fmtMoney(subtotal) }),
      ]),
    ];
    if (vipDiscount > 0 && vip) {
      rows.push(
        el("div", { className: "ma-summary-row is-discount" }, [
          el("span", { text: tr("vip_discount", { tier: vipName, pct: vip.discount_percent }) }),
          el("span", { className: "ma-summary-val", text: "-" + fmtMoney(vipDiscount) }),
        ])
      );
    }
    if (couponDiscount > 0 && state.couponPreview) {
      rows.push(
        el("div", { className: "ma-summary-row is-discount" }, [
          el("span", { text: tr("coupon_discount", { code: state.couponPreview.code }) }),
          el("span", { className: "ma-summary-val", text: "-" + fmtMoney(couponDiscount) }),
        ])
      );
    }
    rows.push(
      el("div", { className: "ma-summary-row is-total" }, [
        el("span", { text: tr("total_due") }),
        el("span", { className: "ma-summary-val", text: fmtMoney(finalTotal) }),
      ]),
      el("div", { className: "ma-summary-row" }, [
        el("span", { text: tr("wallet_balance") }),
        el("span", { className: "ma-summary-val", text: fmtMoney(balance) }),
      ])
    );

    const summaryCard = el("div", { className: "ma-card" }, [
      el("div", { className: "ma-summary-list" }, rows),
    ]);

    if (missing > 0) {
      summaryCard.appendChild(
        el("div", {
          className: "ma-alert-box ma-alert-warn",
          text: tr("shortfall_msg", { amt: fmtMoney(missing) }),
        })
      );
      summaryCard.appendChild(
        el("button", {
          className: "ma-btn ma-btn-warning ma-btn-block",
          type: "button",
          text: tr("topup_now"),
          on: {
            click: () => {
              state.depositAmount = String(Math.max(missing, state.data.min_deposit_amount));
              switchTab("profile");
            },
          },
        })
      );
    }

    summaryCard.appendChild(
      el("button", {
        className: "ma-btn ma-btn-success ma-btn-block",
        type: "button",
        disabled: state.busy || missing > 0 || Boolean(cart.has_stock_issue),
        text: state.busy ? tr("processing") : tr("checkout_btn"),
        on: {
          click: () =>
            handleCheckout({
              coupon_code: state.couponCode.trim() || null,
              customer_note: state.customerNote.trim() || null,
            }),
        },
      })
    );
    pane.appendChild(summaryCard);
  }

  // --- Delivery Success Modal ---
  function openDeliveryModal(order) {
    document.getElementById("delivery-title").textContent = tr("delivery_title");
    const body = document.getElementById("delivery-body");
    body.replaceChildren();

    body.appendChild(
      el("div", { className: "ma-summary-list" }, [
        el("div", { className: "ma-summary-row" }, [
          el("span", { text: tr("delivery_order_code") }),
          el("span", { className: "ma-copy-code", text: order.order_code }),
        ]),
        el("div", { className: "ma-summary-row" }, [
          el("span", { text: tr("delivery_paid") }),
          el("span", { className: "ma-summary-val", text: fmtMoney(order.total_amount) }),
        ]),
        el("div", { className: "ma-summary-row" }, [
          el("span", { text: tr("delivery_balance") }),
          el("span", { className: "ma-summary-val", text: fmtMoney(order.remaining_balance) }),
        ]),
      ])
    );

    const digitalItems = (order.items || []).filter((it) => Boolean(it.delivered_payload));
    const hasManual = (order.items || []).some((it) => it.product_type === "manual_service");

    if (digitalItems.length > 0) {
      body.appendChild(el("h3", { className: "ma-card-title", text: tr("delivery_keys_title") }));
      for (const item of digitalItems) {
        body.appendChild(
          el("div", { className: "ma-payload-box" }, [
            el("div", { className: "ma-payload-head" }, [
              el("span", { text: item.product_name + " ×" + item.quantity }),
              el("button", {
                className: "ma-btn ma-btn-sm ma-btn-secondary",
                type: "button",
                text: tr("copy"),
                on: { click: () => copyText(item.delivered_payload) },
              }),
            ]),
            el("pre", { className: "ma-code-pre", text: item.delivered_payload }),
          ])
        );
      }

      if (digitalItems.length > 1) {
        const allText = digitalItems
          .map((it) => "=== " + it.product_name + " ===\n" + it.delivered_payload)
          .join("\n\n");
        body.appendChild(
          el("button", {
            className: "ma-btn ma-btn-primary ma-btn-block",
            type: "button",
            text: tr("copy_all"),
            on: { click: () => copyText(allText) },
          })
        );
      }
    }

    if (hasManual) {
      body.appendChild(
        el("div", {
          className: "ma-alert-box ma-alert-warn",
          text: tr("delivery_manual_notice"),
        })
      );
    }

    body.appendChild(
      el("div", { className: "ma-field-row" }, [
        el("button", {
          className: "ma-btn ma-btn-secondary",
          type: "button",
          style: { flex: "1" },
          text: tr("view_orders"),
          on: {
            click: () => {
              closeDeliveryModal();
              switchTab("orders");
              loadOrders();
            },
          },
        }),
        el("button", {
          className: "ma-btn ma-btn-primary",
          type: "button",
          style: { flex: "1" },
          text: tr("continue_shop"),
          on: {
            click: () => {
              closeDeliveryModal();
              switchTab("shop");
            },
          },
        }),
      ])
    );

    document.getElementById("delivery-overlay").hidden = false;
  }

  function closeDeliveryModal() {
    document.getElementById("delivery-overlay").hidden = true;
  }

  // --- Tab 3: Orders ---
  async function loadOrders() {
    state.ordersLoading = true;
    renderOrdersTab();
    try {
      const res = await apiFetch("/api/miniapp/orders");
      state.orders = Array.isArray(res.orders) ? res.orders : [];
      state.ordersLoaded = true;
    } catch (err) {
      showToast(err.message, "err");
    } finally {
      state.ordersLoading = false;
      renderOrdersTab();
    }
  }

  function statusLabel(status) {
    const key = "status_" + status;
    return tr(key);
  }

  function renderOrdersTab() {
    const pane = document.getElementById("tab-orders");
    pane.replaceChildren();

    pane.appendChild(
      el("div", { className: "ma-card-head" }, [
        el("h2", { className: "ma-card-title", text: tr("orders_title") }),
        el("button", {
          className: "ma-btn ma-btn-sm ma-btn-secondary",
          type: "button",
          disabled: state.ordersLoading,
          text: tr("orders_refresh"),
          on: { click: loadOrders },
        }),
      ])
    );

    if (state.ordersLoading && !state.ordersLoaded) {
      pane.appendChild(
        el("div", { className: "ma-empty-box" }, [
          el("div", { className: "ma-spinner" }),
        ])
      );
      return;
    }

    if (!state.orders || state.orders.length === 0) {
      pane.appendChild(
        el("div", { className: "ma-empty-box" }, [
          el("div", { className: "ma-empty-icon", text: "📦" }),
          el("h3", { className: "ma-card-title", text: tr("orders_empty_title") }),
          el("p", { className: "ma-muted", text: tr("orders_empty_desc") }),
        ])
      );
      return;
    }

    for (const order of state.orders) {
      const statusCls = "ma-status-badge ma-status-" + String(order.status || "pending");
      const card = el("article", { className: "ma-order-card" }, [
        el("div", { className: "ma-card-head" }, [
          el("span", { className: "ma-copy-code", text: order.order_code }),
          el("span", { className: statusCls, text: statusLabel(order.status) }),
        ]),
        el("div", { className: "ma-card-head" }, [
          el("span", { className: "ma-muted", text: fmtDate(order.created_at) }),
          el("span", { className: "ma-price", text: fmtMoney(order.total_amount) }),
        ]),
      ]);

      for (const it of order.items || []) {
        card.appendChild(
          el("div", { className: "ma-summary-row" }, [
            el("span", { text: "• " + it.product_name + " ×" + it.quantity }),
            el("span", { className: "ma-summary-val", text: fmtMoney(it.line_total) }),
          ])
        );
        if (it.delivered_payload) {
          card.appendChild(
            el("div", { className: "ma-payload-box" }, [
              el("div", { className: "ma-payload-head" }, [
                el("span", { text: it.product_name }),
                el("button", {
                  className: "ma-btn ma-btn-sm ma-btn-secondary",
                  type: "button",
                  text: tr("copy"),
                  on: { click: () => copyText(it.delivered_payload) },
                }),
              ]),
              el("pre", { className: "ma-code-pre", text: it.delivered_payload }),
            ])
          );
        }
      }

      if (order.customer_note) {
        card.appendChild(
          el("div", { className: "ma-muted", text: tr("order_note_yours") + ": " + order.customer_note })
        );
      }
      if (order.delivery_note) {
        card.appendChild(
          el("div", { className: "ma-payload-box" }, [
            el("div", { className: "ma-payload-head" }, [
              el("span", { text: tr("order_note_admin") }),
              el("button", {
                className: "ma-btn ma-btn-sm ma-btn-secondary",
                type: "button",
                text: tr("copy"),
                on: { click: () => copyText(order.delivery_note) },
              }),
            ]),
            el("pre", { className: "ma-code-pre", text: order.delivery_note }),
          ])
        );
      }

      pane.appendChild(card);
    }
  }

  // --- Tab 4: Profile & Wallet ---
  function renderProfileTab() {
    if (!state.data) {
      return;
    }
    const pane = document.getElementById("tab-profile");
    pane.replaceChildren();

    const { user, bank_configured: bankConfigured, min_deposit_amount: minDep, points_config: ptsCfg, support_username: supportUser } = state.data;
    const vip = user.vip_tier;
    const vipName = vip ? (state.lang === "en" ? vip.name_en : vip.name_vi) : "";
    const initials = (user.full_name || "U").trim().slice(0, 2).toUpperCase();

    // VIP Progress calculation
    let progressPct = 100;
    let progressNote = tr("vip_progress_max");
    if (vip && vip.next_tier_min_spent) {
      const span = Math.max(1, vip.next_tier_min_spent - vip.min_spent);
      const done = Math.max(0, user.total_spent - vip.min_spent);
      progressPct = Math.min(100, Math.round((done * 100) / span));
      const remain = Math.max(0, vip.next_tier_min_spent - user.total_spent);
      progressNote = tr("vip_progress_next", { amt: fmtMoney(remain) });
    }

    // Hero Card
    const hero = el("section", { className: "ma-hero-card" }, [
      el("div", { className: "ma-profile-top" }, [
        el("div", { className: "ma-avatar", text: initials }),
        el("div", { style: { minWidth: "0", flex: "1" } }, [
          el("h2", { className: "ma-card-title", text: user.full_name }),
          el("p", {
            className: "ma-muted",
            text: (user.username ? "@" + user.username + " · " : "") + "ID #" + user.id,
          }),
          vip
            ? el("span", {
                className: "ma-vip-pill",
                text: vip.emoji + " " + vipName + (vip.discount_percent > 0 ? " (-" + vip.discount_percent + "%)" : ""),
              })
            : null,
        ]),
      ]),
      el("div", { className: "ma-stat-grid" }, [
        el("div", { className: "ma-stat-tile" }, [
          el("span", { className: "ma-stat-label", text: tr("profile_balance") }),
          el("span", { className: "ma-stat-value", text: fmtMoney(user.balance) }),
        ]),
        el("div", { className: "ma-stat-tile" }, [
          el("span", { className: "ma-stat-label", text: tr("profile_points") }),
          el("span", { className: "ma-stat-value", text: String(user.points) }),
        ]),
        el("div", { className: "ma-stat-tile" }, [
          el("span", { className: "ma-stat-label", text: tr("profile_spent") }),
          el("span", { className: "ma-stat-value", text: fmtMoney(user.total_spent) }),
        ]),
      ]),
      el("div", { style: { display: "flex", flexDirection: "column", gap: "6px" } }, [
        el("div", { className: "ma-progress-track" }, [
          el("div", { className: "ma-progress-fill", style: { width: progressPct + "%" } }),
        ]),
        el("span", { className: "ma-muted", text: progressNote }),
      ]),
    ]);
    pane.appendChild(hero);

    // VietQR Top-Up Card
    const topupCard = el("section", { className: "ma-card" }, [
      el("h3", { className: "ma-card-title", text: tr("topup_title") }),
      el("p", { className: "ma-muted", text: tr("topup_min_hint", { amt: fmtMoney(minDep) }) }),
    ]);

    if (!bankConfigured) {
      topupCard.appendChild(
        el("div", { className: "ma-alert-box ma-alert-warn", text: tr("topup_no_bank") })
      );
    } else {
      const presets = [20000, 50000, 100000, 200000, 500000, 1000000];
      const presetsGrid = el("div", { className: "ma-presets-grid" });
      for (const amt of presets) {
        presetsGrid.appendChild(
          el("button", {
            className: "ma-preset-btn" + (String(amt) === String(state.depositAmount) ? " is-selected" : ""),
            type: "button",
            text: fmtMoney(amt),
            on: {
              click: () => {
                state.depositAmount = String(amt);
                renderProfileTab();
              },
            },
          })
        );
      }
      topupCard.appendChild(presetsGrid);

      const amtInput = el("input", {
        className: "ma-input",
        type: "number",
        inputMode: "numeric",
        placeholder: tr("topup_amount_ph"),
        value: state.depositAmount,
        on: {
          input: (ev) => {
            state.depositAmount = ev.target.value;
          },
        },
      });
      topupCard.appendChild(
        el("div", { className: "ma-field-row" }, [
          amtInput,
          el("button", {
            className: "ma-btn ma-btn-primary",
            type: "button",
            disabled: state.busy,
            text: tr("topup_create_btn"),
            on: { click: handleCreateDeposit },
          }),
        ])
      );

      if (state.activeDeposit) {
        const dep = state.activeDeposit;
        const qrBox = el("div", { className: "ma-qr-box" });
        const safeQr = safeHttpUrl(dep.qr_url);
        if (safeQr) {
          const qrImg = el("img", {
            className: "ma-qr-img",
            alt: "VietQR " + dep.deposit_code,
          });
          qrImg.src = safeQr;
          qrBox.appendChild(qrImg);
        }

        qrBox.appendChild(
          el("div", { className: "ma-copy-row" }, [
            el("div", { className: "ma-copy-meta" }, [
              el("span", { className: "ma-muted", text: tr("topup_bank") + ": " + dep.bank_id + " · " + dep.account_name }),
              el("span", { className: "ma-copy-code", text: dep.account_no }),
            ]),
            el("button", {
              className: "ma-btn ma-btn-sm ma-btn-secondary",
              type: "button",
              text: tr("copy"),
              on: { click: () => copyText(dep.account_no) },
            }),
          ])
        );

        qrBox.appendChild(
          el("div", { className: "ma-copy-row" }, [
            el("div", { className: "ma-copy-meta" }, [
              el("span", { className: "ma-muted", text: tr("topup_memo") }),
              el("span", { className: "ma-copy-code", text: dep.deposit_code }),
            ]),
            el("button", {
              className: "ma-btn ma-btn-sm ma-btn-primary",
              type: "button",
              text: tr("copy"),
              on: { click: () => copyText(dep.deposit_code) },
            }),
          ])
        );

        qrBox.appendChild(
          el("div", { className: "ma-summary-row", style: { width: "100%" } }, [
            el("span", { text: tr("topup_amount") }),
            el("span", { className: "ma-price", text: fmtMoney(dep.amount) }),
          ])
        );
        qrBox.appendChild(el("p", { className: "ma-muted", text: tr("topup_auto_note") }));
        qrBox.appendChild(
          el("button", {
            className: "ma-btn ma-btn-secondary ma-btn-block",
            type: "button",
            text: tr("topup_refresh_bal"),
            on: {
              click: async () => {
                await loadBootstrap(true);
                showToast(tr("balance_refreshed"), "ok");
              },
            },
          })
        );
        topupCard.appendChild(qrBox);
      }
    }
    pane.appendChild(topupCard);

    // Check-in & Reward Points Card
    const ptsRate = ptsCfg ? Number(ptsCfg.point_to_vnd_rate || 1000) : 1000;
    const minPts = ptsCfg ? Number(ptsCfg.min_redeem_points || 10) : 10;
    const redeemVal = user.points * ptsRate;

    const ptsCard = el("section", { className: "ma-card" }, [
      el("div", { className: "ma-card-head" }, [
        el("h3", { className: "ma-card-title", text: tr("points_title") }),
        el("span", { className: "ma-muted", text: tr("checkin_streak", { n: user.checkin_streak }) }),
      ]),
      el("button", {
        className: user.checked_in_today
          ? "ma-btn ma-btn-secondary ma-btn-block"
          : "ma-btn ma-btn-warning ma-btn-block",
        type: "button",
        disabled: state.busy,
        text: user.checked_in_today
          ? "✅ " + tr("checkin_done") + " (" + tr("checkin_streak", { n: user.checkin_streak }) + ")"
          : "🔥 " + tr("checkin_btn"),
        on: { click: handleCheckin },
      }),
      el("p", {
        className: "ma-muted",
        text: tr("points_value_hint", {
          rate: fmtMoney(ptsRate),
          min: minPts,
          val: fmtMoney(redeemVal),
        }),
      }),
      el("div", { className: "ma-field-row" }, [
        el("input", {
          className: "ma-input",
          type: "number",
          inputMode: "numeric",
          placeholder: tr("points_input_ph"),
          value: state.redeemInput,
          on: {
            input: (ev) => {
              state.redeemInput = ev.target.value;
            },
          },
        }),
        el("button", {
          className: "ma-btn ma-btn-success",
          type: "button",
          disabled: state.busy || user.points < minPts,
          text: tr("points_redeem_btn"),
          on: { click: handleRedeemPoints },
        }),
      ]),
    ]);
    pane.appendChild(ptsCard);

    // Referral & Personal Code Card
    const refCard = el("section", { className: "ma-card" }, [
      el("div", { className: "ma-card-head" }, [
        el("h3", { className: "ma-card-title", text: tr("ref_title") }),
        el("span", { className: "ma-vip-pill", text: tr("ref_invited", { n: user.invited_count || 0 }) }),
      ]),
      user.personal_topup_code
        ? el("div", { className: "ma-copy-row" }, [
            el("div", { className: "ma-copy-meta" }, [
              el("span", { className: "ma-muted", text: tr("ref_code_label") }),
              el("span", { className: "ma-copy-code", text: user.personal_topup_code }),
            ]),
            el("button", {
              className: "ma-btn ma-btn-sm ma-btn-secondary",
              type: "button",
              text: tr("copy"),
              on: { click: () => copyText(user.personal_topup_code) },
            }),
          ])
        : null,
      user.referral_link
        ? el("div", { className: "ma-copy-row" }, [
            el("div", { className: "ma-copy-meta" }, [
              el("span", { className: "ma-muted", text: tr("ref_link_label") }),
              el("span", { className: "ma-copy-code", text: user.referral_link }),
            ]),
            el("button", {
              className: "ma-btn ma-btn-sm ma-btn-primary",
              type: "button",
              text: tr("copy"),
              on: { click: () => copyText(user.referral_link) },
            }),
          ])
        : el("p", { className: "ma-muted", text: tr("ref_link_unavailable") }),
    ]);
    pane.appendChild(refCard);

    // Language & Support Card
    const supportCard = el("section", { className: "ma-card" }, [
      el("h3", { className: "ma-card-title", text: tr("support_title") }),
      el("div", { className: "ma-field-row" }, [
        el("button", {
          className: state.lang === "vi" ? "ma-btn ma-btn-primary" : "ma-btn ma-btn-secondary",
          type: "button",
          style: { flex: "1" },
          text: "🇻🇳 Tiếng Việt",
          on: { click: () => handleSetLanguage("vi") },
        }),
        el("button", {
          className: state.lang === "en" ? "ma-btn ma-btn-primary" : "ma-btn ma-btn-secondary",
          type: "button",
          style: { flex: "1" },
          text: "🇺🇸 English",
          on: { click: () => handleSetLanguage("en") },
        }),
      ]),
    ]);

    if (supportUser) {
      const cleanSupport = supportUser.replace(/^@+/, "");
      const safeSupportUrl = safeHttpUrl("https://t.me/" + encodeURIComponent(cleanSupport));
      if (safeSupportUrl) {
        const linkEl = el("a", {
          className: "ma-btn ma-btn-secondary ma-btn-block",
          target: "_blank",
          rel: "noopener noreferrer",
          text: "💬 " + tr("support_btn", { u: cleanSupport }),
        });
        linkEl.href = safeSupportUrl;
        supportCard.appendChild(linkEl);
      }
    }
    pane.appendChild(supportCard);
  }

  // --- Action Handlers ---
  async function handleSetLanguage(lang) {
    if (lang === state.lang) {
      return;
    }
    try {
      const res = await apiFetch("/api/miniapp/language", {
        method: "POST",
        body: { lang },
      });
      state.lang = res.language || lang;
      if (state.data && state.data.user) {
        state.data.user.language = state.lang;
      }
      haptic("light");
      renderAll();
      showToast(tr("lang_switched"), "ok");
    } catch (err) {
      haptic("error");
      showToast(err.message, "err");
    }
  }

  async function handleCheckin() {
    if (state.busy) {
      return;
    }
    state.busy = true;
    try {
      const res = await apiFetch("/api/miniapp/checkin", { method: "POST" });
      if (state.data && state.data.user) {
        state.data.user.checked_in_today = true;
        state.data.user.checkin_streak = res.streak;
        state.data.user.points = res.total_points;
      }
      haptic(res.already_checked_in ? "light" : "success");
      showToast(
        res.already_checked_in
          ? tr("checkin_already", { streak: res.streak })
          : tr("checkin_success", { pts: res.points_awarded, streak: res.streak }),
        "ok"
      );
      renderHeader();
      if (state.activeTab === "profile") {
        renderProfileTab();
      }
    } catch (err) {
      haptic("error");
      showToast(err.message, "err");
    } finally {
      state.busy = false;
    }
  }

  async function handleToggleFavorite(productId) {
    try {
      const res = await apiFetch("/api/miniapp/favorites/" + encodeURIComponent(String(productId)) + "/toggle", {
        method: "POST",
      });
      const prod = findProduct(productId);
      if (prod) {
        prod.is_favorite = Boolean(res.favorited);
      }
      haptic("light");
      showToast(res.favorited ? tr("fav_added") : tr("fav_removed"), "ok");
      if (state.activeTab === "shop") {
        const host = document.getElementById("shop-grid-host");
        if (host) {
          renderProductGridInto(host);
        }
      }
    } catch (err) {
      haptic("error");
      showToast(err.message, "err");
    }
  }

  async function handleRestockSubscribe(productId) {
    try {
      const res = await apiFetch("/api/miniapp/restock/" + encodeURIComponent(String(productId)), {
        method: "POST",
      });
      const prod = findProduct(productId);
      if (prod) {
        prod.is_restock_subscribed = true;
      }
      haptic("success");
      showToast(res.subscribed ? tr("restock_subscribed_ok") : tr("restock_already"), "ok");
      if (state.activeTab === "shop") {
        const host = document.getElementById("shop-grid-host");
        if (host) {
          renderProductGridInto(host);
        }
      }
    } catch (err) {
      haptic("error");
      showToast(err.message, "err");
    }
  }

  async function handleAddToCart(productId, quantity) {
    try {
      const cart = await apiFetch("/api/miniapp/cart/add", {
        method: "POST",
        body: { product_id: productId, quantity: quantity || 1 },
      });
      state.data.cart = cart;
      state.couponPreview = null;
      haptic("success");
      showToast(tr("cart_added"), "ok");
      renderBottomNav();
      if (state.activeTab === "cart") {
        renderCartTab();
      }
      return true;
    } catch (err) {
      haptic("error");
      showToast(err.message, "err");
      return false;
    }
  }

  async function handleUpdateCart(productId, delta) {
    try {
      const cart = await apiFetch("/api/miniapp/cart/update", {
        method: "POST",
        body: { product_id: productId, delta },
      });
      state.data.cart = cart;
      state.couponPreview = null;
      haptic("light");
      renderBottomNav();
      renderCartTab();
    } catch (err) {
      haptic("error");
      showToast(err.message, "err");
    }
  }

  async function handleClearCart() {
    try {
      const cart = await apiFetch("/api/miniapp/cart/clear", { method: "POST" });
      state.data.cart = cart;
      state.couponPreview = null;
      state.couponCode = "";
      haptic("light");
      showToast(tr("cart_cleared"), "ok");
      renderBottomNav();
      renderCartTab();
    } catch (err) {
      haptic("error");
      showToast(err.message, "err");
    }
  }

  async function handleCheckout(payload) {
    if (state.busy) {
      return;
    }
    state.busy = true;
    if (state.sheetProductId) {
      renderProductSheet();
    } else if (state.activeTab === "cart") {
      renderCartTab();
    }

    try {
      const order = await apiFetch("/api/miniapp/checkout", {
        method: "POST",
        body: payload,
      });
      haptic("success");
      if (!payload.quick_item) {
        state.couponCode = "";
        state.couponPreview = null;
        state.customerNote = "";
      }
      closeProductSheet();
      await loadBootstrap(true);
      state.ordersLoaded = false;
      openDeliveryModal(order);
    } catch (err) {
      haptic("error");
      showToast(err.message, "err");
    } finally {
      state.busy = false;
      if (state.sheetProductId) {
        renderProductSheet();
      } else if (state.activeTab === "cart") {
        renderCartTab();
      }
    }
  }

  async function handleCreateDeposit() {
    if (state.busy) {
      return;
    }
    const amt = parseInt(String(state.depositAmount || "").trim(), 10);
    if (!Number.isFinite(amt) || amt <= 0) {
      showToast(tr("topup_amount_ph"), "err");
      return;
    }
    state.busy = true;
    renderProfileTab();
    try {
      const dep = await apiFetch("/api/miniapp/deposit", {
        method: "POST",
        body: { amount: amt },
      });
      state.activeDeposit = dep;
      haptic("success");
    } catch (err) {
      haptic("error");
      showToast(err.message, "err");
    } finally {
      state.busy = false;
      renderProfileTab();
    }
  }

  async function handleRedeemPoints() {
    if (state.busy) {
      return;
    }
    const raw = String(state.redeemInput || "").trim();
    const body = raw ? { points: parseInt(raw, 10) } : {};
    if (raw && (!Number.isFinite(body.points) || body.points <= 0)) {
      showToast(tr("points_input_ph"), "err");
      return;
    }
    state.busy = true;
    renderProfileTab();
    try {
      const res = await apiFetch("/api/miniapp/points/redeem", {
        method: "POST",
        body,
      });
      state.redeemInput = "";
      if (state.data && state.data.user) {
        state.data.user.balance = res.new_balance;
        state.data.user.points = res.remaining_points;
      }
      haptic("success");
      showToast(
        tr("points_redeem_ok", { pts: res.redeemed_pts, vnd: fmtMoney(res.vnd_credited) }),
        "ok"
      );
      renderHeader();
      renderProfileTab();
    } catch (err) {
      haptic("error");
      showToast(err.message, "err");
    } finally {
      state.busy = false;
      renderProfileTab();
    }
  }

  // --- Bootstrap & Render All ---
  function renderAll() {
    renderHeader();
    if (state.activeTab === "shop") {
      renderShopTab();
    } else if (state.activeTab === "cart") {
      renderCartTab();
    } else if (state.activeTab === "orders") {
      renderOrdersTab();
    } else if (state.activeTab === "profile") {
      renderProfileTab();
    }
  }

  async function loadBootstrap(silent) {
    if (!state.initData) {
      showStatePanel(tr("outside_tg_title"), tr("outside_tg_desc"), { loading: false, canRetry: false });
      return;
    }
    if (!silent) {
      showStatePanel(tr("loading_title"), tr("loading_desc"), { loading: true, canRetry: false });
    }
    try {
      const data = await apiFetch("/api/miniapp/bootstrap");
      state.data = data;
      if (data.user && (data.user.language === "en" || data.user.language === "vi")) {
        state.lang = data.user.language;
      }
      showMainContent();
      renderAll();
    } catch (err) {
      if (err.status === 503) {
        showStatePanel(tr("maint_title"), err.message || tr("maint_desc"), { loading: false, canRetry: true });
      } else if (err.status === 403) {
        showStatePanel(tr("banned_title"), err.message, { loading: false, canRetry: false });
      } else {
        showStatePanel(tr("auth_err_title"), err.message, { loading: false, canRetry: true });
      }
    }
  }

  // --- Event Binding & Init ---
  function bindStaticEvents() {
    document.querySelectorAll(".ma-nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    document.getElementById("btn-wallet-chip").addEventListener("click", () => {
      if (state.data) {
        switchTab("profile");
      }
    });

    document.getElementById("btn-header-checkin").addEventListener("click", () => {
      if (state.data) {
        handleCheckin();
      }
    });

    document.getElementById("btn-lang-toggle").addEventListener("click", () => {
      if (state.data) {
        handleSetLanguage(state.lang === "vi" ? "en" : "vi");
      }
    });

    document.getElementById("btn-retry-bootstrap").addEventListener("click", () => loadBootstrap(false));
    document.getElementById("btn-sheet-close").addEventListener("click", closeProductSheet);
    document.getElementById("sheet-backdrop").addEventListener("click", closeProductSheet);
    document.getElementById("btn-delivery-close").addEventListener("click", closeDeliveryModal);
    document.getElementById("delivery-backdrop").addEventListener("click", closeDeliveryModal);

    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        if (!document.getElementById("delivery-overlay").hidden) {
          closeDeliveryModal();
        } else if (!document.getElementById("sheet-overlay").hidden) {
          closeProductSheet();
        }
      }
    });
  }

  function start() {
    if (tg) {
      try {
        tg.ready();
        tg.expand();
        if (typeof tg.setHeaderColor === "function") {
          tg.setHeaderColor("#090d16");
        }
        if (typeof tg.setBackgroundColor === "function") {
          tg.setBackgroundColor("#090d16");
        }
      } catch (_) {
        // Ignore older Telegram clients
      }
    }
    bindStaticEvents();
    loadBootstrap(false);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();

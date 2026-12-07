(function () {
  const lang = (
    document.body?.dataset?.lang ||
    document.documentElement?.lang ||
    "vi"
  ).toLowerCase();
  const isEn = lang.startsWith("en");

  const UI_TEXT = {
    copied: isEn ? "Copied!" : "Đã copy!",
    copyFailed: isEn ? "Copy failed" : "Không thể copy",
    refreshed: isEn ? "KPI stats updated!" : "Đã cập nhật chỉ số KPI!",
    refreshErr: isEn ? "Failed to refresh KPI stats" : "Không thể tải lại KPI",
    ordersUnit: isEn ? "order(s)" : "đơn",
    ordersShort: isEn ? "ord" : "đơn",
    revenueLabel: isEn ? "Revenue" : "Doanh thu",
    ordersLabel: isEn ? "Orders" : "Số đơn",
    loadErr: isEn ? "Failed to load user details." : "Không thể tải thông tin khách hàng.",
    day7Prefix: isEn ? "7d" : "7 ngày",
    lifetimePrefix: isEn ? "Lifetime total" : "Tổng tích lũy",
    walletsPrefix: isEn ? "User wallets" : "Tổng ví khách",
    todayLabel: isEn ? "today" : "hôm nay",
    productsLabel: isEn ? "products" : "sản phẩm",
    topupsLabel: isEn ? "top-ups" : "nạp",
    ticketsLabel: isEn ? "tickets" : "ticket",
  };

  function fmtVnd(amount) {
    const num = Math.round(Number(amount) || 0);
    if (isEn) {
      return num.toLocaleString("en-US") + " VND";
    }
    return num.toLocaleString("en-US").replace(/,/g, ".") + "đ";
  }

  function showToast(message, kind = "ok") {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    const node = document.createElement("div");
    node.className = "toast " + (kind === "err" ? "toast-err" : "toast-ok");
    node.textContent = message;
    container.appendChild(node);
    setTimeout(() => {
      node.style.opacity = "0";
      node.style.transition = "opacity 0.25s ease";
      setTimeout(() => node.remove(), 260);
    }, 2600);
  }

  // 1. Mobile sidebar toggle & backdrop
  const toggleBtn = document.getElementById("sidebarToggle");
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  const closeSidebar = () => {
    sidebar?.classList.remove("open");
    backdrop?.classList.remove("open");
  };
  if (toggleBtn && sidebar) {
    toggleBtn.addEventListener("click", () => {
      const opening = !sidebar.classList.contains("open");
      sidebar.classList.toggle("open", opening);
      backdrop?.classList.toggle("open", opening);
    });
  }
  backdrop?.addEventListener("click", closeSidebar);

  // 2. Dismissible flash alerts
  document.querySelectorAll("[data-dismiss-alert]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const alertEl = btn.closest("[data-flash-alert]");
      if (!alertEl) return;
      alertEl.classList.add("closing");
      setTimeout(() => alertEl.remove(), 200);
    });
  });

  // 3. Declarative confirm forms (avoids inline JS string interpolation)
  document.addEventListener("submit", (e) => {
    const form = e.target;
    if (!(form instanceof HTMLFormElement)) return;
    const msg = form.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) {
      e.preventDefault();
    }
  });

  // 4. Copy-to-clipboard buttons (direct value or target element textContent)
  async function copyText(text, btn) {
    try {
      await navigator.clipboard.writeText(text);
      const orig = btn.textContent;
      btn.textContent = UI_TEXT.copied;
      showToast(UI_TEXT.copied, "ok");
      setTimeout(() => {
        btn.textContent = orig;
      }, 1400);
    } catch (_) {
      window.prompt("Copy:", text);
    }
  }

  document.querySelectorAll("[data-copy]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      copyText(btn.getAttribute("data-copy") || "", btn);
    });
  });

  document.querySelectorAll("[data-copy-target]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const sel = btn.getAttribute("data-copy-target");
      const targetEl = sel ? document.querySelector(sel) : null;
      if (targetEl) {
        copyText(targetEl.textContent || "", btn);
      }
    });
  });

  // 5. Generic Modal Management
  function openModal(modal) {
    if (!modal) return;
    modal.hidden = false;
    document.body.style.overflow = "hidden";
  }

  function closeModal(modal) {
    if (!modal) return;
    modal.hidden = true;
    const anyOpen = document.querySelector(".modal-backdrop:not([hidden])");
    if (!anyOpen) {
      document.body.style.overflow = "";
    }
  }

  document.querySelectorAll(".modal-backdrop").forEach((modal) => {
    modal.addEventListener("click", (e) => {
      if (e.target === modal) closeModal(modal);
    });
    modal.querySelectorAll("[data-modal-close]").forEach((btn) => {
      btn.addEventListener("click", () => closeModal(modal));
    });
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeSidebar();
      document.querySelectorAll(".modal-backdrop:not([hidden])").forEach(closeModal);
    }
  });

  // 6. Category & Product Edit Modals (products.html)
  const catModal = document.getElementById("editCategoryModal");
  const catForm = document.getElementById("editCategoryForm");
  if (catModal && catForm) {
    document.querySelectorAll("[data-edit-category]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const d = btn.dataset;
        catForm.action = `/admin/categories/${encodeURIComponent(d.id || "0")}/update`;
        document.getElementById("editCatEmoji").value = d.emoji || "📦";
        document.getElementById("editCatName").value = d.name || "";
        document.getElementById("editCatSort").value = d.sortOrder || "0";
        document.getElementById("editCatActive").value = d.active === "0" ? "0" : "1";
        document.getElementById("editCatDesc").value = d.description || "";
        openModal(catModal);
      });
    });
  }

  const prodModal = document.getElementById("editProductModal");
  const prodForm = document.getElementById("editProductForm");
  if (prodModal && prodForm) {
    document.querySelectorAll("[data-edit-product]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const d = btn.dataset;
        prodForm.action = `/admin/products/${encodeURIComponent(d.id || "0")}/update`;
        document.getElementById("editProdName").value = d.name || "";
        document.getElementById("editProdCategory").value = d.categoryId || "";
        document.getElementById("editProdPrice").value = d.price || "0";
        document.getElementById("editProdOrigPrice").value = d.originalPrice || "";
        document.getElementById("editProdMinQty").value = d.minQty || "1";
        document.getElementById("editProdMaxQty").value = d.maxQty || "50";
        document.getElementById("editProdDesc").value = d.description || "";
        document.getElementById("editProdWarranty").value = d.warrantyNote || "";
        document.getElementById("editProdPrompt").value = d.inputPrompt || "";
        document.getElementById("editProdImage").value = d.imageUrl || "";
        document.getElementById("editProdSort").value = d.sortOrder || "0";
        document.getElementById("editProdActive").value = d.active === "0" ? "0" : "1";
        openModal(prodModal);
      });
    });
  }

  const tiersModal = document.getElementById("editTiersModal");
  const tiersForm = document.getElementById("editTiersForm");
  if (tiersModal && tiersForm) {
    document.querySelectorAll("[data-edit-tiers]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const d = btn.dataset;
        tiersForm.action = d.action || `/admin/products/${encodeURIComponent(d.id || "0")}/tiers`;
        const nameEl = document.getElementById("editTiersProdName");
        if (nameEl) {
          const basePrice = d.price ? ` (${fmtVnd(d.price)})` : "";
          nameEl.textContent = `#${d.id || ""} — ${d.name || ""}${basePrice}`;
        }
        const textEl = document.getElementById("editTiersText");
        if (textEl) {
          textEl.value = d.tiers || "";
        }
        openModal(tiersModal);
      });
    });
  }

  // 7. Client-side Product Filter (products.html)
  const prodSearch = document.getElementById("prodSearch");
  const prodCatFilter = document.getElementById("prodCatFilter");
  const prodTypeFilter = document.getElementById("prodTypeFilter");
  if (prodSearch || prodCatFilter || prodTypeFilter) {
    const rows = Array.from(document.querySelectorAll("[data-prod-row]"));
    const countEl = document.getElementById("prodVisibleCount");
    const emptyRow = document.getElementById("prodFilterEmptyRow");

    const applyProdFilter = () => {
      const q = (prodSearch?.value || "").trim().toLowerCase();
      const cat = prodCatFilter?.value || "";
      const ptype = prodTypeFilter?.value || "";
      let visible = 0;

      rows.forEach((row) => {
        const matchQ = !q || (row.dataset.search || "").includes(q);
        const matchCat = !cat || row.dataset.catId === cat;
        const matchType = !ptype || row.dataset.prodType === ptype;
        const show = matchQ && matchCat && matchType;
        row.hidden = !show;
        if (show) visible += 1;
      });

      if (countEl) countEl.textContent = String(visible);
      if (emptyRow) emptyRow.hidden = rows.length === 0 || visible > 0;
    };

    prodSearch?.addEventListener("input", applyProdFilter);
    prodCatFilter?.addEventListener("change", applyProdFilter);
    prodTypeFilter?.addEventListener("change", applyProdFilter);
  }

  // 8. Deposits Tabs (deposits.html)
  const tabBtns = document.querySelectorAll("[data-tab-target]");
  const tabPanels = document.querySelectorAll("[data-tab-panel]");
  if (tabBtns.length && tabPanels.length) {
    tabBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-tab-target");
        tabBtns.forEach((b) => {
          const active = b === btn;
          b.classList.toggle("active", active);
          b.setAttribute("aria-selected", active ? "true" : "false");
        });
        tabPanels.forEach((panel) => {
          const pName = panel.getAttribute("data-tab-panel");
          panel.hidden = target !== "all" && pName !== target;
        });
      });
    });
  }

  // 9. User Detail Modal via JSON API (users.html) — strictly DOM-safe (zero innerHTML XSS)
  const userModal = document.getElementById("userDetailModal");
  const userBody = document.getElementById("userDetailBody");
  const userTitle = document.getElementById("userDetailTitle");
  const userFullLink = document.getElementById("userDetailFullLink");

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function renderUserDetail(data) {
    if (!userBody) return;
    const d = userBody.dataset;
    const u = data.user;
    userBody.replaceChildren();

    if (userTitle) {
      userTitle.textContent = `#${u.id} — ${u.full_name}` + (u.username ? ` (@${u.username})` : "");
    }
    if (userFullLink) {
      userFullLink.href = `/admin/users/${encodeURIComponent(u.id)}`;
    }

    // Top quick stats grid
    const statsGrid = el("div", "mini-stats-grid");
    const cards = [
      {
        label: d.lblWallet || "Wallet / Points",
        val: fmtVnd(u.balance),
        valClass: "mini-stat-val delta-pos",
        sub: `🌟 ${u.points} ${d.lblPtsUnit || "pts"}`,
      },
      {
        label: d.lblRefs || "Referrals",
        val: String(data.referral_count),
        valClass: "mini-stat-val",
        sub: `TG: ${u.tg_id} • ${(u.language || "vi").toUpperCase()}`,
      },
      {
        label: d.lblDep || "Deposited",
        val: fmtVnd(u.total_deposited),
        valClass: "mini-stat-val",
        sub: `${d.lblSpent || "Spent:"} ${fmtVnd(u.total_spent)}`,
      },
    ];
    cards.forEach((c) => {
      const box = el("div", "mini-stat");
      box.appendChild(el("div", "mini-stat-label", c.label));
      box.appendChild(el("div", c.valClass, c.val));
      box.appendChild(el("div", "muted-sm", c.sub));
      statsGrid.appendChild(box);
    });
    userBody.appendChild(statsGrid);

    // Recent Orders
    const ordersSec = el("div", "section-divider");
    ordersSec.appendChild(
      el("div", "card-title", `${d.lblOrders || "Recent Orders"} (${data.orders_count})`)
    );
    if (data.recent_orders && data.recent_orders.length) {
      data.recent_orders.forEach((o) => {
        const row = el("div", "compact-row");
        const left = el("span");
        left.appendChild(el("code", "", o.order_code));
        left.appendChild(document.createTextNode(` • ${o.status} • ${o.created_at}`));
        row.appendChild(left);
        row.appendChild(el("strong", "", fmtVnd(o.total_amount)));
        ordersSec.appendChild(row);
      });
    } else {
      ordersSec.appendChild(el("div", "muted-sm", d.lblEmpty || "No records."));
    }
    userBody.appendChild(ordersSec);

    // Recent Wallet Transactions
    const walletSec = el("div", "section-divider");
    walletSec.appendChild(el("div", "card-title", d.lblWalletTx || "Wallet Transactions"));
    if (data.wallet_transactions && data.wallet_transactions.length) {
      data.wallet_transactions.forEach((tx) => {
        const row = el("div", "compact-row");
        const left = el("span");
        left.appendChild(el("span", "pill pill-gray", tx.tx_type));
        left.appendChild(document.createTextNode(` ${tx.description} (${tx.created_at})`));
        const sign = tx.amount > 0 ? "+" : "";
        const amtEl = el(
          "strong",
          tx.amount > 0 ? "delta-pos" : "delta-neg",
          `${sign}${fmtVnd(tx.amount)}`
        );
        row.appendChild(left);
        row.appendChild(amtEl);
        walletSec.appendChild(row);
      });
    } else {
      walletSec.appendChild(el("div", "muted-sm", d.lblEmpty || "No records."));
    }
    userBody.appendChild(walletSec);

    // Recent Point Transactions
    const ptSec = el("div", "section-divider");
    ptSec.appendChild(el("div", "card-title", d.lblPointTx || "Point Transactions"));
    if (data.point_transactions && data.point_transactions.length) {
      data.point_transactions.forEach((ptx) => {
        const row = el("div", "compact-row");
        const left = el("span");
        left.appendChild(el("span", "pill pill-amber", ptx.tx_type));
        left.appendChild(document.createTextNode(` ${ptx.description} (${ptx.created_at})`));
        const sign = ptx.points > 0 ? "+" : "";
        const ptsEl = el(
          "strong",
          ptx.points > 0 ? "delta-pos" : "delta-neg",
          `${sign}${ptx.points} ${d.lblPtsUnit || "pts"}`
        );
        row.appendChild(left);
        row.appendChild(ptsEl);
        ptSec.appendChild(row);
      });
    } else {
      ptSec.appendChild(el("div", "muted-sm", d.lblEmpty || "No records."));
    }
    userBody.appendChild(ptSec);
  }

  if (userModal && userBody) {
    document.querySelectorAll("[data-user-detail]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const uid = btn.getAttribute("data-user-detail");
        if (!uid) return;
        userBody.replaceChildren(el("p", "muted", userBody.dataset.lblLoading || "Loading..."));
        openModal(userModal);
        try {
          const resp = await fetch(`/admin/api/users/${encodeURIComponent(uid)}`, {
            headers: { Accept: "application/json" },
          });
          if (!resp.ok) throw new Error("HTTP " + resp.status);
          const data = await resp.json();
          renderUserDetail(data);
        } catch (_) {
          userBody.replaceChildren(el("p", "delta-neg", UI_TEXT.loadErr));
        }
      });
    });
  }

  // 10. Zero-dependency 14-day Revenue & Orders Canvas Chart with Interactive Hover Tooltip
  const canvas = document.getElementById("revenueChart");
  const tooltip = document.getElementById("chartTooltip");
  let chartController = null;

  if (canvas) {
    let labels = JSON.parse(canvas.dataset.labels || "[]");
    let revenue = JSON.parse(canvas.dataset.revenue || "[]");
    let orders = JSON.parse(canvas.dataset.orders || "[]");
    let hoveredIdx = -1;
    let barRects = [];

    const draw = () => {
      const dpr = window.devicePixelRatio || 1;
      const rect = canvas.getBoundingClientRect();
      const W = Math.max(300, rect.width);
      const H = Math.max(220, rect.height);
      canvas.width = W * dpr;
      canvas.height = H * dpr;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.scale(dpr, dpr);

      const padL = 58, padR = 18, padT = 22, padB = 34;
      const plotW = W - padL - padR;
      const plotH = H - padT - padB;

      ctx.clearRect(0, 0, W, H);
      const maxRev = Math.max(10000, ...revenue);

      // Horizontal grid lines
      ctx.strokeStyle = "rgba(148, 163, 184, 0.14)";
      ctx.fillStyle = "#94a3b8";
      ctx.font = "11px sans-serif";
      ctx.textAlign = "right";
      for (let i = 0; i <= 4; i++) {
        const y = padT + (plotH * i) / 4;
        const val = Math.round(maxRev * (1 - i / 4));
        ctx.beginPath();
        ctx.moveTo(padL, y);
        ctx.lineTo(W - padR, y);
        ctx.stroke();
        const label =
          val >= 1000000
            ? (val / 1000000).toFixed(1) + "M"
            : Math.round(val / 1000) + "k";
        ctx.fillText(label, padL - 8, y + 4);
      }

      const n = labels.length || 1;
      const step = plotW / n;
      const barW = Math.max(8, Math.min(28, step * 0.56));
      barRects = [];

      labels.forEach((lbl, idx) => {
        const xCenter = padL + step * idx + step / 2;
        const revVal = revenue[idx] || 0;
        const barH = (revVal / maxRev) * plotH;
        const yTop = padT + plotH - barH;
        const isHovered = idx === hoveredIdx;

        barRects.push({
          idx,
          xStart: padL + step * idx,
          xEnd: padL + step * (idx + 1),
          xCenter,
          yTop,
        });

        if (isHovered) {
          ctx.fillStyle = "rgba(56, 189, 248, 0.08)";
          ctx.fillRect(padL + step * idx, padT, step, plotH);
        }

        const grad = ctx.createLinearGradient(0, yTop, 0, padT + plotH);
        if (isHovered) {
          grad.addColorStop(0, "#7dd3fc");
          grad.addColorStop(1, "rgba(99, 102, 241, 0.8)");
        } else {
          grad.addColorStop(0, "#38bdf8");
          grad.addColorStop(1, "rgba(99, 102, 241, 0.45)");
        }
        ctx.fillStyle = grad;

        ctx.beginPath();
        if (typeof ctx.roundRect === "function") {
          ctx.roundRect(xCenter - barW / 2, yTop, barW, Math.max(2, barH), [5, 5, 0, 0]);
        } else {
          ctx.rect(xCenter - barW / 2, yTop, barW, Math.max(2, barH));
        }
        ctx.fill();

        if (orders[idx] > 0) {
          ctx.fillStyle = isHovered ? "#ffffff" : "#cbd5e1";
          ctx.textAlign = "center";
          ctx.font = isHovered ? "bold 11px sans-serif" : "10px sans-serif";
          ctx.fillText(orders[idx] + " " + UI_TEXT.ordersShort, xCenter, Math.max(12, yTop - 6));
        }

        if (idx % 2 === 0 || n <= 10 || isHovered) {
          ctx.fillStyle = isHovered ? "#ffffff" : "#94a3b8";
          ctx.textAlign = "center";
          ctx.font = isHovered ? "bold 11px sans-serif" : "11px sans-serif";
          ctx.fillText(lbl, xCenter, H - 10);
        }
      });
    };

    const showTooltipFor = (idx) => {
      if (!tooltip || idx < 0 || idx >= labels.length) {
        if (tooltip) tooltip.hidden = true;
        return;
      }
      const b = barRects[idx];
      if (!b) return;
      tooltip.replaceChildren();
      tooltip.appendChild(el("strong", "", labels[idx]));
      tooltip.appendChild(
        el("div", "", `${UI_TEXT.revenueLabel}: ${fmtVnd(revenue[idx] || 0)}`)
      );
      tooltip.appendChild(
        el("div", "", `${UI_TEXT.ordersLabel}: ${orders[idx] || 0} ${UI_TEXT.ordersUnit}`)
      );

      const maxLeft = canvas.clientWidth - 75;
      const clampedX = Math.max(75, Math.min(maxLeft, b.xCenter));
      const clampedY = Math.max(58, b.yTop);
      tooltip.style.left = clampedX + "px";
      tooltip.style.top = clampedY + "px";
      tooltip.hidden = false;
    };

    canvas.addEventListener("mousemove", (e) => {
      const rect = canvas.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const found = barRects.find((b) => x >= b.xStart && x <= b.xEnd);
      const nextIdx = found ? found.idx : -1;
      if (nextIdx !== hoveredIdx) {
        hoveredIdx = nextIdx;
        draw();
      }
      showTooltipFor(hoveredIdx);
    });

    canvas.addEventListener("mouseleave", () => {
      hoveredIdx = -1;
      if (tooltip) tooltip.hidden = true;
      draw();
    });

    draw();
    window.addEventListener("resize", draw);

    chartController = {
      update(nextLabels, nextRevenue, nextOrders) {
        labels = Array.isArray(nextLabels) ? nextLabels : labels;
        revenue = Array.isArray(nextRevenue) ? nextRevenue : revenue;
        orders = Array.isArray(nextOrders) ? nextOrders : orders;
        hoveredIdx = -1;
        if (tooltip) tooltip.hidden = true;
        draw();
      },
    };
  }

  // 11. Live KPI Refresh Button on Dashboard
  const refreshBtn = document.getElementById("refreshStatsBtn");
  if (refreshBtn) {
    refreshBtn.addEventListener("click", async () => {
      refreshBtn.disabled = true;
      try {
        const resp = await fetch("/admin/api/stats", {
          headers: { Accept: "application/json" },
        });
        if (!resp.ok) throw new Error("HTTP " + resp.status);
        const s = await resp.json();

        const setKpi = (key, text) => {
          const node = document.querySelector(`[data-kpi="${key}"]`);
          if (node) node.textContent = text;
        };
        const setMeta = (key, text) => {
          const node = document.querySelector(`[data-kpi-meta="${key}"]`);
          if (node) node.textContent = text;
        };

        setKpi("revenue_today", fmtVnd(s.revenue_today));
        setMeta(
          "rev_today",
          `${s.orders_today} ${UI_TEXT.ordersShort} • ${UI_TEXT.day7Prefix}: ${fmtVnd(s.revenue_7d)}`
        );
        setKpi("revenue_30d", fmtVnd(s.revenue_30d));
        setMeta("rev_total", `${UI_TEXT.lifetimePrefix}: ${fmtVnd(s.revenue_total)}`);
        setKpi("deposits_today", fmtVnd(s.deposits_today));
        setMeta("wallets", `${UI_TEXT.walletsPrefix}: ${fmtVnd(s.total_wallet_balance)}`);
        setKpi("total_users", String(s.total_users));
        setMeta(
          "users",
          `+${s.new_users_today} ${UI_TEXT.todayLabel} • ${s.total_products} ${UI_TEXT.productsLabel}`
        );
        const actionTotal =
          (s.pending_orders || 0) + (s.pending_deposits || 0) + (s.open_tickets || 0);
        setKpi("action_needed", String(actionTotal));
        setMeta(
          "pending",
          `${s.pending_orders} ${UI_TEXT.ordersShort} • ${s.pending_deposits} ${UI_TEXT.topupsLabel} • ${s.open_tickets} ${UI_TEXT.ticketsLabel}`
        );

        if (chartController) {
          chartController.update(s.chart_labels, s.chart_revenue, s.chart_orders);
        }
        showToast(UI_TEXT.refreshed, "ok");
      } catch (_) {
        showToast(UI_TEXT.refreshErr, "err");
      } finally {
        refreshBtn.disabled = false;
      }
    });
  }
})();

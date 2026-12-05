(function () {
  // Mobile sidebar toggle
  const toggleBtn = document.getElementById("sidebarToggle");
  const sidebar = document.getElementById("sidebar");
  if (toggleBtn && sidebar) {
    toggleBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
  }

  // Copy-to-clipboard buttons
  document.querySelectorAll("[data-copy]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const val = btn.getAttribute("data-copy") || "";
      try {
        await navigator.clipboard.writeText(val);
        const orig = btn.textContent;
        btn.textContent = "Đã copy!";
        setTimeout(() => { btn.textContent = orig; }, 1400);
      } catch (e) {
        prompt("Copy URL:", val);
      }
    });
  });

  // Zero-dependency crisp 14-day Revenue & Orders Canvas chart
  const canvas = document.getElementById("revenueChart");
  if (canvas) {
    const labels = JSON.parse(canvas.dataset.labels || "[]");
    const revenue = JSON.parse(canvas.dataset.revenue || "[]");
    const orders = JSON.parse(canvas.dataset.orders || "[]");

    const draw = () => {
      const dpr = window.devicePixelRatio || 1;
      const rect = canvas.getBoundingClientRect();
      canvas.width = Math.max(300, rect.width) * dpr;
      canvas.height = Math.max(220, rect.height) * dpr;
      const ctx = canvas.getContext("2d");
      ctx.scale(dpr, dpr);

      const W = Math.max(300, rect.width);
      const H = Math.max(220, rect.height);
      const padL = 58, padR = 18, padT = 20, padB = 34;
      const plotW = W - padL - padR;
      const plotH = H - padT - padB;

      ctx.clearRect(0, 0, W, H);
      const maxRev = Math.max(10000, ...revenue);

      // Grid lines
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
        const label = val >= 1000000 ? (val / 1000000).toFixed(1) + "M" : Math.round(val / 1000) + "k";
        ctx.fillText(label, padL - 8, y + 4);
      }

      const n = labels.length || 1;
      const step = plotW / n;
      const barW = Math.max(8, Math.min(26, step * 0.55));

      labels.forEach((lbl, idx) => {
        const xCenter = padL + step * idx + step / 2;
        const revVal = revenue[idx] || 0;
        const barH = (revVal / maxRev) * plotH;
        const yTop = padT + plotH - barH;

        const grad = ctx.createLinearGradient(0, yTop, 0, padT + plotH);
        grad.addColorStop(0, "#38bdf8");
        grad.addColorStop(1, "rgba(99, 102, 241, 0.45)");
        ctx.fillStyle = grad;

        ctx.beginPath();
        ctx.roundRect(xCenter - barW / 2, yTop, barW, Math.max(2, barH), [5, 5, 0, 0]);
        ctx.fill();

        if (orders[idx] > 0) {
          ctx.fillStyle = "#e2e8f0";
          ctx.textAlign = "center";
          ctx.font = "10px sans-serif";
          ctx.fillText(orders[idx] + "đơn", xCenter, Math.max(12, yTop - 5));
        }

        if (idx % 2 === 0 || n <= 10) {
          ctx.fillStyle = "#94a3b8";
          ctx.textAlign = "center";
          ctx.font = "11px sans-serif";
          ctx.fillText(lbl, xCenter, H - 10);
        }
      });
    };

    draw();
    window.addEventListener("resize", draw);
  }
})();

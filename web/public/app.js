(() => {
  const nav = document.getElementById("nav");
  const onScroll = () => nav.classList.toggle("scrolled", window.scrollY > 24);
  onScroll();
  window.addEventListener("scroll", onScroll, { passive: true });

  const reveals = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    document.documentElement.classList.add("js");
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("in");
          observer.unobserve(entry.target);
        }
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    reveals.forEach((el) => observer.observe(el));
  } else {
    reveals.forEach((el) => el.classList.add("in"));
  }

  const toast = document.getElementById("toast");
  let toastTimer = 0;
  const showToast = (text) => {
    toast.textContent = text;
    toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("show"), 1800);
  };

  document.querySelectorAll("[data-copy]").forEach((button) => {
    button.addEventListener("click", async () => {
      const value = button.getAttribute("data-copy") || "";
      try {
        await navigator.clipboard.writeText(value);
        showToast("SHA256 已复制");
      } catch {
        showToast("复制失败，请手动选择校验值");
      }
    });
  });

  // 站内 R2 下载不可用时，自动回退到 GitHub Release。
  const checkDownloads = async () => {
    try {
      const response = await fetch("/download/setup", { method: "HEAD", cache: "no-store" });
      if (response.ok) return;
    } catch {
      /* ignore */
    }
    document.querySelectorAll("[data-r2]").forEach((link) => {
      const fallback = link.getAttribute("data-gh");
      if (fallback) link.setAttribute("href", fallback);
    });
  };
  checkDownloads();
})();

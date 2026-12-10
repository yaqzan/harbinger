// Swipe between the tabs on a touch screen: Board, Added, Library, in that order. Each other page is
// loaded once, in a hidden frame, and the neighbour slides in under the finger, so a swipe can stop
// half way. Past a third of the screen (or a flick) it finishes, and nothing reloads: the frame simply
// becomes the visible page (the address bar follows through history.pushState) and the page you left
// waits underneath for the swipe back. Short of a third it springs back. Shared by every page; inside
// a frame this script only reports the finger to its parent. If the frame isn't loaded yet the swipe
// falls back to a normal navigation.
(() => {
  const PAGES = ["/", "/added", "/library"];
  const framed = window.self !== window.top;
  const index = (p) => (p.startsWith("/library") ? 2 : p.startsWith("/added") ? 1 : 0);
  const own = index(location.pathname);  // this document's tab; pushState moves the address, not this
  const wrap = document.querySelector(".wrap");
  if (!wrap) return;
  wrap.style.touchAction = "pan-y pinch-zoom";  // horizontal drags stay ours; scrolling stays the browser's
  const EASE = "transform .22s cubic-bezier(.2, .7, .3, 1)";
  // the tab a finger moving by dx heads for, or null past either end
  const toward = (from, dx) => { const n = from + (dx < 0 ? 1 : -1); return n >= 0 && n < PAGES.length ? n : null; };

  // the theme toggle in one document reaches the others through localStorage
  addEventListener("storage", (e) => {
    if (e.key !== "theme" || !e.newValue) return;
    document.documentElement.dataset.theme = e.newValue;
    document.querySelectorAll("meta[name=theme-color]").forEach((m) => { m.content = e.newValue === "dark" ? "#131311" : "#fcfcfa"; });
  });

  // ── the top page: owns the frames and the positions ────────────────
  const frames = {};
  let view = own, busy = false, other = null;  // `other` is the tab sliding in beside the visible one
  const pageTitle = document.title;
  const node = (i) => (i === own ? wrap : frames[i]);
  const ready = (i) => i === own || !!frames[i]?.dataset.ready;

  const preview = (i) => {
    if (i === own || frames[i]) return;
    const f = document.createElement("iframe");
    f.src = PAGES[i];
    f.tabIndex = -1;
    f.inert = true;
    f.setAttribute("aria-hidden", "true");
    f.title = "";
    f.addEventListener("load", () => { f.dataset.ready = "1"; });
    Object.assign(f.style, {
      position: "fixed", inset: "0", width: "100%", height: "100%", border: "0", zIndex: "50",
      pointerEvents: "none", visibility: "hidden", background: getComputedStyle(document.body).backgroundColor,
      boxShadow: "0 0 24px rgba(0, 0, 0, .25)",
    });
    frames[i] = f;
    document.documentElement.appendChild(f);  // outside .wrap, which moves
  };
  const neighbours = () => [view - 1, view + 1].filter((i) => i >= 0 && i < PAGES.length).forEach(preview);
  // Touch screens get the other pages loaded once this one settles, so the first swipe isn't blank.
  if (!framed && matchMedia("(pointer: coarse)").matches) {
    addEventListener("load", () => setTimeout(() => (window.requestIdleCallback || setTimeout)(() => PAGES.forEach((p, i) => preview(i))), 1500));
  }

  // dx is how far the visible page has moved; `other` trails one width behind it
  const place = (dx, animate) => {
    const w = innerWidth;
    PAGES.forEach((p, i) => {
      const n = node(i);
      if (!n) return;
      const shown = i === view || i === other;
      n.style.transition = shown && animate ? EASE : "none";
      n.style.visibility = shown ? "visible" : "hidden";
      if (i === view) n.style.transform = dx ? `translateX(${dx}px)` : "";
      else if (i === other) n.style.transform = `translateX(${dx + (other > view ? w : -w)}px)`;
    });
  };
  // the resting state: exactly one page visible
  const setView = (v) => {
    view = v;
    other = null;
    PAGES.forEach((p, i) => {
      const n = node(i);
      if (!n) return;
      const on = i === v;
      n.style.transition = "none";
      n.style.transform = "";
      n.style.visibility = on ? "visible" : "hidden";
      n.inert = !on;
      if (i !== own) n.style.pointerEvents = on ? "auto" : "none";
    });
    document.documentElement.style.overflow = v === own ? "" : "hidden";
    try { document.title = v === own ? pageTitle : frames[v].contentDocument.title || pageTitle; } catch (e) {}
  };

  const done = (fn) => {
    let called = false;
    const go = () => { if (!called) { called = true; fn(); } };
    node(view).addEventListener("transitionend", go, { once: true });
    setTimeout(go, 300);  // transitionend never comes when nothing had to move
  };
  const settle = (go) => {
    const next = other;
    if (go && next !== null && ready(next)) {
      busy = true;
      place(innerWidth * (next > view ? -1 : 1), true);
      done(() => {
        setView(next);
        history.pushState(null, "", PAGES[next]);
        busy = false;
        neighbours();
      });
    } else if (go && next !== null) {  // not loaded yet: navigate, the landing fades in from this frame's picture
      try { sessionStorage.setItem("harbinger.swiped", String(Date.now())); } catch (x) {}
      place(innerWidth * (next > view ? -1 : 1), true);
      done(() => location.assign(PAGES[next]));
    } else {
      place(0, true);
      done(() => setView(view));
    }
  };
  const drag = (dx) => {
    if (dx) other = toward(view, dx);
    if (other !== null) preview(other);
    place(dx, false);
  };
  // a tap on another tab's link slides the same way
  const slide = (to) => {
    if (to === view || !node(to) || !ready(to) || busy) return false;
    other = to;
    place(0, false);
    void wrap.offsetWidth;
    settle(true);
    return true;
  };

  if (!framed) {
    addEventListener("message", (e) => {
      if (e.origin !== location.origin || view === own || e.source !== frames[view]?.contentWindow || busy) return;
      const m = e.data || {};
      if (m.t === "move") drag(m.d);
      else if (m.t === "end") settle(!!m.go);
      else if (m.t === "go" && !slide(m.to) && PAGES[m.to]) location.assign(PAGES[m.to]);  // not loaded yet
    });
    addEventListener("popstate", () => { const i = index(location.pathname); if (node(i) && ready(i)) setView(i); else location.reload(); });
    addEventListener("pageshow", (e) => { if (e.persisted) setView(view); });  // back from another site via the bfcache
  }

  // ── links to another tab never reload ──────────────────────────────
  addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest("a[href]");
    if (!a || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || a.target) return;
    const u = new URL(a.href, location.href);
    if (u.origin !== location.origin || !PAGES.includes(u.pathname)) return;
    const to = PAGES.indexOf(u.pathname);
    if (framed) {
      e.preventDefault();
      if (to !== own) parent.postMessage({ t: "go", to }, location.origin);
    } else if (slide(to)) {
      e.preventDefault();
    }
  }, true);

  // ── the finger ─────────────────────────────────────────────────────
  // Not from controls, open sheets, sideways scrollers (the region chips, wide tables) or the screen
  // edges, where the phone's own back and forward swipes live.
  const scrollsSideways = (n) => {
    for (; n && n !== wrap; n = n.parentElement) {
      if (n.scrollWidth > n.clientWidth + 1 && /auto|scroll/.test(getComputedStyle(n).overflowX)) return true;
    }
    return false;
  };
  const eligible = (e) => e.pointerType === "touch" && e.isPrimary && !document.querySelector("dialog[open]") && !busy
    && e.clientX > 20 && e.clientX < innerWidth - 20 && (!window.visualViewport || visualViewport.scale < 1.01)
    && !e.target.closest("input, select, textarea") && !scrollsSideways(e.target);

  let quietUntil = 0;
  addEventListener("click", (c) => { if (c.timeStamp < quietUntil) { c.stopPropagation(); c.preventDefault(); } }, true);

  const move = (d) => { if (framed) parent.postMessage({ t: "move", d }, location.origin); else drag(d); };
  const end = (go) => { if (framed) parent.postMessage({ t: "end", go }, location.origin); else settle(go); };

  let g = null;  // the gesture: start point, lock ("x" sideways, "y" a scroll), last move for the flick
  wrap.addEventListener("pointerdown", (e) => {
    g = eligible(e) ? { id: e.pointerId, x0: e.clientX, y0: e.clientY, lock: "", dx: 0, t: e.timeStamp, v: 0 } : null;
  });
  wrap.addEventListener("pointermove", (e) => {
    if (!g || e.pointerId !== g.id || g.lock === "y") return;
    const dx = e.clientX - g.x0, dy = e.clientY - g.y0;
    if (!g.lock) {
      if (Math.abs(dx) < 10 && Math.abs(dy) < 10) return;
      g.lock = Math.abs(dx) > Math.abs(dy) * 1.2 ? "x" : "y";
      if (g.lock === "y") return;
      wrap.setPointerCapture(e.pointerId);
    }
    const w = innerWidth;
    // toward a neighbouring tab it follows the finger; past either end it barely gives
    const d = toward(own, dx) !== null ? Math.max(-w, Math.min(w, dx)) : dx * 0.08;
    g.v = (d - g.dx) / Math.max(1, e.timeStamp - g.t);
    g.dx = d;
    g.t = e.timeStamp;
    move(d);
  });
  const release = (e) => {
    if (!g || e.pointerId !== g.id) return;
    const was = g;
    g = null;
    if (was.lock !== "x") return;
    const v = e.timeStamp - was.t < 100 ? was.v : 0;  // a finger that paused before lifting isn't flicking
    const way = Math.sign(was.dx);
    const go = e.type === "pointerup" && toward(own, was.dx) !== null
      && (Math.abs(was.dx) > innerWidth / 3 || (v * way > 0.45 && Math.abs(was.dx) > 30));
    quietUntil = e.timeStamp + 400;  // the lift must not also open the row under the finger
    end(go);
  };
  wrap.addEventListener("pointerup", release);
  wrap.addEventListener("pointercancel", release);
})();

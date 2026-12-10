// Added page: reads /added.json and draws what joined Game Pass and PS Plus as a line of dates,
// newest first, with the dated arrivals still to come above today.
// Data is untrusted text: everything goes in through textContent, never innerHTML.
(async () => {
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  };
  const store = {
    get: (k, d) => { try { return localStorage.getItem(`harbinger.added.${k}`) ?? d; } catch (e) { return d; } },
    set: (k, v) => { try { localStorage.setItem(`harbinger.added.${k}`, v); } catch (e) {} },
  };
  const ago = (iso) => {
    const s = (Date.now() - new Date(iso)) / 1000;
    if (s < 3600) return `${Math.max(1, Math.round(s / 60))}m ago`;
    if (s < 86400) return `${Math.round(s / 3600)}h ago`;
    const d = Math.round(s / 86400);
    return d === 1 ? "yesterday" : `${d} days ago`;
  };

  $("theme").addEventListener("click", () => {
    const root = document.documentElement;
    const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = dark ? "light" : "dark";
    document.querySelectorAll("meta[name=theme-color]").forEach((m) => { m.content = dark ? "#fcfcfa" : "#131311"; });
    try { localStorage.setItem("theme", root.dataset.theme); } catch (e) {}
  });

  // After a tab swipe the preview frame has just fetched this file: draw from that copy (swipe.js).
  let data;
  try {
    let text = null, hot = false;
    try { if (Date.now() - Number(sessionStorage.getItem("harbinger.swiped")) < 10000) { text = sessionStorage.getItem("harbinger.json.added"); hot = text !== null; } } catch (e) {}
    const fresh = async () => {
      const r = await fetch("/added.json", { cache: "no-cache" });
      if (!r.ok) throw new Error(r.status);
      const body = await r.text();
      try { sessionStorage.setItem("harbinger.json.added", body); } catch (e) {}
      return body;
    };
    if (hot) fresh().then((b) => { if (b !== text) location.reload(); }, () => {});
    else text = await fresh();
    data = JSON.parse(text);
  } catch (e) {
    $("meta").textContent = "No data yet. The first ingest hasn't run.";
    return;
  }

  const DAY = 864e5;
  const now = new Date();
  const T0 = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  const t = (s) => Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10));
  const fmt = (ms) => new Date(ms).toLocaleDateString("en-US", {
    month: "short", day: "numeric", timeZone: "UTC", ...(new Date(ms).getUTCFullYear() !== new Date(T0).getUTCFullYear() ? { year: "numeric" } : {}),
  });
  $("meta").textContent = `The last ${data.months} months · updated ${ago(data.generated_at)}`;

  const LOGO = window.LOGO;  // logos.js
  const SERVICE = { xbox: ["Game Pass", "xbox"], ps: ["PS Plus", "playstation"] };
  const plan = (r) => `${SERVICE[r.svc][0]} ${r.tier}`;
  const coverUrl = (r) => (/^\/art\/[0-9a-f]{16}\.(jpg|png)$/.test(r.art || "") ? `${r.art}?v=2` : null);
  const cover = (r, cls) => {
    const box = el("div", cls);
    const url = coverUrl(r);
    if (url) { const i = el("img"); i.src = url; i.alt = ""; i.loading = "lazy"; box.appendChild(i); }
    else { box.classList.add("blank"); box.appendChild(el("span", null, r.game)); }
    return box;
  };
  const logo = (name) => {
    const NS = "http://www.w3.org/2000/svg", svg = document.createElementNS(NS, "svg"), path = document.createElementNS(NS, "path");
    svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("aria-hidden", "true");
    path.setAttribute("d", LOGO[name][1]); svg.appendChild(path);
    return svg;
  };
  // the scores, drawn as on the board (harbinger.js)
  const mcBox = (r) => {
    if (r.mc == null) return el("span", "mc none", "--");
    const n = Math.round(r.mc), b = el("span", `mc ${n >= 75 ? "good" : n >= 50 ? "mixed" : "bad"}`, String(n));
    b.title = "Metacritic";
    return b;
  };
  const userBox = (r) => {
    const steam = r.rating != null, ps = !steam && r.us != null;
    if (!steam && !ps) return null;
    const v = steam ? r.rating : r.us * 10;
    const b = el("span", `us ${steam ? "steam" : "ps"} ${v >= 70 ? "pos" : v >= 40 ? "mix" : "neg"}`);
    b.appendChild(logo(steam ? "steam" : "playstation"));
    b.appendChild(el("b", null, steam ? String(r.rating) : r.us.toFixed(1)));
    return b;
  };
  const tasteBox = (r) => (r.taste == null ? null : el("span", `tk ${r.taste >= 3.75 ? "hi" : r.taste >= 3.25 ? "mid" : "lo"}`, `★${r.taste.toFixed(1)}`));

  // the next exit on the service this row is about, if the model or the sheet has one
  const leaves = (r) => {
    const lv = r.svc === "ps" ? r.ps_leaves : r.gp_leaves;
    if (!lv || t(lv[0]) < T0) return "";
    return lv[1] === "Confirmed" ? `${fmt(t(lv[0]))}, confirmed` : `${fmt(t(lv[0]))}, ${Math.round((lv[2] || 0) * 100)}% likely`;
  };

  const dlg = $("detail");
  const open = (r) => {
    $("d-cover").replaceChildren(cover(r, "big"));
    $("d-name").textContent = r.game;
    $("d-svc").textContent = [plan(r), r.system].filter(Boolean).join(" · ");
    const facts = [[t(r.date) > T0 ? "Arrives" : "Added", fmt(t(r.date))]];
    if (r.above) facts.push(["Your plan", `Needs ${plan(r)}`]);
    if (r.owned) facts.push(["You", "Own it already"]);
    facts.push(["To 100%", r.hours == null ? "Unknown" : `${r.hours} h`]);
    if (leaves(r)) facts.push(["Could leave", leaves(r)]);
    if (r.mc != null) facts.push(["Metacritic", String(Math.round(r.mc))]);
    if (r.rating != null) facts.push(["Steam reviews", `${r.rating}% positive of ${r.reviews.toLocaleString()}`]);
    if (r.us != null) facts.push(["PlayStation users", `${r.us.toFixed(1)} of 10`]);
    if (r.taste != null) facts.push(["For you", `${r.taste.toFixed(1)} of 5 stars`]);
    if (r.genre) facts.push(["Genre", r.genre]);
    if (r.year) facts.push(["Released", String(r.year)]);
    $("d-facts").replaceChildren(...facts.flatMap(([k, v]) => [el("dt", null, k), el("dd", null, v)]));
    dlg.showModal();
    window.sheetTrailer($("d-trailer"), r.trailer);
  };
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });

  const draw = () => {
    const q = $("q").value.trim().toLowerCase(), fs = $("fs").value;
    const rows = data.rows.filter((r) => (!q || r.game.toLowerCase().includes(q)) && (!fs || r.svc === fs));
    const days = new Map();
    rows.forEach((r) => { if (!days.has(r.date)) days.set(r.date, []); days.get(r.date).push(r); });  // already newest first
    const host = $("added");
    $("empty").hidden = rows.length > 0;
    host.replaceChildren(...[...days].map(([date, its]) => {
      const n = Math.round((t(date) - T0) / DAY);
      const grp = el("div", "m-group"), head = el("div", "m-date");
      if (n > 0) head.appendChild(el("small", null, "Coming"));
      head.appendChild(el("b", null, fmt(t(date))));
      head.appendChild(el("span", null, n === 0 ? "today" : n === 1 ? "tomorrow" : n === -1 ? "yesterday" : n > 0 ? `in ${n} days` : `${-n} days ago`));
      grp.appendChild(head);
      const line = el("div", "m-line");
      its.forEach((r) => {
        const [name, mark] = SERVICE[r.svc];
        const row = el("div", `m-row p-${r.svc}${r.above ? " dim" : ""}`);
        row.tabIndex = 0;
        const stop = el("span", `stop ${mark}`); stop.title = name; stop.appendChild(logo(mark)); row.appendChild(stop);
        const plate = el("div", "m-plate"); plate.appendChild(cover(r, "cv m-cv")); row.appendChild(plate);
        const info = el("div", "m-info"), top = el("div", "m-title"), sub = el("div", "m-facts");
        top.appendChild(el("span", "gn", r.game));
        info.appendChild(top);
        sub.appendChild(mcBox(r));
        const us = userBox(r); if (us) sub.appendChild(us);
        const tk = tasteBox(r); if (tk) sub.appendChild(tk);
        sub.appendChild(el("span", "tx", [[r.genre, r.year].filter(Boolean).join(" "), r.owned ? "You own it" : ""].filter(Boolean).join(" · ")));
        info.appendChild(sub);
        row.appendChild(info);
        const fit = el("div", "m-fit"), ft = el("span", "ft solo");
        ft.appendChild(el("b", null, r.hours == null ? "?" : `${r.hours}h`));
        ft.appendChild(document.createTextNode(r.system ? ` · ${r.system}` : ""));
        fit.appendChild(ft);
        row.appendChild(fit);
        row.appendChild(el("div", "m-rm", r.joined ? `Now on ${r.tier}` : plan(r)));
        row.addEventListener("click", () => open(r));
        row.addEventListener("keydown", (e) => { if (e.key === "Enter") open(r); });
        line.appendChild(row);
      });
      grp.appendChild(line);
      return grp;
    }));
    // like the board: the page lands on what has arrived, with a peek at what is still coming above
    const coming = rows.filter((r) => t(r.date) > T0).length;
    const first = [...days.keys()].findIndex((d) => t(d) <= T0);
    if (coming && first > 0) {
      const peek = el("button", "m-peek", `↑ ${coming} coming soon`);
      peek.type = "button";
      peek.addEventListener("click", () => host.firstChild.scrollIntoView({ behavior: "smooth", block: "start" }));
      host.children[first].before(peek);
    }
  };

  $("fs").value = store.get("fs", "");
  $("q").addEventListener("input", draw);
  $("fs").addEventListener("input", () => { store.set("fs", $("fs").value); draw(); });
  draw();
  const peek = $("added").querySelector(".m-peek");
  if (peek) scrollTo({ top: peek.getBoundingClientRect().top + scrollY - 6 - (parseFloat(getComputedStyle(document.body, "::before").height) || 0) });
})();

// The play-time rules and the halo, shared by the board and the library. The first five rules mirror
// harbinger/model.py (hours_available, verdict, start_by, urgency) so the page can count against the
// viewer's today; tests/test_rules.py runs both over the same cases, so change them together.
// Dates are UTC midnights in ms; `hours` is null when unknown.
(() => {
  const DAY = 864e5;
  // play = the [play] table of config.toml, T0 = today
  window.playRules = (play, T0) => {
    const days = (exit) => Math.round((exit - T0) / DAY);
    const avail = (exit) => Math.max(0, days(exit)) / 7 * play.hours_per_week;
    const startBy = (exit, hours) => exit - (Math.ceil(hours / play.hours_per_week) + play.buffer_weeks) * 7 * DAY;
    const fit = (exit, hours) => (hours == null ? "unk" : hours <= avail(exit) * play.doable_share ? "ok" : hours <= avail(exit) ? "tight" : "late");
    const urgency = (exit, hours) => {
      if (hours == null) return "Hours unknown";
      if (hours > avail(exit)) return "Too late";
      const sb = startBy(exit, hours);
      if (sb <= T0) return "Start now";
      if (sb <= T0 + play.soon_weeks * 7 * DAY) return `Start within ${play.soon_weeks} wks`;
      return "Comfortable";
    };
    // The halo's colour, from s = hours you have / hours needed (owner, 2026-10-10): green at 1.5x and up,
    // yellowing to pure yellow at 1.0x (just enough), then orange to red at 0.5x and below. null = grey.
    const hue = (exit, hours) => {
      if (hours == null) return null;
      const s = avail(exit) / Math.max(0.1, hours);
      if (s >= 1.5) return GREEN;
      if (s >= 1) return Math.round(YELLOW + (GREEN - YELLOW) * (s - 1) / 0.5);
      if (s > 0.5) return Math.round(YELLOW * (s - 0.5) / 0.5);
      return 0;
    };
    return { days, avail, startBy, fit, urgency, hue };
  };

  const GREEN = 140, YELLOW = 55;
  const hsl = (h, a = 1) => (h == null ? `hsl(40 6% 62% / ${a})` : `hsl(${h} 85% 55% / ${a})`);
  // The halo as a box-shadow: how bright the glow is says how likely the game leaves (full at 60% and up); a
  // confirmed exit is a solid ring instead. `backup` = you have it elsewhere, so it fades.
  const shadow = (h, confirmed, p, backup) => {
    if (confirmed) return `0 0 0 3px ${hsl(h, backup ? 0.55 : 1)}, 0 0 10px 1px ${hsl(h, backup ? 0.15 : 0.45)}`;
    const k = Math.min(1, (p ?? 0) / 0.6);
    return `0 0 ${Math.round(4 + 18 * k)}px ${Math.round(3 * k)}px ${hsl(h, (backup ? 0.1 : 0.2) + (backup ? 0.25 : 0.7) * k)}`;
  };
  window.HALO = { GREEN, hsl, shadow };
})();

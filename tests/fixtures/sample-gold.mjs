/**
 * Vite plugin: replaces data/gold/{upcoming,calendar}.json with a fixed sample
 * season, so E2E tests don't depend on which series happen to be racing.
 * Enabled by SAMPLE_DATA=1 (see astro.config.mjs).
 *
 * The schedule is fixed but anchored to build time, because the pages and specs
 * compare against the real clock. Every weekend runs sessions at -26h, -20h and
 * +22h around its anchor, so the weekend at week 0 is always half finished.
 */
const HOUR = 3_600_000;
const SERIES = ['f1', 'motogp', 'wec', 'indycar', 'nascar', 'wsbk'];
const SESSIONS = [['Practice', -26], ['Qualifying', -20], ['Race', 22]];
const iso = ms => new Date(ms).toISOString().replace('.000Z', 'Z');

export function sampleGold(now = Date.now()) {
  const anchor = Math.floor(now / HOUR) * HOUR;
  const events = [];
  for (let week = -6; week <= 8; week++) {
    SERIES.forEach((seriesId, i) => {
      // f1 + motogp share even weeks (incl. week 0); the others alternate around them.
      if (Math.abs(week) % 2 !== (i < 2 ? 0 : i % 2)) return;
      const sessions = SESSIONS.map(([type, offset]) => {
        const start = anchor + (week * 168 + offset) * HOUR;
        return { type, startTimeUTC: iso(start), endTimeUTC: iso(start + HOUR) };
      });
      events.push({
        id: `${seriesId}-sample-w${week}`,
        seriesId,
        eventName: `Sample ${seriesId} round ${week + 7}`,
        round: week + 7,
        circuit: { name: 'Circuit Zandvoort', city: 'Zandvoort', country: 'Netherlands', countryCode: 'NL', lat: 52.3888, lng: 4.5409 },
        sessions,
        dateStart: sessions[0].startTimeUTC.slice(0, 10),
        dateEnd: sessions.at(-1).startTimeUTC.slice(0, 10),
      });
    });
  }
  // One round with a confirmed date but no published timetable ("Times TBC").
  const last = events.at(-1);
  events.push({
    ...last,
    id: 'wec-sample-tbc',
    seriesId: 'wec',
    eventName: 'Sample round with times TBC',
    sessions: [{ type: 'Race', startTimeUTC: '1900-01-01T00:00:00Z' }],
  });
  const feed = list => ({ generated: iso(anchor), season: new Date(now).getUTCFullYear(), eventCount: list.length, sources: SERIES, events: list });
  return {
    calendar: feed(events),
    upcoming: feed(events.filter(e => Date.parse(e.sessions.at(-1).endTimeUTC ?? `${e.dateEnd}T23:59:59Z`) > now)),
  };
}

export function sampleGoldPlugin() {
  const gold = sampleGold();
  return {
    name: 'sample-gold',
    enforce: 'pre',
    load(id) {
      const name = id.match(/\/data\/gold\/(upcoming|calendar)\.json$/)?.[1];
      return name ? JSON.stringify(gold[name]) : undefined;
    },
  };
}

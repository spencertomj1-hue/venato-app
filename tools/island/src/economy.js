// Sky Island economy: what the island looks like and what you can afford, from what you did in Venato.
//
// Two kinds of growth, on purpose (see the research notes in README.md):
//  1. The island itself grows from what you actually do: land from confirmed days, the knowledge tower
//     from study hours, wild flowers from habit ticks, a waterfall once you've focused. Nobody buys these:
//     they're feedback, not pay.
//  2. Credits buy decorations and clothes for your animal. They come from the same real actions, and
//     milestone gifts arrive as surprises.
// Bad days don't destroy anything: they bring weather (fog and weeds) that clears when you confirm a day.

import CATALOGUE from "../../../venato/ui/components/island_catalogue.json";

export { CATALOGUE };

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

// stats: { confirmedDays, habitTicks, focusMinutes, todosDone, studyHours, weeksReviewed,
//          week: { confirmed, missed, distractedHours, followedPct } }
export function earned(stats) {
  const e = CATALOGUE.earn;
  return Math.floor(
    (stats.confirmedDays || 0) * e.confirm_day +
    (stats.habitTicks || 0) * e.habit_tick +
    Math.floor((stats.focusMinutes || 0) / 15) * e.focus_15min +
    (stats.todosDone || 0) * e.todo_done +
    Math.floor(stats.studyHours || 0) * e.study_hour +
    (stats.weeksReviewed || 0) * e.week_reviewed);
}

export function itemCost(key) {
  const it = CATALOGUE.items.find((i) => i.key === key) || CATALOGUE.wear.find((i) => i.key === key);
  return it ? it.cost : null;
}

// The gifts you've reached (free items, placed for you).
export function giftsReached(stats) {
  return CATALOGUE.gifts.filter((g) => (stats.confirmedDays || 0) >= g.at_days);
}

// How the island looks: { radius, towerFloors, wildFlowers, waterfall, fog (0..1), weeds, windSpeed }.
export function world(stats) {
  const w = stats.week || {};
  const fog = clamp(0.18 * (w.missed || 0) + 0.12 * (w.distractedHours || 0) - 0.08 * (w.confirmed || 0), 0, 0.85);
  return {
    radius: 3.0 + clamp(stats.confirmedDays || 0, 0, 40) * 0.055,
    towerFloors: clamp(Math.floor((stats.studyHours || 0) / 4), 0, 8),
    wildFlowers: clamp(stats.habitTicks || 0, 0, 36),
    waterfall: (stats.focusMinutes || 0) >= 25,
    fog,
    weeds: fog > 0.05 ? clamp(w.missed || 0, 0, 7) : 0,
    windSpeed: 0.2 + clamp((w.followedPct ?? 50) / 100, 0, 1) * 1.6,
  };
}

// A sentence from your animal about the week.
export function animalSays(stats, name) {
  const w = stats.week || {};
  const wd = world(stats);
  if (wd.fog > 0.35) return `It's foggy out here... confirm today on the timetable and the sun comes back.`;
  if ((w.confirmed || 0) >= 5) return `${w.confirmed} days confirmed this week! The island loves it.`;
  if (wd.towerFloors > 0) return `Our knowledge tower has ${wd.towerFloors} floor${wd.towerFloors === 1 ? "" : "s"}. Every 4 hours of study adds one.`;
  if ((stats.confirmedDays || 0) === 0) return `Hi, I'm ${name || "your buddy"}! Confirm a day in Venato and our island grows.`;
  return `Every day you confirm, our island grows a little.`;
}

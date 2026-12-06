// The rules for spending, gifts and the animal, for the standalone demo. (Inside Venato the same rules run in
// Python, venato/blocks/island.py, against the real database; these two must agree.)

import { CATALOGUE, earned, giftsReached, itemCost } from "./economy.js";

export const credits = (g) => earned(g.stats) - (g.spent || 0);

// Apply one action to a game {stats, theme, animal, items, owned, spent, gifts}. Returns {game, message}.
export function apply(game, action) {
  const g = structuredClone(game);
  let message = "";
  if (action.type === "buy") {
    const cost = itemCost(action.item);
    if (cost == null || g.items[action.slot] || action.slot < 0 || action.slot > 7) return { game, message: "That spot isn't free." };
    if (credits(g) < cost) return { game, message: "Not enough credits yet." };
    g.items[action.slot] = action.item;
    g.spent += cost;
  } else if (action.type === "buy_wear") {
    const cost = itemCost(action.item);
    if (cost == null || credits(g) < cost) return { game, message: "Not enough credits yet." };
    g.owned = [...new Set([...(g.owned || []), action.item])];
    g.spent += cost;
    g.animal.wear = action.item;
  } else if (action.type === "remove") {
    delete g.items[action.slot];
  } else if (action.type === "animal") {
    const a = action.animal || {};
    const wearOk = a.wear === "none" || (g.owned || []).includes(a.wear) || itemCost(a.wear) === 0;
    g.animal = {
      species: CATALOGUE.species.includes(a.species) ? a.species : g.animal.species,
      colour: CATALOGUE.colours.includes(a.colour) ? a.colour : g.animal.colour,
      wear: wearOk ? a.wear : g.animal.wear,
      name: (a.name ?? g.animal.name ?? "").slice(0, 20),
    };
  } else if (action.type === "theme") {
    if (action.theme === "mountain" || action.theme === "beach") g.theme = action.theme;
  }
  // Gifts: free items for milestones, placed on the first free spot (a surprise, not a price).
  for (const gift of giftsReached(g.stats)) {
    if ((g.gifts || []).includes(gift.at_days)) continue;
    const free = [0, 1, 2, 3, 4, 5, 6, 7].find((i) => !g.items[i]);
    g.gifts = [...(g.gifts || []), gift.at_days];
    if (free !== undefined) g.items[free] = gift.item;
    message = gift.text;
  }
  return { game: g, message };
}

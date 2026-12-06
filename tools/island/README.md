# Sky Island (3D)

The source of the Sky Island block's 3D page. Running Venato needs **no Node**: the built file
`venato/ui/components/island_component.js` is committed. Rebuild only after changing `src/`:

```bash
cd tools/island && npm install && npm run build
```

That writes the Venato component and `dist/sky-island-demo.html`, a standalone demo (one file, works offline;
buttons stand in for using Venato, saved in the browser).

| File | What it is |
|---|---|
| `src/look.js` | The look: 3-band toon shading, warm brown outlines (inverted hull), pastel colours |
| `src/animal.js` | Chibi animals (8 species, 8 coats, 5 things to wear), built from simple shapes |
| `src/scene.js` | The floating island, Peak District / Cornwall themes, buildings, weather, camera, taps |
| `src/ui.js` | Panels: credits, shop, My animal, Island, help |
| `src/economy.js` | How stats become credits and island growth (shop and rates: `venato/ui/components/island_catalogue.json`) |
| `src/game.js` | Spending and gift rules for the demo. **Must match** `venato/blocks/island.py`, which runs them in Venato |
| `src/component.js` / `src/standalone.js` | The two entry points |

## Design choices, and why

- **Growth is feedback, credits are extras.** Land, the knowledge tower, wild flowers and the waterfall grow from
  real actions and can't be bought. Expected, per-task tangible rewards tend to undermine intrinsic motivation
  (Deci, Koestner & Ryan 1999, meta-analysis of 128 studies: all expected rewards undermined free-choice intrinsic
  motivation, while positive feedback enhanced it, d = 0.33; https://doi.org/10.1037/0033-2909.125.6.627), so
  the island mostly *shows* progress, and milestone gifts arrive as surprises.
- **Bad days bring weather, not damage.** Missed blocks and distracted time add fog and weeds; confirming a day
  clears them. Nothing built is ever taken away. In a 12-week study of 96 people, "missing one opportunity to perform
  the behaviour did not materially affect the habit formation process" (Lally et al. 2010, https://doi.org/10.1002/ejsp.674).
- **Rewards aren't what builds the habit.** In a 4-week study with a review of 115 habit apps, reminders supported
  repetition but hindered habit development, event-based cues increased automaticity, and positive reinforcement
  was ineffective (Stawarz, Cox & Blandford 2015, https://doi.org/10.1145/2702123.2702230). Credits keep it fun;
  the next step for habits is cues tied to routines ("after lunch").
- **Story and social.** In a meta-analysis of gamified learning, game fiction and social interaction were significant
  moderators of behavioural effects (g = 0.25 overall; Sailer & Homner 2020, Educ Psychol Rev 32:77–112, https://doi.org/10.1007/s10648-019-09498-w). Next: visit teammates'
  islands (the Planner type share codes could carry an island too).
- **Credits come from actions, not from opening the app.**

Three.js (MIT licence) is bundled into the built files; its licence notice is kept at the end of each.

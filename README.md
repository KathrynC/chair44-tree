# Chair44 Christmas tree

A Christmas tree created from 488 seven-cube chairs, laid down by the 3D chair substitution rule. A simulated annealer decides which chairs light up. When it runs hot the lights churn. As it cools they freeze into a sparse pattern in which no two lit neighbours share a colour. Then it reheats and starts again.

<p align="center"><img src="video/chair44_tree.gif" width="480" alt="The Chair44 Christmas tree turning slowly: a cone of seven-cube chairs whose lights flicker in red, gold, blue and white while the annealer is hot, then settle into a sparse pattern as it cools."></p>

**Live page:** https://kathrync.github.io/chair44-tree/ (drag to orbit)
**Videos:** [`video/chair44_tree_portrait.mp4`](video/chair44_tree_portrait.mp4) (1080×1350) and [`video/chair44_tree_square.mp4`](video/chair44_tree_square.mp4) (1080×1080), each 32 s, two annealing cycles.

By Kathryn Cramer, made with Claude (claude.ai) and Claude Code, December 2026.

## Backstory

From Kathryn Cramer's Bluesky post, 12 December 2026:

<p><img src="photos/tree_2020.jpg" width="48%" alt="An 11-foot Christmas tree in a studio, built from interlocking curved panels spray-painted in bright greens, reds, oranges, yellows and blues with stencilled hands, polka dots and townhouses, lit by hanging coloured lamps and a purple LED strip at its base."> <img src="photos/kathryn_2020.jpg" width="48%" alt="Kathryn Cramer, in a bear-face mask, blue headphones and an arm sling, taking a mirror selfie while sitting cross-legged in front of the painted panels of the tree."></p>

> Backstory on the tessellation Christmas Tree. In 2020, at The Juncyards in Toronto, and during the deep pandemic made an 11 ft high Christmas tree from spray painted room divider tiles. And just after I finished it, I shattered my elbow falling on the ice. Took 6 weeks.

## What it is

- **Tiling.**
  - A chair is a 2×2×2 block of cubes with one octant missing (7 unit cubes).
  - Each substitution step splits a chair into 8 half-size chairs: one in the centre with the same orientation, and seven in the octants with their notches turned toward the centre.
  - Four levels give 4,096 chairs. The tree keeps the 488 whose centres fall inside a tiered cone, plus a short trunk.
- **Seams.** Faces are inset where two different chairs meet, so every chair stays visible.
- **Lights.**
  - Metropolis annealing runs on the contact graph of the 261 surface chairs. Each chair is dark, red, gold, blue or white.
  - The energy rewards lit chairs and penalises lit neighbours, more heavily when they share a colour.
  - The temperature falls from 3.0 to 0.18 over a 16-second cycle, then reheats.

**After Chair44.** The tile here is the plain, undecorated chair. Chair44 itself is the chair *with face decorations*, and the decorations are what make it a strongly aperiodic monotile:
- Ioannis Tsiokos, "A Strongly Aperiodic Monotile in Three Dimensions", [arXiv:2609.19214](https://arxiv.org/abs/2609.19214) (2026)
- Felix Flicker, "Matching Rules for a Three-Dimensional Strongly Aperiodic Monotile", [arXiv:2609.23783](https://arxiv.org/abs/2609.23783) (2026)
- Tsiokos's repository, with the exact solid, verification code and Lean formalisation: [ioannist/six-birds-tiles](https://github.com/ioannist/six-birds-tiles)

## Photosensitivity

- **The videos pass a strict flash check.** No 32-pixel tile changes luminance more than 3 times per second. They also pass the WCAG 2.3.1 general-flash test (`video/flash_check_*.txt`). The README animation (`video/chair44_tree.gif`, 16 s, 15 fps, frames blended and the loop seam crossfaded) passes both, checked over three consecutive loops.
- **The live page uses the same settings,** with two changes from the first version:
  - a lit chair that changes colour no longer dips to dark for an instant;
  - lights fade at 4 per second instead of 14.
- **The live page's sliders are capped** at the settings that were checked.

## Files

| file | what |
|---|---|
| `index.html` | the live page: a single file, three.js 0.160 from a CDN |
| `video/` | the rendered videos and their flash-check reports |
| `tools/record.mjs` | records the page as video, frame by frame, on a virtual clock with a seeded random generator, so renders are reproducible |
| `blender/chair44_tree.py` | a Blender build of the same tree (Cycles/EEVEE), with its plan |

**Recording:**
```
cd tools && npm install && npx playwright-core install chromium
node record.mjs                              # 1080x1350, 32 s, -> tools/tree.mp4
W=1080 H=1080 OUT=square.mp4 node record.mjs
```

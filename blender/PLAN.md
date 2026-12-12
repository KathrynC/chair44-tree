# Chair44 Christmas tree: Blender prototype plan

For Claude Code on the Mac Studio. `chair44_tree.py` already runs end to end. It was tested against the `bpy` 5.0 module on Linux with Cycles on the CPU, and the result is in `still_0200.png`. The tasks below are about making it look good on real hardware and moving it closer to the actual Chair44 tile.

## What the script does

1. **Tiling.** It builds a 3D chair substitution: a 2×2×2 block with one octant missing, which is 7 unit cubes. Each substitution step splits a chair into 8 half-size chairs. One goes in the centre with the same orientation, and the other seven sit one per octant with their notches pointing toward the centre. Four levels give 4,096 chairs.
2. **Carving.** It keeps the chairs whose centroid falls inside a tiered cone (488 chairs), plus a short trunk.
3. **Geometry.** Each chair is a single mesh. Its faces are inset 0.045 at edges it shares with another chair, which makes the seams visible. Each surface chair becomes its own object (261 of them), so it can carry its own animated `glow` and `color`. The interior chairs are merged into `TreeCore`.
4. **Annealing.** It runs Metropolis on the contact graph between surface chairs. Each chair has five states: dark, red, gold, blue or white. The energy rewards lit chairs, penalises lit neighbours (more heavily when they share a colour), and adds a soft budget of about 28% lit. The temperature drops from 3.0 to 0.18 over a 10-second loop and then reheats. One warm-up loop runs first so the animation loops seamlessly.
5. **Animation.** Per-frame glow values become keyframes on the custom property `["glow"]`, interpolated linearly. Colour changes are keyed on `obj.color` with constant interpolation. One shared material reads them through Attribute (Object) and Object Info. The star chair spins, and the camera orbits once per loop.
6. **Output.** It saves `chair44_tree.blend`. It can also render an MP4 loop or a PNG still, with a Fog Glow pass in the compositor.

## Commands

```
# check the pure-Python parts (no Blender needed)
python3 chair44_tree.py --dry-run

# build the .blend only
/Applications/Blender.app/Contents/MacOS/Blender -b -P chair44_tree.py -- --out ~/Desktop/chair44

# test still on the Metal GPU, then the full loop
... -- --engine cycles --samples 64 --still 120
... -- --engine cycles --samples 128 --render            # 240 frames, 1080x1350 H.264
... -- --render                                          # EEVEE, much faster
```

## Tasks for Claude Code, in order

1. **Smoke test on the Mac.** Find the Blender version, run `--dry-run`, build the .blend, and render `--still 120` with both EEVEE and Cycles on Metal. Fix any API drift. The script already handles 4.x vs 5.x differences for layered actions (`keyframe_new_interpolation_type`), the compositor (`compositing_node_group`) and the Glare node's inputs.
2. **Look development.** Make a contact sheet of stills, then tune:
   - The bulbs wash out toward white. Try emission 1.2–2.0 and a higher Glare threshold, or route emission through a separate colour-only shader.
   - Use darker greens with more variation, and possibly a slight bevel (a Bevel modifier, width 0.01) so the seams catch light.
   - Swap the flat ground for snow, and add a world HDRI or a faint starfield.
3. **Animation.** Render a 2-second test (`--frames 48`) and watch whether the blinks read clearly. The things to adjust are `sweeps_per_sec`, `glow_rate`, `t_cold` (raise it slightly if the cold phase looks frozen) and the 0.03 keyframe threshold.
4. **Chair44 decorations.** The current tile is the undecorated 7-cube chair. Read the Tsiokos Chair44 paper's face-decoration spec (square-pyramid features on the exposed panels) and implement it in `faces_for()`, behind the `bumps` flag. After that, check whether the substitution tiling satisfies the decorated matching rules. If it doesn't, document the difference rather than forcing it.
5. **Hierarchy option.** Add a mode that colours by supertile (level-1 or level-2 parents), so the nested hierarchy shows. A further option is to anneal at the supertile level, where clusters blink together.
6. **Deliverables.** Write the MP4 loop and a 1080×1080 square version for social posts to `~/Desktop/chair44/`, and save a short notes file with the final parameters.

## Acceptance

- The loop is seamless (frame 239 flows into frame 0), and individual chairs stay legible through the seams.
- In the cold phase about a quarter to a third of the surface chairs are lit, with very few same-colour neighbours. In the hot phase the lights visibly churn.
- One command rebuilds everything from scratch.

## Notes

- Coordinates are y-up in the tiling and converted to Blender's z-up in `to_blender()` (scale 0.1, so the tree is about 3.4 m tall).
- A browser version of the same idea, using three.js and the same annealer minus the lit budget, is at https://claude.ai/artifact/GThMnoqyZJ7awYLJhoCivG. It's useful as a quick parameter playground.

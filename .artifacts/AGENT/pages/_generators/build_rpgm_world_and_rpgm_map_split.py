"""Generator for ../rpgm-world-and-rpgm-map-split.ipynb (run with python3)."""
import sys, json, os

sys.path.insert(0, os.path.expanduser("~/.claude-glitcj/skills/high"))
from render_dot import dot_md, dot_png

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "rpgm-world-and-rpgm-map-split.ipynb")

D = '''
digraph {
  rankdir=TB; nodesep=0.4; ranksep=0.55;
  node [shape=box, style="rounded,filled", fillcolor="#f4f4f4", color="#888888", fontname="Helvetica", fontsize=11];
  edge [fontname="Helvetica", fontsize=10];

  world [label="_RPGM = the world (one .tscn, logic)\\l- knows which map the player is in\\l- collision checks, save and load\\l- wakes and sleeps maps\\l", fillcolor="#d4f4dd", color="#3c9a5f"];
  once  [label="Player, camera\\lexist once, owned by the world\\l"];
  map_a [label="_RPGM_Map A (awake, player is here)\\l- its TileMapLayers (direct children)\\l- its events\\l- map settings as exports\\l", fillcolor="#d4f4dd", color="#3c9a5f"];
  map_b [label="_RPGM_Map B (asleep)\\l- its TileMapLayers\\l- its events\\l- map settings as exports\\l", fillcolor="#d4f4dd", color="#3c9a5f"];
  ask   [label="every lookup now needs:\\lwhich map?\\l", fillcolor="#fff3b0", color="#c9a400"];
  bad   [label="world-wide search by name\\l(\\"L1 Base\\", an event name)\\lnow matches one node per map\\l", fillcolor="#f9d0d0", color="#c0392b"];

  world -> once  [label="child"];
  world -> map_a [label="child"];
  world -> map_b [label="child"];
  map_a -> ask [style=dashed];
  map_b -> ask [style=dashed];
  ask -> bad [label="if skipped"];
}
'''

CELL = """# Page: `_RPGM` as the world, `_RPGM_Map` instances as the data

**Verdict: a good shape, no red flag, and closer to what you have than it looks.** Your `_map_1` to `_map_9` nodes are already these instances, minus a script and minus their own tile layers.

""" + dot_md(D, alt="The _RPGM world owns the player and camera once and holds several _RPGM_Map children, each with its own tile layers, events and settings; one map is awake and the others asleep; every lookup must say which map, otherwise a world-wide search by name matches one node per map") + """

| Aspect | Pro | Con (lasting cost) |
|---|---|---|
| Data and logic | clean split: a map holds layers, events and settings; the world holds rules. Matches your new rule | a map cannot run alone, it has no Player or camera |
| Cost as the world grows | a map is a unit to put to sleep; searches for scripts and movers become per map instead of whole world | sleeping does not stop everything: signals and coroutines still fire on suspended nodes (already a known caveat in this repo) |
| Tile layers | each map carries only the layers it uses | the layer setup (tile set, scale 3, offsets, z order) is repeated per map; today it is set once on 9 shared layers |
| Painting | a map's tiles are selected, hidden and moved as one thing | no painting across two maps; one continuous overworld has to be one map |
| Links between maps | all maps are in one `.tscn`, so a teleport can still point at a node in another map by `NodePath` | this is lost if maps later become separate `.tscn` files; links would have to go by name |
| Lookups and saves | `get_rpgm()` keeps working from inside a map | names stop being unique: `find_child("L1 Base")` and saves keyed by event name now have one match per map |
| Player and camera | stay simple, exist once | the world must track the player's current map and hand the player over on teleport |
| Map settings | a natural home for per-map exports: name, music, parallax, camera limits | none |
| **Result** | **scales, sleeps, and reads as data vs logic** | **every lookup must say which map; layer setup repeats** |

- **`_RPGM_Map` can be a script on a node, not a scene.** If the layers are added per instance, a base `.tscn` would hold nothing inside. A `class_name _RPGM_Map` on the existing `_map_N` nodes is the whole base.
- **Avoid the repeated layer setup with layer presets.** Save each configured layer as its own small scene (tile set, scale, z order) and instance it under a map. The painted cells are then an override on the instance's own root, which is safe. That is different from the red flag earlier, where cells were an override on a node buried inside a base.
- **Keep every map at position (0, 0), as `_map_N` are today.** All layers then share one tile grid, so `map_position`, `teleport` and the saved player position keep working unchanged. Maps are groupings, not boxes you drag around. Giving each map its own local grid is a bigger change with no need for it yet.
- **Collision can start simple:** `tile_has_collision` loops the current map's layers instead of `get_rpgm().layers`. The list of event-blocked tiles can stay on the world.
- **Not the same as "N instances of `_RPGM`".** That needed `_RPGM` cut in two first. This proposal is that cut: world half stays `_RPGM`, room half becomes `_RPGM_Map`.

From reading the code and scene files: nothing was changed or run. Sleeping maps is described from how suspend works for viewports in this repo, not tested on a map.
"""

nb = {"cells": [{"cell_type": "markdown", "metadata": {}, "source": CELL.splitlines(keepends=True)}],
      "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                   "language_info": {"name": "python"}},
      "nbformat": 4, "nbformat_minor": 5}
json.dump(nb, open(OUT, "w"), indent=1)
print("wrote", OUT, os.path.getsize(OUT) // 1024, "KB")

if "--preview" in sys.argv:
	open(sys.argv[sys.argv.index("--preview") + 1], "wb").write(dot_png(D))

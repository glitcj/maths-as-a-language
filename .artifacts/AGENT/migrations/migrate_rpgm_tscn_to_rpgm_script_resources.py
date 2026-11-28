"""One-off: rewrite viewports/rpgm/_rpgm.tscn from _RPGM_Script child nodes to
_RPGM_Script Resources on _RPGM_Event.rpgm_scripts, and inline every instance of
a scene from viewports/rpgm/common/. Run from the repo root with python3.
Pass --check to run without writing the scene."""
import json, os, random, re, sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SCENE = os.path.join(REPO, "viewports/rpgm/_rpgm.tscn")
LAMBDAS = "res://viewports/rpgm/lambdas/"
A, B = 0, 1  # _RPGM_Event.EventState

text = open(SCENE).read()
parts = re.split(r"(?m)^(?=\[(?:gd_scene|ext_resource|sub_resource|node|editable|connection)\b)", text)
parts = [p for p in parts if p]
random.seed(20261128)
used_unique_ids = set(re.findall(r"unique_id=(\d+)", text))


def kind(raw): return re.match(r"\[(\w+)", raw).group(1)
def header(raw): return raw.split("\n", 1)[0]
def attr(raw, key):
	m = re.search(r'\b%s="([^"]*)"' % key, header(raw))
	return m.group(1) if m else None
def get_prop(raw, key):
	m = re.search(r"(?m)^%s = (.*)$" % re.escape(key), raw)
	return m.group(1) if m else None
def add_props(raw, lines): return raw.rstrip("\n") + "\n" + "\n".join(lines) + "\n\n"
def drop_props(raw, keys): return "".join(l for l in raw.splitlines(True) if l.split(" = ")[0] not in keys)
def node_path(raw):
	parent = attr(raw, "parent")
	if parent is None: return "."
	return attr(raw, "name") if parent == "." else parent + "/" + attr(raw, "name")
def new_unique_id():
	while True:
		unique_id = str(random.randint(10_000_000, 2_000_000_000))
		if unique_id not in used_unique_ids:
			used_unique_ids.add(unique_id)
			return unique_id
def gd_string(s): return json.dumps(s, ensure_ascii=False)


def node_index(): return {node_path(p): i for i, p in enumerate(parts) if p and kind(p) == "node"}
def children_of(path): return [i for i, p in enumerate(parts) if p and kind(p) == "node" and attr(p, "parent") == path]

ext_id_by_path = {attr(p, "path"): attr(p, "id") for p in parts if kind(p) == "ext_resource"}
EVENT = ext_id_by_path["res://viewports/rpgm/components/_rpgm_event.gd"]
PORTRAIT = ext_id_by_path["res://viewports/rpgm/components/_rpgm_portrait.tscn"]
RANDOM_SHADER = ext_id_by_path["res://viewports/rpgm/shaders/_random.gdshader"]
SCRIPT = ext_id_by_path["res://viewports/rpgm/components/_rpgm_script.gd"]
LAMBDA = ext_id_by_path[LAMBDAS + "_rpgm_lambda.gd"]
TELEPORT_SCRIPT = ext_id_by_path["res://viewports/rpgm/common/common_scripts/_rpgm_common_script_teleport.gd"]

new_ext_lines = []
def lambda_ext(file_name):
	path = LAMBDAS + file_name
	if path not in ext_id_by_path:
		ext_id = "rpgm_" + file_name.removeprefix("_rpgm_lambda_").removesuffix(".gd")
		uid_file = os.path.join(REPO, path.removeprefix("res://") + ".uid")
		uid = ' uid="%s"' % open(uid_file).read().strip() if os.path.exists(uid_file) else ""
		new_ext_lines.append('[ext_resource type="Script"%s path="%s" id="%s"]' % (uid, path, ext_id))
		ext_id_by_path[path] = ext_id
	return ext_id_by_path[path]

new_sub_resources = []
sub_resource_counter = [0]
def new_sub_resource(resource_type, slug, lines):
	sub_resource_counter[0] += 1
	sub_id = "%s_%s_%d" % (resource_type, slug, sub_resource_counter[0])
	new_sub_resources.append('[sub_resource type="%s" id="%s"]\n%s\n\n' % (resource_type, sub_id, "\n".join(lines)))
	return sub_id

LAMBDA_FILES = {
	"face": "_rpgm_lambda_face_player.gd", "msg": "_rpgm_lambda_show_messages.gd", "msg_raw": "_rpgm_lambda_show_messages.gd",
	"state": "_rpgm_lambda_set_event_state.gd", "wait": "_rpgm_lambda_wait.gd", "walk": "_rpgm_lambda_walk.gd",
	"remove": "_rpgm_lambda_remove_event.gd", "quit": "_rpgm_lambda_quit_game.gd", "viewport": "_rpgm_lambda_change_viewport.gd",
	"addvar": "_rpgm_lambda_add_to_variable.gd", "tcam": "_rpgm_lambda_transport_camera.gd", "tplr": "_rpgm_lambda_transport_player.gd",
	"fade_in": "_rpgm_lambda_fade_in.gd", "fade_out": "_rpgm_lambda_fade_out.gd",
}
def lambda_props(spec):
	name = spec[0]
	if name == "msg": return ["messages = Array[String]([%s])" % ", ".join(gd_string(m) for m in spec[1])]
	if name == "msg_raw": return ["messages = %s" % spec[1]]
	if name == "state": return ["state = %d" % spec[1]]
	if name == "wait": return ["seconds = %s" % float(spec[1])]
	if name == "walk": return (['target_path = NodePath("%s")' % spec[1]] if spec[1] else []) + ["delta = Vector2i(%d, %d)" % spec[2]]
	if name == "viewport": return ["viewport_name = %s" % gd_string(spec[1])]
	if name == "addvar": return ["variable_name = %s" % gd_string(spec[1]), "amount = %d" % spec[2]]
	if name in ("tcam", "tplr"): return ['target_path = NodePath("%s")' % spec[1]]
	return []

def lambda_queue(slug, specs):
	if isinstance(specs, str): return specs  # an existing queue value, copied as-is
	sub_ids = [new_sub_resource("Resource", slug, ['script = ExtResource("%s")' % lambda_ext(LAMBDA_FILES[s[0]])] + lambda_props(s)) for s in specs]
	return 'Array[ExtResource("%s")]([%s])' % (LAMBDA, ", ".join('SubResource("%s")' % i for i in sub_ids))

def rpgm_script(slug, queues, state=A, variable=None, interrupt=False, collision=False, sprite=None):
	lines = ['script = ExtResource("%s")' % SCRIPT]
	for lambda_queue_property, specs in queues.items(): lines.append("%s = %s" % (lambda_queue_property, lambda_queue(slug, specs)))
	if state != A: lines.append("state_condition = %d" % state)
	if variable: lines += ["variable_condition = %s" % gd_string(variable[0]), "variable_condition_value = %d" % variable[1]]
	if interrupt: lines.append("interrupt_player = true")
	if collision: lines.append("is_collision = true")
	if sprite: lines.append("sprite = %s" % gd_string(sprite))
	return new_sub_resource("Resource", slug + "_script", lines)

def rpgm_scripts_line(sub_ids):
	return 'rpgm_scripts = Array[ExtResource("%s")]([%s])' % (SCRIPT, ", ".join('SubResource("%s")' % i for i in sub_ids))


def convert_event(event_path, old_script_names, script_specs):
	"""script_specs: list of dicts; "src" names the old script node whose flags and portrait sprite it takes."""
	nodes = node_index()
	slug = event_path.split("/")[-1].strip("_")
	kept_portrait = False
	sprite_by_old = {}
	for old_name in old_script_names:
		old_path = event_path + "/" + old_name
		for child_index in children_of(old_path):
			child = parts[child_index]
			assert attr(child, "name") == "_RPGM_Portrait", (old_path, header(child))
			sprite_by_old[old_name] = get_prop(child, "sprite")
			if kept_portrait: parts[child_index] = None
			else:
				parts[child_index] = child.replace('parent="%s"' % old_path, 'parent="%s"' % event_path, 1)
				kept_portrait = True
	sub_ids = []
	for spec in script_specs:
		spec = dict(spec)
		old = parts[nodes[event_path + "/" + spec.pop("src")]] if "src" in spec else ""
		src_name = attr(old, "name") if old else None
		spec.setdefault("interrupt", get_prop(old, "interrupt_player") == "true")
		spec.setdefault("collision", get_prop(old, "is_collision") == "true")
		if sprite_by_old.get(src_name): spec.setdefault("sprite", json.loads(sprite_by_old[src_name]))
		sub_ids.append(rpgm_script(slug, **spec))
	for old_name in old_script_names: parts[nodes[event_path + "/" + old_name]] = None
	parts[nodes[event_path]] = add_props(parts[nodes[event_path]], [rpgm_scripts_line(sub_ids)])

def old_prop(event_path, old_name, key): return get_prop(parts[node_index()[event_path + "/" + old_name]], key)

def talker(event_path, old_name):
	convert_event(event_path, [old_name], [dict(src=old_name, interrupt=True,
		queues={"on_action": [("face",), ("msg_raw", old_prop(event_path, old_name, "messages"))]})])

def collision_only(event_path, old_name): convert_event(event_path, [old_name], [dict(src=old_name, queues={})])

def minigame(event_path, old_name, intro, viewport_name):
	convert_event(event_path, [old_name], [dict(src=old_name, queues={"on_action": [
		("face",), ("msg", [intro]), ("wait", 1), ("viewport", viewport_name), ("msg", ["You neither won nor lost."])]})])


# ---- _map_1
convert_event("_map_1/_npc_1_1", ["_common_script_talker_1", "_common_script_talker_2"], [
	dict(src="_common_script_talker_1", sprite="cream", queues={"on_action": [("face",), ("msg", ["This is an active test.."]), ("state", B)]}),
	dict(src="_common_script_talker_2", state=B, queues={"on_action": [("face",), ("msg", ["This is state B !"]), ("state", A)]}),
])
convert_event("_map_1/_npc_1_2", ["_RPGM_script"], [dict(src="_RPGM_script", queues={"on_action": [
	("msg", ["Wait here."]), ("wait", 1), ("walk", "", (-1, 0)), ("wait", 1), ("walk", "../_npc_1_1", (1, 0)), ("wait", 1),
	("walk", "", (1, 0)), ("wait", 1), ("walk", "../_npc_1_1", (-1, 0)), ("wait", 1), ("msg", ["Okay you can go now."])]})])
convert_event("_map_1/_event_1_1", ["_RPGM_Script"], [dict(src="_RPGM_Script", queues={"on_viewport_start": [
	("msg", ["It should start soon.."]), ("tcam", "../../_camera_positions/_camera_position_4_1"), ("fade_in",), ("remove",)]})])

# ---- _map_2 (ghost patrol is not carried over)
ENEMY_QUEUES = {"on_area_entered": [("addvar", "l2_enemies_count", 1), ("remove",)]}
convert_event("_map_2/_enemy_2_1", ["_enemy_script_2_1", "_common_script_ghost"], [dict(src="_enemy_script_2_1", queues=ENEMY_QUEUES)])
convert_event("_map_2/_enemy_2_2", ["_common_script_ghost"], [dict(src="_common_script_ghost", queues=ENEMY_QUEUES)])
convert_event("_map_2/_enemy_2_3", ["_common_script_ghost"], [dict(src="_common_script_ghost", queues=ENEMY_QUEUES)])
convert_event("_map_2/_event_2_1", ["_RPGM_Script"], [dict(src="_RPGM_Script", variable=("l2_enemies_count", 2), queues={"on_frame": [
	("msg", ["NPC: You got them !", "NPC: Go to the next location.."]), ("tplr", "../../_player_positions/_player_position_5_1"),
	("tcam", "../../_camera_positions/_camera_position_5_1"), ("remove",)]})])

# ---- _map_3
collision_only("_map_3/_npc_3_2_talking_tree", "_RPGM_Common_Script_Talker")
collision_only("_map_3/_npc_3_3_stuff", "_RPGM_Script")
collision_only("_map_3/_npc_3_4_stuff", "_RPGM_Script")
talker("_map_3/_npc_3_1", "_rpgm_common_script_talker_3_1")

# ---- _map_4
talker("_map_4/_npc_4_1_talking_tree", "_RPGM_Common_Script_Talker")
collision_only("_map_4/_npc_4_2", "_RPGM_Script")
for event_name in ("_npc_4_3", "_npc_4_5"):
	convert_event("_map_4/" + event_name, ["_RPGM_Script"], [dict(src="_RPGM_Script", queues={"on_action": [("viewport", "_Starter")]})])
convert_event("_map_4/_npc_4_4", ["_RPGM_Script_A", "_RPGM_Script_B"], [
	dict(src="_RPGM_Script_A", queues={"on_action": [("face",), ("msg", ["Fade out !"]), ("fade_out",), ("state", B)]}),
	dict(src="_RPGM_Script_B", state=B, queues={"on_action": [("face",), ("msg", ["Fade back in !"]), ("fade_in",), ("state", A)]}),
])

# ---- _map_5
convert_event("_map_5/_npc_5_1", ["_RPGM_Script"], [dict(src="_RPGM_Script", queues={"on_within_area": [
	("msg", ["Congratulation.", "You neither won or lost.", "You ended."]), ("wait", 0.5), ("quit",)]})])

# ---- _map_6
minigame("_map_6/_npc_6_1", "_script", "This will start the Flying Birds Mario Party mini game.", "_Birds")
minigame("_map_6/_npc_6_2", "_script", "This will start the Mole Hole Mario Party mini game.", "_DGM")
minigame("_map_6/_common_change_event_0_0", "_script", "This will start the Mole Hole Mario Party mini game.", "_DGM")
minigame("_map_6/_event_6_2", "_RPGM_Script", "This will start the Kalam De Go mini game.", "_Birds")
talker("_map_6/_npc_6_3", "_rpgm_common_script_talker_6_3")
convert_event("_map_6/_event_6_1", ["_RPGM_Script"], [dict(src="_RPGM_Script", queues={"on_action": [("msg", ["Add third-event control."])]})])
# its embedded event script overrides _ready without super(), so it would get no actuator
change_event_index = node_index()["_map_6/_common_change_event_0_0"]
parts[change_event_index] = re.sub(r'(?m)^script = SubResource\("[^"]+"\)$', 'script = ExtResource("%s")' % EVENT, parts[change_event_index])

# ---- _map_7
for event_name in ("_npc_7_1", "_npc_7_2", "_npc_7_3"): talker("_map_7/" + event_name, "_rpgm_common_script_talker")

# ---- _teleports: NodePaths were relative to the script node, now to the event
def teleport_queues(camera_path, player_path): return {"on_area_entered": [("tcam", camera_path), ("tplr", player_path)]}
def event_relative(node_path_value): return re.match(r'NodePath\("\.\./(.*)"\)', node_path_value).group(1)
for index in children_of("_teleports"):
	teleport_path = node_path(parts[index])
	old_name = next(attr(parts[i], "name") for i in children_of(teleport_path) if get_prop(parts[i], "script") == 'ExtResource("%s")' % TELEPORT_SCRIPT)
	convert_event(teleport_path, [old_name], [dict(src=old_name, queues=teleport_queues(
		event_relative(old_prop(teleport_path, old_name, "camera_position_node")), event_relative(old_prop(teleport_path, old_name, "player_position_node"))))])

# ---- root-level base events: their on_action queues already are lambda lists
for event_name in ("_common_base_0_0", "_common_base_0_1", "_common_base_0_2", "_common_base_0_3"):
	existing_on_action = old_prop(event_name, "_RPGM_Script", "on_action")
	convert_event(event_name, ["_RPGM_Script"], [dict(src="_RPGM_Script", queues={"on_action": existing_on_action} if existing_on_action else {})])


# ---- inline the instances of viewports/rpgm/common/ scenes
def clone_children(source_event_path, target_event_path):
	clones = []
	for part in parts:
		if not part or kind(part) != "node": continue
		parent = attr(part, "parent")
		if parent is None or (parent != source_event_path and not parent.startswith(source_event_path + "/")): continue
		if attr(part, "name") == "_RPGM_Portrait": continue
		clone = part.replace('parent="%s' % source_event_path, 'parent="%s' % target_event_path, 1)
		clones.append(re.sub(r"unique_id=\d+", "unique_id=" + new_unique_id(), clone, count=1))
	return clones

def plain_event(instance_raw, extra_props):
	kept = [l for l in instance_raw.splitlines()[1:] if l.split(" = ")[0] in ("position", "map_position")]
	head = '[node name="%s" type="Node2D" parent="%s" unique_id=%s]' % (attr(instance_raw, "name"), attr(instance_raw, "parent"), re.search(r"unique_id=(\d+)", instance_raw).group(1))
	return "\n".join([head, kept[0], 'script = ExtResource("%s")' % EVENT] + kept[1:] + extra_props) + "\n\n"

def portrait_node(event_path, props):
	return "\n".join(['[node name="_RPGM_Portrait" parent="%s" unique_id=%s instance=ExtResource("%s")]' % (event_path, new_unique_id(), PORTRAIT)] + props) + "\n\n"

def inline_talker(event_path, on_action, sprite=None):
	index = node_index()[event_path]
	slug = event_path.split("/")[-1].strip("_")
	material_id = new_sub_resource("ShaderMaterial", slug, ['shader = ExtResource("%s")' % RANDOM_SHADER])
	script_id = rpgm_script(slug, {"on_action": on_action}, interrupt=True, collision=True, sprite=sprite)
	portrait_props = ['material = SubResource("%s")' % material_id, "scale = Vector2(1.0166667, 1.0833334)", 'type = "outline"']
	if sprite: portrait_props.append("sprite = %s" % gd_string(sprite))
	parts[index] = plain_event(parts[index], [rpgm_scripts_line([script_id])]) + portrait_node(event_path, portrait_props)

inline_talker("_map_4/_npc_4_6", [("face",), ("msg", ["Need to clear more errors.", "Add more common events."])])
inline_talker("_map_4/_npc_8_1", [("face",), ("msg", ["This is a new section of"])])
inline_talker("_map_4/_npc_0_0", [("face",), ("msg", ["This is common talker message !"])])
npc_0_1_on_action = get_prop(parts[node_index()["_map_4/_npc_0_1/_common_script_talker_1"]], "on_action")
inline_talker("_map_4/_npc_0_1", npc_0_1_on_action, sprite="blue")
for override_path in ("_map_4/_npc_0_1/_common_script_talker_1/_RPGM_Portrait", "_map_4/_npc_0_1/_common_script_talker_1"):
	parts[node_index()[override_path]] = None
parts = [None if p and kind(p) == "editable" else p for p in parts]

def inline_teleport(event_path):
	index = node_index()[event_path]
	slug = event_path.split("/")[-1].strip("_")
	camera_path = re.match(r'NodePath\("(.*)"\)', get_prop(parts[index], "camera_position_node")).group(1)
	player_path = re.match(r'NodePath\("(.*)"\)', get_prop(parts[index], "player_position_node")).group(1)
	script_id = rpgm_script(slug, teleport_queues(camera_path, player_path))
	parts[index] = plain_event(parts[index], [rpgm_scripts_line([script_id])]) + "".join(clone_children("_teleports/_teleport_6_1", event_path))

def inline_position(event_path, source_event_path):
	index = node_index()[event_path]
	parts[index] = plain_event(parts[index], []) + "".join(clone_children(source_event_path, event_path))

inline_teleport("_map_4/_teleport_4_9")
inline_teleport("_map_9/_teleport_9_4")
inline_position("_map_4/_player_position_4_9", "_player_positions/_player_position_4_3")
inline_position("_map_9/_player_position_9_4", "_player_positions/_player_position_4_3")
inline_position("_map_9/_camera_position_9_1", "_camera_positions/_camera_position_4_1")

BROKEN_EVENTS_ROOM = [("msg", ["Welcome to the Broken Events Room !"]), ("msg", [
	"It would seem that the Editor likes you to: 1. Right click to instantiate a node (with hidden children), and..",
	"2. go inside the event and customise it by adding nodes and so, and it does NOT save it's own.tscn"])]
for event_path in ("_common_base_0_4", "_common_base_0_4/_common_base_0_0"):
	index = node_index()[event_path]
	script_id = rpgm_script(event_path.replace("/", "_").strip("_"), {"on_action": BROKEN_EVENTS_ROOM}, interrupt=True, collision=True)
	parts[index] = plain_event(parts[index], [rpgm_scripts_line([script_id])]) + portrait_node(event_path, [])


# ---- cleanup: resources nothing uses any more
parts = [p for p in parts if p]
def is_dead_ext(raw):
	path = attr(raw, "path")
	return path.startswith("res://viewports/rpgm/common/") or path.endswith("/_rpgm_script.tscn")
dead_ext_ids = [attr(p, "id") for p in parts if kind(p) == "ext_resource" and is_dead_ext(p)]
parts = [p for p in parts if not (kind(p) == "ext_resource" and is_dead_ext(p))]

first_node = next(i for i, p in enumerate(parts) if kind(p) == "node")
parts[first_node:first_node] = new_sub_resources
last_ext = max(i for i, p in enumerate(parts) if kind(p) == "ext_resource")
parts[last_ext] = parts[last_ext].rstrip("\n") + "\n" + "\n".join(new_ext_lines) + "\n\n"

while True:
	body = "".join(parts)
	unused = [i for i, p in enumerate(parts) if kind(p) == "sub_resource" and attr(p, "type") in ("GDScript", "ShaderMaterial")
		and body.count('SubResource("%s")' % attr(p, "id")) == 0]
	if not unused: break
	parts = [p for i, p in enumerate(parts) if i not in unused]

result = "".join(parts)
# inlined events hold several nodes in one part, so split again before checking
parts = [p for p in re.split(r"(?m)^(?=\[(?:gd_scene|ext_resource|sub_resource|node|editable|connection)\b)", result) if p]

# ---- checks
defined_sub = set(re.findall(r'\[sub_resource type="[^"]+" id="([^"]+)"', result))
defined_ext = set(re.findall(r'\[ext_resource [^\]]*\bid="([^"]+)"', result))
used_sub = set(re.findall(r'SubResource\("([^"]+)"\)', result))
used_ext = set(re.findall(r'ExtResource\("([^"]+)"\)', result))
assert used_sub <= defined_sub, used_sub - defined_sub
assert used_ext <= defined_ext, used_ext - defined_ext
assert not (set(dead_ext_ids) & used_ext)
assert "viewports/rpgm/common" not in result and "_rpgm_script.tscn" not in result
assert not re.search(r"extends\s+_(RPGM_Script|RPGM_Common|Common_Script)", result)
for sub_id in used_sub:
	definition = result.index('id="%s"]' % sub_id)
	assert definition < result.index('SubResource("%s")' % sub_id) or result.count('SubResource("%s")' % sub_id) == 0, sub_id
node_paths = [node_path(p) for p in parts if kind(p) == "node"]
assert len(node_paths) == len(set(node_paths)), [p for p in node_paths if node_paths.count(p) > 1]
for part in parts:
	if kind(part) == "node" and attr(part, "parent") not in (None, "."): assert attr(part, "parent") in node_paths, header(part)
	if kind(part) == "node": assert get_prop(part, "script") != 'ExtResource("%s")' % SCRIPT, header(part)
unique_ids = re.findall(r"unique_id=(\d+)", result)
assert len(unique_ids) == len(set(unique_ids))

print("nodes: %d -> %d" % (text.count("[node "), result.count("[node ")))
print("events with rpgm_scripts:", result.count("\nrpgm_scripts = "))
print("new sub_resources:", len(new_sub_resources), "| new ext_resources:", len(new_ext_lines), "| removed ext_resources:", len(dead_ext_ids))
if "--check" in sys.argv: print("check only, scene not written")
else:
	open(SCENE, "w").write(result)
	print("wrote", SCENE)

"""TENSORA Studio look. Run this file in Blender's Text Editor to show a dialog."""

import re

import bpy
from mathutils import Vector

_SOURCE = "_tensora_look_source_v1"
_LINK = "_tensora_look_link_v1"
_PARTS = {"body", "portrait", "eyes", "irises", "pupils", "lips", "mouth",
          "corneal surface", "clear cornea"}
_EYES = {"eyes", "irises", "pupils"}
_CLEAR = {"corneal surface", "clear cornea"}


def _label(name):
    return re.sub(r"\.\d{3,}$", "", name.lower())


def _meshes(objects):
    seen = set()
    for root in objects:
        for obj in ([root, *root.children_recursive] if root.type in {"ARMATURE", "EMPTY"} else [root]):
            if obj.type == "MESH" and obj.is_editable and obj not in seen:
                seen.add(obj)
                yield obj


class _Shader:
    """Build native nodes. Keep all arithmetic in scene-linear RGB."""
    def __init__(self, tree):
        self.tree = tree
        self.columns = {}

    def node(self, kind, *inputs, op=None):
        n = self.tree.nodes.new("ShaderNode" + kind)
        if op:
            n.operation = op
        left = -1000
        for i, value in enumerate(inputs):
            if value is None:
                continue
            if isinstance(value, bpy.types.NodeSocket):
                self.tree.links.new(value, n.inputs[i])
                left = max(left, value.node.location.x)
            else:
                n.inputs[i].default_value = value
        x = left + 210
        n.location = x, self.columns.get(x, -410)
        self.columns[x] = n.location.y - 340
        n.hide = kind in {"Math", "VectorMath"}
        return n

    def m(self, op, a, b=None):
        return self.node("Math", a, b, op=op).outputs[0]

    def v(self, op, a, b):
        n = self.node("VectorMath", a, b, op=op)
        return n.outputs["Value" if op == "DOT_PRODUCT" else "Vector"]

    def scale(self, vector, amount):
        return self.node("VectorMath", vector, None, None, amount, op="SCALE").outputs[0]

    def dot(self, a, direction):
        return self.v("DOT_PRODUCT", a, Vector(direction).normalized())

    def power(self, x, exponent):
        return self.m("POWER", self.m("MAXIMUM", x, 0), exponent)

    def panel(self, normal, direction, width):
        x = self.dot(normal, direction)
        soft = self.m("SQRT", self.m("ADD", self.m("MULTIPLY", x, x), width))
        return self.m("MULTIPLY", self.m("ADD", x, soft), .5)

    def palette(self, color):
        # GNM's legacy COLOR_0 palette stores photo RGB in a linear glTF attribute.
        # The glTF importer already handles sRGB image files, so only decode vertices.
        split = self.node("SeparateXYZ", color)
        channels = []
        for x in split.outputs:
            low = self.m("DIVIDE", x, 12.92)
            high = self.power(self.m("DIVIDE", self.m("ADD", x, .055), 1.055), 2.4)
            flag = self.m("GREATER_THAN", x, .04045)
            channels.append(self.m("ADD", low, self.m("MULTIPLY", flag, self.m("SUBTRACT", high, low))))
        return self.node("CombineXYZ", *channels).outputs[0]

    def normal(self):
        geometry = self.node("NewGeometry")
        view = self.node("VectorTransform", geometry.outputs["Normal"])
        view.vector_type = "NORMAL"
        view.convert_from = "WORLD"
        view.convert_to = "CAMERA"
        # Blender camera space has positive forward Z. Studio uses positive Z toward us.
        return self.v("MULTIPLY", view.outputs[0], (1, 1, -1))

    def cornea(self, normal):
        d = self.v("REFLECT", (0, 0, -1), normal)
        panel = self.power(self.dot(d, (-.69, .82, .83)), 109)
        strip = self.power(self.dot(d, (.93, .41, .37)), 248)
        edge = self.power(self.m("SUBTRACT", 1, self.dot(normal, (0, 0, 1))), 4)
        alpha = .024
        for weight, term in ((.13, edge), (.75, panel), (.29, strip)):
            alpha = self.m("ADD", alpha, self.m("MULTIPLY", weight, term))
        alpha = self.m("MULTIPLY", alpha, self.m("SUBTRACT", 1, self.node("NewGeometry").outputs["Backfacing"]))
        # The browser blends the white reflection over its sRGB framebuffer.
        clear = self.node("BsdfTransparent").outputs[0]
        glint = self.node("Emission", (.92, .96, 1, 1)).outputs[0]
        return self.node("MixShader", alpha, clear, glint).outputs[0]

    def surface(self, normal, base, part, relief, height):
        if relief == 1:
            return self.node("Emission", base).outputs[0]
        m, v, scale = self.m, self.v, self.scale
        key = Vector((-.66, .63, .69)).normalized()
        y = self.dot(normal, (0, 1, 0))
        z = self.dot(normal, (0, 0, 1))
        sky = m("ADD", m("MULTIPLY", .5, y), .5)
        rim = self.power(m("SUBTRACT", 1, m("MAXIMUM", 0, z)), 3)
        # Standard GLBs omit the viewport's directional, precomputed visibility field.
        # Use a short-range local estimate. Avoid darkening eyes behind the cornea.
        occ = 0
        if part in {"body", "portrait", "lips"}:
            radius = height * (.12 if part == "body" else .27)
            ao = self.node("AmbientOcclusion", None, radius)
            ao.only_local = True
            ao.samples = 8
            occ = m("MULTIPLY", .65, m("SUBTRACT", 1, ao.outputs["AO"]))
        diffuse = self.panel(normal, key, .053)
        diffuse = m("MULTIPLY", diffuse, m("SUBTRACT", 1, m("MULTIPLY", .76, occ)))
        back = self.panel(normal, (.70, .55, -.63), .027)
        back = m("MULTIPLY", back, m("ADD", .46, m("MULTIPLY", .42, rim)))
        light = (.092, .075, .065)
        for rgb, amount in (
                ((.089, .119, .147), sky),
                ((.126, .148, .19), self.panel(normal, (.76, .04, .64), .13)),
                ((.051, .041, .034), m("MAXIMUM", m("MULTIPLY", -1, y), 0)),
                ((.99, .945, .88), diffuse),
                ((.83, .90, 1), back),
                ((.98, .95, .92), m("MULTIPLY", .068, rim))):
            light = v("ADD", light, scale(rgb, amount))
        ambient = self.power(m("MAXIMUM", .15, m("SUBTRACT", 1, m("MULTIPLY", .9, occ))), 1.55)
        light = scale(light, m("MULTIPLY", 1.25 * (1 - relief), ambient))
        color = v("MULTIPLY", base, v("ADD", light, (relief,) * 3))
        ndh = self.dot(normal, key + Vector((0, 0, 1)))
        sheen = m("ADD", m("MULTIPLY", .067, self.power(ndh, 13)),
                  m("MULTIPLY", .026, self.power(ndh, 42)))
        sheen = m("MULTIPLY", sheen, m("SUBTRACT", 1, occ))
        color = v("ADD", color, scale((.28, .2772, .2688), sheen))
        if part in _EYES:
            color = v("ADD", color, scale((.2295, .2475, .2655), self.power(ndh, 420)))
        excess = v("MAXIMUM", v("SUBTRACT", color, (.77,) * 3), (0,) * 3)
        shoulder = v("DIVIDE", excess, v("ADD", (1,) * 3, scale(excess, 4.34)))
        color = v("ADD", v("MINIMUM", color, (.77,) * 3), shoulder)
        if relief > .53:
            t = (relief - .53) / .47
            fade = t * t * (3 - 2 * t)
            color = v("ADD", scale(color, 1 - fade), scale(base, fade))
        return self.node("Emission", color).outputs[0]


def _build(original, link, part, relief, height):
    mat = original.copy()
    try:
        mat.name = "TENSORA · " + original.name
        mat[_SOURCE], mat[_LINK] = original, link
        tree = mat.node_tree
        out = tree.get_output_node("ALL")
        g = _Shader(tree)
        n = g.normal()
        if part in _CLEAR:
            mat.surface_render_method = "BLENDED"
            shader = g.cornea(n)
        else:
            bsdf = out.inputs["Surface"].links[0].from_node
            socket = bsdf.inputs["Base Color"]
            base = socket.links[0].from_socket if socket.is_linked else tuple(socket.default_value)
            if socket.is_linked and socket.links[0].from_node.type == "VERTEX_COLOR":
                base = g.palette(base)
            shader = g.surface(n, base, part, relief, height)
        tree.links.new(shader, out.inputs["Surface"])
        out.location = shader.node.location.x + 230, shader.node.location.y
        return mat
    except Exception:
        bpy.data.materials.remove(mat)
        raise


def _release(mat):
    if mat and _SOURCE in mat and mat.users == 0:
        bpy.data.materials.remove(mat)


def apply_look(objects, relief=0.0):
    """Apply to matching slots in selected objects. Return the changed slot count."""
    if not 0 <= relief <= 1:
        raise ValueError("Shadow relief must be in [0, 1]")
    count = 0
    for obj in _meshes(objects):
        labels = {_label(s.material.get(_SOURCE, s.material).name)
                  for s in obj.material_slots if s.material}
        body = {"body", "irises", "pupils", "corneal surface"} <= labels
        names = {_label(obj.name), _label(obj.data.name)}
        for slot in obj.material_slots:
            old = slot.material
            if not old:
                continue
            original = old.get(_SOURCE, old)
            part = _label(original.name)
            if not body:
                if part == "defaultmaterial" and obj.data.color_attributes:
                    part = next((p for p in ("eyes", "mouth") if p in names), "")
                expected = {"portrait": "gnm head", "clear cornea": "corneal surface",
                            "eyes": "eyes", "mouth": "mouth"}
                if expected.get(part) not in names:
                    continue
            if part not in _PARTS or not original.node_tree:
                continue
            out = original.node_tree.get_output_node("ALL")
            if not out or not out.inputs["Surface"].is_linked:
                continue
            if out.inputs["Surface"].links[0].from_node.type != "BSDF_PRINCIPLED":
                continue
            mat = _build(original, old.get(_LINK, slot.link), part, relief, max(obj.dimensions))
            slot.link = "OBJECT"
            slot.material = mat
            _release(old)
            count += 1
    return count


def restore_look(objects):
    """Remove only this script's overrides. Preserve mesh data and shared materials."""
    count = 0
    for obj in _meshes(objects):
        for slot in obj.material_slots:
            old = slot.material
            if not old or _SOURCE not in old:
                continue
            link = old[_LINK]
            slot.material = old[_SOURCE] if link == "OBJECT" else None
            slot.link = link
            _release(old)
            count += 1
    return count


class OBJECT_OT_tensora_studio_look(bpy.types.Operator):
    """Preview the Studio shader on selected TENSORA meshes or restore original slots"""
    bl_idname = "object.tensora_studio_look"
    bl_label = "TENSORA Studio Look"
    bl_options = {"REGISTER", "UNDO"}

    action: bpy.props.EnumProperty(
        name="Action", items=[("APPLY", "Apply / update", "Use Studio shading"),
                              ("RESTORE", "Restore", "Restore original materials")])
    relief: bpy.props.FloatProperty(
        name="Shadow relief", min=0, max=1, default=0, subtype="FACTOR",
        description="0 is full Studio lighting. 1 shows the base texture under the clear cornea")

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and bool(context.selected_objects)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        self.layout.prop(self, "action", expand=True)
        if self.action == "APPLY":
            self.layout.prop(self, "relief", slider=True)
        self.layout.label(text="Selected meshes and children of selected rigs")

    def execute(self, context):
        if self.action == "RESTORE":
            count = restore_look(context.selected_objects)
        else:
            count = apply_look(context.selected_objects, self.relief)
        if not count:
            self.report({"WARNING"}, "No matching TENSORA materials in the selection")
            return {"CANCELLED"}
        self.report({"INFO"}, f"TENSORA updated {count} material slots")
        return {"FINISHED"}


def show_dialog():
    previous = getattr(bpy.types, OBJECT_OT_tensora_studio_look.__name__, None)
    if previous:
        bpy.utils.unregister_class(previous)
    bpy.utils.register_class(OBJECT_OT_tensora_studio_look)
    if bpy.ops.object.tensora_studio_look.poll():
        bpy.ops.object.tensora_studio_look("INVOKE_DEFAULT")
    else:
        def hint(menu, context):
            menu.layout.label(text="Select the model in Object Mode, then press F3 and search for TENSORA.")
        bpy.context.window_manager.popup_menu(hint, title="TENSORA Studio Look", icon="INFO")


if __name__ == "__main__" and not bpy.app.background:
    show_dialog()

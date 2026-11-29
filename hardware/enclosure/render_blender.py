"""Render the actual exported part meshes in an isolated background Blender process."""
from pathlib import Path
import math
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
MESH = OUT / "mesh"
MM = .001


def material(name, color, metallic=0, roughness=.35, acrylic=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nodes = m.node_tree.nodes
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if acrylic:
        bsdf.inputs["Transmission Weight"].default_value = .72
        bsdf.inputs["IOR"].default_value = 1.49
        transparent = nodes.new("ShaderNodeBsdfTransparent")
        mix = nodes.new("ShaderNodeMixShader")
        mix.inputs[0].default_value = .62
        m.node_tree.links.new(transparent.outputs[0], mix.inputs[1])
        m.node_tree.links.new(bsdf.outputs[0], mix.inputs[2])
        m.node_tree.links.new(mix.outputs[0], nodes.get("Material Output").inputs["Surface"])
    return m


def stl(name, filename, mat, delta=(0, 0, 0)):
    bpy.ops.wm.stl_import(filepath=str(MESH/filename), global_scale=MM)
    obj = bpy.context.object
    obj.name = name
    obj.location += Vector(delta)*MM
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    return obj


def box(name, size, center, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=Vector(center)*MM)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = Vector(size)*MM
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    return obj


def cylinder(name, diameter, height, center, mat, vertices=48):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=diameter*MM/2, depth=height*MM, location=Vector(center)*MM)
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(mat)
    return obj


def text(body, location, size=2.0):
    bpy.ops.object.text_add(location=Vector(location)*MM)
    obj = bpy.context.object
    obj.data.body = body
    obj.data.align_x = "CENTER"
    obj.data.size = size*MM
    obj.data.extrude = 0
    obj.data.materials.append(LABEL)


def setup():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 10
    scene.cycles.transparent_max_bounces = 16
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1150
    scene.render.resolution_percentage = 100
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (.13, .17, .23, 1)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = .4
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = -1.2
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    box("Studio floor", (300, 300, 2), (15, 24, -5), FLOOR)
    for pos, energy, size in [((30, -50, 150), 1.2, .15), ((-90, 10, 80), .8, .12), ((60, 110, 90), 1, .1)]:
        bpy.ops.object.light_add(type="AREA", location=Vector(pos)*MM)
        obj = bpy.context.object
        obj.data.energy = energy
        obj.data.shape = "DISK"
        obj.data.size = size
        obj.rotation_euler = (Vector((15, 24, 5))*MM-obj.location).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.object.camera_add(location=Vector((105, -150, 180))*MM)
    cam = bpy.context.object
    target = Vector((15, 24, 7))*MM
    cam.rotation_euler = (target-cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = .115
    cam.data.clip_start = .001
    scene.camera = cam
    return scene


def add_board(dx=0, dz=0):
    for file in sorted(MESH.glob("board_*.stl")):
        obj = stl(file.stem, file.name, DARK, (dx, 0, dz))
        # STL global_scale is an object transform; local vertex coordinates remain mm.
        sizes = [float(value)/MM for value in obj.dimensions]
        if sizes[0] > 17:
            mat = PCB
        elif sizes[0] > 8 and sizes[1] > 6 and sizes[2] > 2:
            mat = SILVER
        elif sizes[0] > 6 and sizes[1] < 3 and sizes[2] > .8:
            mat = CERAMIC
        else:
            mat = DARK
        obj.data.materials[0] = mat


def add_case(dx, native, explode=0):
    names = ["01_base", "02_support", "03_locator", "04_upper_spacer_qty2", "04_upper_spacer_qty2",
             "05B_lid_native_capacitive" if native else "05A_lid_external_TTP223"]
    for i, name in enumerate(names):
        stl(f"{dx}_{name}_{i}", name+".stl", CLEAR, (dx, 0, i*(2+explode)))
    add_board(dx, 2*explode)
    if native:
        stl("Insulating electrode carrier", "06_native_electrode_carrier.stl", CLEAR, (dx+7, 30, 7.8+5*explode))
        stl("Copper electrode", "copper.stl", COPPER, (dx, 0, 5*explode))
    else:
        stl("TTP223 approximate external module", "TTP223_envelope.stl", RED, (dx, 0, 5*explode))
        # Illustration only; real module layout must be checked before purchase.
        cylinder("Illustrative touch pad", 7.5, .03, (dx+12.5, 38, 13.13), COPPER)
        box("Illustrative touch IC", (2.9, 1.7, 1), (dx+18.5, 38, 13.6), DARK)
        for y in (35.46, 38, 40.54):
            cylinder("Solder pad", 1.3, .05, (dx+21.7, y, 13.14), SILVER)
    if not explode:
        for x, y in [(3, 3), (27, 3), (3, 45), (27, 45)]:
            cylinder("M2 screw shaft", 2, 15.5, (dx+x, y, 4.25), SILVER)
            cylinder("M2 pan head", 3.8, 1.3, (dx+x, y, 12.95), SILVER)
            cylinder("M2 hex nut", 4.04, 1.6, (dx+x, y, -1.1), SILVER, 6)
    return names


FLOOR = material("Matte charcoal", (.07, .09, .12), roughness=.65)
LABEL = material("Label light grey", (.78, .83, .87), roughness=.6)
CLEAR = material("Clear PMMA / schematic transparency", (.61, .82, .88), roughness=.14, acrylic=True)
PCB = material("Board blue", (.025, .13, .32), roughness=.38)
RED = material("TTP223 module envelope", (.39, .035, .045), roughness=.4)
DARK = material("Dark component", (.028, .035, .045), roughness=.42)
SILVER = material("Nickel hardware", (.48, .52, .55), metallic=.7, roughness=.3)
COPPER = material("Copper touch electrode", (.72, .29, .105), metallic=.65, roughness=.32)
CERAMIC = material("Ceramic antenna", (.86, .83, .74), roughness=.45)

def main():
    scene = setup()
    add_case(-22, False)
    add_case(22, True)
    text("A  /  EXTERNAL TTP223", (-7, -7, -3.85), 2)
    text("B  /  NATIVE CAPACITIVE", (37, -7, -3.85), 2)
    scene.render.filepath = str(OUT/"preview"/"assembly_options.png")
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"preview"/"enclosure_options.blend"))
    bpy.ops.render.render(write_still=True)

    scene = setup()
    add_case(0, True, 7)
    scene.camera.location = Vector((95, -140, 150))*MM
    scene.camera.rotation_euler = (Vector((15, 24, 24))*MM-scene.camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera.data.ortho_scale = .105
    scene.render.filepath = str(OUT/"preview"/"exploded_native.png")
    bpy.ops.render.render(write_still=True)
    print("Rendered assembly_options.png and exploded_native.png")


if __name__ == "__main__":
    main()

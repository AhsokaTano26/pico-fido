"""Six actual-model renders: assembled, laid-out and exploded for each touch lid."""
from pathlib import Path
import json
import math
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import render_blender as base

MM = base.MM
DEST = base.OUT / "renders"
DEST.mkdir(parents=True, exist_ok=True)
FONT = bpy.data.fonts.load("/System/Library/Fonts/STHeiti Medium.ttc")
RECORDS = []
USE_GPU = False
if "--metal" in sys.argv:
    preferences = bpy.context.preferences.addons["cycles"].preferences
    preferences.compute_device_type = "METAL"
    preferences.get_devices()
    for device in preferences.devices:
        device.use = device.type == "METAL"
    USE_GPU = any(device.type == "METAL" for device in preferences.devices)
    print("RENDER_DEVICE", [(d.name,d.type,d.use) for d in preferences.devices], flush=True)

# Lightly tinted acrylic with schematic transparency so hidden layers remain legible.
CLEAR = base.material("R1 transparent PMMA", (.55, .78, .86), roughness=.10, acrylic=True)
for node in CLEAR.node_tree.nodes:
    if node.type == "MIX_SHADER":
        node.inputs[0].default_value = .40
    if node.type == "BSDF_PRINCIPLED":
        node.inputs["Transmission Weight"].default_value = .85
WIRE_RED = base.material("3V3 wire red", (.48, .025, .035), roughness=.45)
WIRE_BLACK = base.material("GND wire black", (.018, .023, .03), roughness=.5)
WIRE_WHITE = base.material("OUT wire ivory", (.72, .74, .68), roughness=.5)
GUIDE = base.material("Assembly axis guide", (.22, .48, .68), roughness=.7)


def label(body, point, size=2.2, billboard=False):
    bpy.ops.object.text_add(location=Vector(point)*MM)
    obj = bpy.context.object
    obj.name = "Annotation " + body
    obj.data.body = body
    obj.data.font = FONT
    obj.data.size = size*MM
    obj.data.align_x = "LEFT" if billboard else "CENTER"
    obj.data.align_y = "CENTER"
    obj.data.materials.append(base.LABEL)
    if billboard:
        obj.rotation_euler = bpy.context.scene.camera.rotation_euler
    return obj


def curve(name, points, material, diameter=.30, smooth=True):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    data.resolution_u = 16
    data.bevel_depth = diameter*MM/2
    data.bevel_resolution = 3
    if smooth:
        spline = data.splines.new("BEZIER")
        spline.bezier_points.add(len(points)-1)
        for point, coord in zip(spline.bezier_points, points):
            point.co = Vector(coord)*MM
            point.handle_left_type = "AUTO"
            point.handle_right_type = "AUTO"
    else:
        spline = data.splines.new("POLY")
        spline.points.add(len(points)-1)
        for point, coord in zip(spline.points, points):
            point.co = (*[v*MM for v in coord], 1)
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(material)
    return obj


def ring(name, outer_d, inner_d, height, point, hexagon=False):
    n = 48
    vertices, faces = [], []
    for z, inner in [(-height/2, False), (-height/2, True), (height/2, False), (height/2, True)]:
        for i in range(n):
            theta = 2*math.pi*i/n
            radius = (inner_d if inner else outer_d)/2
            if hexagon and not inner:
                radius *= math.cos(math.pi/6)/math.cos((theta+math.pi/6)%(math.pi/3)-math.pi/6)
            vertices.append(((point[0]+radius*math.cos(theta))*MM,
                             (point[1]+radius*math.sin(theta))*MM, (point[2]+z)*MM))
    for i in range(n):
        j=(i+1)%n
        faces.extend([(i,j,2*n+j,2*n+i), (n+j,n+i,3*n+i,3*n+j),
                      (j,i,n+i,n+j), (2*n+i,2*n+j,3*n+j,3*n+i)])
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(vertices,[],faces)
    mesh.update()
    obj=bpy.data.objects.new(name,mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(base.SILVER)
    return obj


def screw(x,y,under_head=12.3,flat=False):
    if flat:
        shaft=base.cylinder("M2 x 16 shaft",2,16,(x+8.65,y,1.9),base.SILVER)
        head=base.cylinder("M2 screw head",3.8,1.3,(x,y,1.9),base.SILVER)
        shaft.rotation_euler[1]=math.pi/2
        head.rotation_euler[1]=math.pi/2
    else:
        base.cylinder("M2 x 16 shaft",2,16,(x,y,under_head-8),base.SILVER)
        base.cylinder("M2 screw head",3.8,1.3,(x,y,under_head+.65),base.SILVER)
        base.box("Screw drive mark",(2.3,.3,.02),(x,y,under_head+1.31),base.DARK)


def hardware_assembled():
    for x,y in [(3,3),(27,3),(3,45),(27,45)]:
        screw(x,y)
        ring("M2 top washer",4.5,2.2,.3,(x,y,12.15))
        ring("M2 bottom washer",4.5,2.2,.3,(x,y,-.15))
        ring("M2 hex nut",4.04,2.1,1.6,(x,y,-1.1),True)


def top_key(native):
    return "05B_lid_native_capacitive" if native else "05A_lid_external_TTP223"


def layers(native):
    return ["01_base","02_support","03_locator","04_upper_spacer_qty2",
            "04_upper_spacer_qty2",top_key(native)]


def panel(key,index,point):
    obj=base.stl(f"L{index} {key}",key+".stl",CLEAR,point)
    obj["role"]="acrylic_layer"
    obj["layer_index"]=index
    return obj


def touch_ttp(delta=(0,0,0),wires=False):
    d=Vector(delta)
    obj=base.stl("TTP223 envelope - generic layout","TTP223_envelope.stl",base.RED,delta)
    obj["role"]="touch_module_envelope"
    def p(v): return tuple(Vector(v)+d)
    base.cylinder("TTP223 illustrative sensing pad",7.5,.03,p((12.5,38,13.13)),base.COPPER)
    base.box("TTP223 illustrative IC",(2.9,1.7,1),p((18.5,38,13.6)),base.DARK)
    for y,mat in zip((35.46,38,40.54),(WIRE_RED,WIRE_BLACK,WIRE_WHITE)):
        base.cylinder("TTP223 solder pad",1.3,.05,p((21.7,y,13.14)),base.SILVER)
        if wires:
            curve("Module lead through lid",[p((21.7,y,13.2)),p((23.0,y,13.5)),
                  p((23.2,y,11.4)),p((23,y,9.5))],mat,.33)


def carrier(point):
    obj=base.stl("Native insulating carrier","06_native_electrode_carrier.stl",CLEAR,point)
    obj["role"]="electrode_carrier"


def electrode(delta):
    obj=base.stl("Native copper electrode","copper.stl",base.COPPER,delta)
    obj["role"]="copper_electrode"


def new_scene(name,kind):
    scene=bpy.data.scenes.new(name)
    scene.world=bpy.data.worlds.new(name+" studio world")
    bpy.context.window.scene=scene
    base.setup()
    scene.cycles.device="GPU" if USE_GPU else "CPU"
    scene.cycles.samples=48
    scene.cycles.use_adaptive_sampling=True
    scene.cycles.adaptive_threshold=.055
    scene.render.resolution_x,scene.render.resolution_y={
        "assembled":(2200,1800),"parts":(2400,2400),"stack":(2000,2600)}[kind]
    scene["variant"]=name[0]
    scene["view_kind"]=kind
    return scene


def camera(scene,position,target,scale):
    cam=scene.camera
    cam.location=Vector(position)*MM
    cam.rotation_euler=(Vector(target)*MM-cam.location).to_track_quat("-Z","Y").to_euler()
    cam.data.ortho_scale=scale*MM


def adjust_stage(scene,center,floor_top,light_scale=1):
    floor=scene.objects.get("Studio floor")
    if floor is None:
        floor=next(o for o in scene.objects if o.name.startswith("Studio floor"))
    floor.location=Vector((center[0],center[1],floor_top-1))*MM
    floor.dimensions=Vector((450,450,2))*MM
    # Keep a broad studio light rig centered on whichever layout is shown.
    lights=[o for o in scene.objects if o.type=="LIGHT"]
    for light,offset in zip(lights,[(15,-80,210),(-120,20,150),(95,140,190)]):
        light.location=Vector((center[0]+offset[0],center[1]+offset[1],offset[2]))*MM
        light.data.size=.20
        light.data.energy*=light_scale
        light.rotation_euler=(Vector((center[0],center[1],10))*MM-light.location).to_track_quat("-Z","Y").to_euler()


def fit_camera_frame(scene,margin=.065):
    """Fit all model parts and labels, excluding the studio, in camera space."""
    bpy.context.view_layer.update()
    cam=scene.camera
    points=[obj.matrix_world@Vector(corner) for obj in scene.objects
            if obj.type in {"MESH","CURVE","FONT"}
            and not obj.name.startswith("Studio floor")
            for corner in obj.bound_box]
    def bounds():
        projected=[world_to_camera_view(scene,cam,p) for p in points]
        return [min(p.x for p in projected),max(p.x for p in projected),
                min(p.y for p in projected),max(p.y for p in projected)]
    before=bounds()
    inverse=cam.matrix_world.inverted()
    local=[inverse@p for p in points]
    lo_x,hi_x=min(p.x for p in local),max(p.x for p in local)
    lo_y,hi_y=min(p.y for p in local),max(p.y for p in local)
    frame=cam.data.view_frame(scene=scene)
    width=max(p.x for p in frame)-min(p.x for p in frame)
    height=max(p.y for p in frame)-min(p.y for p in frame)
    cam.location+=cam.rotation_euler.to_matrix()@Vector(((lo_x+hi_x)/2,(lo_y+hi_y)/2,0))
    cam.data.ortho_scale*=max((hi_x-lo_x)/width,(hi_y-lo_y)/height)/(1-2*margin)
    bpy.context.view_layer.update()
    after=bounds()
    assert all(margin-1e-5<=value<=1-margin+1e-5 for value in after),after
    scene["camera_content_bounds"]=after
    print("CAMERA_FIT",scene.name,"before",before,"after",after,flush=True)


def render(scene,filename,native):
    bpy.context.view_layer.update()
    core=[o for o in scene.objects if o.get("role")=="acrylic_layer"]
    assert len(core)==6, (filename,len(core))
    assert sorted(o["layer_index"] for o in core)==list(range(6))
    assert sum(o.get("role")=="touch_module_envelope" for o in scene.objects)==(0 if native else 1)
    assert sum(o.get("role")=="copper_electrode" for o in scene.objects)==(1 if native else 0)
    assert sum(o.get("role")=="electrode_carrier" for o in scene.objects)==(1 if native else 0)
    scene.render.filepath=str(DEST/filename)
    force_stack="--rerender-stack" in sys.argv and scene["view_kind"]=="stack"
    if "--resume" in sys.argv and (DEST/filename).exists() and not force_stack:
        existing=bpy.data.images.load(str(DEST/filename),check_existing=False)
        assert list(existing.size)==[scene.render.resolution_x,scene.render.resolution_y]
        bpy.data.images.remove(existing)
        print("RENDER_REUSED",filename,flush=True)
    else:
        print("RENDER_START",filename,flush=True)
        bpy.ops.render.render(write_still=True)
    RECORDS.append({"file":filename,"scene":scene.name,"variant":"B_native" if native else "A_TTP223",
                    "kind":scene["view_kind"],"pixels":[scene.render.resolution_x,scene.render.resolution_y],
                    "acrylic_body_layers":6,"native_carrier":native,"touch_module_outside":not native,
                    "model_geometry_source":"existing CAD STL exports in output/mesh",
                    "TTP223_exact_part_model":False,"object_count":len(scene.objects)})
    print("RENDER_DONE",filename,flush=True)


def assembled(native):
    letter="B" if native else "A"
    scene=new_scene(letter+"_assembled","assembled")
    for i,key in enumerate(layers(native)):
        panel(key,i,(0,0,2*i))
    base.add_board()
    if native:
        carrier((7,30,7.8));electrode((0,0,0))
    else:
        touch_ttp(wires=True)
    hardware_assembled()
    camera(scene,(86,-115,155),(15,23,5.5),72)
    adjust_stage(scene,(15,24),-4)
    label("B · 原生电容检测" if native else "A · 外贴 TTP223",(15,-7,-3.9),2.5)
    render(scene,letter+("_native_assembled.png" if native else "_TTP223_assembled.png"),native)


def flat_parts(native):
    letter="B" if native else "A"
    scene=new_scene(letter+"_parts_flat","parts")
    names=["L0 · 底板","L1 · 主板承托框","L2 · 主板定位框", "L3 · 间隔框 1", "L4 · 间隔框 2", "L5 · 原生电容顶盖" if native else "L5 · TTP223 顶盖"]
    for i,(key,title) in enumerate(zip(layers(native),names)):
        x=(i%3)*44; y=(i//3)*64
        panel(key,i,(x,y,0))
        label(title,(x+15,y-5,.04),2.6)
    # The complete main board is shown separately, with its underside resting at z=0.
    before=set(scene.objects)
    base.add_board(0,-4)
    for obj in set(scene.objects)-before:
        obj.location+=Vector((0,132,0))*MM
    label("ESP32-S3 Zero 主板",(15,125,.04),2.6)
    if native:
        carrier((44,132,.03));electrode((53,102,-9.85))
        label("绝缘托片 + 铜片电极",(62,125,.04),2.5)
    else:
        touch_ttp((40.5,101.5,-11.9))
        label("TTP223 外贴模块",(62,125,.04),2.6)
    for i in range(4):
        y=134+i*5.4
        screw(89,y,flat=True)
        ring("M2 nut flat",4.04,2.1,1.6,(109,y,.8),True)
        for x in (115,121):
            ring("M2 washer flat",4.5,2.2,.3,(x,y,.15))
    label("4 螺丝 · 4 螺母 · 8 垫片",(106,125,.04),2.25)
    camera(scene,(220,-190,430),(60,76,0),190)
    adjust_stage(scene,(60,76),-.08,1.7)
    render(scene,letter+("_native_parts_flat.png" if native else "_TTP223_parts_flat.png"),native)


def leader(scene,title,point):
    rotation=scene.camera.rotation_euler.to_matrix()
    right=rotation@Vector((1,0,0))
    p=Vector(point)
    end=p+right*10
    curve("Annotation leader",[p,end],GUIDE,.10,False)
    label(title,end+right*1.5,2.35,True)


def exploded(native):
    letter="B" if native else "A"
    scene=new_scene(letter+"_exploded_stack","stack")
    heights=[0,12,36,48,60,92 if native else 72]
    for i,(key,z) in enumerate(zip(layers(native),heights)):
        panel(key,i,(0,0,z))
    base.add_board(0,20)
    if native:
        carrier((7,30,70));electrode((0,0,70.1))
    else:
        touch_ttp((0,0,73.9))
    head_z=110 if native else 104
    for x,y in [(3,3),(27,3),(3,45),(27,45)]:
        screw(x,y,head_z)
        ring("Upper washer separated",4.5,2.2,.3,(x,y,head_z-18))
        ring("Lower washer separated",4.5,2.2,.3,(x,y,-7))
        ring("Hex nut separated",4.04,2.1,1.6,(x,y,-14),True)
    camera(scene,(112,-185,175),(16,24,43),118)
    adjust_stage(scene,(15,24),-21,1.2)
    # Dashed axial guides are annotations, not additional manufactured parts.
    for x,y in [(3,3),(27,45)]:
        for z in range(-10,int(head_z-18),5):
            base.cylinder("Assembly axis guide",.13,2,(x,y,z),GUIDE,12)
    names=["L0 底板","L1 承托框","L2 定位框","L3 间隔框 1","L4 间隔框 2", "L5 原生电容顶盖" if native else "L5 TTP223 顶盖"]
    for name,z in zip(names,heights):
        leader(scene,name,(30,42,z+1))
    leader(scene,"ESP32-S3 Zero",(24,24,26.5))
    if native:
        leader(scene,"绝缘托片",(23,44,71))
        leader(scene,"铜片电极",(22,38,80))
    else:
        leader(scene,"外贴 TTP223 模块",(23,40,87))
    leader(scene,"螺丝 / 垫片",(29,45,head_z))
    leader(scene,"底部垫片 / 螺母",(30,42,-13))
    fit_camera_frame(scene)
    render(scene,letter+("_native_exploded_stack.png" if native else "_TTP223_exploded_stack.png"),native)


for native in (False,True):
    assembled(native)
    flat_parts(native)
    exploded(native)

bpy.context.window.scene=bpy.data.scenes["A_assembled"]
bpy.ops.wm.save_as_mainfile(filepath=str(DEST/"FIDO_R1_render_suite.blend"))
(DEST/"render_manifest.json").write_text(json.dumps({"renders":RECORDS,
    "body_dimensions_mm":[48,30,12],"notes":["TTP223 board graphics are illustrative, not an exact purchased module.",
    "Leader lines, guide axes and displaced parts are visualization only; original cut files are unchanged."]},indent=2)+"\n")
print("COMPLETE: six renders and six-scene Blender file",flush=True)

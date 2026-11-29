"""R2 actual-CAD renders, with the photographed square module represented explicitly."""
from pathlib import Path
import json
import math
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
import render_blender as base

MM = base.MM
base.OUT = ROOT / "output"
base.MESH = base.OUT / "mesh"
DEST = base.OUT / "renders"
DEST.mkdir(parents=True, exist_ok=True)
CAD_REPORT = json.loads((base.OUT / "validation.json").read_text())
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
    for x,y in [(3,3),(31,3),(3,57),(31,57)]:
        screw(x,y)
        ring("M2 top washer",4.5,2.2,.3,(x,y,12.15))
        ring("M2 bottom washer",4.5,2.2,.3,(x,y,-.15))
        ring("M2 hex nut",4.04,2.1,1.6,(x,y,-1.1),True)


def top_key(native):
    return "06B_lid_native_capacitive" if native else "06A_lid_inset_TTP223"


def layers(native):
    return ["01_base","02_pcb_support","03_pcb_locator","04_upper_clearance",
            "05_module_edge_support",top_key(native)]


def panel(key,index,point):
    obj=base.stl(f"L{index} {key}",key+".stl",CLEAR,point)
    obj["role"]="acrylic_layer"
    obj["layer_index"]=index
    return obj


def touch_ttp(delta=(0,0,0),wires=False):
    d=Vector(delta)
    obj=base.stl("23.5 mm TTP223 PCB - provisional 1.6 mm thick","module_pcb.stl",base.PCB,delta)
    obj["role"]="touch_module_envelope"
    def p(v): return tuple(Vector(v)+d)
    for name in ("module_chip","module_C1","module_LED","module_R1","module_R2"):
        base.stl(name+" - photo layout reference",name+".stl",
                 base.CERAMIC if name in ("module_C1","module_LED") else base.DARK,delta)
    for index in range(3):
        obj=base.stl("TTP223 backside solder joint",f"module_bottom_solder_{index}.stl",base.SILVER,delta)
        obj["role"]="bottom_solder_joint"
    for radius in (.85,1.85,2.85,3.85,4.85,5.95):
        points=[p((17+radius*math.cos(i*math.tau/96),47.5+radius*math.sin(i*math.tau/96),11.94))
                for i in range(97)]
        curve("Photo reference sensing ring",points,base.LABEL,.11,False)
    text=label("Touch Sensor",p((17,40.6,11.94)),1.1)
    for index,(x,mat) in enumerate(zip((14.46,17,19.54),(WIRE_WHITE,WIRE_RED,WIRE_BLACK))):
        base.cylinder("TTP223 solder pad - no header",1.3,.04,p((x,33.25,11.94)),base.SILVER)
        if wires:
            obj=curve("Module lead from PCB underside",[p(point) for point in CAD_REPORT["module"]["bottom_wire_paths_mm"][index]],mat,.28,False)
            obj["role"]="bottom_wire"


def module_shims(delta=(0,0,0)):
    for i in range(3):
        obj=base.stl("Adjustable insulating shim - not acrylic",f"shim_{i}.stl",base.CERAMIC,delta)
        obj["role"]="adjustable_shim"


def carrier(point):
    obj=base.stl("Native insulating carrier","07_native_electrode_carrier.stl",CLEAR,point)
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
    floor.dimensions=Vector((2000,2000,2))*MM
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
    force_a="--rerender-a" in sys.argv and not native
    if "--resume" in sys.argv and (DEST/filename).exists() and not (force_stack or force_a):
        existing=bpy.data.images.load(str(DEST/filename),check_existing=False)
        assert list(existing.size)==[scene.render.resolution_x,scene.render.resolution_y]
        bpy.data.images.remove(existing)
        print("RENDER_REUSED",filename,flush=True)
    else:
        print("RENDER_START",filename,flush=True)
        bpy.ops.render.render(write_still=True)
    RECORDS.append({"file":filename,"scene":scene.name,"variant":"B_native" if native else "A_TTP223",
                    "kind":scene["view_kind"],"pixels":[scene.render.resolution_x,scene.render.resolution_y],
                    "acrylic_body_layers":6,"native_carrier":native,"touch_module_outside":False,
                    "touch_module_inset":not native,"module_PCB_face_recess_mm":None if native else .1,
                    "module_PCB_thickness_assumed_mm":None if native else 1.6,
                    "same_face_components_protrude":not native,
                    "module_wires_underneath":not native,"lid_wire_notch":False,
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
        carrier((9,35,7.8));electrode((0,0,0))
    else:
        module_shims()
        touch_ttp(wires=True)
    hardware_assembled()
    camera(scene,(105,-145,175),(17,29,5.5),88)
    adjust_stage(scene,(17,30),-4)
    label("R2 B · 原生电容检测" if native else "R2 A · 内嵌 23.5 mm TTP223",(17,-7,-3.9),2.5)
    fit_camera_frame(scene,.055)
    render(scene,letter+("_native_assembled.png" if native else "_inset_TTP223_assembled.png"),native)


def flat_parts(native):
    letter="B" if native else "A"
    scene=new_scene(letter+"_parts_flat","parts")
    names=["L0 · 底板","L1 · 主板承托框","L2 · 主板定位框", "L3 · 元件避空框", "L4 · 模块板边承托框", "L5 · 原生电容顶盖" if native else "L5 · TTP223 内嵌顶盖"]
    for i,(key,title) in enumerate(zip(layers(native),names)):
        x=(i%3)*48; y=(i//3)*76
        panel(key,i,(x,y,0))
        label(title,(x+17,y-5,.04),2.6)
    # The complete main board is shown separately, with its underside resting at z=0.
    before=set(scene.objects)
    base.add_board(0,-4)
    for obj in set(scene.objects)-before:
        obj.location+=Vector((0,156,0))*MM
    label("ESP32-S3 Zero 主板",(17,151,.04),2.6)
    if native:
        carrier((48,160,.03));electrode((64,125,-9.85))
        label("绝缘托片 + 铜片电极",(65,151,.04),2.5)
    else:
        touch_ttp((43.75,129,-9.3))
        module_shims((40,145,-9.99))
        label("23.5 mm 模块 / 可调垫胶",(65,151,.04),2.4)
    for i in range(4):
        y=164+i*5.4
        screw(100,y,flat=True)
        ring("M2 nut flat",4.04,2.1,1.6,(120,y,.8),True)
        for x in (126,132):
            ring("M2 washer flat",4.5,2.2,.3,(x,y,.15))
    label("4 螺丝 · 4 螺母 · 8 垫片",(118,151,.04),2.25)
    camera(scene,(255,-225,485),(65,92,0),230)
    adjust_stage(scene,(65,92),-.08,1.7)
    fit_camera_frame(scene)
    render(scene,letter+("_native_parts_flat.png" if native else "_inset_TTP223_parts_flat.png"),native)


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
    heights=[0,14,42,56,70,104 if native else 92]
    for i,(key,z) in enumerate(zip(layers(native),heights)):
        panel(key,i,(0,0,z))
    base.add_board(0,24)
    if native:
        carrier((9,35,82));electrode((0,0,86.1))
    else:
        module_shims((0,0,74))
        touch_ttp((0,0,97.7),wires=True)
    head_z=130 if native else 132
    for x,y in [(3,3),(31,3),(3,57),(31,57)]:
        screw(x,y,head_z)
        ring("Upper washer separated",4.5,2.2,.3,(x,y,head_z-18))
        ring("Lower washer separated",4.5,2.2,.3,(x,y,-7))
        ring("Hex nut separated",4.04,2.1,1.6,(x,y,-14),True)
    camera(scene,(125,-220,200),(18,30,55),160)
    adjust_stage(scene,(17,30),-21,1.2)
    # Dashed axial guides are annotations, not additional manufactured parts.
    for x,y in [(3,3),(31,57)]:
        for z in range(-10,int(head_z-18),5):
            base.cylinder("Assembly axis guide",.13,2,(x,y,z),GUIDE,12)
    names=["L0 底板","L1 主板承托框","L2 主板定位框","L3 元件避空框","L4 模块板边承托框", "L5 原生电容顶盖" if native else "L5 TTP223 内嵌顶盖"]
    for name,z in zip(names,heights):
        leader(scene,name,(34,54,z+1))
    leader(scene,"ESP32-S3 Zero",(26,24,30.5))
    if native:
        leader(scene,"绝缘托片",(25,49,83))
        leader(scene,"铜片电极",(24,43,96))
    else:
        leader(scene,"23.5 mm 模块（拆排针）",(28,48,109))
        leader(scene,"背面焊线 → 内部通道",(20,32,106.5))
        leader(scene,"绝缘垫胶（非亚克力）",(29,43,84.2))
    leader(scene,"螺丝 / 垫片",(33,57,head_z))
    leader(scene,"底部垫片 / 螺母",(34,54,-13))
    fit_camera_frame(scene)
    render(scene,letter+("_native_exploded_stack.png" if native else "_inset_TTP223_exploded_stack.png"),native)


for native in (False,True):
    assembled(native)
    flat_parts(native)
    exploded(native)

bpy.context.window.scene=bpy.data.scenes["A_assembled"]
for scene in list(bpy.data.scenes):
    if not scene.get("view_kind"):
        bpy.data.scenes.remove(scene)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(DEST/"FIDO_R2_render_suite.blend"))
(DEST/"render_manifest.json").write_text(json.dumps({"renders":RECORDS,
    "body_dimensions_mm_LWH":[60,34,12],"notes":["TTP223 PCB XY follows user dimensions. Thickness, components and hole positions are provisional.",
    "Sensing PCB face is .1 mm below lid under nominal shim setup; same-face components protrude.",
    "No headers. Wires soldered on underside and routed internally; lid wire notch removed.",
    "Edge ledge and insulating adhesive secure module; module holes are not used."]},indent=2)+"\n")
print("COMPLETE: six renders and six-scene Blender file",flush=True)

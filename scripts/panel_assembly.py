"""Generate panel regions from shared world-space anchors and assemble one indexed atlas."""
from copy import deepcopy
from uuid import NAMESPACE_URL, uuid5
import math
import numpy as np
from PIL import Image
from assembly_checks import frame, envelopes_planes
from audit_shared_edges import audit, geometry, EDGES, edge_error
from colorwork import png_source


def seed_edges(panel,world_points,tol):
    o,u,v,n=frame(panel)
    points=[]
    for p in world_points:
        t=np.asarray(p,float)-o
        if abs(t@n)<=tol:points.append(np.array([t@u,t@v]))
    def split(ring):
        result=[]
        pts=np.asarray(ring,float)
        for p,q in zip(pts,np.roll(pts,-1,axis=0)):
            d=q-p;length=np.linalg.norm(d)
            if length<=tol:raise ValueError("Ring contains a zero-length edge")
            d=d/length
            cuts=sorted((float((t-p)@d) for t in points if np.linalg.norm((t-p)-d*((t-p)@d))<=tol))
            previous=0.;result.append(p.tolist())
            for s in cuts:
                if s>previous+tol and s<length-tol:
                    result.append((p+d*s).tolist());previous=s
        return result
    panel["outer"]=split(panel["outer"])
    panel["holes"]=[split(r) for r in panel.get("holes",[])]


def fit_depth(panel,volumes,tol):
    """Use the same thickness along a rim. Every extremum is at a footprint vertex."""
    o,u,v,n=frame(panel)
    xy=np.asarray(panel["outer"],float)
    front=o+xy[:,0,None]*u+xy[:,1,None]*v
    depth=float(panel["thickness"])
    for volume in volumes:
        if panel["id"] not in volume["regions"]:continue
        for k,(normal,point) in enumerate(envelopes_planes(volume,tol)):
            clearance=float(np.min((point-front)@normal))
            if clearance < -tol:
                raise ValueError(f"{panel['id']}: front crosses envelope {volume['id']} face {k} by {-clearance:g}")
            approach=float(-n@normal)
            if approach>1e-10:depth=min(depth,max(0.,clearance)/approach)
    if depth<=2*tol:
        raise ValueError(f"{panel['id']}: no positive inward thickness fits; shorten the corner or add a shared flat cap")
    panel["thickness"]=depth
    return depth


def build_assembly(spec,build_panel):
    panels=deepcopy(spec["panels"]); links=spec.get("interfaces",[]);volumes=spec.get("solid_envelopes",[])
    if not panels:raise ValueError("Empty panel assembly")
    ids=[p["id"] for p in panels];tol=1e-6
    if any(not isinstance(i,str) or not i for i in ids) or len(ids)!=len(set(ids)):
        raise ValueError("Each panel needs a unique id")
    for vol in volumes:
        if not set(vol["regions"])<=set(ids):raise ValueError("Unknown envelope regions")
    size=int(spec.get("texture_size",32));swatches=[];all_seams=[];regions={};elements=[];groups=[];stats={}
    for p in panels:
        key=p["id"];p.setdefault("name",key)
        if "solid_target" in spec and p["base"]==p.get("rim",p["base"]):p.setdefault("flush_fill",True)
        for k,default in [("origin",[0,0,0]),("u",[1,0,0]),("v",[0,1,0])]:p.setdefault(k,default)
        anchors=[pt for link in links if link["kind"]=="edge" and key in (link["a"],link["b"]) for pt in link["expected_edge"]]
        if anchors:seed_edges(p,anchors,tol)
        requested=p["thickness"];depth=fit_depth(p,volumes,tol)
        m,manifest,st=build_panel(p);st.update(requested_thickness=requested,actual_thickness=depth);stats[key]=st
        colors=list(dict.fromkeys([p["base"],p.get("rim",p["base"])]))
        for color in colors:
            if color not in swatches:swatches.append(color)
        for e in m["elements"]:
            for f in e["faces"].values():
                idx=swatches.index(colors[f["uv"][0]])
                f["uv"]=[idx,0,idx+1,1]
        elements.extend(m["elements"]);groups.extend(m["outliner"])
        region=manifest["assembly"]["regions"][0];regions[key]=region
        for ring in region["rings"]:ring["joints"]=[key+"/"+s if s is not None else None for s in ring["joints"]]
        for seam in manifest["seams"]:
            seam["id"]=key+"/"+seam["id"];all_seams.append(seam)
    if "budget" in spec and len(elements)>int(spec["budget"]):raise ValueError("Assembly exceeds total Cube budget")
    if not len(swatches)<=size<=8192:raise ValueError("Invalid assembly atlas size")
    atlas=Image.new("RGB",(size,size),swatches[0])
    for i,color in enumerate(swatches):atlas.paste(color,(i,0,i+1,1))
    name=spec.get("name","Assembly")
    model=dict(meta=dict(format_version="4.10",model_format="free",box_uv=False),name=name,resolution=dict(width=size,height=size),
               elements=elements,outliner=groups,textures=[dict(name="swatches.png",uuid=str(uuid5(NAMESPACE_URL,"/".join(e["uuid"] for e in elements))),
               id="0",internal=True,mode="bitmap",source=png_source(atlas),width=size,height=size,uv_width=size,uv_height=size)])
    corners=geometry(model);interfaces=[]
    for i,link in enumerate(links):
        a,b,kind=link["a"],link["b"],link["kind"];entry=dict(a=a,b=b,kind=kind)
        if kind=="edge":
            expected=link["expected_edge"]
            if len(expected)!=2 or math.dist(*expected)<=tol:raise ValueError("Interface needs a nondegenerate world edge")
            found=[]
            for part in (a,b):
                matches=[]
                for ring in regions[part]["rings"]:
                    for cube in ring["cubes"]:
                        xyz=corners[cube]["corners"]
                        for edge in EDGES:
                            error=edge_error([xyz[k] for k in edge],expected)
                            if error<=tol:matches.append((error,cube,list(edge)))
                if not matches:raise ValueError(f"{part}: no complete physical edge at assembly interface {i}")
                found.append(min(matches))
            (_,ka,ea),(_,kb,eb)=found;entry["seam"]=f"interface/{i}"
            all_seams.append(dict(id=entry["seam"],a=ka,b=kb,edge_a=ea,edge_b=eb,expected_edge=expected))
        interfaces.append(entry)
    manifest=dict(rotation_order="ZYX",tolerance=tol,seams=all_seams,assembly=dict(regions=list(regions.values()),interfaces=interfaces))
    if volumes:manifest["solid_envelopes"]=volumes
    if "solid_target" in spec:manifest["solid_target"]=spec["solid_target"]
    result=audit(model,manifest)
    if not result["passed_numeric"]:
        raise ValueError(f"Assembly failed: {result['assembly']['errors']} {result.get('solid',{})} {result.get('whole_solid',{})}")
    return model,manifest,dict(cubes=len(elements),panels=stats,interfaces=len(interfaces),envelopes=len(volumes))

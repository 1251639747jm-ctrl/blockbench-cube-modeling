"""Build an editable planar Cube panel from a traced exterior and optional cutouts."""
import argparse
import json
import math
from pathlib import Path
import re
import sys
from uuid import NAMESPACE_URL, uuid5

import numpy as np
from PIL import Image
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from audit_shared_edges import audit
from colorwork import png_source, read, write_new
from panel_fill import plan_fill


def cap_tips(ring, setback, turn_limit):
    pts = np.array(ring.coords[:-1], dtype=float)
    result = []
    for a,p,b in zip(np.roll(pts,1,axis=0),pts,np.roll(pts,-1,axis=0)):
        prev, following = p-a, b-p
        la,lb = np.linalg.norm(prev),np.linalg.norm(following)
        if min(la,lb)<1e-8:
            raise ValueError("Remove repeated contour vertices")
        prev,following = prev/la,following/lb
        angle = math.atan2(prev[0]*following[1]-prev[1]*following[0], prev@following)
        if setback and angle > turn_limit + 1e-10:
            step = min(setback,.24*la,.24*lb)
            result.extend([p-step*prev,p+step*following])
        else:
            result.append(p)
    return result


def flush_width(p, q, side, vertices, convex_planes, segment, fits):
    """Grow a full contour edge inward without changing its endpoints."""
    if convex_planes is not None:
        starts, normals = convex_planes
        rates = -(normals @ side)
        facing = rates > 1e-12
        clearance = np.minimum(np.sum((p-starts)*normals, axis=1),
                               np.sum((q-starts)*normals, axis=1))
        return max(0., float(np.min(clearance[facing]/rates[facing])))
    # A concave boundary or a hole can obstruct the middle of the strip.
    # With fixed endpoints the strips are nested, so whole-polygon containment is monotone.
    projections = (vertices-p) @ side
    low, high = 0., float(projections.max())
    for _ in range(46):
        mid = (low+high)/2
        if fits(segment(mid)):
            low = mid
        else:
            high = mid
    # Keep coincident edges coincident, particularly across parallel contours.
    nearby = projections[(projections > 0) & (abs(projections-low) < 3e-9)]
    for candidate in sorted(nearby, key=lambda w: abs(w-low)):
        if fits(segment(candidate)):
            return float(candidate)
    return low


def build_panel(spec):
    outer = spec["outer"]
    holes = spec.get("holes", [])
    target = orient(Polygon(outer, holes), sign=1)
    if target.is_empty or not target.is_valid or target.area <= 0:
        raise ValueError("Contours must form a simple polygon with disjoint interior holes")
    origin, u, v = (np.array(spec.get(k, d), float) for k, d in
                    (("origin",[0,0,0]),("u",[1,0,0]),("v",[0,1,0])))
    if any(a.shape != (3,) or not np.isfinite(a).all() for a in (origin,u,v)):
        raise ValueError("Expected finite 3D basis and origin")
    if max(abs(u@v), abs(u@u-1), abs(v@v-1)) > 1e-9:
        raise ValueError("u and v must be orthonormal")
    normal = np.cross(u,v)
    thick, width, tol = (float(spec[k]) for k in ("thickness","rim_width","tolerance"))
    if not all(math.isfinite(n) and n>1e-6 for n in (thick,width,tol)):
        raise ValueError("Positive finite thickness, rim_width, tolerance required")
    flush=bool(spec.get("flush_fill",False))
    if flush and spec.get("rim",spec["base"])!=spec["base"]:
        raise ValueError("Flush overlapping fill requires one material; separate colour regions for a flush inlay")
    inset=0. if flush else min(thick*.08,tol*.4)
    budget = int(spec.get("budget",512))
    name = spec.get("name","Panel")
    colors = list(dict.fromkeys([spec["base"],spec.get("rim",spec["base"])]))
    if not all(re.fullmatch(r"#[a-fA-F0-9]{6}",c) for c in colors):
        raise ValueError("Use opaque #RRGGBB material swatches")
    space = uuid5(NAMESPACE_URL, json.dumps(spec,sort_keys=True,ensure_ascii=False))
    def uid(k):
        return str(uuid5(space,k))
    def world(p):
        return origin + p[0]*u + p[1]*v
    elements, footprints, seams = [], [], []
    setback = float(spec.get("cut_setback",tol))
    limit = float(spec.get("cut_min_turn",90))
    if not math.isfinite(setback) or setback<0 or not 0<limit<180:
        raise ValueError("Invalid flat cut parameters")
    rings = [cap_tips(r,setback,math.radians(limit)) for r in [target.exterior,*target.interiors]]
    original = target
    target = Polygon(rings[0],rings[1:])
    if not target.is_valid or target.is_empty:
        raise ValueError("Flat cuts cross a boundary")
    holes_shape = unary_union([Polygon(r) for r in target.interiors])
    allowed = target.buffer(1e-9,join_style="mitre")
    ring_records = []
    vertices = np.concatenate(rings)
    convex_planes = None
    if flush and not holes and target.equals(target.convex_hull):
        starts = np.asarray(rings[0])
        tangents = np.roll(starts, -1, axis=0) - starts
        tangents /= np.linalg.norm(tangents, axis=1)[:, None]
        convex_planes = starts, np.column_stack((-tangents[:,1], tangents[:,0]))
    def fits(poly):
        return allowed.covers(poly)
    def cube(mid, direction, size, breadth, colour, label, inset=0):
        if len(elements)>=budget:
            raise ValueError("Panel exceeds Cube budget; revise contour, fit tolerance or subdivision")
        side = np.array([-direction[1], direction[0]])
        ex,ey = u*direction[0]+v*direction[1],u*side[0]+v*side[1]
        matrix = np.stack((ex,ey,normal),axis=1)
        cy = math.hypot(matrix[0,0],matrix[1,0])
        ry = math.atan2(-matrix[2,0],cy)
        rx = math.atan2(matrix[2,1],matrix[2,2]) if cy>1e-12 else math.atan2(-matrix[1,2],matrix[1,1])
        rz = math.atan2(matrix[1,0],matrix[0,0]) if cy>1e-12 else 0
        center = world(mid)-normal*thick/2
        half = np.array([size,breadth,thick-2*inset])/2
        tag = uid(str(len(elements)))
        index = colors.index(colour)
        elements.append({"name":label,"uuid":tag,"type":"cube","from":(center-half).tolist(),
            "to":(center+half).tolist(),"origin":center.tolist(),"rotation":np.degrees([rx,ry,rz]).tolist(),
            "box_uv":False,"faces":{f:{"texture":0,"uv":[index,0,index+1,1]}
                                for f in ("north","south","up","down","east","west")}})
        return tag

    for ring_index,ring in enumerate([target.exterior,*target.interiors]):
        points = np.array(ring.coords)[:-1]
        ids, joint_ids = [], []
        delta=np.roll(points,-1,axis=0)-points
        directions=delta/np.linalg.norm(delta,axis=1)[:,None]
        sides=np.column_stack((-directions[:,1],directions[:,0]))
        inner=[]; offset=np.zeros_like(points)
        for i,d in enumerate(directions):
            before=directions[i-1]
            bends_in=before[0]*d[1]-before[1]*d[0]<-1e-10
            inner.append(bends_in)
            if bends_in:
                offset[i]=(sides[i-1]+sides[i])/(1+before@d)
        def segment(i,w):
            j=(i+1)%len(points)
            p=points[i]+w*(offset[i]-sides[i]) if inner[i] else points[i]
            q=points[j]+w*(offset[j]-sides[i]) if inner[j] else points[j]
            shift=w*sides[i]
            return p,q,Polygon([p,q,q+shift,p+shift])
        # Segments linked at an inward bend use the same width and one shared offset corner.
        breaks=[i for i,b in enumerate(inner) if not b] or [0]
        widths=np.full(len(points),width,dtype=float)
        for start,stop in zip(breaks,breaks[1:]+[breaks[0]+len(points)]):
            chain=[i%len(points) for i in range(start,stop)]
            if flush and len(chain)==1 and not inner[start]:
                i = chain[0]
                breadth = flush_width(points[i], points[(i+1)%len(points)], sides[i], vertices,
                                      convex_planes, lambda w: segment(i,w)[2], fits)
                if breadth > 1e-6 and fits(segment(i,breadth)[2]):
                    widths[i] = breadth
                    continue
            if all(fits(segment(i,width)[2]) for i in chain):continue
            low,high=0.,width
            for _ in range(40):
                mid=(low+high)/2
                if all(fits(segment(i,mid)[2]) for i in chain):low=mid
                else:high=mid
            if low<1e-6:raise ValueError("No usable rim at this corner; increase cut_setback")
            widths[chain]=low
        owners = {}
        for i,(d,side,breadth) in enumerate(zip(directions,sides,widths)):
            p,q,footprint=segment(i,breadth)
            size=(q-p)@d
            corners = np.array([p,q,p+side*breadth,q+side*breadth])
            # Opposite and perpendicular edges can belong to exactly the same rectangle.
            # Compare its four corners independent of their order or local frame.
            key = tuple(sorted(tuple(x) for x in np.round(corners, 10))) if flush else i
            if key not in owners:
                tag = cube((p+q+side*breadth)/2,d,size,breadth,colors[-1],name+"·轮廓")
                owners[key] = tag, corners
                footprints.append(footprint)
            ids.append(owners[key][0])
        actual_corners = dict(owners.values())
        for i,p in enumerate(points+widths[:,None]*offset):
            if ids[i-1] == ids[i]:
                joint_ids.append(None)
                continue
            sid=f"ring-{ring_index}-{i}";joint_ids.append(sid)
            a = int(np.argmin(np.linalg.norm(actual_corners[ids[i-1]]-p, axis=1)))
            b = int(np.argmin(np.linalg.norm(actual_corners[ids[i]]-p, axis=1)))
            seams.append(dict(id=sid,a=ids[i-1],b=ids[i],
                edge_a=[a,a+4],edge_b=[b,b+4],
                expected_edge=[world(p).tolist(),(world(p)-normal*thick).tolist()]))
        ring_records.append(dict(points=points.tolist(),cubes=ids,joints=joint_ids,widths=widths.tolist()))
    rim_count = len(elements)
    residual = target.difference(unary_union(footprints))
    for center, direction, size, rect in plan_fill(residual, target, fits, flush, spec.get("fill_direction")):
        cube(center, direction, *size, colors[0], name+"·内填", inset)
        if "fill_uv" in spec:
            if "fill_direction" not in spec:
                raise ValueError("fill_uv requires fill_direction")
            # Coordinates share one panel-space origin across all interior rectangles.
            uv = spec["fill_uv"]
            scale = float(uv["density"])
            offset = np.asarray(uv["origin"], dtype=float)
            if offset.shape != (2,) or not np.isfinite(offset).all() or not math.isfinite(scale) or scale <= 0:
                raise ValueError("Invalid fill_uv origin or density")
            side = np.array([-direction[1], direction[0]])
            uc, vc = offset + scale*np.array([center@direction, -center@side])
            du, dv = scale*size/2
            lo, top, hi, bottom = uc-du, vc-dv, uc+du, vc+dv
            if min(lo, top)<-1e-9 or max(hi, bottom)>spec.get("texture_size",32)+1e-9:
                raise ValueError("Interior UV outside texture_size")
            faces = elements[-1]["faces"]
            faces["south"]["uv"] = [lo,top,hi,bottom]
            faces["north"]["uv"] = [hi,top,lo,bottom]
        footprints.append(rect)
    actual=unary_union(footprints)
    missing=target.difference(actual).area
    intrusion=actual.intersection(holes_shape).area
    if missing>1e-8*max(1,target.area) or intrusion>1e-8 or not fits(actual):
        raise ValueError("Coverage or cutout validation failed")
    atlas_size = int(spec.get("texture_size",32))
    if not len(colors)<=atlas_size<=8192: raise ValueError("Invalid square texture size")
    atlas = Image.new("RGB",(atlas_size,atlas_size),colors[0])
    for i,c in enumerate(colors):atlas.paste(c,(i,0,i+1,1))
    group = {"name":name,"uuid":uid("group"),"origin":origin.tolist(),"children":[e["uuid"] for e in elements]}
    model=dict(meta=dict(format_version="4.10",model_format="free",box_uv=False),name=name,
               resolution=dict(width=atlas_size,height=atlas_size),elements=elements,outliner=[group],
               textures=[dict(name="swatches.png",uuid=uid("swatches"),id="0",internal=True,
                              mode="bitmap",source=png_source(atlas),width=atlas_size,height=atlas_size,uv_width=atlas_size,uv_height=atlas_size)])
    manifest=dict(rotation_order="ZYX",tolerance=1e-6,seams=seams)
    region=dict(id=spec.get("id",name),origin=origin.tolist(),u=u.tolist(),v=v.tolist(),
                thickness=thick,flush_fill=flush,rings=ring_records,cubes=group["children"])
    manifest["assembly"]={"regions":[region],"interfaces":[]}
    checked=audit(model,manifest)
    if not checked["passed_numeric"]:raise ValueError(f"Panel assembly check failed: {checked.get('assembly')}")
    return model,manifest,dict(rim_cubes=rim_count,fill_cubes=len(elements)-rim_count,
        flat_cut_area=original.difference(target).area,missing_area=missing,
        hole_intrusion_area=intrusion,overhang_area=actual.difference(target).area)


def build(spec):
    if "panels" in spec:
        from panel_assembly import build_assembly
        return build_assembly(spec,build_panel)
    if "solid_envelopes" in spec or "solid_target" in spec:
        from panel_assembly import build_assembly
        panel=dict(spec)
        panel.pop("solid_envelopes",None);panel.pop("solid_target",None)
        panel.setdefault("id",panel.get("name","Panel"))
        return build_assembly(dict(spec,panels=[panel]),build_panel)
    return build_panel(spec)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("spec");p.add_argument("--out",required=True);p.add_argument("--seams",required=True)
    args=p.parse_args()
    outputs=[Path(n).resolve() for n in (args.out,args.seams)]
    if len(set(outputs))!=2 or any(p.exists() for p in outputs):raise ValueError("Supply two distinct new output paths")
    model,manifest,stats=build(read(args.spec))
    write_new(outputs[0],model)
    try:write_new(outputs[1],manifest)
    except Exception:
        outputs[0].unlink()
        raise
    print(json.dumps(dict(ok=True,**stats)))


if __name__=="__main__":
    try:main()
    except (KeyError,ValueError,OSError,TypeError) as exc:
        print(json.dumps(dict(ok=False,error=str(exc))),file=sys.stderr);sys.exit(2)


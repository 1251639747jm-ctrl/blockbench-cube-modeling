"""Build a planar editable Cube band from a polyline or a quadratic Bezier."""
import argparse
import json
import math
from pathlib import Path
import sys
from uuid import NAMESPACE_URL, uuid5

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation
from shapely.geometry import LineString

from assembly_checks import frame
from audit_shared_edges import audit
from colorwork import png_source, read, write_new


def build_curve(spec):
    name = spec.get("name", "Curve")
    budget = spec.get("budget", 8)
    if type(budget) is not int or budget < 1:
        raise ValueError("budget must be a positive integer")
    if ("points" in spec) == ("quadratic" in spec):
        raise ValueError("Supply points or quadratic")
    pts = np.asarray(spec.get("points", spec.get("quadratic")), dtype=float)
    if pts.ndim != 2 or pts.shape[1] != 2 or len(pts)<2 or not np.isfinite(pts).all():
        raise ValueError("Expected finite planar points")
    if "quadratic" in spec:
        count = spec.get("segments", budget)
        if len(pts)!=3 or type(count) is not int or not 1<=count<=budget:
            raise ValueError("Quadratic requires three controls and 1..budget segments")
        t = np.linspace(0,1,count+1)[:,None]
        pts = (1-t)**2*pts[0] + 2*t*(1-t)*pts[1] + t*t*pts[2]
    lengths = np.linalg.norm(np.diff(pts,axis=0),axis=1)
    width, thick = map(float,(spec["width"],spec["thickness"]))
    if not all(math.isfinite(x) and x>1e-8 for x in (width,thick)):
        raise ValueError("Expected positive width and thickness")
    if len(lengths)>budget or min(lengths)<1e-8 or not LineString(pts).is_simple:
        raise ValueError("Path exceeds budget, crosses itself, or has coincident stations")
    origin, u, v, normal = frame(dict(origin=spec.get("origin",[0,0,0]),u=spec.get("u",[1,0,0]),v=spec.get("v",[0,1,0])))
    def world(p):
        return origin + p[0]*u + p[1]*v
    namespace = uuid5(NAMESPACE_URL,json.dumps(spec,sort_keys=True,ensure_ascii=False))
    def uid(label):
        return str(uuid5(namespace,label))
    dirs = np.diff(pts,axis=0)/lengths[:,None]
    sides = np.column_stack((-dirs[:,1],dirs[:,0]))
    starts, ends = pts[:-1].copy(), pts[1:].copy()
    elements, seams = [], []
    for i in range(1,len(dirs)):
        before, after = dirs[i-1], dirs[i]
        denom = 1 + before@after
        if denom<1e-6:
            raise ValueError("Path reverses at a station")
        cross = before[0]*after[1]-before[1]*after[0]
        side = -1 if cross>=0 else 1
        joint = pts[i] + side*width/2*(sides[i-1]+sides[i])/denom
        ends[i-1] = joint - side*width/2*sides[i-1]
        starts[i] = joint - side*width/2*sides[i]
        high = 2 if side>0 else 0
        anchor = world(joint)
        seams.append(dict(id=f"{name}/{i}",a=uid(str(i-1)),b=uid(str(i)),
                          edge_a=[1+high,5+high],edge_b=[high,4+high],
                          expected_edge=[(anchor-normal*thick/2).tolist(),(anchor+normal*thick/2).tolist()]))
    stations = np.r_[0.,np.cumsum(lengths)]
    texture_size = int(spec.get("texture_size",32))
    if not 1<=texture_size<=8192:
        raise ValueError("Invalid texture size")
    rect = spec.get("uv",[0,0,texture_size,texture_size])
    if len(rect)!=4 or not all(math.isfinite(x) and 0<=x<=texture_size for x in rect) or rect[0]>=rect[2] or rect[1]>=rect[3]:
        raise ValueError("Expected an increasing atlas rectangle")
    us = rect[0] + (rect[2]-rect[0])*stations/stations[-1]
    for i,(a,b,d,side) in enumerate(zip(starts,ends,dirs,sides)):
        length = float((b-a)@d)
        if length<=1e-8 or i and np.linalg.norm(ends[i-1]-pts[i])>min(lengths[i-1:i+1]):
            raise ValueError("Bend is too tight for this width")
        center = world((a+b)/2)
        half = np.array([length,width,thick])/2
        axes = np.column_stack((u*d[0]+v*d[1],u*side[0]+v*side[1],normal))
        faces = {f:dict(texture=0,uv=[0,0,1,1]) for f in ("east","west","north","south","up","down")}
        for face in ("south","north","up","down"):
            left,right = (us[i+1],us[i]) if face=="north" else (us[i],us[i+1])
            faces[face]["uv"] = [left,rect[1],right,rect[3]]
        elements.append(dict(type="cube",name=f"{name} {i+1:02}",uuid=uid(str(i)),
                             origin=center.tolist(),rotation=Rotation.from_matrix(axes).as_euler("xyz",degrees=True).tolist(),
                             **{"from":(center-half).tolist(),"to":(center+half).tolist()},box_uv=False,faces=faces))
    ids = [e["uuid"] for e in elements]
    atlas = Image.new("RGB",(texture_size,texture_size),spec.get("base","#cccccc"))
    model = dict(meta=dict(format_version="4.10",model_format="free",box_uv=False),name=name,
                 resolution=dict(width=texture_size,height=texture_size),elements=elements,
                 outliner=[dict(name=name,uuid=uid("group"),origin=[0,0,0],children=ids)],
                 textures=[dict(name=name+".png",uuid=uid("texture"),id="0",internal=True,mode="bitmap",
                                source=png_source(atlas),width=texture_size,height=texture_size)])
    manifest = dict(rotation_order="ZYX",tolerance=1e-6,seams=seams,
                    sections=[dict(id=name,cubes=ids,width=width,thickness=thick)])
    if not audit(model,manifest)["passed_numeric"]:
        raise ValueError("Generated band failed seam or section check")
    return model,manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec")
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--seams",required=True,type=Path)
    args = parser.parse_args()
    if args.out.resolve()==args.seams.resolve() or any(p.exists() for p in (args.out,args.seams)):
        raise ValueError("Supply two distinct new output paths")
    model, manifest = build_curve(read(args.spec))
    write_new(args.out,model)
    try:
        write_new(args.seams,manifest)
    except Exception:
        args.out.unlink()
        raise
    print(json.dumps(dict(cubes=len(model["elements"]),seams=len(manifest["seams"]))))


if __name__=="__main__":
    try:
        main()
    except (ValueError,TypeError,KeyError,OSError) as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(2)

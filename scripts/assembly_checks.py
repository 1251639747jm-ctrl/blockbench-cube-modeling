"""Geometric checks for declared panel assemblies and closed convex reference volumes."""
from collections import Counter
import math


def dependencies():
    try:
        import numpy as np
        from shapely.geometry import Polygon, MultiPoint
        from shapely.ops import unary_union
        return np, Polygon, MultiPoint, unary_union
    except ImportError as exc:
        raise ValueError("Assembly geometry needs NumPy and Shapely") from exc


def frame(region):
    np,*_=dependencies()
    o,u,v=(np.asarray(region[k],dtype=float) for k in ("origin","u","v"))
    if any(p.shape!=(3,) or not np.isfinite(p).all() for p in (o,u,v)):
        raise ValueError("Invalid world-space panel frame")
    if max(abs(u@u-1),abs(v@v-1),abs(u@v))>1e-8:
        raise ValueError("Panel frame must be orthonormal")
    return o,u,v,np.cross(u,v)


def envelopes_planes(spec,tol):
    """Return outward unit planes from a closed convex indexed reference, including caps."""
    np,Polygon,*_=dependencies()
    vertices=np.asarray(spec["vertices"],float)
    if vertices.ndim!=2 or vertices.shape[1]!=3 or len(vertices)<4 or not np.isfinite(vertices).all():
        raise ValueError("Invalid reference vertices")
    if len(np.unique(vertices,axis=0))!=len(vertices) or np.linalg.matrix_rank(vertices-vertices[0])!=3:
        raise ValueError("Envelope requires distinct vertices enclosing a volume")
    center=vertices.mean(axis=0); edges=Counter();used=set();planes=[]
    for face in spec["faces"]:
        if len(face)<3 or len(set(face))!=len(face) or any(type(i)!=int or not 0<=i<len(vertices) for i in face):
            raise ValueError("Invalid reference face indices")
        poly=vertices[face];base=poly[0]
        raw=np.cross(poly-base,np.roll(poly,-1,axis=0)-base).sum(axis=0)
        length=np.linalg.norm(raw)
        if length<=tol*tol:raise ValueError("Degenerate reference face")
        n=raw/length
        if (center-base)@n>0:n=-n
        if np.max(np.abs((poly-base)@n))>tol or np.max((vertices-base)@n)>tol:
            raise ValueError("Reference must be planar-faced and convex; partition concave bodies into cells")
        ex=poly[1]-base;ex/=np.linalg.norm(ex);ey=np.cross(n,ex)
        projected=Polygon(np.column_stack(((poly-base)@ex,(poly-base)@ey)))
        if not projected.is_valid or projected.convex_hull.difference(projected).area>tol*tol:
            raise ValueError("Invalid convex reference face")
        used.update(face);edges.update(tuple(sorted((a,b))) for a,b in zip(face,face[1:]+face[:1]))
        planes.append((n,base))
    if len(used)!=len(vertices) or not edges or any(count!=2 for count in edges.values()):
        raise ValueError("Reference envelope must have a closed edge incidence table")
    return planes


def check_envelopes(cubes,specs,regions,tol):
    np,*_=dependencies()
    if not isinstance(specs,list) or not specs:raise ValueError("Supply at least one reference envelope")
    checked=set();reports=[];names=set()
    for spec in specs:
        label=spec["id"]
        if not label or label in names:raise ValueError("Duplicate or empty envelope id")
        names.add(label)
        ids=set(spec.get("cubes",[]))
        for k in spec.get("regions",[]):ids.update(regions[k]["cubes"])
        if not ids or not ids<=cubes.keys():raise ValueError("Unknown or empty envelope membership")
        planes=envelopes_planes(spec,tol);failures=[];peak=0.
        for k in sorted(ids):
            xyz=np.asarray(cubes[k]["corners"])
            distances=np.column_stack([(xyz-origin)@n for n,origin in planes])
            corner,face=np.unravel_index(np.argmax(distances),distances.shape)
            dist=float(distances[corner,face]);peak=max(peak,dist)
            if dist>tol:
                failures.append(dict(cube=k,corner=int(corner),world=xyz[corner].tolist(),face=int(face),overrun=dist))
        checked.update(ids)
        reports.append(dict(id=label,cubes=len(ids),max_overrun=peak,violations=failures,passed=not failures))
    missing=sorted(cubes.keys()-checked)
    return dict(envelopes=reports,uncovered_cubes=missing,passed=not missing and all(r["passed"] for r in reports))


def check_solid_target(cubes,spec,tol):
    """Bidirectional 3D solid difference; all Cubes participate, including unregistered internal fill."""
    np,*_=dependencies()
    try:
        from manifold3d import Manifold, OpType, Error
    except ImportError as exc:
        raise ValueError("Whole-solid verification needs manifold3d") from exc
    def combined(items):
        return Manifold.batch_boolean(items,OpType.Add)
    def as_cell(cell):
        envelopes_planes(cell,tol)
        return Manifold.hull_points(np.asarray(cell["vertices"],dtype=float))
    if not spec.get("cells") or not cubes:raise ValueError("Need reference solid cells and generated Cubes")
    reference=combined([as_cell(cell) for cell in spec["cells"]])
    if spec.get("voids"):
        reference=reference-combined([as_cell(cell) for cell in spec["voids"]])
    if reference.is_empty() or reference.volume()<=0:raise ValueError("Empty reference solid")
    parts=[];expanded=[]
    # A dilation by this box has a maximum Euclidean displacement of tolerance.
    step=tol/math.sqrt(3)
    for c in cubes.values():
        pts=np.asarray(c["corners"])
        basis=np.column_stack([pts[k]-pts[0] for k in (1,2,4)])
        lengths=np.linalg.norm(basis,axis=0)
        if np.min(lengths)<=0:raise ValueError("Degenerate world Cube")
        axes=basis/lengths
        parts.append(Manifold.cube().transform(np.column_stack((basis,pts[0]))))
        expanded.append(Manifold.cube().transform(np.column_stack((axes*(lengths+2*step),pts[0]-axes.sum(axis=1)*step))))
    actual=combined(parts)
    target_buffer=reference.minkowski_sum(Manifold.cube([2*step]*3,center=True))
    extra=actual-target_buffer
    missing=reference-combined(expanded)
    raw_extra=actual-reference;raw_missing=reference-actual
    if any(m.status()!=Error.NoError for m in (reference,actual,target_buffer,extra,missing,raw_extra,raw_missing)):
        raise ValueError("Solid boolean evaluation failed")
    def positive_volume(p):
        bounds=np.asarray(p.bounding_box())
        span=max(bounds[3:]-bounds[:3])
        rounding=64*np.finfo(float).eps*max(1.,np.max(abs(bounds)))*max(p.surface_area(),span**2)
        return bool(p.volume()>rounding)
    def defects(m):
        return [dict(volume=p.volume(),bounds=list(p.bounding_box())) for p in m.decompose() if positive_volume(p)]
    extra_parts=defects(extra);missing_parts=defects(missing)
    components=lambda m:sum(positive_volume(p) for p in m.decompose())
    expected_count=components(reference);actual_count=components(actual)
    if expected_count!=1:raise ValueError("Whole-structure reference must be one connected solid")
    return dict(passed=not(extra_parts or missing_parts) and actual_count==1,
                cube_count=len(cubes),actual_components=actual_count,reference_components=expected_count,
                tolerance=tol,reference_volume=reference.volume(),actual_volume=actual.volume(),
                excess_volume=max(0.,raw_extra.volume()),missing_volume=max(0.,raw_missing.volume()),
                excess_beyond_tolerance=extra_parts,missing_beyond_tolerance=missing_parts)


def check_regions(cubes,spec,seam_rows,tol):
    np,Polygon,MultiPoint,union=dependencies()
    rows={s["id"]:s for s in seam_rows}
    regions={};taken=set();info={};errors=[];ring_reports=[]
    for r in spec["regions"]:
        label=r["id"];ids=set(r["cubes"])
        if not label or label in regions or not ids or len(ids)!=len(r["cubes"]) or taken&ids or not ids<=cubes.keys():
            raise ValueError("Invalid region id or cube ownership")
        regions[label]=r;taken.update(ids)
        o,u,v,n=frame(r);th=float(r["thickness"])
        if not math.isfinite(th) or th<=tol:raise ValueError("Invalid region thickness")
        footprints={};depths={}
        for k in ids:
            pts=np.asarray(cubes[k]["corners"])-o
            footprints[k]=MultiPoint(np.column_stack((pts@u,pts@v))).convex_hull
            zs=pts@n;depths[k]=(float(zs.min()),float(zs.max()))
            if zs.max()>tol or zs.min() < -th-tol:errors.append([label,"depth_overrun",k])
        rings=r["rings"]
        if not rings:raise ValueError("Region has no boundary")
        target=Polygon(rings[0]["points"],[ring["points"] for ring in rings[1:]])
        if not target.is_valid or target.area<=0:raise ValueError("Invalid region boundary")
        total=union(list(footprints.values()))
        if not target.buffer(tol).covers(total):errors.append([label,"contour_overrun"])
        if not total.buffer(tol).covers(target):errors.append([label,"uncovered_region"])
        rim=set()
        for j,ring in enumerate(rings):
            p=np.asarray(ring["points"],float);widths=np.asarray(ring["widths"],float)
            keys=ring["cubes"];joints=ring["joints"]
            if p.ndim!=2 or p.shape[1]!=2 or not np.isfinite(p).all() or len(p)<3 or not Polygon(p).is_valid:
                raise ValueError("Malformed ring points")
            if Polygon(p).exterior.is_ccw!=(j==0):raise ValueError("Ring winding must keep material on the left")
            external_joints = [joint for joint in joints if joint is not None]
            if (not len(keys)==len(joints)==len(widths)==len(p) or not set(keys)<=ids or
                    len(set(external_joints))!=len(external_joints) or rim&set(keys)):
                raise ValueError("Invalid contour segment ownership or joint list")
            if not r.get("flush_fill",False) and len(set(keys))!=len(keys):
                raise ValueError("A profiled rim needs independent segment owners")
            rim.update(keys)
            if not np.isfinite(widths).all() or np.min(widths)<=tol:raise ValueError("Invalid rim widths")
            ds=np.roll(p,-1,axis=0)-p;lens=np.linalg.norm(ds,axis=1)
            if np.min(lens)<=tol:raise ValueError("Zero-length contour segment")
            ds/=lens[:,None];ns=np.column_stack((-ds[:,1],ds[:,0]))
            starts=p.copy();ends=np.roll(p,-1,axis=0).copy();bad=[]
            for i,k in enumerate(keys):
                anchor=p[i];turn=ds[i-1,0]*ds[i,1]-ds[i-1,1]*ds[i,0]
                if turn < -1e-10:
                    if abs(widths[i-1]-widths[i])>tol:raise ValueError("Inward joint widths disagree")
                    anchor=anchor+widths[i]*(ns[i-1]+ns[i])/(1+ds[i-1]@ds[i])
                    starts[i]=anchor-widths[i]*ns[i];ends[i-1]=anchor-widths[i-1]*ns[i-1]
                top=o+anchor[0]*u+anchor[1]*v;goal=[top,top-n*th]
                if keys[i-1] == k:
                    # A solid rectangular corner has just one physical through-edge.
                    # Its two adjacent segment footprints are independently checked below.
                    from audit_shared_edges import EDGES, edge_error
                    xyz=cubes[k]["corners"]
                    if joints[i] is not None or min(edge_error([xyz[a],xyz[b]],goal) for a,b in EDGES)>tol:
                        bad.append([i,"wrong_single_cube_corner"])
                    continue
                row=rows.get(joints[i])
                if not row or {row["a"],row["b"]}!={keys[i-1],k}:
                    bad.append([i,"missing_adjacent_edge"]);continue
                real=np.asarray(row["world_edge_a"])
                error=min(np.max(np.linalg.norm(real-g,axis=1)) for g in (goal,goal[::-1]))
                if not row["passed_numeric"] or error>tol:bad.append([i,"wrong_actual_edge"])
            for i,k in enumerate(keys):
                w=ns[i]*widths[i];a,b=starts[i],ends[i]
                intended=Polygon([a,b,b+w,a+w]);actual=footprints[k]
                if not intended.buffer(tol).covers(actual) or not actual.buffer(tol).covers(intended):
                    bad.append([i,"rim_gap_or_protrusion",k])
            if bad:errors.append([label,"ring",j,bad])
            ring_reports.append(dict(region=label,ring=j,segments=len(p),violations=bad))
        # A fill block at the rim's face height can leak its material over a correct polygon.
        border=union([footprints[k] for k in rim])
        for k in (set() if r.get("flush_fill",False) else ids-rim):
            lo,hi=depths[k]
            if (hi>=-tol or lo<=-th+tol) and footprints[k].intersection(border).area>tol*tol:
                errors.append([label,"fill_exposed_over_rim",k])
        info[label]=(o,u,v,n,footprints,total)
    if not regions:raise ValueError("Empty assembly")
    unowned=sorted(cubes.keys()-taken)
    if unowned:errors.append(["unowned_cubes",unowned])
    graph={k:set() for k in regions}
    interfaces=[]
    for link in spec.get("interfaces",[]):
        a,b=link["a"],link["b"];kind=link["kind"]
        if a==b or a not in regions or b not in regions:raise ValueError("Unknown interface region")
        graph[a].add(b);graph[b].add(a)
        ok=False
        if kind=="edge":
            row=rows.get(link["seam"])
            if row:
                s,t=row["a"],row["b"];A=set(regions[a]["cubes"]);B=set(regions[b]["cubes"])
                ok=bool(row["passed_numeric"] and row["expected_edge_error"] is not None and
                        ((s in A and t in B) or (s in B and t in A)))
        elif kind=="inlay":
            # a is decoration, b is substrate. Only material that reaches the decoration counts.
            o,u,v,n,base,_=info[b]
            if abs(abs(info[a][3]@n)-1)>1e-8:raise ValueError("Inlay and substrate must be parallel")
            base_depth={k:(np.asarray(cubes[k]["corners"])-o)@n for k in base}
            ok=True
            for k in regions[a]["cubes"]:
                pts=np.asarray(cubes[k]["corners"])-o;zs=pts@n
                fp=MultiPoint(np.column_stack((pts@u,pts@v))).convex_hull
                contact=union([base[x] for x,z in base_depth.items() if z.max()>=zs.min()-tol and z.min()<=zs.max()+tol])
                if not contact.buffer(tol).covers(fp):ok=False;break
        else:raise ValueError("Unknown assembly interface kind")
        interfaces.append(dict(a=a,b=b,kind=kind,passed=ok))
        if not ok:errors.append([a,b,kind,"failed"])
    connected=set();pending=[next(iter(graph))]
    while pending:
        k=pending.pop()
        if k not in connected:connected.add(k);pending.extend(graph[k]-connected)
    if len(connected)!=len(regions):errors.append(["unconnected_regions",sorted(regions.keys()-connected)])
    return dict(passed=not errors,rings=ring_reports,interfaces=interfaces,errors=errors)

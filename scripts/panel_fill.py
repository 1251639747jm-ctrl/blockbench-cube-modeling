"""Plan inscribed rectangular fill on a traced panel before allocating Cube IDs."""
import math

import numpy as np
from shapely.geometry import Polygon, box


def plan_fill(residual, target, fits, compact, direction=None):
    axes = {0.}
    for ring in [target.exterior, *target.interiors]:
        points = np.asarray(ring.coords)
        for dx, dy in np.diff(points, axis=0):
            axes.add(round(math.atan2(dy, dx) % (math.pi/2), 10))
    if direction is not None:
        vector = np.asarray(direction, dtype=float)
        if vector.shape != (2,) or not np.isfinite(vector).all() or np.linalg.norm(vector) < 1e-9:
            raise ValueError("fill_direction requires a finite nonzero panel-space vector")
        axes = {math.atan2(vector[1], vector[0])}
    angles = np.array(sorted(axes))
    unit = np.column_stack((np.cos(angles), np.sin(angles)))
    bases = np.stack((unit, np.column_stack((-unit[:,1], unit[:,0]))), axis=1)

    def enclosure(points):
        projections = points @ bases.transpose(0,2,1)
        lo, hi = projections.min(axis=1), projections.max(axis=1)
        sizes = hi-lo
        for i in np.argsort(sizes.prod(axis=1), kind="stable"):
            if min(sizes[i]) <= 0:
                continue
            x,y = lo[i]
            X,Y = hi[i]
            corners = np.array([[x,y],[X,y],[X,Y],[x,Y]]) @ bases[i]
            rect = Polygon(corners)
            if fits(rect):
                return ((lo[i]+hi[i])/2) @ bases[i], bases[i,0], sizes[i], rect
        return None

    pieces = []
    def fill(shape, depth=0):
        if shape.is_empty or shape.area < 1e-12:
            return
        if compact or shape.geom_type == "Polygon":
            hull = np.asarray(shape.convex_hull.exterior.coords[:-1])
            rect = enclosure(hull)
            if rect is not None:
                pieces.append((hull, rect))
                return
        if shape.geom_type != "Polygon":
            for part in shape.geoms:
                fill(part, depth)
            return
        if depth >= 45:
            raise ValueError("Interior subdivision cannot fit at requested tolerance")
        x,y,X,Y = shape.bounds
        split_x = X-x >= Y-y
        a,b = (x,X) if split_x else (y,Y)
        mid = (a+b)/2
        cuts = [pt[0 if split_x else 1] for ring in [shape.exterior,*shape.interiors] for pt in ring.coords]
        candidates = [n for n in cuts if a+(b-a)*.2 < n < b-(b-a)*.2]
        if candidates:
            mid = min(candidates, key=lambda n:abs(n-mid))
        windows = [box(x,y,mid,Y),box(mid,y,X,Y)] if split_x else [box(x,y,X,mid),box(x,mid,X,Y)]
        for window in windows:
            fill(shape.intersection(window), depth+1)
    fill(residual)

    if compact:
        # Two unfilled patches can share a box even across a rim block of the
        # same material and depth. Fit their required area, not the earlier boxes.
        # Trying small patches first leaves the larger interior boxes editable.
        pieces.sort(key=lambda p:p[1][3].area)
        i = 0
        while i < len(pieces):
            a, rect = pieces[i]
            j = i+1
            while j < len(pieces):
                b, other = pieces[j]
                points = np.concatenate((a,b))
                joined = enclosure(points)
                if joined is None:
                    j += 1
                else:
                    a, rect = points, joined
                    pieces.pop(j)
            pieces[i] = a, rect
            i += 1
    return [r for _,r in pieces]

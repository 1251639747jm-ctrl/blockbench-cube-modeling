import copy
import math
import unittest

import numpy as np
from panel import build
from audit_shared_edges import audit


def rectangle(key="panel",**kw):
    return dict(dict(id=key,outer=[[0,0],[8,0],[8,4],[0,4]],base="#667788",rim="#667788",
                     thickness=1.,rim_width=.45,tolerance=.1),**kw)


def cell(lo,hi):
    verts=[[hi[j] if i&(1<<j) else lo[j] for j in range(3)] for i in range(8)]
    faces=[[0,1,3,2],[4,6,7,5],[0,4,5,1],[2,3,7,6],[0,2,6,4],[1,5,7,3]]
    return {"vertices":verts,"faces":faces}


class AssemblyTests(unittest.TestCase):
    def test_one_flush_rectangle_under_rotated_frame(self):
        q=math.sqrt(.5)
        m,h,_=build(rectangle(flush_fill=True,budget=1,u=[q,0,q],v=[0,1,0]))
        self.assertEqual(len(m["elements"]),1)
        ring=h["assembly"]["regions"][0]["rings"][0]
        self.assertEqual(len(set(ring["cubes"])),1)
        self.assertEqual(h["seams"],[])
        self.assertTrue(audit(m,h)["passed_numeric"])
        ring["widths"][1]*=.9
        self.assertFalse(audit(m,h)["passed_numeric"])

    def test_compact_section_covers_four_pockets_with_one_fill(self):
        section=[[-1,-.04],[-.55,-.18],[.55,-.18],[1,-.04],
                 [1,.04],[.55,.18],[-.55,.18],[-1,.04]]
        m,h,st=build(rectangle(outer=section,flush_fill=True,budget=7))
        self.assertLessEqual(len(m["elements"]),7)
        self.assertLessEqual(st["fill_cubes"],1)
        self.assertTrue(audit(m,h)["passed_numeric"])

    def test_inward_bend_and_missing_rim_declaration(self):
        m,h,_=build(rectangle(outer=[[0,0],[9,0],[9,5],[5,4],[0,6]]))
        self.assertTrue(audit(m,h)["assembly"]["passed"])
        h["seams"].pop()
        self.assertFalse(audit(m,h)["passed_numeric"])

    def test_undeclared_fill_protrusion(self):
        m,h,_=build(rectangle());m["elements"][-1]["to"][0]+=7
        report=audit(m,h)
        self.assertTrue(all(s["passed_numeric"] for s in report["seams"]))
        self.assertFalse(report["assembly"]["passed"])

    def test_shared_segment_is_split_before_meshing(self):
        a=rectangle("a");b=rectangle("b",outer=[[2,4],[6,4],[6,7],[2,7]])
        connection=dict(kind="edge",a="a",b="b",expected_edge=[[2,4,0],[6,4,0]])
        m,h,_=build(dict(panels=[a,b],interfaces=[connection]))
        self.assertTrue(audit(m,h)["assembly"]["interfaces"][0]["passed"])
        self.assertEqual(len(h["assembly"]["regions"][0]["rings"][0]["points"]),6)

    def test_floating_inlay(self):
        a=rectangle("base");b=rectangle("inlay",outer=[[2,1],[5,1],[5,3],[2,3]],origin=[0,0,.1])
        conn=dict(kind="inlay",a="inlay",b="base")
        build(dict(panels=[a,b],interfaces=[conn]))
        b["origin"][2]=2
        with self.assertRaisesRegex(ValueError,"Assembly failed"):build(dict(panels=[a,b],interfaces=[conn]))

    def test_solid_missing_inner_void_and_spike(self):
        # Make a closed frame with a separate centre so the cavity fixture is
        # independent of the compact generator's single-Cube rectangle.
        ref=cell([0,0,-1],[8,4,0]);m,h,_=build(rectangle())
        h["solid_target"]=dict(cells=[ref])
        h["assembly"]["regions"][0]["flush_fill"]=True
        m["elements"][-1]["from"][2]=-1.
        m["elements"][-1]["to"][2]=0.
        self.assertTrue(audit(m,h)["whole_solid"]["passed"])
        # Cut a fully enclosed cavity: the external silhouette and every declared seam still match.
        original=m["elements"].pop();r=h["assembly"]["regions"][0]
        r["cubes"].remove(original["uuid"])
        for side in (0,1):
            e=copy.deepcopy(original);e["uuid"]+=str(side)
            if side:e["from"][2]=-.4
            else:e["to"][2]=-.6
            m["elements"].append(e);r["cubes"].append(e["uuid"])
        report=audit(m,h);self.assertTrue(report["whole_solid"]["missing_beyond_tolerance"])
        m["elements"][-1]["to"][2]+=.03
        self.assertTrue(audit(m,h)["whole_solid"]["excess_beyond_tolerance"])

    def test_folded_assembly_and_back_corner(self):
        q=math.sqrt(5);A=rectangle("a",outer=[[0,0],[8,0],[8,q],[0,q]],origin=[0,0,2],
                                    u=[1,0,0],v=[0,2/q,-1/q],thickness=5)
        B=dict(A,id="b",origin=[8,0,2],u=[-1,0,0],v=[0,-2/q,-1/q])
        v=[[x,y,z] for x in [0,8] for y,z in [(-2,-1),(2,-1),(2,1),(0,2),(-2,1)]]
        f=[list(range(5)),list(range(5,10))]+[[i,(i+1)%5,(i+1)%5+5,i+5] for i in range(5)]
        ref=dict(id="roof",vertices=v,faces=f,regions=["a","b"])
        conn=dict(a="a",b="b",kind="edge",expected_edge=[[0,0,2],[8,0,2]])
        m,h,st=build(dict(panels=[A,B],interfaces=[conn],solid_envelopes=[ref]))
        self.assertLess(st["panels"]["a"]["actual_thickness"],5)
        self.assertTrue(audit(m,h)["solid"]["passed"])
        m["elements"][0]["from"][2]-=5
        self.assertGreater(audit(m,h)["solid"]["envelopes"][0]["max_overrun"],0)

    def test_designed_opening_and_unowned_cube(self):
        ref=cell([0,0,-1],[8,4,0]);hole=cell([3,1,-2],[5,3,1])
        m,h,_=build(rectangle(holes=[[[3,1],[5,1],[5,3],[3,3]]],solid_target=dict(cells=[ref],voids=[hole])))
        self.assertTrue(audit(m,h)["whole_solid"]["passed"])
        e=copy.deepcopy(m["elements"][0]);e.update(uuid="plug",rotation=[0,0,0],origin=[0,0,0],to=[5,3,0]);e["from"]=[3,1,-1]
        m["elements"].append(e)
        r=audit(m,h)
        self.assertTrue(r["whole_solid"]["excess_beyond_tolerance"]);self.assertFalse(r["assembly"]["passed"])

if __name__=="__main__":unittest.main()

import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
CLI=[sys.executable,"-B",str(ROOT/"otio_transition_handle_audit.py")]
EX=ROOT/"examples/asymmetric.otio"
BASE=json.loads(EX.read_text(encoding="utf-8"))

def run(doc=None):
    p=subprocess.run(CLI+([str(EX)] if doc is None else ["-"]),
                     input=None if doc is None else json.dumps(doc),capture_output=True,text=True)
    return p.returncode,json.loads(p.stdout) if p.stdout else None

def case():
    x=copy.deepcopy(BASE)
    left,trans,right=x["tracks"]["children"][0]["children"]
    return x,left,trans,right

def avail(clip):
    return clip["media_references"]["DEFAULT_MEDIA"]

class AuditTests(unittest.TestCase):
    def test_asymmetric_handles_missing_only_outgoing_tail(self):
        rc,r=run()
        self.assertEqual(rc,1)
        row=r["rows"][0]
        self.assertEqual((row["outgoing_tail"]["needed_s"],row["outgoing_tail"]["missing_s"]),("1/8","1/24"))
        self.assertEqual((row["incoming_preroll"]["needed_s"],row["incoming_preroll"]["missing_s"]),("1/12","0"))
        self.assertIs(row["outgoing_tail"]["source_range_outside_available"],False)

    def test_mixed_rates_and_boundary_pass(self):
        x,l,t,r=case()
        t["out_offset"].update(value=4,rate=48)
        r["source_range"]["start_time"].update(value=4,rate=48)
        self.assertEqual(run(x)[0],0)

    def test_missing_available_range_is_unknown(self):
        x,l,t,r=case()
        avail(r)["available_range"]=None
        rc,report=run(x)
        self.assertEqual((rc,report["unknown_sides"],report["rows"][0]["incoming_preroll"]["missing_s"]),(1,1,None))

    def test_full_media_used_for_implicit_trim(self):
        x,l,t,r=case()
        r["source_range"]=None
        rc,report=run(x)
        self.assertEqual((rc,report["rows"][0]["incoming_preroll"]["missing_s"]),(1,"1/12"))

    def test_available_range_with_shifted_origin_and_legacy_clip(self):
        x,l,t,r=case()
        r.update(OTIO_SCHEMA="Clip.1",media_reference=avail(r))
        r["source_range"]["start_time"]["value"]=105
        r["media_reference"]["available_range"]["start_time"]["value"]=100
        l["media_references"]["DEFAULT_MEDIA"]["available_range"]["duration"]["value"]=17
        rc,report=run(x)
        self.assertEqual((rc,report["rows"][0]["incoming_preroll"]["available_s"]),(0,"5/24"))

    def test_source_outside_possible_even_when_tail_is_sufficient(self):
        x,l,t,r=case()
        l["source_range"]["start_time"]["value"]=-3
        rc,report=run(x)
        a=report["rows"][0]["outgoing_tail"]
        self.assertEqual((rc,a["status"],a["missing_s"]),(1,"source_outside_available","0"))

    def test_reject_retime_and_negative_offset(self):
        x,l,t,r=case()
        l["effects"]=[{"OTIO_SCHEMA":"LinearTimeWarp.1"}]
        self.assertEqual(run(x)[0],2)
        x,l,t,r=case()
        t["in_offset"]["value"]=-1
        self.assertEqual(run(x)[0],2)

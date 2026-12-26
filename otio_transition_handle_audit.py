"""Report declared source-media handle shortages at simple OTIO cuts."""
import argparse
from decimal import Decimal
from fractions import Fraction
import json
from pathlib import Path
import sys

MAX_BYTES=4_000_000

def require(ok,message):
    if not ok:
        raise ValueError(message)

def unique(items):
    out=dict(items)
    require(len(out)==len(items),"duplicate JSON field")
    return out

def read(file):
    if file=="-":
        data=sys.stdin.buffer.read(MAX_BYTES+1)
    else:
        path=Path(file)
        require(path.is_file(),"expected local regular OTIO file")
        with path.open("rb") as opened:
            data=opened.read(MAX_BYTES+1)
    require(len(data)<=MAX_BYTES,"OTIO exceeds 4 MB")
    return json.loads(data.decode("utf-8-sig"),parse_float=Decimal,object_pairs_hook=unique)

def is_schema(d,*names):
    return type(d) is dict and d.get("OTIO_SCHEMA") in names

def number(x):
    require(type(x) in (int,Decimal),"expected finite numeric OTIO time")
    require(abs(x)<=10**12 and (type(x) is int or -12<=x.as_tuple().exponent<=12),
            "OTIO numeric precision or magnitude is outside scope")
    return Fraction(x)

def time(d):
    require(is_schema(d,"RationalTime.1"),"expected RationalTime.1")
    rate=number(d.get("rate"))
    require(rate>0,"RationalTime rate must be positive")
    return number(d.get("value"))/rate

def span(d):
    require(is_schema(d,"TimeRange.1"),"expected TimeRange.1")
    start,length=time(d.get("start_time")),time(d.get("duration"))
    require(length>=0,"negative range duration")
    return start,start+length

def flat(obj):
    require(not obj.get("effects") and obj.get("enabled",True) is True,
            "disabled items or effects are outside scope")

def name(d):
    x=d.get("name","")
    require(type(x) is str,"item name must be a string")
    return x

def clip(d):
    require(is_schema(d,"Clip.1","Clip.2"),"transition neighbors must be direct Clips")
    flat(d)
    if is_schema(d,"Clip.1"):
        ref=d.get("media_reference")
    else:
        refs=d.get("media_references")
        key=d.get("active_media_reference_key")
        require(type(refs) is dict and type(key) is str and key in refs,"missing active Clip.2 media reference")
        ref=refs[key]
    require(ref is None or is_schema(ref,"ExternalReference.1","MissingReference.1"),
            "only ExternalReference.1 and MissingReference.1 are supported")
    av=ref.get("available_range") if ref else None
    available=span(av) if av is not None else None
    source=span(d["source_range"]) if d.get("source_range") is not None else available
    return source,available

def check_neighbour(d,needed,left):
    source,available=clip(d)
    if source is None or available is None:
        return {"clip":name(d),"status":"unknown","needed_s":str(needed),
            "available_s":None,"missing_s":None,"source_range_outside_available":None}
    before_after=available[1]-source[1] if left else source[0]-available[0]
    handle=max(Fraction(0),before_after)
    missing=max(Fraction(0),needed-handle)
    source_bad=source[0]<available[0] or source[1]>available[1]
    return {"clip":name(d),"status":"short" if missing else "source_outside_available" if source_bad else "ok",
            "needed_s":str(needed),"available_s":str(handle),"missing_s":str(missing),
            "source_range_outside_available":source_bad}

def children(node):
    flat(node)
    require(node.get("source_range") is None,"track or stack trims are outside scope")
    c=node.get("children")
    require(type(c) is list and len(c)<=10000,"invalid or oversized child list")
    return c

def audit(doc):
    require(is_schema(doc,"Timeline.1"),"expected Timeline.1")
    stack=doc.get("tracks")
    require(is_schema(stack,"Stack.1"),"expected a Track stack")
    rows=[]
    for ti,track in enumerate(children(stack)):
        require(is_schema(track,"Track.1"),"expected flat tracks")
        items=children(track)
        require(all(is_schema(x,"Clip.1","Clip.2","Gap.1","Transition.1") for x in items),
                "unsupported nested item on track")
        for i,item in enumerate(items):
            if not is_schema(item,"Transition.1") or item.get("enabled",True) is False:
                continue
            require(0<i<len(items)-1,"transition at track edge is outside scope")
            in_offset,out_offset=time(item.get("in_offset")),time(item.get("out_offset"))
            require(in_offset>=0 and out_offset>=0 and in_offset+out_offset>0,
                    "expected nonnegative offsets with positive duration")
            rows.append({"track_index":ti,"item_index":i,"name":name(item),
                         "outgoing_tail":check_neighbour(items[i-1],out_offset,True),
                         "incoming_preroll":check_neighbour(items[i+1],in_offset,False)})
    require(rows,"no active supported transitions to audit")
    status=[x[k]["status"] for x in rows for k in ("outgoing_tail","incoming_preroll")]
    return {"pass":all(s=="ok" for s in status),"transition_count":len(rows),
            "unknown_sides":status.count("unknown"),"short_sides":status.count("short"),"rows":rows}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",help=".otio JSON file or - for stdin")
    args=p.parse_args()
    try:
        r=audit(read(args.input))
    except (OSError,ValueError,TypeError,RecursionError,ArithmeticError) as exc:
        print(f"Invalid or unsupported input: {exc}",file=sys.stderr)
        return 2
    print(json.dumps(r,indent=2,allow_nan=False))
    return int(not r["pass"])

if __name__=="__main__":
    raise SystemExit(main())

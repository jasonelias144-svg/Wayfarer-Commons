"""Independent Open Worlds shell/1 peer. Python 3.10+ and cryptography."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import sys
import time
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat

VERSION = "open-worlds.shell/1"
FACES = ["A", *("N"+str(n) for n in range(1,6)), *("F"+str(n) for n in range(1,6)), "P"]
TAG = r"[a-z0-9][a-z0-9-]{0,39}"

def canonical(doc):
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()

def require(ok, message):
    if not ok:
        raise ValueError(message)

def match(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None

def integer(value, low, high):
    return type(value) is int and low <= value <= high

def door(value):
    if value is None:return True
    if not match(r"https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}(?:/[A-Za-z0-9._~-]+)*/",value) or len(value)>300:return False
    host=urlsplit(value).hostname
    # Only DNS names with a textual final label; a locator is a browser door.
    return bool(host and re.search(r"[a-z]",host.split(".")[-1]) and not any(p in (".","..") for p in value.split("/")))

def endpoint(p):
    return type(p) is list and len(p)==3 and match(r"[a-f0-9]{64}",p[0]) and p[1] in FACES and integer(p[2],1,2**31-1)

def validate(d):
    require(type(d) is dict and d.get("v")==VERSION and match(r"[a-f0-9]{64}",d.get("node")), "Invalid node or version")
    base={"v","node","kind"}
    if d["kind"]=="manifest":
        require(d.keys()==base|{"name","topics","entry"} and door(d["entry"]) and match(r"[ -~]{1,80}",d["name"]), "Invalid manifest")
        t=d["topics"]
        require(type(t) is list and len(t)<=24 and all(match(TAG,x) for x in t) and len(set(t))==len(t), "Invalid topics")
    elif d["kind"]=="release":
        require(d.keys()==base|{"face","rev"} and endpoint([d["node"],d["face"],d["rev"]]),"Invalid release")
    else:
        require(d["kind"]=="bind" and d.keys()==base|{"pact"}, "Invalid operation")
        p=d["pact"]
        require(type(p) is dict and p.keys()=={"a","b","doors","twist","topic","issued","until","nonce"}, "Invalid agreement")
        require(type(p["doors"]) is list and len(p["doors"])==2 and all(door(x) for x in p["doors"]),"Invalid visitor addresses")
        require(endpoint(p["a"]) and endpoint(p["b"]) and p["a"][0]!=p["b"][0] and d["node"] in (p["a"][0],p["b"][0]), "Invalid endpoints")
        require(integer(p["twist"],0,4) and match(TAG,p["topic"]) and match(r"[a-f0-9]{32}",p["nonce"]), "Invalid orientation or topic")
        require(integer(p["issued"],0,9999999999) and integer(p["until"],p["issued"]+1,p["issued"]+86400), "Invalid lease")

def verify(e):
    require(type(e) is dict and e.keys()=={"doc","signature"} and match(r"[a-f0-9]{128}",e["signature"]), "Invalid envelope")
    d=e["doc"]
    validate(d)
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(d["node"])).verify(bytes.fromhex(e["signature"]),canonical(d))
    return d

def sign(key,d):
    validate(d)
    return {"doc":d,"signature":key.sign(canonical(d)).hex()}

def read_packet(path):
    with open(path,"rb") if path!="-" else __import__("contextlib").nullcontext(sys.stdin.buffer) as f:
        data=f.read(4097)
    require(len(data)<=4096,"Packet exceeds 4096 bytes")
    e=json.loads(data)
    verify(e)
    return e

def ends(doc):
    if doc["kind"]=="release":return [doc["node"],doc["face"],doc["rev"]],None
    p=doc["pact"]
    return (p["a"],p["b"]) if doc["node"]==p["a"][0] else (p["b"],p["a"])

def status(row,now):
    if row is None:return {"state":"open","rev":0}
    d=row["own"]["doc"]
    own,other=ends(d)
    if d["kind"]=="release":return {"state":"open","rev":own[2]}
    p=d["pact"]
    state="offered" if p["a"][0]==d["node"] else "awaiting peer"
    if row["peer"]:
        rd=row["peer"]["doc"]
        state="joined" if rd["kind"]=="bind" and rd["pact"]==p else "detached"
    if p["until"]<=now:state="expired"
    view=dict(state=state,rev=own[2],peer=other[0],peerFace=other[1],topic=p["topic"],twist=p["twist"],until=p["until"])
    if state=="joined":view["entry"]=p["doors"][1 if d["node"]==p["a"][0] else 0]
    return view

def advance(row,node,face,e,now):
    d=verify(e)
    require(d["kind"]!="manifest","A face record is required")
    here,_=ends(d)
    if here[0]==node:
        prev=row and row["own"]["doc"]
        if prev==d:return row
        old=status(row,now)
        require(here[1]==face and here[2]==old["rev"]+1,"Wrong local face or generation")
        if d["kind"]=="bind":
            require(old["state"] in ("open","expired","detached") and d["pact"]["issued"]<=now+60 and d["pact"]["until"]>now,"Face occupied or lease outside its window")
        return {"own":e,"peer":None}
    require(row and row["own"]["doc"]["kind"]=="bind","No local agreement")
    ld=row["own"]["doc"]
    _,target=ends(ld)
    require(here[:2]==target[:2] and here[2]>=target[2],"Wrong peer or obsolete generation")
    if here[2]==target[2] and d["kind"]=="bind":require(d["pact"]==ld["pact"],"Agreement differs")
    if row["peer"]:
        prior=row["peer"]["doc"]
        if prior==d:return row
        require(ends(prior)[0][2]<here[2],"Obsolete or conflicting peer head")
    return {"own":row["own"],"peer":e}

def initialize(root,name,topics,entry):
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    key=Ed25519PrivateKey.generate()
    node=key.public_key().public_bytes_raw().hex()
    manifest=sign(key,dict(kind="manifest",v=VERSION,node=node,name=name,topics=topics,entry=entry))
    # The identity and manifest appear in one transaction. Repeated init cannot replace them.
    with sqlite3.connect(root/"shell.db") as db:
        db.execute("CREATE TABLE IF NOT EXISTS identity(id INTEGER PRIMARY KEY CHECK(id=1), secret BLOB, manifest TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS faces(face TEXT PRIMARY KEY, data TEXT)")
        db.execute("INSERT INTO identity VALUES(1,?,?)",(key.private_bytes(Encoding.Raw,PrivateFormat.Raw,NoEncryption()),canonical(manifest).decode()))
    return manifest

def run(root,args):
    op=args.op
    if op=="init":return initialize(root,args.name,args.topics,args.entry)
    require((root/"shell.db").is_file(),"Initialize this peer first")
    with sqlite3.connect(root/"shell.db",timeout=10) as db:
        db.execute("BEGIN IMMEDIATE")
        secret,manifest=db.execute("SELECT secret,manifest FROM identity WHERE id=1").fetchone()
        manifest=json.loads(manifest); node=manifest["doc"]["node"]
        if op=="manifest":return manifest
        if op=="compare":
            peer=read_packet(args.packet)["doc"]
            require(peer["kind"]=="manifest","Expected a manifest")
            return dict(peer=peer["name"],common=sorted(set(peer["topics"])&set(manifest["doc"]["topics"])))
        now=int(time.time())
        e=read_packet(args.packet) if op in ("offer","accept","receive") else None
        if op=="accept":
            d=e["doc"]
            require(d["kind"]=="bind" and d["node"]==d["pact"]["a"][0] and d["pact"]["b"][0]==node,"Offer is not addressed to this peer")
            require(d["pact"]["doors"][1]==manifest["doc"]["entry"],"Offer identifies a different visiting address for this peer")
            face=d["pact"]["b"][1]
        else:face=args.face
        found=db.execute("SELECT data FROM faces WHERE face=?",(face,)).fetchone()
        row=json.loads(found[0]) if found else None
        current=status(row,now)
        if op=="status":return current
        if op=="head":return row["own"] if row else None
        key=Ed25519PrivateKey.from_private_bytes(secret)
        if op=="offer":
            peer=e["doc"]
            require(peer["kind"]=="manifest","Expected a peer manifest")
            p=dict(a=[node,face,current["rev"]+1],b=[peer["node"],args.peer_face,args.peer_rev],twist=args.twist,topic=args.topic,doors=[manifest["doc"]["entry"],peer["entry"]],
                   issued=now,until=now+args.seconds,nonce=secrets.token_hex(16))
            out=sign(key,dict(v=VERSION,kind="bind",node=node,pact=p))
        elif op=="accept":out=sign(key,dict(v=VERSION,kind="bind",node=node,pact=e["doc"]["pact"]))
        elif op=="release":
            if row and row["own"]["doc"]["kind"]=="release":return row["own"]
            out=sign(key,dict(v=VERSION,kind="release",node=node,face=face,rev=current["rev"]+1))
        else:out=e
        row=advance(row,node,face,out,now)
        if op=="accept":row=advance(row,node,face,e,now)
        db.execute("INSERT OR REPLACE INTO faces VALUES (?,?)",(face,canonical(row).decode()))
        return status(row,now) if op=="receive" else out

def main():
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("directory",type=Path)
    commands=ap.add_subparsers(dest="op",required=True)
    p=commands.add_parser("init");p.add_argument("name");p.add_argument("topics",nargs="*");p.add_argument("--entry",default=None)
    commands.add_parser("manifest")
    for name in ("status","head","offer","receive","release"):
        p=commands.add_parser(name);p.add_argument("face",choices=FACES)
        if name in ("offer","receive"):p.add_argument("packet")
        if name=="offer":
            p.add_argument("peer_face",choices=FACES);p.add_argument("peer_rev",type=int)
            p.add_argument("twist",type=int,choices=range(5));p.add_argument("topic");p.add_argument("--seconds",type=int,default=3600)
    for name in ("accept","compare"):
        commands.add_parser(name).add_argument("packet")
    args=ap.parse_args()
    try:print(json.dumps(run(args.directory,args),ensure_ascii=False,separators=(",",":")))
    except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,InvalidSignature) as exc:
        sys.exit(str(exc) or "Invalid signature")
if __name__=="__main__":main()

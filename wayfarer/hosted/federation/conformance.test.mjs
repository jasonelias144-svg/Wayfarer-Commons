import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import {faces,rim,verify,apply,describe} from "./protocol.mjs";
const load=name=>JSON.parse(readFileSync(new URL(name,import.meta.url)));
const frame=load("./frame.json"),v=load("./vectors.json"),a=v.alder.doc.node,b=v.reed.doc.node,t=v.offer.doc.pact.issued;
const dot=(x,y)=>x.reduce((s,z,i)=>s+z*y[i],0);
const cross=(x,y)=>[x[1]*y[2]-x[2]*y[1],x[2]*y[0]-x[0]*y[2],x[0]*y[1]-x[1]*y[0]];
test("twenty corners, thirty shared edges, twelve outward faces and all five reversible alignments",()=>{
  assert.deepEqual(Object.keys(frame.faces),faces);assert.equal(Object.keys(frame.corners).length,20);
  const edges=new Map();
  for(const f of faces){
    const corners=frame.faces[f],vs=corners.map(id=>frame.corners[id]),center=[0,1,2].map(k=>vs.reduce((s,x)=>s+x[k],0)/5);
    assert.equal(new Set(corners).size,5);
    corners.forEach((id,i)=>{
      assert(id.split(".").includes(f));
      assert(dot(cross(vs[i],vs[(i+1)%5]),center)>0);
      const edge=[id,corners[(i+1)%5]].sort().join("/");
      edges.set(edge,(edges.get(edge)||0)+1);
    });
    for(const remote of faces)for(let k=0;k<5;k++){
      const m=rim(k);
      for(let i=0;i<5;i++){assert.equal(m[m[i]],i);assert.equal(m[(i+1)%5],(m[i]+4)%5);assert(frame.faces[remote][m[i]]);}
    }
  }
  assert.equal(edges.size,30);assert([...edges.values()].every(i=>i===2));
  assert.deepEqual(rim(1),[1,0,4,3,2]);assert.throws(()=>rim(5));
});
test("Python signatures, exact reciprocal assent and independently usable release",async()=>{
  for(const e of Object.values(v))assert.deepEqual(await verify(e),e.doc);
  const edited=structuredClone(v.offer);edited.doc.pact.twist=0;await assert.rejects(verify(edited));
  const own=apply(null,a,"N2",v.offer,t);assert.equal(describe(own,t).state,"offered");
  assert.throws(()=>apply(null,b,"F4",v.offer,t));
  const br=apply(apply(null,b,"F4",v.accept,t),b,"F4",v.offer,t);
  assert.equal(describe(br,t).state,"joined");
  const joined=apply(own,a,"N2",v.accept,t);assert.equal(describe(joined,t).state,"joined");
  assert.equal(apply(joined,a,"N2",v.accept,t),joined);
  assert.equal(describe(joined,t+3600).state,"expired");assert.equal(describe(joined,t+3600).entry,undefined);
  const free=apply(joined,a,"N2",v.release,t);assert.equal(describe(free,t).state,"detached");
  assert.throws(()=>apply(free,a,"N2",v.accept,t));
  assert.throws(()=>apply(null,a,"N2",v.offer,t+3600));
});

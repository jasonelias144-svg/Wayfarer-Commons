import test from "node:test";
import assert from "node:assert/strict";
import {catalog,selection} from "./model.mjs";
import {templatesAPI} from "./service.mjs";

function apiHarness(){
  const rows=new Map();
  const bucket={get:async key=>rows.get(key),head:async key=>rows.get(key),
    list:async({prefix,limit,startAfter})=>{const objects=[...rows.values()].filter(r=>r.key.startsWith(prefix)&&(!startAfter||r.key>startAfter)).sort((a,b)=>a.key.localeCompare(b.key));return{objects:objects.slice(0,limit),truncated:objects.length>limit};},
    put:async(key,text,{onlyIf,customMetadata})=>{
      const old=rows.get(key);
      if(old&&onlyIf.etagDoesNotMatch==="*"||onlyIf.etagMatches&&onlyIf.etagMatches!==old?.etag)return null;
      const obj={key,etag:crypto.randomUUID(),customMetadata,json:async()=>JSON.parse(text)};rows.set(key,obj);return obj;
    }};
  return (path,body,actor="first",origin="https://test.local")=>templatesAPI(new Request("https://test.local/api/templates/"+path,{
    method:body?"POST":"GET",headers:{"content-type":"application/json",origin,...(actor?{"oai-authenticated-user-id":actor}:{})},...(body?{body:JSON.stringify(body)}:{})}),{BUCKET:bucket});
}
test("all 36 shared recipes create usable independent records; retries, boundaries and relay rules hold",async()=>{
  const call=apiHarness();
  for(const group of ["worlds","projects","spaces"]){
    for(const recipe of catalog.families[group].templates){
      const path=group+"/"+crypto.randomUUID(),q={slot:recipe.slot,title:"First edition"};
      assert.equal((await call(path,q,null)).status,403);
      assert.equal((await call(path,q,"first","https://elsewhere.test")).status,403);
      assert.equal((await call(path,q)).status,201);assert.equal((await call(path,q)).status,200);
      assert.equal((await call(path,q,"other")).status,409);
      const turn={action:recipe.actions[0],body:"One contribution"},t=path+"/turn/"+crypto.randomUUID();
      assert.equal((await call(t,turn)).status,201);assert.equal((await call(t,turn)).status,200);
      assert.equal((await call(t,{...turn,body:"altered"})).status,409);
      if(recipe.rule==="relay")assert.equal((await call(path+"/turn/"+crypto.randomUUID(),turn)).status,409);
      assert.equal((await call(path+"/turn/"+crypto.randomUUID(),{action:recipe.actions[1],body:"Second contribution"},"second")).status,201);
      const s=await (await call(path)).json();assert.deepEqual(s.recipe,recipe);assert.equal(s.count,2);
      assert.ok(!("owner" in s));assert.ok(!("actor" in s.turns[0]));
    }
    assert.equal((await (await call(group)).json()).items.length,12);
  }
});
test("two simultaneous contributors and a later page retain every accepted turn",async()=>{
  const call=apiHarness(),path="spaces/"+crypto.randomUUID();await call(path,{slot:1,title:"Courtyard"});
  const add=i=>call(path+"/turn/"+crypto.randomUUID(),{action:"Question",body:"Turn "+i},"resident "+i);
  const two=await Promise.all([add(0),add(1)]);assert.deepEqual(two.map(r=>r.status),[201,201]);
  for(let i=2;i<30;i++)assert.equal((await add(i)).status,201);
  const recent=await (await call(path)).json(),early=await (await call(path+"/page/1")).json();
  assert.equal(recent.hasOlder,true);assert.equal(early.hasOlder,false);assert.equal(recent.turns.length,25);
  assert.equal(new Set([...recent.turns,...early.turns].map(t=>t.body)).size,30);
});

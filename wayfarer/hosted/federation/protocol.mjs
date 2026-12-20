export const version="open-worlds.shell/1";
export const faces=["A","N1","N2","N3","N4","N5","F1","F2","F3","F4","F5","P"];
const pub=/^[0-9a-f]{64}$/,signature=/^[0-9a-f]{128}$/,tag=/^[a-z0-9][a-z0-9-]{0,39}$/;
const number=(v,min,max)=>Number.isSafeInteger(v)&&v>=min&&v<=max;
const exact=(o,keys)=>o&&typeof o==="object"&&!Array.isArray(o)&&Object.keys(o).length===keys.length&&keys.every(k=>Object.hasOwn(o,k));
const hex=(re,x)=>typeof x==="string"&&re.test(x);
const bytes=s=>Uint8Array.from(s.match(/../g),p=>parseInt(p,16));
export function canonical(v){
  if(Array.isArray(v))return "["+v.map(canonical).join(",")+"]";
  if(v&&typeof v==="object")return "{"+Object.keys(v).sort().map(k=>JSON.stringify(k)+":"+canonical(v[k])).join(",")+"}";
  return JSON.stringify(v);
}
function door(value){
  if(value===null)return true;
  if(typeof value!=="string"||value.length>300||!/^https:\/\/(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}(?:\/[A-Za-z0-9._~-]+)*\/$/.test(value))return false;
  try{return /[a-z]/.test(new URL(value).hostname.split(".").at(-1))&&new URL(value).href===value&&!value.split("/").some(part=>part==="."||part==="..");}catch{return false;}
}
function socket(p){
  return Array.isArray(p)&&p.length===3&&hex(pub,p[0])&&faces.includes(p[1])&&number(p[2],1,2147483647);
}
function contract(c){
  return exact(c,["a","b","doors","twist","topic","issued","until","nonce"])&&Array.isArray(c.doors)&&c.doors.length===2&&c.doors.every(door)&&socket(c.a)&&socket(c.b)&&c.a[0]!==c.b[0]&&
    number(c.twist,0,4)&&hex(tag,c.topic)&&number(c.issued,0,9999999999)&&number(c.until,c.issued+1,c.issued+86400)&&hex(/^[a-f0-9]{32}$/,c.nonce);
}
export function suitable(d){
  if(!d||d.v!==version||!hex(pub,d.node))return false;
  if(d.kind==="manifest")return exact(d,["v","kind","node","name","topics","entry"])&&door(d.entry)&&typeof d.name==="string"&&/^[ -~]{1,80}$/.test(d.name)&&
    Array.isArray(d.topics)&&d.topics.length<=24&&d.topics.every(t=>hex(tag,t))&&new Set(d.topics).size===d.topics.length;
  if(d.kind==="release")return exact(d,["v","kind","node","face","rev"])&&socket([d.node,d.face,d.rev]);
  return d.kind==="bind"&&exact(d,["v","kind","node","pact"])&&contract(d.pact)&&[d.pact.a[0],d.pact.b[0]].includes(d.node);
}
export async function verify(envelope){
  if(!exact(envelope,["doc","signature"])||!suitable(envelope.doc)||!hex(signature,envelope.signature))throw Error("Invalid shell packet.");
  const key=await crypto.subtle.importKey("raw",bytes(envelope.doc.node),{name:"Ed25519"},false,["verify"]);
  if(!await crypto.subtle.verify("Ed25519",key,bytes(envelope.signature),new TextEncoder().encode(canonical(envelope.doc))))throw Error("Signature did not verify.");
  return envelope.doc;
}
export function ends(d){
  if(d.kind==="release")return {own:[d.node,d.face,d.rev]};
  return d.node===d.pact.a[0]?{own:d.pact.a,other:d.pact.b}:{own:d.pact.b,other:d.pact.a};
}
export function rim(twist){
  if(!number(twist,0,4))throw Error("Choose a twist from 0 to 4.");
  return Array.from({length:5},(_,i)=>(twist-i+5)%5);
}
export function describe(row,now){
  const doc=row?.own?.doc;
  if(!doc||doc.kind==="release")return {state:"open",rev:doc?.rev??0};
  const {own,other}=ends(doc),p=doc.pact,remote=row.peer?.doc;
  let state=doc.node===p.a[0]?"offered":"awaiting peer";
  if(remote){
    if(ends(remote).own[2]>other[2]||remote.kind!=="bind"||canonical(remote.pact)!==canonical(p))state="detached";
    else state="joined";
  }
  if(p.until<=now)state="expired";
  return {state,rev:own[2],peer:other[0],peerFace:other[1],twist:p.twist,topic:p.topic,until:p.until,...(state==="joined"?{entry:p.doors[doc.node===p.a[0]?1:0]}:{})};
}
// Call only after signature verification. Return the candidate whole-face row
// to commit with compare-and-swap. A duplicate returns the input row.
export function apply(row,local,face,env,now){
  const d=env.doc;
  if(d.kind==="manifest")throw Error("A face packet is required.");
  const {own,other}=ends(d);
  if(own[0]===local){
    if(own[1]!==face)throw Error("Wrong local face.");
    const prev=row?.own?.doc,rev=prev?ends(prev).own[2]:0;
    if(prev&&canonical(prev)===canonical(d))return row;
    if(own[2]!==rev+1)throw Error("Local face revision conflict.");
    if(d.kind==="bind"){
      if(d.pact.until<=now||d.pact.issued>now+60)throw Error("Lease outside its valid window.");
      if(!["open","expired","detached"].includes(describe(row,now).state))throw Error("Release the occupied face first.");
    }
    return {own:env,peer:null};
  }
  const localDoc=row?.own?.doc;
  if(localDoc?.kind!=="bind")throw Error("No local agreement for this peer.");
  const target=ends(localDoc).other;
  if(own[0]!==target[0]||own[1]!==target[1]||own[2]<target[2])throw Error("Peer face or generation differs.");
  if(own[2]===target[2]&&d.kind==="bind"&&(other[0]!==local||other[1]!==face||canonical(d.pact)!==canonical(localDoc.pact)))throw Error("The two parties signed different agreements.");
  if(row.peer){
    const prior=row.peer.doc,prev=ends(prior).own[2];
    if(canonical(prior)===canonical(d))return row;
    if(own[2]<=prev)throw Error("Stale or conflicting peer record.");
  }
  return {...row,peer:env};
}

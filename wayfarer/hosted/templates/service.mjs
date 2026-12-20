import {catalog,selection} from "./model.mjs";
import {address,validKey} from "../homes/keys.mjs";

const groups=["worlds","projects","spaces"];
const uuid=/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;
const reply=(data,status=200)=>Response.json(data,{status,headers:{"cache-control":"no-store"}});
const fail=(message,status)=>reply({error:message},status);
const clean=(v,max)=>typeof v==="string"&&v.trim().length>0&&v.length<=max&&!/[\u0000-\u0008\u000b-\u001f\u007f]/.test(v);
const summary=state=>({id:state.id,group:state.group,title:state.title,slot:state.recipe.slot,template:state.recipe.name,
  url:"/templates/#"+state.group+"/"+state.id});
async function writer(req,bucket) {
  const proof=req.headers.get("x-home-proof");
  if (proof) return validKey(proof)&&await bucket.head("homes/v1/vault/"+await address(proof))
    ? address("templates/resident/"+proof):null;
  const account=req.headers.get("oai-authenticated-user-id");
  return account?address("templates/visitor/"+account):null;
}
export async function templatesAPI(req,{BUCKET:bucket}) {
  const url=new URL(req.url),parts=url.pathname.slice("/api/templates/".length).split("/");
  const [group,id,operation,arg]=parts;
  if (req.method==="GET"&&parts.length===1&&group==="catalog") return reply(catalog);
  if (!groups.includes(group)) return fail("Unknown shared template family.",404);
  const prefix="templates/v1/"+group+"/";
  if (req.method==="GET" && (parts.length===1 || (parts.length===3 && id==="after" && uuid.test(operation)))) {
    const list=await bucket.list({prefix,limit:30,include:["customMetadata"],...(id?{startAfter:prefix+operation}:{})});
    const items=list.objects.map(o=>JSON.parse(o.customMetadata.summary));
    return reply({items,next:list.truncated?items.at(-1).id:null});
  }
  if (!uuid.test(id)) return fail("Unknown template instance.",404);
  const key=prefix+id;
  if(req.method==="GET" && (parts.length===2||(parts.length===4&&operation==="page"&&/^(0|[1-9]\d{0,7})$/.test(arg)))) {
    const object=await bucket.get(key);
    if(!object) return fail("This instance has not been created.",404);
    const state=await object.json(),page=Number(arg??0),end=Math.max(0,state.turns.length-page*25);
    return reply({...summary(state),recipe:state.recipe,count:state.turns.length,hasOlder:end>25,
      turns:state.turns.slice(Math.max(0,end-25),end).map(({action,body,at})=>({action,body,at}))});
  }
  if(req.method!=="POST")return fail("Unknown template operation.",405);
  if((req.headers.get("origin")&&req.headers.get("origin")!==url.origin)||!req.headers.get("content-type")?.startsWith("application/json"))
    return fail("Use the Commons template desk.",403);
  const actor=await writer(req,bucket);
  if(!actor)return fail("Sign in or use your own resident seat.",403);
  const raw=await req.text();
  if(raw.length>6500)return fail("Contribution too long.",413);
  let data;
  try {data=JSON.parse(raw);}catch{return fail("Invalid information.",400);}
  if(!data||typeof data!=="object"||Array.isArray(data))return fail("Invalid information.",400);
  if(parts.length===2) {
    if(!Number.isInteger(data.slot)||data.slot<1||data.slot>12||!clean(data.title,80))return fail("Choose a concrete template and a title of up to 80 characters.",422);
    const state={group,id,title:data.title.trim(),owner:actor,recipe:selection(group,data.slot).template,turns:[]};
    const meta={summary:JSON.stringify(summary(state))};
    if(await bucket.put(key,JSON.stringify(state),{onlyIf:{etagDoesNotMatch:"*"},customMetadata:meta}))return reply(summary(state),201);
    const old=await (await bucket.get(key)).json();
    return old.owner===actor&&old.recipe.slot===data.slot&&old.title===state.title?reply(summary(old)):fail("This instance ID is already in use.",409);
  }
  if(parts.length!==4||operation!=="turn"||!uuid.test(arg)||!clean(data.body,900))return fail("Choose an action and write up to 900 characters.",422);
  for(let attempt=0;attempt<5;attempt++){
    const object=await bucket.get(key);
    if(!object)return fail("This instance has not been created.",404);
    const state=await object.json(),prior=state.turns.find(t=>t.id===arg);
    if(prior)return prior.actor===actor&&prior.body===data.body.trim()&&prior.action===data.action?reply({recorded:true}):fail("This turn ID is already in use.",409);
    if(!state.recipe.actions.includes(data.action))return fail("Choose one of the available actions.",422);
    if(state.recipe.rule==="relay"&&state.turns.at(-1)?.actor===actor)return fail("A different participant has the next turn.",409);
    state.turns.push({id:arg,actor,at:Date.now(),action:data.action,body:data.body.trim()});
    if(await bucket.put(key,JSON.stringify(state),{onlyIf:{etagMatches:object.etag},customMetadata:object.customMetadata}))return reply({recorded:true},201);
  }
  return fail("The room changed. Retry this turn.",409);
}

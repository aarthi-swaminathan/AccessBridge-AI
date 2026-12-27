// Minimal MCP client (Streamable HTTP) plus the bridge that turns server tools into agent tools.
// No Chrome APIs here, so the same file runs in the side panel, in Node tests and in the CLI runner.
const MCP_PROTOCOL="2025-06-18";
// Optional arguments a small model tends to invent; the server is still the authority on them.
const MCP_HIDDEN_ARGS=["expected_version"];

function mcpCheckUrl(url){
 let u;try{u=new URL(String(url).trim());}catch(e){u=null;}
 // The key must never leave this computer.
 if(!u||u.protocol!=="http:"||!["127.0.0.1","localhost"].includes(u.hostname)||u.username||u.password)
  throw Error("MCP_BAD_URL: the server address must look like http://127.0.0.1:8000/mcp. Next step: fix it in the MCP server settings.");
 u.hostname="127.0.0.1"; // one name only, so the owner's sign-in cookie and the dashboard link always match
 return u.href;
}
function mcpReadBody(text,contentType,id){
 if(/text\/event-stream/i.test(contentType||"")){
  for(const block of text.split(/\r?\n\r?\n/)){
   const data=block.split(/\r?\n/).filter(l=>l.startsWith("data:")).map(l=>l.slice(5).trimStart()).join("\n");
   if(!data)continue;
   let m;try{m=JSON.parse(data);}catch(e){continue;}
   if(m.id===id)return m;
  }
  throw Error("MCP_BAD_REPLY: the server's reply did not contain an answer. Next step: restart the MCP server.");
 }
 try{return JSON.parse(text);}catch(e){throw Error("MCP_BAD_REPLY: the server's reply was not JSON. Next step: check the server address points to the AccessBridge MCP server.");}
}

class McpClient{
 constructor(url,key,{fetchImpl,timeoutMs=40000}={}){
  this.url=mcpCheckUrl(url);this.key=String(key||"").trim();this.fetch=fetchImpl||((...a)=>fetch(...a));this.timeoutMs=timeoutMs;this.nextId=1;
  if(!/^[\x21-\x7e]+$/.test(this.key))throw Error("MCP_NO_KEY: the access key is missing or has spaces. Next step: copy the writer or reader key from server/.env.");
 }
 get origin(){return new URL(this.url).origin;}
 async post(body){
  const c=new AbortController(),timer=setTimeout(()=>c.abort(),this.timeoutMs);
  try{
   const r=await this.fetch(this.url,{method:"POST",signal:c.signal,headers:{"Content-Type":"application/json","Accept":"application/json, text/event-stream","MCP-Protocol-Version":MCP_PROTOCOL,"Authorization":"Bearer "+this.key},body:JSON.stringify(body)});
   if(r.status===401)throw Error("MCP_UNAUTHORIZED: the server rejected the access key. Next step: copy the writer or reader key from server/.env again.");
   if(!r.ok)throw Error("MCP_HTTP_"+r.status+": the server refused the request. Next step: check the server console.");
   if(body.id===undefined)return null;
   return mcpReadBody(await r.text(),r.headers.get("content-type"),body.id);
  }catch(e){
   if(String(e.message).startsWith("MCP_"))throw e;
   if(e.name==="AbortError")throw Error("MCP_TIMEOUT: the server did not answer in time. Next step: do not repeat a change; check with read_reports first.");
   throw Error("MCP_UNREACHABLE: cannot reach the MCP server at "+this.origin+". Next step: tell the user to start it with 'python -m a11y_server' in the server folder.");
  }finally{clearTimeout(timer);}
 }
 async request(method,params){
  const m=await this.post({jsonrpc:"2.0",id:this.nextId++,method,params});
  if(m.error)throw Error("MCP_ERROR: "+m.error.message+" Next step: check the tool name and arguments.");
  return m.result;
 }
 async connect(){
  const r=await this.request("initialize",{protocolVersion:MCP_PROTOCOL,capabilities:{},clientInfo:{name:"accessbridge-agent",version:"3.0.0"}});
  await this.post({jsonrpc:"2.0",method:"notifications/initialized"});
  return r.serverInfo;
 }
 async listTools(){return (await this.request("tools/list",{})).tools;}
 async callTool(name,args){
  const r=await this.request("tools/call",{name,arguments:args});
  const text=(r.content||[]).filter(c=>c.type==="text").map(c=>c.text).join("\n");
  if(r.isError)throw Error(text||"The tool failed without a message. Next step: tell the user.");
  try{return JSON.parse(text);}catch(e){return {text};}
 }
}

function mcpParams(schema){
 const out={},required=(schema&&schema.required)||[];
 for(const [name,p] of Object.entries((schema&&schema.properties)||{})){
  if(MCP_HIDDEN_ARGS.includes(name))continue;
  const type=p.type||((p.anyOf||[]).find(x=>x.type!=="null")||{}).type||"string";
  out[name]={type:type==="integer"?"number":type,required:required.includes(name),description:p.description||""};
 }
 return out;
}

// hooks.wrap(name,args,fn) records a trace; hooks.openDashboard(url) shows the UI;
// hooks.waitForApproval(result,client) resolves to the human's decision.
function mcpAgentTools(client,list,hooks={}){
 const tools={};
 for(const t of list){
  const call=async args=>{
   const result=await client.callTool(t.name,args);
   if(result.dashboard_url){
    const url=String(result.dashboard_url);delete result.dashboard_url; // the model never needs the view ticket
    result.opened=false;
    if(hooks.openDashboard&&new URL(url).origin===client.origin){await hooks.openDashboard(url);result.opened=true;}
    result.next_step=result.opened?"The dashboard is now open for the user. Give your final answer.":"The dashboard could not be opened automatically; tell the user to open the owner link from the server console.";
   }
   if(result.status==="approval_required"&&hooks.waitForApproval){
    const status=await hooks.waitForApproval(result,client);
    return {approval_id:result.approval_id,report_id:result.report_id,status,deleted:status==="approved",
     next_step:status==="approved"?"The user approved and the report is deleted. Say so.":status==="denied"?"The user denied the deletion; the report was kept. Say so and do not ask again.":status==="pending"?"Nobody has decided yet; the report still exists. Tell the user to approve or deny on the dashboard.":"The request is "+status+" and the report was NOT deleted. Tell the user; call delete_report again only if they ask."};
   }
   return result;
  };
  tools[t.name]={description:t.description||"",params:mcpParams(t.inputSchema),run:hooks.wrap?args=>hooks.wrap(t.name,args,()=>call(args)):call};
 }
 return tools;
}

// Polls until the owner decides. Returns approved, denied, stale, expired or pending.
async function mcpPollApproval(client,approvalId,{fetchImpl,intervalMs=1500,timeoutMs=600000,stopped=()=>false}={}){
 const f=fetchImpl||((...a)=>fetch(...a)),end=Date.now()+timeoutMs;
 if(!/^apr_[0-9a-f]+$/.test(approvalId))return "pending";
 while(Date.now()<end&&!stopped()){
  try{
   const r=await f(client.origin+"/api/approvals/"+approvalId,{headers:{Authorization:"Bearer "+client.key}});
   if(r.ok){const s=(await r.json()).status;if(s!=="pending")return s;}
  }catch(e){/* server restarting: keep waiting */}
  await new Promise(res=>setTimeout(res,intervalMs));
 }
 return "pending";
}

if(typeof module!=="undefined")module.exports={McpClient,mcpAgentTools,mcpParams,mcpReadBody,mcpCheckUrl,mcpPollApproval};

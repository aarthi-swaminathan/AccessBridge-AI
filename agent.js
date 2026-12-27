// v2.0 Agent tab: connects the agent loop (agentcore.js) to the page, Ollama and the UI.
// Loaded last; shares globals from panel.js ($, tool, inject, readPage, siteInfo, activeBrowserTab, offerSitePermission, status, trace, runId, tabId).
let agentMessages=[],agentTask="",agentModel="",agentRunId="",agentBusy=false,agentPageCache=null,agentUrl="";

function readLinks(){
 const out=[],seen=new Set();
 for(const a of document.querySelectorAll("a[href]")){
  if(out.length>=30)break;
  let u;try{u=new URL(a.href);}catch(e){continue;}
  if(!/^https?:$/.test(u.protocol))continue;
  const clean=u.origin+u.pathname;if(seen.has(clean))continue;seen.add(clean);
  out.push({text:(a.innerText||a.getAttribute("aria-label")||"").trim().slice(0,80),url:clean});
 }
 return out;
}
async function agentPage(){
 if(agentPageCache)return agentPageCache;
 if(tabId==null)throw Error("no web page is open. Next step: for a page address, use audit_webpage instead.");
 const p=await inject(readPage);
 agentPageCache={title:redact(p.title),text:redact(p.text),fields:p.fields.map(f=>({...f,label:redact(f.label).slice(0,100)}))};
 return agentPageCache;
}
const T=(name,fn,summary)=>args=>tool(name,args,()=>fn(args),summary);
const agentTools={
 get_page_text:{description:"Returns the title and visible text of the current webpage (passwords and typed values are never read; emails and long numbers are removed).",params:{max_chars:{type:"number",required:false,description:"How many characters to return, 200-8000, default 3000."}},
  run:T("get_page_text",async a=>{const p=await agentPage();const n=Math.min(8000,Math.max(200,a.max_chars||3000));return {title:p.title,characters_returned:Math.min(n,p.text.length),text:p.text.slice(0,n)};},r=>({characters:r.characters_returned}))},
 get_form_fields:{description:"Lists the labelled form fields on the page with their type and whether they are required.",params:{},
  run:T("get_form_fields",async()=>{const p=await agentPage();return {count:p.fields.length,fields:p.fields,note:p.fields.length?"":"No labelled form fields were found on this page."};},r=>({count:r.count}))},
 list_links:{description:"Lists links on the page (link text and address without query strings).",params:{max:{type:"number",required:false,description:"Maximum links to return, 1-30, default 15."}},
  run:T("list_links",async a=>{const n=Math.min(30,Math.max(1,a.max||15));if(tabId==null)throw Error("no web page is open. Next step: for a page address, use audit_webpage instead.");const l=(await inject(readLinks)).slice(0,n);return {count:l.length,links:l};},r=>({count:r.count}))},
 analyse_url:{description:"Checks a web address for warning signs: missing HTTPS, raw IP, look-alike characters, odd hyphens, risky domain endings, link shorteners. It cannot prove a site is safe.",params:{url:{type:"string",required:true,description:"Full address, e.g. https://example.com/page"}},
  run:T("analyse_url",async a=>analyseUrl(a.url),r=>({host:r.host,flags:r.flags.length}))},
 readability_score:{description:"Calculates how hard the page text is to read (Flesch reading ease and school grade level). English text only. Use this instead of guessing.",params:{},
  run:T("readability_score",async()=>readability((await agentPage()).text),r=>({ease:r.flesch_reading_ease,grade:r.grade_level}))},
 find_dates:{description:"Finds dates written in the page text (such as deadlines) with the words around them.",params:{},
  run:T("find_dates",async()=>{const d=findDates((await agentPage()).text);return {count:d.length,dates:d,note:d.length?"":"No dates found in the visible text."};},r=>({count:r.count}))},
 days_until:{description:"Calculates how many days remain until a date, counted from today. Use this instead of doing date arithmetic yourself.",params:{date:{type:"string",required:true,description:"Date as YYYY-MM-DD, DD/MM/YYYY (day first) or '31 March 2026'."}},
  run:T("days_until",async a=>daysUntil(a.date),r=>({days:r.days_remaining,status:r.status}))}
};

async function agentChat(model,messages){
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),300000);
 try{
  const r=await fetch("http://127.0.0.1:11434/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({model,messages,stream:false,format:"json",think:false,options:{temperature:0.1,num_predict:800,num_ctx:8192}}),signal:controller.signal});
  if(r.status===403)throw Error("Ollama refused this extension (HTTP 403). Next step: quit Ollama, set OLLAMA_ORIGINS to chrome-extension://"+chrome.runtime.id+" and run 'ollama serve' again.");
  if(!r.ok)throw Error("Ollama returned HTTP "+r.status+". Check that the model name is installed ('ollama list') and the server is running.");
  return (await r.json()).message.content;
 }catch(e){
  if(e.name==="AbortError")throw Error("Ollama took longer than 5 minutes. Try a smaller model or a shorter question.");
  if(e instanceof TypeError)throw Error("Could not reach Ollama at 127.0.0.1:11434. Start it with the OLLAMA_ORIGINS command in the README, then try again.");
  throw e;
 }finally{clearTimeout(timer);}
}

/* ---------- Rendering ---------- */
function stepBox(cls,title,body,open){
 const d=document.createElement("details");d.className="step "+cls;if(open)d.open=true;
 const s=document.createElement("summary");s.textContent=title;d.append(s);
 if(body!=null){const p=document.createElement("pre");p.textContent=body;d.append(p);}
 $("agentSteps").append(d);return d;
}
function renderAgentEvent(e){
 if(e.type==="thought")stepBox("thought","Turn "+e.turn+" · Thought",e.thought||"(no thought given)",true);
 else if(e.type==="tool_call")stepBox("call","Turn "+e.turn+" · Tool call: "+e.tool,JSON.stringify(e.args,null,2),true);
 else if(e.type==="tool_result")stepBox("result","Turn "+e.turn+" · Result from "+e.tool,e.result,false);
 else if(e.type==="tool_error")stepBox("error","Turn "+e.turn+" · Tool error: "+e.tool,e.message,true);
 else if(e.type==="format_error")stepBox("error","Turn "+e.turn+" · Reply format error",e.message,true);
 else if(e.type==="final"){const d=document.createElement("div");d.className="finalanswer";const h=document.createElement("strong");h.textContent="Final answer (turn "+e.turn+")";const p=document.createElement("p");p.textContent=e.answer;d.append(h,p);$("agentSteps").append(d);}
}

/* ---------- MCP server ---------- */
const mcpFields=()=>({mcpOn:$("mcpOn").checked,mcpUrl:$("mcpUrl").value.trim(),mcpKey:$("mcpKey").value.trim()});
chrome.storage?.local.get(["mcpOn","mcpUrl","mcpKey"]).then(s=>{if(s.mcpOn!==undefined)$("mcpOn").checked=s.mcpOn;if(s.mcpUrl)$("mcpUrl").value=s.mcpUrl;if(s.mcpKey)$("mcpKey").value=s.mcpKey;});
for(const id of ["mcpOn","mcpUrl","mcpKey"])$(id).addEventListener("change",()=>chrome.storage?.local.set(mcpFields()));

// Must run directly from a click: Chrome only shows the permission prompt then.
async function mcpPermission(){
 // Ask only for the host that is actually configured.
 const origins=["http://"+new URL(mcpCheckUrl($("mcpUrl").value)).hostname+"/*"];
 if(!await chrome.permissions.request({origins}))throw Error("MCP_NOT_ALLOWED: Chrome was not given access to the local server. Next step: click again and choose Allow.");
}
async function mcpConnect(){
 const {mcpUrl,mcpKey}=mcpFields(),client=new McpClient(mcpUrl,mcpKey);
 await client.connect();
 return {client,list:await client.listTools()};
}
$("mcpTest").onclick=async()=>{
 $("mcpState").textContent="Connecting…";
 try{await mcpPermission();const {list}=await mcpConnect();$("mcpOn").checked=true;chrome.storage?.local.set(mcpFields());$("mcpState").textContent="Connected. Tools: "+list.map(t=>t.name).join(", ");}
 catch(e){$("mcpState").textContent=e.message;}
};

let approvalStopped=false;
async function waitForApproval(result,client){
 approvalStopped=false;
 const box=stepBox("error","Your approval is needed to delete "+result.report_id,"Nothing has been deleted. Press Approve or Deny on the dashboard. If it says 'Sign in needed', open the owner link from the server console.",true);
 const open=document.createElement("button"),skip=document.createElement("button");
 open.textContent="Open approval page";open.className="secondary";open.onclick=()=>chrome.tabs.create({url:client.origin+"/dashboard"});
 skip.textContent="Stop waiting";skip.className="secondary";skip.onclick=()=>{approvalStopped=true;};
 box.append(open,skip);await chrome.tabs.create({url:client.origin+"/dashboard"});
 status("Waiting for your approval…");
 const decision=await mcpPollApproval(client,result.approval_id,{stopped:()=>approvalStopped});
 open.remove();skip.remove();box.querySelector("summary").textContent="Approval for "+result.report_id+": "+decision;
 box.querySelector("pre").textContent=decision==="approved"?"You approved it. The report was deleted.":"The report was not deleted.";
 status("Approval: "+decision+". Agent continuing…");
 return decision;
}

/* ---------- Run ---------- */
async function ollamaReady(){
 try{const c=new AbortController(),t=setTimeout(()=>c.abort(),2500);const r=await fetch("http://127.0.0.1:11434/api/tags",{signal:c.signal});clearTimeout(t);return r.ok;}catch(e){return false;}
}
$("agentEngine").addEventListener("change",()=>{$("agentModelBox").hidden=$("agentEngine").value==="builtin";});
$("agentModelBox").hidden=$("agentEngine").value==="builtin";
$("agentRun").onclick=async()=>{
 if(agentBusy||busy)return;
 const task=$("agentTask").value.trim(),model=$("agentModel").value.trim(),engine=$("agentEngine").value;
 if(!task){status("Type a question for the agent first.");return;}
 if(engine==="ollama"&&(!model||/cloud/i.test(model))){status("Enter an installed local Ollama model name (not a cloud model).");return;}
 agentBusy=true;$("agentRun").disabled=true;$("agentSteps").replaceChildren();$("agentLog").disabled=true;agentMessages=[];
 try{
  const useMcp=$("mcpOn").checked;
  if(useMcp)await mcpPermission();
  // Decide the engine. Only an explicit "Ollama" choice shows Chrome's permission prompt.
  let useLLM=false,note="";
  if(engine==="ollama"){
   const granted=await chrome.permissions.request({origins:["http://127.0.0.1/*"]});
   if(!granted){status("Permission to contact the local Ollama server was not granted.");return;}
   useLLM=true;
  }else if(engine==="auto"){
   if(model&&!/cloud/i.test(model)&&await chrome.permissions.contains({origins:["http://127.0.0.1/*"]})&&await ollamaReady())useLLM=true;
   else note="No local AI model is set up, so the built-in planner is used. It needs no install. Choose 'Local AI model (Ollama)' to use a model.";
  }
  const found=siteInfo(await activeBrowserTab());
  if(!found&&!useMcp)throw Error("Open a normal HTTP/HTTPS webpage first.");
  const site=found||{hostname:"the MCP server",url:""};
  tabId=found?found.id:null;agentUrl=site.url;agentPageCache=null;
  if(found){try{await inject(clearPage);}catch(e){
   if(!useMcp){offerSitePermission(site);throw Error("Chrome has not allowed access to "+site.hostname+". Click Allow access, then run the agent again.");}
  }}
  trace=[];runId=crypto.randomUUID();agentRunId=runId;logDisplay();
  let tools=agentTools;
  if(useMcp){
   status("Connecting to the MCP server…");
   try{
    const {client,list}=await mcpConnect();
    tools={...agentTools,...mcpAgentTools(client,list,{wrap:(name,args,fn)=>tool("mcp:"+name,args,fn,r=>({status:r.status||"ok",id:r.report&&r.report.id||r.audit_id||r.approval_id||""})),openDashboard:url=>chrome.tabs.create({url}),waitForApproval})};
   }catch(e){
    // A question that needs the server must stop here; page questions can still be answered.
    if(!found||/audit|report|dashboard|\bR-\d/i.test(task))throw e;
    stepBox("error","MCP server not available",e.message+" Continuing with the page tools only.",true);
   }
  }
  const fullTask="Current page address: "+(site.url.split(/[?#]/)[0]||"(none; audit and report tools do not need one)")+"\nUser question: "+task;
  agentTask=fullTask;
  let out=null,events=0;
  const onEvent=e=>{events++;renderAgentEvent(e);};
  if(useLLM){
   agentModel=model;status("Agent running on "+site.hostname+" with "+model+"…");
   try{
    out=await runAgentLoop({task:fullTask,maxTurns:8,tools,onEvent,
     chat:(messages,turn)=>tool("llm_turn_"+turn,{model,messages_in_context:messages.length},()=>agentChat(model,messages),r=>({reply_characters:r.length}))});
   }catch(e){
    if(engine==="auto"&&events===0){useLLM=false;note="Could not reach the local AI model ("+(e.message||e)+"). Using the built-in planner instead.";}
    else throw e;
   }
  }
  if(!useLLM){
   agentModel="built-in rule-based planner (no language model)";
   if(note)stepBox("thought","Built-in planner",note+" Steps below are chosen by simple rules from keywords in your question; the tools and their results are real.",true);
   status("Built-in planner running on "+site.hostname+"…");
   out=await runScriptedAgent({task:fullTask,tools,onEvent:renderAgentEvent});
  }
  agentMessages=out.messages;$("agentLog").disabled=false;
  status((useLLM?"Agent":"Built-in planner")+" finished in "+out.turns+" step(s). You can download the conversation log.");
 }catch(e){if(e.messages){agentMessages=e.messages;agentRunId=runId;}status("Agent stopped: "+(e.message||e));stepBox("error","Stopped",String(e.message||e),true);if(agentMessages.length)$("agentLog").disabled=false;}
 finally{agentBusy=false;$("agentRun").disabled=false;}
};

function download(name,text,type){const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([text],{type}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);}
$("agentLog").onclick=()=>{if(!agentMessages.length){status("Run the agent first.");return;}download("accessbridge-agent-log-"+agentRunId.slice(0,8)+".md",agentLogMarkdown({task:agentTask,model:agentModel,runId:agentRunId,messages:agentMessages}),"text/markdown");};
$("agentLog").disabled=true;
document.querySelectorAll("[data-example]").forEach(b=>b.onclick=()=>{$("agentTask").value=b.dataset.example;$("agentTask").focus();});

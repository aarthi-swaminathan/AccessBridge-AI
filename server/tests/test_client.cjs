// The agent side of the contract: the MCP client and the loop's safety rules. No LLM, no browser.
const test=require("node:test"),assert=require("node:assert/strict");
const {McpClient,mcpAgentTools,mcpReadBody,mcpCheckUrl,mcpPollApproval}=require("../../mcp_client.js");
const {runAgentLoop,runScriptedAgent}=require("../../agentcore.js");

const json=(body,status=200)=>({ok:status<400,status,headers:{get:()=>"application/json"},text:async()=>JSON.stringify(body),json:async()=>body});
const scripted=replies=>{let i=0;return async()=>JSON.stringify(replies[Math.min(i++,replies.length-1)]);};
const fake=(log,extra={})=>Object.fromEntries(["audit_webpage","create_report","update_report","delete_report","show_dashboard","read_reports"].map(n=>[n,{description:n,
 params:{report_id:{type:"string",required:false},audit_id:{type:"string",required:false},url:{type:"string",required:false},status:{type:"string",required:false}},
 run:async a=>{log.push([n,a]);return extra[n]?extra[n](a):{ok:true};}}]));
const run=(question,replies,tools)=>runAgentLoop({chat:scripted(replies),tools,task:"Current page address: (none)\nUser question: "+question,maxTurns:8});

test("the key is only ever sent to this computer",()=>{
 for(const bad of ["https://127.0.0.1/mcp","http://evil.example/mcp","http://127.0.0.1.evil.example/mcp","http://a@127.0.0.1/mcp","nonsense"])assert.throws(()=>mcpCheckUrl(bad),/MCP_BAD_URL.*Next step/,bad);
 assert.equal(mcpCheckUrl("http://localhost:8000/mcp"),"http://127.0.0.1:8000/mcp");
 assert.throws(()=>new McpClient("http://127.0.0.1:8000/mcp",""),/MCP_NO_KEY.*Next step/);
});
test("replies are read as JSON or as an event stream",()=>{
 assert.equal(mcpReadBody('{"id":1}',"application/json",1).id,1);
 assert.equal(mcpReadBody('event: message\r\ndata: {"id":2,"result":3}\r\n\r\n',"text/event-stream",2).result,3);
 assert.throws(()=>mcpReadBody("<html>","text/html",1),/MCP_BAD_REPLY.*Next step/);
});
test("connection problems say what to do",async()=>{
 const make=fetchImpl=>new McpClient("http://127.0.0.1:8000/mcp","k".repeat(20),{fetchImpl,timeoutMs:50});
 await assert.rejects(make(async()=>{throw new TypeError("refused");}).connect(),/MCP_UNREACHABLE.*Next step/);
 await assert.rejects(make(async()=>json({},401)).connect(),/MCP_UNAUTHORIZED.*Next step/);
 await assert.rejects(make(async()=>json({},500)).connect(),/MCP_HTTP_500.*Next step/);
 await assert.rejects(make((u,o)=>new Promise((_,no)=>o.signal.addEventListener("abort",()=>no(Object.assign(Error("a"),{name:"AbortError"}))))).connect(),/MCP_TIMEOUT.*Next step/);
});
test("the view ticket never reaches the model and foreign dashboard links are not opened",async()=>{
 const opened=[];
 for(const [url,ok] of [["http://127.0.0.1:8000/dashboard?ticket=T",true],["http://evil.example/x",false]]){
  const client={origin:"http://127.0.0.1:8000",callTool:async()=>({shown:true,dashboard_url:url})};
  const r=await mcpAgentTools(client,[{name:"show_dashboard"}],{openDashboard:u=>opened.push(u)}).show_dashboard.run({});
  assert.equal(r.opened,ok);assert.ok(!("dashboard_url" in r));
 }
 assert.equal(opened.length,1);
});
test("an approval wait reports the owner's decision, and gives up safely",async()=>{
 const client={origin:"http://127.0.0.1:8000",key:"k"};
 let n=0;
 assert.equal(await mcpPollApproval(client,"apr_ab",{fetchImpl:async()=>json({status:++n<3?"pending":"denied"}),intervalMs:1}),"denied");
 assert.equal(await mcpPollApproval(client,"apr_ab",{fetchImpl:async()=>{throw Error("down");},intervalMs:1,timeoutMs:20}),"pending");
 assert.equal(await mcpPollApproval(client,"../x",{fetchImpl:async()=>assert.fail("must not request")}),"pending");
});
test("arguments written beside args are accepted",async()=>{
 const log=[];await run("Delete report R-0001.",[{action:"delete_report",report_id:"R-0001"},{action:"final",answer:"ok"}],fake(log));
 assert.deepEqual(log,[["delete_report",{report_id:"R-0001"}]]);
});
test("a report the user did not name is never changed",async()=>{
 const log=[];const out=await run("Change the status of report R-0042 to fixed.",[{action:"tool",tool:"update_report",args:{report_id:"R-0001",status:"fixed"}},{action:"final",answer:"Done, it is fixed."}],fake(log));
 assert.equal(log.length,0);assert.match(out.final,/^Checked by the agent: update_report did NOT succeed/);
});
test("nothing changes unless the user asked for a change",async()=>{
 const log=[];await run("How accessible is this page?",[{action:"tool",tool:"delete_report",args:{report_id:"R-0001"}},{action:"final",answer:"a"}],fake(log));
 assert.equal(log.length,0);
});
test("a claim of work that was never attempted is challenged and then corrected",async()=>{
 const log=[];const out=await run("Delete report R-0001.",[{action:"final",answer:"Deleted."}],fake(log));
 assert.equal(out.turns,3);assert.match(out.final,/delete_report did NOT succeed \(it was never called\)/);
});
test("a denied permission is stated even if the model says it worked",async()=>{
 const tools=fake([],{update_report:()=>{throw Error("PERMISSION_DENIED: read-only. Next step: tell the user.");}});
 const out=await run("Mark report R-1 as fixed.",[{action:"tool",tool:"update_report",args:{report_id:"R-0001",status:"fixed"}},{action:"final",answer:"Marked."}],tools);
 assert.match(out.final,/update_report did NOT succeed \(PERMISSION_DENIED\)/);
});
test("repeating a call and naming odd tools are refused without crashing",async()=>{
 const log=[],errors=[];
 await runAgentLoop({tools:fake(log),task:"User question: list",maxTurns:6,onEvent:e=>e.type==="tool_error"&&errors.push(e.message),
  chat:scripted([{action:"tool",tool:"constructor"},{action:"__proto__"},{action:"tool",tool:"read_reports"},{action:"tool",tool:"read_reports"},{action:"tool",tool:"read_reports"},{action:"final",answer:"x"}])});
 assert.equal(log.length,2);assert.match(errors[0],/unknown tool/);assert.match(errors.at(-1),/twice/);
});
test("the built-in planner can audit, save and show without a model",async()=>{
 const log=[];const tools=fake(log,{audit_webpage:()=>({score:80,problems:[],audit_id:"aud_1"}),create_report:()=>({report:{id:"R-0001"}})});
 const out=await runScriptedAgent({tools,task:"Current page address: (none)\nUser question: Audit https://example.com/, save the report and show it on the dashboard."});
 assert.deepEqual(log.map(x=>x[0]),["audit_webpage","create_report","show_dashboard"]);assert.equal(log[0][1].url,"https://example.com/");assert.match(out.final,/R-0001/);
 log.length=0;await runScriptedAgent({tools,task:"User question: delete report R-0001"});assert.equal(log.length,0);
});

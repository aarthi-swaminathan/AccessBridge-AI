// Runs the Session 3 agent loop (agentcore.js) against the MCP server from a terminal, and saves the LLM log.
// Usage: node server/agent_cli.cjs "your prompt" [--role reader] [--model qwen3:4b] [--log server/logs/name.md]
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");
const {runAgentLoop,agentLogMarkdown,validateArgs}=require("../agentcore.js");
const {McpClient,mcpAgentTools,mcpPollApproval}=require("../mcp_client.js");

const args=process.argv.slice(2),opt=(n,d)=>{const i=args.indexOf("--"+n);if(i<0)return d;const v=args[i+1];args.splice(i,2);return v;};
const role=opt("role","writer"),model=opt("model",process.env.OLLAMA_MODEL||"qwen3:4b"),logFile=opt("log",""),wait=Number(opt("wait","600"));
const server=opt("server","http://127.0.0.1:8000/mcp"),task=args.join(" ");

function envFile(){
 const out={},file=process.env.A11Y_ENV_FILE||path.join(__dirname,".env");
 try{for(const l of fs.readFileSync(file,"utf8").split(/\r?\n/)){const m=l.match(/^\s*(A11Y_\w+)\s*=\s*(\S+)/);if(m)out[m[1]]=m[2];}}
 catch(e){throw Error("No "+file+". Next step: start the server once (python -m a11y_server); it creates the keys.");}
 return out;
}
async function chat(messages){
 const r=await fetch("http://127.0.0.1:11434/api/chat",{method:"POST",body:JSON.stringify({model,messages,stream:false,format:"json",think:false,options:{temperature:0.1,num_predict:800,num_ctx:8192,seed:7}}),signal:AbortSignal.timeout(300000)});
 if(!r.ok)throw Error("Ollama returned HTTP "+r.status+". Check that the model is installed ('ollama list').");
 return (await r.json()).message.content;
}
(async()=>{
 if(!task)throw Error('Give a prompt, e.g. node server/agent_cli.cjs "Audit https://www.cpan.org/ ..."');
 const client=new McpClient(server,envFile()[role==="reader"?"A11Y_READER_TOKEN":"A11Y_WRITER_TOKEN"]);
 await client.connect();
 const list=await client.listTools();
 const tools=mcpAgentTools(client,list,{
  openDashboard:url=>console.log("  [dashboard] "+url),
  waitForApproval:async r=>{console.log("  [APPROVAL NEEDED] delete "+r.report_id+": approve or deny at "+client.origin+"/dashboard");return mcpPollApproval(client,r.approval_id,{timeoutMs:wait*1000});}
 });
 const onEvent=e=>{
  if(e.type==="thought")console.log("\n[turn "+e.turn+"] thought: "+e.thought);
  else if(e.type==="tool_call")console.log("  CALL   "+e.tool+" "+JSON.stringify(e.args));
  else if(e.type==="tool_result")console.log("  RESULT "+e.result.slice(0,400));
  else if(e.type==="final")console.log("\nFINAL: "+e.answer);
  else console.log("  ERROR  "+(e.tool?e.tool+": ":"")+e.message);
 };
 console.log("role="+role+" model="+model+"\nprompt: "+task);
 const full="Current page address: (none; audit and report tools do not need one)\nUser question: "+task,runId=crypto.randomUUID();
 let messages=[];
 try{({messages}=await runAgentLoop({chat,tools,task:full,maxTurns:8,onEvent}));}
 catch(e){messages=e.messages||[];throw e;}
 finally{if(logFile&&messages.length){fs.mkdirSync(path.dirname(logFile),{recursive:true});fs.writeFileSync(logFile,agentLogMarkdown({task:full,model:model+" (Ollama), "+role+" key",runId,messages}));console.log("\nlog: "+logFile);}}
})().catch(e=>{console.error("Stopped: "+e.message);process.exitCode=1;});

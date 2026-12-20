const fs=require("node:fs");
if(!process.argv[2]){console.log("Usage: node inspect-trace.cjs <exported-json>");process.exit(1);}
const x=JSON.parse(fs.readFileSync(process.argv[2],"utf8").replace(/^\uFEFF/,""));
if(!x.run_id||!Array.isArray(x.tools))throw Error("Invalid AccessBridge trace");
console.log("RUN ID:",x.run_id,"| CONVERSATION ID:",x.conversation_id);
console.table(x.tools.map((t,i)=>({step:i+1,tool:t.name,status:t.status,ms:t.duration_ms,run_id_matches:t.run_id===x.run_id})));
if(x.tools.some(t=>t.run_id!==x.run_id)){console.error("Run ID mismatch");process.exitCode=1;}else console.log("Run ID consistent across",x.tools.length,"tool calls");

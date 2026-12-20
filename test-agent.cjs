const assert=require("node:assert/strict");
const {daysUntil,findDates,readability,analyseUrl,validateArgs,extractJson,runAgentLoop}=require("./agentcore.js");
assert.equal(daysUntil("31/03/2026",new Date(2026,2,1)).days_remaining,30);
assert.equal(findDates("Apply by 31 March 2026 or 2026-04-15").length,2);
assert(analyseUrl("http://secure-bank-login-verify.xyz/").flags.length>=2);
assert.throws(()=>analyseUrl("example.com"),/full web address/);
assert.throws(()=>validateArgs("t",{s:{type:"string",required:true,description:"x"}},{}),/missing required argument/);
assert.equal(extractJson('<think>x</think>{"a":1}').a,1);
assert.throws(()=>readability("too short"),/at least 30/);
(async()=>{const r=await runAgentLoop({task:"t",tools:{},chat:async()=>'{"action":"final","answer":"ok"}'});assert.equal(r.final,"ok");console.log("PASS: agent core (dates, URL checks, readability, validation, loop).");})();
(async()=>{
 const {runScriptedAgent}=require("./agentcore.js");
 const ev=[];const tools={
  analyse_url:{description:"x",params:{url:{type:"string",required:true,description:"u"}},run:async a=>({host:"example.org",https:true,flags:[],verdict:"ok"})},
  readability_score:{description:"x",params:{},run:async()=>({label:"easy",flesch_reading_ease:70,grade_level:6})},
  find_dates:{description:"x",params:{},run:async()=>({count:1,dates:[{date_text:"31/12/2030",parsed:true,context:"Apply by 31/12/2030"}]})},
  days_until:{description:"x",params:{date:{type:"string",required:true,description:"d"}},run:async a=>({days_remaining:100,status:"in the future"})}};
 const r=await runScriptedAgent({task:"Current page address: https://example.org/\nUser question: Is it safe, is it hard to read, any deadline?",tools,onEvent:e=>ev.push(e.type)});
 assert(r.final.includes("no obvious warning signs")&&r.final.includes("100 days left")&&r.final.includes("easy"));
 assert(ev.includes("tool_call")&&ev[ev.length-1]==="final");
 console.log("PASS: built-in planner.");
})();

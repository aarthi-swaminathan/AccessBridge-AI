const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
function node(){return {hidden:false,disabled:false,value:"",textContent:"",dataset:{},classList:{toggle(){}},addEventListener(){},replaceChildren(){},append(){},prepend(){},remove(){},querySelector(){return node()},closest(){return null},setAttribute(){},scrollIntoView(){}}}
const els={};const document={getElementById:id=>els[id]??=(node()),querySelectorAll:()=>[],createElement:node};
document.getElementById("language").value="en";document.getElementById("mode").value="local";document.getElementById("model").value="qwen3:4b";
let granted=false,requested=null;
const tab={id:123,url:"https://www.swayam.gov.in/faq",active:true};
const chrome={tabs:{query:async()=>[tab],get:async()=>tab,onActivated:{addListener(){}},onUpdated:{addListener(){}}},runtime:{onMessage:{addListener(){}}},permissions:{request:async input=>{requested=input;granted=true;return true;}},scripting:{executeScript:async({func})=>{
 if(!granted)throw Error("Cannot access contents of url");
 if(func.name==="clearPage")return [{result:true}];
 if(func.name==="readPage")return [{result:{title:"SWAYAM",text:"Eligibility and registration. Cookies.",fields:[]}}];
 if(func.name==="highlightPage")return [{result:3}];
}}};
const ctx=vm.createContext({window:{addEventListener(){}},console,document,chrome,URL,performance,crypto,Blob,setTimeout,clearTimeout});
vm.runInContext(fs.readFileSync(__dirname+"/engine.js","utf8"),ctx);
vm.runInContext(fs.readFileSync(__dirname+"/panel.js","utf8"),ctx);
vm.runInContext(fs.readFileSync(__dirname+"/features.js","utf8"),ctx);
(async()=>{await els.run.onclick();assert.equal(els.permit.hidden,false);assert.match(els.status.textContent,/Chrome has not allowed/);await els.permit.onclick();assert.deepEqual(JSON.stringify(requested),JSON.stringify({origins:["https://www.swayam.gov.in/*"]}));assert.match(els.status.textContent,/Website access granted/);await els.run.onclick();assert.match(els.status.textContent,/3 highlights placed/);assert.equal(els.count.textContent,3);console.log("PASS: simulated active-tab discovery, permission denial, exact-origin request, granted access, analysis and highlights.");})().catch(e=>{console.error(e);process.exitCode=1});

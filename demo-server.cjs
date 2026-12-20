const http=require("node:http"),fs=require("node:fs"),path=require("node:path");
const content=fs.readFileSync(path.join(__dirname,"demo.html"));
http.createServer((req,res)=>{res.writeHead(200,{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store"});res.end(content);}).listen(8765,"127.0.0.1",()=>console.log("Demo: http://127.0.0.1:8765/"));

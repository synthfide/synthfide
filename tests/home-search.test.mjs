// Exercise the generated scripts with a small DOM and controlled response order.
import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {execFileSync} from "node:child_process";
import {parseTarget} from "../mcp-server/src/lookup.ts";
import {sensitive} from "../mcp-server/src/credentials.js";

const bundle=execFileSync(process.env.PYTHON||(process.platform==="win32"?"python":"python3"),
  ["-X","utf8","-c","import build,sys;sys.stdout.buffer.write(build.mcp_js().encode())"],
  {cwd:new URL("../mcp-score/",import.meta.url),encoding:"utf8"});

const tick=()=>new Promise(resolve=>setImmediate(resolve));
function home(data={},lang="en",search=""){
  const html=readFileSync(new URL(lang==="en"?"../index.html":"../zh/index.html",import.meta.url),"utf8");
  const inline=html.match(/<script data-part="search">([\s\S]*?)<\/script>/)[1];
  function element(tag){
    return {tag,children:[],listeners:{},value:"",hidden:true,
      setAttribute(k,v){this[k]=v},
      addEventListener(k,fn){this.listeners[k]=fn},
      emit(k,props={}){this.listeners[k]({preventDefault(){},...props})},
      set textContent(s){this.text=s;this.children=[]},
      get textContent(){return (this.text||"")+this.children.map(c=>c.textContent).join("")},
      get firstChild(){return this.children[0]},
      appendChild(c){this.children.push(c);return c},
      querySelectorAll(){return []},focus(){}};
  }
  const form=element("form"), ids={hq:element("input"),hsug:element("ul"),hv:element("div"),examples:element("div")};
  form.dataset={root:html.match(/data-root="([^"]+)"/)[1]};
  ids.hq.dataset={en:html.match(/data-en="([^"]+)"/)[1],zh:html.match(/data-zh="([^"]+)"/)[1]};
  const toggle=element("button"),link=element("a"),saved=[];
  const doc={...element("document"),documentElement:{lang:lang==="zh"?"zh-CN":"en"},
    querySelectorAll:s=>s==="[data-set-lang]"?[toggle]:s===".lang a[hreflang]"?[link]:[],querySelector:s=>s===".hsearch"?form:null,getElementById:id=>ids[id],createElement:element};
  const calls=[],jumps=[],copied=[],writes=[],history=[],feedback=[];
  function storage(area){
    const record=(k,v)=>{
      writes.push([area,k,v]);
      if(area==="session")saved.push(v);
    };
    return new Proxy({setItem:record,getItem:k=>area==="session"&&k==="sf-home-query"?data.state:null,removeItem(){}},
      {set(obj,k,v){record(k,v);return true}});
  }
  const session=storage("session"),local=storage("local");
  const location={search,pathname:"/",hash:"",assign:path=>jumps.push(path)};
  const navigation={replaceState:(_,title,path)=>history.push(path),pushState:(_,title,path)=>history.push(path)};
  const fetch=async(url,init)=>{
    calls.push([url,init]);
    const key=url.includes("suggest.json")?"agents":url.includes("index.json")?"servers":url.includes("/agent?")?"agent":"check";
    const value=await data[key];
    if(value instanceof Error)throw value;
    if(value===404)return {ok:false,status:404};
    return {ok:true,json:async()=>["agents","servers"].includes(key)?{[key]:value||[]}:value};
  };
  let timer;
  if(data.legacy){
    Object.assign(ids,{q:ids.hq,results:ids.hsug,qs:ids.hv});
    delete ids.hq;delete ids.hsug;delete ids.hv;
    form.classList=ids.results.classList={add(){}};
    ids.q.form=form;
    doc.documentElement.getAttribute=()=>doc.documentElement.lang;
    doc.querySelector=s=>s===".qtry"?ids.examples:null;
  }
  new Function("document","window","fetch","location","setTimeout","clearTimeout","navigator","sessionStorage","localStorage","history",data.legacy?bundle:inline)(
    doc,{fetch,location,history:navigation,sessionStorage:session,localStorage:local,SF_fbNoMatch:value=>feedback.push(value)},
    fetch,location,fn=>timer=fn,()=>timer=null,
    {clipboard:{writeText:async text=>copied.push(text)}},session,local,navigation);
  function type(v,submit=false){
    const input=ids.hq||ids.q;
    input.value=v;
    input.emit("input");
    if(submit)form.emit("submit");
    else if(timer)timer();
    return tick()
  }
  return {...ids,calls,jumps,type,copied,link,saved,writes,history,feedback,location,switchLang(l){
    doc.documentElement.lang=l;
    doc.emit("click",{target:{closest:s=>s.includes("[data-set-lang]")?toggle:null}});
  }};
}

test("only the second meaningful character starts both downloads, once per page, outside IME composition",async()=>{
  const h=home();
  assert.equal(h.calls.length,0);
  await h.type(" - a. ");
  h.hq.emit("compositionstart");
  await h.type("zhong");
  await h.type("中文",true);
  assert.equal(h.calls.length,0);
  h.hq.emit("compositionend");
  await h.type("中文");await h.type("Another name");await h.type("");
  assert.deepEqual(h.calls.map(([u])=>u),["./mcp/api/index.json","./agents/api/suggest.json"]);
  assert.equal(h.examples.hidden,false);
  assert.equal(h.hsug.hidden,true);
});

test("mixed names, domains and brands stay grouped with three choices per side",async()=>{
  const h=home({servers:[0,1,2,3].map(i=>["com.acme/tool"+i,i?"Acme "+i:"Acme",94]),
                agents:[0,1,2,3].map(i=>["acme.com/team/"+i,"Acme "+i])});
  for(const v of ["Acme","acme.com","https://acme.com/"]){
    await h.type(v,true);
    assert.deepEqual(h.jumps,[]);
    assert.deepEqual(h.hsug.children.filter(x=>x.className==="group").map(x=>x.textContent),["Tools","AI agents"]);
    const links=h.hsug.children.flatMap(x=>x.children.filter(a=>a.tag==="a"));
    assert.equal(links.length,6);
    assert.match(links[0].href,/mcp\/s\/com.acme/);
    assert.equal(links[3].href,"./agents/a/acme.com/team/0/");
  }
});

test("only a unique exact result opens, never a fuzzy name, a shared host or a failed list",async()=>{
  const agents=[["one.example/Mixed","Only One"],["one.example/Two","Two"]];
  const h=home({agents,servers:[["com.stripe/mcp","Stripe",94]]},"zh");
  await h.type("Only",true);await h.type("one.example",true);
  assert.deepEqual(h.jumps,[]);
  await h.type("Only One",true);
  assert.deepEqual(h.jumps,[]);
  assert.equal(h.hsug.children[1].firstChild.href,"../agents/a/one.example/Mixed/");
  await h.type("Stripe",true);
  assert.deepEqual(h.jumps,["../mcp/s/com.stripe/mcp/"]);
  const malformed=home({agents,servers:[null]});
  await malformed.type("Only One",true);
  assert.deepEqual(malformed.jumps,[]);
  const bad=home({agents,servers:new Error("offline")});
  await bad.type("Only One",true);
  assert.deepEqual(bad.jumps,[]);
  assert.match(bad.hsug.textContent,/could not load/);
});

test("late indexes cannot redirect, replace newer matches or reopen a closed list",async()=>{
  for(const action of ["escape","changed","mixed"]){
    let respond;
    const h=home({servers:[["com.acme/mcp","Acme"]],agents:new Promise(r=>respond=r)});
    await h.type("Acme",true);
    assert.deepEqual(h.jumps,[]);
    assert.match(h.hsug.textContent,/Acme/);
    if(action==="escape")h.hq.emit("keydown",{key:"Escape"});
    if(action==="changed")await h.type("unrelated");
    respond([["acme.com","Acme AI"]]);await tick();
    assert.deepEqual(h.jumps,[]);
    if(action==="escape")assert.equal(h.hsug.hidden,true);
    if(action==="changed"){
      assert.doesNotMatch(h.hsug.textContent,/Acme/);
      assert.match(h.hsug.textContent,/card address/);
      assert.equal(h.examples.hidden,false);
    }
  }
});

test("commands and packages only send the public target, retaining verdict, evidence and copy",async()=>{
  for(const [v,target] of [
    ["npx -y @playwright/mcp --browser chromium","npx @playwright/mcp"],
    ["uvx mcp-server-git","uvx mcp-server-git"],["uv tool run demo","uvx demo"],
    ["docker container run -i --rm x/y","docker run x/y"],["npm exec foo","npx foo"],
    ["pnpm dlx foo","npx foo"],["pipx run foo","uvx foo"],
    ["@scope/pkg","@scope/pkg"],["mcp-server-git","mcp-server-git"],["pkg==1.0","uvx pkg"],
    ["github.com/github/github-mcp-server","https://github.com/github/github-mcp-server"],
    ["https://www.github.com/a/b.git/tree/main","https://github.com/a/b"],
    ["https://example.com/mcp?utm=x","https://example.com/mcp"]]){
    const page="https://synthfide.com/mcp/s/com.example/demo/";
    const h=home({check:{verdict_level:"go",verdict:"Complete.",page}});
    await h.type(v,true);
    assert.equal(h.calls.length,1,v);
    assert.equal(h.calls[0][0],"https://mcp.synthfide.com/check",v);
    assert.equal(JSON.parse(h.calls[0][1].body).target,target);
    const row=h.hv.children.at(-1);
    assert.equal(row.firstChild.href,page);
    row.children[1].emit("click");
    assert.match(h.copied[0],/Complete.*synthfide.com/);
  }
});

test("sensitive input never leaves the browser",async()=>{
  for(const s of ["KEY=x","TOKEN=x","MY_API_KEY=x","password=aaa","--api-key x","--password=x","Bearer x","sk-abc","ghp_abc","--api_token x","https://u:p@example.com","https://foo.com?%74oken=x"]){
    const h=home();
    await h.type("npx -y @scope/pkg "+s);
    await h.type("npx -y @scope/pkg "+s,true);
    assert.deepEqual(h.calls,[],s);
    assert.match(h.hsug.textContent,/Remove/,s);
  }
});

test("lookup codes and full card URLs use the exact endpoint, including case-sensitive paths",async()=>{
  const card="https://a.example/Team/Agent.json";
  for(const v of [card,"synthfide:0123456789abcdef"]){
    const h=home({agent:{agent:{id:"a.example/Team/Agent"}}});
    await h.type(v,true);
    assert.deepEqual(h.calls.map(([u])=>u),["https://mcp.synthfide.com/agent?agent="+encodeURIComponent(v)+"&lang=en"]);
    assert.deepEqual(h.jumps,["./agents/a/a.example/Team/Agent/"]);
  }
  const h=home({agent:{agent:null}});
  await h.type("synthfide:123",true);await h.type(card+"?bad=1",true);
  assert.equal(h.calls.length,0);
  await h.type(card,true);
  assert.equal(h.hv.children.at(-1).href,"./agents/?card="+encodeURIComponent(card)+"#who");
  assert.deepEqual(h.jumps,[]);
});

test("a declared host can differ from the tool name and a bare package matches an alias",async()=>{
  const h=home({servers:[["org.example/remote","Search",95,10,12,true,["shared.test","search-cli"]]],
                agents:[["shared.test/path","Assistant"]]});
  await h.type("shared.test",true);
  assert.deepEqual(h.jumps,[]);
  assert.equal(h.hsug.children.filter(x=>x.className==="group").length,2);
  await h.type("search-cli",true);
  assert.deepEqual(h.jumps,[]);
  assert.equal(h.hsug.children[1].firstChild.href,"./mcp/s/org.example/remote/");
});

test("late answers for a replaced card or tool never render or redirect",async()=>{
  for(const query of ["npx example","synthfide:0123456789abcdef"]){
    let respond;
    const pending=new Promise(r=>respond=r);
    const h=home({agent:pending,check:pending});
    await h.type(query,true);
    await h.type("New query");
    respond({agent:{id:"old.example"},verdict:"Old answer",verdict_level:"ok"});
    await tick();
    assert.deepEqual(h.jumps,[]);
    assert.equal(h.hv.hidden,true);
    assert.equal(h.hv.textContent,"");
  }
});

test("opening an old query link or switching language never starts a list download",async()=>{
  const h=home({},"en","?q=Acme");
  assert.equal(h.hq.value,"Acme");
  assert.deepEqual(h.calls,[]);
  assert.match(h.hq.placeholder,/lookup code/);
  h.switchLang("zh-CN");
  assert.deepEqual(h.calls,[]);
  const other=home();
  other.switchLang("zh-CN");
  assert.equal(other.hq.placeholder,"输入名称、网址、安装命令或查询码");
  assert.deepEqual(other.calls,[]);
  await other.type("npx demo",true);
  assert.equal(JSON.parse(other.calls[0][1].body).lang,"zh");
});

test("incomplete GitHub addresses request the project link locally",async()=>{
  for(const v of ["github.com","https://github.com/","https://github.com/stripe"]){
    const h=home();
    await h.type(v,true);
    assert.match(h.hsug.textContent,/full GitHub/);
    assert.deepEqual(h.calls,[]);
  }
});

test("GitHub URLs forward only the project, with no credentials, options or fragments",async()=>{
  for(const v of ["https://github.com:443/acme/tool","github.com/acme/tool.git","https://github%2Ecom/acme/tool/tree/main?ref=abc#f"]){
    const h=home({check:{matched_by:"GitHub repository",verdict_level:"ok",verdict:"Matched"}});
    await h.type(v,true);
    assert.equal(h.calls.length,1);
    assert.equal(JSON.parse(h.calls[0][1].body).target,"https://github.com/acme/tool");
    assert.match(h.hv.textContent,/Matched/);
  }
  for(const host of ["github.com","github%2Ecom"]){
    const h=home();
    await h.type("https://user:secret@"+host+"/acme/tool?token=x#f",true);
    assert.deepEqual(h.calls,[]);
  }
});

test("a project link never shows a name match, and failures stay distinct from no match",async()=>{
  for(const check of [{matched_by:"search",verdict:"Wrong project",verdict_level:"ok"},new Error("offline")]){
    const h=home({check});
    await h.type("github.com/acme/tool",true);
    assert.doesNotMatch(h.hv.textContent,/Wrong project/);
    assert.match(h.hv.textContent,check instanceof Error?/Could not check/:/No match/);
    assert.deepEqual(h.jumps,[]);
  }
});

test("switching language with a mixed list open preserves choices and reuses both indexes",async()=>{
  const h=home({servers:[["com.acme/tool","Acme"]],agents:[["acme.com","Acme AI"]]});
  await h.type("Acme");
  h.switchLang("zh-CN");
  await tick();
  assert.equal(h.hsug.hidden,false);
  assert.deepEqual(h.hsug.children.filter(x=>x.className==="group").map(x=>x.textContent),["工具","智能体"]);
  assert.equal(h.calls.length,2);
  assert.deepEqual(h.jumps,[]);
});

test("private addresses never reach requests, language transfer or fallback links",async()=>{
  const vectors=JSON.parse(readFileSync(new URL("../agents/tests/reach_vectors.json",import.meta.url)));
  const urls=vectors.filter(([url,why])=>why==="unsafe"&&/^https:\/\/[a-z0-9.-]+\//i.test(url)&&!/\s/.test(url)).map(([url])=>url);
  for(const v of new Set([...urls,"https://example.org/apikey/DEMO/card.json","hooks.slack.com/services/T0/B0/x",
      "https://discord.com/api/webhooks/1/x","https://x.com:443/jwt/abc/card.json"])){
    const h=home({agent:{agent:null}});
    await h.type(v,true);h.link.emit("click");
    assert.deepEqual(h.calls,[],v);assert.deepEqual(h.saved,[],v);
    assert.deepEqual(h.jumps,[],v);assert.equal(h.hv.children.length,0,v);
    if(v.includes("\\")&&!sensitive(v))assert.equal(h.hsug.textContent,packageHint[0],v);
    else assert.match(h.hsug.textContent,/Remove|Check the code/,v);
  }
  const h=home();await h.type("https://x.com/agent-card");h.link.emit("click");
  assert.equal(h.saved.length,1);
});

test("alternate sources, unknown flags and multiple targets cannot turn into exact commands",async()=>{
  for(const v of ["npm exec fetch --registry=https://alt.test","uvx fetch --index-url https://alt.test",
    "uvx -i other real-package","pip install --extra-index-url other pkg","npm install a b",
    "pip install a b","npm exec foo --package=bar","npx --reg other foo","uvx --other foo",
    "npx -i other real-package","npm exec foo -- --registry=other","uvx foo; echo bar"]){
    const h=home();await h.type(v,true);h.link.emit("click");
    assert.deepEqual(h.calls,[],v);assert.deepEqual(h.saved,[],v);
    assert.match(h.hsug.textContent,/package name/,v);
  }
});

test("brand conflicts and self-declared titles, hosts and card names only suggest choices",async()=>{
  const own=["com.acme/payments","Acme Payments",94,10,12,true,[]];
  const other=["io.github.other/tool","Acme",30,1,12,true,["acme.com"]];
  for(const servers of [[other],[other,own]]){
    const h=home({servers});
    for(const v of ["Acme","acme.com"]){
      await h.type(v,true);
      assert.deepEqual(h.jumps,[],v);
      assert.match(h.hsug.textContent,/io.github.other\/tool/);
      if(servers.length===2)assert.match(h.hsug.children[1].firstChild.href,/com.acme\/payments/);
    }
  }
  const h=home({agents:[["other.example","Acme"]]});await h.type("Acme",true);
  assert.deepEqual(h.jumps,[]);
});

test("www and bare agent hosts each open only their own exact profile",async()=>{
  const agents=[["demo.test","One"],["www.demo.test","Two"]];
  const h=home({agents});
  await h.type("https://www.demo.test/",true);await h.type("demo.test",true);
  assert.deepEqual(h.jumps,["./agents/a/www.demo.test/","./agents/a/demo.test/"]);
  const bare=home({agents:agents.slice(0,1)});await bare.type("www.demo.test",true);
  assert.deepEqual(bare.jumps,[]);assert.match(bare.hsug.textContent,/demo.test/);
});

const publicQueries=[
  ["npx -y @modelcontextprotocol/server-filesystem /tmp","npx @modelcontextprotocol/server-filesystem"],
  ["npx @playwright/mcp","npx @playwright/mcp"],
  ["npx --package=@modelcontextprotocol/server-brave-search -- mcp-server-brave-search","npx --package=@modelcontextprotocol/server-brave-search"],
  ["npx @modelcontextprotocol/_server-brave-search","npx @modelcontextprotocol/_server-brave-search"],
  ["npx --package=@modelcontextprotocol/_server-brave-search@latest -- app","npx --package=@modelcontextprotocol/_server-brave-search"],
  ["npx --package=@modelcontextprotocol/server-brave-search -- app","npx --package=@modelcontextprotocol/server-brave-search"],
  ["npx -p @modelcontextprotocol/_server-brave-search -- app","npx --package=@modelcontextprotocol/_server-brave-search"],
  ["npx public-server-with-a-long-descriptive-package-name","npx public-server-with-a-long-descriptive-package-name"],
  ["npx @org/"+"x".repeat(50),"npx @org/"+"x".repeat(50)],
  ["npx @s/"+"a".repeat(211)+"@latest","npx @s/"+"a".repeat(211)],
  ["npx @org/_server-"+"a1".repeat(22),"npx @org/_server-"+"a1".repeat(22)],
  ["uvx mcp-server-git","uvx mcp-server-git"],
  ["pip install -U mcp-server-git","uvx mcp-server-git"],
  ["pip install --user mcp-server-git","uvx mcp-server-git"],
  ["pip3 install --user mcp-server-git","uvx mcp-server-git"],
  ["npm install -g synthfide-mcp","npx synthfide-mcp"],
  ["docker run --user 1000:1000 org/img","docker run org/img"],
  ["docker run --rm --user 1000:1000 org/img","docker run org/img"],
  ["podman run --rm -u name:group org/img","docker run org/img"],
  ["docker run --rm --user=1000:1000 org/img","docker run org/img"],
  ["podman run -e LANG --rm --user=name:group org/img","docker run org/img"],
  ["docker container run -e LANG --user=1000:1000 org/img","docker run org/img"],
  ["podman run --name my-container -u name:group org/img","docker run org/img"],
  ["docker run -u "+"u".repeat(45)+":staff org/container-with-a-long-descriptive-image-name","docker run org/container-with-a-long-descriptive-image-name"],
  ["docker run -i --rm ghcr.io/github/github-mcp-server","docker run ghcr.io/github/github-mcp-server"],
  ["https://github.com/modelcontextprotocol/servers","https://github.com/modelcontextprotocol/servers"],
  ["ssh://git@github.com/modelcontextprotocol/servers.git","https://github.com/modelcontextprotocol/servers"],
  ["Stripe",null],["Notion",null],
  ...["server-sequential-thinking","server-brave-search"].flatMap(name=>{
    const pkg="@modelcontextprotocol/"+name;
    return [[pkg,pkg],["npx "+pkg,"npx "+pkg]];
  }),
  ["docker run -u 1000:1000 org/img","docker run org/img"],
  ["docker run --user=name:group org/img","docker run org/img"],
  ["docker run -p 80:80 --user name:group org/img","docker run org/img"],
  ["podman run --user name:group org/img","docker run org/img"],
  ["podman run -u name:group org/img","docker run org/img"],
  ["podman container run --rm --user 1000:1000 org/img","docker run org/img"],
];
for(const [value,target] of publicQueries)test("public query: "+value,async()=>{
  assert.equal(sensitive(value),false,value);
  for(const lang of ["en","zh"]){
    const h=home({},lang);
    await h.type(value,true);
    if(target===null){
      const root=lang==="en"?"./":"../";
      assert.deepEqual(h.calls.map(([url])=>url),[root+"mcp/api/index.json",root+"agents/api/suggest.json"],lang);
    }else{
      assert.deepEqual(h.calls.map(([url])=>url),["https://mcp.synthfide.com/check"],lang);
      assert.deepEqual(JSON.parse(h.calls[0][1].body),{target,lang,intent:"verify"});
      h.link.emit("click");
      assert.equal(JSON.parse(h.saved[0]).value,target);
    }
  }
});

test("installer flags consume the right values and SSH only sends the public GitHub project",async()=>{
  for(const [v,target] of [["npm install -g synthfide-mcp","npx synthfide-mcp"],
    ["pip install -U mcp-server-git","uvx mcp-server-git"],["docker run --env-file .env org/app","docker run org/app"],
    ["docker run --env-file=.env -p 80:80 org/app","docker run org/app"],["uvx -p 3.12 fetch","uvx fetch"],
    ["npx -p example -- app","npx --package=example"],["uvx --from example app","uvx --from=example"],
    ["ssh://git@github.com/owner/repo.git","https://github.com/owner/repo"]]){
    const h=home();await h.type(v,true);
    assert.deepEqual(h.calls.map(([,init])=>JSON.parse(init.body).target),[target],v);
  }
});

test("card paths preserve trailing slash and case, other HTTPS paths offer a choice first",async()=>{
  for(const url of ["https://x.com/a.json/","https://example.com/agent-card","https://example.com/Team/Card.JSON/"]){
    const h=home({agent:{agent:null}});await h.type(url,true);
    assert.deepEqual(h.calls.map(([u])=>u),["https://mcp.synthfide.com/agent?agent="+encodeURIComponent(url)+"&lang=en"]);
  }
  for(const path of ["/custom/path","/mcp"])for(const kind of [0,1]){
    const h=home({agent:{agent:null}});
    await h.type("https://example.com"+path,true);
    assert.deepEqual(h.calls,[]);
    const buttons=h.hsug.firstChild.children;
    assert.deepEqual(buttons.map(b=>b.textContent),["Tool","AI agent card"]);
    buttons[kind].emit("click");await tick();
    assert.match(h.calls[0][0],kind?/\/agent\?/:/\/check$/);
  }
});

test("missing agent suggestions leave only tool candidates, with no error, wait or redirect",async()=>{
  const h=home({agents:404,servers:[["com.acme/mcp","Acme",98,11,12,true]]});
  for(const query of ["Acme","absent","Acme"]){
    await h.type(query,true);
    assert.deepEqual(h.jumps,[]);
    assert.doesNotMatch(h.hsug.textContent,/Checking|could not load|AI agents/i);
    if(query==="Acme")assert.match(h.hsug.textContent,/Tools.*Acme/);
  }
  assert.equal(h.calls.length,2);
});

test("legacy #q with the new directory script still searches a six-column index",async()=>{
  const h=home({legacy:true,agents:404,servers:[["com.acme/mcp","Acme",98,11,12,true]]});
  await h.type("Acme");
  assert.equal(h.results.children[1].firstChild.href,"../mcp/s/com.acme/mcp/");
  await h.type("npx demo",true);
  assert.equal(JSON.parse(h.calls.at(-1)[1].body).target,"npx demo");
});

test("invalid aliases release the loading state and a new input retries the broken index",async()=>{
  const data={servers:[["com.acme/tool","Test",87,8,10,true,[null]]]};
  const h=home(data);await h.type("acme.com",true);
  assert.match(h.hsug.textContent,/could not load/);
  assert.doesNotMatch(h.hsug.textContent,/Checking/);
  data.servers=[["com.acme/tool","Test",87,8,10,true,["acme.com"]]];
  await h.type("acme.com");
  assert.equal(h.calls.filter(([url])=>url.includes("index.json")).length,2);
  assert.match(h.hsug.textContent,/Tools.*Test/);
});

test("local npm archives never become public lookups or language transfers",async()=>{
  for(const v of ["npm install -g fetch.tgz","npm install fetch-1.0.0.tar.gz","npm i 'fetch.TAR'",
    "npx -y demo.TGZ","npx -p demo.tar.gz -- run","npm exec demo@local.tgz"]){
    const h=home();await h.type(v,true);h.link.emit("click");
    assert.deepEqual(h.calls,[],v);assert.deepEqual(h.saved,[],v);
    assert.match(h.hsug.textContent,/public.*link|package name/i);
  }
});

test("long public GitHub names work in HTTPS and SSH without relaxing private paths",async()=>{
  for(const project of ["modelcontextprotocol/servers","org/modelcontextprotocol","org/long-public-modelcontextprotocol-server"]){
    for(const url of ["https://github.com/"+project,"ssh://git@github.com/"+project+".git"]){
      const h=home();await h.type(url,true);
      assert.deepEqual(h.calls.map(([,init])=>JSON.parse(init.body).target),["https://github.com/"+project],url);
    }
  }
  for(const url of ["https://github.com/ghp_abc/servers","https://github.com/owner/github_pat_demo",
    "https://github.com/modelcontextprotocol/servers?token=abc","https://a:b@github.com/modelcontextprotocol/servers",
    "https://other.example/modelcontextprotocol/servers","https://github.com/owner/secret"]){
    const h=home();await h.type(url,true);h.link.emit("click");
    assert.deepEqual(h.calls,[],url);assert.deepEqual(h.saved,[],url);
  }
});

test("uncertain GitHub names need confirmation and only the project is sent",async()=>{
  const project="org/abc123456789def",h=home();
  await h.type("https://github.com/"+project+"/tree/main?ref=docs",true);
  h.link.emit("click");assert.deepEqual(h.calls,[]);assert.deepEqual(h.saved,[]);
  h.switchLang("zh-CN");
  const confirm=h.hsug.firstChild.firstChild;
  assert.match(h.hsug.textContent,/公开项目/);assert.equal(confirm.textContent,project);
  confirm.emit("click");await tick();
  assert.deepEqual(h.calls.map(([,init])=>JSON.parse(init.body).target),["https://github.com/"+project]);
});

test("public card paths keep their original spelling with canonical HTTPS hosts",async()=>{
  const {unsafeReason}=await import("../mcp-server/src/reach.ts");
  const vectors=JSON.parse(readFileSync(new URL("../agents/tests/id_vectors.json",import.meta.url)));
  const cards=vectors.filter(([url,id])=>id&&!unsafeReason(url));
  assert.ok(cards.some(([url])=>url==="https://x.com:/a.json"));
  for(const [url] of cards){
    const h=home({agent:{agent:null}});await h.type(url,true);
    if(new URL(url).pathname==="/"){
      assert.deepEqual(h.calls.map(([u])=>u),["./mcp/api/index.json","./agents/api/suggest.json"],url);
      continue
    }
    if(!/\.json\/*$/i.test(url))h.hsug.firstChild.children[1].emit("click");
    assert.deepEqual(h.calls.map(([u])=>u),["https://mcp.synthfide.com/agent?agent="+encodeURIComponent("https://"+new URL(url).hostname.replace(/\.$/,"")+url.slice(url.indexOf("/",8)))+"&lang=en"],url);
  }
  for(const url of ["https://x.com:444/a.json","https://x.com:0/a.json","https://x.com:x/a.json","https://x.com:/token/a.json"]){
    const h=home();await h.type(url,true);assert.deepEqual(h.calls,[],url);
  }
});

test("npx discards runtime paths but keeps installer source and package checks",async()=>{
  const pkg="@modelcontextprotocol/server-filesystem";
  for(const args of ["/tmp","-- /private","-- --folder /tmp"]){
    const h=home();await h.type("npx -y "+pkg+" "+args,true);h.link.emit("click");
    assert.deepEqual(h.calls.map(([,init])=>JSON.parse(init.body).target),["npx "+pkg],args);
    assert.equal(JSON.parse(h.saved[0]).value,"npx "+pkg);
  }
  for(const v of ["npx --registry=other foo /tmp","npx foo /tmp --registry=other",
    "npx foo --package=other","npx --package=a --package=b app","npm install foo /tmp"]){
    const h=home();await h.type(v,true);assert.deepEqual(h.calls,[],v);
  }
});

for(const kind of ["tool","agent"])test("language switch keeps the chosen "+kind+" and ignores late answers",async()=>{
  const url="https://example.com/mcp", tool=kind==="tool";
  for(const late of [false,true]){
    let release;
    const en={agent:null,verdict_level:"ok",verdict:"Complete."};
    const data={check:en,agent:en};
    if(late)data[tool?"check":"agent"]=new Promise(r=>release=r);
    const h=home(data);await h.type(url,true);
    h.hsug.firstChild.children[tool?0:1].emit("click");await tick();
    if(!late)assert.match(h.hv.textContent,tool?/Complete.*Copy/:/No public profile/);
    data.check={verdict_level:"ok",verdict:"已完成。"};data.agent={agent:null};
    h.switchLang("zh-CN");
    assert.equal(h.hsug.hidden,true);
    assert.doesNotMatch(h.hv.textContent,/Complete|Copy|No public/);
    await tick();
    assert.equal(h.calls.length,2);
    if(tool)assert.deepEqual(JSON.parse(h.calls[1][1].body),{target:url,lang:"zh",intent:"verify"});
    else assert.equal(h.calls[1][0],"https://mcp.synthfide.com/agent?agent="+encodeURIComponent(url)+"&lang=zh");
    if(late){release({...en,agent:{id:"old.example"}});await tick()}
    assert.deepEqual(h.jumps,[]);
    assert.match(h.hv.textContent,tool?/已完成.*复制/:/暂时没找到.*名片地址/);
    h.link.emit("click");
    const next=home({state:h.saved[0],agent:en,check:en});
    await tick();assert.deepEqual(next.calls,[h.calls[0]]);
    await h.type(url+"/other",true);assert.match(h.hsug.textContent,/你想查什么/);
  }
});

test("legacy keyboard hint only offers Enter in either language",async()=>{
  for(const lang of ["en","zh"]){
    const h=home({legacy:true},lang);await h.type("npx example");
    assert.match(h.results.textContent,lang==="en"?/Enter/:/回车/);
    assert.doesNotMatch(h.results.textContent,/tap|点/);
  }
});

test("script failure unlocks the input and offers bilingual help and real example links",()=>{
  for(const file of ["index.html","zh/index.html","404.html"]){
    const html=readFileSync(new URL("../"+file,import.meta.url),"utf8");
    const boot=html.match(/<script data-part="search-fallback">([\s\S]*?)<\/script>/);
    assert.ok(boot,file);
    const q={disabled:true,dataset:{}},help={hidden:true},examples={hidden:false};
    const listeners={};
    const doc={getElementById:id=>({hq:q,"search-help":help,examples})[id],
      addEventListener:(k,fn)=>listeners[k]=fn};
    new Function("document",boot[1])(doc);
    listeners.DOMContentLoaded();
    assert.equal(q.disabled,false);assert.equal(help.hidden,false);assert.equal(examples.hidden,false);
    assert.match(html,/id="search-help"[^>]*>.*example.*示例/);
    assert.match(html,/href="[^"]*mcp\/s\/com.stripe\/mcp\/"/);
  }
});

async function blocked(value,en,zh){
  const h=home();
  await h.type(value);
  await h.type(value,true);
  h.link.emit("click");
  assert.deepEqual(h.calls,[],value);
  assert.deepEqual(h.saved,[],value);
  assert.deepEqual(h.writes,[],value);
  assert.deepEqual(h.history,[],value);
  assert.deepEqual(h.jumps,[],value);
  assert.deepEqual(h.feedback,[],value);
  assert.equal(h.hsug.textContent,en,value);
  assert.equal(h.hsug.firstChild.children.length,0,value);
  h.switchLang("zh-CN");
  h.link.emit("click");
  assert.equal(h.hsug.textContent,zh,value);
  assert.equal(h.hsug.firstChild.children.length,0,value);
  assert.deepEqual(h.calls,[],value);
  assert.deepEqual(h.saved,[],value);
  assert.deepEqual(h.writes,[],value);
  const next=home({state:JSON.stringify({value,kind:"tool",checked:true,time:Date.now()})},"zh");
  assert.equal(next.hq.value,"",value);
  assert.deepEqual(next.calls,[],value);
}

const packageHint=["Paste just the package name or a public link.","请只粘贴包名或公开链接。"];
const credentialHint=["Remove any passwords, keys or tokens before checking. Your input stayed in this browser.",
  "请先删掉密码、密钥或令牌再查。输入内容未发出。"];

for(const value of [
  'npx "--package=@modelcontextprotocol/server-brave-search" -- mcp-server-brave-search',
  "docker run -v C:/tools:/tools org/img",
  "docker run --volume=C:/tools:/tools org/img",
  "uvx --python=C:/Python/python.exe acme",
  "npx demo -- --folder=C:/Users/demo",
  "npx demo -- --folder=/C:/Users/demo",
  "npx demo -- --folder=C:\\Users\\demo",
  "npx demo -- --mount=src=d:/stuff",
  "npx alias@npm:@modelcontextprotocol/server-brave-search",
  "npm install alias@npm:@modelcontextprotocol/server-sequential-thinking",
  'docker run -v "/my files:/data" -u 1000:1000 org/img',
  "podman run -v '/my files:/data' --user name:group org/img",
  "docker run --user 1000:1000", "podman run --rm --user name:group 'org/img",
  "npx '--package=@modelcontextprotocol/_server-brave-search@latest' -- app",
  'npx --package="@modelcontextprotocol/server-brave-search" -- app',
  "npx '-p' '@modelcontextprotocol/_server-brave-search' -- app",
  'docker run "--rm" --user 1000:1000 org/img',
  'podman run "--rm" -u name:group org/img',
  "docker run '--rm' --user=1000:1000 org/img",
  "podman run -e 'LANG' '--rm' '--user=name:group' org/img",
  'docker container run "-e" LANG --user="1000:1000" "org/img"',
  "podman run --name my\\ container '-u' 'name:group' org/img",
  "podman run --user 'name:group' org/img",
  "npx -y @modelcontextprotocol/server-filesystem /tmp '/my files'",
  "npx '@team!/mcp-server-with-a-long-descriptive-package-name'",
  "npm install vendor\\cli","npx tools\\fetch","C:\\tools\\fetch","C:/tools/fetch",
  "npx \"@o'ne'ill/server-brave-search\"",
])test("paste only a package or public link: "+value,async()=>blocked(value,...packageHint));

test("pasting a second line cannot join it to a package in a single-line field",async()=>{
  const h=home();
  h.hq.setRangeText=text=>{h.hq.value=text.replace(/[\r\n]/g,"")};
  for(const text of ["npx foo\nbar","npx foo\r\nbar","npx foo\rbar"]){
    h.hq.emit("paste",{clipboardData:{getData:()=>text}});
    await h.type(h.hq.value,true);
    h.link.emit("click");
    assert.equal(h.hsug.textContent,packageHint[0]);
    assert.deepEqual(h.calls,[]);
    assert.deepEqual(h.saved,[]);
  }
  const pre=home({},"en","?q=npx+foo%0Abar");
  assert.equal(pre.hsug.textContent,packageHint[0]);
  await pre.type(pre.hq.value,true);
  assert.deepEqual(pre.calls,[]);
  h.hq.emit("paste",{clipboardData:{getData:()=>"\r\nnpx foo\n"}});
  await h.type(h.hq.value,true);
  assert.equal(JSON.parse(h.calls[0][1].body).target,"npx foo");
});

test("only literal spaces separate words and only the allowed ASCII characters pass",async()=>{
  for(const c of ["\t","\r","\n","\u00a0","中文",...Array.from({length:94},(_,i)=>String.fromCharCode(i+33))
    .filter(c=>!/^[A-Za-z0-9@/._:=+~-]$/.test(c))]){
    await blocked("npx demo arg"+c+"more",...packageHint);
    await blocked("brand"+c+"name",...packageHint);
  }
  await blocked("https://github.com/a/b?x=1 more",...packageHint);
  await blocked("npx 'ghp_demo'",...credentialHint);
  await blocked("uvx sk_demo",...credentialHint);
  await blocked("docker run ab12cd34ef56gh78ij90/_kl12mn34op56qr78st90",...packageHint);
  await blocked("docker run org/_img",...packageHint);
  await blocked("uvx _invalid-public-package-with-a-descriptive-name",...packageHint);
  await blocked("docker run --user=ghp_example:group org/img",...credentialHint);
});

const {norm}=JSON.parse(readFileSync(new URL("../mcp-server/test/fixtures/lookup_vectors.json",import.meta.url)));
for(const [kind,spec,key] of norm){
  if(kind!=="npm"||!/@npm:/i.test(spec))continue;
  test("npm alias needs a package name or public link: "+spec,async()=>{
    assert.equal(key,null);
    for(const prefix of ["npx ","npx --package=","npm install ",""]){
      await blocked(prefix+spec,...(spec==="hello@npm:sk-demo"?credentialHint:packageHint));
    }
  });
}

test("a scoped package with an archive suffix still works without an alias",async()=>{
  const h=home();
  await h.type("npx @org/fetch.tgz",true);
  assert.deepEqual(h.calls.map(([,init])=>JSON.parse(init.body).target),["npx @org/fetch.tgz"]);
});

function browserRules(file){
  const script=readFileSync(new URL("../"+file,import.meta.url),"utf8");
  const rules=script.split("/*credentials:start*/")[1].split("/*credentials:end*/")[0];
  assert.doesNotMatch(rules,/shellWords/);
  return new Function(rules+"\nreturn {norm,parseInput}")();
}
test("generated browser rules use every shared normalization vector",()=>{
  for(const file of ["assets/search.js","index.html","zh/index.html","404.html"]){
    const rules=browserRules(file);
    for(const [kind,spec,key] of norm)assert.equal(rules.norm(kind,spec)??null,key,file+" "+spec);
  }
});

test("the actual request target parses back to the selected key",async()=>{
  const rules=browserRules("index.html");
  const cases=[
    ...publicQueries.filter(([v,t])=>t&&v.includes(" ")),
    [" \t npx   -y   @scope/tool@latest  \n","npx @scope/tool"],
    ["npm exec -- @scope/name","npx @scope/name"],
    ["yarn add demo@1.0","npx demo"],
    ["bunx --package=demo -- app","npx --package=demo"],
    ["uv tool run --from Bob_Old==1.0 app","uvx --from=bob-old"],
    ["pipx run --spec=Bob_Old app","pipx run --spec=bob-old"],
    ["uvx Very_Long.Public-Package-With-A-Descriptive-Name==1.2","uvx very-long-public-package-with-a-descriptive-name"],
    ["docker run --user="+"u".repeat(45)+":staff docker.io/library/busybox:latest","docker run busybox"],
    ["podman run ab12cd34ef56gh78ij90/kl12mn34op56qr78st90:latest","docker run ab12cd34ef56gh78ij90/kl12mn34op56qr78st90"],
    ["@scope/pkg@latest","@scope/pkg","npm"],
    ["pkg==1.0","uvx pkg","pypi"],
    ["org/img:latest","docker run org/img","oci"],
    ["https://github.com/org/tool.git/tree/main","https://github.com/org/tool","gh"],
    ["ssh://git@github.com/org/tool.git","https://github.com/org/tool","gh"],
    ["https://example.com/mcp?utm=x","https://example.com/mcp","url"],
  ];
  for(const [value,expected,kind] of cases){
    const key=kind?rules.norm(kind,value):rules.parseInput(value).key;
    assert.ok(key,value);
    const h=home();
    await h.type(value,true);
    assert.equal(h.calls.length,1,value);
    const sent=JSON.parse(h.calls[0][1].body).target;
    assert.equal(sent,expected,value);
    const keys=parseTarget(sent).groups.flat();
    if(kind)assert.ok(keys.includes(key),value);
    else assert.deepEqual(keys,[key],value);
  }
});

const credentials=JSON.parse(readFileSync(new URL("../mcp-server/test/fixtures/credentials.json",import.meta.url)));
test("both languages and the directory embed the same browser rules",()=>{
  const source=["normalize","credentials"].map(name=>readFileSync(new URL("../mcp-server/src/"+name+".js",import.meta.url),"utf8")
    .replace(/\r\n/g,"\n").replace(/^import .*;\n\n/,"").replace(/\nexport \{[^}]*\};\s*$/,"")).join("\n\n");
  for(const file of ["index.html","zh/index.html","404.html","assets/search.js"]){
    const text=readFileSync(new URL("../"+file,import.meta.url),"utf8").replace(/\r\n/g,"\n");
    assert.ok(text.includes(source),file);
  }
  assert.ok(bundle.includes(source));
  for(const value of credentials){
    assert.ok(sensitive(value),value);
  }
});

test("only canonical targets reach requests, storage, restored pages and language changes",async()=>{
  const long="a1".repeat(32),part="a1".repeat(11);
  for(const [raw,target] of [
    ["npx -y @org/pkg@canary /tmp/private -- --folder=/Users/local "+long,"npx @org/pkg"],
    ["npx --package=demo@next -- "+long,"npx --package=demo"],
    ["npx demo @modelcontextprotocol/server-brave-search","npx demo"],
    ["npx @org/"+long+" "+long,"npx @org/"+long],
    ["npx demo "+part+"/"+part,"npx demo"],
    ["@"+long+"/demo@next","@"+long+"/demo"],
    ["@demo/"+long+"@next","@demo/"+long],
    ["npx "+long+" /tmp","npx "+long],
    ["uvx --python "+long+" Bob_Old==1.2","uvx bob-old"],
    ["pip3 install --user -U My.Tool==2.0","uvx my-tool"],
    ["docker run --name curl -u 1000:1000 org/img","docker run org/img"],
    ["docker run org/img curl --url https://x.org","docker run org/img"],
    ["npx demo -- --monkey=blue","npx demo"],
    ["docker run --name "+long+" --user name:group org/img:local","docker run org/img"],
    ["podman run --env-file=/private/config -v /tmp:/data -u 1000:1000 org/img cmd "+long,"docker run org/img"],
    ["docker run -e MODE="+long+" docker.io/library/nginx:alpine","docker run nginx"],
    ["https://GITHUB.com:443/Org/Project.git/tree/private?ref="+long+"#draft","https://github.com/org/project"],
    ["HTTPS://Example.com:443/Tools/?utm_source="+long,"https://example.com/Tools"],
  ])for(const lang of ["en","zh"]){
    const other=lang==="en"?"zh":"en";
    const request=l=>["https://mcp.synthfide.com/check",{method:"POST",headers:{"content-type":"text/plain"},
      body:JSON.stringify({target,lang:l,intent:"verify"})}];
    const h=home({},lang);
    await h.type(raw,true);
    h.switchLang(other==="zh"?"zh-CN":"en");await tick();
    h.link.emit("click");
    assert.deepEqual(h.calls,[request(lang),request(other)],raw);
    assert.deepEqual(h.history,[],raw);
    assert.equal(h.location.search,"",raw);
    assert.deepEqual(h.jumps,[],raw);
    assert.deepEqual(h.feedback,[],raw);
    assert.equal(h.link.href,undefined,raw);
    assert.equal(h.writes.length,1,raw);
    const saved=JSON.parse(h.saved[0]);
    assert.equal(typeof saved.time,"number");
    assert.deepEqual(h.writes,[["session","sf-home-query",JSON.stringify({value:target,kind:"tool",checked:true,time:saved.time})]],raw);
    const restored=home({state:h.saved[0]},other);
    await tick();
    assert.equal(restored.hq.value,target,raw);
    assert.deepEqual(restored.calls,[request(other)],raw);
    assert.deepEqual(restored.writes,[],raw);
    const stale=home({state:JSON.stringify({...saved,value:raw})},other);
    assert.equal(stale.hq.value,"",raw);
    assert.deepEqual(stale.calls,[],raw);
  }
});

test("legacy query links discard the input parameter and only prefill a public target",async()=>{
  for(const [raw,target] of [["npx -y demo@latest /private/path","npx demo"],
      ["curl -su alice:demo123",""],["npx demo -- --folder=C:/local",""]]){
    const h=home({},"en","?lang=en&q="+encodeURIComponent(raw)+"&q=old");
    assert.deepEqual(h.history,["/?lang=en"]);
    assert.equal(h.hq.value,target);
    h.link.emit("click");
    assert.deepEqual(h.calls,[]);
    if(!target)assert.deepEqual(h.writes,[]);
    else assert.deepEqual(JSON.parse(h.saved[0]),{value:target,kind:"tool",checked:false,time:JSON.parse(h.saved[0]).time});
  }
});

test("local text and result labels never become a stored query or a feedback target",async()=>{
  for(const text of ["Some unrecognized words","unknown command "+"ab".repeat(32),"Acme --local stuff"]){
    const h=home();
    await h.type(text,true);h.link.emit("click");
    assert.deepEqual(h.calls,[["./mcp/api/index.json",undefined],["./agents/api/suggest.json",undefined]]);
    assert.deepEqual(h.writes,[]);assert.deepEqual(h.feedback,[]);assert.deepEqual(h.jumps,[]);
  }
  const h=home({servers:[["com.acme/tool","Acme private display label"]]});
  await h.type("Acme");
  h.hsug.children[1].children[1].emit("click");await tick();
  h.link.emit("click");
  assert.equal(JSON.parse(h.calls.at(-1)[1].body).target,"com.acme/tool");
  assert.equal(JSON.parse(h.saved[0]).value,"com.acme/tool");
  assert.doesNotMatch(JSON.stringify(h.writes),/display label/);
});

test("agent requests, fallback links and language state share one normalized card URL",async()=>{
  const card="https://example.com/Team/Agent.json/";
  const h=home({agent:{agent:null}});
  await h.type(" HTTPS://EXAMPLE.COM:443/Team/Agent.json/ ",true);h.link.emit("click");
  assert.deepEqual(h.calls,[["https://mcp.synthfide.com/agent?agent="+encodeURIComponent(card)+"&lang=en",undefined]]);
  assert.equal(h.hv.children.at(-1).href,"./agents/?card="+encodeURIComponent(card)+"#who");
  assert.deepEqual(JSON.parse(h.saved[0]),{value:card,kind:"agent",checked:true,time:JSON.parse(h.saved[0]).time});
  assert.equal(h.writes.length,1);
});

test("invalid long package and image shapes require a public target",async()=>{
  const part="a1".repeat(11);
  for(const value of ["abcde/".repeat(7),"@"+part+"/"+part+"/extra","@"+part+"/"+part+"==",
    "org/_img","@invalid/../pkg"])await blocked(value,...packageHint);
});

test("URL sign-ins and explicit token prefixes stay local",async()=>{
  for(const value of ["//user:demo@example.com","npx demo //user:demo@example.com",
    "npx @modelcontextprotocol/npm_"+"a1".repeat(11),
    "npx @modelcontextprotocol/server-brave-search sk-demo"]){
    await blocked(value,"Remove any passwords, keys or tokens before checking. Your input stayed in this browser.",
      "请先删掉密码、密钥或令牌再查。输入内容未发出。");
  }
});

test("invalid package names and unfinished quotes cannot select a target",async()=>{
  for(const value of ["npx _tool","npx @org/.tool","npx @org/Tool","npx @org/tool~name","npx node_modules",
    "npx fs","npx @s/"+"a".repeat(212),'npx "--package=@org/_tool',"docker run --rm 'org/img","npx demo\\"]){
    const h=home();
    await h.type(value,true);h.link.emit("click");
    assert.deepEqual(h.calls,[],value);
    assert.deepEqual(h.saved,[],value);
  }
});

test("user credentials outside container options stay local",async()=>{
  for(const value of ["curl -u user:pass","curl --user 1000:1000","wget --user=name:group",
    'curl -u "user:pass"', "curl '-u' 'user:pass'", 'curl "--user=demo:example"',
    'docker run "--rm" --user 1000:1000 org/img curl "-u" "user:pass"',
    "podman run '--rm' -u name:group org/img curl '--user=name:group'",
    'docker run "--rm" --user=1000:1000 org/img "--token=ghp_example"',
    'npx "--package=@modelcontextprotocol/server-brave-search" -- app "--token=ghp_example"',
    'docker run -e "TOKEN=demo" --user name:group org/img',
    'docker run "--user=ghp_example:group" org/img', "docker run org/ghp_example",
    "npx '--package=@org/ghp_example' -- app", 'npx demo "--to"ken=example',
    'docker run org/img curl -su alice:" demo123"', "docker run org/img curl -su alice:demo123",
    "docker run org/img curl -sSu alice:demo123", 'curl -sSu alice:" demo123"',
    'docker run org/img sh -c "curl -su alice:demo123"',
    "curl -sSualice:demo123", "curl -sS -u alice:demo123", "curl --user=alice:demo123",
    "npx alias@npm:sk-demo -- --folder=C:/tools", 'npx "alias@npm:demo" --token=demo',
    "npx demo -- --folder=C:/tools password=demo", "npx demo -- Authorization: Basic dTpw",
    'npx demo "--token=ghp_example"', "docker run --user 1000:1000 org/img curl -u user\\:pass",
    "docker run org/img curl -u user:pass","docker run -u 1000:1000 org/img curl -u user:'pass'",
    "podman run -u name:group org/img curl --user demo:example",
    "docker run -u 1000:1000 --token abc org/img","docker run --user sk-demo:group org/img"]){
    assert.equal(sensitive(value),true,value);
    await blocked(value,"Remove any passwords, keys or tokens before checking. Your input stayed in this browser.",
      "请先删掉密码、密钥或令牌再查。输入内容未发出。");
  }
});

for(const value of credentials)test("credential stays local with no confirmation or transfer: "+value,async()=>{
  await blocked(value,"Remove any passwords, keys or tokens before checking. Your input stayed in this browser.",
    "请先删掉密码、密钥或令牌再查。输入内容未发出。");
});

test("ordinary text about authentication can still be searched",async()=>{
  for(const value of ["Basic search","token limits"]){
    const h=home();
    await h.type(value,true);
    assert.equal(h.calls.length,2);
  }
});

test("credential patterns block requests, confirmation and language transfer before public exceptions",async()=>{
  const letters="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghij";
  for(const token of ["npm_"+letters,"sk_live_"+letters.slice(0,24),"pk_test_1234567890","rk-"+letters,
    "glpat-"+letters,"glptt-"+letters,"gldt-"+letters,"hf_"+letters,"dop_v1_"+letters,"shpat_"+letters,"shpss_"+letters,
    "npm%5F"+letters,"sk_live_1234567890abcdef",
    "ghp_"+letters,"github_pat_"+letters,"xoxb-"+letters,"AKIA"+letters.slice(0,16),"AIza"+letters,
    "eyJ"+letters+"."+letters+".abcde","0x"+"f".repeat(64)]){
    for(const v of ["https://github.com/org/"+token,"ssh://git@github.com/org/"+token+".git","npx "+token]){
      const h=home();await h.type(v);await h.type(v,true);h.link.emit("click");
      assert.deepEqual(h.calls,[],v);
      assert.deepEqual(h.saved,[],v);
      assert.match(h.hsug.textContent,/Remove/,v);
      assert.equal(h.hsug.firstChild.children.length,0,v);
      h.switchLang("zh-CN");
      assert.match(h.hsug.textContent,/未发出/,v);
      assert.deepEqual(h.calls,[],v);
    }
  }
});

for(const kind of ["tool","agent"])test("surrounding spaces preserve the selected "+kind+" across languages",async()=>{
  const url="https://example.com/mcp",tool=kind==="tool";
  const data={check:{verdict:"Complete."},agent:{agent:null}};
  const h=home(data);await h.type(url,true);
  h.hsug.firstChild.children[tool?0:1].emit("click");await tick();
  await h.type(url+" ");await h.type("  "+url+" ");
  h.link.emit("click");
  data.check={verdict:"已完成。"};
  h.switchLang("zh-CN");await tick();
  assert.equal(h.calls.length,2);
  assert.equal(h.hsug.hidden,true);
  assert.match(h.hv.textContent,tool?/已完成.*复制/:/暂时没找到.*名片地址/);
  assert.equal(JSON.parse(h.saved[0]).kind,kind);
  await h.type(url+"/new");
  assert.equal(h.hv.hidden,true);
  assert.match(h.hsug.textContent,/你想查什么/);
});

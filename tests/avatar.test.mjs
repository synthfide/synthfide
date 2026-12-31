import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";

test("expired and signed-out pictures restore the original localized button, including after a late image load",()=>{
  for(const path of ["index.html","zh/index.html","records/index.html","mcp-score/archive.html","check-first/index.html","404.html","privacy/index.html","terms/index.html","explorers/index.html"]){
    const page=readFileSync(new URL("../"+path,import.meta.url),"utf8");
    const source=page.match(/<a id="signin"[^>]*>(.*?)<\/a><script[^>]*>(.*?)<\/script>/)[2];
    const labels=[{},{}], events={}, images=[];
    let timer, face=false;
    const a={childNodes:labels,replaceChildren(...nodes){this.childNodes=nodes},
      classList:{add(){face=true},remove(){face=false}}};
    const doc={cookie:"sf-face=4",getElementById:()=>a,addEventListener(k,v){events[k]=v}};
    new Function("document","window","Image","setTimeout","clearTimeout",source)(
      doc,doc,class{constructor(){images.push(this)}},fn=>{timer=fn},()=>{timer=null});
    assert.equal(images.length,0,path);
    doc.cookie="sf-face-now=0";
    events.pageshow();
    images[0].onload();
    assert.equal(face,true);
    doc.cookie="";
    timer();
    assert.equal(face,false);
    assert.deepEqual(a.childNodes,labels);
    assert.equal(timer,null);
    doc.cookie="sf-face-now=9";
    events.focus();
    doc.cookie="";
    images[1].onload();
    events.visibilitychange();
    assert.equal(face,false);
    assert.deepEqual(a.childNodes,labels);
  }
});

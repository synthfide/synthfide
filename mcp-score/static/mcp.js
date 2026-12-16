(function(){
  var html=document.documentElement;
  document.querySelectorAll("[data-set-lang]").forEach(function(b){b.addEventListener("click",function(){var l=b.getAttribute("data-set-lang");html.setAttribute("data-lang",l);html.lang=l;try{localStorage.setItem("sf-lang",l)}catch(e){}})});
  function lang(){return html.getAttribute("data-lang")==="zh-CN"?"zh-CN":"en"}
  function copy(text,btn){var done=function(){var s=btn.innerHTML;btn.textContent=lang()==="zh-CN"?"已复制":"Copied";setTimeout(function(){btn.innerHTML=s},1500)};if(navigator.clipboard){navigator.clipboard.writeText(text).then(done)}else{var t=document.createElement("textarea");t.value=text;document.body.appendChild(t);t.select();document.execCommand("copy");t.remove();done()}}
  document.querySelectorAll("[data-copy]").forEach(function(b){b.addEventListener("click",function(){copy(document.getElementById(b.getAttribute("data-copy")).textContent,b)})});
  document.querySelectorAll("[data-copy-lang]").forEach(function(b){b.addEventListener("click",function(){copy(document.getElementById(b.getAttribute("data-copy-lang")+"-"+lang()).textContent,b)})});
  var q=document.getElementById("q");if(!q)return;
  var data=null,loading=null,out=document.getElementById("results"),qs=document.getElementById("qs");
  function load(){if(!loading){loading=fetch("api/index.json").then(function(r){return r.json()}).then(function(d){data=d.servers;return data})}return loading}
  function color(s){return s==null?"#8B9BB4":s>=90?"#16A34A":s>=75?"#2563EB":s>=60?"#0E7490":"#5B6B86"}
  function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[c]})}
  function run(){var v=q.value.trim().toLowerCase();if(v.length<2){out.innerHTML="";qs.textContent="";return}
    load().then(function(d){var hits=[];for(var i=0;i<d.length;i++){var r=d[i],n=r[0].toLowerCase(),t=r[1].toLowerCase(),k=-1;if(n===v||n.split("/").pop()===v)k=0;else if(t===v)k=1;else if(n.indexOf("/"+v)>=0||t.indexOf(v)===0)k=2;else if(n.indexOf(v)>=0||t.indexOf(v)>=0)k=3;if(k>=0)hits.push([k,r])}
      hits.sort(function(a,b){return a[0]-b[0]||(b[1][2]||0)-(a[1][2]||0)});var total=hits.length;hits=hits.slice(0,20).map(function(h){return h[1]});
      out.innerHTML=hits.map(function(r){return '<li><a href="s/'+r[0]+'/"><span>'+esc(r[1]||r[0].split("/").pop())+'<small>'+esc(r[0])+'</small></span><b class="sc" style="color:'+color(r[2])+'">'+(r[2]==null?"—":r[2])+'</b></a></li>'}).join("");
      qs.textContent=total?(lang()==="zh-CN"?total+" 个结果":total+" results"):(lang()==="zh-CN"?"没有找到":"No match")})}
  var t;q.addEventListener("input",function(){clearTimeout(t);t=setTimeout(run,120)});q.addEventListener("focus",load);
})();
(function(){
  var sec=document.querySelector(".srv");if(!sec)return;
  fetch(sec.getAttribute("data-api")).then(function(x){return x.json()}).then(render);
  function render(r){var R=window.SF_RULES,root=sec.getAttribute("data-root");
  function T(en,zh){return '<span lang="en">'+en+'</span><span lang="zh-CN">'+zh+'</span>'}
  function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[c]})}
  var ST={pass:["ok","✓",T("Verified","已核实")],miss:["miss","○",T("Not detected","未检测到")],na:["na","—",T("Not applicable","不适用")],unknown:["unk","?",T("Not checked yet","尚未完成检查")]};
  function ev(v){if(!v)return"";if(typeof v==="object")return '<code>'+T(esc(v.en),esc(v.zh))+'</code>';v=String(v);return v.indexOf("http")===0?'<a href="'+esc(v)+'" rel="nofollow noopener">'+esc(v.slice(0,80))+'</a>':'<code>'+esc(v.slice(0,90))+'</code>'}
  var h="";
  R.groups.forEach(function(g){
    var li="";
    R.checks.forEach(function(c){if(c[1]!==g[0])return;var s=r.status[c[0]],m,pt;
      if(s.indexOf("partial:")===0){var p=s.split(":")[1];m=["part","◐",T("Partly","部分")];pt=p+"/"+c[2]}
      else{m=ST[s];if(s==="miss"&&r.evidence[c[0]])m=["miss","○",T("Not met yet","尚未满足")];pt=(s==="na"||s==="unknown")?"—":(s==="pass"?c[2]:0)+"/"+c[2]}
      li+='<li class="'+m[0]+'"><i>'+m[1]+'</i><div><b>'+T(c[3],c[4])+'</b><span class="st">'+m[2]+'</span>'+ev(r.evidence[c[0]])+'</div><em>'+pt+'</em></li>'});
    h+='<div class="grp"><h3>'+T(g[1],g[2])+'</h3><ul class="checks">'+li+'</ul></div>'});
  document.getElementById("checks").innerHTML=h;
  var url=R.site+"/mcp/s/"+r.name+"/",badge=R.site+"/mcp/badge/"+r.name+".svg";
  var md="[![Synthfide MCP Transparency Score]("+badge+")]("+url+")",ht='<a href="'+url+'"><img src="'+badge+'" alt="Synthfide MCP Transparency Score"></a>';
  var tips;
  if(r.score==null){tips='<div class="card tips"><h3>'+T("Score pending","分数待定")+'</h3><p>'+T("We publish a number once at least 80% of the checks have completed. The remaining checks run in the next daily scan.","至少完成 80% 的检查后才公布分数。其余检查会在下一次每日扫描中完成。")+'</p></div>'}
  else if(r.tips.length){var pot=Math.min(100,r.score+r.tips.reduce(function(a,t){return a+t.gain},0));
    tips='<div class="card tips"><h3>'+T("Improve your score","提高分数")+'</h3><ul>'+r.tips.slice(0,5).map(function(t){return '<li><b>+'+t.gain+'</b>'+T(esc(t.en),esc(t.zh))+'</li>'}).join("")+'</ul><p class="pot">'+T("Potential score","可达分数")+': <b>'+pot+'</b></p><p class="muted">'+T("Scores refresh daily. After you change your project, the new score appears within 24 hours.","每天自动重新检查。改进项目后，24 小时内显示新分数。")+'</p></div>'}
  else{tips='<div class="card tips"><h3>'+T("Every check passed","全部检查已通过")+'</h3><p>'+T("Nice work. Add the badge to your README so users can see it.","做得很好。把徽章贴到 README，让用户一眼看到。")+'</p></div>'}
  var share=encodeURIComponent((r.title||r.name)+(r.score!=null?" scores "+r.score+"/100 on the Synthfide MCP Transparency Score":" on Synthfide"));
  var report=R.issues+"?title="+encodeURIComponent("Score data: "+r.name)+"&labels=mcp-score&body="+encodeURIComponent("Server: "+r.name+"\nCheck that looks wrong: \nEvidence: ");
  var side=tips+
   '<div class="card embed"><h3>'+T("Add the badge to your README","把徽章贴到 README")+'</h3><p><img src="'+root+'mcp/badge/'+r.name+'.svg" alt="Synthfide badge"></p>'+
   '<div class="copyrow"><label>Markdown</label><pre id="md1">'+esc(md)+'</pre><button class="copy" data-copy="md1" type="button">'+T("Copy","复制")+'</button></div>'+
   '<div class="copyrow"><label>HTML</label><pre id="h1">'+esc(ht)+'</pre><button class="copy" data-copy="h1" type="button">'+T("Copy","复制")+'</button></div>'+
   '<p class="muted">'+T("The badge updates itself. Adding it does not change your score.","徽章自动更新，贴不贴都不影响分数。")+'</p>'+
   '<p class="share"><a href="https://x.com/intent/post?text='+share+'&url='+encodeURIComponent(url)+'" rel="noopener">'+T("Share on X","分享到 X")+'</a> · <a href="https://www.linkedin.com/sharing/share-offsite/?url='+encodeURIComponent(url)+'" rel="noopener">LinkedIn</a></p></div>'+
   '<div class="card"><h3>'+T("Maintain this server?","你是维护者？")+'</h3><p>'+T("Claim this page by adding <code>.github/synthfide.json</code> to the repository:","在仓库中添加 <code>.github/synthfide.json</code> 即可认领本页：")+'</p><pre id="cl">'+esc(JSON.stringify({server:r.name}))+'</pre><button class="copy" data-copy="cl" type="button">'+T("Copy","复制")+'</button>'+
   '<p class="muted">'+T("Claiming does not change the score. Paying does not change the score.","认领不加分，付费也不加分。")+'</p><p><a href="'+report+'" rel="noopener">'+T("Report incorrect data","报告数据错误")+'</a></p></div>';
  document.getElementById("side").innerHTML=side;
  document.querySelectorAll("#side [data-copy]").forEach(function(b){b.addEventListener("click",function(){var t=document.getElementById(b.getAttribute("data-copy")).textContent;navigator.clipboard&&navigator.clipboard.writeText(t);var s=b.innerHTML;b.textContent=document.documentElement.getAttribute("data-lang")==="zh-CN"?"已复制":"Copied";setTimeout(function(){b.innerHTML=s},1500)})});
}
})();

// home box: candidates appear while typing (the full list loads on first use). Enter, a candidate or an example asks
// mcp.synthfide.com/check and shows its one plain sentence in place, with "see why" and "copy for your AI".
// Without scripts the form still opens all results on /mcp/. Everything from the answer is set as text, never as HTML.
(function(){var f=document.querySelector('.hsearch'),q=document.getElementById('hq'),ul=document.getElementById('hsug'),out=document.getElementById('hv');if(!f||!q||!ul||!out||!window.fetch)return;
  var tm,root=__ROOT__,lang=__LANG__,W=__WORDS__,data=null,busy=null,seq=0,sug=0,asked=null,pick=null;  // asked: the box text the answer shown is for  // pick: [what the box shows, the exact name it stands for]
  var LEVELS=/^(go|ok|look|stop|wait|pick|none)$/;
  function load(){if(!busy)busy=fetch(root+'mcp/api/index.json').then(function(x){if(!x.ok)throw 0;return x.json()}).then(function(d){data=(d.servers||[]).filter(function(r){return Array.isArray(r)&&typeof r[0]==='string'});return data}).catch(function(e){busy=null;throw e});return busy}
  function el(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e}
  function looksTyped(v){return /^((npx|bunx|pnpx|uvx)\s|pnpm\s+dlx\s|npm\s+(exec|x)\s|uv\s+tool\s+run\s|pipx\s+run\s|(docker|podman)\s+(container\s+)?run\s)/i.test(v)||/:\/\/|^git@|^(www\.)?github\.com\//i.test(v)}  // a command or a link: answered on Enter, not matched against names
  // Keys, tokens, passwords and link sign-ins never leave the page: the same rules as redact() in mcp-server/src/lookup.ts (copied from it; tests/home-verdict.test.mjs checks they match)
  var VAL = String.raw`(?:"[^"]*"|'[^']*'|(?:\\[^]|[^ \t\n])+)`; // a value: quoted (spaces allowed) or one shell word
  var SP = String.raw`[ \t\n]`;
  function redact(input){return input
      .replace(new RegExp(String.raw`((?:^|${SP}|=|${SP}-e)"[A-Za-z_][A-Za-z0-9_]*=)[^"]*`, "g"), "$1…").replace(new RegExp(String.raw`((?:^|${SP}|=|${SP}-e)'[A-Za-z_][A-Za-z0-9_]*=)[^']*`, "g"), "$1…") // "NAME=value" quoted as a whole
      .replace(new RegExp(String.raw`((?:^|${SP})(?:-e|--env)(?:${SP}+|=)?[A-Za-z_][A-Za-z0-9_]*=)` + VAL, "g"), "$1…") // any value, even "==x" or -eNAME=x
      .replace(new RegExp(String.raw`((?:^|${SP})[A-Za-z_][A-Za-z0-9_]*=)(?!=)` + VAL, "g"), "$1…") // NAME=value, not pkg==1.0
      .replace(new RegExp(String.raw`((?:^|${SP})(?:-H|--header)(?:${SP}+|=)?)` + VAL, "g"), "$1…") // a header value is never needed to name a server, glued (-H"x: y") or not
      .replace(new RegExp(String.raw`((?:^|${SP})--?[a-z_-]*(?:token|key|secret|password|auth)[a-z_-]*(?:${SP}+|=))(?:Bearer${SP}+)?` + VAL, "gi"), "$1…") // --auth Bearer x: both words
      .replace(new RegExp(String.raw`([A-Za-z-]*(?:auth|key|token|secret)[A-Za-z-]*[ \t]*:[ \t]*)(?:(?:Bearer|Basic)[ \t]+)?` + VAL, "gi"), "$1…") // Authorization: Bearer x, X-Api-Key: x
      .replace(new RegExp(String.raw`\b(Bearer${SP}+)` + VAL, "g"), "$1…")
      .replace(/(\w+:\/\/)[^@/?# \t\n]*@/g, "$1") // sign-in before the host only: an @ in the query is not a sign-in
      .replace(/(\w+:\/\/[^ \t\n?#]*)[?#][^ \t\n]*/g, "$1")
      .replace(/((?:^|[ \t\n])[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?::[0-9]+)?(?:\/[^ \t\n?#]*)?)[?#][^ \t\n]*/g, "$1") // an address without https:// keeps no query either
  }
  function target(v){if(pick&&v===pick[0])return pick[1];return /^(www\.)?github\.com\//i.test(v)?'https://'+v:v}
  function hide(){clearTimeout(tm);sug++;ul.hidden=true;ul.textContent=''}  // a list still loading never comes back over an answer
  function show(){var v=q.value.trim();if(pick&&v!==pick[0])pick=null;if(v.length<2||pick){hide();return}var mine=++sug;
    if(looksTyped(v)){ul.textContent='';ul.appendChild(el('li','none',W.enter));ul.hidden=false;return}
    load().then(function(d){if(mine!==sug||q.value.trim()!==v)return;var h=[];for(var i=0;i<d.length;i++){var k=SF_rank(d[i],v);if(k>=0)h.push([k,d[i]])}
      h.sort(function(a,b){return a[0]-b[0]||(b[1][2]||0)-(a[1][2]||0)});ul.textContent='';
      h.slice(0,6).forEach(function(x){var r=x[1],li=el('li'),a=el('a');a.href=root+'mcp/s/'+r[0]+'/';a.dataset.n=r[0];a.dataset.s=SF_short(r);
        a.appendChild(el('b',null,SF_short(r)));a.appendChild(el('small',null,r[0]));a.appendChild(el('span',null,r[2]==null?'—':String(r[2])));li.appendChild(a);ul.appendChild(li)});
      if(!h.length)ul.appendChild(el('li','none',W.none));ul.hidden=false},function(){if(mine===sug&&q.value.trim()===v){ul.hidden=true;ul.textContent=''}})}  // a failed old request leaves a newer one alone
  function copy(s,b){var my=seq;function done(){if(my!==seq)return;b.textContent=W.copied;setTimeout(function(){b.textContent=W.copy},1800)}
    function old(){if(my!==seq)return;var t=el('textarea'),ok=false;t.value=s;t.setAttribute('readonly','');t.style.position='fixed';t.style.opacity='0';document.body.appendChild(t);t.select();try{ok=document.execCommand('copy')}catch(e){}t.remove();if(my!==seq)return;if(ok){done();return}  // an answer that was replaced meanwhile is left alone
     
      var m=out.querySelector('.vman')||out.appendChild(el('textarea','vman'));m.value=s;m.readOnly=true;m.setAttribute('aria-label',W.cfail);b.textContent=W.cfail;m.focus();m.select()}  // not copied: the text is shown, selected, to copy by hand
    if(navigator.clipboard)navigator.clipboard.writeText(s).then(done,old);else old()}
  function render(d){var lv=LEVELS.test(d.verdict_level)?d.verdict_level:'none',v=typeof d.verdict==='string'&&d.verdict?d.verdict:W.err,
      name=typeof d.name==='string'?d.name:'',page=typeof d.page==='string'&&/^https:\/\/synthfide\.com\//.test(d.page)?d.page:'';
    out.className='verdict '+lv;out.textContent='';out.appendChild(el('p','vt',v));
    if(name)out.appendChild(el('p','vn',name));
    if(lv==='pick'&&Array.isArray(d.candidates)){var c=el('div','vc');
      d.candidates.slice(0,6).forEach(function(x){if(!x||typeof x.name!=='string')return;var s=SF_short([x.name,typeof x.title==='string'?x.title:'']),b=el('button');b.type='button';
        b.appendChild(el('b',null,s));b.appendChild(el('small',null,x.name));b.addEventListener('click',function(){choose(s,x.name)});c.appendChild(b)});
      out.appendChild(c)}
    var row=el('div','va');
    if(page){var a=el('a',null,W.why+' →');a.href=page;row.appendChild(a)}
    if(lv!=='pick'){var b=el('button','vcopy',W.copy);b.type='button';b.addEventListener('click',function(){copy(W.src+v+(name?W.o+name+W.c:'')+(page?W.more+page:''),b)});row.appendChild(b)}
    if(row.firstChild)out.appendChild(row)}
  function check(t){var my=++seq;asked=q.value.trim();t=redact(t);hide();out.hidden=false;out.className='verdict wait';out.textContent='';out.appendChild(el('p','vt',W.busy));
    fetch('https://mcp.synthfide.com/check?target='+encodeURIComponent(t)+'&lang='+lang+'&intent=verify').then(function(r){if(!r.ok)throw 0;return r.json()})
      .then(function(d){if(my===seq)render(d&&typeof d==='object'?d:{})},function(){if(my!==seq)return;out.className='verdict none';out.textContent='';out.appendChild(el('p','vt',W.err))})}
  function choose(shown,name){pick=[shown,name];q.value=shown;check(name)}
  q.addEventListener('input',function(){clearTimeout(tm);if(asked!==null&&q.value.trim()!==asked){seq++;asked=null;out.hidden=true;out.textContent=''}tm=setTimeout(show,120)});  // an answer never stays under different textq.addEventListener('focus',function(){load().catch(function(){})});
  f.addEventListener('submit',function(e){e.preventDefault();clearTimeout(tm);var v=q.value.trim();if(v.length<2){q.focus();return}check(target(v))});
  function plainClick(e){return !(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||e.button)}  // a new tab or window still opens the full page
  ul.addEventListener('click',function(e){var a=e.target.closest('a[data-n]');if(!a||!plainClick(e))return;e.preventDefault();choose(a.dataset.s,a.dataset.n)});
  f.querySelectorAll('.qtry a[data-n]').forEach(function(a){a.addEventListener('click',function(e){if(!plainClick(e))return;e.preventDefault();choose(a.textContent,a.dataset.n)})});
  document.addEventListener('click',function(e){if(!e.target.closest('.hsearch'))hide()});q.addEventListener('keydown',function(e){if(e.key==='Escape')hide()})})();

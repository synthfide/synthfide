// Only public lookup targets leave this page. Names are matched against local lists.
(function(){
  /*rank:start*/
  // Search ranking: the brand's own server first,
  // then exact names, then names and titles that start with or contain what was typed, ignoring case, spaces and punctuation.
  function SF_rank(r,raw){var v=raw.trim().toLowerCase(),vn=v.replace(/[^a-z0-9\u4e00-\u9fff]/g,""),n=r[0].toLowerCase(),t=(r[1]||"").toLowerCase(),
    ns=n.split("/")[0],last=n.split("/").pop(),p=ns.split("."),brand=ns.indexOf("io.github.")===0?p[2]:(p[1]||p[0]),
    nn=n.replace(/[^a-z0-9]/g,""),tn=t.replace(/[^a-z0-9\u4e00-\u9fff]/g,""),ln=last.replace(/[^a-z0-9]/g,"");
    if(!vn)return -1;if(r[0]===raw.trim())return 0;
    var gen=/^(mcp|server|mcp-server)$/.test(last);
    if(brand&&brand.replace(/[^a-z0-9]/g,"")===vn)return 0.2;  // the brand's own servers, short brands too: com.stripe/mcp, com.stripe/payments, com.hp/x
    if(vn.length>=3&&brand){
      // a near brand (io.github.getsentry/sentry-mcp) comes next, never level with an exact one: io.github.stripeabc/mcp stays below com.stripe/mcp
      if((vn.indexOf(brand)===0&&ln.indexOf(vn)>=0)||(brand.length-vn.length<=3&&(brand.slice(-vn.length)===vn||brand.indexOf(vn)===0)&&(gen||ln.indexOf(vn)>=0)))return 0.3}
    if(n===v||last===v||ln===vn)return 0.5;if(tn===vn)return 1;if(brand===vn)return 1.2;
    if(ln.indexOf(vn)===0||tn.indexOf(vn)===0)return 2;if(nn.indexOf(vn)>=0||tn.indexOf(vn)>=0)return 3;return -1}
  // The bold line of a result: the title, or a short name when there is no title or it only repeats the name
  function SF_short(r){var t=(r[1]||"").trim();if(t&&t!==r[0])return t;var n=r[0],i=n.lastIndexOf("/"),ns=n.slice(0,i),last=n.slice(i+1),p=ns.split("."),
    brand=ns.indexOf("io.github.")===0?p[2]:(p[1]||p[0]);  // com.cloudflare.mcp/mcp -> Cloudflare
    return ns&&brand&&/^(mcp|server|mcp-server)$/i.test(last)?brand.charAt(0).toUpperCase()+brand.slice(1):last}
  /*rank:end*/

  var f=document.querySelector('.hsearch'), q=document.getElementById('hq'), ul=document.getElementById('hsug'),
      out=document.getElementById('hv'), examples=document.getElementById('examples');
  if(!f||!q||!ul||!out||!window.fetch)return;
  var tm,root=f.dataset.root,lang,W,seq=0,sug=0,asked=null,selected=null,composing=false;
  var LEVELS=/^(go|ok|look|stop|wait|pick|none)$/;
  var indexes={};

  function language(){
    lang=document.documentElement.lang==='zh-CN'?'zh':'en';
    q.placeholder=q.dataset[lang];
    q.setAttribute('aria-label',q.placeholder);
    function tr(en,zh){return lang==='zh'?zh:en}
    W={
      enterButton:tr("Check here","在此查询"),tools:tr("Tools","工具"),agents:tr("AI agents","智能体"),
      who:tr("Use a card address to check who sent an agent","用名片地址查谁派它来的"),
      busy:tr("Checking…","正在查…"),err:tr("Could not check right now. Please try again later.","暂时查不了，请稍后再试。"),
      incomplete:tr("One list could not load. Type again to retry.","有一份名单暂时无法加载，请重新输入。"),
      enter:tr("Press Enter or tap Check.","按回车或点“查询”。"),
      none:tr("No match yet. Try a full name, website or install command.","暂时没找到。可以试试完整名称、官网地址或安装命令。"),
      card:tr("No public profile found for this card.","暂时没找到这张名片的公开档案。"),
      invalid:tr("Check the code or paste the full https card address without extra parameters.","请核对查询码，或粘贴不带额外参数的完整 https 名片地址。"),
      github:tr("Paste the full GitHub project link or type the tool name.","请粘贴完整的 GitHub 项目链接，或输入工具名称。"),
      secret:tr("Remove any passwords, keys or tokens before checking. Your input stayed in this browser.","请先删掉密码、密钥或令牌再查。输入内容未发出。"),
      package:tr("Paste just the package name or a public link.","请只粘贴包名或公开链接。"),
      why:tr("See why","看依据"),copy:tr("Copy for your AI","复制给你的 AI"),copied:tr("Copied","已复制"),
      cfail:tr("Copy this text","请手动复制这段话"),src:tr("Synthfide check: ","Synthfide 查询："),
      more:tr(" Details: "," 详情："),o:tr(" (","（"),c:tr(")","）")
    }
  }
  language();
  document.querySelectorAll('[data-set-lang]').forEach(function(b){
    b.addEventListener('click',function(){
      var previous=lang;
      language();
      if(previous===lang)return;
      if(asked!==null)search(true);
      else if(!ul.hidden){
        if(indexes.servers||indexes.agents)search(false);
        else message(classify(q.value.trim()).error||W.enter)
      }
    })
  });

  function el(tag,cls,txt){
    var e=document.createElement(tag);
    if(cls)e.className=cls;
    if(txt!=null)e.textContent=txt;
    return e
  }

  function sensitive(v){
    try{v=decodeURIComponent(v)}catch(e){}
    return /(?:^|[^a-z0-9])(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-|AKIA[A-Z0-9]{12}|\bBearer\s+|Basic\s+[a-z\d+/]+=|-----BEGIN .*PRIVATE KEY)/i.test(v)
      || /(?:^|[^a-z0-9])[\w-]*(?:key|token|password|passwd|pwd|secret|auth(?:orization)?|cookie|credential)[\w-]*["']?\s*[:=]/i.test(v)
      || /(?:^|\s|["'])--?[\w-]*(?:key|token|password|passwd|pwd|secret|auth|cookie|credential|header)[\w-]*(?:[=\s"']|$)/i.test(v)
      || /(?:^|\s|["'])[a-z_]\w*=(?!=)|:\/\/[^/?#\s]*@|\/(?:tokens?|keys?|secrets?|auth|password)\/|(?:^|\s)-H\s*["']?\S+:/i.test(v)
  }

  // Rebuild the command with just the package and its ecosystem. Never forward arbitrary options.
  function command(v){
    var m=/^(npx|bunx|pnpx|npm\s+(?:x|exec|i|install)|pnpm\s+(?:dlx|add)|yarn\s+(?:dlx|add)|uvx|uv\s+tool\s+run|pipx\s+run|pip3?\s+install|(?:docker|podman)\s+(?:container\s+)?run)\s+(.+)$/i.exec(v);
    if(!m)return null;
    var docker=/^(docker|podman)/i.test(m[1]), python=/^(uv|pip)/i.test(m[1]);
    var tokens=m[2].match(/"[^"]*"|'[^']*'|\S+/g);
    while(tokens&&tokens.length){
      var t=tokens.shift().replace(/^["']|["']$/g,'');
      if(t==='--'||/^(?:-y|--yes|-q|--quiet|--offline|--isolated|--no-cache|--refresh|-it?|-ti?|-d|--rm|--init|--tty|--interactive|--detach)$/.test(t))continue;
      if(docker&&/^(?:-e|--env|-v|--volume|-p|--publish|--name|--network|--platform|--pull|--user|-u|--workdir|-w)(=|$)/.test(t)){
        if(!t.includes('='))tokens.shift();
        continue
      }
      if(python&&/^(--python|-p)(=|$)/.test(t)){if(!t.includes('='))tokens.shift();continue}
      var option=/^(--package|--spec|--from|-p)(?:=(.+))?$/.exec(t);
      if(option)t=option[2]||tokens.shift()||'';
      var valid=docker ? /^[\w][\w.-]*(?:\/[\w.-]+)*(?::[\w.-]+)?$/ :
        python ? /^[\w][\w.-]*(?:==[\w.+-]+)?$/ : /^(?:@[\w.-]+\/)?[\w~][\w.~-]*(?:@[\w.^~-]+)?$/;
      if(!valid.test(t)||tokens.some(function(x){return /^(--package|--from|--spec|-p)(=|$)/.test(x)}))return '';
      if(option){
        if(option[1]==='--spec')return 'pipx run --spec='+t;
        if(option[1]==='--from')return 'uvx --from='+t;
        return 'npx --package='+t
      }
      return (docker?'docker run ':python?'uvx ':'npx ')+t
    }
    return ''
  }

  function classify(v){
    if(v.length>4096)return {error:W.package};
    if(sensitive(v))return {error:W.secret};
    if(/^synthfide:/i.test(v))return /^synthfide:[0-9a-f]{16}$/i.test(v)?{agent:v.toLowerCase()}:{error:W.invalid};
    var cmd=command(v);
    if(cmd!==null)return cmd?{tool:cmd}:{error:W.package};
    v=v.replace(/^(https?:\/\/)?(www\.)?github%2ecom(?=[:/]|$)/i,'$1$2github.com');
    var gh=/^(?:(?:https?:\/\/)?(?:www\.)?github\.com(?::443)?\/|(?:ssh:\/\/)?git@github\.com[:/])([\w-]+)\/([\w.-]+)(?:[/?#]|$)/i.exec(v);
    if(gh)return {tool:'https://github.com/'+gh[1]+'/'+gh[2].replace(/\.git$/i,'')};
    if(/^(?:https?:\/\/)?(?:www\.)?github\.com(?:[:/?#]|$)/i.test(v))return {error:W.github};
    if(/\.json(?:$|[?#])|\/\.well-known\/agent/i.test(v)){
      return /^https:\/\/[a-z0-9.-]+(?::443)?\/[^?#\\\s]+\.json$/i.test(v)?{agent:v,card:true}:{error:W.invalid}
    }
    if(/^(?:@[\w.-]+\/[\w.-]+(?:@[\w.^~-]+)?|[\w.-]+(?:@|==)[\w.^~-]+|[\w.-]+\/[\w.-]+(?:[:@][\w.-]+)?|(?:mcp-|[\w-]+-mcp(?:-|$))[\w-]*)$/i.test(v))return {tool:v};
    var web=/^(?:https?:\/\/)?((?:[a-z0-9-]+\.)+[a-z0-9-]+)(?::\d+)?(\/[^\s?#]*)?(?:[?#]\S*)?$/i.exec(v);
    if(web){
      if(web[2]&&web[2]!=='/')return {tool:v.split(/[?#]/)[0]};
      return {word:web[1].replace(/^www\./i,'').toLowerCase(),domain:true}
    }
    return {word:v.toLowerCase()}
  }

  function load(key){
    if(!indexes[key]){
      var path=key==='agents'?'agents/api/suggest.json':'mcp/api/index.json';
      indexes[key]=fetch(root+path).then(function(r){
        if(!r.ok)throw Error();
        return r.json()
      }).then(function(d){
        if(!Array.isArray(d[key]))throw Error();
        if(d[key].some(function(r){
          return !Array.isArray(r)||!r[0]||typeof r[0]!=='string'||(r[1]!=null&&typeof r[1]!=='string')
            ||(key==='agents'&&r.length!==2)
        }))throw Error();
        return d[key]
      }).catch(function(e){delete indexes[key];throw e})
    }
    return indexes[key]
  }

  function matches(rows,query,agents){
    var hits=[], word=query.word;
    rows.forEach(function(r){
      var id=r[0], name=agents?(r[1]||id):SF_short(r);
      var host=id.split('/')[0].toLowerCase();
      if(!agents&&query.domain)host=host.split('.').reverse().join('.');
      var aliases=!agents&&Array.isArray(r[6])?r[6]:[];
      var exact=aliases.includes(word)||name.toLowerCase()===word||(!agents&&id.toLowerCase()===word)||(agents&&host===word);
      var rank=agents?(id.toLowerCase().includes(word)||name.toLowerCase().includes(word)?1:-1):SF_rank(r,word);
      if(query.domain&&(host===word||host.endsWith('.'+word)||aliases.some(function(x){return x.endsWith('.'+word)})))rank=0;
      if(exact&&rank<0)rank=0;
      if(exact||rank>=0)hits.push({id:id,name:name,exact:exact,rank:rank,score:r[2]||0})
    });
    return hits.sort(function(a,b){return b.exact-a.exact||a.rank-b.rank||b.score-a.score})
  }

  function hide(){clearTimeout(tm);sug++;ul.hidden=true;ul.textContent=''}
  function noMatch(box,card){
    examples.hidden=false;
    var a=el('a',null,W.who+' →');
    a.href=root+'agents/'+(card?'?card='+encodeURIComponent(card):'')+'#who';
    box.appendChild(a)
  }
  function group(hits,agents){
    if(!hits.length)return;
    ul.appendChild(el('li','group',agents?W.agents:W.tools));
    hits.slice(0,3).forEach(function(hit){
      var li=el('li'),a=el('a');
      a.href=root+(agents?'agents/a/':'mcp/s/')+hit.id+'/';
      a.appendChild(el('b',null,hit.name));
      a.appendChild(el('small',null,hit.id));
      li.appendChild(a);
      if(!agents){
        var b=el('button','inline-check',W.enterButton);
        b.type='button';
        b.addEventListener('click',function(){choose(hit.name,hit.id)});
        li.appendChild(b)
      }
      ul.appendChild(li)
    })
  }
  function message(text){
    ul.textContent='';
    ul.hidden=false;
    return ul.appendChild(el('li','none',text))
  }
  function search(submit){
    hide();
    var v=q.value.trim(), mine=sug;
    if(composing||!v){if(submit)q.focus();return}
    var input=classify(v);
    if(input.error){message(input.error);return}
    if(submit&&selected&&selected.shown===v){check(selected.name);return}
    if(input.tool||input.agent){
      if(!submit){message(W.enter);return}
      if(input.agent)agentCheck(input);else check(input.tool);
      return
    }
    if(!/[\p{L}\p{N}].*[\p{L}\p{N}]/u.test(input.word)){
      if(submit)noMatch(message(W.none));
      return
    }
    var tools=[],agents=[],pending=2,failed=false;
    message(W.busy);
    function draw(){
      if(mine!==sug||q.value.trim()!==v)return;
      pending--;
      var all=tools.concat(agents), exact=all.filter(function(x){return x.exact});
      if(submit&&!pending&&!failed&&!(tools.length&&agents.length)&&exact.length===1){
        location.assign(root+(agents.length?'agents/a/':'mcp/s/')+exact[0].id+'/');
        return
      }
      ul.textContent='';
      group(tools,false);group(agents,true);
      if(pending||failed)ul.appendChild(el('li','none',failed?W.incomplete:W.busy));
      else if(!all.length){
        var empty=message(W.none);
        noMatch(empty);
        if(window.SF_fbNoMatch&&/^[\p{L}\p{N} ._-]+$/u.test(v))window.SF_fbNoMatch(v,empty)
      }
    }
    function fail(){failed=true;draw()}
    load('servers').then(function(rows){tools=matches(rows,input,false);draw()},fail);
    load('agents').then(function(rows){agents=matches(rows,input,true);draw()},fail)
  }

  function copy(s,b){var my=seq;function done(){if(my!==seq)return;b.textContent=W.copied;setTimeout(function(){b.textContent=W.copy},1800)}
    function old(){if(my!==seq)return;var t=el('textarea'),ok=false;t.value=s;t.setAttribute('readonly','');t.style.position='fixed';t.style.opacity='0';document.body.appendChild(t);t.select();try{ok=document.execCommand('copy')}catch(e){}t.remove();if(my!==seq)return;if(ok){done();return}  // an answer that was replaced meanwhile is left alone

      var m=out.querySelector('.vman')||out.appendChild(el('textarea','vman'));m.value=s;m.readOnly=true;m.setAttribute('aria-label',W.cfail);b.textContent=W.cfail;m.focus();m.select()}  // not copied: the text is shown, selected, to copy by hand
    if(navigator.clipboard)navigator.clipboard.writeText(s).then(done,old);else old()}
  function render(d){var lv=LEVELS.test(d.verdict_level)?d.verdict_level:'none',v=typeof d.verdict==='string'&&d.verdict?d.verdict:W.err,
      name=typeof d.name==='string'?d.name:'',page=typeof d.page==='string'&&/^https:\/\/synthfide\.com\//.test(d.page)?d.page:'';
    out.className='verdict '+lv;out.textContent='';out.appendChild(el('p','vt',v));
    if(name)out.appendChild(el('p','vn',name));
    if(lv==='pick'&&Array.isArray(d.candidates)){var c=el('div','vc');
      d.candidates.slice(0,3).forEach(function(x){if(!x||typeof x.name!=='string')return;var s=SF_short([x.name,typeof x.title==='string'?x.title:'']),b=el('button');b.type='button';
        b.appendChild(el('b',null,s));b.appendChild(el('small',null,x.name));b.addEventListener('click',function(){choose(s,x.name)});c.appendChild(b)});
      out.appendChild(c)}
    var row=el('div','va');
    if(page){var a=el('a',null,W.why+' →');a.href=page;row.appendChild(a)}
    if(lv!=='pick'){var b=el('button','vcopy',W.copy);b.type='button';b.addEventListener('click',function(){copy(W.src+v+(name?W.o+name+W.c:'')+(page?W.more+page:''),b)});row.appendChild(b)}
    if(lv==='none')noMatch(row);
    if(row.firstChild)out.appendChild(row)}
  function check(t){var my=++seq;asked=q.value.trim();hide();out.hidden=false;out.className='verdict wait';out.textContent='';out.appendChild(el('p','vt',W.busy));
    fetch('https://mcp.synthfide.com/check',{method:'POST',headers:{'content-type':'text/plain'},body:JSON.stringify({target:t,lang:lang,intent:'verify'})})
      .then(function(r){if(!r.ok)throw 0;return r.json()})
      .then(function(d){
        if(t.startsWith('https://github.com/')&&d&&d.matched_by&&d.matched_by!=='GitHub repository'){
          d={verdict_level:'none',verdict:W.none}
        }
        if(my===seq)render(d&&typeof d==='object'?d:{})},function(){if(my!==seq)return;out.className='verdict none';out.textContent='';out.appendChild(el('p','vt',W.err))})}

  function agentCheck(input){
    var my=++seq;
    asked=q.value.trim();
    hide();
    out.hidden=false;out.className='verdict wait';out.textContent=W.busy;
    fetch('https://mcp.synthfide.com/agent?agent='+encodeURIComponent(input.agent)+'&lang='+lang)
      .then(function(r){if(!r.ok)throw Error();return r.json()})
      .then(function(d){
        if(my!==seq)return;
        var id=d.agent&&d.agent.id;
        if(typeof id==='string'&&/^[a-z0-9.-]+(?:\/[\w.~_-]+)*$/i.test(id)&&!/(^|\/)\.\.?(\/|$)/.test(id)){
          location.assign(root+'agents/a/'+id+'/');
          return
        }
        if(d.agent!==null)throw Error();
        out.className='verdict none';out.textContent='';
        out.appendChild(el('p','vt',input.card?W.card:W.none));
        noMatch(out,input.card?input.agent:null)
      }).catch(function(){if(my===seq)out.textContent=W.err})
  }

  function choose(shown,name){selected={shown:shown,name:name};q.value=shown;examples.hidden=true;check(name)}
  function changed(e){
    selected=null;
    hide();
    examples.hidden=!!q.value.trim();
    if(asked!==null&&q.value.trim()!==asked){seq++;asked=null;out.hidden=true;out.textContent=''}
    if(!composing&&!e.isComposing)tm=setTimeout(function(){search(false)},120)
  }
  q.addEventListener('compositionstart',function(){composing=true;hide()});
  q.addEventListener('compositionend',function(){composing=false;changed({})});
  q.addEventListener('input',changed);
  f.addEventListener('submit',function(e){
    e.preventDefault();
    if(!composing&&!e.isComposing)search(true)
  });
  f.querySelectorAll('.qtry a[data-n]').forEach(function(a){
    a.addEventListener('click',function(e){
      if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||e.button)return;
      e.preventDefault();
      choose(a.dataset.n.startsWith('npx ')?a.dataset.n:a.textContent,a.dataset.n)
    })
  });
  // A link can prefill the box. Only user interaction starts loading lists.
  var pre=new URLSearchParams(location.search).get('q');
  if(pre){q.value=pre.slice(0,4097);examples.hidden=true;message(W.enter)}
  // Transfer a public query once, within this tab. Never store pasted command options or URL parameters.
  var stateKey='sf-home-query';
  document.querySelectorAll('.lang a[hreflang]').forEach(function(a){
    a.addEventListener('click',function(e){
      if(composing||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||e.button)return;
      var v=q.value.trim(), input=classify(v);
      if(!v||input.error)return;
      var safe=input.tool||input.agent||(input.domain?input.word:v);
      if(input.word&&!input.domain&&!/^[\p{L}\p{N} ._-]+$/u.test(v))return;
      try{sessionStorage.setItem(stateKey,JSON.stringify({value:safe,pick:selected&&selected.name,
        checked:asked===v&&!!input.tool,time:Date.now()}))}catch(err){}
    })
  });
  try{
    var state=JSON.parse(sessionStorage.getItem(stateKey));
    sessionStorage.removeItem(stateKey);
    if(!pre&&state&&Date.now()-state.time<30000&&typeof state.value==='string'&&!classify(state.value).error){
      q.value=state.value;examples.hidden=true;
      if(state.pick&&typeof state.pick==='string'&&!sensitive(state.pick))choose(state.value,state.pick);
      else if(state.checked&&classify(state.value).tool)search(true);
      else message(W.enter)
    }
  }catch(err){}
  document.addEventListener('click',function(e){if(!e.target.closest('.hsearch, [data-set-lang]'))hide()});
  q.addEventListener('keydown',function(e){if(e.key==='Escape')hide()})
})();

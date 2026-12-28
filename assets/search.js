// Match names locally. Send tool input in the POST body for the service to parse.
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
  var legacy=!q&&document.getElementById('q');
  if(legacy){
    if(!legacy.form)return;
    q=legacy;f=q.form;ul=document.getElementById('results');out=document.getElementById('qs');
    examples=document.querySelector('.qtry')||document.createElement('div');
    f.dataset.root='../';
    q.dataset.en=q.dataset.zh=q.placeholder;
    f.classList.add('hsearch');
    ul.classList.add('hsug');
    f.appendChild(ul);
    ul.hidden=true
  }
  if(!f||!q||!ul||!out||!window.fetch||q.dataset.searchReady)return;
  q.disabled=false;
  f.querySelectorAll('button[type="submit"]').forEach(function(b){b.disabled=false});
  var tm,root=f.dataset.root,only=f.dataset.only==='agents',lang,W,seq=0,sug=0,asked=null,selected=null,composing=false;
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
      kind:tr("What would you like to check?","你想查什么？"),
      tool:tr("Tool","工具"),agent:tr("AI agent card","智能体名片"),
      busy:tr("Checking…","正在查…"),err:tr("Could not check right now. Please try again later.","暂时查不了，请稍后再试。"),
      incomplete:tr("One list could not load. Type again to retry.","有一份名单暂时无法加载，请重新输入。"),
      enter:legacy?tr("Press Enter to check.","按回车查询。"):tr("Press Enter or tap Check.","按回车或点“查询”。"),
      none:tr("No match yet. Try a full name, website or install command.","暂时没找到。可以试试完整名称、官网地址或安装命令。"),
      card:tr("No public profile found for this card.","暂时没找到这张名片的公开档案。"),
      number:tr("Their ID","对方的编号"),record:tr("See its record ›","看它的记录 ›"),
      whole:tr("Paste the whole ID. The shortened one is not enough to find it.","请粘贴完整的编号，缩写查不到。"),
      noAgent:tr("No match yet. Try their website or their whole ID.","暂时没找到。可以试试对方的网址或完整编号。"),
      invalid:tr("Check the code or paste the full https card address without extra parameters.","请核对查询码，或粘贴不带额外参数的完整 https 名片地址。"),
      secret:tr("Remove any passwords, keys or tokens before checking. Your input stayed in this browser.","请先删掉密码、密钥或令牌再查。输入内容未发出。"),
      why:tr("See why","看依据"),copy:tr("Copy for your AI","复制给你的 AI"),copied:tr("Copied","已复制"),
      cfail:tr("Copy this text","请手动复制这段话"),src:tr("Synthfide check: ","Synthfide 查询："),
      more:tr(" Details: "," 详情："),o:tr(" (","（"),c:tr(")","）"),
      tiers:{diamond:tr("Diamond · Galaxy","钻石 · 银河"),platinum:tr("Platinum · Nebula","铂金 · 星云"),gold:tr("Gold · Sun","黄金 · 太阳"),silver:tr("Silver · Moon","白银 · 月亮"),bronze:tr("Bronze · Meteor","青铜 · 陨石"),starter:tr("Starter · Stardust","起步 · 星尘")},
      pts:tr(" points"," 分")
    }
  }
  language();
  // The directory sets the page language on the button. Read it as the click bubbles up.
  document.addEventListener('click',function(e){
    if(!e.target.closest('[data-set-lang]')){
      if(!e.target.closest('.hsearch'))hide();
      return
    }
    var previous=lang;
    language();
    if(previous===lang)return;
    if(asked!==null)send(asked);
    else if(!ul.hidden){
      var current=classify(q.value.trim());
      if(indexes.servers||indexes.agents||current.both)search(false);
      else message(current.error||W.enter)
    }
  });

  function el(tag,cls,txt){
    var e=document.createElement(tag);
    if(cls)e.className=cls;
    if(txt!=null)e.textContent=txt;
    return e
  }

  // Match explicit formats only. Length limits apply to the value after a known prefix.
  var credentials=[
    /\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}/,
    /\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{10,}/,
    /\b(?:glpat|glptt|gldt)-[A-Za-z0-9_-]{20,}/,
    /\b(?:npm|hf|dop_v1|shpat|shpss)_[A-Za-z0-9]{20,}/,
    /sf(?:ro|k|r|s|a|n)_[A-Za-z0-9_-]{20,}/, // our own; also right behind a short option
    /\bgh[pousr]_[A-Za-z0-9]{20,}/,
    /\bgithub_pat_[A-Za-z0-9_]{20,}/,
    /\bxox[abprs]-[A-Za-z0-9-]{10,}/,
    /\bAKIA[0-9A-Z]{16}\b/,
    /\bAIza[0-9A-Za-z_-]{30,}/,
    /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}/,
    /\b0x[0-9a-fA-F]{64}\b/,
    /\/\/[^\s/:@?#]*:[^\s/@?#]+@[^\s/]+/, // the name before the colon may be empty: redis://:secret@host
    /(?:^|[\s=])[^\s/:@?#]+:[^\s/@?#]+@[\w.-]+\.[a-z]{2,}\b/i,
    /\b(?:authorization:\s*(?:basic\s+)?|bearer\s+)["']?[^\s"']{12,}/i
  ];
  // The names of private values, the same in every way of writing them: name=value, "--name" value, name: value.
  var secretName='(?:password|passwd|passphrase|pass|pwd|pat|token|secret|(?:api|access|private|secret)[_-]?key)';
  credentials.push(
    new RegExp('(?:^|[^a-z0-9])'+secretName+'["\'\x60]?=(?:"[^"]|\'[^\']|\x60[^\x60]|[^\\s"\'\x60&])','i'),
    // An option and its value with a space between them. The next option, or nothing, is no value.
    new RegExp('(?:^|[\\s"\'\x60])--?(?:[a-z0-9]+[_-])*'+secretName+'["\'\x60]?\\s+(?:"[^"]|\'[^\']|\x60[^\x60]|[^\\s"\'\x60-])','i'),
    // A header or a JSON field.
    new RegExp(secretName+'(?:["\']\\s*:\\s*["\']?|:\\s+["\']?)[^\\s"\'{}]','i')
  );
  function sensitive(v){
    return credentials.some(function(pattern){return pattern.test(v)})
  }

  // Same secret hosts and path rules as reach.ts. Inspect the raw path before any URL normalization.
  function webhook(host,path){
    if(/^(hooks\.slack\.com|hooks\.zapier\.com)$|(^|\.)webhook\.office\.com$/.test(host))return true;
    if(/^(discord\.com|discordapp\.com|ptb\.discord\.com|canary\.discord\.com)$/.test(host)&&/^\/api\/(v\d+\/)?webhooks\//i.test(path))return true;
    return false
  }
  var cardPath=/\.json\/*(?:$|[?#])|\/(?:\.well-known\/agent(?:-card)?|agent-card)\/*(?:$|[?#])/i;
  var tracking=/\?utm(?:_\w+)?=[\w.-]+(?:&utm_\w+=[\w.-]+)*$/i;
  function privateAddress(v){
    if(!cardPath.test(v))v=v.replace(tracking,'');
    var parts=/^(?:https?:\/\/)?([^/?#\s]+)(.*)$/is.exec(v);
    if(!parts)return true;
    var host=parts[1].split(/[^a-z0-9.-]/i,1)[0].toLowerCase().replace(/\.$/,''),path=parts[2]||'/';
    var project=/^https?:\/\/(?:www\.)?github\.com(?::443)?\/[a-z0-9][a-z0-9-]{0,38}\/[\w.-]{1,100}(?=[/?#]|$)/i.exec(v);
    // Only a repository root can carry a public tab or a plain section anchor.
    if(project&&/^\/?(?:\?tab=[\w.-]+)?(?:#[\w.-]+)?$/.test(v.slice(project[0].length))){
      path=path.split(/[?#]/,1)[0]
    }
    if(Array.from(v).length>512||/[?#%\\]/.test(path)||parts[1].includes('@'))return true;
    if(webhook(host,path))return true;
    // A namespace/name pair may be a tool identifier, even with a long name.
    if(!/^https?:\/\//i.test(v)&&/^\/[\w.-]+$/.test(path))return false;
    return path.split('/').some(function(seg,i){
      var identifier=project&&i<=2;
      return (!identifier&&(Array.from(seg).length>24||/[a-z0-9]{16}/i.test(seg)))||/[;=]/.test(seg)
        ||/(?:^|[^a-z0-9])(?:tokens?|secrets?|keys?|apikey|sig|signature|auth|jwt|hooks?|webhooks?|password|passwd|credentials?)(?:$|[^a-z0-9])/i.test(seg)
        ||!identifier&&(seg.match(/[a-z0-9]{12,}/ig)||[]).some(function(run){return /\d/.test(run)&&/[a-z]/i.test(run)})
    })
  }

  function toolAddress(v){
    return /^(www\.)?github\.com\//i.test(v)?'https://'+v:v
  }

  // Only the beginning of this value can introduce a wrapper. An earlier
  // matching close leaves any trailing punctuation in the URL itself.
  var delimiters={"(":")","[":"]","{":"}",'"':'"',"'":"'","\x60":"\x60"};
  function argumentValues(part){
    var value=part.replace(/^[\w.-]+=/,'');
    // Read complete JSON string items locally. After a space in a previous
    // item, keep its tail for inspection too. Never split inside a URL.
    var array=/^(?:['"`]?\[|([^"]*)",)(".*")\]['"`]?$/i.exec(value);
    if(array&&!/https?:\/\//i.test(array[1])){
      try{
        var list=JSON.parse('['+array[2]+']');
        if(list.every(function(item){return typeof item==='string'})){
          if(array[1])list.unshift(array[1]);
          return list
        }
      }catch(e){} // A bracketed list need not be JSON.
    }
    while(value.length>1){
      var open=value[0],close=delimiters[open],end=value.length-1;
      if(!close||value[end]!==close)break;
      if(open===close){
        if(value.indexOf(close,1)!==end)break
      }else{
        var depth=1;
        for(var i=1;i<end&&depth;i++){
          if(value[i]===open)depth++;
          if(value[i]===close)depth--
        }
        if(depth!==1)break
      }
      value=value.slice(1,-1)
    }
    return [value]
  }

  function privateArgument(v){
    // Only check whole webhook hosts in bare names, including scheme-relative URLs.
    var hosts=/(?:^|[:=,"'`(\[{])(?:\/\/)?((?:[a-z0-9-]+\.)+[a-z0-9-]+\.?)(?::\d*)?(?=\/|,|$|["'`]$)/ig;
    for(var part of v.split(/\s+/))for(var value of argumentValues(part)){
      for(var m of value.matchAll(hosts)){
        if(webhook(m[1].toLowerCase().replace(/\.$/,''),value.slice(m.index+m[0].length)))return true
      }
      // Only a comma immediately before another scheme separates URLs.
      for(var hit of value.matchAll(/https?:\/\/[^\s<>]+/ig)){
        for(var address of hit[0].split(/,?(?=https?:\/\/)/i)){
          if(privateAddress(address))return true
        }
      }
    }
    return false
  }

  // Same public website fields as the records form.
function publicSite(s) {
  if (typeof s !== "string" || s.length > 500 || /did:|[\s\\@?#%]/i.test(s)) return false;
  const m = /^(?:https:\/\/)?([a-z0-9.-]+)(?::443)?(\/[a-z0-9._~+/-]*)?$/i.exec(s);
  if (!m || m[1].length > 253 || /(^|\.)(localhost|local|internal|lan|home|invalid|test|onion|arpa)$/i.test(m[1])) return false;
  const paths = ["", "/", "/.well-known/agent-card.json", "/.well-known/agent.json",
    "/agent-card.json", "/agent.json", "/agent-card", "/card.json", "/a2a/card.json", "/mcp"];
  if (!paths.includes(m[2] || "")) return false;
  if (/^(?:hooks\.slack\.com|hooks\.zapier\.com|(?:.+\.)?webhook\.office\.com)$/i.test(m[1])) return false;
  const parts = m[1].split(".");
  return parts.length >= 2 && /^[a-z]/i.test(parts.at(-1)) &&
    parts.every(x => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i.test(x));
}
  function classify(v){
    // A public agent number, as given or without its did:key: prefix. It only opens its record on this site.
    var number=/^(?:did:key:)?(z6Mk[1-9A-HJ-NP-Za-km-z]{44})$/.exec(v);
    if(number)return {number:number[1]};
    if(/^(?:did:key:)?z6Mk[1-9A-HJ-NP-Za-km-z]{0,43}(?:(?:…|·{2,}|\.{2,})[1-9A-HJ-NP-Za-km-z]{0,43})?$/.test(v))return {error:W.whole};
    if(/did:/i.test(v)||sensitive(v))return {error:W.secret};
    if(/^synthfide:/i.test(v))return /^synthfide:[0-9a-f]{16}$/i.test(v)?{agent:v.toLowerCase()}:{error:W.invalid};

    if(privateArgument(v))return {error:W.secret};
    // A whole address may be an agent card. Keep the original text for tool lookups.
    var url=/^https?:\/\//i.test(v);
    if(!url&&/^(?:\/\/|https?:)/i.test(v))return {error:W.secret};
    if(!url&&!/^(?:[a-z0-9-]+\.)+[a-z0-9-]+\.?(?:[:/?#%\\]|$)/i.test(v)){
      // Only route commands and identifiers. Arguments belong to /check.
      if(/^(?:npx|bunx|pnpx|npm|pnpm|yarn|uvx?|pipx?|pip3|docker|podman)\s/i.test(v)
          ||/[\/@=]/.test(v)||/^(?:mcp-|[\w-]+-mcp(?:-|$))/i.test(v))return {tool:v};
      return {word:v.toLowerCase()}
    }
    var card=cardPath.test(v);
    var target=toolAddress(v);
    if(privateAddress(target))return {error:W.secret};
    if(/^(?:https?:\/\/)?(?:www\.)?github\.com(?:[:/?#]|$)/i.test(v))return {tool:target};
    var clean=v.replace(tracking,'');
    var web=/^(?:https?:\/\/)?((?:[a-z0-9-]+\.)+[a-z0-9-]+\.?)(?::(\d*))?(\/[^\s?#\\]*)?$/i.exec(clean);
    if(!web)return {error:W.secret};
    var canBeCard=/^https:\/\//i.test(v)&&(!web[2]||+web[2]===443)
      &&/^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?\.?$/i.test(web[1]);
    // The card service treats path case and trailing slashes as significant.
    var address=canBeCard?'https://'+web[1].toLowerCase().replace(/\.$/,'')+(web[3]||''):null;
    var registry=!url&&/^(?:com|io|org|net|dev|ai|app|co)\.[a-z0-9.-]+\/[\w.-]+$/i.test(v);
    if(registry)return {tool:v};
    if(/^\/(?:api|sse)\/?$/i.test(web[3]))return publicSite(web[1])?{tool:v}:{error:W.secret};
    if(web[3]&&web[3]!=="/"&&!publicSite(address||clean))return {error:W.secret};
    if(clean!==v)return {tool:v};
    if(card&&url)return address?{agent:address,card:true}:{error:W.invalid};
    if(!web[3]||web[3]==='/')return {word:web[1].replace(/\.$/,'').toLowerCase(),domain:true};
    if(address)return {both:true,tool:v,agent:address,card:true};
    return {tool:v}
  }

  function queryFor(input,kind){
    if(input.agent&&kind!=='tool')return {value:input.agent,kind:'agent',card:!!input.card};
    return {value:input.tool,kind:'tool'}
  }
  function send(query){
    asked=query;
    if(query.kind==='agent')agentCheck(query);
    else check(query.value)
  }

  function load(key){
    if(!indexes[key]){
      var path=key==='agents'?'agents/api/suggest.json':'mcp/api/index.json';
      indexes[key]=fetch(root+path).then(function(r){
        if(key==='agents'&&r.status===404)return undefined;
        if(!r.ok)throw Error();
        return r.json()
      }).then(function(d){
        if(key==='agents'&&d===undefined)return null;
        if(!d||!Array.isArray(d[key]))throw Error();
        var hasAliases=Array.isArray(d.fields)&&d.fields[6]==='aliases';
        if(d[key].some(function(r){
          return !Array.isArray(r)||!r[0]||typeof r[0]!=='string'||(r[1]!=null&&typeof r[1]!=='string')
            ||(key==='agents'&&r.length!==2)
            ||(key==='servers'&&(r.length>6||hasAliases)&&(!Array.isArray(r[6])||r[6].some(function(x){return typeof x!=='string'})))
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
      var ns=id.split('/')[0].toLowerCase(),parts=ns.split('.');
      var brand=parts[ns.startsWith('io.github.')?2:1];
      var host=agents||!query.domain?ns:parts.reverse().join('.');
      var aliases=!agents&&Array.isArray(r[6])?r[6]:[];
      var rank=agents?(id.toLowerCase().includes(word)||name.toLowerCase().includes(word)?1:-1):SF_rank(r,word);
      // Names on cards, tool titles and aliases are search hints, never proof of ownership.
      var exact=agents?query.domain&&host===word:
        id.toLowerCase()===word||(r[5]!==false&&(query.domain?host===word:brand===word));
      var claimed=aliases.includes(word)||name.toLowerCase()===word;
      if(query.domain){
        var bare=word.replace(/^www\./,'');
        function related(x){return x===bare||x.endsWith('.'+bare)}
        if(related(host)||aliases.some(related))rank=0;
        claimed=claimed||aliases.includes(bare)
      }
      if(claimed&&rank<0)rank=1;
      if(exact||rank>=0)hits.push({id:id,name:name,exact:!!exact,claimed:claimed,rank:rank,score:r[2]||0})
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
    if(submit&&selected&&selected.shown===v){send(selected.query);return}
    var input=classify(v);
    if(input.error){message(input.error);return}
    if(input.number){
      var page=root+'records/?lang='+document.documentElement.lang+'#did:key:'+input.number;
      if(submit){location.assign(page);return}
      ul.textContent='';ul.hidden=false;
      ul.appendChild(el('li','group',W.number));
      var item=ul.appendChild(el('li')),open=item.appendChild(el('a'));
      open.href=page;
      open.appendChild(el('b',null,input.number.slice(0,8)+'···'+input.number.slice(-4)));
      open.appendChild(el('small',null,W.record));
      return
    }
    if(input.both&&only)input={agent:input.agent,card:true};
    // On the page for checking another agent, a website means the agent there, never a tool. GitHub addresses and listed tool names stay tools.
    if(only&&input.tool&&(/^[^\s\/]*[^\x00-\x7f][^\s\/]*\.[^\s\/]+\//.test(v)||/^https?:\/\//i.test(v)||/^(?:[a-z0-9-]+\.)+[a-z0-9-]+\.?[:/?#]/i.test(v))
        &&!/^(?:https?:\/\/)?(?:www\.)?github\.com(?:[:/?#]|$)/i.test(v)&&!/^(?:com|io|org|net|dev|ai|app|co)\.[a-z0-9.-]+\/[\w.-]+$/i.test(v)){
      var site=/^(?:https?:\/\/)?((?:[a-z0-9-]+\.)+[a-z0-9-]+)\.?\/?(?:[?#]|$)/i.exec(v);
      if(!site||!publicSite(site[1])){message(W.noAgent);return}
      input={word:site[1].toLowerCase(),domain:true}
    }
    if(input.both){
      function run(kind){send(queryFor(input,kind))}
      if(submit&&asked&&queryFor(input,asked.kind).value===asked.value){send(asked);return}
      var row=message(W.kind);
      function option(label,run){
        var b=el('button','inline-check',label);
        b.type='button';
        b.addEventListener('click',function(){if(mine===sug&&q.value.trim()===v)run()});
        row.appendChild(b)
      }
      option(W.tool,function(){run('tool')});
      option(W.agent,function(){run('agent')});
      return
    }
    if(input.tool||input.agent){
      if(!submit){message(W.enter);return}
      send(queryFor(input));
      return
    }
    if(!/[\p{L}\p{N}].*[\p{L}\p{N}]/u.test(input.word)){
      if(submit&&v.length>=2)send({value:v,kind:'tool'});
      else if(submit)noMatch(message(W.none));
      return
    }
    var tools=[],agents=[],pending=2,listError=false,missing=false;
    message(W.busy);
    function draw(){
      if(mine!==sug||q.value.trim()!==v)return;
      pending--;
      // On the page for checking another agent, tools show only when no agent matches a name, and never for a website.
      var found=only&&(input.domain||pending||agents.length)?[]:tools;
      var all=found.concat(agents), exact=all.filter(function(x){return x.exact});
      var conflict=found.some(function(hit){return hit.claimed&&!hit.exact});
      if(submit&&!pending&&!listError&&!missing&&!conflict&&!(found.length&&agents.length)&&exact.length===1){
        location.assign(root+(agents.length?'agents/a/':'mcp/s/')+exact[0].id+'/');
        return
      }
      ul.textContent='';
      group(found,false);group(agents,true);
      if(pending||listError)ul.appendChild(el('li','none',listError?W.incomplete:W.busy));
      else if(!all.length&&!missing){
        // The service can resolve identifiers absent from both suggestion lists.
        if(submit&&!only){send({value:v,kind:'tool'});return}
        if(submit&&input.domain&&(publicSite(v)||publicSite(input.word))){send({value:publicSite(v)?v:input.word,kind:'agent'});return}
        var empty=message(only?W.noAgent:W.none);
        noMatch(empty);
        if(window.SF_fbNoMatch&&/^[\w.-]+$/.test(v))window.SF_fbNoMatch(v,empty)
      }
      else if(!all.length){ul.hidden=true;examples.hidden=false}
    }
    function collect(key){
      var request=load(key);
      request.then(function(rows){
        if(rows===null){missing=true;return}
        if(key==='agents')agents=matches(rows,input,true);
        else tools=matches(rows,input,false)
      }).catch(function(){
        if(indexes[key]===request)delete indexes[key];
        listError=true
      }).then(draw)
    }
    collect('servers');collect('agents')
  }

  function copy(s,b){var my=seq;function done(){if(my!==seq)return;b.textContent=W.copied;setTimeout(function(){b.textContent=W.copy},1800)}
    function old(){if(my!==seq)return;var t=el('textarea'),ok=false;t.value=s;t.setAttribute('readonly','');t.style.position='fixed';t.style.opacity='0';document.body.appendChild(t);t.select();try{ok=document.execCommand('copy')}catch(e){}t.remove();if(my!==seq)return;if(ok){done();return}  // an answer that was replaced meanwhile is left alone

      var m=out.querySelector('.vman')||out.appendChild(el('textarea','vman'));m.value=s;m.readOnly=true;m.setAttribute('aria-label',W.cfail);b.textContent=W.cfail;m.focus();m.select()}  // not copied: the text is shown, selected, to copy by hand
    if(navigator.clipboard)navigator.clipboard.writeText(s).then(done,old);else old()}
  function render(d){var lv=LEVELS.test(d.verdict_level)?d.verdict_level:'none',v=typeof d.verdict==='string'&&d.verdict?d.verdict:W.err,
      name=typeof d.name==='string'?d.name:'',page=typeof d.page==='string'&&/^https:\/\/synthfide\.com\//.test(d.page)?d.page:'';
    out.className='verdict '+lv;out.textContent='';out.appendChild(el('p','vt',v));
    if((d.trial===null||!(d.score>=90))&&typeof d.trial_note==='string'&&d.trial_note)out.appendChild(el('p','vn',d.trial_note));
    if(name)out.appendChild(el('p','vn',name));
    if(typeof d.tier==='string'&&Object.prototype.hasOwnProperty.call(W.tiers,d.tier)&&typeof d.score==='number'&&isFinite(d.score)){  // the tool's medal beside the answer
      var t=el('p','vtier'),m=el('img');m.src='/mcp/medals/'+d.tier+'.webp';m.alt='';m.width=56;m.height=40;t.appendChild(m);
      t.appendChild(el('span',null,W.tiers[d.tier]+' · '+Math.round(d.score)+W.pts));out.appendChild(t)}
    if(lv==='pick'&&Array.isArray(d.candidates)){var c=el('div','vc');
      d.candidates.slice(0,3).forEach(function(x){if(!x||typeof x.name!=='string')return;var s=SF_short([x.name,typeof x.title==='string'?x.title:'']),b=el('button');b.type='button';
        b.appendChild(el('b',null,s));b.appendChild(el('small',null,x.name));b.addEventListener('click',function(){choose(s,x.name)});c.appendChild(b)});
      out.appendChild(c)}
    var row=el('div','va');
    if(page){var a=el('a',null,W.why+' →');a.href=page;row.appendChild(a)}
    if(lv!=='pick'){
      var b=el('button','vcopy',W.copy),link=page;
      if(page.startsWith('https://synthfide.com/mcp/s/')){
        var u=new URL(page);u.searchParams.set('from','share');link=u.href
      }
      b.type='button';b.addEventListener('click',function(){copy(W.src+v+(name?W.o+name+W.c:'')+(link?W.more+link:''),b)});row.appendChild(b)
    }
    if(lv==='none')noMatch(row);
    if(row.firstChild)out.appendChild(row)}
  function check(t){
    var my=++seq;hide();out.hidden=false;out.className='verdict wait';out.textContent='';out.appendChild(el('p','vt',W.busy));
    fetch('https://mcp.synthfide.com/check',{method:'POST',headers:{'content-type':'text/plain'},body:JSON.stringify({target:t,lang:lang,intent:'verify'})})
      .then(function(r){if(!r.ok)throw 0;return r.json()})
      .then(function(d){if(my===seq)render(d&&typeof d==='object'?d:{})},function(){if(my!==seq)return;out.className='verdict none';out.textContent='';out.appendChild(el('p','vt',W.err))})}

  function agentCheck(query){
    if(!/^synthfide:[0-9a-f]{16}$/i.test(query.value)&&!publicSite(query.value)){
      hide();out.hidden=false;out.className='verdict none';out.textContent=W.secret;return
    }
    var my=++seq;
    hide();
    out.hidden=false;out.className='verdict wait';out.textContent=W.busy;
    fetch('https://mcp.synthfide.com/agent?agent='+encodeURIComponent(query.value)+'&lang='+lang)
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
        out.appendChild(el('p','vt',query.card?W.card:only?W.noAgent:W.none));
        noMatch(out,query.card?query.value:null)
      }).catch(function(){if(my===seq)out.textContent=W.err})
  }

  function choose(shown,name){
    if(sensitive(name)){message(W.secret);return}
    var query={value:name,kind:'tool'};
    selected={shown:shown,query:query};q.value=shown;examples.hidden=true;send(query)
  }
  function changed(e){
    var value=q.value.trim();
    if(asked&&(selected?selected.shown===value:asked.value===value))return;
    selected=null;
    hide();
    examples.hidden=!!value;
    if(asked!==null){seq++;asked=null;out.hidden=true;out.textContent=''}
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
  var params=new URLSearchParams(location.search),pre=params.get('q');
  if(params.has('q')){
    params.delete('q');
    try{history.replaceState(history.state,'',location.pathname+(params.size?'?'+params:'')+location.hash)}catch(err){}
  }
  if(pre&&(!legacy||!q.value)){
    var initial=pre.trim(), parsed=classify(initial);
    q.value=parsed.error?'':initial;
    examples.hidden=true;message(parsed.error||W.enter)
  }
  if(legacy&&q.value&&!pre)search(false);
  q.addEventListener('keydown',function(e){if(e.key==='Escape')hide()});
  q.dataset.searchReady='1'
})();

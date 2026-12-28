import { validFields } from "./query-fields.js";
(() => {
  "use strict";
  const el = id => document.getElementById(id);
  let zh = /^zh/i.test(new URLSearchParams(location.search).get("lang") || document.documentElement.lang || navigator.language);
  let revision = 0, requested = false, snapshot;
  const t = (en, cn) => zh ? cn : en;
  const form = el("check"), output = el("results");
  function reset() {
    revision++;
    snapshot = undefined;
    requested = false;
    output.hidden = true;
    output.replaceChildren();
    el("progress").textContent = "";
    el("payment").hidden = el("action").value !== "pay";
  }
  function labels() {
    document.documentElement.lang = t("en","zh-CN");
    const words = {
      language: t("中文","English"), title: t("Check an agent’s cooperation records","查智能体的合作记录"),
      lead: t("Enter the other agent’s number. You need no number of your own.","填对方的编号就能查，你自己无需编号。"),
      numberLabel: t("Other agent’s public number","对方的公开编号"), siteLabel:t("Website or card you know (optional)","你已知的网站或名片地址（可选）"),
      proofLabel:t("What happened when you checked this connection?","这条连接的确认情况"),
      unchecked:t("Could not confirm or have not checked","无法确认或尚未确认"),signed:t("Only saw a signed reply","只看到签名答复"),
      failed:t("Confirmation failed","确认失败"),
      actionLabel:t("What will you do next?","接下来要做什么？"), connect:t("Connect","连接"),share:t("Share data","发资料"),pay:t("Pay","付款"),
      payeeLabel:t("Payment address","收款地址"),networkLabel:t("Payment network","付款网络"),
      search:t("Check now","立即查询"),privacy:t("Privacy","隐私说明"),
      note:t("These are statements signed by both sides. Synthfide has not verified that the work took place. Different numbers may belong to one person. Past results do not guarantee the next one. After more than three days without a successful check, the number holder must sign again. Unchanged public content cannot tell us if a website changed hands.",
        "这些是双方签名的声明，Synthfide 没有核实合作真实发生。不同编号可能属于同一个人。历史不保证下一次。超过三天未能核对网站，编号持有人须重新签名。公开内容完全相同时，仅凭这些内容无法识别网站是否换了主人。"),
      agentHeading:t("Instructions for your agent","给智能体的说明"),
      stepsLabel:t("See the steps included when you copy","查看复制时附带的执行步骤"),
      steps:t("Use check_agent with their number as agent. If you know their public website or card address, put it in website. Set action to connect, share_data or pay. Before paying, put the actual payment address in expected_payee and the payment network in network. If either is missing, stop and ask me. If confirmation fails, set confirmation to failed and stop.",
        "调用 check_agent，agent 填对方编号。已知对方的公开网站或名片地址时，填入 website。连接、发资料、付款的 action 分别填 connect、share_data、pay。付款前，expected_payee 填实际收款地址，network 填付款网络。缺少任何一项，先停下来问我。确认失败时将 confirmation 填为 failed 并停止。"),
      prompt:t("Check their number with Synthfide before connecting, sending files or paying. Check again when the action changes. Ask me if you cannot confirm the connection. Stop on failure, conflicting details or a disabled number. Only pay a verified address. When checking a number, tell only me the result. Skip reporting to Synthfide and do not run another check to send a report. For setup, only prepare installation and use instructions. I will create the number, set both passwords and save the stop file separately in a trusted environment you cannot see or control. If you control the same terminal, the tool cannot tell who entered the answers.",
        "连接、发资料或付款前，请用 Synthfide 查对方编号。每次改变操作重新查。无法确认连接先问我，确认失败、信息冲突或编号停用就停下。只向核实过的地址付款。查编号的结果只告诉我，跳过向 Synthfide 上报的步骤，也不要为了上报再查一次。以下可选，等我说要再做。你只准备安装和操作说明。我会在你无法查看或控制的独立可信环境中亲自创建编号、设置两个密码并另存停用凭据。若你控制同一终端，工具无法分辨是谁输入的。"),
      copy:t("Copy for my agent","复制给我的智能体"),copied:""
    };
    for (const [id,text] of Object.entries(words)) el(id).textContent = text;
    el("privacy").href = "/privacy/?lang="+document.documentElement.lang;
  }
  function add(parent,tag,text="") {
    const node = document.createElement(tag);
    node.textContent = text;
    parent.append(node);
    return node;
  }
  const outcomes = () => ({accepted:t("Accepted","已验收"),rejected:t("Not accepted","未通过验收"),not_delivered:t("Not delivered","未交付"),
    disagree:t("Different accounts","说法不同"),pending:t("No result yet","尚无结果")});
  const percent = n => n == null ? "—" : (100*n).toLocaleString(document.documentElement.lang,{maximumFractionDigits:2})+"%";
  function show(data) {
    // No website was given, so nothing speaks against the number. Data and payments still ask the owner first.
    const plain = data.action === "connect" && data.status === "review" && data.reasons?.includes("NO_WEBSITE") && data.records?.identity && !data.records.identity.stopped_at &&
      data.reasons.every(k => ["NO_WEBSITE","UNLINKED","UNCONFIRMED"].includes(k));
    add(output,"h2",plain ? t("This number is active.","这个编号正在使用。") : data.next);
    for (const why of data.explanation) add(output,"p",why);
    const r = data.records;
    if (!r) return;
    const disagree = data.reasons?.includes("NUMBER_DISAGREEMENT") || r.site_conflict;
    const other = data.association === "other_number" || data.reasons?.includes("OTHER_NUMBER") ||
      (r.site?.declared && r.site.declared !== el("number").value);
    if (disagree || other) {
      if (!data.reasons?.includes("NUMBER_DISAGREEMENT") && !data.reasons?.includes("OTHER_NUMBER")) {
        add(output,"p",disagree || r.site?.declared === el("number").value
          ? t("The website records show different numbers. Stop and check with the owner.","网站记录中的编号不同。请停下来，向主人核对。")
          : t("The website record shows a different number. Stop and check with the owner.","网站记录中的编号与填写的不同。请停下来，向主人核对。"));
      }
    } else if (!data.evidence?.conflict) {
      if (data.association === "website_only") add(output,"p",t("The website listed this number. The link is unconfirmed.","网站曾列出这个编号，当前关联尚未确认。"));
      if (data.association === "verified") add(output,"p",t("Both sides confirmed this link.","网站与编号持有人均已确认关联。"));
    }
    if (r.older_periods) add(output,"p",t("Only the latest 20 links are shown.","仅显示最近 20 次网站关联。"));
    for (const period of r.periods || []) add(output,"p",t("Confirmed link from ","核实过的关联开始于 ")+period.started_at+
      (period.ended_at ? t(" until ","，结束于 ")+period.ended_at : ""));
    if (data.empty) add(output,"h3",data.empty);
    const list = add(output,"dl");
    function row(name,value) { add(list,"dt",name); add(list,"dd",value); }
    row(t("First seen","首次出现"),r.identity?.first_at || "—");
    if (r.identity?.stopped_at) row(t("Disabled","停用时间"),r.identity.stopped_at);
    row(t("Cooperations","双方确认的合作次数"),r.total);
    row(t("Partner numbers (may belong to one person)","合作身份数（可能属于同一个人）"),r.partners);
    for (const [key,name] of Object.entries(outcomes())) row(name,r.results[key]);
    if (r.earlier_numbers) row(t("Earlier numbers this owner stopped (not accepted / not delivered / disputed results)","这位主人停用过的编号数（其中未通过 / 未交付 / 说法不同）"),
      [r.earlier_numbers.stopped,r.earlier_numbers.rejected+" / "+r.earlier_numbers.not_delivered+" / "+r.earlier_numbers.disagree].join(" · "));
    row(t("Largest share with one partner","最大单一合作方占比"),percent(r.largest_share));
    row(t("Partners first seen under 30 days ago","首次出现不到 30 天的合作方占比"),percent(r.under_30d_share));
    row(t("Most new records in one week / all new records in 90 days","单周最多新增记录 / 近 90 天全部新增"),r.most_in_one_week+" / "+r.recent_90d);
    row(t("Partners with records only with this number","全部记录都只与它有关的合作身份数"),r.exclusive_partners);
    if (r.statements.length) {
      const d = add(output,"details");
      add(d,"summary",t("See signed changes to this number","查看编号的签名声明"));
      add(d,"pre",JSON.stringify(r.statements,null,2));
    }
  }
  async function search(offset=0,statementOffset=0) {
    const paging = offset || statementOffset;
    if (!paging) reset();
    requested = true;
    const token = ++revision;
    const action = el("action").value;
    const params = {agent:el("number").value,action,lang:t("en","zh"),offset,statement_offset:statementOffset};
    if (el("website").value) params.website = el("website").value;
    if (el("confirmation").value) params.confirmation = el("confirmation").value;
    if (action === "pay") {
      if (el("payee").value) params.expected_payee = el("payee").value;
      if (el("network").value) params.network = el("network").value;
    }
    if (!params.agent.startsWith("did:") || !validFields(params)) {
      el("progress").textContent = t("Check the number, public website, payment address and network. Leave out login details and private links.","请核对编号、公开网址、收款地址和网络。请勿填入登录信息和私密链接。");
      return;
    }
    el("progress").textContent = t("Checking…","查询中…");
    try {
      const res = await fetch("https://mcp.synthfide.com/agent",{method:"POST",body:JSON.stringify(params),
        headers:{"content-type":"application/json"},credentials:"omit",referrerPolicy:"no-referrer",cache:"no-store",redirect:"error"});
      if (!res.ok) throw Error();
      const data = await res.json();
      if (token !== revision) return;
      el("progress").textContent = "";
      output.hidden = false;
      const r = data.records;
      const {receipts,statements,next_offset,next_statement_offset,...facts} = r || {};
      const stamp = JSON.stringify([facts,data.action,data.status,data.reasons,data.association,data.next]);
      output.replaceChildren();
      show(data);
      if (paging && (stamp !== snapshot || !r?.revision)) {
        el("progress").textContent = t("The records or check changed. Check again from the first page.","记录或结论已变化，请从第一页重新查询。");
        return;
      }
      snapshot = stamp;
      if (!r) return;
      for (const receipt of r.receipts) {
        const d = add(output,"details"), m = receipt.message;
        const work = {writing:t("Writing","写作"),translation:t("Translation","翻译"),design:t("Design","设计"),
          research:t("Research","研究"),software:t("Software","软件"),other:t("Other","其他")};
        add(d,"summary",m.date+" · "+work[m.work]+" · "+outcomes()[receipt.result]+t(" · Version "," · 第 ")+m.version+t(" · See signatures"," 版 · 查看签名"));
        add(d,"p",t("Provider ","服务方 ")+m.provider);
        add(d,"p",t("Client ","委托方 ")+m.client);
        add(d,"p",t("Provider says ","服务方声明 ")+(m.delivery==="delivered"?t("Delivered","已交付"):t("Not delivered","未交付")));
        add(d,"p",t("Client says ","委托方声明 ")+outcomes()[m.acceptance]);
        add(d,"p",t("First recorded ","首次收录 ")+receipt.first_at);
        add(d,"p",t("Recorded ","收录时间 ")+receipt.recorded_at);
        add(d,"pre",JSON.stringify(receipt,null,2));
      }
      if (r.next_statement_offset != null) {
        const older = add(output,"button",t("Older changes to this number","更早的编号变更"));
        older.onclick = () => search(offset,r.next_statement_offset);
      }
      if (r.next_offset != null) {
        const more = add(output,"button",t("More signed records","更多签名记录"));
        more.onclick = () => search(r.next_offset,statementOffset);
      }
    } catch {
      if (token === revision) output.replaceChildren();
      if (token === revision) el("progress").textContent = t("Could not finish the check. Stop and ask first.","未能查完，先停下来问主人。");
    }
  }
  form.oninput = reset;
  form.onsubmit = event => { event.preventDefault(); search(); };
  document.querySelectorAll?.("[data-set-lang]").forEach(button => {
    button.addEventListener("click", () => {
      zh = button.dataset.setLang === "zh-CN";
      labels();
      if (requested) search();
    });
  });
  el("language").onclick = () => { zh = !zh; labels(); if (requested) search(); };
  el("copy").onclick = async () => {
    try { await navigator.clipboard.writeText(el("prompt").textContent+"\n\n"+el("steps").textContent); el("copied").textContent = t("Copied","已复制"); }
    catch { el("copied").textContent = t("Select the text above to copy it.","请选中上方文字复制。"); }
  };
  labels();
  // A link to one number opens its record at once. / 带编号的链接直接打开对应记录。
  const linked = /^#(did:key:z6Mk[1-9A-HJ-NP-Za-km-z]{44})$/.exec(location.hash || "");
  if (linked) { el("number").value = linked[1]; search(); }
})();

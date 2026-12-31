"""The lookup form and its examples, shared by the home, directory and missing-page builders."""

import html
import json
from pathlib import Path
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "agents"))
from site_check import ID_RE

SEARCH_JS = (ROOT / "assets/search.js").read_text(encoding="utf-8")

HINT = ("Enter a name, URL, install command or ID", "输入名称、网址、安装命令或编号")
AGENT_HINT = ("Their name, website or ID", "输入对方的名字、网址或编号")
EXAMPLES = (("com.stripe/mcp", "Stripe"), ("com.notion/mcp", "Notion"), ("npx @playwright/mcp", "Playwright"))
SNAPSHOT = ROOT / "agents/home-examples.json"


def agent_example(out, source=None, save=False):
    out = Path(out)
    # The public directory is ordered by descending score, then full ID. Keep ties for offline builds.
    paths = [
        out / "agents/api/index.json",
        ROOT / "_agents/agents/api/index.json",
        ROOT / "_site/agents/api/index.json",
        ROOT / "agents/api/index.json",
        SNAPSHOT,
    ]
    path = source or next(p for p in paths if p.is_file())
    index = json.loads(path.read_text(encoding="utf-8"))
    i, n, s = (index["fields"].index(field) for field in ("id", "name", "score"))
    agent = top_agent(((a[i], a[n], a[s]) for a in index["agents"]), index["generated_at"] if save else None)
    if not agent:
        raise ValueError("No scored, named agent for the search examples")
    return agent


def top_agent(records, save_at=None):
    rows = sorted(
        (a for a in records if a[1] and a[2] is not None and ID_RE.fullmatch(a[0])), key=lambda a: (-a[2], a[0])
    )
    if not rows:
        return None
    if save_at is not None:
        top = dict(generated_at=save_at, fields=["id", "name", "score"], agents=[a for a in rows if a[2] == rows[0][2]])
        SNAPSHOT.write_text(json.dumps(top, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return rows[0][:2]


def examples(r, agent, labels):
    def tool(target, name):
        path = "s/" + target + "/" if " " not in target else "?q=" + quote(target, safe="")
        return f'<a href="{r}mcp/{path}" data-n="{target}">{name}</a>'

    aid, name = agent
    tools = "".join(tool(*ex) for ex in EXAMPLES)
    site = aid.split("/")[0]
    # An agent named after its own website is one example, not two. / 名字就是网址的智能体只列一次。
    ways = (name,) if name.strip().casefold() == site.casefold() else (name, site)
    agents = "".join(f'<a href="{r}agents/a/{html.escape(aid)}/">{html.escape(v)}</a>' for v in ways)
    return (
        f'<div id="examples"><p class="qtry"><b>{labels[0]}</b>{tools}</p>'
        f'<p class="qtry"><b>{labels[1]}</b>{agents}</p></div>'
    )


def agent_examples(r, agents, label):
    links = "".join(f'<a href="{r}agents/a/{html.escape(aid)}/">{html.escape(name)}</a>' for aid, name in agents)
    return f'<div id="examples">{f'<p class="qtry"><b>{label}</b>{links}</p>' if links else ""}</div>'


def search_box(r, tr, agent=None, agents=None, *, directory=False, home=False):
    """The shared box. With agents, a list of (id, name), it is the box for checking another agent: agents come first and are the only examples."""
    hints = HINT if agents is None else AGENT_HINT
    hint = tr(*hints)
    placeholder = hint if hint in hints else hints[0]
    if directory:
        tries = '<div id="examples"></div>'
    elif agents is None:
        tries = examples(
            r,
            agent or agent_example(ROOT, SNAPSHOT),
            (tr("Try", "试试") if home else tr("Tools", "工具"), tr("AI agents", "智能体")),
        )
    else:
        tries = agent_examples(r, agents, tr("Try one", "点一个试试"))
    return f'''<form class="hsearch" role="search" data-root="{r}"{"" if agents is None else ' data-only="agents"'} action="{r}mcp/" method="get">
    <noscript><p>{tr("Turn on JavaScript to search or use the alphabetical links below.", "可按下方字母浏览，开启 JavaScript 后也可搜索。") if directory else "Turn on JavaScript to search, or open an example below.<br>开启 JavaScript 即可查询，也可以直接点下面的示例。"}</p></noscript>
    <div class="query"><input id="hq" type="search" disabled autocomplete="off" spellcheck="false" aria-label="{placeholder}" placeholder="{placeholder}" data-en="{hints[0]}" data-zh="{hints[1]}" enterkeyhint="search"><label for="hq">{hint}</label>
      <button type="submit" disabled>{tr("Check", "查询")}</button></div>
    <ul class="hsug" id="hsug" aria-live="polite" hidden></ul>
    <div class="verdict" id="hv" role="status" aria-live="polite" hidden></div>
    <p id="search-help" role="status" hidden>{tr("Search couldn’t load. Use the alphabetical links or refresh the page.", "查询暂时无法使用。请按字母浏览，或刷新页面再试。") if directory else "Search couldn’t load. Open an example below or refresh the page.<br>查询暂时无法使用。请点下面的示例，或刷新页面再试。"}</p>
    {tries}
  </form>
  <script data-part="search">{SEARCH_JS}</script>
  <script data-part="search-fallback">
  document.addEventListener("DOMContentLoaded",function(){{
    var q=document.getElementById("hq");
    if(q.dataset.searchReady)return;
    q.disabled=false;
    document.getElementById("examples").hidden=false;
    document.getElementById("search-help").hidden=false
  }});
  </script>'''

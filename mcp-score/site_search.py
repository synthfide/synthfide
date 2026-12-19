"""The lookup form and its examples, shared by the home, directory and missing-page builders."""
import html
import json
from pathlib import Path
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / 'agents'))
from site_check import ID_RE

SEARCH_PATH = ROOT / 'assets/search.js'


def inline_rules(name):
    module = (ROOT / 'mcp-server/src' / name).read_text(encoding='utf-8')
    rules, _, export = module.rstrip().rpartition('\n')
    rules = rules.removeprefix('import { norm } from "./normalize.js";\n\n')
    if not export.startswith('export {') or '</script' in rules.lower() or 'import ' in rules:
        raise ValueError(f'Cannot inline {name}')
    return rules


def search_script():
    rules = inline_rules('normalize.js') + '\n\n' + inline_rules('credentials.js')
    before, rest = SEARCH_PATH.read_text(encoding='utf-8').split('/*credentials:start*/')
    _, after = rest.split('/*credentials:end*/')
    return before + '/*credentials:start*/\n' + rules + '\n  /*credentials:end*/' + after


SEARCH_JS = search_script()
if __name__ == '__main__':
    SEARCH_PATH.write_text(SEARCH_JS, encoding='utf-8', newline='\n')


HINT = ("Enter a name, URL, install command or lookup code", "输入名称、网址、安装命令或查询码")
EXAMPLES = (("com.stripe/mcp", "Stripe"), ("com.notion/mcp", "Notion"), ("npx @playwright/mcp", "Playwright"))
SNAPSHOT = ROOT / 'agents/home-examples.json'


def agent_example(out, source=None, save=False):
    out = Path(out)
    # The public directory is ordered by descending score, then full ID. Keep ties for offline builds.
    paths = [out / 'agents/api/index.json', ROOT / '_agents/agents/api/index.json',
             ROOT / '_site/agents/api/index.json', ROOT / 'agents/api/index.json', SNAPSHOT]
    path = source or next(p for p in paths if p.is_file())
    index = json.loads(path.read_text(encoding='utf-8'))
    i, n, s = (index['fields'].index(field) for field in ('id', 'name', 'score'))
    agent = top_agent(((a[i], a[n], a[s]) for a in index['agents']), index['generated_at'] if save else None)
    if not agent:
        raise ValueError('No scored, named agent for the search examples')
    return agent


def top_agent(records, save_at=None):
    rows = sorted((a for a in records if a[1] and a[2] is not None and ID_RE.fullmatch(a[0])),
                  key=lambda a: (-a[2], a[0]))
    if not rows:
        return None
    if save_at is not None:
        top = dict(generated_at=save_at, fields=['id', 'name', 'score'],
                   agents=[a for a in rows if a[2] == rows[0][2]])
        SNAPSHOT.write_text(json.dumps(top, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    return rows[0][:2]


def examples(r, agent, labels):
    def tool(target, name):
        path = 's/' + target + '/' if ' ' not in target else '?q=' + quote(target, safe='')
        return f'<a href="{r}mcp/{path}" data-n="{target}">{name}</a>'
    aid, name = agent
    tools = ''.join(tool(*ex) for ex in EXAMPLES)
    agents = ''.join(f'<a href="{r}agents/a/{html.escape(aid)}/">{html.escape(v)}</a>' for v in (name, aid.split('/')[0]))
    return (f'<div id="examples"><p class="qtry"><b>{labels[0]}</b>{tools}</p>'
            f'<p class="qtry"><b>{labels[1]}</b>{agents}</p></div>')


def search_box(r, tr, agent=None):
    agent = agent or agent_example(ROOT, SNAPSHOT)
    hint = tr(*HINT)
    placeholder = hint if hint in HINT else HINT[0]
    labels = tr("Tools", "工具"), tr("AI agents", "智能体")
    return f'''<form class="hsearch" role="search" data-root="{r}" action="{r}mcp/" method="get">
    <noscript><p>Turn on JavaScript to search, or open an example below.<br>开启 JavaScript 即可查询，也可以直接点下面的示例。</p></noscript>
    <div class="query"><input id="hq" type="search" disabled autocomplete="off" spellcheck="false" aria-label="{placeholder}" placeholder="{placeholder}" data-en="{HINT[0]}" data-zh="{HINT[1]}" enterkeyhint="search"><label for="hq">{hint}</label>
      <button type="submit" disabled>{tr("Check", "查询")}</button></div>
    <ul class="hsug" id="hsug" aria-live="polite" hidden></ul>
    <div class="verdict" id="hv" role="status" aria-live="polite" hidden></div>
    <p id="search-help" role="status" hidden>Search couldn’t load. Open an example below or refresh the page.<br>查询暂时无法使用。请点下面的示例，或刷新页面再试。</p>
    {examples(r, agent, labels)}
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

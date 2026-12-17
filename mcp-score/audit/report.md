# MCP Transparency Score audit

- Servers evaluated: 3000; scored: 2990; pending: 10
- Score distribution (bucket: count): 30: 15, 40: 77, 50: 125, 60: 115, 70: 271, 80: 679, 90: 1708
- Status counts per check:
  - namespace: pass 3000
  - source_link: pass 2790, miss 210
  - ownership: pass 2546, miss 454
  - docs: pass 2358, miss 607, unknown 35
  - license: pass 1517, na 1154, miss 329
  - versions: na 1154, pass 1106, miss 595, unknown 145
  - security: miss 2097, pass 778, unknown 125
  - distribution: pass 2901, unknown 83, miss 16
  - version_match: na 1954, pass 960, unknown 83, miss 3
  - setup: pass 2625, miss 375
  - active: pass 2941, miss 58, unknown 1
  - recent: pass 2851, partial 149

## Invariants: all hold

## Independent re-check of 185 sampled servers
- Results compared: 686; agree: 683; disagree: 3 (0.4%)
- Source-ownership disagreements (zero tolerance): 0

### [score >= 90] com.nomadswipe/city-places: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] com.puntoseguro/seguros-vida-salud: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score >= 90] com.aianyone/ai-anyone: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score >= 90] dev.brazilmcp/brazilmcp: score 99 (coverage 81%)
- namespace=pass, source_link=pass, ownership=pass, docs=unknown, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=pass, recent=pass

### [score >= 90] io.github.pollinations/exa: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] app.apick/web-sitemap: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='features/web-sitemap/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] ai.doovalacky/doovalacky: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] trade.loomdesk/loomdesk: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score >= 90] io.github.joeyg6393/agentbreakwatch-mcp: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:agentbreakwatch-mcp@1.2.1: scanner=True independent=True

### [score >= 90] io.github.comet-ml/opik-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:opik-mcp==3.0.15: scanner=True independent=True

### [score >= 90] io.github.mcp-dir/sintegra_ms-mcp: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.en.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] ai.rewst/mcp: score 99 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True

### [score >= 90] io.github.pipeworx-io/data-reunion: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='pipeworx-io/.github/SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@pipeworx/mcp-data-reunion@0.2.1: scanner=True independent=True

### [score >= 90] io.github.Toby-Self/asymptotic-ethics: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:asymptotic-ethics-mcp==0.1.0: scanner=True independent=True

### [score >= 90] io.github.Kabzhanov/aisentinel: score 99 (coverage 80%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [score >= 90] services.ottoai/otto: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.mattoddie/crunch-mcp: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [score >= 90] com.phersa/phersa: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score >= 90] io.github.jessymariau/booboo: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@booboo-brain/cli@0.5.2: scanner=True independent=True

### [score >= 90] io.github.nikships/ultimate-image-gen-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:ultimate-gemini-mcp==6.0.21: scanner=True independent=True

### [score >= 90] com.sunago-matrix/matrix: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] uk.co.reliness/markets-eu: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score >= 90] io.github.satuapps/loginwa-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='mcp/README.md' independent='README.md'
  - OK license_file: scanner='mcp/LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@loginwa/mcp@0.2.2: scanner=True independent=True

### [score >= 90] ai.festivai/festiv: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.FunplayAI/funplay-cocos-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:funplay-cocos-mcp@0.8.0: scanner=True independent=True

### [score >= 90] xyz.madcheck/mad-check: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.stand-out-of-my-sun/diogenes-agent-guardrails-mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score >= 90] io.github.moncef00327-cloud/quantum-aether: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='mcp/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:quantum-aether-mcp==1.4.4: scanner=True independent=True

### [score >= 90] io.github.NameetP/pdfmux: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:pdfmux==1.9.0: scanner=True independent=True

### [score >= 90] com.mobbin/mobbin: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK security_txt: scanner=False independent=False

### [score >= 90] com.hasdata/redfin: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK npm:@hasdata/redfin-mcp@1.0.2: scanner=True independent=True
  - OK pypi:hasdata-redfin-mcp==1.0.2: scanner=True independent=True
  - DIFF docs_page: scanner=None independent=True
  - DIFF security_txt: scanner=False independent=True
  - **2 disagreement(s)**

### [score >= 90] app.ambernotes/amber-notes: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - DIFF changelog_file: scanner=None independent='supabase/functions/mcp/history.e2e.test.ts'
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [score >= 90] io.github.bardo-ttrpg/bardo: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='packages/mcp/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@bardo-ttrpg/mcp@1.2.0: scanner=True independent=True

### [score >= 90] com.awardsecrets/award-availability: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score >= 90] io.github.mrfentmen/mobygames-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:mobygames-mcp@1.1.3: scanner=True independent=True

### [score 60-89] dev.pages.scrapemole/search: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.livepublicator/livepublicator: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] uk.co.ppcagencyleeds/site: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score 60-89] io.github.conone1103-cell/google-ads-transparency-winning-spy: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] com.ownlybrand/site: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] info.known/known: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.clonepartner/dixa-migration: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.NEVELSK65/agenthub-monitor: score 88 (coverage 80%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [score 60-89] ai.bridgeapp/bridgeapp: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.estevecastells/invokely: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.Red-Center-Studio/sharehousehub: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.jarwis/clusterops: score 80 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True

### [score 60-89] com.whichmadvisor/site: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score 60-89] farm.meku/human-cloud: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.depreo/site: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score 60-89] jp.miiyo/cards: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.a2awire/data-threat-research-unit42-malware-analysis: score 65 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.abrudtkuhl/faxonline: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.elliot-hub-ui/agentrescue: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.undocsend/mcp: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] ai.taskpush/taskpush: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] jp.ranked/jobs: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.nudisco-ai/nudisco-api: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] uk.co.dilapidationscost/site: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score 60-89] com.misslicita/misslicita: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] de.mapumi/wunschzettel: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.lissin/lissin: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.fernandoverboonen-eng/agena: score 80 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True

### [score 60-89] io.usefulapi/zekerflex: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/zekerflex/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True

### [score 60-89] io.github.metaiio/agentradar: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.liuqianyu885/mrrbench-pricing: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.varunvrcloudtech/options-ai-screener: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.ontawork-tago/container-load-calculator: score 69 (coverage 81%)
- namespace=pass, source_link=pass, ownership=miss, docs=unknown, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=miss, recent=pass

### [score 60-89] io.resilis/cloud: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.usebondery/mcp: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score < 60] io.github.Antmanbuilds/ari-mcp-py: score 57 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK pypi:ari-mcp-py==0.1.3: scanner=True independent=True

### [score < 60] io.github.digital-wisdom-ai/wondercal: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.mrfentmen/shields-mcp: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:shields-mcp@1.0.0: scanner=True independent=True

### [score < 60] ai.smithery/bergeramit-bergeramit-hw3-tech-1: score 54 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:4
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None

### [score < 60] io.github.pdelchev/leapcal: score 41 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.michaelvereb/aiwebsitesummarizer: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score < 60] io.github.CYAN-ECLIPSE-TECHNOLOGIES-LLC/eclipse-regulens-mcp: score 35 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=miss, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [score < 60] io.github.quantumskils-arch/african-fintech-mcp: score 38 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.CSOAI-ORG/dispense-record-mcp: score 53 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK pypi:dispense-record-mcp==1.0.9: scanner=True independent=True

### [score < 60] io.github.tris686/helpdental-mcp: score 57 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK npm:helpdental-mcp@1.1.0: scanner=True independent=True

### [score < 60] io.github.dame-senders/senders-mcp: score 38 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.mrfentmen/biorxiv-mcp: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:biorxiv-mcp@1.0.1: scanner=True independent=True

### [score < 60] io.github.theluckystrike/blockcypher-blockchain-api-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] com.pillargtm/gtm-os: score 55 (coverage 94%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.gentry-ai-bot/contentforge: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK npm:contentforge-mcp@0.2.1: scanner=True independent=True

### [score < 60] io.github.J0401/wa-graduate-outcomes: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.theluckystrike/ap-score-distributions-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.entradox/perimeter-watch-scanner: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] com.cgajs/nl2cga-mcp: score 53 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK pypi:nl2cga-mcp==0.1.1: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.AndrewVG23/safe-bite: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Evozim/swarm-coordinator: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.bbb-build/touchgrass-mcp: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK npm:touchgrass-mcp@0.2.1: scanner=True independent=True

### [score < 60] io.github.fhs1220888/groundline: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK pypi:groundline==0.1.3: scanner=True independent=True

### [score < 60] io.github.wmujahid428-web/trust-layer: score 41 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] com.tantra-authority/catalog: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] com.accuracite/accuracite-mcp: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:accuracite-mcp@0.1.1: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Ukraine-Territorial-MCP/ua51100270010076757: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Evozim/aliexpress-dropship-finder-mcp: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Faheel101/ieltsera-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.J0401/wa-lobbying: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.mrfentmen/ensembl-mcp: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:ensembl-mcp@1.0.1: scanner=True independent=True

### [score < 60] io.github.6mickswagger9/url-intel-mcp: score 50 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:url-intel-mcp@1.0.1: scanner=True independent=True

### [score < 60] io.github.pachote/nira-file-intel: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK pypi:nira-file-intel==1.0.1: scanner=True independent=True

### [score < 60] io.github.yaroslavnas-hue/animal-slots-uk: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] app.ridedesk/bookings: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True

### [hosted (remote only)] com.linenxv/linen-xv: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.agentsynta/business-beacon: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] kr.aidodo/aidodo-mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.YusukeIwaki/oyobidashi: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True

### [hosted (remote only)] co.quantgpt/mcp: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.sadri-dridi/euckr-ok: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.getwherefrom/wherefrom: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.buckmower/calluponit: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.n-dream/play-vs-ai: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] dev.workers.dougalpaw.pawpulse/pawpulse: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ai.nativeport/mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] io.github.mcp-dir/detran_ms_veiculo-mcp: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.en.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.Getmagichands/magic-hands: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.listsignal/listsignal: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.scribetools/scribetools: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] eu.mmatinca/travel-trends-mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] bar.alerts/alertsbar: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ai.usertold/usertold-mcp: score 81 (coverage 100%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] com.eliteaiempire/elitesso: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] io.github.MotokiKasaharaBansuke/nobori: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ai.trendsmcp/amazon: score 65 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True

### [hosted (remote only)] com.eesier/prospecting: score 71 (coverage 100%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.ask-mitos/mitos: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.Tori-TIC/tic-guides: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] app.simpleblogs/simpleblogs-mcp: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.otpbox/otpbox: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.DianLeida/dianleida: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.resellportal/mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.BumiAtlas/uganda-land-parcels: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.visioforge/sdk-docs: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.getrocseo/roc-seo: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] uk.hasami.api/ai-paradise: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] com.cherokeeai/fifty50: score 78 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ai.vitela/cotizadas: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ai.gptease/gptease: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.tooloracle/memeoracle: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.AION-Analytics/aion-indian-market-intelligence: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:aion-indian-market-intelligence==1.0.6: scanner=True independent=True

### [deprecated] io.github.CSOAI-ORG/crane-hire-cpcs-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:crane-hire-cpcs-mcp==1.0.9: scanner=True independent=True

### [deprecated] io.github.miinimal/minimalai-mcp: score 53 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK pypi:minimalai-mcp==0.25.0: scanner=True independent=True

### [deprecated] io.github.takeyaqa/PictMCP: score 92 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:pictmcp@0.6.0: scanner=True independent=True

### [deprecated] io.github.elisymlabs/elisym-mcp: score 87 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@elisym/elisym-mcp@0.8.9: scanner=True independent=True

### [deprecated] io.diagrid/catalyst: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] com.intoperson.tools/fair-random: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.cdeust/prd-spec-generator: score 94 (coverage 80%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [deprecated] io.github.CSOAI-ORG/csoai_defoneos_mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='CSOAI-ORG/.github/SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:csoai_defoneos_mcp==1.0.1: scanner=True independent=True

### [deprecated] io.github.slizer138/sitemap-url-extractor: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.aidemd-mcp/server: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='.github/SECURITY.md' independent='.github/SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@aidemd-mcp/server@0.20.5: scanner=True independent=True

### [deprecated] com.byimprint/public-guidance: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [deprecated] dev.reapx/mastodon-fediverse: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.quartz24/verify: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.cartesia-ai/cartesia-mcp: score 85 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:cartesia-mcp==1.10.0: scanner=True independent=True

### [deprecated] eu.ansvar/austrian-law-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@ansvar/austrian-law-mcp@1.0.3: scanner=True independent=True
  - OK npm:@ansvar/austrian-law-mcp@1.0.3: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] dev.reapx/scientific-papers: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.tooloracle/ampel: score 53 (coverage 94%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.wi9ine/toss-invest: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@wi9ine/toss-invest-mcp@0.4.1: scanner=True independent=True

### [deprecated] so.rails/rolodex: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [deprecated] com.contrastcyber/api: score 59 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] com.topxea.ai/models: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.pedropaulofernandes88-stack/saudeemdado: score 55 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK pypi:saudeemdado-mcp==0.5.0: scanner=True independent=True

### [deprecated] com.modevc/firm-tcv: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.tidybytetools/hash-lite: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:tidy-hash-lite==1.1.0: scanner=True independent=True

### [deprecated] io.github.CSOAI-ORG/grammar-fix-ai-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:grammar-fix-ai-mcp==1.0.11: scanner=True independent=True

### [deprecated] io.github.CSOAI-ORG/agent-incident-reporter-mcp: score 68 (coverage 95%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK pypi:agent-incident-reporter-mcp==1.0.3: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.ethanhawkes-gif/agent-provider-depot: score 41 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.CSOAI-ORG/document-comparison-ai-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:document-comparison-ai-mcp==1.0.12: scanner=True independent=True

### [deprecated] io.github.mesutoezdil/mcp-gpu-server: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:mcp-gpu-server==0.1.3: scanner=True independent=True

### [deprecated] eu.iotpay/dora-ict-oracle: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] kr.enterads/free-shorts: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.CSOAI-ORG/citation-finder-ai-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:citation-finder-ai-mcp==1.0.11: scanner=True independent=True

### [deprecated] com.topxea.ai/images: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [pending (no score)] io.github.hyperpolymath/poly-ssg-mcp: score None (coverage 75%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=pass, distribution=unknown, version_match=unknown, active=pass, recent=partial:4
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.alphaparkinc/genpark-priority-event-scheduler-queue-skill: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/invoices-invoicing: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.alphaparkinc/genpark-rag-semantic-boundary-chunker-skill: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.alphaparkinc/genpark-llm-token-cost-budget-tracker-skill: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/glossary-terms-definitions-library: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.istefox/dt-mcp: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/supplier-invoice-matching: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/price-tracker-drop-alert-watch: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] com.formatho/runtime: score None (coverage 75%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=miss, license=miss, versions=miss, security=unknown, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

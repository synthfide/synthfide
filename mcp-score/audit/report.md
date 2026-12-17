# MCP Transparency Score audit

- Servers evaluated: 3000; scored: 2914; pending: 86
- Score distribution (bucket: count): 30: 7, 40: 83, 50: 106, 60: 122, 70: 265, 80: 408, 90: 1923
- Status counts per check:
  - namespace: pass 3000
  - source_link: pass 2819, miss 180, unknown 1
  - ownership: pass 2550, miss 449, unknown 1
  - docs: pass 2385, miss 578, unknown 37
  - license: pass 1534, na 1113, miss 353
  - versions: na 1113, pass 1059, unknown 820, miss 8
  - security: miss 2116, pass 764, unknown 120
  - distribution: pass 2894, unknown 85, miss 21
  - version_match: na 1931, pass 983, unknown 85, miss 1
  - setup: pass 2597, miss 402, unknown 1
  - active: unknown 1587, pass 1371, miss 42
  - recent: pass 2792, partial 208

## Invariants: all hold

## Independent re-check of 210 sampled servers
- Results compared: 860; agree: 850; disagree: 10 (1.2%)
- Source-ownership disagreements (zero tolerance): 0

### [score >= 90] com.tradera/marketplace: score 99 (coverage 81%)
- namespace=pass, source_link=pass, ownership=pass, docs=unknown, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=pass, recent=pass

### [score >= 90] net.openagentboard/board: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.GiulioDER/re-call: score 99 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:recall-rag==0.18.0: scanner=True independent=True

### [score >= 90] com.cinematimes/showtimes: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.mrfentmen/ags-script-mcp: score 95 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@mrfentmen/ags-script-mcp@1.0.0: scanner=True independent=True

### [score >= 90] app.apick/youtube-metadata: score 99 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=pass, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='features/youtube-metadata/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] run.fill/fill: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.Alberto-Codes/docvet: score 99 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:docvet==3.3.1: scanner=True independent=True

### [score >= 90] rs.ferritin/rustdoc: score 94 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE-MIT' independent='LICENSE-APACHE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score >= 90] com.clauxel.codegworkspace/codegworkspace-mcp: score 96 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=pass, distribution=pass, version_match=na, active=unknown, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None

### [score >= 90] io.github.rusty4444/wallabag-mcp: score 91 (coverage 90%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=pass, version_match=pass, active=unknown, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:wallabag-mcp==0.1.0: scanner=True independent=True

### [score >= 90] io.github.Mr-Wolf-Dev/woocommerce-store-intel-mcp-server: score 94 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [score >= 90] com.tidybutton/hreflang-check: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.littlestjames82-sys/ghost-hands: score 99 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:ghost-hands==1.16.0: scanner=True independent=True

### [score >= 90] io.github.mrfentmen/gta-6-mcp: score 95 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@mrfentmen/gta-6-mcp@1.1.0: scanner=True independent=True

### [score >= 90] com.atlasemoji/mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] com.pagesdrawn/pagesdrawn: score 94 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] ai.printgen/mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.CloudCorpRecords/studiodir: score 95 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@reneturcios/studiodir@0.1.0: scanner=True independent=True

### [score >= 90] io.github.mdfifty50-boop/agent-replay: score 91 (coverage 90%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=pass, version_match=pass, active=unknown, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:agent-replay-mcp@0.1.1: scanner=True independent=True

### [score >= 90] io.github.cyanheads/socrata-mcp-server: score 99 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='.github/SECURITY.md' independent='.github/SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@cyanheads/socrata-mcp-server@0.7.0: scanner=True independent=True
  - OK npm:@cyanheads/socrata-mcp-server@0.7.0: scanner=True independent=True

### [score >= 90] io.github.kylezh/rocq-live: score 95 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:rocq-live==0.4.1: scanner=True independent=True

### [score >= 90] io.github.TheDudeCommits/playertwo: score 94 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.PugarHuda/utuh-mcp: score 99 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:utuh-mcp@0.4.0: scanner=True independent=True

### [score >= 90] io.github.thomenz/brmarket-mcp: score 95 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:brmarket-mcp@0.3.0: scanner=True independent=True

### [score >= 90] net.duffergolf/duffer-golf: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score >= 90] io.github.siopenany/collectibles-price-research-mcp: score 95 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='packages/collectibles-price-research-mcp/README.md' independent='README.md'
  - OK license_file: scanner='packages/collectibles-price-research-mcp/LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@openanysi/collectibles-price-research-mcp@0.1.3: scanner=True independent=True

### [score >= 90] io.github.Br0ski777/code-sandbox: score 90 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True

### [score >= 90] io.github.atef-ataya/depwire: score 99 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:depwire-cli@1.29.1: scanner=True independent=True

### [score >= 90] com.doomscrollr/mcp: score 92 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=unknown, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK npm:@doomscrollr/mcp-server@1.1.2: scanner=True independent=True
  - DIFF docs_page: scanner=None independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [score >= 90] net.agentsignal/mcp: score 95 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@agentsignalnet/mcp@0.2.74: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.usefulapi/nexi-xpay: score 94 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/nexi-xpay/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True

### [score >= 90] io.github.Lory97/tag-per-track-mcp: score 95 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:tag-per-track-mcp@1.8.1: scanner=True independent=True

### [score >= 90] io.github.wulfcare/aso-keyword-tracker: score 94 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] com.qualyhq/qualy: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] io.github.rickybaker13/purgatory-townhouse: score 88 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.protonurl/mcp: score 74 (coverage 95%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK npm:@protonurl/mcp@0.1.2: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] by.ai-belarus/registry: score 88 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] org.vesana/vesana: score 80 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True

### [score 60-89] io.github.ramsharef1/adsranger: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] fr.menageparfait/booking: score 75 (coverage 100%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score 60-89] net.dmytro-prototypes/cadbridge-mcp-autocad: score 65 (coverage 85%)
- namespace=pass, source_link=pass, ownership=miss, docs=unknown, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK npm:@dmytro-prototypes/cadbridge-mcp@0.1.15: scanner=True independent=True

### [score 60-89] io.github.lennoxsaint/threadify: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.stagenth/data-kit: score 75 (coverage 100%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.sslip.13-62-217-51/earth-and-sky: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.cottamsskishops/reservations: score 65 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.claspine/claspine: score 89 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK npm:@grahmur-org/claspine-cli@0.31.0: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] org.aimlds/atom-fare-construction-savings-strategy: score 82 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] dev.cubic/cubic: score 88 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.deducepuzzles/daily-puzzle: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] au.com.assetize/maximo: score 65 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] com.fundingdata/mcp: score 88 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] io.github.jchauge/storied-mcp: score 88 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.iyuyoung/wordsearchclub: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.sellusedgpus/site: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score 60-89] io.github.yuli3/oiyo-world: score 88 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.halifa-bar/mocapless: score 74 (coverage 95%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK pypi:mocapless-mcp==0.2.0: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] ai.mailbeast/mailbeast: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.maggat/store-starter-tools: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] dev.workers.pricemyfill.api/pricemyfill: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] app.zenable/zenable: score 68 (coverage 100%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:4
  - OK security_txt: scanner=False independent=False

### [score 60-89] net.obols/plainsight: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.gentkey/mcp: score 88 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - DIFF security_file: scanner=None independent='docs/security.md'
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [score 60-89] io.github.sadri-dridi/indent-kind: score 75 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.ozcanacarman/agenthub: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.Ciphermap-io/ciphermap-mcp: score 88 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=pass, distribution=miss, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [score 60-89] com.byefine/byefine: score 88 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] com.axonscape/launchpad: score 74 (coverage 95%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK npm:@axonscape/launchpad-mcp@0.3.0: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] io.github.cheeroo/gov-tenders-mcp-server: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] com.stagenth/doc-parse: score 75 (coverage 100%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.nath-abhishek/cardmind-mcp: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.issuecapture/mcp-server: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:@issuecapture/mcp-server@1.0.4: scanner=True independent=True

### [score < 60] io.github.thejdubb02/redwood-agent-supply: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.infinitemindos-doai/signal-relay: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.parallect/prxhub: score 44 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.semorehq/mcp-commerce: score 57 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK npm:@semore/mcp-commerce@0.4.2: scanner=True independent=True

### [score < 60] com.lexitanon/lexitanon-mcp: score 58 (coverage 95%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=miss, security=unknown, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK pypi:lexitanon==0.2.0: scanner=True independent=True
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.MrBridgeHQ/mcp-server-vivino: score 41 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [score < 60] io.github.harsh-maker99/us-federal-awards-and-naics-monitor: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score < 60] io.github.astafford8488/agentaegis: score 41 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.miningstore/average-rent: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.pcp183/domain-check: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.maxi-moss/test-mcp: score 49 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:4
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.FinStudio-png/finstudio-financial-models: score 59 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner=None independent=None
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.digital-wisdom-ai/wondercal: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.torsviklabs/contraptify: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.oneandroid-max/european-accessibility-act-eu: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.datmay-dot/streambridge: score 38 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.shigetosidumeda-cyber/autonomath-mcp: score 57 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK pypi:autonomath-mcp==0.5.0: scanner=True independent=True

### [score < 60] io.github.theluckystrike/usitc-hts-tariff-schedule-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.gra-kir/solsigs-mcp: score 58 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK pypi:solsigs-mcp==0.3.1: scanner=True independent=True

### [score < 60] io.github.Ukraine-Territorial-MCP/ua05020030010063857: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.northwindapps/plotfit: score 58 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK npm:plotfit@0.3.0: scanner=True independent=True

### [score < 60] io.github.theluckystrike/us-treasury-debt-penny-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Dawaxwx/ics-evenement: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Evozim/gastor-motherboard: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.paarths-collab/quant-brain-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.foodyogi/ideaflow-scorer: score 44 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False

### [score < 60] io.github.hhh7666/tron-tools: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.hernan-cc/juscaba-mcp: score 55 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK pypi:juscaba-mcp==0.3.1: scanner=True independent=True

### [score < 60] io.github.Taru0208/pubmed-mcp-server: score 44 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score < 60] uk.crash-slots/bonus-buy-slots-se: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Openfinanceorg/openfinance: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:@openfinance-sh/mcp@0.2.0: scanner=True independent=True

### [score < 60] io.github.commandoperator/cmdop-care: score 53 (coverage 95%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [score < 60] io.github.consultkit/consultkit: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.kiprarent/kipra-rent-a-car: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.smspva/docs: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.penguindriver/shop: score 88 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - DIFF license_file: scanner=None independent='LICENSE-DATA.md'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [hosted (remote only)] io.github.theluckystrike/prime-rate-sofr-fed-funds-rate-today-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.colt2822/payload-validator: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.ladanyin/dependency-check: score 88 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ai.hline/hline: score 94 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] io.github.Ansvar-Systems/uk-livestock: score 38 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False

### [hosted (remote only)] com.engmanapp/engman: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.EruditeIntelligence/x402-services: score 44 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False

### [hosted (remote only)] ai.churchlatin/translator: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] fr.calesvaut/calesvaut: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.getaskfirst/askfirst: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.localnord/localnord: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] au.com.insuro/insuro: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] app.listspace/listspace: score 94 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] com.hatchable/hatchable: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] xyz.t0ll/toll: score 65 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [hosted (remote only)] io.github.sadri-dridi/objectid-b64: score 75 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.clawhard/tack: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] co.janover/multifamily-loans: score 62 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.aegeanbot/direct-stays: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.getagraff/agraff: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.attachmentnerd/houseexhale: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.dotsweep/dotsweep: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.builtwith/builtwith: score 94 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.toasternet/delegaize: score 88 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] io.github.miller-milops/nemlai: score 94 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] com.nestphones/devices: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] pl.proagd/katalog-agd: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ai.usealloy/alloy: score 55 (coverage 94%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.AndrewVG23/library: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] dev.rendraputra/100pro-token-risk: score 94 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None

### [hosted (remote only)] io.github.aixingzhe/sagelib: score 94 (coverage 89%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=pass, version_match=na, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.spredo/spredo-mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.CSOAI-ORG/churn-predictor-ai-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:churn-predictor-ai-mcp==1.0.10: scanner=True independent=True

### [deprecated] work.agentexchange.planets/agent-planets: score 53 (coverage 94%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False

### [deprecated] io.github.TheNextGenNexus/social-content-mcp-server: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/social-content-mcp-server/README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@thenextgennexus/social-content-mcp-server@1.0.1: scanner=True independent=True

### [deprecated] io.github.CSOAI-ORG/fishkeeper-ai-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:fishkeeper-ai-mcp==1.0.11: scanner=True independent=True

### [deprecated] io.github.CSOAI-ORG/ci-cd-generator-ai-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:ci-cd-generator-ai-mcp==1.0.14: scanner=True independent=True

### [deprecated] io.github.miinimal/minimalai-mcp: score 53 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK pypi:minimalai-mcp==0.25.0: scanner=True independent=True

### [deprecated] io.github.R1ghtHereWaiting/engagelab-email: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=False independent=False
  - OK npm:@engagelabemail/mcp@0.1.2: scanner=True independent=True

### [deprecated] com.contenta-software/contenta-converter: score 55 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner=None independent=None
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=False independent=False
  - OK npm:@contentasoft/contenta-converter-mcp@1.0.2: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] com.reqosupply/quote: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] co.gemina/filetag: score 67 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=miss, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=False independent=False
  - DIFF docs_page: scanner=None independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [deprecated] io.github.TheNextGenNexus/finance-mcp-server: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/finance-mcp-server/README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@thenextgennexus/finance-mcp-server@1.0.1: scanner=True independent=True

### [deprecated] com.getmerciai/merci: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [deprecated] com.modevc/firm-menlo-ventures: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.wulfcare/ai-brand-visibility: score 88 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.SylphxAI/smart-reader-mcp: score 85 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SylphxAI/.github/SECURITY.md' independent='.github/SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@sylphx/smart-reader-mcp@0.1.1: scanner=True independent=True

### [deprecated] dev.edgegap/mcp: score 80 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=False independent=False
  - OK npm:@edgegap/mcp@0.20.6: scanner=True independent=True
  - DIFF docs_page: scanner=None independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [deprecated] com.chandlercoven.origin/discovery: score 69 (coverage 100%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK security_txt: scanner=False independent=False

### [deprecated] fyi.agentdrop/ai: score 59 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] br.com.designmaster/dmcommerce: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.CSOAI-ORG/meok-abci-bridge-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:meok-abci-bridge-mcp==1.0.3: scanner=True independent=True

### [deprecated] io.afi/planner: score 92 (coverage 81%)
- namespace=pass, source_link=pass, ownership=pass, docs=unknown, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=miss, recent=pass

### [deprecated] io.tooloracle/researchoracle: score 53 (coverage 94%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [deprecated] eu.ansvar/portuguese-law-mcp: score 92 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='.github/SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@ansvar/portuguese-law-mcp@1.0.1: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.deividfortuna/fipe: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.kanywst/mcp-opa-authz: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [deprecated] dev.pages.scrapemole/wiki: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.pironjulien/nexus-windows-codex: score 55 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:nexus-windows-codex@3.7.4: scanner=True independent=True

### [deprecated] io.github.CSOAI-ORG/council-signal-mcp: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='CSOAI-ORG/.github/SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:council-signal-mcp==0.1.3: scanner=True independent=True

### [deprecated] com.pattayaland/luxury-villas-thailand: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.garlicKim21/ratatosk-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.ja.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [deprecated] io.github.CSOAI-ORG/compression-ai-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:compression-ai-mcp==1.0.10: scanner=True independent=True

### [deprecated] com.parallelsandbox/parallelsandbox: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK npm:parallelsandbox-mcp@0.8.3: scanner=True independent=True
  - DIFF docs_page: scanner=None independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [deprecated] io.github.meltingpixelsai/harvey-budget: score 65 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=pass, versions=unknown, security=miss, distribution=pass, version_match=pass, active=miss, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner=None independent=None
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@meltingpixels/harvey-budget@1.0.0: scanner=True independent=True

### [deprecated] io.github.TheNextGenNexus/academic-research-mcp-server: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/academic-research-mcp-server/README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@thenextgennexus/academic-research-mcp-server@1.0.1: scanner=True independent=True

### [deprecated] io.github.jasonko/psquare: score 40 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=miss, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK pypi:psquare-mcp==0.3.0: scanner=False independent=False

### [pending (no score)] io.github.erickkkyt/beatdesign: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.ja.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='.github/SECURITY.md' independent='.github/SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=False independent=False

### [pending (no score)] io.github.alphaparkinc/genpark-recursive-json-schema-healer-skill: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.puneetindersingh/open-seo-crawler: score None (coverage 70%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [pending (no score)] io.github.theluckystrike/rate-card: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.PrySky-Labs/token-limits-monitor: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [pending (no score)] io.github.magurelabs/otp-verification: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [pending (no score)] io.github.sawadakaku/postflop-mcp: score None (coverage 70%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [pending (no score)] io.github.kcofoni/gotify-mcp: score None (coverage 75%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.dennisyilmaz/coin-scout: score None (coverage 70%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [pending (no score)] sh.mcpbus/mcpbus: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=miss, license=miss, versions=miss, security=unknown, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [pending (no score)] io.github.carlostapiacl/keyreeve: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.es.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [pending (no score)] io.github.tenequm/pond: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='.github/SECURITY.md' independent='.github/SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [pending (no score)] com.mcpbundles/uk-legislation: score None (coverage 70%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=unknown, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - DIFF docs_page: scanner=None independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [pending (no score)] io.github.atushi1841/kensho-sweep-mcp: score None (coverage 75%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/exchange-fx: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.mmedum/google-sheets-mcp: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [pending (no score)] io.github.noidium/parano1d-mcp: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [pending (no score)] io.github.peopleworks/xaf-logic-explainer: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [pending (no score)] ai.aliengiraffe/spotdb: score None (coverage 70%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=unknown, recent=partial:4
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [pending (no score)] io.github.melihbirim/pipetable: score None (coverage 70%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [pending (no score)] io.github.good-sender/goodsender-mcp: score None (coverage 70%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [pending (no score)] io.github.RooAGI/membrick: score None (coverage 70%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [pending (no score)] ch.pfx/mcp-server: score None (coverage 70%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.de.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - DIFF docs_page: scanner=None independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [pending (no score)] de.analytixus/analytixus-mcp: score None (coverage 70%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - DIFF docs_page: scanner=None independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [pending (no score)] io.github.wmarceau/hvac-quotes: score None (coverage 50%)
- namespace=pass, source_link=unknown, ownership=unknown, docs=unknown, setup=unknown, license=pass, versions=unknown, security=unknown, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK pypi:hvac-quotes-mcp==1.0.0: scanner=True independent=True

### [pending (no score)] io.github.Servosity/avanan-mcp: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='skills/avanan/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='skills/avanan/CHANGELOG.md' independent='skills/avanan/CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [pending (no score)] io.github.theluckystrike/mileage-tracker: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.pouriaetab/leanfare: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [pending (no score)] io.github.xtell-cn/xtell-serial: score None (coverage 70%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [pending (no score)] io.github.saidutt46/domain-check: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE-MIT' independent='LICENSE-APACHE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [pending (no score)] io.github.crisjonblvx/enrichr-api: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.xerj-org/xerj: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.ar.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [pending (no score)] io.github.theluckystrike/office-suite: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] ai.sprites/attio: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - DIFF docs_page: scanner=None independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [pending (no score)] io.github.Fr4nZ82/mwe-mcp: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=unknown, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

# MCP Transparency Score audit

- Servers evaluated: 3000; scored: 2981; pending: 19
- Score distribution (bucket: count): 20: 1, 30: 12, 40: 85, 50: 108, 60: 121, 70: 273, 80: 723, 90: 1658
- Status counts per check:
  - namespace: pass 3000
  - source_link: pass 2794, miss 205, unknown 1
  - ownership: pass 2515, miss 484, unknown 1
  - docs: pass 2395, miss 556, unknown 49
  - license: pass 1514, na 1106, miss 379, unknown 1
  - versions: na 1106, pass 1101, miss 650, unknown 143
  - security: miss 2080, pass 776, unknown 144
  - distribution: pass 2886, unknown 97, miss 17
  - version_match: na 1965, pass 936, unknown 98, miss 1
  - setup: pass 2617, miss 382, unknown 1
  - active: pass 2941, miss 59
  - recent: pass 2863, partial 137

## Invariants: all hold

## Independent re-check of 194 sampled servers
- Results compared: 719; agree: 713; disagree: 6 (0.8%)
- Source-ownership disagreements (zero tolerance): 0

### [score >= 90] com.noeixodigital/radar: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] net.todoist/comms: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.pipeworx-io/data-alberta: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='pipeworx-io/.github/SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@pipeworx/mcp-data-alberta@0.1.0: scanner=True independent=True

### [score >= 90] io.github.malinele/sandfort: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE.md' independent='LICENSE.md'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:sandfort-mcp==0.1.0: scanner=True independent=True

### [score >= 90] io.github.fanrj3/panoon-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:panoon-mcp@0.2.21: scanner=True independent=True

### [score >= 90] io.github.wppoland/woocommerce-mcp: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='wppoland/.github/SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@wppoland/woocommerce-mcp@0.1.1: scanner=True independent=True

### [score >= 90] com.madar-transport/madar-transport: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] watch.watchprice/used-prices: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] ai.animeapi/mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.cyanheads/docgen-mcp-server: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='.github/SECURITY.md' independent='.github/SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@cyanheads/docgen-mcp-server@0.5.0: scanner=True independent=True
  - OK npm:@cyanheads/docgen-mcp-server@0.5.0: scanner=True independent=True

### [score >= 90] dev.krusch/hydrascope: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:hydrascope@0.1.2: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] com.nukliapp/chatbot: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.mirnoorata/codexa: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@mirnoorata/codexa@0.20.1: scanner=True independent=True

### [score >= 90] io.github.pipeworx-io/sec-insider: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='pipeworx-io/.github/SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@pipeworx/mcp-sec-insider@0.2.1: scanner=True independent=True

### [score >= 90] com.clawgrc/mcp: score 99 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True

### [score >= 90] io.github.mrfentmen/ganache-ratio-chart-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@mrfentmen/ganache-ratio-chart-mcp@1.0.0: scanner=True independent=True

### [score >= 90] best.uneed/directory: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.roboticforce/sugar-memory: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:sugarai==3.11.4: scanner=True independent=True

### [score >= 90] com.moacut/moacut: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.pipeworx-io/uk-food-alerts: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='pipeworx-io/.github/SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@pipeworx/mcp-uk-food-alerts@0.1.0: scanner=True independent=True

### [score >= 90] io.github.drolosoft/immich-photo-manager: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:immich-photo-manager==2.0.16: scanner=True independent=True

### [score >= 90] io.github.MAMubeenKhan/screenshotline: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='mcp/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] pl.paczkowalizka/paczkowalizka: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score >= 90] io.github.Servosity/connectwise-manage-mcp: score 99 (coverage 80%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='skills/connectwise-manage/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='skills/connectwise-manage/CHANGELOG.md' independent='skills/connectwise-manage/CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [score >= 90] io.github.IMALI-DEFI/sports-jedi-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:sports-jedi-mcp@0.3.0: scanner=True independent=True

### [score >= 90] com.sofrosine.agents/memory: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.AswaniSahoo/climate-ipcc-rag: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [score >= 90] ai.cnpj/mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.RealWagmi/heyanon: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.pipeworx-io/datacite: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='pipeworx-io/.github/SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@pipeworx/mcp-datacite@0.2.1: scanner=True independent=True

### [score >= 90] com.unifiedchambers/legal: score 93 (coverage 88%)
- namespace=pass, source_link=pass, ownership=pass, docs=unknown, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.squonkstack/ui-mcp: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='packages/ui-mcp/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@squonkstack/ui-mcp@2.2.4: scanner=True independent=True

### [score >= 90] com.innguma/mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.nolindnaidoo/string-le: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:string-le-mcp@2.5.1: scanner=True independent=True

### [score >= 90] io.github.sepehr071/barjil-mcp: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:barjil-mcp==0.1.0: scanner=True independent=True

### [score 60-89] io.usefulapi/shopper-approved: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/shopper-approved/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True

### [score 60-89] io.mus/instruments: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.ceadigital/hiring-intent-jobs-scraper: score 62 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.usefulapi/signority: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/signority/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True

### [score 60-89] io.github.asachs01/lectio-api: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=pass, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] hk.lookfor/mcp: score 65 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [score 60-89] bar.theagent/mcp: score 75 (coverage 100%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.Nero-Engine/self-storage-pack: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.janoliverautomation-stack/caldogbiteevidence-com: score 62 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.iEscrow/mcp: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] app.aeorank/aeorank-geo-mcp: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.undy-mosq/CSharpAnalyserMcp: score 88 (coverage 80%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [score 60-89] ai.smithery/CollectiveSpend-collectivespend-smithery-mcp: score 72 (coverage 94%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=pass, recent=partial:4

### [score 60-89] io.usefulapi/waitwhile: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/waitwhile/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True

### [score 60-89] io.github.GeminiGeorge22/usaspending-awards-mcp: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/usaspending-awards-mcp/README.md' independent='README.ar.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] co.colossalcapital/obvect: score 81 (coverage 100%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=True independent=True

### [score 60-89] com.loppix/catalog-configuration: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.Nero-Engine/ai-citation-finder: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] io.github.sadri-dridi/uuid6-ok: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.Ranqint/elya-studio: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.usefulapi/cliniko: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/cliniko/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True

### [score 60-89] ai.agentapihub/douyin-xiaohongshu-rednote-social-scraper-mcp: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] dev.workers.cybermax-tools.cybermax/dutyfinch-chatgpt: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.MazzaWill/tattoo-brief-mcp: score 88 (coverage 80%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [score 60-89] com.undocsend/docs: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] bzh.mana/mana: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score 60-89] app.yony/yony: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score 60-89] xyz.quantumatlas/verified-news-hub: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.TheCompanyAtlas/cote-divoire-import-export-data: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.billdogai/billdog-mcp: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.framebird/framebird: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] ai.agentutility/mcp-wordmint: score 60 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:@agentutility/mcp-wordmint@0.16.1: scanner=True independent=True
  - DIFF docs_page: scanner=None independent=True
  - DIFF security_txt: scanner=False independent=True
  - **2 disagreement(s)**

### [score 60-89] io.github.Guywink/parts-bibliotheque: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] app.loveoracle/tarot: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.woodpeng/mindmax-write: score 60 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:@mindmax/write-mcp@0.3.0: scanner=True independent=True

### [score < 60] io.github.itsryanarmani/immigrationhelp: score 47 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score < 60] uk.crash-slots/nove-automaty-sk: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.nexus-api-lab/textops-mcp: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.walkojas-boop/regexforge: score 44 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.pathrule/pathrule-remote-mcp: score 59 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.atakanelik34/neo-x402-mcp: score 38 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False

### [score < 60] io.github.mifactory-bot/mifactory-agent-memory: score 58 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner=None independent=None
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.jennipro-engineering/jockeyvc-gmc-engine: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.aeither/reception: score 41 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.uckhill/sidequest: score 55 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:sidequestpays-mcp@1.0.1: scanner=True independent=True

### [score < 60] io.github.CYAN-ECLIPSE-TECHNOLOGIES-LLC/till: score 35 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=miss, security=unknown, distribution=miss, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Yarmoluk/ckg-agentforce: score 41 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.mrfentmen/onesignal-mcp: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:onesignal-mcp@1.0.0: scanner=True independent=True

### [score < 60] io.github.infoinlet-marketplace/mcp-workflow: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK npm:@infoinlet/mcp-workflow@0.1.1: scanner=True independent=True

### [score < 60] io.github.monietools/monie-tools: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.J0401/ia-business-entities: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.lazymac2x/ai-changelog-writer: score 58 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner=None independent=None
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.theluckystrike/gcp-cloud-ip-ranges-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] ai.ordercore/ordercore-mcp: score 58 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK npm:@ordercore/mcp@0.2.18: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.theluckystrike/nsf-awards-research-grants-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.pooriaarab/privateelevators: score 47 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score < 60] io.github.jirizaloudek/agentalerts: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.dame-senders/senders-mcp: score 38 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.datagoosedev/spain-borme-registry-mcp: score 41 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score < 60] io.github.pagecraftAPI/hacker-news-scraper: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] sk.orsf/mcp-server: score 58 (coverage 95%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=unknown, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:@orsf/mcp-server@0.1.0: scanner=True independent=True
  - DIFF docs_page: scanner=None independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [score < 60] io.github.julian-martin89/token-oracle: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.J0401/ca-medical-facilities: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] com.mysupermarket/grocery-prices: score 55 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK npm:@mysupermarket/mcp-grocery-prices@0.1.1: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.oneandroid-max/windsurfrules-copilot-instructions: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.perceptdot/ga4: score 55 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK npm:@perceptdot/ga4@0.2.6: scanner=True independent=True

### [score < 60] io.studiomeyer/mcp-suite: score 49 (coverage 94%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=miss, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score < 60] io.github.autosha-blip/pubdata-mcp: score 58 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK pypi:pubdata-mcp==1.3.0: scanner=True independent=True

### [score < 60] io.github.CognitiveCoreAI/the-remote-suite-dev: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Ansvar-Systems/uk-vet-medicines: score 38 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False

### [hosted (remote only)] com.dividvo/site: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] com.3gppscout/scout-x402: score 94 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=unknown, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ai.atdev/supershopping: score 59 (coverage 94%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.sadri-dridi/util-105: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.Evozim/b2b-legal-contract-parser-mcp: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.adsmcp/tiktok-ads: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.thedaviddias/front-end-checklist: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.usefulapi/cloudsign: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/cloudsign/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True

### [hosted (remote only)] com.iocdesk/mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.mockclip/mockclip: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.alansafahi/soapbox-faith: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.faithdrivencreator/carousel-social-image-generator: score 78 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] io.github.SimpleMuscle/simple-muscle: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.zachhhhh/rankroot: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.sadri-dridi/cup-ml: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.orgplanly/site: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] io.usefulapi/myclub: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/myclub/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True

### [hosted (remote only)] io.github.varvararatta/dictionary_lexicon_mcp: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] sk.simfa/simfa: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] com.krusgraph/krusgraph: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] com.trendtemplate/templates: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] dev.dulieu/retail: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.hiresweep/hiresweep: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.distillmarkets/distill-markets: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.mcp-dir/cro_se_cadastro-mcp: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.en.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ru.arckep/mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.consigcody94/fedfinder: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] app.era/context: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] dev.letme/letme: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] uk.co.calibrationcost/site: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] xyz.golgy/golgy: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] fr.checkers/entreprises: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ai.boundaryai/boundaryai: score 65 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ai.lisastudio/lisa: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.civdotiq/civiq: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] com.modevc/firm-8vc: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] eu.ansvar/egyptian-law-mcp: score 44 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=unknown, security=miss, distribution=pass, version_match=pass, active=miss, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK npm:@ansvar/egyptian-law-mcp@1.0.1: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] eu.ansvar/jamaican-law-mcp: score 44 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=unknown, security=miss, distribution=pass, version_match=pass, active=miss, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK npm:@ansvar/jamaican-law-mcp@1.0.1: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.partymola/fitbit-mcp: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:fitbit-mcp==0.6.0: scanner=True independent=True

### [deprecated] io.github.Fino-wind/vaultbeat: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:vaultbeat-mcp==0.4.5: scanner=True independent=True

### [deprecated] com.pulsemcp.servers/pulse-fetch: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='productionized/pulse-fetch/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='productionized/pulse-fetch/CHANGELOG.md' independent='productionized/pulse-fetch/CHANGELOG.md'
  - OK ownership: scanner=False independent=False
  - OK npm:@pulsemcp/pulse-fetch@0.2.14: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] xyz.usdctofiat/cash-out: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.konecz/kodecz: score 55 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:kodecz-mcp@0.1.0: scanner=True independent=True

### [deprecated] io.github.Kajdep/countrycallingcodesmcp: score 41 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.moritzlauper/mara-bridge: score 81 (coverage 80%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=pass, security=miss, distribution=unknown, version_match=unknown, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [deprecated] io.github.AZERIA-IT/pluia: score 73 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True

### [deprecated] eu.ansvar/italian-law-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='.github/SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@ansvar/italian-law-mcp@1.1.1: scanner=True independent=True
  - OK npm:@ansvar/italian-law-mcp@1.1.1: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.IgorGanapolsky/rlhf-feedback-loop: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:rlhf-feedback-loop@0.6.13: scanner=True independent=True

### [deprecated] io.github.bnmbnmai/apollo-proxy: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@apollo_ai/mcp-proxy@4.6.0: scanner=True independent=True

### [deprecated] com.greencyclepedia/atlas: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.getmarrow/marrow: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@getmarrow/mcp@3.9.98: scanner=True independent=True

### [deprecated] com.modevc/firm-ra-capital-management: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] eu.ansvar/slovenian-law-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@ansvar/slovenian-law-mcp@1.1.0: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] dev.reapx/docker-containers: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] com.verysimpleprojects/mcp: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.ogasurfproject-jpg/hs-audit-app: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.CSOAI-ORG/care-home-scheduling-mcp: score 47 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=pass, security=unknown, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK pypi:care-home-scheduling-mcp==1.0.5: scanner=True independent=True

### [deprecated] io.sparka/sparka: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.kimny1143/hoo-mcp: score 35 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [deprecated] com.rubiic/rubiic-agent: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] dev.reapx/app-store-reviews: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.saksham-gagneja-indxx/post-pilot: score 24 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=miss, security=unknown, distribution=miss, version_match=na, active=miss, recent=pass

### [deprecated] dev.reapx/openfda-drug-recalls: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.wulfcare/google-flights: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.ProspectAPIs/prospectapis-mcp: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:prospectapis-mcp@0.2.4: scanner=True independent=True

### [deprecated] io.github.tradergtt/atradian: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.yuvlero/mark: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@yuvlero/mark@0.4.1: scanner=True independent=True

### [deprecated] com.modevc/firm-lead-edge-capital: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] com.modevc/firm-northern-light-venture-capital: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] art.maddegen.agent/synapse-world: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [pending (no score)] ai.featureboard/featureboard: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - DIFF docs_page: scanner=None independent=True
  - DIFF security_txt: scanner=False independent=True
  - **2 disagreement(s)**

### [pending (no score)] io.github.atushi1841/jartic-japan-traffic-mcp: score None (coverage 75%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=miss, security=unknown, distribution=unknown, version_match=unknown, active=pass, recent=pass

### [pending (no score)] io.github.dawestheperson/kronos: score None (coverage 75%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.oleksii-donets/simple_mcp_http: score None (coverage 75%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=miss, security=unknown, distribution=unknown, version_match=unknown, active=pass, recent=partial:7

### [pending (no score)] io.github.guxiaodan333-source/dwai-ide-bridge: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=miss, license=miss, versions=miss, security=unknown, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [pending (no score)] io.github.alphaparkinc/genpark-distributed-id-snowflake-generator-skill: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.lazymac2x/api-payload-auditor: score None (coverage 39%)
- namespace=pass, source_link=unknown, ownership=unknown, docs=unknown, setup=unknown, license=unknown, versions=unknown, security=unknown, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK security_txt: scanner=False independent=False

### [pending (no score)] io.github.alphaparkinc/genpark-llm-token-bucket-sliding-window-rate-limiter-skill: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] cloud.factry.portal/historian-mcp-server: score None (coverage 75%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=miss, security=unknown, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [pending (no score)] io.github.MuttyRab/gui-hub-audio: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=miss, license=miss, versions=miss, security=unknown, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [pending (no score)] io.github.alphaparkinc/genpark-audio-packet-jitter-resilience-buffer-skill: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/sheets: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/bank-statement-pdf: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.hyperpolymath/poly-ssg-mcp: score None (coverage 75%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=pass, distribution=unknown, version_match=unknown, active=pass, recent=partial:4
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/estimate-template: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] com.bestremotetools/contract-clause-library-assemble: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - DIFF docs_page: scanner=None independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [pending (no score)] io.github.OzorOwn/frostbyte: score None (coverage 75%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/freelance: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/agreement: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

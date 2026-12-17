# MCP Transparency Score audit

- Servers evaluated: 3000; scored: 2988; pending: 12
- Score distribution (bucket: count): 30: 9, 40: 68, 50: 122, 60: 112, 70: 269, 80: 711, 90: 1697
- Status counts per check:
  - namespace: pass 3000
  - source_link: pass 2816, miss 184
  - ownership: pass 2538, miss 462
  - docs: pass 2398, miss 548, unknown 54
  - license: pass 1510, na 1167, miss 323
  - versions: na 1167, pass 1095, miss 612, unknown 126
  - security: miss 2058, pass 793, unknown 149
  - distribution: pass 2916, unknown 67, miss 17
  - version_match: na 2009, pass 924, unknown 67
  - setup: pass 2630, miss 370
  - active: pass 2934, miss 66
  - recent: pass 2831, partial 169

## Invariants: all hold

## Independent re-check of 187 sampled servers
- Results compared: 779; agree: 772; disagree: 7 (0.9%)
- Source-ownership disagreements (zero tolerance): 0

### [score >= 90] io.github.mrfentmen/range-hood-duct-guide-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@mrfentmen/range-hood-duct-guide-mcp@1.0.0: scanner=True independent=True

### [score >= 90] io.github.borossdaniel/oneshot: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:oneshot-agent@0.5.3: scanner=True independent=True

### [score >= 90] io.github.malkreide/swiss-holidays-mcp: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.de.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:swiss-holidays-mcp==0.7.0: scanner=True independent=True

### [score >= 90] ai.gixo/arc: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.chrischall/kiaaccess-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:kiaaccess-mcp@2.1.0: scanner=True independent=True

### [score >= 90] works.mima/governance-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@mima-ai/governance-mcp@0.1.13: scanner=True independent=True
  - DIFF security_txt: scanner=False independent=True
  - **1 disagreement(s)**

### [score >= 90] io.github.pipeworx-io/guild-wars-2: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='pipeworx-io/.github/SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@pipeworx/mcp-guild-wars-2@0.2.1: scanner=True independent=True

### [score >= 90] io.github.neverinfamous/postgres-mcp-server: score 99 (coverage 80%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [score >= 90] com.airlinestarlinktracker/starlink-tracker: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.janF19/rejstrik-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:rejstrik-mcp==0.9.2: scanner=True independent=True

### [score >= 90] app.apick/get-vehicle-history: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='features/get-vehicle-history/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] dk.herbertkokholm.citecaddy/cite-caddy: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK security_txt: scanner=True independent=True

### [score >= 90] com.fiverr/mcp: score 93 (coverage 88%)
- namespace=pass, source_link=pass, ownership=pass, docs=unknown, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.mrfentmen/btcturk-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:btcturk-mcp@1.0.0: scanner=True independent=True

### [score >= 90] com.rainbrand/rainbrand: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.halfbatch-studio/shelfready: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:shelfready@0.6.0: scanner=True independent=True

### [score >= 90] io.github.dulzuradev/liveauth-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@liveauth-labs/mcp-server@1.0.8: scanner=True independent=True

### [score >= 90] ai.meshtool/meshmarket: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score >= 90] io.github.PeterSitemba/kadiconnect: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@kadiconnect/mcp@1.0.2: scanner=True independent=True

### [score >= 90] com.dmarcdkim/mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.xgbtxy/solana-lp-backtester-mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='xgbtxy/.github/SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] de.bergsonne-allgaeu/booking: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] ai.getvda/authenticated-multi-llm-agent: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] dev.paremcp/pare-mcp-proxy: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:pare-mcp-proxy@0.2.0: scanner=True independent=True
  - OK pypi:pare-mcp-proxy==0.2.0: scanner=True independent=True
  - DIFF docs_page: scanner=None independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [score >= 90] com.cleanedweb/catalog: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK npm:@cleanedweb/mcp@1.0.0: scanner=True independent=True
  - OK pypi:cleanedweb-mcp==1.0.0: scanner=True independent=True
  - DIFF docs_page: scanner=None independent=True
  - DIFF security_txt: scanner=False independent=True
  - **2 disagreement(s)**

### [score >= 90] io.github.MailboxValidator/mcp-mailboxvalidator: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:mcp-mailboxvalidator@1.0.0: scanner=True independent=True

### [score >= 90] com.recdou.mcp/live-replay: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.MCPShield-Dev/mcpshield: score 92 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:mcpshield-cli@2.0.2: scanner=True independent=True

### [score >= 90] io.github.sara-star-quant/presence-mcp: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:presence-mcp==0.2.0: scanner=True independent=True

### [score >= 90] org.jaios-governance.auto/jaios-auto: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.karimalsalah/proteus: score 99 (coverage 80%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [score >= 90] io.github.CloudCorpRecords/stayport: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@reneturcios/stayport@0.1.0: scanner=True independent=True

### [score >= 90] io.github.ArturLys/listonic-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:listonic-mcp==0.1.1: scanner=True independent=True

### [score >= 90] com.attractiontickets.mcp/products: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] com.trendyflash/mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.inferencecapacitydeals/site: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score 60-89] io.github.freshmurry/sow-parser: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.AntoineGou/ssrs2: score 81 (coverage 80%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [score 60-89] net.claudecodemods/mods-registry: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/claudecodemods/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.kvenanzi/terrarium: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.pugsoda/pugsoda: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] dev.cotlet/moego: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] io.usefulapi/saldeo: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/saldeo/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True

### [score 60-89] io.github.VrilLabs/vercel-oss-registry: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] ai.seocluster/mcp: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.myrouteonline/myrouteonline: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.ceadigital/building-permits-code-violations-scraper: score 62 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.ktz-julien/noosom-participant: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.pairsync/pairsync: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.resumonk/resumonk: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - DIFF docs_page: scanner=False independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [score 60-89] io.github.theluckystrike/baby-names: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.playgrox/bluetoothly-esim: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] pl.idfmetale/catalog-feed: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score 60-89] com.insightfulpipe/notion: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] ai.opencurrent/kr-calendar: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - DIFF docs_page: scanner=False independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [score 60-89] io.github.worktual-mcp/worktual-crm: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.sadri-dridi/git-branch-ok: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.sadri-dridi/therm-mj: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.Br0ski777/tech-enrichment: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True

### [score 60-89] io.github.chris-bsn/journalize: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] io.github.sadri-dridi/did-webvh: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.wherbi/shopping: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score 60-89] ai.novence/mcp: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.dev-shiki/ai-agent-guardrail-mcp: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] boo.artifacts/artifacts: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE.md' independent='LICENSE.md'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True

### [score 60-89] pro.aon/mcp: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.jagtmark/jagtmark: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.NewsCompass/concord: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.naildupe/search: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - DIFF docs_page: scanner=False independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [score 60-89] ai.trendsapi/npm: score 65 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True

### [score < 60] io.github.thinksuitesolution-coder/visibilityai: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.mldlbs/mio-cua: score 53 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK pypi:mio-cua==0.1.5: scanner=True independent=True

### [score < 60] io.github.Evozim/dan-jailbreak-filter-mcp: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.swantron/curbspec: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] com.odingard/bifrost: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] com.soberarkansas/sober-arkansas: score 56 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.jonybur/mcp-server: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK npm:@locus-dev/mcp-server@0.5.0: scanner=True independent=True

### [score < 60] io.github.theluckystrike/dgidb-drug-gene-interactions-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.quantumskils-arch/momo-parser-mcp: score 38 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.mrfentmen/disify-mcp: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:disify-mcp@1.0.2: scanner=True independent=True

### [score < 60] io.github.holiday-forever/holiday-photo-plus: score 38 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.gkcogz/1trippulse: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK npm:1trippulse-mcp-server@7.0.0: scanner=True independent=True
  - OK npm:1trippulse-mcp-server@7.0.0: scanner=True independent=True

### [score < 60] io.github.Evozim/coq-proof-assistant-mcp: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.pagecraftAPI/companies-house-scraper: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] ai.smithery/arjunkmrm-ahoy2: score 52 (coverage 94%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:4
  - OK repo_public: scanner=False independent=False

### [score < 60] io.github.mrfentmen/vam-mcp: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:vam-mcp@1.0.0: scanner=True independent=True

### [score < 60] io.github.mrfentmen/moon-phase-mcp: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:moon-phase-mcp@1.0.0: scanner=True independent=True

### [score < 60] io.github.MikeHunt69702/token-intel: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Evozim/styleforge-ai: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.paivapiovesan/next-finance: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:next-finance-mcp@0.9.163: scanner=True independent=True

### [score < 60] com.njligames/kanban-importer: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:@njligames/kanban-importer-mcp@1.0.4: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.theluckystrike/golang-proxy-pkg-ecosystem-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.IamWi11/agentnx: score 59 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK security_txt: scanner=True independent=True

### [score < 60] io.github.itsryanarmani/greasecleaning: score 47 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score < 60] com.textforagents/tool-result-context-binding-verdict: score 35 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=miss, security=unknown, distribution=miss, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.perkinsandre/investra-ai-mcp: score 57 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK npm:investra-ai-mcp@2.3.0: scanner=True independent=True

### [score < 60] io.github.theluckystrike/aws-ip-ranges-cloud-security-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Moha2005269/etabs-mcp: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK pypi:etabs-mcp==0.3.2: scanner=True independent=True

### [score < 60] io.github.J0401/wa-cpa-licenses: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] love.letsvibe/vibe: score 59 (coverage 94%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [score < 60] io.github.julysoft/cloudtime: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.theluckystrike/fema-disaster-declarations-aid-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.CSOAI-ORG/domiciliary-care-mcp: score 53 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK pypi:domiciliary-care-mcp==1.0.9: scanner=True independent=True

### [score < 60] io.github.Jiffy-Labs-AI/jiffy-mcp: score 58 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK npm:@jiffylabs/jiffy-mcp@0.3.0: scanner=True independent=True

### [score < 60] io.github.Bgenc48/arc-ledger-tax-tools: score 41 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.sendziuk/aimgod: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.scrubmytext/tools: score 75 (coverage 100%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.jumper-health/jumper-health: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] xyz.47620/multichain: score 59 (coverage 94%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.clauxel.byterovermemory/byterovermemory-mcp: score 91 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None

### [hosted (remote only)] io.github.eugene-kyrychenko/zapit: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] co.deadbrands/arena: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] uk.co.woodfiredsaunas/directory: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ai.zencap/zencap: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.pyai/compliance: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] net.waveforge/waveforge: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.sadri-dridi/util-128: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] pro.visualbook/visualbook: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] io.github.songbrain-ai/songbrain: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] com.circleworkspace/booking: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ai.trendsapi/market-research: score 65 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True

### [hosted (remote only)] ai.jobsvia/jobsvia: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.gewenbo01-debug/agentread-x402: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.fnobbe/crashtestyourstrategy: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] com.thesponsorboard/sponsorboard: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] site.hotspotx/hotspotx: score 75 (coverage 100%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.deepl/deepl: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.sadri-dridi/emoji-n: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ru.brendoskop/mcp: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] com.gridaccordusa/power-service-evidence: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.mcp-dir/tribunal_trt18_ceat-mcp: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.en.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] dev.cotlet/mailjet: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] cloud.toolbridge/memory: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.xrpflows/xrp-data: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.brokersocket/mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] dev.workers.cybermax-tools.cybermax/seo-audit: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] com.unlimitedemailverifier/unlimitedemailverifier: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] space.usocial/vector-defence: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.cp0x/public-data: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] it.iamvalentina/valentina: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.wnsod/oneqaz-trading-mcp: score 80 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=False independent=False
  - OK pypi:oneqaz-trading-mcp==0.5.0: scanner=True independent=True

### [deprecated] io.github.amorphous-one/amorphous: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [deprecated] kr.ntable/ntable: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.hybridforgelab/distill-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='hybridforgelab/.github/SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:hybridforgelab-distill-mcp==0.2.3: scanner=True independent=True

### [deprecated] io.github.chintankamani/savio: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.zengineco/gonzalgo: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:gonzalgo==0.5.2: scanner=True independent=True

### [deprecated] io.github.CSOAI-ORG/agent-commerce-payments-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:agent-commerce-payments-mcp==1.0.13: scanner=True independent=True

### [deprecated] io.github.hbenabdallah/phpgraph: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.fr.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [deprecated] com.photo2ads/ad-studio: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.emercoin/emercoin-agent: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=miss, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [deprecated] io.github.altrady/altrady-mcp: score 78 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.twzrd-sol/twzrd-agent-intel: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:twzrd-agent-intel==0.5.13: scanner=True independent=True

### [deprecated] io.github.IMAGINstudio/api-docs-mcp: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=False independent=False
  - OK pypi:imagin-studio-api-docs-mcp==0.1.17: scanner=True independent=True
  - OK npm:@imagin.studio/api-docs-mcp@0.1.17: scanner=True independent=True

### [deprecated] io.github.CSOAI-ORG/csv-analytics-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:csv-analytics-mcp==1.0.11: scanner=True independent=True

### [deprecated] com.goaimoat/content-studio: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None

### [deprecated] io.github.luannguyenkst/openpick: score 56 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.hmesutozsoy/oddsrail: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:oddsrail==0.4.0: scanner=True independent=True

### [deprecated] io.tooloracle/cloudoracle: score 53 (coverage 94%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.tidybytetools/link-check-lite: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:link-check-lite==1.3.0: scanner=True independent=True

### [deprecated] io.github.CSOAI-ORG/file-organizer-ai-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:file-organizer-ai-mcp==1.0.12: scanner=True independent=True

### [deprecated] com.contrie/contrie: score 74 (coverage 95%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK npm:@contrie/mcp@0.2.3: scanner=True independent=True
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.0bkevin/cinve: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.McSlaine/krystalview: score 87 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:krystalview-mcp==0.1.2: scanner=True independent=True

### [deprecated] io.github.stos-technologies/agentcoin: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.tidybytetools/base64-lite: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:base64-lite==1.1.0: scanner=True independent=True

### [deprecated] io.github.codelives/ainecto: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@ainecto/mcp@0.8.1: scanner=True independent=True

### [deprecated] com.modevc/firm-sv-health-investors: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.sumedhchatse/agentraas: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='src/sdk/README.md' independent='README.md'
  - OK license_file: scanner='src/sdk/LICENSE' independent='LICENSE-EE.md'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:agentraas==0.12.0: scanner=True independent=True

### [deprecated] io.github.sorndotdev/snapstock-mcp: score 81 (coverage 80%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=unknown, version_match=unknown, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [deprecated] io.github.ThiagoJacobLannes/carris-metropolitana-mcp: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:carris-metropolitana-mcp==0.1.1: scanner=True independent=True

### [deprecated] app.perunit/compute: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] dev.reapx/jobs: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.mglbagi/agent-discovery-board: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.CSOAI-ORG/ai-ops-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:ai-ops-mcp==1.0.12: scanner=True independent=True

### [deprecated] dev.reapx/openfda-drug-recalls: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/kanban-todo-tasks-projects-board: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] dev.tailfeed.network/mcp: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=miss, security=unknown, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [pending (no score)] sh.mcpbus/mcpbus: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=miss, license=miss, versions=miss, security=unknown, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/clauses: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.flashdata-dev/google-shopping: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.alphaparkinc/genpark-markdown-mermaid-syntax-lint-healer-skill: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.MuttyRab/gui-hub-audio: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=miss, license=miss, versions=miss, security=unknown, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/spreadsheet-builder: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/archive: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] com.microsoft/visio: score None (coverage 75%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=miss, security=unknown, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [pending (no score)] io.github.alphaparkinc/genpark-structured-data-mask-reconstruction-guard-skill: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.smoke-signal-app/smoke-signal: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

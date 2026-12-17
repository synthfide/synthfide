# MCP Transparency Score audit

- Servers evaluated: 3000; scored: 2989; pending: 11
- Score distribution (bucket: count): 30: 7, 40: 83, 50: 101, 60: 119, 70: 278, 80: 671, 90: 1730
- Status counts per check:
  - namespace: pass 3000
  - source_link: pass 2821, miss 179
  - ownership: pass 2596, miss 404
  - docs: pass 2415, miss 541, unknown 44
  - license: pass 1562, na 1071, miss 367
  - versions: pass 1133, na 1071, miss 636, unknown 160
  - security: miss 2102, pass 782, unknown 116
  - distribution: pass 2896, unknown 89, miss 15
  - version_match: na 1962, pass 949, unknown 89
  - setup: pass 2610, miss 390
  - active: pass 2950, miss 50
  - recent: pass 2852, partial 148

## Invariants: all hold

## Independent re-check of 186 sampled servers
- Results compared: 696; agree: 695; disagree: 1 (0.1%)
- Source-ownership disagreements (zero tolerance): 0

### [score >= 90] com.fidensa/mcp-server: score 92 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@fidensa/mcp-server@0.4.1: scanner=True independent=True
  - OK docs_page: scanner=None independent=False
  - OK security_txt: scanner=False independent=False

### [score >= 90] app.motiontone/motiontone: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] info.astroway/vedic: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score >= 90] io.github.mrfentmen/grocery-list-tracker-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@mrfentmen/grocery-list-tracker-mcp@1.0.0: scanner=True independent=True

### [score >= 90] io.github.CloudCorpRecords/safesignal: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@reneturcios/safesignal@0.1.0: scanner=True independent=True

### [score >= 90] io.github.emazaheri/ios-agent: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:ios-mcp==0.6.0: scanner=True independent=True

### [score >= 90] ai.askadia/askadia: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] com.agora402/agora402: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.domdomegg/google-documents-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:google-documents-mcp@1.2.0: scanner=True independent=True
  - OK npm:google-documents-mcp@1.2.0: scanner=True independent=True

### [score >= 90] ai.getelo/elo-commons: score 99 (coverage 81%)
- namespace=pass, source_link=pass, ownership=pass, docs=unknown, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=pass, recent=pass

### [score >= 90] io.github.ameyxd/petromcp: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:petroleum-mcp==0.8.1: scanner=True independent=True

### [score >= 90] dev.workers.pomlabs.pom-data-api/tiktok-shop-brazil-scraper: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score >= 90] io.github.mrfentmen/car-seat-safety-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@mrfentmen/car-seat-safety-mcp@1.0.0: scanner=True independent=True

### [score >= 90] com.coverage-rights/coverage-rights: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] com.corpole/requirements: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] com.agoreta.tonight/whats-on-tonight: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] me.manylives/paid-tools: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='javascript/paid-tools/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:manylives-paid-tools@0.2.1: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] org.litote/errance: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK docs_page: scanner=True independent=True

### [score >= 90] io.github.Byggarepop/unwritten: score 94 (coverage 80%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [score >= 90] io.github.crissyfield/super-trouper: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@crissyfield/super-trouper@0.5.1: scanner=True independent=True

### [score >= 90] ai.flowmingo/flowmingo: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score >= 90] io.github.inviti8/obolus: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:obolus==0.2.3: scanner=True independent=True

### [score >= 90] com.secondappraisal/total-loss-intake: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score >= 90] io.github.mrfentmen/registrar-compare-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@mrfentmen/registrar-compare-mcp@1.0.0: scanner=True independent=True

### [score >= 90] io.github.Continuum-AI-Corp/orcarouter-mcp: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.de.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@orcarouter/mcp@1.1.5: scanner=True independent=True

### [score >= 90] io.github.martinPisacreta/textokit-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:textokit-mcp@0.1.2: scanner=True independent=True

### [score >= 90] io.github.Servosity/sophos-central-mcp: score 99 (coverage 80%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='skills/sophos-central/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='skills/sophos-central/CHANGELOG.md' independent='skills/sophos-central/CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [score >= 90] io.github.pipeworx-io/ga-medicaid-rates: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='pipeworx-io/.github/SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@pipeworx/mcp-ga-medicaid-rates@0.1.0: scanner=True independent=True

### [score >= 90] io.github.Geornaden/datev-buchungsstapel-extf-mcp: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True

### [score >= 90] dev.parsehub/parsehub: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score >= 90] io.github.mrslbt/paypay-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:paypay-mcp@0.2.1: scanner=True independent=True

### [score >= 90] io.github.cocoindex-io/cocoindex-code: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:cocoindex-code==0.2.44: scanner=True independent=True

### [score >= 90] io.github.pipeworx-io/cbioportal: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='pipeworx-io/.github/SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@pipeworx/mcp-cbioportal@0.2.1: scanner=True independent=True

### [score >= 90] io.github.sepehr071/jabama-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK pypi:jabama-mcp==0.5.3: scanner=True independent=True

### [score >= 90] io.github.siopenany/macro-economic-research-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='packages/macro-economic-research-mcp/README.md' independent='README.md'
  - OK license_file: scanner='packages/macro-economic-research-mcp/LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@openanysi/macro-economic-research-mcp@0.1.3: scanner=True independent=True

### [score 60-89] io.github.Wchampe/ac-jobs: score 60 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK pypi:ac-jobs-mcp==0.1.1: scanner=True independent=True

### [score 60-89] com.mypetdance/templates: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.usefulapi/planyo: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/planyo/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True

### [score 60-89] je.gallery/gallery-magazine: score 61 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner=None independent=None
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.Radarbg/whale-tracker: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] io.github.sendnf/sendnf: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.sadri-dridi/http-102: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.saulius876-lgtm/pinterest: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] io.tooloracle/agentguard: score 61 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score 60-89] travel.ourway/camino-de-santiago: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.es.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] vn.lawgical/legal: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.byjg/docs: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner='byjg/.github/SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] plus.plat/assistant: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score 60-89] co.pulselake/simulation-research: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] ai.smithery/infranodus-mcp-server-infranodus: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None

### [score 60-89] io.github.GeminiGeorge22/eu-ted-tenders-mcp: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/eu-ted-tenders-mcp/README.md' independent='README.ar.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] com.atom/premium-domains: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.5zjk5/colorwaykit: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.orbotshq/google-trends-scraper: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] org.fineproxy/mcp: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] solutions.efficio/bidup: score 65 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.auburnduke/charterbench: score 60 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:charterbench-mcp@0.5.0: scanner=True independent=True

### [score 60-89] ro.simoshop/catalog: score 87 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False

### [score 60-89] io.github.JusticeUA/slovenia-company-check: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score 60-89] pro.wrench/vehicle-check: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score 60-89] dev.tcgapi/tcgapi: score 65 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] com.skitransferquotes/site: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score 60-89] io.usefulapi/routific: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/routific/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True

### [score 60-89] io.github.kulybaba/weather-mcp: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@kulybaba/mcp-weather-server@0.0.3: scanner=True independent=True

### [score 60-89] com.sellphysicaltherapydatatoai/site: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [score 60-89] io.github.sadri-dridi/ticker-ok: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.github.CleanScrape/reviews: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/reviews/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] io.usefulapi/castle: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/castle/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True

### [score 60-89] io.github.physics-star-cat/databutler-tax: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score 60-89] uk.co.diningco/site: score 65 (coverage 94%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score < 60] io.github.mrfentmen/swetrix-mcp: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:swetrix-mcp@1.0.1: scanner=True independent=True

### [score < 60] io.github.CYAN-ECLIPSE-TECHNOLOGIES-LLC/eclipse-awardline-mcp: score 35 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=miss, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [score < 60] io.github.agentgate-builder/x402-url-to-markdown: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.pagecraftAPI/hacker-news-scraper: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Tlalvarez/auxiliar-mcp: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:auxiliar-mcp@0.22.1: scanner=True independent=True

### [score < 60] io.github.huangjunsong404-crypto/china-nmpa-udi: score 41 (coverage 94%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [score < 60] io.github.gishh/aipricinghub: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Evozim/rules-gen: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.ticmtack/topbudget: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.aikts/yandex-tracker-mcp: score 53 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK pypi:yandex-tracker-mcp==0.11.0: scanner=True independent=True

### [score < 60] io.github.brain-bbqs/neuro: score 49 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:4
  - OK repo_public: scanner=False independent=False
  - OK npm:@brain-bbqs/neuro-mcp@1.0.0: scanner=True independent=True

### [score < 60] io.github.pagecraftAPI/remote-jobs-scraper: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.J0401/tx-hub-certified: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.pagecraftAPI/dns-lookup: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.theluckystrike/fema-disaster-declarations-aid-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.igorkazazic1989/beleg2datev-mcp: score 50 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:beleg2datev-mcp@1.0.2: scanner=True independent=True

### [score < 60] io.github.mrfentmen/independent-reserve-mcp: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:independent-reserve-mcp@1.0.0: scanner=True independent=True

### [score < 60] io.github.moxiespirit/curistat-mcp: score 52 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK pypi:curistat_mcp==0.1.0: scanner=True independent=True

### [score < 60] io.github.fulminate-io/knowledge-mcp: score 35 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=miss, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [score < 60] io.github.theluckystrike/polymarket-event-odds-api-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] ai.smithery/luminati-io-brightdata-mcp: score 52 (coverage 94%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:4
  - OK repo_public: scanner=False independent=False

### [score < 60] io.github.theluckystrike/rcsb-pdb-protein-structures-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.pagecraftAPI/uk-lead-suite: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.lordbasilaiassistant-sudo/thryx-portfolio: score 49 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=unknown, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK npm:@thryx/portfolio-mcp-server@1.0.0: scanner=True independent=True

### [score < 60] io.github.pcp183/met-weather: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Yveshby27/brick-bacnet-mcp: score 57 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK pypi:brick-bacnet-mcp==0.1.0a2: scanner=True independent=True

### [score < 60] io.github.fema282/qa-ui-verifier: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.pavel-tashev/sitemap-url-extractor: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.Personaz1/moneychange: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [score < 60] io.github.6mickswagger9/mytollbooth-calendar-mcp: score 53 (coverage 95%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=pass, security=unknown, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK npm:mytollbooth-calendar-mcp@0.0.2: scanner=True independent=True

### [score < 60] io.github.theluckystrike/belgium-elia-power-grid-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.mrfentmen/supabase-mcp: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:@mrfentmen/supabase-mcp@1.1.0: scanner=True independent=True

### [score < 60] io.github.theluckystrike/chicago-divvy-gbfs-mobility-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [score < 60] io.github.hartemyaakoub/ambulancedz-mcp: score 55 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:@tkawen/ambulancedz-mcp@2.0.1: scanner=True independent=True

### [score < 60] io.github.J0401/us-code-violations: score 56 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] guru.dandy/dandy: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] rsvp.hearth/hearth: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.europebeachmap/beachmap: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.jesleytassili-glitch/brazil-tax-cnpj-pncp-mcp: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.yiddit/listings: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] il.co.zngspa/docs: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.bookitngo.api/zoe: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.Synexiom-Labs/nodiom-cloud: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ai.thetickeris/agent-rail: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.369369yz-collab/meter369: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] app.launchshots/launchshots: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] es.negociosdigitalesonline/campamento: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.gpuclusterlease/site: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] com.olyport/nhtsa: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.theluckystrike/identifiers-org-biomedical-mcp: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.nolamechanic/booking: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.zenlee123/ppt-ai-api: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.mishingo/renewalmath-pricing: score 47 (coverage 94%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] ai.snapdub/snapdub: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] io.github.lintlab/screenshot-diff: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] io.usefulapi/safefood-360: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='servers/safefood-360/README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True

### [hosted (remote only)] com.giasgiraffes/gias-giraffes: score 100 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] io.github.LouisVanh/tutoring: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] io.github.johnisanerd/linkedin-post-search: score 83 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [hosted (remote only)] com.getalomo/dev-utils: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] app.withnoi/noi: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] org.memoryapi/health: score 71 (coverage 100%)
- namespace=pass, source_link=miss, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.sadri-dridi/via-n: score 72 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=miss, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] cc.halite/recipes: score 81 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.vextcad/vextcad: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.junct-bot/aave-mcp: score 80 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=pass, recent=partial:7
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True

### [hosted (remote only)] dev.shipfacts/shipfacts: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] io.github.localseodata/apple-bing: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] com.creditdrivepro.www/auto-finance: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [hosted (remote only)] nl.glittr/seo-checks: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=pass, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [deprecated] studio.veena/veena: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=False independent=False

### [deprecated] com.meridianlabssoftware/competitor-keywords: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] work.agentexchange.tooldrift/monitor: score 92 (coverage 81%)
- namespace=pass, source_link=pass, ownership=pass, docs=unknown, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=miss, recent=pass

### [deprecated] io.github.ygfalcon/coinlight: score 69 (coverage 81%)
- namespace=pass, source_link=pass, ownership=miss, docs=unknown, setup=pass, license=na, versions=na, security=unknown, distribution=pass, version_match=na, active=miss, recent=pass

### [deprecated] eu.ansvar/us-law-mcp: score 47 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=partial:7
  - OK repo_public: scanner=False independent=False
  - OK npm:@ansvar/us-law-mcp@0.1.1: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] dev.pages.scrapemole/wiki: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.proteuscrypto/wapliss: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] ai.joinparley/parley: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.sustany/alcbar-match: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.Soflutionltd/flintrail: score 94 (coverage 80%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=unknown, version_match=unknown, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True

### [deprecated] io.github.mr-rahulmaurya/NOC.McpServer: score 69 (coverage 80%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=unknown, version_match=unknown, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=False independent=False

### [deprecated] com.modevc/firm-bdc-venture-capital: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.CSOAI-ORG/currency-converter-ai-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:currency-converter-ai-mcp==1.0.11: scanner=True independent=True

### [deprecated] com.meridianlabssoftware/eu-uk-tenders-scraper: score 62 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.zhouchungong/realurls: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='mcp/README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@realurls/mcp@0.1.5: scanner=True independent=True

### [deprecated] com.modevc/firm-khosla-ventures: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] com.flatlandfi/flatland: score 58 (coverage 95%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=unknown, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK npm:flatland-client@0.1.4: scanner=True independent=True
  - OK docs_page: scanner=False independent=False
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.CSOAI-ORG/agent-audit-logger-mcp: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:agent-audit-logger-mcp==1.1.10: scanner=True independent=True

### [deprecated] io.github.jordanburke/temporal-mcp-server: score 50 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:temporal-mcp-server@0.3.1: scanner=True independent=True

### [deprecated] io.github.iVamsi/droidagentkit: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:@droidagentkit/launcher@0.2.6-alpha: scanner=True independent=True

### [deprecated] com.terudo/docs: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.ChrisChinchilla/vale-mcp: score 90 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='readme.md' independent='readme.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK npm:vale-mcp@0.4.1: scanner=True independent=True

### [deprecated] com.sudowhizzy/sudowhizzy: score 78 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=miss, versions=miss, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] com.modevc/firm-left-lane-capital: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] com.lotscommerce/lotscommerce: score 94 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] com.thenextgennexus/reddit-mcp-server: score 75 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=True independent=True

### [deprecated] io.github.akihidem/hands-for-agents: score 50 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.meltingpixelsai/harvey-intel: score 85 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner=None independent=None
  - OK security_file: scanner=None independent=None
  - OK changelog_file: scanner=None independent=None
  - OK ownership: scanner=True independent=True
  - OK npm:@meltingpixels/harvey-intel@1.0.0: scanner=True independent=True

### [deprecated] io.diagrid/catalyst: score 89 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=miss, security=pass, distribution=pass, version_match=na, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner=None independent=None
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] dk.elbilkompas/elbildata: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] dev.pages.scrapemole/social: score 69 (coverage 100%)
- namespace=pass, source_link=pass, ownership=miss, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] io.github.aashishmahajan/kube-noob: score 95 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=pass, versions=pass, security=pass, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=True independent=True
  - OK readme: scanner='README.md' independent='README.md'
  - OK license_file: scanner='LICENSE' independent='LICENSE'
  - OK security_file: scanner='SECURITY.md' independent='SECURITY.md'
  - OK changelog_file: scanner='CHANGELOG.md' independent='CHANGELOG.md'
  - OK ownership: scanner=True independent=True
  - OK pypi:kube-noob==0.7.1: scanner=True independent=True

### [deprecated] work.agentexchange/measured-data: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] com.picaos/mcp: score 50 (coverage 100%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=pass, versions=pass, security=miss, distribution=pass, version_match=pass, active=miss, recent=pass
  - OK repo_public: scanner=False independent=False
  - OK npm:@picahq/mcp@2.0.3: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [deprecated] com.modevc/firm-menlo-ventures: score 88 (coverage 100%)
- namespace=pass, source_link=pass, ownership=pass, docs=pass, setup=pass, license=na, versions=na, security=miss, distribution=pass, version_match=na, active=miss, recent=pass
  - OK docs_page: scanner=True independent=True
  - OK security_txt: scanner=False independent=False

### [pending (no score)] io.github.argoness-prime/ue5-doctor: score None (coverage 75%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/duplicate-invoice-check: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/pivot: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.wayfarer6/vamp-mcp-macos: score None (coverage 75%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/pdf-merge-split-stamp-extract-pages: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.demorphed6-lgtm/planomy-mcp: score None (coverage 75%)
- namespace=pass, source_link=miss, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] com.bestremotetools/calendar-ics-events-free-busy: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False
  - DIFF docs_page: scanner=None independent=True
  - OK security_txt: scanner=False independent=False
  - **1 disagreement(s)**

### [pending (no score)] io.github.theluckystrike/amortization: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.spleyapp/oracle-guard-mcp: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.theluckystrike/billing-docs: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

### [pending (no score)] io.github.alphaparkinc/genpark-prompt-drift-semantic-fingerprint-skill: score None (coverage 75%)
- namespace=pass, source_link=pass, ownership=miss, docs=miss, setup=miss, license=miss, versions=unknown, security=miss, distribution=unknown, version_match=unknown, active=pass, recent=pass
  - OK repo_public: scanner=False independent=False

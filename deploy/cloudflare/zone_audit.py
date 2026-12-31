"""Read the synthfide.com zone settings that decide whether agents, crawlers and scripts reach the site.

  python zone_audit.py           prints each setting, the value it should have, and whether it does
Needs CLOUDFLARE_API_TOKEN with Zone Settings: Read (Bot Management: Read for the bot settings).
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import routes  # noqa: E402

# setting id -> (wanted value, why)
WANT = {
    "browser_check": (
        "off",
        "Browser Integrity Check answers 403 (error 1010) to plain HTTP clients such as Python's urllib",
    ),
    "security_level": (("essentially_off", "low", "medium"), "higher levels put challenge pages in front of agents"),
    "challenge_ttl": (None, ""),
    "ssl": (("full", "strict"), "the site has no origin; Full keeps a fallback to GitHub Pages encrypted"),
    "always_use_https": ("on", "plain-HTTP links upgrade to HTTPS"),
    "min_tls_version": (("1.0", "1.2"), ""),
    "automatic_https_rewrites": ("on", ""),
    "email_obfuscation": ("off", "rewrites e-mail addresses in pages, which changes the bytes agents read"),
    "rocket_loader": ("off", "rewrites scripts in pages"),
    "server_side_exclude": ("off", "can remove parts of pages for some visitors"),
    "hotlink_protection": ("off", "would block score cards and badges embedded in other sites"),
    "development_mode": ("off", ""),
    "brotli": ("on", ""),
    "http3": ("on", ""),
}


def main():
    z = routes.zone_id()
    got = {s["id"]: s.get("value") for s in routes.call("GET", f"/zones/{z}/settings")["result"]}
    bad = 0
    for k, (want, why) in WANT.items():
        v = got.get(k)
        ok = want is None or (v in want if isinstance(want, tuple) else v == want)
        bad += not ok
        print(f"{'ok ' if ok else 'FIX'} {k} = {json.dumps(v)}" + ("" if ok else f"  (want {want}: {why})"))
    try:
        b = routes.call("GET", f"/zones/{z}/bot_management")["result"]
        for k in (
            "fight_mode",
            "ai_bots_protection",
            "crawler_protection",
            "enable_js",
            "is_robots_txt_managed",
            "sbfm_definitely_automated",
            "sbfm_likely_automated",
            "sbfm_verified_bots",
        ):
            if k in b:
                print(f"    bot_management.{k} = {json.dumps(b[k])}")
    except SystemExit as e:
        print("    bot_management not readable:", e)
    for phase in ("http_request_firewall_custom", "http_request_firewall_managed", "http_ratelimit"):
        try:
            r = routes.call("GET", f"/zones/{z}/rulesets/phases/{phase}/entrypoint")["result"]
            print(
                f"    rules {phase}: "
                + "; ".join(
                    f"{x.get('action')} {x.get('expression', '')[:80]} enabled={x.get('enabled')}"
                    for x in r.get("rules", [])
                )
                or "none"
            )
        except SystemExit as e:
            print(f"    rules {phase}: {str(e)[:120]}")
    print(f"{bad} settings to change")


if __name__ == "__main__":
    if sys.argv[1:2] == ["set"]:  # python zone_audit.py set browser_check off
        z = routes.zone_id()
        print(routes.call("PATCH", f"/zones/{z}/settings/{sys.argv[2]}", {"value": sys.argv[3]})["result"])
    else:
        main()

"""Production public addresses (domain plan 2026-12-08, D-2).

The app moved from the Firebase default host to thinkgrow.kr. The old hosts stay
connected and send visitors to the new address; nothing here talks to the network.
"""
PROJECT = "schoolclassscorecheck"
PUBLIC_ORIGIN = "https://thinkgrow.kr"
LEGACY_HOSTS = (PROJECT + ".web.app", PROJECT + ".firebaseapp.com")
LEGACY_ORIGIN = "https://" + LEGACY_HOSTS[0]
GAME_ORIGIN = "https://play.thinkgrow.kr"
OIDC_ISSUER = PUBLIC_ORIGIN + "/api/oidc"

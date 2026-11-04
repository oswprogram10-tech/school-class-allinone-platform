"""Create the online receipt signing key for installed-app submissions.

Generates a new Ed25519 seed in memory, stores it only in a new Secret Manager
secret, and grants the offline runtime read access. The seed is never printed
or written to disk. Prints the public metadata that goes into the app policy
(`release/native-policy.json` `online_receipt_keys`) and the rollout arguments.

Default is a read-only plan; --apply creates the secret. An existing secret is
never overwritten.
"""
import argparse
import base64
import hashlib
import json
import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.firebase_deploy import Client, PROJECT, RUNTIME, bind

HOST = "secretmanager.googleapis.com"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--key-id", required=True, help="e.g. offline-receipt-20261105")
    p.add_argument("--apply", action="store_true")
    args = p.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", args.key_id):
        p.error("invalid key id")
    secret = "thinkgrow-" + args.key_id
    name = f"projects/{PROJECT}/secrets/{secret}"
    client = Client()
    if client.optional(HOST, "/v1/" + name):
        raise SystemExit(f"{name} already exists; choose a new key id")
    plan = {"secret": name, "key_id": args.key_id, "runtime_accessor": RUNTIME}
    if not args.apply:
        print(json.dumps({"plan": plan}, ensure_ascii=False))
        return
    seed = secrets.token_bytes(32)
    public = Ed25519PrivateKey.from_private_bytes(seed).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    public_b64 = base64.b64encode(public).decode("ascii")
    fingerprint = hashlib.sha256(public).hexdigest()
    label = {"purpose": "offline-receipt", "public-fingerprint": fingerprint[:63]}
    client.request(HOST, f"/v1/projects/{PROJECT}/secrets?secretId={secret}", "POST",
                   {"replication": {"automatic": {}}, "labels": label})
    seed_text = base64.b64encode(seed).decode("ascii")
    result = client.request(HOST, "/v1/" + name + ":addVersion", "POST",
                            {"payload": {"data": base64.b64encode(seed_text.encode("ascii")).decode("ascii")}})
    del seed, seed_text
    version = result["name"].split("/")[-1]
    bind(client, HOST, "/v1/" + name, "roles/secretmanager.secretAccessor", "serviceAccount:" + RUNTIME, "GET")
    print(json.dumps({
        "secret": name, "version": version, "key_id": args.key_id,
        "public_key": public_b64, "public_fingerprint": fingerprint,
        "native_policy_online_receipt_keys": {args.key_id: public_b64},
        "rollout_args": ["--receipt-secret", secret, "--receipt-secret-version", version,
                         "--receipt-key-id", args.key_id],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Verify the latest public stable release with the public key only."""
import base64
import importlib.util
import json
from pathlib import Path
import plistlib
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET

spec = importlib.util.spec_from_file_location("public", Path(__file__).with_name("publish-public-release.py"))
public = importlib.util.module_from_spec(spec)
spec.loader.exec_module(public)
SOURCE = public.SOURCE
RELEASES = "https://github.com/" + SOURCE + "/releases/"
FEEDS = "https://raw.githubusercontent.com/" + SOURCE + "/update-feeds/"
KEY = plistlib.loads((public.ROOT / "scripts/Info.plist").read_bytes())["LeonardoUpdatePublicKey"]


def get(url):
    return subprocess.check_output(["curl", "-qfsSL", "--proto", "=https", "--proto-redir", "=https",
                                    "--retry", "3", "--max-time", "180", url])


def verify_bytes(data, signature):
    if len(base64.b64decode(signature, validate=True)) != 64:
        raise ValueError("Malformed signature")
    subprocess.run(["node", "-e", """
        const {verify, createPublicKey} = require('node:crypto')
        const key = createPublicKey({format:'jwk', key:{
            kty:'OKP', crv:'Ed25519', x:Buffer.from(process.argv[1],'base64').toString('base64url')
        }})
        if (!verify(null, require('node:fs').readFileSync(0), key,
                    Buffer.from(process.argv[2], 'base64'))) process.exit(1)
    """, KEY, signature], input=data, check=True)


def verify(directory):
    feed = directory / "appcast.xml"
    feed.write_bytes(get(RELEASES + "latest/download/appcast.xml"))
    version = ET.parse(feed).findtext("./channel/item/" + public.feeds.SPARKLE + "shortVersionString", "")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[1-9][0-9]*", version):
        raise ValueError("Invalid version")
    tag = "v" + version
    tree = public.verify_feed(feed, tag, "stable")
    item = tree.find("./channel/item")
    enclosure = item.find("enclosure")
    archive = directory / ("LeonardoMD-" + version + ".zip")
    archive.write_bytes(get(RELEASES + "latest/download/" + archive.name))
    if archive.stat().st_size != int(enclosure.attrib["length"]) or get(enclosure.attrib["url"]) != archive.read_bytes():
        raise ValueError("Stable download or length mismatch")
    verify_bytes(archive.read_bytes(), enclosure.attrib[public.feeds.SPARKLE + "edSignature"])
    payload, info = public.proofs.publication(archive, version)
    if (info["LeonardoUpdatePublicKey"] != KEY or info["SUPublicEDKey"] != KEY
            or info["CFBundleIdentifier"] != "eu.pinedatec.LeonardoMD"
            or info["SUFeedURL"] != RELEASES + "latest/download/appcast.xml"
            or info["LeonardoStableFeedURL"] != info["SUFeedURL"]
            or info["LeonardoBetaFeedURL"] != FEEDS + "beta/appcast.xml"):
        raise ValueError("Package identity, trust root or subscription mismatch")
    if int(payload["build"]) <= 2633:
        payload["repository"] = "PinedaTec-EU/LeonardoMD"
    proof = json.loads(get(FEEDS + "maturity/" + tag + ".json"))
    raw = base64.b64decode(proof["payload"], validate=True)
    verify_bytes(raw, proof["signature"])
    if json.loads(raw) != payload:
        raise ValueError("Signed proof does not identify this installation")
    subscription = ET.fromstring(get(FEEDS + "beta/appcast.xml"))
    matching = [i for i in subscription.findall("./channel/item")
                if i.findtext(public.feeds.SPARKLE + "version") == payload["build"]]
    if (len(matching) != 1 or matching[0].get(public.feeds.LEONARDO + "channel") != "stable"
            or matching[0].find("enclosure").attrib != enclosure.attrib):
        raise ValueError("Beta subscription does not include stable")
    public.feeds.validate_sparkle_channel(matching[0], "stable")
    print(tag, payload["archiveSHA256"], "verified anonymously")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        verify(Path(temp))

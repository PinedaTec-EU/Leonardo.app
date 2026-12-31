#!/usr/bin/env python3
"""Verify Leonardo for Mac assets and publish immutable prereleases."""
import hashlib
import importlib.util
import json
from pathlib import Path
import plistlib
import re
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "PinedaTec-EU/Leonardo.app"
TOOLS = ROOT / ".build/artifacts/sparkle/Sparkle/bin"
ACCOUNT = "LeonardoMD-stable"


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


proofs = module("publish-release-maturity")
feeds = module("verify-release-appcast")


def run(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()


def api(path):
    return json.loads(run("gh", "api", "repos/" + path))


def verify_destination(lookup):
    record = lookup(SOURCE)
    if (record.get("full_name") != SOURCE or record.get("id") != 1519207233
            or record.get("private") is not False or record.get("visibility") != "public"
            or record.get("archived") is not False or record.get("default_branch") != "main"):
        raise ValueError("Unexpected release repository or visibility")


def download_source(tag, path):
    # Never attach credentials to an appcast-supplied URL.
    run("gh", "release", "download", tag, "-R", SOURCE, "-p", path.name, "-D", path.parent)


def digest(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def verify_feed(feed, tag, channel):
    feeds.verify(feed, channel)
    tree = ET.parse(feed)
    items = tree.findall("./channel/item")
    if len(items) != 1 or len(items[0].findall("enclosure")) != 1:
        raise ValueError("Expected one release and one enclosure")
    item = items[0]
    archive = f"LeonardoMD-{tag[1:]}.zip"
    enclosure = item.find("enclosure")
    if (item.findtext(feeds.SPARKLE + "version") != tag.split(".")[-1]
            or item.findtext(feeds.SPARKLE + "shortVersionString") != tag[1:]
            or enclosure.get("url") != feeds.PREFIX + tag + "/" + archive):
        raise ValueError("Source feed does not match the requested release")
    return tree


def publish_assets(tag, paths, target):
    repo = SOURCE
    if not re.fullmatch(r"[0-9a-f]{40}", target):
        raise ValueError("An exact destination commit is required")
    refs = api(f"{repo}/git/matching-refs/tags/{tag}")
    if any(t["ref"] == "refs/tags/" + tag and t["object"]["sha"] != target for t in refs):
        raise ValueError("Public release tag points elsewhere")
    notes = paths[1]
    releases = json.loads(run("gh", "release", "list", "-R", repo, "--limit", "100",
                              "--json", "tagName,isDraft,isPrerelease"))
    prior = next((r for r in releases if r["tagName"] == tag), None)
    if not prior:
        run("gh", "release", "create", tag, "-R", repo, "--draft", "--target", target,
            "--title", "LeonardoMD " + tag[1:], "--notes-file", notes)
    remote = json.loads(run("gh", "release", "view", tag, "-R", repo,
                            "--json", "assets,isDraft,isPrerelease"))
    if run("gh", "release", "view", tag, "-R", repo, "--json",
                              "targetCommitish", "--jq", ".targetCommitish") != target:
        raise ValueError("Existing source release targets another commit")
    if not remote["isDraft"] and not remote["isPrerelease"]:
        raise ValueError("Cannot demote a public stable release")
    existing = {a["name"]: a["digest"] for a in remote["assets"]}
    allowed = {p.name for p in paths}
    if not remote["isDraft"] and existing.keys() != allowed:
        raise ValueError("Incomplete published releases cannot be repaired by uploading new assets")
    if existing.keys() - allowed:
        raise ValueError("Unexpected release asset inventory")
    for path in paths:
        if path.name in existing and existing[path.name] != digest(path):
            raise ValueError("Immutable public asset mismatch: " + path.name)
    for path in paths:
        if path.name not in existing:
            run("gh", "release", "upload", tag, "-R", repo, path)
    uploaded = json.loads(run("gh", "release", "view", tag, "-R", repo, "--json", "assets"))
    hashes = {a["name"]: a["digest"] for a in uploaded["assets"]}
    if hashes.keys() - allowed or any(hashes.get(p.name) != digest(p) for p in paths):
        raise ValueError("Uploaded assets do not match")
    if remote["isDraft"]:
        run("gh", "release", "edit", tag, "-R", repo, "--draft=false",
            "--title", "LeonardoMD " + tag[1:], "--prerelease")


def verify_identity(info):
    key = plistlib.loads((ROOT / "scripts/Info.plist").read_bytes())["LeonardoUpdatePublicKey"]
    if (info.get("SUPublicEDKey") != key or info.get("LeonardoUpdatePublicKey") != key
            or info.get("CFBundleIdentifier") != "eu.pinedatec.LeonardoMD"
            or run(TOOLS / "generate_keys", "--account", ACCOUNT, "-p") != key):
        raise ValueError("Unexpected signing identity")
    repo = SOURCE
    expected = {"SUFeedURL": f"https://github.com/{repo}/releases/latest/download/appcast.xml",
                "LeonardoStableFeedURL": f"https://github.com/{repo}/releases/latest/download/appcast.xml",
                "LeonardoBetaFeedURL": f"https://raw.githubusercontent.com/{repo}/update-feeds/beta/appcast.xml"}
    if any(info.get(k) != v for k, v in expected.items()):
        raise ValueError("Package must use public endpoints on both channels")


def verify_carried(directory, tree, tag):
    """Only reuse canonical enclosures verified against the pinned Sparkle account."""
    seen = {tag.split(".")[-1]}
    for item in tree.findall("./channel/item"):
        version = item.findtext(feeds.SPARKLE + "shortVersionString", "")
        if version == tag[1:]:
            raise ValueError("Duplicate candidate in inherited subscription")
        if not re.fullmatch(r"[0-9]+[.][0-9]+[.][1-9][0-9]*", version):
            raise ValueError("Invalid inherited version")
        build = version.split(".")[-1]
        if build in seen or item.findtext(feeds.SPARKLE + "version") != build:
            raise ValueError("Conflicting inherited build")
        seen.add(build)
        channel = item.get(feeds.LEONARDO + "channel")
        if channel not in {"stable", "beta"}:
            raise ValueError("Invalid inherited channel")
        feeds.validate_sparkle_channel(item, channel)
        archive = directory / f"LeonardoMD-{version}.zip"
        url = f"https://github.com/{SOURCE}/releases/download/v{version}/{archive.name}"
        enclosure = item.find("enclosure")
        if len(item.findall("enclosure")) != 1 or enclosure.get("url") != url:
            raise ValueError("Unexpected inherited archive")
        run("curl", "-qfsSL", "--proto", "=https", "--proto-redir", "=https", "--retry", "3", "--max-time", "180",
                "--output", archive, url)
        if archive.stat().st_size != int(enclosure.attrib["length"]):
            raise ValueError("Inherited archive length mismatch")
        run(TOOLS / "sign_update", "--account", ACCOUNT, "--verify", archive,
            enclosure.attrib[feeds.SPARKLE + "edSignature"])


def readback(url, expected):
    # No gh credentials or local curl configuration. CDN staleness must fail closed.
    public = subprocess.check_output(["curl", "-qfsSL", "--proto", "=https", "--proto-redir", "=https", "--retry", "3",
                                      "--max-time", "180", url])
    if public != expected.read_bytes():
        raise ValueError(f"Anonymous readback failed for {url}. Check CDN propagation and retry.")

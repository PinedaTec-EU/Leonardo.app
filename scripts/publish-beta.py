#!/usr/bin/env python3
"""Publish a prepared Mac beta to Leonardo.app from the signing Mac."""
import argparse
import base64
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET

spec = importlib.util.spec_from_file_location("public_release", Path(__file__).with_name("publish-public-release.py"))
public = importlib.util.module_from_spec(spec)
spec.loader.exec_module(public)
SOURCE = public.SOURCE
ROOT = public.ROOT
run = public.run
api = public.api
FEED = SOURCE + "/contents/beta/appcast.xml"


def verify_source(tag, sha):
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[1-9][0-9]*", tag) or not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise ValueError("An exact version and source SHA are required")
    if (run("git", "rev-parse", "HEAD", cwd=ROOT) != sha
            or run("git", "status", "--porcelain", cwd=ROOT)
            or (ROOT / "version.nfo").read_text().strip() != tag[1:]):
        raise ValueError("Use the clean, materialized release checkout")
    state = json.loads((ROOT / "deploy/version/version.yaml").read_text())
    if (state["current_version"] != tag[1:] or not state["applied"]
            or state["applied"][-1]["to_version"] != tag[1:]):
        raise ValueError("Release requires an applied ledger version")
    if any((ROOT / "deploy/version/entries").glob("*.yaml")):
        raise ValueError("Pending version entries cannot be published")
    if api(SOURCE + "/compare/" + sha + "...main")["status"] not in ("ahead", "identical"):
        raise ValueError("Source must already be on main")
    tags = api(SOURCE + "/git/matching-refs/tags/" + tag)
    if any(t["ref"] == "refs/tags/" + tag and t["object"]["sha"] != sha for t in tags):
        raise ValueError("Existing source tag does not match the candidate")


def verify_package(assets, tag, temp):
    archive = assets / f"LeonardoMD-{tag[1:]}.zip"
    notes = archive.with_suffix(".md")
    feed = assets / "appcast.xml"
    if not notes.read_text().strip():
        raise ValueError("Missing release notes")
    payload, info = public.proofs.publication(archive, tag[1:])
    public.verify_identity(info)
    if info.get("LeonardoUpdateChannel") != "beta":
        raise ValueError("Expected a beta build")
    public.verify_feed(feed, tag, "beta")
    public.module("verify-update-archive").verify(feed, assets, public.TOOLS / "sign_update", public.ACCOUNT)
    unpack = temp / "unpack"
    run("ditto", "-x", "-k", archive, unpack)
    app = unpack / "LeonardoMD.app"
    run("codesign", "--verify", "--deep", "--strict", app)
    run("xcrun", "stapler", "validate", app)
    run("spctl", "--assess", "--type", "execute", app)
    return [archive, notes, feed], payload


def combined_feed(temp, beta, tag):
    build = int(tag.split(".")[-1])
    latest = api(SOURCE + "/releases/latest")
    stable = temp / "appcast.xml"
    public.download_source(latest["tag_name"], stable)
    anchor = public.verify_feed(stable, latest["tag_name"], "stable")
    public.readback(f"https://github.com/{SOURCE}/releases/latest/download/appcast.xml", stable)
    public.verify_carried(temp, anchor, tag)
    if int(latest["tag_name"].split(".")[-1]) >= build:
        raise ValueError("A new beta must advance stable")
    previous = api(FEED + "?ref=update-feeds")
    raw = base64.b64decode(previous["content"])
    if any(int(item.text) > build for item in ET.fromstring(raw).iter(public.feeds.SPARKLE + "version")):
        raise ValueError("A newer beta is already published")
    combined = temp / "combined.xml"
    public.module("compose-beta-appcast").compose(stable, beta, combined)
    return latest["id"], previous["sha"], raw, combined.read_bytes()


def deliver(temp, tag, sha, publish):
    public.verify_destination(api)
    verify_source(tag, sha)
    assets = ROOT / "output" / ("release-" + tag[1:])
    paths, payload = verify_package(assets, tag, temp)
    latest, revision, before, after = combined_feed(temp, paths[2], tag)
    print(tag, sha, payload["archiveSHA256"], "publish:", publish)
    if not publish:
        return
    verify_source(tag, sha)
    public.publish_assets(tag, paths, sha)
    release = api(SOURCE + "/releases/tags/" + tag)
    if (api(SOURCE + "/commits/" + tag)["sha"] != sha or release["draft"]
            or release["prerelease"] is not True or release["target_commitish"] != sha):
        raise ValueError("Published beta identity mismatch")
    for path in paths:
        public.readback(f"https://github.com/{SOURCE}/releases/download/{tag}/{path.name}", path)
    public.verify_destination(api)
    if api(SOURCE + "/releases/latest")["id"] != latest:
        raise ValueError("Stable changed during publication. Recheck before retrying.")
    if before != after:
        request = {"message": "Publish beta subscription for " + tag,
                   "branch": "update-feeds", "sha": revision,
                   "content": base64.b64encode(after).decode()}
        subprocess.run(["gh", "api", "-X", "PUT", "repos/" + FEED, "--input", "-"],
                       input=json.dumps(request), text=True, stdout=subprocess.DEVNULL, check=True)
    if base64.b64decode(api(FEED + "?ref=update-feeds")["content"]) != after:
        raise ValueError("Published subscription does not match the expected feed")
    public.readback(f"https://raw.githubusercontent.com/{SOURCE}/update-feeds/beta/appcast.xml",
                        temp / "combined.xml")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--source-sha", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish", action="store_true")
    mode.add_argument("--check-source", action="store_true")
    args = parser.parse_args()
    if args.check_source:
        public.verify_destination(api)
        verify_source(args.tag, args.source_sha)
        releases = json.loads(run("gh", "release", "list", "-R", SOURCE, "--limit", "100", "--json", "tagName"))
        if (any(r["tagName"] == args.tag for r in releases) or
                any(t["ref"] == "refs/tags/" + args.tag for t in api(SOURCE + "/git/matching-refs/tags/" + args.tag))):
            parser.error("Use publish-beta.py to resume an existing tag without rebuilding")
        raise SystemExit(0)
    with tempfile.TemporaryDirectory() as tmp:
        deliver(Path(tmp), args.tag, args.source_sha, args.publish)

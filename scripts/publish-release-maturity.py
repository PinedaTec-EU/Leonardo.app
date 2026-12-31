#!/usr/bin/env python3
"""Authenticate installed stable maturity after successful exact-artifact promotion.

Runs on the maintainer Mac; Sparkle reads the existing signing key from Keychain.
Keep the stable feed mirror current without changing the package or release.
"""
import argparse
import base64
import hashlib
import json
import plistlib
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

REPOSITORY = "PinedaTec-EU/Leonardo.app"
SPARKLE = "{http://www.andymatuschak.org/xml-namespaces/sparkle}"
ROOT = Path(__file__).resolve().parent.parent


def publication(archive, version):
    """Bind the signed assertion to the exact executable in the published ZIP."""
    with zipfile.ZipFile(archive) as package:
        plist_name = "LeonardoMD.app/Contents/Info.plist"
        names = package.namelist()
        if names.count(plist_name) != 1:
            raise ValueError("Expected exactly one application plist")
        info = plistlib.loads(package.read(plist_name))
        executable = info.get("CFBundleExecutable")
        if not isinstance(executable, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", executable):
            raise ValueError("Invalid application executable")
        executable_name = f"LeonardoMD.app/Contents/MacOS/{executable}"
        seal_name = "LeonardoMD.app/Contents/_CodeSignature/CodeResources"
        if names.count(seal_name) != 1:
            raise ValueError("Expected exactly one signed resource seal")
        if names.count(executable_name) != 1:
            raise ValueError("Expected exactly one application executable")
        if (info.get("CFBundleShortVersionString") != version
                or info.get("CFBundleVersion") != version.split(".")[-1]
                or info.get("LeonardoUpdateChannel") not in {"beta", "stable"}):
            raise ValueError("Package identity does not match release")
        with Path(archive).open("rb") as source:
            archive_digest = hashlib.file_digest(source, "sha256").hexdigest()
        payload = {"schema": 1, "repository": REPOSITORY, "version": version,
                   "build": info["CFBundleVersion"], "channel": "stable",
                   "archiveSHA256": archive_digest,
                   "resourceSealSHA256": hashlib.sha256(package.read(seal_name)).hexdigest(),
                   "executableSHA256": hashlib.sha256(package.read(executable_name)).hexdigest()}
    return payload, info


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def require_latest(release, directory, archive_name):
    tag = release["tag_name"]
    latest = json.loads(run("gh", "api", f"repos/{REPOSITORY}/releases/latest"))
    commit = json.loads(run("gh", "api", f"repos/{REPOSITORY}/commits/{tag}"))
    receipt = json.loads((directory / "stable-promotion.json").read_text())
    request = receipt["request"]
    if (int(tag.split(".")[-1]) <= 2633 or latest["id"] != release["id"]
            or latest["tag_name"] != tag or latest["draft"] or latest["prerelease"]
            or receipt["release_id"] != release["id"] or receipt["from_channel"] != "beta"
            or receipt["to_channel"] != "stable" or request["repository"] != REPOSITORY
            or request["beta_tag"] != tag or request["version"] != tag[1:]
            or request["source_sha"] != commit["sha"] or release["target_commitish"] != commit["sha"]
            or receipt["artifacts"][archive_name] != hashlib.sha256((directory / archive_name).read_bytes()).hexdigest()):
        raise ValueError("Expected the latest accepted promotion receipt, tag and unchanged ZIP")


def update_mirror(directory, tag):
    endpoint = f"repos/{REPOSITORY}/contents/stable/appcast.xml"
    current = json.loads(run("gh", "api", endpoint + "?ref=update-feeds"))
    expected = (directory / "appcast.xml").read_bytes()
    previous = base64.b64decode(current["content"])
    if previous != expected:
        if any(int(v.text) >= int(tag.split(".")[-1]) for v in ET.fromstring(previous).iter(SPARKLE + "version")):
            raise ValueError("Refusing to overwrite an equal or newer stable feed")
        request = directory / "mirror.json"
        request.write_text(json.dumps({"branch": "update-feeds", "sha": current["sha"],
            "message": f"Mirror the verified stable feed for {tag}", "content": base64.b64encode(expected).decode()}))
        run("gh", "api", "--method", "PUT", endpoint, "--input", str(request))
        if base64.b64decode(json.loads(run("gh", "api", endpoint + "?ref=update-feeds"))["content"]) != expected:
            raise ValueError("Stable mirror differs from release")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--account", default="LeonardoMD-stable")
    parser.add_argument("--issue-number", type=int, required=True, help="Canonical acceptance issue for the publication commit")
    parser.add_argument("--publish", action="store_true", help="Publish verified proof on update-feeds without changing release assets")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.[1-9][0-9]*", args.tag):
        parser.error("An exact numeric tag is required")
    if args.issue_number <= 0:
        parser.error("A positive canonical issue number is required")
    if args.output.exists():
        parser.error("Output already exists; preserve the previous evidence")
    version = args.tag[1:]
    endpoint = f"repos/{REPOSITORY}/releases/tags/{args.tag}"
    release = json.loads(run("gh", "api", endpoint))
    if release["draft"] or release["prerelease"] or release["tag_name"] != args.tag:
        raise ValueError("Only an already published stable release can be authenticated")
    tools = ROOT / ".build/artifacts/sparkle/Sparkle/bin"
    with tempfile.TemporaryDirectory(prefix="leonardo-maturity-") as directory:
        directory = Path(directory)
        archive_name = f"LeonardoMD-{version}.zip"
        for name in (archive_name, "appcast.xml", "stable-promotion.json"):
            run("gh", "release", "download", args.tag, "--repo", REPOSITORY,
                "--pattern", name, "--dir", str(directory))
        require_latest(release, directory, archive_name)
        payload, info = publication(directory / archive_name, version)
        trusted = plistlib.loads((ROOT / "scripts/Info.plist").read_bytes())["LeonardoUpdatePublicKey"]
        if (info.get("SUPublicEDKey") != trusted or info.get("LeonardoUpdatePublicKey") != trusted
                or run(str(tools / "generate_keys"), "--account", args.account, "-p") != trusted):
            raise ValueError("Signing account/package does not match pinned trust root")
        run("python3", str(ROOT / "scripts/verify-release-appcast.py"), str(directory / "appcast.xml"), "stable")
        items = ET.parse(directory / "appcast.xml").findall("./channel/item")
        matching = [item for item in items if item.findtext(SPARKLE + "version") == payload["build"]]
        if len(matching) != 1:
            raise ValueError("Expected one stable appcast item for this package")
        item = matching[0]
        enclosure = item.find("enclosure")
        expected_url = f"https://github.com/{REPOSITORY}/releases/download/{args.tag}/{archive_name}"
        if (item.find(SPARKLE + "channel") is not None or enclosure is None
                or enclosure.get("url") != expected_url
                or int(enclosure.get("length", "-1")) != (directory / archive_name).stat().st_size):
            raise ValueError("Stable appcast does not bind the expected archive")
        run(str(tools / "sign_update"), "--account", args.account, "--verify",
            str(directory / archive_name), enclosure.attrib[SPARKLE + "edSignature"])
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        payload_path = directory / "publication.bin"
        payload_path.write_bytes(raw)
        signature = run(str(tools / "sign_update"), "--account", args.account, "-p", str(payload_path))
        if len(base64.b64decode(signature, validate=True)) != 64:
            raise ValueError("Invalid signature output")
        run(str(tools / "sign_update"), "--account", args.account, "--verify", str(payload_path), signature)
        proof = json.dumps({"payload": base64.b64encode(raw).decode(), "signature": signature}, indent=2) + "\n"
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(proof)
        if args.publish:
            # Recheck before the external write; do not replace an existing immutable assertion.
            current = json.loads(run("gh", "api", endpoint))
            expected_assets = {a["name"]: (a["id"], a.get("digest"), a["size"]) for a in release["assets"]
                               if a["name"] in {archive_name, "appcast.xml", "stable-promotion.json"}}
            current_assets = {a["name"]: (a["id"], a.get("digest"), a["size"]) for a in current["assets"]
                              if a["name"] in {archive_name, "appcast.xml", "stable-promotion.json"}}
            if (current["id"] != release["id"] or current["draft"] or current["prerelease"]
                    or current_assets != expected_assets):
                raise ValueError("Release changed while preparing proof")
            require_latest(current, directory, archive_name)
            update_mirror(directory, args.tag)
            # The promoter owns an exact release asset inventory. Store the signed
            # assertion alongside feeds, preserving every existing branch entry.
            contents = f"repos/{REPOSITORY}/contents/maturity/{args.tag}.json"
            request = directory / "publication-request.json"
            request.write_text(json.dumps({
                "message": f"#{args.issue_number} Published: verified stable maturity for {args.tag}",
                "branch": "update-feeds", "content": base64.b64encode(proof.encode()).decode()}))
            # No sha: create only. Existing per-version proofs are never replaced.
            run("gh", "api", "--method", "PUT", contents, "--input", str(request))
            readback = json.loads(run("gh", "api", contents + "?ref=update-feeds"))
            if (readback.get("type") != "file" or readback.get("encoding") != "base64"
                    or base64.b64decode(readback["content"]) != proof.encode()):
                raise ValueError("Published proof differs from signed proof")
            run("python3", str(ROOT / "scripts/verify-public-release.py"))
        print(f"Verified stable maturity for {version}; published={args.publish}; output={args.output}")


if __name__ == "__main__":
    main()

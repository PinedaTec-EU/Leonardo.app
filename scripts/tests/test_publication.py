"""Public release and promotion boundaries, without credentials or network access."""
import base64
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

SCRIPTS = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("beta", SCRIPTS / "publish-beta.py")
beta = importlib.util.module_from_spec(spec)
spec.loader.exec_module(beta)
public = beta.public
promote = public.module("promote-beta")
SHA = "a" * 40
TAG = "v0.5.2636"
URL = f"https://github.com/{public.SOURCE}/issues/99#issuecomment-456"


def feed(build, channel):
    version = f"0.5.{build}"
    root = ET.Element("rss")
    item = ET.SubElement(ET.SubElement(root, "channel"), "item", {public.feeds.LEONARDO+"channel": channel})
    for key, value in [("version", str(build)), ("shortVersionString", version)]:
        ET.SubElement(item, public.feeds.SPARKLE + key).text = value
    if channel == "beta":
        ET.SubElement(item, public.feeds.SPARKLE + "channel").text = channel
    ET.SubElement(item, "enclosure", {"url": public.feeds.PREFIX + f"v{version}/LeonardoMD-{version}.zip",
        "length": "8", public.feeds.SPARKLE+"edSignature": base64.b64encode(b"a"*64).decode()})
    return ET.tostring(root)


class PublicationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.paths = [self.root / name for name in ("LeonardoMD-0.5.2636.zip", "LeonardoMD-0.5.2636.md", "appcast.xml")]
        for path, data in zip(self.paths, [b"new data", b"Notes", feed(2636, "beta")]):
            path.write_bytes(data)

    def test_exact_repository_and_source(self):
        identity = dict(full_name=public.SOURCE, private=False, id=1519207233, visibility="public",
                        archived=False, default_branch="main")
        public.verify_destination(lambda _: identity)
        for changes in (dict(id=1), dict(private=True), dict(archived=True), dict(full_name="another/target")):
            with self.assertRaises(ValueError):
                public.verify_destination(lambda _: identity | changes)
        with patch.object(beta, "run", return_value="b" * 40), self.assertRaises(ValueError):
            beta.verify_source(TAG, SHA)
        with patch.object(beta, "ROOT", self.root), patch.object(beta, "run", side_effect=[SHA, ""]):
            (self.root / "version.nfo").write_text(TAG[1:])
            (self.root / "deploy/version").mkdir(parents=True)
            (self.root / "deploy/version/version.yaml").write_text(json.dumps({"current_version": TAG[1:], "applied": []}))
            with self.assertRaisesRegex(ValueError, "applied ledger"):
                beta.verify_source(TAG, SHA)

    def test_beta_draft_immutable_upload_and_replay(self):
        assets = {}
        draft = True
        writes = []
        def gh(*args):
            nonlocal draft
            op = args[2]
            if op == "list":
                return json.dumps([{"tagName": TAG}] if assets else [])
            if op == "view":
                if args[-1] == ".targetCommitish":
                    return SHA
                return json.dumps({"isDraft": draft, "isPrerelease": not draft,
                                   "assets": [{"name": k, "digest": v} for k, v in assets.items()]})
            writes.append(op)
            if op == "upload":
                assets[args[-1].name] = public.digest(args[-1])
            if op == "edit":
                self.assertIn("--prerelease", args)
                self.assertEqual(len(assets), 3)
                draft = False
        with patch.object(public, "api", return_value=[]), patch.object(public, "run", side_effect=gh):
            public.publish_assets(TAG, self.paths, SHA)
            public.publish_assets(TAG, self.paths, SHA)
            self.paths[0].write_bytes(b"rebuilt")
            with self.assertRaisesRegex(ValueError, "Immutable"):
                public.publish_assets(TAG, self.paths, SHA)
            self.assertEqual(writes, ["create", "upload", "upload", "upload", "edit"])

    def test_subscription_and_concurrent_promotion(self):
        old = feed(2633, "stable")
        previous = {"sha": "prior", "content": base64.b64encode(old).decode()}
        stable = {"id": 13, "tag_name": "v0.5.2633"}
        candidate = self.root / "candidate.xml"
        candidate.write_bytes(self.paths[2].read_bytes())
        with (patch.object(beta, "api", side_effect=[stable, previous]),
              patch.object(public, "download_source", side_effect=lambda _, p: p.write_bytes(old)),
              patch.object(public, "verify_carried"), patch.object(public, "readback")):
            combined = beta.combined_feed(self.root, candidate, TAG)
            self.assertEqual(combined[:3], (13, "prior", old))
            self.assertEqual([i.get(public.feeds.LEONARDO + "channel") for i in
                ET.fromstring(combined[3]).findall("./channel/item")], ["beta", "stable"])
        with (patch.object(beta, "verify_source"), patch.object(public, "verify_destination"),
              patch.object(beta, "verify_package", return_value=(self.paths, {"archiveSHA256": "a"*64})),
              patch.object(beta, "combined_feed", return_value=combined), patch.object(public, "publish_assets"),
              patch.object(public, "readback"), patch.object(beta.subprocess, "run") as put,
              patch.object(beta, "api", side_effect=[{"target_commitish": SHA, "prerelease": True, "draft": False},
                                                       {"sha": SHA}, {"id": 14}])):
            with self.assertRaisesRegex(ValueError, "Stable changed"):
                beta.deliver(self.root, TAG, SHA, True)
            put.assert_not_called()

    def test_explicit_canonical_promotion_only(self):
        actual = promote.request(TAG, SHA, URL, "mac-2636")
        self.assertEqual(actual, {"schema_version": 1, "repository": public.SOURCE, "version": TAG[1:],
                         "beta_tag": TAG, "source_sha": SHA, "acceptance_url": URL, "request_id": "mac-2636"})
        for tag, sha, url in [(TAG, "main", URL), ("v0.5.2633", SHA, URL), (TAG, SHA, URL.replace(".app", "Xapp")),
                              (TAG, SHA, URL.split("#")[0])]:
            with self.assertRaises(ValueError):
                promote.request(tag, sha, url, "request-1")

    def test_local_files_cannot_enter_distribution(self):
        guard = public.module("check-public-tree")
        for path in (b"AGENTS.md", b".skills/local/SKILL.md", b".codex/config.toml", b".wiki/instructions",
                     b".env.local", b".local/signer"):
            self.assertTrue(guard.private_path(path))
        self.assertFalse(guard.private_path(b"plugins/leonardo-format/skills/leonardo-format/SKILL.md"))

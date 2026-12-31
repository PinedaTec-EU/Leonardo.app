# Leonardo for Mac releases

This repository owns the Mac source, numeric versions, release assets and update channels. The independent ledger starts at 0.5.2633. Existing signed packages keep their original identity. Stable clients use [the latest appcast](https://github.com/PinedaTec-EU/Leonardo.app/releases/latest/download/appcast.xml). Beta clients use [the combined subscription](https://raw.githubusercontent.com/PinedaTec-EU/Leonardo.app/update-feeds/beta/appcast.xml).

## Source and version

Open an issue-linked pull request first. Use a title such as `#42 Fixed: preserve the update channel` and one plain-text paragraph under `## Release summary`. Record successful local compilation commands with `python3 scripts/compile-and-record.py --pr-number 42 -- swift test` or `LEONARDO_SOURCE_PR=42 ./scripts/build-app.sh`. Keep that same paragraph in the `summary` field of `deploy/version/entries/42.yaml`. The JSON object contains a positive numeric `delta.build` for each successful invocation. Never edit the generated version or applied history to reserve a number.

Run `python3 -m unittest discover -s scripts/tests` and `python3 scripts/check-public-tree.py`. CI tests the Mac package without signing credentials. Maintainers with the pinned ledger engine can set `LEDGER_ENGINE_ROOT` to its clean checkout to run the ledger fixtures and `scripts/release-ledger.sh validate`. The central publisher checks eligible pull requests and consumes merged entries serially. Wait for the generated version commit on main. Check `version.nfo`, the applied PR and merge SHA in `deploy/version/version.yaml`, `deploy/release-changes.json` and `deploy/release-notes.prepared.md`. A generated version is still a development build.

## Publish a beta

Use an authorized maintainer Mac with Xcode, Python 3.11 or later, Node.js, authenticated GitHub CLI and the existing Developer ID, notary profile and Sparkle signing account. Keep signing keys in Keychain. Use a clean checkout of the exact generated commit on main. Review the prepared notes and set `RELEASE_NOTES_FILE` to the final Markdown file outside the tracked tree. Set `DEVELOPER_ID_APPLICATION` and `NOTARY_PROFILE` to the local identifiers.

```bash
export LEONARDO_CHANNEL=beta LEONARDO_NOTARIZE=1
export LEONARDO_VERSION="$(cat version.nfo)"
export LEONARDO_BUILD="$(cut -d. -f3 version.nfo)"
export SPARKLE_PUBLIC_KEY="$(/usr/libexec/PlistBuddy -c 'Print :LeonardoUpdatePublicKey' scripts/Info.plist)"
source_sha="$(git rev-parse HEAD)"
./scripts/prepare-release.sh --publish-beta "$source_sha"
```

The command checks the ledger, signs and notarizes the package, verifies the ZIP and its feeds, publishes a prerelease, checks anonymous downloads and updates the beta subscription using its previous revision. Preserve `output/release-VERSION` through acceptance. To resume an interrupted upload, run `python3 scripts/publish-beta.py --tag "v$LEONARDO_VERSION" --source-sha "$source_sha"` to check the original files, then repeat with `--publish`. Stop on conflicting digests, tags or versions. Never overwrite an existing package. If the CDN is stale, wait for the public URLs to match and retry with the same files.

## Accept and promote

1. Download the published ZIP anonymously and verify Developer ID, notarization and Gatekeeper. Verify the signed appcast and the Beta subscription. On an authorized Mac with an older installed build, preserve open documents, select Beta and test the actual update, installation and relaunch. Check the installed version, restored documents and preferences, then search again. Resolve any findings before asking the owner to accept this exact candidate.
2. Record explicit owner acceptance in a comment on the release issue in this repository. Include the validation evidence and one fenced `release-acceptance` JSON object. Set `schema_version` to 1, `repository` to `PinedaTec-EU/Leonardo.app`, `version` to the numeric version, `beta_tag` to its v-prefixed tag and `source_sha` to the full commit. Map every original asset name (ZIP, Markdown and appcast.xml) to its lowercase 64-digit SHA-256 in `artifacts`. The `checks` object must contain exactly `published_download`, `install`, `relaunch`, `update`, `developer_id`, `notarization` and `gatekeeper`. Set each to true only after verification.
3. Preview the request below. Add `--dispatch` after confirming the acceptance URL, tag, source SHA and unique request ID. The trusted publisher verifies the owner, ledger, source, tag, inventory and signature. It preserves the exact ZIP and version, archives the beta appcast, refreshes the subscription and makes the release stable. Use the same request ID and acceptance for an interrupted retry.

```bash
python3 scripts/promote-beta.py --tag "v$LEONARDO_VERSION" --source-sha "$source_sha" \
  --acceptance-url "$ACCEPTANCE_URL" --request-id "$REQUEST_ID"
```

4. Verify the completed promotion, unchanged ZIP, `stable-promotion.json`, latest download and both feeds. On the signing Mac, publish the signed confirmation of installed maturity. This binds the public archive, executable and resource seal to the same build. The publication also refreshes the stable feed mirror. Preserve the proof file and rerun the anonymous check after CDN propagation. Never replace a per-version proof.

```bash
python3 scripts/publish-release-maturity.py --tag "v$LEONARDO_VERSION" \
  --issue-number "$ISSUE" --output "output/proof-$LEONARDO_VERSION.json" --publish
python3 scripts/verify-public-release.py
```

The daily download check runs from main using the embedded public key. It checks the latest ZIP against the versioned download and both signed records without a signing account. A publication is complete once public verification and the installed update check both succeed.

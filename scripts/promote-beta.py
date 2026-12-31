#!/usr/bin/env python3
"""Request promotion of an accepted Mac beta from a maintainer checkout."""
import argparse
import json
import re
import subprocess

REPOSITORY = "PinedaTec-EU/Leonardo.app"


def request(tag, sha, acceptance, request_id):
    if (not re.fullmatch(r"v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.[1-9]\d*", tag, re.ASCII)
            or int(tag.split(".")[-1]) <= 2633 or not re.fullmatch("[a-f0-9]{40}", sha)
            or not re.fullmatch(r"https://github\.com/" + re.escape(REPOSITORY)
                                + r"/issues/[1-9][0-9]*#issuecomment-[1-9][0-9]*", acceptance)
            or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}", request_id)):
        raise ValueError("Expected an exact new beta, source commit, acceptance comment and request ID")
    return {"schema_version": 1, "repository": REPOSITORY, "version": tag[1:],
            "beta_tag": tag, "source_sha": sha, "acceptance_url": acceptance, "request_id": request_id}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--acceptance-url", required=True)
    parser.add_argument("--request-id", required=True)
    parser.add_argument("--dispatch", action="store_true")
    args = parser.parse_args()
    payload = request(args.tag, args.source_sha, args.acceptance_url, args.request_id)
    print(json.dumps(payload, indent=2))
    if args.dispatch:
        subprocess.run(["gh", "api", "--method", "POST", "repos/PinedaTec-EU/pinedatec-ci/dispatches",
                        "--input", "-"], text=True, check=True,
                       input=json.dumps({"event_type": "promote-release-candidate", "client_payload": payload}))
        print("Request submitted. Verify the publisher result and downloads before signing the stable proof.")


if __name__ == "__main__":
    main()

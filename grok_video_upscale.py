"""Upscale a Grok-generated video to HD.

Provide the `sso` cookie by CLI argument or local environment variable.
Do not commit real cookie values into source control.
"""

import sys
import os
import json
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from curl_cffi import requests

ASSET_BASE = "https://assets.grokusercontent.com"


def upscale_video(video_id: str, sso: str, out_path: str = "hd_video.mp4") -> str | None:
    session = requests.Session(impersonate="chrome136", default_headers=False)
    for domain in (".grok.com", ".x.ai", ".grokusercontent.com", "assets.grok.com"):
        session.cookies.set("sso", sso, domain=domain)

    headers = {
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36",
        "accept": "application/json",
        "content-type": "application/json",
        "origin": "https://grok.com",
        "referer": "https://grok.com/",
        "accept-language": "en-US,en;q=0.9",
    }

    print(f"Requesting HD upscale for videoId: {video_id}")
    r = session.post(
        "https://grok.com/rest/media/video/upscale",
        json={"videoId": video_id},
        headers=headers,
        timeout=300,
    )

    print(f"  → {r.status_code}")
    if r.status_code != 200:
        print(f"  Error: {r.text[:400]}")
        return None

    data = r.json()
    print(f"  Response: {json.dumps(data, indent=2)}")

    hd_url = data.get("hdMediaUrl")
    if not hd_url:
        print("  No hdMediaUrl in response — account may not support HD upscaling.")
        return None

    # hdMediaUrl may be a full URL (assets.grok.com) or a relative path
    if hd_url.startswith("http"):
        full_url = hd_url
    else:
        full_url = f"{ASSET_BASE}/{hd_url.lstrip('/')}"
    print(f"\nDownloading HD video from: {full_url}")

    dl = session.get(full_url, headers={
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
        "accept": "video/mp4,*/*",
        "referer": "https://grok.com/",
    }, timeout=120)

    print(f"  → {dl.status_code}  content-type={dl.headers.get('content-type')}  size={len(dl.content):,} bytes")

    if dl.status_code == 200 and len(dl.content) > 10_000:
        with open(out_path, "wb") as f:
            f.write(dl.content)
        print(f"\nSaved to: {out_path}  ({len(dl.content):,} bytes)")
        return out_path
    else:
        print(f"Download failed: {dl.text[:300]}")
        return None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Upscale a Grok video to HD")
    parser.add_argument("video_id", help="UUID of the video to upscale")
    parser.add_argument("--out", default="hd_video.mp4")
    parser.add_argument("--sso", default=os.getenv("GROK_SSO", ""), help="sso cookie value (JWT)")
    args = parser.parse_args()

    if not args.sso:
        print("ERROR: No sso cookie provided.")
        print("Pass --sso <value> or set GROK_SSO in your local environment.")
        sys.exit(1)

    result = upscale_video(args.video_id, args.sso, args.out)
    if result:
        print(f"\nDone: {result}")
    else:
        print("\nFailed.")

"""Authenticated Grok video generation using a browser session.

Provide session cookies through CLI args or local environment variables.
Do not commit real cookie values into source control.
"""

import sys
import os
import json
import argparse
from json import loads
from secrets import token_hex
from typing import cast
from uuid import uuid4

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import Log, Utils, Parser, Signature, Anon, Headers
from curl_cffi import requests, CurlMime


AUTH_COOKIES = {
    "sso": os.getenv("GROK_SSO", ""),
    "sso-rw": os.getenv("GROK_SSO_RW", ""),
    "cf_clearance": os.getenv("GROK_CF_CLEARANCE", ""),
}

# Primary download CDN — no Cloudflare friction, sso cookie works here
IMAGINE_PUBLIC_BASE = "https://imagine-public.x.ai"
# Fallback — original grokusercontent domain (requires its own cf_clearance)
ASSET_BASE = "https://assets.grokusercontent.com"


def build_session(cookies: dict) -> requests.Session:
    s = requests.Session(impersonate="chrome136", default_headers=False)
    for k, v in cookies.items():
        if v:
            s.cookies.set(k, v, domain=".grok.com")
            # sso / sso-rw are also valid on .x.ai (needed for imagine-public.x.ai)
            if k in ("sso", "sso-rw"):
                s.cookies.set(k, v, domain=".x.ai")
    return s


def verify_auth(session: requests.Session) -> bool:
    """Hit /rest/auth/get-auth-status to confirm we're logged in."""
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
        "accept": "application/json",
        "origin": "https://grok.com",
        "referer": "https://grok.com/",
        "accept-language": "en-US,en;q=0.9",
    }
    r = session.get("https://grok.com/rest/auth/get-auth-status", headers=headers, timeout=15)
    print(f"Auth status: {r.status_code}")
    if r.status_code == 200:
        data = r.json()
        print(f"Auth response: {json.dumps(data, indent=2)[:400]}")
        return True
    print(f"Auth failed: {r.text[:300]}")
    return False


def generate_video(prompt: str, cookies: dict, out_path: str = "grok_video.mp4", aspect_ratio: str = "9:16") -> str | None:
    from core import Grok

    print(f"\nPrompt: {prompt}")
    print("Initialising session...")

    g = Grok("grok-3-fast")

    # Load page to get baggage/sentry/actions
    g._load()

    # Inject auth cookies ON TOP of the anon session cookies
    for k, v in cookies.items():
        if v:
            g.session.cookies.set(k, v, domain=".grok.com")

    # Run the 3-step challenge (still needed even when authed)
    g.c_request(g.actions[0])
    g.c_request(g.actions[1])
    g.c_request(g.actions[2])

    xsid = Signature.generate_sign(
        "/rest/app-chat/conversations/new", "POST",
        g.verification_token, cast(str, g.svg_data), cast(list[int], g.numbers)
    )

    conversation_headers = dict(g.headers.CONVERSATION)
    conversation_headers.update({
        "baggage": g.baggage,
        "sentry-trace": f"{g.sentry_trace}-{str(uuid4()).replace('-', '')[:16]}-0",
        "x-statsig-id": xsid,
        "x-xai-request-id": str(uuid4()),
        "traceparent": f"00-{token_hex(16)}-{token_hex(8)}-00",
    })
    conversation_headers = Headers.fix_order(conversation_headers, g.headers.CONVERSATION)

    payload = {
        "temporary": False,
        "modelName": "grok-3-fast",
        "message": prompt,
        "fileAttachments": [],
        "imageAttachments": [],
        "disableSearch": False,
        "enableImageGeneration": False,
        "returnImageBytes": False,
        "returnRawGrokInXaiRequest": False,
        "enableImageStreaming": False,
        "imageGenerationCount": 1,
        "forceConcise": False,
        "toolOverrides": {"videoGen": True, "imageGen": False, "webSearch": False},
        "enableSideBySide": True,
        "sendFinalMetadata": True,
        "isReasoning": False,
        "webpageUrls": [],
        "disableTextFollowUps": False,
        "responseMetadata": {
            "requestModelDetails": {"modelId": "grok-3-fast"},
            "modelConfigOverride": {
                "modelMap": {
                    "videoGenModelConfig": {
                        "aspectRatio": aspect_ratio,
                        "resolutionName": "720p",
                        "videoLength": 6,
                    }
                }
            },
        },
        "disableMemory": False,
        "forceSideBySide": False,
        "modelMode": "MODEL_MODE_FAST",
        "isAsyncChat": False,
    }

    print("Generating video (streaming)...")
    r = g.session.post(
        "https://grok.com/rest/app-chat/conversations/new",
        json=payload,
        headers=conversation_headers,
        timeout=9999,
        stream=True,
    )

    video_url = None
    video_id = None
    video_post_id = None

    for raw_line in r.iter_lines():
        if not raw_line:
            continue
        line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
        try:
            d = loads(line)
            svgr = d.get("result", {}).get("response", {}).get("streamingVideoGenerationResponse")
            if svgr:
                progress = svgr.get("progress")
                vid = svgr.get("videoId")
                vurl = svgr.get("videoUrl")
                asset_id = svgr.get("assetId")
                vpid = svgr.get("videoPostId")
                if vid:
                    video_id = vid
                if vurl:
                    video_url = vurl
                if vpid:
                    video_post_id = vpid
                # At 100% dump the full object so we see every field
                if progress == 100:
                    print(f"  100% FULL RESPONSE: {json.dumps(svgr, indent=2)}")
                else:
                    print(f"  {progress}%  videoId={vid}  videoUrl={vurl}  assetId={asset_id}  videoPostId={vpid}")
        except Exception:
            pass

    print(f"\nFinal videoId:     {video_id}")
    print(f"Final videoPostId: {video_post_id}")
    print(f"Final videoUrl:    {video_url}")

    if not video_url:
        print("\nNo videoUrl received — auth cookies may be missing/expired, or video is not available.")
        return None

    video_path = video_url.lstrip("/")
    # Extract assetId from the path: users/<uid>/generated/<assetId>/generated_video.mp4
    asset_id = video_id  # same UUID

    # ── Step 1: Share the asset (makes it publicly downloadable on CDN) ──────
    print(f"\nSharing asset to unlock CDN download...")
    share_headers = {
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36",
        "accept": "application/json",
        "content-type": "application/json",
        "origin": "https://grok.com",
        "referer": "https://grok.com/",
    }
    share_r = g.session.post(
        f"https://grok.com/rest/assets/{asset_id}/share",
        json={},
        headers=share_headers,
        timeout=15,
    )
    if share_r.status_code == 200:
        print(f"  Shared ✓  (rootAssetId={share_r.json().get('rootAssetId', '?')})")
    else:
        print(f"  Share POST → {share_r.status_code}: {share_r.text[:100]}")

    # ── Step 2: Download with clean curl_cffi session ─────────────────────────
    # POST /share sets isPublic=true on the CDN — sso cookie is then sufficient.
    sso_val = g.session.cookies.get("sso")
    dl_session = requests.Session(impersonate="chrome136", default_headers=False)
    for domain in (".grokusercontent.com", ".grok.com"):
        if sso_val:
            dl_session.cookies.set("sso", sso_val, domain=domain)

    full_url = f"{ASSET_BASE}/{video_path}"
    print(f"\nDownloading from: {full_url}")

    dl = dl_session.get(full_url, headers={
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36",
        "accept": "video/mp4,*/*",
        "referer": "https://grok.com/",
    }, timeout=60)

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
    parser = argparse.ArgumentParser(description="Generate a video via Grok using browser cookies")
    parser.add_argument("prompt", nargs="?", default="futuristic AI robot face, dramatic lighting, cinematic")
    parser.add_argument("--out", default="grok_video.mp4")
    parser.add_argument("--sso", help="sso cookie value (JWT)")
    parser.add_argument("--sso-rw", dest="sso_rw", help="sso-rw cookie value (usually same JWT)")
    parser.add_argument("--aspect-ratio", dest="aspect_ratio", default="9:16",
                        help="Aspect ratio: 16:9 (landscape) or 9:16 (portrait, default)")
    parser.add_argument("--cf", dest="cf_clearance", default="", help="cf_clearance cookie value")
    args = parser.parse_args()

    # CLI overrides take precedence over local environment values.
    cookies = dict(AUTH_COOKIES)
    if args.sso:
        cookies["sso"] = args.sso
    if args.sso_rw:
        cookies["sso-rw"] = args.sso_rw
    if args.cf_clearance:
        cookies["cf_clearance"] = args.cf_clearance

    if not cookies.get("sso"):
        print("ERROR: No sso cookie provided.")
        print("Pass --sso <value> or set GROK_SSO in your local environment.")
        sys.exit(1)

    result = generate_video(args.prompt, cookies, args.out, aspect_ratio=args.aspect_ratio)
    if result:
        print(f"\nDone: {result}")
    else:
        print("\nFailed — check cookies and try again.")

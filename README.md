# grok-video-unofficial

Unofficial Python tooling for working with Grok's web client flows using an authenticated browser session.

This project is aimed at developers who want to inspect, automate, or experiment with Grok web requests for chat and media workflows. It focuses on reproducibility and documentation rather than pretending to be an official API.

## What This Project Is

- A research-oriented client for Grok web endpoints
- A cookie-based workflow for chat, video generation, asset download, and HD upscale
- A small FastAPI wrapper for local automation
- A reference implementation of the request handshake, signature generation, and stream parsing used by the current web app

## What This Project Is Not

- Not an official xAI SDK or API client
- Not a stable production integration guarantee
- Not a way to avoid normal account, policy, or platform requirements
- Not something that should be run with shared or committed session credentials

## Current Capabilities

- Send chat requests against Grok web endpoints
- Generate video with `toolOverrides.videoGen = true`
- Unlock generated assets for CDN download
- Upscale generated videos through `/rest/media/video/upscale`
- Expose a local `POST /ask` endpoint through FastAPI

## Status

This repository is experimental.

The implementation tracks current Grok web behavior as observed at the time of development. Because it depends on reverse-engineered browser flows, it may break when Grok updates frontend bundles, challenge steps, signature inputs, or asset delivery paths.

## Repository Layout

- `core/grok.py` - main client for session setup, challenge flow, and conversation requests
- `core/reverse/anon.py` - challenge key generation and signing
- `core/reverse/parser.py` - parsing of Next.js chunks and challenge metadata
- `core/reverse/xctid.py` - request signature reconstruction
- `core/headers.py` - browser-like header templates and ordering helpers
- `grok_video_auth.py` - authenticated video generation, share, and download flow
- `grok_video_upscale.py` - HD upscale and download helper
- `api_server.py` - local FastAPI wrapper for chat requests
- `manual.py` - minimal conversation example
- `core/mappings/*.json` - cached script and action mappings discovered at runtime

## How It Works

At a high level, the workflow is:

1. Load `https://grok.com/c` and extract runtime metadata
2. Discover current challenge actions and signature inputs
3. Perform the required multi-step challenge handshake
4. Generate the request signature used by the web client
5. Send the conversation request to `/rest/app-chat/conversations/new`
6. Parse the streaming response for text or media metadata
7. For media flows, unlock the asset and download the final file

The implementation uses `curl_cffi` with Chrome impersonation to stay close to browser network behavior.

## Quick Start

Install dependencies:

```bash
pip install -r requirements.txt
```

Set your session locally:

```bash
export GROK_SSO="<YOUR_SSO_COOKIE>"
export GROK_SSO_RW="<YOUR_SSO_RW_COOKIE>"
export GROK_CF_CLEARANCE="<YOUR_CF_CLEARANCE_COOKIE>"
```

For most cases, `GROK_SSO` is the only required value.

Generate a video:

```bash
python3 grok_video_auth.py \
  "cinematic dark city at night, slow camera drift" \
  --aspect-ratio 16:9 \
  --out /tmp/grok_city.mp4
```

Upscale a generated video:

```bash
python3 grok_video_upscale.py \
  "<VIDEO_UUID>" \
  --out /tmp/grok_city_hd.mp4
```

Run the local API server:

```bash
python api_server.py
```

## Beginner Setup

1. Clone the repo and install dependencies
2. Log into Grok in your browser
3. Copy your own session cookie values from browser devtools
4. Export them in your shell or place them in a local `.env.local` file
5. Run `python3 grok_video_auth.py "your prompt" --aspect-ratio 16:9`

If you only want the simplest path, start with a single environment variable:

```bash
export GROK_SSO="<YOUR_SSO_COOKIE>"
python3 grok_video_auth.py "slow cinematic ocean waves" --aspect-ratio 16:9
```

## Cookies and Auth

This repo expects you to provide your own authenticated browser session material.

Commonly needed values:

- `sso`
- `sso-rw` in some cases
- `cf_clearance` in some cases

Important handling rules:

- treat session cookies like passwords
- keep them in environment variables, local files, or CLI arguments
- never commit them to git
- rotate them if you suspect exposure or start seeing auth failures

`cookies.local.json` is supported for local use and is ignored by git.

## Video Workflow Notes

The main video path in `grok_video_auth.py` does the following:

- enables `toolOverrides.videoGen`
- requests a target aspect ratio and resolution
- watches `streamingVideoGenerationResponse` for `videoUrl`, `videoId`, and `assetId`
- calls `POST /rest/assets/{assetId}/share` before attempting CDN download

Useful fields to watch in the stream payload:

- `progress`
- `videoId`
- `videoPostId`
- `assetId`
- `videoUrl`

For landscape output intended for editing or Remotion-style composition, `16:9` is the most practical default.

## HD Upscale Workflow

`grok_video_upscale.py` sends:

```json
{"videoId": "<VIDEO_UUID>"}
```

to:

```text
POST https://grok.com/rest/media/video/upscale
```

If successful, the current endpoint returns `hdMediaUrl`, which can be downloaded directly.

## Known Limits

- Grok frontend changes can break parsing or signature generation
- challenge or anti-bot behavior can vary by IP, cookie health, and account state
- requested output settings may not always be honored exactly
- image-to-video behavior is less reliable than basic text-to-video in the current implementation
- expired cookies fail immediately

## Security

- Do not commit real cookies, exported browser storage, or local auth profiles
- Prefer CLI args or local environment variables over hardcoding credentials
- Be careful with logs and screenshots that may reveal tokens or account identifiers

## Responsible Use

This repository documents observed web-client behavior for research and developer experimentation. If you publish or use it, be clear that it is unofficial, subject to breakage, and your responsibility to operate within any applicable terms, rules, and laws.

## Dependencies

- `curl_cffi`
- `coincurve`
- `beautifulsoup4`
- `fastapi`
- `uvicorn`
- `pydantic`
- `colorama`

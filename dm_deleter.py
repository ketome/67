import getpass
import sys
import time

import requests

API = "https://discord.com/api/v10"


def request(session, method, url, **kwargs):
    """Send a request and wait when Discord rate-limits (HTTP 429)."""
    while True:
        resp = session.request(method, url, **kwargs)
        if resp.status_code != 429:
            return resp
        try:
            wait = float(resp.json().get("retry_after", 1.0))
        except ValueError:
            wait = 1.0
        wait = max(wait, 0.1)
        print(f"Rate limited, waiting {wait:.2f}s")
        time.sleep(wait)


def collect_own_message_ids(session, channel, my_id):
    ids = []
    before = None
    while True:
        params = {"limit": 100}
        if before:
            params["before"] = before
        resp = request(session, "GET", f"{API}/channels/{channel}/messages", params=params)
        if resp.status_code != 200:
            raise RuntimeError(f"fetch messages failed: HTTP {resp.status_code} {resp.text[:200]}")
        page = resp.json()
        if not page:
            break
        for msg in page:
            if msg["author"]["id"] == my_id:
                ids.append(msg["id"])
        before = page[-1]["id"]
    return ids


def main():
    print("DM Deleter (Python)\n")
    token = getpass.getpass("token: ").strip()
    if not token:
        sys.exit("token cannot be empty")
    channel = input("channel id: ").strip()
    if not channel:
        sys.exit("channel id cannot be empty")
    try:
        delay_ms = int(input("delay ms [1000]: ").strip() or "1000")
    except ValueError:
        sys.exit("delay must be a whole number")

    session = requests.Session()
    session.headers.update({
        "Authorization": token,
        "User-Agent": "discord-dm-deleter/0.1",
    })

    me = request(session, "GET", f"{API}/users/@me")
    if me.status_code != 200:
        sys.exit(f"authentication failed: HTTP {me.status_code}")
    me = me.json()
    print(f"Authenticated as {me['username']} ({me['id']})")

    ids = collect_own_message_ids(session, channel, me["id"])
    if not ids:
        print("No messages from your account were found in this channel.")
        return
    print(f"Found {len(ids)} of your messages.")

    deleted = failed = 0
    total = len(ids)
    try:
        for i, msg_id in enumerate(ids, 1):
            resp = request(session, "DELETE", f"{API}/channels/{channel}/messages/{msg_id}")
            code = resp.status_code
            if 200 <= code < 300:
                deleted += 1
                print(f"[{i}/{total}] deleted {msg_id}")
            elif code in (403, 404):
                print(f"[{i}/{total}] skipped {msg_id} (no permission or already gone)")
            elif code == 401:
                sys.exit("token is invalid or expired (HTTP 401)")
            else:
                failed += 1
                print(f"[{i}/{total}] failed {msg_id} (HTTP {code})")
            if delay_ms > 0 and i < total:
                time.sleep(delay_ms / 1000)
    except KeyboardInterrupt:
        print("\nStopped by user.")

    print(f"Done: {deleted} deleted, {failed} failed.")


if __name__ == "__main__":
    main()

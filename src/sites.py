"""Folder names for downloads sorted by website."""
import ipaddress
from urllib.parse import urlparse

# Addresses that belong together, or whose name needs particular capitals.
KNOWN = {
    "youtube.com": "YouTube", "youtu.be": "YouTube", "youtube-nocookie.com": "YouTube",
    "twitch.tv": "Twitch", "tiktok.com": "TikTok", "twitter.com": "X", "x.com": "X",
    "instagram.com": "Instagram", "facebook.com": "Facebook", "fb.watch": "Facebook",
    "vimeo.com": "Vimeo", "reddit.com": "Reddit", "redd.it": "Reddit",
    "soundcloud.com": "SoundCloud", "dailymotion.com": "Dailymotion", "dai.ly": "Dailymotion",
    "bilibili.com": "Bilibili", "streamable.com": "Streamable", "kick.com": "Kick",
    "bandcamp.com": "Bandcamp",
}


def site_folder(url: str) -> str:
    """'https://m.youtube.com/...' gives 'YouTube'. Always a safe folder name."""
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    for domain, name in KNOWN.items():
        if host == domain or host.endswith("." + domain):
            return name
    try:
        ipaddress.ip_address(host)
        return "Other"
    except ValueError:
        pass
    parts = host.split(".")
    if len(parts) < 2:
        return "Other"
    # example.co.uk: the name is the part before "co"
    name = parts[-3] if len(parts) > 2 and parts[-2] in ("co", "com", "net", "org", "ac") else parts[-2]
    name = "".join(c for c in name if c.isalnum() or c in "-_")
    # A prefix avoids names that Windows reserves, such as CON or AUX.
    if name in ("con", "prn", "aux", "nul") or (name[:3] in ("com", "lpt") and name[3:].isdigit()):
        name = f"site-{name}"
    return name[:40].capitalize() or "Other"

from english import non_english
import gzip, io, os, re, time, urllib.request
import xml.etree.ElementTree as ET

D = "https://raw.githubusercontent.com/doms9/iptv/refs/heads/default/M3U8/"
B = "https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/"
M = "https://github.com/matthuisman/i.mjh.nz/raw/refs/heads/master/"

# (group prefix, playlist, epg or None)
SOURCES = [
    ("Events",  D + "events.m3u8", None),
    ("TV",      D + "TV.m3u8", D + "TV.xml"),
    ("Pluto",   "https://raw.githubusercontent.com/BuddyChewChew/pluto/refs/heads/main/pluto_us.m3u", M + "PlutoTV/all.xml.gz"),
    ("Tubi",    B + "tubi_all.m3u", B + "tubi_epg.xml"),
    ("Samsung", B + "samsungtvplus_us.m3u", M + "SamsungTVPlus/us.xml.gz"),
    ("Roku",    B + "roku_all.m3u", M + "Roku/all.xml.gz"),
    ("Plex",    B + "plex_us.m3u", M + "Plex/us.xml.gz"),
]

def fetch(url):
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(req, timeout=120).read()
            return gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
        except Exception as e:
            print("WARNING", url, e)
            time.sleep(5)
    return None

NAME = re.compile(r'^#EXTINF:[^,"]*(?:"[^"]*"[^,"]*)*,(.*)$')

def parse(text):
    info, extra = None, []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#EXTINF"):
            info, extra = line, []
        elif line.startswith("#"):
            if info: extra.append(line)
        elif line and info:
            m = NAME.match(info)
            name = m.group(1).strip() if m else info.rsplit(",", 1)[-1].strip()
            yield {"info": info, "name": name, "extra": extra, "url": line}
            info, extra = None, []

def get_attr(info, key):
    m = re.search(key + r'="([^"]*)"', info)
    return m.group(1) if m else ""

def set_attr(info, key, val):
    new = f'{key}="{val}"'
    if re.search(key + r'="[^"]*"', info):
        return re.sub(key + r'="[^"]*"', lambda m: new, info, count=1)
    return re.sub(r'^(#EXTINF:\s*-?[\d.]+)', lambda m: m.group(1) + " " + new, info)

def rename(c, name):
    m = NAME.match(c["info"])
    if m:
        c["info"] = c["info"][:m.start(1)] + name
    c["name"] = name

def load_fixes():
    fixes = {}
    if os.path.exists("fixes.txt"):
        for line in open("fixes.txt", encoding="utf-8"):
            p = [x.strip() for x in line.split(" | ")]
            if line.startswith("#") or len(p) < 2:
                continue
            fixes.setdefault(p[1].lower(), []).append((p[0].lower(), p[2] if len(p) > 2 else ""))
    return fixes

def apply(c, fixes):
    for action, val in fixes.get(c["name"].lower(), []):
        if action == "remove": return False
        if not val: continue
        if action == "url": c["url"], c["extra"] = val, []
        elif action == "name": rename(c, val)
        elif action == "logo": c["info"] = set_attr(c["info"], "tvg-logo", val)
        elif action == "group": c["info"] = set_attr(c["info"], "group-title", val)
        elif action == "id": c["info"] = set_attr(c["info"], "tvg-id", val)
    return True

fixes = load_fixes()
repo = os.environ.get("GITHUB_REPOSITORY", "USER/iptv-merged")
epg_url = f"https://raw.githubusercontent.com/{repo}/output/epg.xml.gz"
out = [f'#EXTM3U url-tvg="{epg_url}" x-tvg-url="{epg_url}"']
epgs = []  # (label, epg url, wanted ids)

custom = []
if os.path.exists("custom.m3u"):
    custom = list(parse(open("custom.m3u", encoding="utf-8").read()))

seen = set()
for label, url, epg in [("Custom", None, None)] + SOURCES:
    if url:
        data = fetch(url)
        chans = list(parse(data.decode("utf-8", "replace"))) if data else []
    else:
        chans = custom
    ids, count = set(), 0
    for c in chans:
        if url and non_english(c, label, fixes): continue
        if url:
            c["info"] = set_attr(c["info"], "group-title", "Live Events" if label == "Events" or c["name"].startswith("[") or get_attr(c["info"], "group-title").startswith(("[", "Live Event")) else "Music" if re.search(r"stingray|vevo|music", c["name"] + " " + get_attr(c["info"], "group-title"), re.I) else "TV")
        if not apply(c, fixes):
            continue
        key = re.sub(r"[^\w+]", "", c["name"].lower()) or c["name"]
        if key in seen or c["url"] in seen: continue
        seen.update((key, c["url"]))
        tid = get_attr(c["info"], "tvg-id")
        if tid: ids.add(tid)
        out.append((c["name"].lower(), "\n".join([re.sub(r' tvg-chno="[^"]*"', "", c["info"]), *c["extra"], c["url"]])))
        count += 1
    print(f"{label}: {count} channels")
    if epg: epgs.append((label, epg, ids))

os.makedirs("out", exist_ok=True)
open("out/playlist.m3u8", "w", encoding="utf-8").write("\n".join(out[:1] + [t for _, t in sorted(out[1:])]) + "\n")

channels, programmes, done = [], [], set()
for label, url, ids in epgs:
    data = fetch(url)
    if not data: continue
    found = set()
    try:
        context = ET.iterparse(io.BytesIO(data), events=("start", "end"))
        _, root = next(context)
        for event, el in context:
            if event != "end" or el.tag not in ("channel", "programme"):
                continue
            cid = el.get("id" if el.tag == "channel" else "channel")
            if cid in ids and cid not in done:
                found.add(cid)
                el.tail = "\n"
                (channels if el.tag == "channel" else programmes).append(ET.tostring(el))
            root.clear()
    except ET.ParseError as e:
        print("WARNING bad EPG", label, e)
    done |= found
    print(f"{label} EPG: {len(found)}/{len(ids)} ids matched")

with gzip.open("out/epg.xml.gz", "wb") as f:
    f.write(b'<?xml version="1.0" encoding="UTF-8"?>\n<tv>\n')
    f.writelines(channels + programmes)
    f.write(b"</tv>\n")

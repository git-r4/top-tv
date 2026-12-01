import concurrent.futures
import re
import ssl
import urllib.parse
import urllib.request

SOURCES = {
    "Азербайджан": [
        "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/az.m3u",
    ],
    "Турция": [
        "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/tr.m3u",
    ],
    "Россия": [
        "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/ru.m3u",
        "https://raw.githubusercontent.com/blackbirdstudiorus/IPTVPlay/main/IPTVPlay.m3u",
        "https://raw.githubusercontent.com/xFiliNx/iptv/master/TV.m3u",
    ],
}

TOP_CHANNELS = {
    "Азербайджан": {
        "AzTV": ["aztv", "azerbaijan tv"],
        "İctimai TV": ["ictimai tv", "ictimai", "itv"],
        "Xəzər TV": ["xezer tv", "xəzər tv", "khazar tv", "xezer"],
        "ATV": ["atv", "azad azerbaijan", "azad azərbaycan"],
        "ARB": ["arb", "arb tv"],
        "ARB 24": ["arb 24"],
        "ARB Günəş": ["arb gunes", "arb günəş"],
        "CBC Sport": ["cbc sport"],
        "CBC": ["cbc", "cbc tv"],
        "Real TV": ["real tv"],
        "Space TV": ["space tv", "space"],
        "Mədəniyyət TV": ["medeniyyet tv", "mədəniyyət tv", "medeniyyet"],
        "İdman TV": ["idman tv", "idman azerbaycan", "idman"],
        "Baku TV": ["baku tv"],
        "Dünya TV": ["dunya tv", "dünya tv"],
    },
    "Турция": {
        "TRT 1": ["trt 1", "trt1"],
        "TRT Haber": ["trt haber"],
        "TRT Spor": ["trt spor"],
        "TRT Belgesel": ["trt belgesel"],
        "ATV": ["atv"],
        "Kanal D": ["kanal d"],
        "Show TV": ["show tv"],
        "Star TV": ["star tv"],
        "TV8": ["tv8", "tv 8"],
        "NTV": ["ntv"],
        "Habertürk": ["haberturk", "habertürk", "haberturk tv"],
        "CNN Türk": ["cnn turk", "cnn türk"],
        "Kanal 7": ["kanal 7"],
        "Beyaz TV": ["beyaz tv"],
        "A Haber": ["a haber"],
        "24 TV": ["24 tv", "yirmidort tv", "kanal 24"],
        "TLC": ["tlc", "tlc turkiye", "tlc türkiye"],
        "DMAX": ["dmax", "dmax turkiye", "dmax türkiye"],
    },
    "Россия": {
        "Первый канал": ["первый канал", "первый канал hd", "1 канал", "perviy kanal"],
        "Россия 1": ["россия 1", "россия 1 hd", "россия-1", "rossiya 1"],
        "НТВ": ["нтв", "нтв hd", "ntv"],
        "ТНТ": ["тнт", "тнт hd", "tnt"],
        "СТС": ["стс", "стс hd", "sts"],
        "ТВ-3": ["тв-3", "тв-3 hd", "тв 3", "тв3", "tv-3", "tv 3"],
        "РЕН ТВ": ["рен тв", "рен тв hd", "рен-тв", "ren tv"],
        "Пятый канал": ["пятый канал", "пятый канал hd", "5 канал", "5-й канал"],
        "Домашний": ["домашний", "домашний hd", "domashniy"],
        "ТВ Центр": ["тв центр", "твц", "tv tsentr", "tvc"],
        "Звезда": ["звезда", "телеканал звезда", "zvezda"],
        "Матч ТВ": ["матч тв", "матч тв hd", "матч!", "match tv"],
        "Россия 24": ["россия 24", "россия-24", "rossiya 24"],
        "Мир 24": ["мир 24", "mir 24"],
        "Мир": ["мир", "телеканал мир", "mir"],
        "Карусель": ["карусель", "karusel"],
        "Пятница!": ["пятница", "пятница!", "пятница hd", "pyatnitsa"],
        "ТНТ4": ["тнт4", "тнт 4", "tnt4"],
        "Че": ["че", "че!", "che"],
        "Суббота!": ["суббота", "суббота!", "subbota"],
        "2x2": ["2x2", "2х2"],
        "МУЗ-ТВ": ["муз-тв", "муз тв", "muz-tv", "muz tv"],
    },
}

REFERER_RULES = {
    "tvstream.az": "https://xezertv.az/",
    "xezertv.az": "https://xezertv.az/",
}

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
SSL_CTX = ssl._create_unverified_context()


def normalize_name(raw_title):
    cleaned = re.sub(r"\([^)]*\)|\[[^\]]*\]", "", raw_title)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().lower()
    return cleaned


def score_candidate(raw_title):
    t = raw_title.lower()
    penalty = 0
    if "international" in t or "int" in t.split():
        penalty -= 500
    if re.search(r"\+[1-9]", t):
        penalty -= 300

    if "1080" in t or "fhd" in t:
        return 1080 + penalty
    if "720" in t or "hd" in t:
        return 720 + penalty
    if "576" in t or "540" in t:
        return 576 + penalty
    return 480 + penalty


def fetch_bytes(url, referer=None, user_agent=USER_AGENT, timeout=6, limit=None):
    headers = {"User-Agent": user_agent}
    if referer:
        headers["Referer"] = referer
        parsed = urllib.parse.urlparse(referer)
        headers["Origin"] = f"{parsed.scheme}://{parsed.netloc}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
        if resp.status != 200:
            return None
        return resp.read(limit) if limit else resp.read()


def check_stream_and_fix_headers(cand):
    url = cand["url"]
    ua = cand["ua"]
    parsed = urllib.parse.urlparse(url)
    root_ref = f"{parsed.scheme}://{parsed.netloc}/"

    ref_candidates = []
    if cand["referer"]:
        ref_candidates.append(cand["referer"])
    ref_candidates.extend([None, root_ref])

    seen = set()
    for ref in ref_candidates:
        if ref in seen:
            continue
        seen.add(ref)
        try:
            raw = fetch_bytes(url, referer=ref, user_agent=ua, timeout=5, limit=65536)
            if not raw:
                continue
            text = raw.decode("utf-8", errors="ignore")

            if "#EXTM3U" not in text:
                if len(raw) > 2048:
                    cand["referer"] = ref
                    return True
                continue

            lines = [l.strip() for l in text.splitlines() if l.strip() and not l.startswith("#")]
            if not lines:
                continue

            next_uri = urllib.parse.urljoin(url, lines[0])
            if ".m3u8" in next_uri.lower():
                sub_raw = fetch_bytes(next_uri, referer=ref, user_agent=ua, timeout=5, limit=65536)
                if not sub_raw:
                    continue
                sub_text = sub_raw.decode("utf-8", errors="ignore")
                sub_lines = [l.strip() for l in sub_text.splitlines() if l.strip() and not l.startswith("#")]
                if not sub_lines:
                    continue
                seg_url = urllib.parse.urljoin(next_uri, sub_lines[0])
            else:
                seg_url = next_uri

            seg = fetch_bytes(seg_url, referer=ref, user_agent=ua, timeout=5, limit=1024)
            if seg and len(seg) > 0:
                cand["referer"] = ref
                return True
        except Exception:
            continue
    return False


def collect_country(country, urls):
    channel_map = TOP_CHANNELS[country]
    grouped = {canon: [] for canon in channel_map}

    for src_url in urls:
        try:
            raw = fetch_bytes(src_url, timeout=12)
            text = raw.decode("utf-8", errors="ignore")
        except Exception:
            continue

        lines = [l.strip() for l in text.splitlines() if l.strip()]
        i = 0
        while i < len(lines):
            if lines[i].startswith("#EXTINF"):
                extinf = lines[i]
                extra_opts = []
                i += 1
                while i < len(lines) and lines[i].startswith("#"):
                    extra_opts.append(lines[i])
                    i += 1
                if i >= len(lines):
                    break
                stream_url = lines[i]

                raw_title = extinf.split(",")[-1].strip()
                if "[not 24/7]" in raw_title.lower() or "acestream" in stream_url.lower():
                    i += 1
                    continue

                norm = normalize_name(raw_title)
                matched = None
                for canon, aliases in channel_map.items():
                    if norm in aliases:
                        matched = canon
                        break

                if matched:
                    parts = stream_url.split("|")
                    clean_url = parts[0].strip()
                    if not clean_url.startswith("http"):
                        i += 1
                        continue

                    referer = None
                    ua = USER_AGENT
                    for opt in extra_opts:
                        if opt.lower().startswith("#extvlcopt:http-referrer="):
                            referer = opt.split("=", 1)[1].strip()
                        elif opt.lower().startswith("#extvlcopt:http-user-agent="):
                            ua = opt.split("=", 1)[1].strip()

                    if len(parts) > 1:
                        for p in parts[1].split("&"):
                            if p.lower().startswith("referer="):
                                referer = p.split("=", 1)[1].strip()
                            elif p.lower().startswith("user-agent="):
                                ua = p.split("=", 1)[1].strip()

                    if not referer:
                        for dom, ref in REFERER_RULES.items():
                            if dom in clean_url.lower():
                                referer = ref
                                break

                    grouped[matched].append({
                        "canon": matched,
                        "raw_title": raw_title,
                        "extinf": extinf,
                        "url": clean_url,
                        "referer": referer,
                        "ua": ua,
                        "score": score_candidate(raw_title),
                    })
            i += 1

    for canon in grouped:
        grouped[canon].sort(key=lambda x: x["score"], reverse=True)
    return grouped


def verify_best(cands):
    for cand in cands:
        if check_stream_and_fix_headers(cand):
            return cand
    return None


def main():
    out_lines = ["#EXTM3U\n"]
    count = 0
    for country, urls in SOURCES.items():
        grouped = collect_country(country, urls)
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
            futures = {ex.submit(verify_best, cands): canon for canon, cands in grouped.items() if cands}
            results = {futures[f]: f.result() for f in concurrent.futures.as_completed(futures)}

        for canon in TOP_CHANNELS[country].keys():
            best = results.get(canon)
            if not best:
                continue
            count += 1
            q_label = " (1080p)" if "1080" in best["raw_title"].lower() else (" (720p)" if "720" in best["raw_title"].lower() else "")
            extinf_head = re.sub(r'\s*group-title="[^"]*"', "", best["extinf"].split(",")[0])
            extinf_head = extinf_head.replace("#EXTINF:-1", f'#EXTINF:-1 group-title="{country}"', 1)
            out_lines.append(f"{extinf_head},{canon}{q_label}\n")
            out_lines.append(f"#EXTVLCOPT:http-user-agent={best['ua']}\n")
            if best["referer"]:
                out_lines.append(f"#EXTVLCOPT:http-referrer={best['referer']}\n")
            out_lines.append(best["url"] + "\n")

    with open("top_tv.m3u", "w", encoding="utf-8") as f:
        f.writelines(out_lines)
    print(f"Done! Working channels: {count}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""PrixBug : veille des erreurs de prix et publication Telegram.

A chaque passage :
  1. lit les sources de config.json (flux RSS de bons plans, flux produits d'affiliation en CSV) ;
  2. repère les nouvelles erreurs de prix (flux RSS) ou les baisses anormales (flux produits) ;
  3. publie chaque alerte tout de suite dans la chaîne premium ;
  4. publie aussi dans la chaîne gratuite les free_per_day premières alertes du jour,
     puis seulement un teaser « réservé aux abonnés » pour les suivantes ;
  5. écrit docs/deals.json, lu par le site (alertes premium masquées pendant 24 h).

Aucune dépendance externe : Python 3.9+ standard.
Secrets lus dans l'environnement : TELEGRAM_TOKEN, PREMIUM_CHAT_ID, FREE_CHAT_ID, STRIPE_SECRET_KEY.
Sans TELEGRAM_TOKEN, le script tourne « à blanc » et affiche les messages au lieu de les envoyer.
"""
import csv
import gzip
import hashlib
import html
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
UA = "PrixBugVeille/1.0"


def load(path, default):
    """Lit un JSON. Un fichier abîmé est mis de côté (.corrompu) au lieu de bloquer la veille."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (ValueError, OSError) as e:
        print(f"{path} illisible ({e}) : mis de côté, on repart de zéro.", file=sys.stderr)
        try:
            os.replace(path, path + ".corrompu")
        except OSError:
            pass
        return default


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


MAX_BYTES = 200_000_000  # garde-fou : un flux produits plus gros est refusé


def fetch(url, timeout=30, tries=3):
    """Télécharge avec 3 essais espacés (erreurs réseau, 429 et 5xx). Décompresse le gzip."""
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ValueError("fichier trop gros")
            if url.endswith(".gz") or data[:2] == b"\x1f\x8b":
                data = gzip.decompress(data)
            return data
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (408, 425, 429, 500, 502, 503, 504):
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
        time.sleep(2 * (i + 1))
    raise last


SPACES = " \u00a0\u202f\u2009"


def to_number(raw):
    """Convertit un nombre écrit à la française ou à l'anglaise : 1 299,00 · 1.299,00 · 1,299.00 · 1299.00 · 23,8."""
    t = "".join(ch for ch in str(raw).strip() if ch not in SPACES)
    if not re.fullmatch(r"\d[\d.,]*", t):
        return None
    if "," in t and "." in t:  # le dernier séparateur est la virgule décimale
        dec = "," if t.rfind(",") > t.rfind(".") else "."
        t = t.replace("." if dec == "," else ",", "").replace(dec, ".")
    elif "," in t:
        t = t.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", t) else t.replace(",", ".")
    elif t.count(".") > 1 or re.fullmatch(r"\d{1,3}\.\d{3}", t) and not re.fullmatch(r"0\.\d{3}", t):
        t = t.replace(".", "")  # 1.299 ou 1.299.000 : points des milliers
    try:
        return float(t)
    except ValueError:
        return None


NUM = r"(\d[\d.,  \u00a0\u202f\u2009]*\d|\d)"


def price(text):
    """Premier prix en euros d'un texte (« 23,80€ », « 1 704,30 € », « 1.299,00 EUR », « € 9.50 »),
    ou nombre seul (« 1299.00 »)."""
    if text is None or isinstance(text, bool):
        return None
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text)
    m = re.search(NUM + r"\s*(?:€|EUR\b|euros?\b)", s) or re.search(r"(?:€|EUR)\s*" + NUM, s)
    return to_number(m.group(1)) if m else to_number(s)


def ref_price(text):
    """Prix de référence cité, par ex. « au lieu de 455 € », « de 69 € à 9,50 € »."""
    if not text:
        return None
    n = NUM + r"\s*(?:€|EUR)"
    m = (re.search(r"(?:au lieu d(?:e|['’]environ)|prix habituel(?: de)?|anciennement|habituellement)\s+(?:à\s+)?" + n, text)
         or re.search(r"\bde\s+" + n + r"\s+à\b", text))
    return to_number(m.group(1)) if m else None


def strip_tags(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


# ---------- Sources ----------

def read_rss(src, raw=None):
    """Flux RSS de bons plans. Garde les annonces publiées depuis moins de max_age_h heures."""
    raw = raw if raw is not None else fetch(src["url"])
    root = ET.fromstring(raw)
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        desc = strip_tags(it.findtext("description"))
        pub = it.findtext("pubDate")
        at = int(parsedate_to_datetime(pub).timestamp() * 1000) if pub else int(time.time() * 1000)
        merchant, p1 = None, None
        for child in it:  # balises d'extension type <pepper:merchant name="Fnac" price="23,80€"/>
            if child.get("price") is not None:
                p1 = price(child.get("price"))
            if child.get("name") and "merchant" in child.tag:
                merchant = child.get("name")
        if p1 is None:
            p1 = price(title) or price(desc)
        if not title or not link.startswith("https://"):
            continue
        out.append({
            "id": "r" + hashlib.sha1(link.encode()).hexdigest()[:12],
            "t": title, "m": merchant or src.get("merchant", ""), "c": src.get("category", "Autre"),
            "p1": p1, "p0": ref_price(desc), "n": desc[:200], "at": at,
            "src": src["name"], "su": link, "u": None, "mu": None, "img": None,
        })
    max_age = src.get("max_age_h", 24) * 3600 * 1000
    now = time.time() * 1000
    min_drop = src.get("min_drop", 0.7)
    # Critère strict : prix de référence cité par la source, et baisse d'au moins min_drop.
    return [d for d in out if now - d["at"] <= max_age
            and d["p0"] and d["p1"] is not None and d["p1"] <= d["p0"] * (1 - min_drop)]


# Noms de colonnes rencontrés dans les flux des réseaux (Awin, Effiliation, Kwanko, CJ,
# Rakuten Advertising, TradeDoubler, format Google Shopping). Comparés sans casse ni « g: ».
ALIASES = {
    "id": ["aw_product_id", "product_id", "id", "productid", "sku", "ean", "gtin", "offer_id", "identifiant"],
    "title": ["product_name", "title", "name", "productname", "nom", "nom_produit", "titre"],
    "price": ["search_price", "sale_price", "saleprice", "price", "prix", "prix_vente", "current_price", "display_price"],
    "link": ["aw_deep_link", "deeplink", "deep_link", "trackingurl", "tracking_url", "link", "url", "product_url",
             "productUrl", "url_produit", "buy_url", "lien"],
    "merchant_link": ["merchant_deep_link", "merchant_product_url", "product_page_url", "canonical_link", "mobile_link"],
    "image": ["merchant_image_url", "aw_image_url", "image_link", "image_url", "imageurl", "image", "large_image",
              "url_image", "picture"],
    "brand": ["brand_name", "brand", "marque", "manufacturer", "fabricant"],
    "merchant": ["merchant_name", "advertiser_name", "advertiser", "program_name", "programname", "store", "marchand"],
    "stock": ["in_stock", "availability", "stock_status", "instock", "disponibilite", "stock"],
}
OUT_OF_STOCK = {"0", "false", "no", "non", "out of stock", "out_of_stock", "outofstock", "épuisé", "epuise",
                "indisponible", "rupture", "discontinued"}


def _key(name):
    return re.sub(r"^g:|[\s_\-]", "", str(name or "")).lower()


def detect_columns(header, forced=None):
    """Associe chaque champ utile à une colonne du flux. Les noms imposés dans config.json gagnent."""
    by_key = {_key(h): h for h in header if h}
    cols = {}
    for field, names in ALIASES.items():
        for n in names:
            if _key(n) in by_key:
                cols[field] = by_key[_key(n)]
                break
    cols.update({k: v for k, v in (forced or {}).items() if v})
    return cols


class DictHistory:
    """Historique des prix dans state.json (petits volumes, tests)."""
    def __init__(self, store):
        self.store = store

    def get(self, src, pid):
        return self.store.get(src, {}).get(pid, [])

    def put(self, src, pid, prices):
        self.store.setdefault(src, {})[pid] = prices

    def commit(self):
        pass


class SqliteHistory:
    """Historique des prix dans un fichier SQLite : tient plusieurs millions de produits."""
    def __init__(self, path):
        import sqlite3
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS h (src TEXT, pid TEXT, prices TEXT, PRIMARY KEY (src, pid))")
        self.pending = 0

    def get(self, src, pid):
        row = self.db.execute("SELECT prices FROM h WHERE src=? AND pid=?", (src, pid)).fetchone()
        return json.loads(row[0]) if row else []

    def put(self, src, pid, prices):
        self.db.execute("INSERT OR REPLACE INTO h VALUES (?,?,?)", (src, pid, json.dumps(prices)))
        self.pending += 1
        if self.pending >= 50000:
            self.commit()

    def commit(self):
        self.db.commit()
        self.pending = 0

    def close(self):
        self.commit()
        self.db.close()


def open_feed(src, raw=None):
    """Renvoie un fichier binaire lisible. Les gros flux sont écrits sur disque au fil de l'eau
    (jamais entièrement en mémoire) et décompressés à la volée s'ils sont en gzip."""
    if raw is not None:
        f = io.BytesIO(raw)
    else:
        import tempfile
        import shutil
        req = urllib.request.Request(src["url"], headers={"User-Agent": UA})
        last = None
        for i in range(3):
            try:
                f = tempfile.TemporaryFile()
                with urllib.request.urlopen(req, timeout=300) as r:
                    shutil.copyfileobj(r, f, 1 << 20)
                break
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last = e
                time.sleep(5 * (i + 1))
        else:
            raise last
        f.seek(0)
    head = f.read(2)
    f.seek(0)
    return gzip.GzipFile(fileobj=f) if head == b"\x1f\x8b" else f


def feed_rows(src, raw=None):
    """Lignes d'un flux CSV/TSV (séparateur deviné) ou XML (Google Shopping, RSS, Atom, <product>)."""
    f = open_feed(src, raw)
    text = io.TextIOWrapper(f, encoding=src.get("encoding", "utf-8-sig"), errors="replace", newline="")
    first = text.read(4096)
    text.seek(0)
    if src.get("format") == "xml" or first.lstrip().startswith("<"):
        tags = {"item", "entry", "product", "produit", "offer"}
        for _, el in ET.iterparse(text, events=("end",)):
            if el.tag.rsplit("}", 1)[-1].lower() in tags and len(el):
                row = {}
                for c in el:
                    name = c.tag.rsplit("}", 1)[-1]
                    val = (c.text or "").strip() or c.attrib.get("href", "")
                    row.setdefault(name, val)
                yield row
                el.clear()
        return
    delim = src.get("delimiter") or max([",", ";", "\t", "|"], key=first.split("\n", 1)[0].count)
    csv.field_size_limit(10 ** 7)
    yield from csv.DictReader(text, delimiter=delim)


def read_feed(src, history, raw=None):
    """Flux produits d'un réseau d'affiliation (CSV/TSV/XML, éventuellement .gz).

    Critère strict : le prix de référence est la médiane des prix relevés par la veille lors
    des passages précédents (au moins min_history relevés). Le prix barré du flux n'est pas
    utilisé, car il est souvent gonflé. Une alerte part si le prix tombe d'au moins min_drop.
    """
    if isinstance(history, dict):
        history = DictHistory(history)
    min_drop = src.get("min_drop", 0.7)
    min_hist = src.get("min_history", 3)
    name = src["name"]
    out, now, cols, n = [], int(time.time() * 1000), None, 0
    for row in feed_rows(src, raw):
        if cols is None:
            cols = detect_columns(row.keys(), src.get("columns"))
            missing = [k for k in ("id", "price") if k not in cols]
            if missing:
                raise ValueError("colonnes introuvables : " + ", ".join(missing))
        g = lambda k: (row.get(cols[k]) or "").strip() if k in cols else ""
        pid, p1 = g("id"), price(g("price"))
        if not pid or not p1 or p1 <= 0:
            continue
        n += 1
        if g("stock").lower() in OUT_OF_STOCK:
            continue
        prev = history.get(name, pid)
        ref = sorted(prev)[len(prev) // 2] if len(prev) >= min_hist else None
        if not prev or prev[-1] != p1 or len(prev) < min_hist:
            history.put(name, pid, (prev + [p1])[-10:])
        if not ref or p1 > ref * (1 - min_drop):
            continue
        link = g("link") or g("merchant_link")
        if not link.startswith("http"):
            continue
        out.append({
            "id": "f" + hashlib.sha1((name + pid + str(p1)).encode()).hexdigest()[:12],
            "t": g("title")[:140],
            "m": g("merchant") or src.get("merchant", ""),
            "c": src.get("category", "Autre"), "p1": p1, "p0": ref,
            "n": f"Prix médian sur {len(prev)} relevés de la veille : {eur(ref)}.", "at": now,
            "src": name, "su": None, "u": link,  # le lien du flux est déjà un lien affilié
            "mu": g("merchant_link") or None,  # page produit, pour vérifier le prix
            "img": g("image") or None,
            "brand": g("brand") or None,
        })
    history.commit()
    src["_count"] = n
    return out


# ---------- Affiliation ----------

def affiliate(url, aff):
    """Transforme un lien marchand en lien affilié quand c'est possible."""
    if not url:
        return None
    host = urllib.parse.urlparse(url).netloc.lower().removeprefix("www.")
    if aff.get("amazon_tag") and host.startswith("amazon."):
        parts = urllib.parse.urlparse(url)
        q = dict(urllib.parse.parse_qsl(parts.query))
        q["tag"] = aff["amazon_tag"]
        return urllib.parse.urlunparse(parts._replace(query=urllib.parse.urlencode(q)))
    awin = aff.get("awin", {})
    mid = awin.get("merchants", {}).get(host)
    if awin.get("publisher_id") and mid:
        return "https://www.awin1.com/cread.php?" + urllib.parse.urlencode(
            {"awinmid": mid, "awinaffid": awin["publisher_id"], "ued": url})
    return url


# ---------- Vérification sur la page du marchand ----------

def _offers(node):
    """Parcourt un JSON-LD et renvoie les objets Product / Offer."""
    if isinstance(node, list):
        for x in node:
            yield from _offers(x)
    elif isinstance(node, dict):
        t = node.get("@type")
        t = t if isinstance(t, list) else [t]
        if any(x in ("Product", "Offer", "AggregateOffer") for x in t):
            yield node
        for k in ("@graph", "offers", "mainEntity", "itemListElement"):
            if k in node:
                yield from _offers(node[k])


def page_offer(url):
    """Lit UNE page produit et renvoie {price, available, image} d'après ses données structurées
    (JSON-LD schema.org, sinon balises meta). None si la page ne donne pas de prix."""
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; PrixBugVerif/1.0)", "Accept-Language": "fr-FR,fr"})
    with urllib.request.urlopen(req, timeout=20) as r:
        page = r.read(3_000_000).decode("utf-8", errors="replace")
    out = {"price": None, "available": None, "image": None}
    for blob in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', page, re.S | re.I):
        try:
            data = json.loads(blob.strip())
        except ValueError:
            continue
        for o in _offers(data):
            img = o.get("image")
            if img and not out["image"]:
                img = img[0] if isinstance(img, list) else img
                out["image"] = img.get("url") if isinstance(img, dict) else img
            p = o.get("price", o.get("lowPrice"))
            if p is not None and out["price"] is None:
                out["price"] = price(p)
                av = str(o.get("availability", ""))
                if av:
                    out["available"] = "InStock" in av or "PreOrder" in av or "LimitedAvailability" in av
    if out["price"] is None:
        m = re.search(r'(?:itemprop="price"|property="product:price:amount")[^>]*content="([\d.,]+)"', page) \
            or re.search(r'content="([\d.,]+)"[^>]*(?:itemprop="price"|property="product:price:amount")', page)
        if m:
            out["price"] = price(m.group(1))
    if not out["image"]:
        m = re.search(r'property="og:image"[^>]*content="([^"]+)"', page)
        out["image"] = m.group(1) if m else None
    return out if out["price"] is not None else None


def verify(d):
    """'ok' si la page du marchand affiche encore le prix de l'alerte (à 3 % près) et le produit
    en stock ; 'gone' si le prix a changé ou si le produit est épuisé ; 'unknown' sinon."""
    url = d.get("mu")
    if not url or not url.startswith(("https://", "http://")):
        return "unknown"
    try:
        o = page_offer(url)
    except Exception as e:
        print("Vérification impossible :", url, e, file=sys.stderr)
        return "unknown"
    if not o:
        return "unknown"
    if o["image"] and not d.get("img"):
        d["img"] = urllib.parse.urljoin(url, o["image"])
    if o["available"] is False or abs(o["price"] - d["p1"]) > max(d["p1"] * 0.03, 0.05):
        return "gone"
    return "ok"


# ---------- Telegram ----------

def eur(x):
    return f"{x:,.2f} €".replace(",", " ").replace(".", ",") if x is not None else "?"


def message(d, site_url):
    lines = [f"<b>{html.escape(d['t'])}</b>"]
    rel = d.get("rel")
    prix = f"🔻 <b>{eur(d['p1'])}</b>"
    if d.get("p0"):
        drop = round((1 - d["p1"] / d["p0"]) * 100)
        prix += f" au lieu de <s>{eur(d['p0'])}</s> (−{drop} %)"
    lines.append(prix)
    if d.get("m"):
        lines.append(f"Chez {html.escape(d['m'])}")
    if d.get("u"):
        lines.append(f'👉 <a href="{html.escape(d["u"])}">Voir l\'offre chez le marchand</a>')
    if rel is not None:
        lines.append(f"🎯 Fiabilité estimée : <b>{rel} %</b>" + (" (provisoire)" if d.get("rel_n", 0) < RELIABLE_N else ""))
    lines.append("Erreur de prix possible : le marchand peut annuler. Lien affilié possible.")
    if site_url:
        lines.append(f'<a href="{html.escape(site_url)}">Toutes les erreurs sur PrixBug</a>')
    return "\n".join(lines)


def tg(method, params, tries=3):
    """Appel à l'API Telegram, en respectant la limite de débit (erreur 429 + retry_after)."""
    token = re.sub(r"\s", "", os.environ.get("TELEGRAM_TOKEN") or "")  # espace ou retour à la ligne collé avec le jeton
    params = {k: v.strip() if k == "chat_id" and isinstance(v, str) else v for k, v in params.items()}
    body = urllib.parse.urlencode(params).encode()
    for i in range(tries):
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}", data=body)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                res = json.load(r)
            return res.get("result") if res.get("ok") else None
        except urllib.error.HTTPError as e:
            try:
                info = json.load(e)
            except Exception:
                info = {}
            wait = (info.get("parameters") or {}).get("retry_after")
            if e.code == 429 and wait and i < tries - 1:
                time.sleep(min(int(wait), 30) + 1)
                continue
            print("Telegram:", method, e.code, info.get("description", ""), file=sys.stderr)
            return None
        except Exception as e:  # une erreur Telegram ne doit pas bloquer le reste
            print("Telegram:", method, e, file=sys.stderr)
            if i < tries - 1:
                time.sleep(2)
    return None


def buttons_for(d):
    """Boutons de retour d'expérience : ils alimentent le score de fiabilité."""
    return {"inline_keyboard": [[{"text": "✅ Commande expédiée", "callback_data": "ok:" + d["id"]},
                                 {"text": "❌ Annulée", "callback_data": "ko:" + d["id"]}]]}


def send(chat_id, text, img=None, buttons=None):
    """Publie un message (avec la photo du produit si on l'a). Renvoie l'id du message."""
    if not os.environ.get("TELEGRAM_TOKEN") or not chat_id:
        print(f"[à blanc] -> {chat_id or '?'} {'[photo] ' if img else ''}\n{text}\n")
        return 0
    extra = {"reply_markup": json.dumps(buttons)} if buttons else {}
    if img and len(text) <= 1024:
        r = tg("sendPhoto", {"chat_id": chat_id, "photo": img, "caption": text, "parse_mode": "HTML", **extra})
        if r:
            return r.get("message_id")
    r = tg("sendMessage", {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                           "link_preview_options": json.dumps({"is_disabled": True}), **extra})
    return r.get("message_id") if r else None


def mark_expired(chat_id, msg_id, text, photo, buttons=None):
    """Ajoute « ❌ Expirée » en tête d'un message déjà publié."""
    if not os.environ.get("TELEGRAM_TOKEN") or not chat_id or not msg_id:
        print(f"[à blanc] expirée -> {chat_id} #{msg_id}")
        return
    new = "❌ <b>Expirée</b> : le prix n'est plus en ligne.\n\n" + text
    extra = {"reply_markup": json.dumps(buttons)} if buttons else {}
    if photo:
        tg("editMessageCaption", {"chat_id": chat_id, "message_id": msg_id, "caption": new[:1024], "parse_mode": "HTML", **extra})
    else:
        tg("editMessageText", {"chat_id": chat_id, "message_id": msg_id, "text": new, "parse_mode": "HTML", **extra})


def _chats_seen(updates):
    """Chaînes et groupes que le bot a vus passer (message publié, ajout comme admin, message transféré)."""
    found = {}
    for u in updates or []:
        for chat in ((u.get("channel_post") or {}).get("chat"), (u.get("my_chat_member") or {}).get("chat"),
                     ((u.get("message") or {}).get("forward_origin") or {}).get("chat"),
                     (u.get("message") or {}).get("forward_from_chat")):
            if chat and chat.get("type") in ("channel", "supergroup", "group"):
                found[str(chat["id"])] = chat.get("title") or chat.get("username") or "?"
    return found


def diagnostic_telegram(cfg):
    """Vérifie pas à pas la configuration Telegram et publie un message de test dans chaque chaîne.
    Renvoie (tout_va_bien, lignes du rapport). Lancé par « python veille.py --test-telegram »."""
    out, ok = [], True
    if not os.environ.get("TELEGRAM_TOKEN"):
        return False, ["❌ Secret TELEGRAM_TOKEN absent : ajoute-le dans Settings > Secrets and variables > Actions."]
    me = tg("getMe", {})
    if not me:
        return False, ["❌ Jeton refusé par Telegram : recopie exactement celui donné par @BotFather (sans espace)."]
    out.append(f"✅ Bot reconnu : @{me.get('username')}")
    if cfg.get("bot_username") != me.get("username"):
        out.append(f"⚠️  Mets \"bot_username\": \"{me.get('username')}\" dans config.json (sans @).")
    seen = _chats_seen(tg("getUpdates", {"timeout": 0, "allowed_updates": json.dumps(
        ["message", "channel_post", "my_chat_member"])}))
    if seen:
        out.append("ℹ️  Chaînes repérées par le bot :")
        out += [f"     « {title} » → {cid}" for cid, title in seen.items()]
    for label, var in (("gratuite", "FREE_CHAT_ID"), ("Premium", "PREMIUM_CHAT_ID")):
        cid = (os.environ.get(var) or "").strip()
        if not cid:
            ok = False
            out.append(f"❌ Chaîne {label} : secret {var} absent." + (" Prends l'identifiant ci-dessus." if seen else
                       " Publie un message dans la chaîne puis relance ce test tout de suite pour voir son identifiant."))
            continue
        chat = tg("getChat", {"chat_id": cid})
        if not chat:
            ok = False
            out.append(f"❌ Chaîne {label} ({cid}) introuvable : vérifie {var} et que le bot est bien administrateur.")
            continue
        member = tg("getChatMember", {"chat_id": cid, "user_id": me.get("id")}) or {}
        can_post = member.get("status") == "creator" or (
            member.get("status") == "administrator" and member.get("can_post_messages", chat.get("type") != "channel"))
        if not can_post:
            ok = False
            out.append(f"❌ Chaîne {label} « {chat.get('title')} » : le bot doit être administrateur avec le droit de publier.")
            continue
        sent = tg("sendMessage", {"chat_id": cid, "disable_notification": "true",
                                  "text": f"✅ Test PrixBug : le bot peut publier dans cette chaîne ({label})."})
        if not sent:
            ok = False
            out.append(f"❌ Chaîne {label} « {chat.get('title')} » : le message de test a été refusé.")
            continue
        out.append(f"✅ Chaîne {label} « {chat.get('title')} » : message de test publié.")
        if label == "Premium" and premium_cfg(cfg)[0] and member.get("status") == "administrator" and not member.get("can_invite_users"):
            ok = False
            out.append("❌ Chaîne Premium : donne au bot le droit « Inviter des abonnés » (ou « Ajouter des abonnés »), "
                       "sinon il ne peut pas envoyer leur accès aux abonnés Stripe.")
        elif label == "Premium" and premium_cfg(cfg)[0] and member.get("can_restrict_members") is False:
            out.append("⚠️  Chaîne Premium : si Telegram le propose, donne aussi au bot le droit de bannir ou retirer des abonnés, "
                       "pour qu'il retire ceux qui arrêtent de payer.")
        if label == "gratuite" and chat.get("username") and not cfg.get("free_url"):
            out.append(f"⚠️  Mets \"free_url\": \"https://t.me/{chat['username']}\" dans config.json : le bouton du site y mènera.")
        if label == "gratuite" and not chat.get("username"):
            out.append("⚠️  La chaîne gratuite est privée : passe-la en publique pour qu'elle soit trouvable et partageable.")
    if premium_cfg(cfg)[0]:
        if not os.environ.get("STRIPE_SECRET_KEY"):
            ok = False
            out.append("❌ Stripe : secret STRIPE_SECRET_KEY absent (clé limitée en lecture, voir le LISEZMOI).")
        elif stripe_get("checkout/sessions", {"limit": 1}) is None or stripe_get("subscriptions", {"limit": 1, "status": "all"}) is None:
            ok = False
            out.append("❌ Stripe : clé refusée. Il faut une clé limitée avec « Checkout Sessions » et « Subscriptions » en lecture.")
        else:
            out.append("✅ Stripe : abonnements lisibles. Les nouveaux abonnés recevront leur accès dans les 15 minutes.")
    else:
        out.append("ℹ️  Premium : pas encore de lien de paiement Stripe dans config.json (premium > payment_link).")
    if ok:
        out.append("🎉 Tout est prêt : chaque nouvelle erreur de prix partira automatiquement dans les chaînes.")
    return ok, out


# ---------- Score de fiabilité ----------
#
# Probabilité estimée que le marchand honore la commande.
#   1. Point de départ selon l'ampleur de la baisse (PRIORS) : plus le prix est absurde,
#      plus l'annulation est probable. Ce sont des hypothèses de départ, pas des mesures.
#   2. Correction par l'historique du marchand : chaque erreur passée dont les abonnés ont
#      signalé l'issue (✅ expédiée / ❌ annulée) compte pour une observation.
#   score = (commandes honorées + K × point de départ) / (erreurs observées + K)
#   Avec peu d'observations, le score reste proche du point de départ ; avec beaucoup,
#   il suit l'historique réel du marchand. En dessous de RELIABLE_N observations : « provisoire ».

PRIORS = [(0.98, 0.15), (0.90, 0.30), (0.80, 0.45), (0.70, 0.60), (0.0, 0.70)]
K = 4
RELIABLE_N = 5


def prior(drop):
    for threshold, p in PRIORS:
        if drop >= threshold:
            return p
    return PRIORS[-1][1]


def saving(d):
    """Économie d'un membre qui a commandé : prix habituel moins prix payé."""
    if not d or not d.get("p0") or d.get("p1") is None:
        return 0
    return round(max(0, d["p0"] - d["p1"]), 2)


def record_saving(state, amount, before, after):
    """Compteur public : seules les commandes déclarées expédiées (✅) par les membres comptent.
    Un membre qui change d'avis (✅ puis ❌) est retiré du compteur."""
    sv = state.setdefault("savings", {"eur": 0, "orders": 0})
    sign = (after == 1) - (before == 1)
    if sign:
        sv["eur"] = round(max(0, sv["eur"] + sign * amount), 2)
        sv["orders"] = max(0, sv["orders"] + sign)


def lifetime(state, min_n=5):
    """Durée de vie médiane (minutes) des erreurs déjà disparues, mesurée par la revérification."""
    life = sorted(state.get("lifetimes", []))
    return {"med_min": life[len(life) // 2], "n": len(life)} if len(life) >= min_n else None


def outcome(votes):
    """Issue d'une erreur d'après les votes : True honorée, False annulée, None inconnue."""
    total = sum(votes.values())
    return None if not votes or total == 0 else total > 0


def merchant_stats(state, merchant):
    key = (merchant or "").strip().lower()
    ok = n = 0
    for o in state.get("outcomes", {}).values():
        if o.get("m") == key:
            res = outcome(o.get("v", {}))
            if res is not None:
                n += 1
                ok += res
    return ok, n


def reliability(state, d):
    if not d.get("p0") or d.get("p1") is None:
        return None, 0
    ok, n = merchant_stats(state, d.get("m"))
    p = prior(1 - d["p1"] / d["p0"])
    return round(100 * (ok + K * p) / (n + K)), n


# ---------- Abonnés : alertes sur mesure et parrainage ----------

CATS = ["High-tech", "Maison", "Électroménager", "Mode", "Beauté", "Sport", "Jeux vidéo", "Jouets", "Voyage", "Autre"]
DAY = 24 * 3600 * 1000


def b36(n):
    digits, out = "0123456789abcdefghijklmnopqrstuvwxyz", ""
    while True:
        n, r = divmod(n, 36)
        out = digits[r] + out
        if n == 0:
            return out


def parse_prefs(payload):
    """Lien d'inscription du site : p + catégories (2 car. base 36) + baisse (2 chiffres) + marques séparées par _.
    Exemple : p0380apple_sony → High-tech + Maison, −80 % minimum, marques Apple ou Sony."""
    m = re.fullmatch(r"p([0-9a-z]{2})(\d{2})([a-z0-9_-]*)", payload or "")
    if not m:
        return None
    mask = int(m.group(1), 36)
    cats = [c for i, c in enumerate(CATS) if mask >> i & 1]
    brands = [b.replace("-", " ") for b in m.group(3).split("_") if b][:8]
    return {"cats": cats, "min": max(70, min(99, int(m.group(2)))), "brands": brands}


def matches(u, d):
    if u.get("cats") and d.get("c") not in u["cats"]:
        return False
    drop = round((1 - d["p1"] / d["p0"]) * 100) if d.get("p0") else None
    if drop is None or drop < u.get("min", 70):
        return False
    if u.get("brands"):
        hay = " " + re.sub(r"[^a-z0-9]+", " ", ((d.get("brand") or "") + " " + d.get("t", "")).lower()) + " "
        return any(" " + re.sub(r"[^a-z0-9]+", " ", b.lower()).strip() + " " in hay for b in u["brands"])
    return True


def prefs_text(u):
    cats = ", ".join(u.get("cats") or []) or "toutes"
    brands = ", ".join(u.get("brands") or []) or "toutes"
    return f"Catégories : {cats}\nMarques : {brands}\nBaisse minimale : −{u.get('min', 70)} %"


def is_member(chat_id, uid, cache):
    """L'utilisateur est-il membre de la chaîne Premium ? (le bot doit en être administrateur)"""
    if uid in cache:
        return cache[uid]
    ok = False
    if chat_id and os.environ.get("TELEGRAM_TOKEN"):
        r = tg("getChatMember", {"chat_id": chat_id, "user_id": uid}, tries=1)
        ok = bool(r) and r.get("status") in ("member", "administrator", "creator", "restricted")
    cache[uid] = ok
    return ok


def is_premium(state, uid, now, cache):
    u = state.get("users", {}).get(uid, {})
    return u.get("premium_until", 0) > now or is_member(os.environ.get("PREMIUM_CHAT_ID"), uid, cache)


def handle_updates(cfg, state, now, updates=None):
    """Lit les messages reçus par le bot depuis le dernier passage (pas de serveur : la veille
    passe toutes les 15 minutes) : inscriptions, préférences, parrainage, votes ✅/❌."""
    users = state.setdefault("users", {})
    if updates is None:
        if not os.environ.get("TELEGRAM_TOKEN"):
            return
        updates = tg("getUpdates", {"offset": state.get("update_offset", 0), "timeout": 0,
                                    "allowed_updates": json.dumps(["message", "callback_query"])}) or []
    bot, site = cfg.get("bot_username", ""), cfg.get("site_url", "")
    for upd in updates:
        state["update_offset"] = upd["update_id"] + 1
        cq = upd.get("callback_query")
        if cq:
            m = re.fullmatch(r"(ok|ko):([\w-]+)", cq.get("data", ""))
            if m:
                uid = str(cq["from"]["id"])
                deal = next((d for d in state.get("deals", []) if d["id"] == m.group(2)), None)
                o = state.setdefault("outcomes", {}).setdefault(m.group(2), {"m": ((deal or {}).get("m") or "").lower(), "v": {},
                                                                             "s": saving(deal)})
                before, after = o["v"].get(uid), 1 if m.group(1) == "ok" else -1
                o["v"][uid] = after
                record_saving(state, o.get("s", 0), before, after)
                tg("answerCallbackQuery", {"callback_query_id": cq["id"], "text": "Merci, c'est noté !"}, tries=1)
            continue
        msg = upd.get("message") or {}
        if (msg.get("chat") or {}).get("type") != "private" or "from" not in msg:
            continue
        uid, text = str(msg["from"]["id"]), (msg.get("text") or "").strip()
        new = uid not in users
        u = users.setdefault(uid, {"cats": [], "brands": [], "min": 70, "on": True, "since": now,
                                   "premium_until": 0, "ref_by": None, "ref_done": False, "dm": {"day": "", "n": 0, "teased": False}})
        cmd, _, arg = text.partition(" ")
        cmd = cmd.split("@")[0].lower()
        reply = None
        if cmd == "/premium" or (cmd == "/start" and arg.strip() == "premium"):
            reply = premium_reply(cfg, uid, now)
        elif cmd in ("/resilier", "/abonnement"):
            reply = portal_reply(cfg)
        elif cmd == "/start":
            prefs = parse_prefs(arg.strip())
            ref = re.fullmatch(r"r([0-9a-z]{1,13})", arg.strip())
            if prefs:
                u.update(prefs, on=True)
                reply = "✅ Tes alertes sur mesure sont enregistrées :\n" + prefs_text(u)
            elif ref and new:
                rid = str(int(ref.group(1), 36))
                if rid in users and rid != uid:
                    u["ref_by"] = rid
                    joined_referral(cfg, users[rid], rid, now)
                reply = "👋 Bienvenue sur PrixBug ! Tu recevras ici les erreurs de prix qui te correspondent."
            else:
                reply = "👋 Bienvenue sur PrixBug ! Tu recevras ici les erreurs de prix qui te correspondent."
            if reply.startswith("👋"):
                reply += f"\n\nRègle tes catégories, marques et baisse minimale sur {site}/#mesure\n\n" + prefs_text(u)
        elif cmd in ("/prefs", "/preferences"):
            reply = prefs_text(u) + f"\n\nPour changer : {site}/#mesure"
        elif cmd == "/stop":
            u["on"] = False
            reply = "⏸ Alertes en pause. Envoie /reprendre pour les relancer."
        elif cmd == "/reprendre":
            u["on"] = True
            reply = "▶️ Alertes relancées."
        elif cmd == "/parrainage":
            goal = cfg.get("referral_join_goal", 3)
            reply = (f"🎁 Ton lien de parrainage : https://t.me/{bot}?start=r{b36(int(uid))}\n"
                     f"• {goal} amis qui ouvrent le bot avec ton lien = {cfg.get('referral_join_days', 7)} jours d'alertes en avant-première "
                     f"(tu en es à {u.get('joins', 0) % goal}/{goal}).\n"
                     f"• Chaque ami qui s'abonne à Premium = {cfg.get('referral_days', 30)} jours d'alertes sur mesure illimitées.")
        else:
            reply = ("Commandes : /prefs (mes réglages), /parrainage (mon lien), /stop (pause), /reprendre, "
                     "/premium (s'abonner), /resilier (arrêter l'abonnement).")
        if reply:
            send(uid, reply)


def joined_referral(cfg, parrain, rid, now):
    """Parrainage simple : tous les referral_join_goal amis qui ouvrent le bot avec le lien,
    le parrain reçoit referral_join_days jours de Premium (alertes en avant-première)."""
    goal, days = cfg.get("referral_join_goal", 3), cfg.get("referral_join_days", 7)
    parrain["joins"] = parrain.get("joins", 0) + 1
    if goal and parrain["joins"] % goal == 0:
        parrain["premium_until"] = max(parrain.get("premium_until", 0), now) + days * DAY
        send(rid, f"🎉 {goal} amis ont rejoint PrixBug grâce à toi : {days} jours d'alertes en avant-première offerts !")
    else:
        send(rid, f"👍 Un ami a rejoint PrixBug grâce à toi ({parrain['joins'] % goal}/{goal}).")


def reward_referrals(cfg, state, now, cache):
    """Un ami parrainé devient membre de la chaîne Premium : le parrain gagne referral_days jours."""
    users = state.get("users", {})
    days = cfg.get("referral_days", 30)
    checks = 0
    for uid, u in users.items():
        if not u.get("ref_by") or u.get("ref_done") or checks >= 50:
            continue
        if now - u.get("since", now) > 60 * DAY:  # parrainage valable 60 jours
            u["ref_done"] = True
            continue
        checks += 1
        if is_member(os.environ.get("PREMIUM_CHAT_ID"), uid, cache):
            u["ref_done"] = True
            parrain = users.get(u["ref_by"])
            if parrain:
                parrain["premium_until"] = max(parrain.get("premium_until", 0), now) + days * DAY
                send(u["ref_by"], f"🎁 Un ami s'est abonné grâce à toi : {days} jours d'alertes sur mesure illimitées offerts !")


def dm_alerts(cfg, state, d, now, cache):
    """Envoie l'alerte en message privé aux abonnés dont les réglages correspondent."""
    sent = 0
    today = paris_day(now)
    for uid, u in state.get("users", {}).items():
        if not u.get("on", True) or not matches(u, d):
            continue
        q = u.setdefault("dm", {"day": "", "n": 0, "teased": False})
        if q.get("day") != today:
            q.update(day=today, n=0, teased=False)
        if is_premium(state, uid, now, cache):
            mid = send(uid, message(d, cfg.get("site_url")), d.get("img"), buttons_for(d))
        elif q["n"] < cfg.get("free_dm_per_day", 3):
            q["n"] += 1
            mid = send(uid, message(d, cfg.get("site_url")), d.get("img"), buttons_for(d))
        else:
            if not q["teased"]:
                q["teased"] = True
                send(uid, teaser(d, cfg) + "\n(Tes 3 alertes gratuites du jour sont utilisées.)")
            continue
        sent += 1
        if mid and len(d["msgs"]) < 500:
            d["msgs"].append([uid, mid])
        time.sleep(0.04)  # reste sous la limite de 30 messages par seconde de Telegram
    return sent


# ---------- Premium payé par Stripe ----------
#
# Pas de serveur : à chaque passage (toutes les 15 minutes), la veille lit dans Stripe
# qui a payé, avec une clé en lecture seule (secret STRIPE_SECRET_KEY).
#   1. /premium au bot -> lien de paiement Stripe personnel (?client_reference_id=tg<id Telegram>).
#   2. Paiement reçu   -> le bot envoie un lien d'invitation à usage unique vers la chaîne Premium.
#   3. Abonnement fini -> le bot retire la personne de la chaîne et la prévient.
# Rien de Stripe n'est écrit dans state.json (public) : seulement les numéros de paiement déjà traités.

ACTIVE_SUB = ("active", "trialing", "past_due")  # past_due : Stripe retente le prélèvement
_stripe_cache = {}


def stripe_get(path, params=None):
    key = re.sub(r"\s", "", os.environ.get("STRIPE_SECRET_KEY") or "")
    if not key:
        return None
    url = "https://api.stripe.com/v1/" + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + key})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            msg = (json.load(e).get("error") or {}).get("message", "")
        except Exception:
            msg = ""
        print("Stripe:", path, e.code, msg, file=sys.stderr)
    except Exception as e:
        print("Stripe:", path, e, file=sys.stderr)
    return None


def stripe_list(path, params, max_pages=50):
    out, after = [], None
    for _ in range(max_pages):
        p = dict(params, limit=100, **({"starting_after": after} if after else {}))
        r = stripe_get(path, p)
        if r is None:
            return None
        out += r.get("data") or []
        if not r.get("has_more") or not r.get("data"):
            break
        after = r["data"][-1]["id"]
    return out


def stripe_people():
    """{id Telegram: {"active": bool, "ended": ms, "sessions": [ids]}} d'après Stripe (lu une fois par passage)."""
    if "v" not in _stripe_cache:
        v = None
        if os.environ.get("STRIPE_SECRET_KEY"):
            sessions = stripe_list("checkout/sessions", {"status": "complete"})
            subs = stripe_list("subscriptions", {"status": "all"}) if sessions is not None else None
            if subs is not None:
                v = premium_from_stripe(sessions, subs)
        _stripe_cache["v"] = v
    return _stripe_cache["v"]


def premium_from_stripe(sessions, subs):
    by_id = {s.get("id"): s for s in subs}
    people = {}
    for cs in sessions:
        m = re.fullmatch(r"tg(\d{1,20})", cs.get("client_reference_id") or "")
        if not m or cs.get("mode") != "subscription":
            continue
        p = people.setdefault(m.group(1), {"active": False, "ended": 0, "sessions": []})
        sub = by_id.get(cs.get("subscription"))
        if sub and sub.get("status") in ACTIVE_SUB:
            p["active"] = True
        elif sub:
            p["ended"] = max(p["ended"], (sub.get("ended_at") or sub.get("canceled_at") or 0) * 1000)
        p["sessions"].append(cs.get("id"))
    return people


def premium_cfg(cfg):
    p = cfg.get("premium") or {}
    ok = lambda u: u if str(u or "").startswith("https://") else ""
    return ok(p.get("payment_link")), ok(p.get("portal_url")), p.get("price") or "4,99 €"


def subscribe_url(cfg):
    """Lien « S'abonner » du site et des teasers : le bot, qui donne ensuite le lien de paiement personnel."""
    if premium_cfg(cfg)[0] and cfg.get("bot_username"):
        return f"https://t.me/{cfg['bot_username']}?start=premium"
    return cfg.get("subscribe_url", "")


def chat_status(chat_id, uid):
    r = tg("getChatMember", {"chat_id": chat_id, "user_id": uid}, tries=1) or {}
    return r.get("status", "")


def premium_invite(uid, now):
    """Lien d'invitation personnel : une seule personne, valable 7 jours."""
    chat = os.environ.get("PREMIUM_CHAT_ID")
    if chat_status(chat, uid) in ("member", "administrator", "creator"):
        send(uid, "✅ Ton abonnement Premium est actif et tu es déjà dans la chaîne Premium.")
        return True
    tg("unbanChatMember", {"chat_id": chat, "user_id": uid, "only_if_banned": "true"}, tries=1)
    link = tg("createChatInviteLink", {"chat_id": chat, "member_limit": 1, "name": "Stripe",
                                       "expire_date": now // 1000 + 7 * 86400})
    if not link or not link.get("invite_link"):
        send(uid, "✅ Paiement bien reçu, merci ! Ton accès arrive au prochain passage du bot (15 minutes environ).")
        return False
    send(uid, "✅ Merci, ton abonnement Premium est actif !\n\nRejoins la chaîne Premium avec ce lien personnel "
              f"(une seule personne, valable 7 jours) :\n{html.escape(link['invite_link'])}\n\n"
              "Lien perdu ? Envoie /premium.")
    return True


def stripe_sync(cfg, state, now, people=None):
    """Ajoute les nouveaux abonnés à la chaîne Premium et retire ceux dont l'abonnement est fini."""
    if people is None:
        people = stripe_people()
    chat = os.environ.get("PREMIUM_CHAT_ID")
    if people is None or not chat or not os.environ.get("TELEGRAM_TOKEN"):
        return
    st = state.setdefault("stripe", {"done": []})
    done = set(st["done"])
    link, portal, _ = premium_cfg(cfg)
    for uid, p in people.items():
        new = [s for s in p["sessions"] if s not in done]
        if new and (not p["active"] or premium_invite(uid, now)):
            st["done"] += new
            done.update(new)
        if not p["active"] and now - p["ended"] < 40 * DAY:
            if chat_status(chat, uid) in ("member", "restricted"):  # jamais un administrateur
                tg("banChatMember", {"chat_id": chat, "user_id": uid})
                tg("unbanChatMember", {"chat_id": chat, "user_id": uid, "only_if_banned": "true"})
                send(uid, "Ton abonnement Premium est terminé : tu as été retiré de la chaîne Premium. "
                          "Merci d'avoir été abonné ! Pour revenir, envoie /premium.")
    del st["done"][:-3000]


def premium_reply(cfg, uid, now):
    link, portal, price = premium_cfg(cfg)
    if not link:
        return "⏳ L'abonnement Premium arrive bientôt. En attendant, rejoins la chaîne gratuite : " + cfg.get("free_url", "")
    p = (stripe_people() or {}).get(uid)
    if p and p["active"]:
        premium_invite(uid, now)
        return f"Pour gérer ou arrêter ton abonnement : {portal}" if portal else None
    sep = "&" if "?" in link else "?"
    return (f"💎 PrixBug Premium : {price} par mois, sans engagement.\n"
            "• Toutes les erreurs de prix, dès qu'elles sont vérifiées\n"
            "• Alertes sur mesure illimitées\n\n"
            f"Paiement sécurisé par Stripe (carte, Apple Pay) :\n{html.escape(link + sep + 'client_reference_id=tg' + uid)}\n\n"
            "Ce lien est personnel : tu recevras ici ton accès à la chaîne Premium "
            "dans les 15 minutes qui suivent le paiement.")


def portal_reply(cfg):
    portal = premium_cfg(cfg)[1]
    if not portal:
        return "Pour arrêter ton abonnement, réponds simplement ici : on s'en occupe."
    return (f"Pour arrêter ton abonnement ou changer de carte : {portal}\n"
            "(connexion avec l'e-mail donné au paiement). Ton accès reste ouvert jusqu'à la fin du mois payé.")


# ---------- Passage ----------

def paris_day(ms):
    from zoneinfo import ZoneInfo
    from datetime import datetime
    return datetime.fromtimestamp(ms / 1000, ZoneInfo("Europe/Paris")).strftime("%Y-%m-%d")


def teaser(d, cfg):
    bits = [f"🔒 Nouvelle erreur de prix réservée aux abonnés"]
    if d.get("p0"):
        bits.append(f"(−{round((1 - d['p1'] / d['p0']) * 100)} %, {html.escape(d.get('c') or 'Autre')})")
    else:
        bits.append(f"({html.escape(d.get('c') or 'Autre')})")
    text = " ".join(bits)
    if subscribe_url(cfg):
        text += f'\n<a href="{html.escape(subscribe_url(cfg))}">S\'abonner pour la recevoir tout de suite</a>'
    return text


def run(cfg, state, raws=None, now=None, history=None):
    """Chaque jour, les free_per_day premières alertes vont aussi dans la chaîne gratuite.
    Les suivantes ne vont que dans la chaîne premium ; la chaîne gratuite reçoit un teaser."""
    now = now or int(time.time() * 1000)
    raws = raws or {}
    seen = set(state.setdefault("seen", []))
    deals = state.setdefault("deals", [])
    history = history or DictHistory(state.setdefault("history", {}))
    fetched = state.setdefault("fetched", {})
    counts = state.setdefault("products", {})
    quota = state.setdefault("quota", {"day": "", "used": 0})
    today = paris_day(now)
    if quota["day"] != today:
        quota.update(day=today, used=0)
    premium, free = os.environ.get("PREMIUM_CHAT_ID"), os.environ.get("FREE_CHAT_ID")
    cache = {}
    try:
        handle_updates(cfg, state, now, updates=raws.get("_updates"))
    except Exception as e:
        print("Messages du bot ignorés :", e, file=sys.stderr)
    try:
        stripe_sync(cfg, state, now)
    except Exception as e:
        print("Abonnements Stripe non vérifiés :", e, file=sys.stderr)

    found = []
    for src in cfg.get("sources", []):
        if src.get("enabled") is False:
            continue
        try:
            if src["type"] == "rss":
                found += read_rss(src, raws.get(src["name"]))
            elif src["type"] == "feed":
                # Un flux de plusieurs centaines de Mo n'est relu que toutes les every_min minutes.
                last = fetched.get(src["name"], 0)
                if src["name"] not in raws and now - last < src.get("every_min", 60) * 60000:
                    continue
                found += read_feed(src, history, raws.get(src["name"]))
                fetched[src["name"]] = now
                counts[src["name"]] = src.pop("_count", 0)
        except Exception as e:
            print(f"Source {src['name']} ignorée : {e}", file=sys.stderr)

    published = []
    for d in sorted((d for d in found if d["id"] not in seen), key=lambda d: d["at"]):
        seen.add(d["id"])
        # Règle stricte : on ne publie que si la page du marchand affiche encore ce prix.
        status = verify(d)
        if status != "ok" and (cfg.get("require_verified", True) or status == "gone"):
            print(f"Écartée ({status}) : {d['t']}")
            continue
        d["u"] = affiliate(d.get("u") or d.get("mu"), cfg.get("affiliation", {}))
        d["seen_at"] = d["checked_at"] = now
        d["rel"], d["rel_n"] = reliability(state, d)
        state.setdefault("outcomes", {})[d["id"]] = {"m": (d.get("m") or "").lower(), "v": {}, "s": saving(d)}
        text = message(d, cfg.get("site_url"))
        d["msgs"] = [[premium, send(premium, text, d.get("img"), buttons_for(d))]]
        if quota["used"] < cfg.get("free_per_day", 3):
            d["free"] = True
            quota["used"] += 1
            d["msgs"].append([free, send(free, text, d.get("img"), buttons_for(d))])
        else:
            d["free"] = False
            if cfg.get("teaser", True):
                send(free, teaser(d, cfg))
        deals.insert(0, d)
        published.append(d)
        try:
            dm_alerts(cfg, state, d, now, cache)
        except Exception as e:
            print("Alertes privées interrompues :", e, file=sys.stderr)

    # Re-vérifie les alertes récentes : celles dont le prix a disparu sont marquées « expirée ».
    checks = 0
    for d in deals:
        if d.get("exp") or not d.get("mu") or now - d.get("seen_at", d["at"]) > cfg.get("recheck_h", 48) * 3600000:
            continue
        if any(d is x for x in published) or checks >= cfg.get("recheck_max", 15):
            continue
        checks += 1
        d["checked_at"] = now
        if verify(d) == "gone":
            d["exp"], d["exp_at"] = 1, now
            life = state.setdefault("lifetimes", [])
            life.append(round((now - d.get("seen_at", d["at"])) / 60000))
            del life[:-300]
            for chat, mid in d.get("msgs", []):
                mark_expired(chat, mid, message(d, cfg.get("site_url")), d.get("img"), buttons_for(d))

    try:
        reward_referrals(cfg, state, now, cache)
    except Exception as e:
        print("Parrainage non vérifié :", e, file=sys.stderr)
    outcomes = state.setdefault("outcomes", {})
    for k in list(outcomes)[:-5000]:
        del outcomes[k]
    state["seen"] = list(seen)[-5000:]
    state["deals"] = deals[: cfg.get("keep", 300)]
    return published


def public_deals(cfg, state, now):
    """Fil du site : les alertes gratuites en entier ; les alertes premium sont masquées
    pendant reveal_after_h heures (catégorie et baisse visibles), puis affichées."""
    reveal = cfg.get("reveal_after_h", 24) * 3600 * 1000
    out = []
    for d in state.get("deals", []):
        if d.get("free", True) or now - d.get("seen_at", d["at"]) >= reveal:
            clean = {k: v for k, v in d.items() if k not in ("seen_at", "msgs", "mu", "social")}
            clean["rel"], clean["rel_n"] = reliability(state, d)
            clean["ok"], clean["ko"] = votes(state, d["id"])  # preuve sociale : commandes déclarées
            if clean.get("t") and not clean.get("demo"):
                clean["pg"] = page_path(d)
            for k in ("u", "su", "img"):
                if clean.get(k) and not str(clean[k]).startswith("https://"):
                    clean[k] = None
            out.append(clean)
        else:
            out.append({"id": d["id"], "locked": True, "c": d.get("c"), "p1": None,
                        "drop": round((1 - d["p1"] / d["p0"]) * 100) if d.get("p0") and d.get("p1") else None,
                        "at": d["at"], "src": d.get("src")})
    return out


# Compteur de visites GoatCounter (sans cookie) : tableau de bord sur https://prixbug.goatcounter.com
GOATCOUNTER_TAG = '<script data-goatcounter="https://prixbug.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>\n'

# ---------- Leviers d'audience : pages par erreur, palmarès, sitemap, réseaux sociaux ----------
# Tout est généré en HTML statique (aucun script, aucun traceur) pour rester rapide et bien référencé.

BASE_URL = "https://prixbug.fr"
CAT_PATHS = {"High-tech": "M30 34h40v26H30zM44 66h12", "Maison": "M28 50 50 32l22 18M34 46v22h32V46",
             "Électroménager": "M36 30h28v40H36zM36 44h28M44 37h2",
             "Mode": "M38 32l-10 8 6 8 4-3v25h24V45l4 3 6-8-10-8c-2 5-6 7-12 7s-10-2-12-7z",
             "Beauté": "M44 30h12v10H44zM40 40h20v30H40z", "Sport": "M50 30a20 20 0 1 0 .1 0M30 50h40M50 30v40",
             "Jeux vidéo": "M30 42h40v18H30zM38 47v8M34 51h8M58 49h.1M63 53h.1",
             "Jouets": "M50 30l6 12 13 2-9 9 2 13-12-6-12 6 2-13-9-9 13-2z", "Voyage": "M30 56l40-16-6 18-10-6-6 10-2-12z",
             "Autre": "M32 42l14-12h22v22L54 66 32 44zM60 38h.1"}
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def site_base(cfg):
    u = (cfg.get("site_url") or "").rstrip("/")
    return u if u.startswith("https://") else BASE_URL


def drop_of(d):
    return round((1 - d["p1"] / d["p0"]) * 100) if d.get("p0") and d.get("p1") is not None else None


def slugify(text, max_len=60):
    import unicodedata
    s = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return (s[:max_len].rsplit("-", 1)[0] if len(s) > max_len else s) or "erreur"


def page_path(d):
    """Chemin de la page d'une erreur, relatif à docs/ : erreur/<titre>-<id>.html (stable)."""
    return f"erreur/{slugify(d.get('t'))}-{re.sub(r'[^a-z0-9]', '', str(d['id']).lower())}.html"


def votes(state, deal_id):
    v = (state.get("outcomes", {}).get(deal_id) or {}).get("v", {})
    return sum(1 for x in v.values() if x == 1), sum(1 for x in v.values() if x == -1)


def fr_date(ms, hour=False):
    from zoneinfo import ZoneInfo
    from datetime import datetime
    t = datetime.fromtimestamp(ms / 1000, ZoneInfo("Europe/Paris"))
    s = f"{t.day} {MOIS[t.month - 1]} {t.year}"
    return s + f" à {t.hour} h {t.minute:02d}" if hour else s


def iso_date(ms):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def update_archive(state, public, now, max_n=3000):
    """Garde un résumé de chaque erreur rendue publique (gratuite, ou premium après 24 h), pour
    ses pages de référencement et le palmarès, même quand elle a quitté le fil du site."""
    arch = state.setdefault("archive", {})
    for d in public:
        if d.get("locked") or d.get("demo") or not d.get("t") or d.get("p1") is None:
            continue
        ok, ko = votes(state, d["id"])
        arch[d["id"]] = {k: d.get(k) for k in ("id", "t", "m", "c", "p1", "p0", "at", "exp", "exp_at", "img", "u", "rel", "rel_n")}
        arch[d["id"]].update(ok=ok, ko=ko)
    for k in sorted(arch, key=lambda k: arch[k].get("at", 0))[:-max_n]:
        del arch[k]
    return arch


def _e(x):
    return html.escape(str(x if x is not None else ""))


def gem_svg(cat, cls="gem"):
    return (f'<svg class="{cls}" viewBox="0 0 100 100" aria-hidden="true"><use href="#gem"/><path d="{CAT_PATHS.get(cat, CAT_PATHS["Autre"])}" '
            'fill="none" stroke="#fff" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/></svg>')


GEM_DEFS = """<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
<linearGradient id="liq" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d4c2ff" stop-opacity=".95"/><stop offset=".12" stop-color="#b393ff" stop-opacity=".9"/><stop offset=".5" stop-color="#8a5cf6"/><stop offset="1" stop-color="#5a2bd0"/></linearGradient><linearGradient id="liqB" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7b4fe8" stop-opacity=".75"/><stop offset="1" stop-color="#3d1a9e" stop-opacity=".9"/></linearGradient><radialGradient id="caus"><stop offset="0" stop-color="#fff" stop-opacity=".28"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<clipPath id="tileIn"><rect x="14" y="14" width="72" height="72" rx="20"/></clipPath>
<symbol id="gem" viewBox="0 0 100 100">
   <rect x="14" y="14" width="72" height="72" rx="20" fill="rgba(255,255,255,.04)"/>
   <g clip-path="url(#tileIn)"><g class="slosh"><path class="wv back" d="M-100 54q15.0 -3.5 30.0 0t30.0 0t30.0 0 30.0 0 30.0 0 30.0 0 30.0 0 30.0 0 30.0 0 30.0 0V112H-100z" fill="url(#liqB)"/><path class="wv front" d="M-100 56q12.5 -4.5 25.0 0t25.0 0t25.0 0 25.0 0 25.0 0 25.0 0 25.0 0 25.0 0 25.0 0 25.0 0 25.0 0 25.0 0V112H-100z" fill="url(#liq)"/><path class="wv front" d="M-100 56q12.5 -4.5 25.0 0t25.0 0t25.0 0 25.0 0 25.0 0 25.0 0 25.0 0 25.0 0 25.0 0 25.0 0 25.0 0 25.0 0" fill="none" stroke="#efe6ff" stroke-width="1.6" stroke-opacity=".75"/><ellipse cx="50" cy="74" rx="30" ry="9" fill="url(#caus)"/></g><g fill="#fff" fill-opacity=".55"><circle class="bub b0" cx="34" cy="80" r="1.8"/><circle class="bub b1" cx="62" cy="78" r="2.6"/><circle class="bub b2" cx="72" cy="82" r="1.4"/></g></g>
   <rect x="14" y="14" width="72" height="72" rx="20" fill="none" stroke="#e7e0ff" stroke-width="5"/>
   <path d="M24 28v16" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity=".55"/>
  </symbol>
</defs></svg>"""

PAGE_CSS = """@font-face{font-family:"Inter Tight";src:url(__R__fonts/inter-tight.woff2) format("woff2");font-weight:700 800;font-display:swap}
@font-face{font-family:Inter;src:url(__R__fonts/inter.woff2) format("woff2");font-weight:400 700;font-display:swap}
:root{color-scheme:dark;--ink:#f3f0ff;--mut:#a39cc0;--vio:#6d3ae0;--lav:#b9a4ff;--rose:#ff5ca8;--mint:#5be3a6;--edge:rgba(185,164,255,.16)}
*{box-sizing:border-box;min-width:0}
html{background:#07060d}body{margin:0;background:radial-gradient(40% 30% at 50% 0%,rgba(109,58,224,.32),transparent 70%) no-repeat,#07060d;color:var(--ink);font:16px/1.6 Inter,system-ui,sans-serif;overflow-x:clip}
main{max-width:900px;margin:0 auto;padding:20px max(4vw,16px) 64px}
a{color:var(--lav)}:focus-visible{outline:2px solid var(--lav);outline-offset:3px;border-radius:10px}
.home{display:inline-flex;gap:10px;align-items:center;text-decoration:none;color:var(--ink);font:800 20px "Inter Tight",Inter,sans-serif;letter-spacing:-.03em;min-height:44px}
.home img{width:36px;height:36px}.l{color:var(--lav)}
.crumb{font-size:14px;color:var(--mut);margin:18px 0 0}.crumb a{color:var(--mut);display:inline-block;padding:10px 0}
h1,h2,.now,.big{font-family:"Inter Tight",Inter,sans-serif;font-weight:800;letter-spacing:-.03em}
h1{font-size:clamp(28px,4.6vw,44px);line-height:1.08;margin:10px 0 14px;text-wrap:balance}
h2{font-size:clamp(22px,3vw,30px);line-height:1.1;margin:44px 0 12px}
.glass{background:linear-gradient(165deg,#15111f,#0c0a14);border:1px solid var(--edge);border-radius:24px;box-shadow:inset 0 1px 0 rgba(255,255,255,.08)}
.hero{display:grid;grid-template-columns:minmax(0,220px) minmax(0,1fr);gap:24px;padding:22px;align-items:center}
.pic{aspect-ratio:1;border-radius:18px;display:grid;place-items:center;background:radial-gradient(55% 55% at 50% 45%,rgba(109,58,224,.35),transparent 72%),#0a0812;overflow:hidden}
.pic img{width:100%;height:100%;object-fit:contain;padding:12px;background:#fff}.pic .gem{width:62%;height:auto}
.price{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}.now{font-size:44px;line-height:1;color:var(--lav)}
.was{color:var(--mut);text-decoration:line-through}
.shard{display:inline-block;font:800 18px/1 "Inter Tight",Inter,sans-serif;color:#fff;padding:9px 14px;border-radius:999px;background:linear-gradient(135deg,#ff5ca8,#c43be0)}
.pill{display:inline-block;font-size:13px;font-weight:700;padding:4px 11px;border-radius:99px;border:1px solid var(--edge);margin:10px 0}
.ok{color:var(--mint);border-color:rgba(91,227,166,.35)}.off{color:var(--mut)}
.mut,.note{color:var(--mut)}.note{font-size:14px}
.facts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:16px 0 0;padding:0;list-style:none}
.facts li{padding:14px 16px}.facts b{display:block;font:800 24px/1.1 "Inter Tight",Inter,sans-serif}.facts span{font-size:13px;color:var(--mut)}
.cta{display:inline-flex;align-items:center;justify-content:center;min-height:48px;padding:12px 24px;border-radius:999px;background:var(--vio);color:#fff;font-weight:600;text-decoration:none;box-shadow:0 12px 40px -6px rgba(109,58,224,.75)}
.ghost{display:inline-flex;align-items:center;min-height:44px;padding:10px 18px;border-radius:999px;border:1px solid var(--edge);color:var(--ink);font-weight:600;text-decoration:none}
.acts{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px}
.join{padding:24px;margin-top:36px;display:flex;gap:18px;align-items:center;flex-wrap:wrap}.join .gem{width:64px;height:64px;flex:none}.join div{flex:1 1 260px}.join p{margin:4px 0 0;color:var(--mut)}
.list{list-style:none;margin:0;padding:0;display:grid;gap:10px}
.list a{display:grid;grid-template-columns:56px minmax(0,1fr) auto;gap:14px;align-items:center;padding:10px 16px 10px 10px;text-decoration:none;color:var(--ink);min-height:48px}
.list .gem{width:56px;height:56px}.list b{font-weight:600}.list small{display:block;color:var(--mut);font-size:13px}
.list .shard{font-size:15px;padding:7px 11px}
.rank{counter-reset:r}.rank a::before{counter-increment:r;content:counter(r);position:absolute;margin:-30px 0 0 -4px;font:800 13px/1 Inter,sans-serif;color:#fff;background:var(--vio);border-radius:99px;padding:4px 7px}
.rank li{position:relative}
footer{margin-top:56px;border-top:1px solid rgba(255,255,255,.07);padding-top:20px;color:var(--mut);font-size:13px}footer a{color:var(--mut)}
@media(prefers-reduced-motion:no-preference){.slosh{animation:slosh 6s ease-in-out infinite;transform-origin:50% 60%}.wv.front{animation:wave 3.2s linear infinite}.wv.back{animation:wave2 5.5s linear infinite}.bub{animation:bub 4.5s ease-in infinite;opacity:0}.b1{animation-delay:-1.6s;animation-duration:5.2s}.b2{animation-delay:-3.1s;animation-duration:3.8s}}
@keyframes wave{to{transform:translateX(-50px)}}@keyframes wave2{from{transform:translateX(-60px)}to{transform:translateX(0)}}@keyframes bub{0%{transform:translateY(0);opacity:0}15%{opacity:1}80%{opacity:.9}100%{transform:translateY(-24px);opacity:0}}
@keyframes slosh{25%{transform:translateX(-3px) rotate(-2deg)}75%{transform:translateX(3px) rotate(2deg)}}
@media(max-width:640px){.hero{grid-template-columns:minmax(0,1fr)}.pic{max-width:220px;width:100%;margin:0 auto}.facts{grid-template-columns:minmax(0,1fr)}}"""


def _blocks(css, start):
    """Extrait les blocs CSS qui commencent par start (accolades équilibrées)."""
    out, i = [], css.find(start)
    while i >= 0:
        depth, j = 0, css.index("{", i)
        while j < len(css):
            depth += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
            if depth == 0:
                break
        out.append(css[i:j])
        i = css.find(start, j)
    return out


WATER = {}


def water_from_index(docs):
    """L'effet d'eau des icônes (symboles SVG et animations) est repris tel quel de index.html :
    les pages générées suivent automatiquement toute retouche du site."""
    try:
        with open(os.path.join(docs, "index.html"), encoding="utf-8") as f:
            page = f.read()
        defs = re.search(r"<defs>(.*?)</defs>", page, re.S).group(1)
        css = re.search(r"<style>(.*?)</style>", page, re.S).group(1)
        motion = [b for b in _blocks(css, "@media(prefers-reduced-motion:no-preference)") if "slosh" in b or "wv" in b]
        frames = _blocks(css, "@keyframes")
        frames += re.findall(r"(?:^|[}\n])\s*(\.tilt[^{}@]*\{[^{}]*\})", css)  # inclinaison de l'eau (variables --tilt/--lift)
        if 'id="gem"' in defs and motion:
            # Pages sans script : l'eau tourne en continu (classe lw sur <html>, --ps à running).
            WATER.update(defs=defs, css="\n".join(motion + frames) + "\n:root{--ps:running}")
            return True
    except (OSError, AttributeError, ValueError):
        pass
    return False


def _page_css_water(root):
    css = PAGE_CSS.replace("__R__", root)
    css = css[:css.index("@media(prefers-reduced-motion")] + css[css.index("@media(max-width:640px)"):]
    return css + "\n" + WATER["css"]


def page_shell(base, path, title, desc, body, root="", ld=None, og_type="website"):
    """Gabarit commun des pages statiques générées (pages d'erreur, palmarès)."""
    url = f"{base}/{path}"
    ld_json = json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c") if ld else ""  # pas de </script> possible
    ld_html = f'<script type="application/ld+json">{ld_json}</script>\n' if ld else ""
    return f"""<!DOCTYPE html>
<html lang="fr" class="lw">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(title)}</title>
<meta name="description" content="{_e(desc)}">
<link rel="canonical" href="{_e(url)}">
<meta name="robots" content="index, follow, max-image-preview:large">
<meta name="theme-color" content="#07060d">
<meta property="og:type" content="{og_type}"><meta property="og:locale" content="fr_FR"><meta property="og:site_name" content="PrixBug">
<meta property="og:title" content="{_e(title)}"><meta property="og:description" content="{_e(desc)}"><meta property="og:url" content="{_e(url)}">
<meta property="og:image" content="{base}/og-image.jpg"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{root}favicon.ico" sizes="48x48"><link rel="icon" href="{root}favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{root}apple-touch-icon.png"><link rel="manifest" href="{root}manifest.webmanifest">
{ld_html}<style>{PAGE_CSS.replace("__R__", root) if not WATER else _page_css_water(root)}</style>
{GOATCOUNTER_TAG}</head>
<body>
{GEM_DEFS if not WATER else '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>' + WATER["defs"] + '</defs></svg>'}
<main>
<a class="home" href="{root}./"><img src="{root}favicon.svg" alt="" width="36" height="36"><span>Prix<span class="l">Bug</span></span></a>
{body}
<footer>© PrixBug, tous droits réservés. PrixBug ne vend rien et ne garantit ni le prix ni la livraison. Certains liens sont affiliés. · <a href="{root}mentions-legales.html">Mentions légales</a> · <a href="{root}confidentialite.html">Confidentialité</a></footer>
</main>
</body>
</html>
"""


def _row(d, root, extra=""):
    dr = drop_of(d)
    return (f'<li><a class="glass" href="{root}{page_path(d)}">{gem_svg(d.get("c"))}<span><b>{_e(d["t"])}</b>'
            f'<small>{_e(d.get("m") or "")}{" · " if d.get("m") else ""}{eur(d["p1"])} au lieu de {eur(d.get("p0"))} · {fr_date(d["at"])}{extra}</small></span>'
            f'{f"<span class=shard>−{dr} %</span>" if dr is not None else ""}</a></li>')


JOIN = """<div class="glass join">{gem}<div><b>Ne ratez pas la prochaine.</b><p>Une erreur de prix dure souvent moins d'une heure. Les alertes Telegram gratuites arrivent avec la photo et le lien direct.</p></div><a class="cta" href="{root}./#alertes">Recevoir les alertes</a></div>"""


def deal_page(d, base, related):
    dr, root = drop_of(d), "../"
    life = round((d["exp_at"] - d["at"]) / 60000) if d.get("exp") and d.get("exp_at") else None
    title = f"Erreur de prix : {d['t']} à {eur(d['p1'])}" + (f" (−{dr} %)" if dr is not None else "")
    desc = (f"Le {fr_date(d['at'])}, {d.get('m') or 'un marchand'} a affiché {d['t']} à {eur(d['p1'])} au lieu de "
            f"{eur(d.get('p0'))} habituellement" + (f", soit −{dr} %" if dr is not None else "") + ". Erreur repérée et vérifiée par PrixBug.")
    img = d.get("img") if str(d.get("img") or "").startswith("https://") else None
    pic = (f'<img src="{_e(img)}" alt="{_e(d["t"])}" width="400" height="400" referrerpolicy="no-referrer">' if img else gem_svg(d.get("c")))
    status = ('<span class="pill off">Expirée</span>' if d.get("exp")
              else f'<span class="pill ok">Vérifiée le {fr_date(d["at"], True)}</span>')
    cta = ""
    if not d.get("exp") and str(d.get("u") or "").startswith("https://"):
        cta = f'<a class="cta" href="{_e(d["u"])}" rel="noopener nofollow sponsored" target="_blank">Voir l\'offre{" chez " + _e(d["m"]) if d.get("m") else ""}</a>'
    facts = [f"<li class=glass><b>{'−' + str(dr) + ' %' if dr is not None else '—'}</b><span>sous le prix habituel</span></li>",
             f"<li class=glass><b>{eur(max(0, (d.get('p0') or 0) - d['p1'])) if d.get('p0') else '—'}</b><span>d'écart avec le prix habituel</span></li>"]
    if life:
        facts.append(f"<li class=glass><b>{life} min</b><span>restée en ligne avant correction</span></li>")
    elif d.get("rel") is not None and not d.get("exp"):
        facts.append(f"<li class=glass><b>{_e(d['rel'])} %</b><span>fiabilité estimée</span></li>")
    else:
        facts.append(f"<li class=glass><b>{_e(d.get('c') or 'Autre')}</b><span>catégorie</span></li>")
    proof = ""
    if d.get("ok") or d.get("ko"):
        proof = (f"<p>D'après les membres PrixBug : <b>{d.get('ok', 0)} commande{'s' if d.get('ok', 0) > 1 else ''} expédiée{'s' if d.get('ok', 0) > 1 else ''}</b>"
                 f" et {d.get('ko', 0)} annulée{'s' if d.get('ko', 0) > 1 else ''}.</p>")
    story = (f"<p>Le {fr_date(d['at'], True)}, {_e(d.get('m') or 'un marchand')} affichait <b>{_e(d['t'])}</b> à <b>{eur(d['p1'])}</b>, "
             f"alors que la veille PrixBug relevait habituellement {eur(d.get('p0'))}. ")
    story += ("Juste avant l'alerte, le prix a été contrôlé sur la page du produit, en stock." if d.get("u") else "")
    story += (f" Le prix a disparu environ {life} minutes plus tard." if life else
              " L'offre a depuis été corrigée." if d.get("exp") else " Elle peut avoir été corrigée depuis.") + "</p>"
    rel_html = ""
    if related:
        rel_html = f"<h2>Autres erreurs <span class=l>{_e(d.get('c') or '')}</span></h2><ul class=list>" + "".join(_row(r, root) for r in related) + "</ul>"
    body = f"""<p class="crumb"><a href="{root}./">Accueil</a> › <a href="{root}palmares.html">Palmarès</a></p>
<h1>Erreur de prix : <span class="l">{_e(d['t'])}</span></h1>
<div class="glass hero"><div class="pic">{pic}</div><div>
<div class="price"><span class="now">{eur(d['p1'])}</span>{f'<span class="was">{eur(d["p0"])}</span>' if d.get('p0') else ''}{f' <span class="shard">−{dr} %</span>' if dr is not None else ''}</div>
{status}<p class="mut" style="margin:0">{_e(d.get('m') or '')}{' · ' if d.get('m') else ''}{_e(d.get('c') or '')}</p>
<div class="acts">{cta}<a class="ghost" href="{root}./#alertes">Être prévenu de la prochaine</a></div></div></div>
<ul class="facts">{''.join(facts)}</ul>
<h2>Ce qui s'est passé</h2>
{story}{proof}
<p class="note">Une erreur de prix n'est jamais garantie : le marchand peut annuler une vente à prix dérisoire (article 1169 du Code civil) et rembourser.</p>
{JOIN.format(gem=gem_svg('Autre'), root=root)}
{rel_html}"""
    path = page_path(d)
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Accueil", "item": base + "/"},
            {"@type": "ListItem", "position": 2, "name": "Palmarès", "item": base + "/palmares.html"},
            {"@type": "ListItem", "position": 3, "name": d["t"], "item": f"{base}/{path}"}]},
        {"@type": "Article", "headline": title[:110], "datePublished": iso_date(d["at"]),
         "dateModified": iso_date(d.get("exp_at") or d["at"]), "author": {"@type": "Organization", "name": "PrixBug", "url": base + "/"},
         "image": img or base + "/og-image.jpg", "description": desc}]}
    return page_shell(base, path, title, desc, body, root, ld, "article")


def palmares_page(arch, base, now, life=None):
    items = [d for d in arch.values() if drop_of(d) is not None]
    top = sorted(items, key=lambda d: (-drop_of(d), -d["at"]))[:30]
    latest = sorted(arch.values(), key=lambda d: -d["at"])[:200]
    best = top[0] if top else None
    month = [d for d in items if now - d["at"] < 30 * DAY]
    facts = [f"<li class=glass><b>{len(arch)}</b><span>erreurs de prix repérées et vérifiées</span></li>",
             f"<li class=glass><b>{'−' + str(drop_of(best)) + ' %' if best else '—'}</b><span>record de baisse</span></li>",
             (f"<li class=glass><b>{life['med_min']} min</b><span>durée de vie médiane d'une erreur</span></li>" if life else
              f"<li class=glass><b>{len(month)}</b><span>erreurs ces 30 derniers jours</span></li>")]
    if top:
        lst = "<ol class='list rank'>" + "".join(_row(d, "") for d in top) + "</ol>"
        lst2 = "<ul class=list>" + "".join(_row(d, "") for d in latest) + "</ul>"
    else:
        lst = "<p class='mut'>Le palmarès se remplit avec les premières erreurs rendues publiques. Les erreurs Premium y entrent 24 h après leur envoi aux abonnés.</p>"
        lst2 = ""
    body = f"""<p class="crumb"><a href="./">Accueil</a> › Palmarès</p>
<h1>Le palmarès <span class="l">des erreurs de prix</span></h1>
<p class="mut">Les plus grosses erreurs de prix repérées par PrixBug, toutes vérifiées sur la page du marchand au moment de l'alerte. Chacune a sa page, à partager.</p>
<ul class="facts">{''.join(facts)}</ul>
<h2>Les 30 plus <span class="l">grosses baisses</span></h2>
{lst}
{JOIN.format(gem=gem_svg('Autre'), root='')}
{f'<h2>Toutes les erreurs <span class="l">récentes</span></h2>{lst2}' if lst2 else ''}"""
    ld = {"@context": "https://schema.org", "@type": "ItemList", "name": "Palmarès des erreurs de prix",
          "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{base}/{page_path(d)}"} for i, d in enumerate(top)]}
    return page_shell(base, "palmares.html", "Palmarès des erreurs de prix : les plus grosses baisses · PrixBug",
                      "Hall of fame des erreurs de prix : les plus grosses baisses repérées et vérifiées par PrixBug, jusqu'à −99 %.", body, "", ld)


def sitemap(base, arch, now):
    urls = [(base + "/", iso_date(now), "hourly", "1.0"), (base + "/palmares.html", iso_date(now), "daily", "0.8")]
    for d in sorted(arch.values(), key=lambda d: -d["at"]):
        urls.append((f"{base}/{page_path(d)}", iso_date(d.get("exp_at") or d["at"]), "monthly", "0.6"))
    urls += [(base + "/mentions-legales.html", None, "yearly", "0.2"), (base + "/confidentialite.html", None, "yearly", "0.2")]
    rows = "".join(f" <url><loc>{_e(u)}</loc>{f'<lastmod>{m}</lastmod>' if m else ''}<changefreq>{c}</changefreq><priority>{p}</priority></url>\n"
                   for u, m, c, p in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{rows}</urlset>\n'


def write_if_changed(path, text):
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return True


def build_site(cfg, state, public, now, docs=None):
    """Pages statiques : une page par erreur rendue publique, le palmarès et le sitemap.
    Seuls les fichiers modifiés sont réécrits (pas de commit inutile)."""
    docs = docs or os.path.join(ROOT, "docs")
    water_from_index(docs)
    base = site_base(cfg)
    arch = update_archive(state, public, now)
    by_cat = {}
    for d in sorted(arch.values(), key=lambda d: -d["at"]):
        by_cat.setdefault(d.get("c"), []).append(d)
    wanted = set()
    for d in arch.values():
        rel = [r for r in by_cat.get(d.get("c"), []) if r["id"] != d["id"]][:4]
        p = page_path(d)
        wanted.add(os.path.basename(p))
        write_if_changed(os.path.join(docs, p), deal_page(d, base, rel))
    folder = os.path.join(docs, "erreur")
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            if name.endswith(".html") and name not in wanted:
                os.remove(os.path.join(folder, name))
    write_if_changed(os.path.join(docs, "palmares.html"), palmares_page(arch, base, now, lifetime(state)))
    write_if_changed(os.path.join(docs, "sitemap.xml"), sitemap(base, arch, now))
    return len(wanted)


def member_count(chats):
    """Nombre total de membres des chaînes (preuve sociale affichée sur le site)."""
    if not os.environ.get("TELEGRAM_TOKEN"):
        return None
    total = 0
    for chat in chats:
        if chat:
            n = tg("getChatMemberCount", {"chat_id": chat}, tries=1)
            total += n if isinstance(n, int) else 0
    return total or None


# ---------- Réseaux sociaux : X et Bluesky (prêts à brancher, secrets à fournir) ----------
# Bluesky : BSKY_HANDLE (ex. prixbug.bsky.social) et BSKY_APP_PASSWORD (Réglages > Mots de passe d'application).
# X : X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_SECRET (portail développeur X, droits « Read and write »).
# Sans ces secrets, rien n'est envoyé : les textes sont seulement affichés dans le journal de la veille.

def social_text(d, url, limit=280, url_len=None):
    dr = drop_of(d)
    head = f"🚨 Erreur de prix{f' −{dr} %' if dr is not None else ''}"
    tail = f"{eur(d['p1'])}" + (f" au lieu de {eur(d['p0'])}" if d.get("p0") else "") + (f" chez {d['m']}" if d.get("m") else "")
    end = "\nVérifiée chez le marchand, peut disparaître vite."
    title = d["t"]
    room = limit - len(head) - len(tail) - len(end) - 7 - (url_len or len(url))
    if len(title) > room:
        title = title[:max(10, room - 1)].rstrip() + "…"
    return f"{head}\n{title} : {tail}{end}\n👉 {url}"


def http_json(url, payload=None, headers=None, method=None, data=None, timeout=20):
    body = data if data is not None else (json.dumps(payload).encode() if payload is not None else None)
    h = {"User-Agent": UA, **({"Content-Type": "application/json"} if payload is not None else {}), **(headers or {})}
    req = urllib.request.Request(url, data=body, headers=h, method=method or ("POST" if body is not None else "GET"))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw) if raw else {}


def post_bluesky(text, link, title, desc, img=None):
    handle, pwd = os.environ.get("BSKY_HANDLE"), os.environ.get("BSKY_APP_PASSWORD")
    if not handle or not pwd:
        print(f"[à blanc] Bluesky :\n{text}\n")
        return None
    host = "https://bsky.social/xrpc/"
    s = http_json(host + "com.atproto.server.createSession", {"identifier": handle, "password": pwd})
    auth = {"Authorization": "Bearer " + s["accessJwt"]}
    raw = text.encode("utf-8")
    start = raw.rfind(link.encode("utf-8"))
    record = {"$type": "app.bsky.feed.post", "text": text, "langs": ["fr"],
              "createdAt": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())}
    if start >= 0:
        record["facets"] = [{"index": {"byteStart": start, "byteEnd": start + len(link.encode("utf-8"))},
                             "features": [{"$type": "app.bsky.richtext.facet#link", "uri": link}]}]
    ext = {"uri": link, "title": title[:300], "description": desc[:300]}
    if img:
        try:
            blob = fetch(img, timeout=15, tries=1)
            if blob and len(blob) < 950_000:
                ctype = "image/png" if blob[:4] == b"\x89PNG" else "image/webp" if blob[8:12] == b"WEBP" else "image/jpeg"
                ext["thumb"] = http_json(host + "com.atproto.repo.uploadBlob", data=blob,
                                         headers={**auth, "Content-Type": ctype})["blob"]
        except Exception as e:
            print("Bluesky : vignette ignorée :", e, file=sys.stderr)
    record["embed"] = {"$type": "app.bsky.embed.external", "external": ext}
    r = http_json(host + "com.atproto.repo.createRecord", {"repo": s["did"], "collection": "app.bsky.feed.post", "record": record},
                  headers=auth)
    return r.get("uri")


def oauth1_header(method, url, keys, nonce=None, ts=None, params=None):
    """Signature OAuth 1.0a (HMAC-SHA1) exigée par l'API X pour publier au nom du compte."""
    import base64
    import hmac
    q = lambda s: urllib.parse.quote(str(s), safe="~")
    p = {"oauth_consumer_key": keys["key"], "oauth_nonce": nonce or hashlib.sha1(os.urandom(16)).hexdigest(),
         "oauth_signature_method": "HMAC-SHA1", "oauth_timestamp": str(ts or int(time.time())),
         "oauth_token": keys["token"], "oauth_version": "1.0"}
    allp = sorted((q(k), q(v)) for k, v in {**p, **(params or {})}.items())  # un corps JSON n'est pas signé
    base = "&".join([method.upper(), q(url), q("&".join(f"{k}={v}" for k, v in allp))])
    sig = hmac.new(f"{q(keys['secret'])}&{q(keys['token_secret'])}".encode(), base.encode(), hashlib.sha1).digest()
    p["oauth_signature"] = base64.b64encode(sig).decode()
    return "OAuth " + ", ".join(f'{q(k)}="{q(v)}"' for k, v in sorted(p.items()))


def post_x(text):
    keys = {"key": os.environ.get("X_API_KEY"), "secret": os.environ.get("X_API_SECRET"),
            "token": os.environ.get("X_ACCESS_TOKEN"), "token_secret": os.environ.get("X_ACCESS_SECRET")}
    if not all(keys.values()):
        print(f"[à blanc] X :\n{text}\n")
        return None
    url = "https://api.x.com/2/tweets"
    r = http_json(url, {"text": text}, headers={"Authorization": oauth1_header("POST", url, keys)})
    return (r.get("data") or {}).get("id")


def social_post(cfg, state, deals, now):
    """Publie sur X et Bluesky les erreurs gratuites du passage (les Premium restent réservées
    aux abonnés). Lien vers la page de l'erreur sur le site : trafic et référencement."""
    sc = cfg.get("social", {})
    if sc.get("enabled") is False:
        return 0
    base, n = site_base(cfg), 0
    for d in deals:
        if n >= sc.get("max_per_run", 3) or d.get("social") or (sc.get("only_free", True) and not d.get("free", True)):
            continue
        d["social"] = now
        n += 1
        url = f"{base}/{page_path(d)}"
        desc = f"{eur(d['p1'])} au lieu de {eur(d.get('p0'))}, vérifiée chez le marchand. Alertes gratuites sur PrixBug."
        if sc.get("bluesky", True):
            try:
                post_bluesky(social_text(d, url, 300), url, f"Erreur de prix : {d['t']}", desc, d.get("img"))
            except Exception as e:
                print("Bluesky :", e, file=sys.stderr)
        if sc.get("x", True):
            try:
                post_x(social_text(d, url, 280, url_len=23))  # X compte chaque lien pour 23 caractères
            except Exception as e:
                print("X :", e, file=sys.stderr)
    return n


def kit(d, base):
    """Textes prêts à copier pour une erreur : légende TikTok/Reels, post Reddit, post Dealabs."""
    dr, url = drop_of(d), f"{base}/{page_path(d)}"
    drs = f"−{dr} %" if dr is not None else ""
    return {
        "tiktok": (f"{d['t']} à {eur(d['p1'])} au lieu de {eur(d.get('p0'))} 😱 {drs}\n"
                   f"Erreur de prix repérée chez {d.get('m') or 'un marchand'}. Elle peut disparaître à tout moment.\n"
                   "Alertes gratuites : lien en bio.\n#erreurdeprix #bonplan #bonsplans #promo #astuce"),
        "accroche_video": f"Ce {d['t'][:40]} est à {eur(d['p1'])}. Oui, {eur(d['p1'])}.",
        "reddit_titre": f"[Erreur de prix] {d['t']} à {eur(d['p1'])} au lieu de {eur(d.get('p0'))} ({drs}) chez {d.get('m') or '?'}",
        "reddit_texte": (f"Repérée le {fr_date(d['at'], True)}, prix vérifié sur la page du marchand au moment de l'alerte. "
                         "Comme toute erreur de prix, le marchand peut annuler (art. 1169 du Code civil) : payez par carte, gardez une capture.\n\n"
                         f"Détails et historique : {url}"),
        "dealabs_titre": f"{d['t']} à {eur(d['p1'])}",
        "dealabs_texte": (f"Erreur de prix probable chez {d.get('m') or '?'} : {eur(d['p1'])} au lieu d'environ {eur(d.get('p0'))} habituellement ({drs}).\n"
                          "Prix vérifié sur la page produit au moment du post. Attention : le marchand peut annuler la commande."),
        "dealabs_lien": d.get("mu") or d.get("u") or "",
        "page": url,
    }



def set_domain(site_url):
    """Remplace l'adresse provisoire https://prixbug.fr par la vraie adresse du site dans docs/."""
    site_url = (site_url or "").rstrip("/")
    if not site_url.startswith("https://") or site_url == "https://prixbug.fr":
        return
    docs = os.path.join(ROOT, "docs")
    for name in os.listdir(docs):
        if name.endswith((".html", ".xml", ".txt", ".webmanifest")):
            path = os.path.join(docs, name)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            if "https://prixbug.fr" in text:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text.replace("https://prixbug.fr", site_url))


def main():
    cfg = load(os.path.join(ROOT, "config.json"), None)
    if not cfg:
        sys.exit("config.json manquant ou illisible.")
    if "--kit" in sys.argv:  # python veille.py --kit <id> : textes prêts pour TikTok, Reddit, Dealabs
        st = load(os.path.join(ROOT, "state.json"), {})
        pool = {**st.get("archive", {}), **{d["id"]: d for d in st.get("deals", [])}}
        ids = sys.argv[sys.argv.index("--kit") + 1:] or sorted(pool, key=lambda k: -pool[k].get("at", 0))[:1]
        for i in ids:
            if i in pool and pool[i].get("t"):
                print(f"===== {pool[i]['t']} =====")
                for k, v in kit(pool[i], site_base(cfg)).items():
                    print(f"--- {k} ---\n{v}\n")
        sys.exit(0)
    if "--test-telegram" in sys.argv:
        ok, lines = diagnostic_telegram(cfg)
        print("\n".join(lines))
        sys.exit(0 if ok else 1)
    state_path = os.path.join(ROOT, "state.json")
    state = load(state_path, {})
    now = int(time.time() * 1000)
    history = SqliteHistory(os.path.join(ROOT, "history.db"))
    for name, items in state.pop("history", {}).items():  # migration depuis state.json
        for pid, prices in items.items():
            history.put(name, pid, prices)
    try:
        new = run(cfg, state, now=now, history=history)
    finally:
        history.close()
    public = public_deals(cfg, state, now)
    try:
        build_site(cfg, state, public, now)
    except Exception as e:
        print("Pages du site non générées :", e, file=sys.stderr)
    try:
        social_post(cfg, state, new, now)
    except Exception as e:
        print("Réseaux sociaux :", e, file=sys.stderr)
    members = member_count([os.environ.get("FREE_CHAT_ID"), os.environ.get("PREMIUM_CHAT_ID")])
    if members:
        state["members"] = members
    save(state_path, state)
    save(os.path.join(ROOT, "docs", "deals.json"),
         {"updated": now, "free_url": cfg.get("free_url", ""), "subscribe_url": subscribe_url(cfg),
          "bot_username": cfg.get("bot_username", ""),
          "products": sum(state.get("products", {}).values()),
          "members": state.get("members", 0) if state.get("members", 0) >= cfg.get("show_members_from", 50) else 0,
          "savings": state.get("savings", {"eur": 0, "orders": 0}), "life": lifetime(state), "deals": public})
    set_domain(cfg.get("site_url"))
    print(f"{len(new)} nouvelle(s) annonce(s) ; quota gratuit du jour : {state['quota']['used']}/{cfg.get('free_per_day', 3)}.")


if __name__ == "__main__":
    main()

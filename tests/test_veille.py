import os, sys, time, unittest
from email.utils import format_datetime
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import veille
REAL_TG = veille.tg  # certains tests remplacent veille.tg

NOW = int(time.time() * 1000)
def rfc(h):
    return format_datetime(datetime.now(timezone.utc) - timedelta(hours=h))

RSS = f"""<?xml version="1.0"?><rss xmlns:pepper="https://www.pepper.com/rss"><channel>
<item><title>Flight case Gator G-Tour</title><link>https://www.dealabs.com/bons-plans/a-1</link>
<pubDate>{rfc(1)}</pubDate><pepper:merchant name="Woodbrass" price="23,80€"/>
<description><![CDATA[<p>Woodbrass affiche le flight case à 23,80 € au lieu d'environ 455 €.</p>]]></description></item>
<item><title>Billet PortAventura</title><link>https://www.dealabs.com/bons-plans/b-2</link>
<pubDate>{rfc(2)}</pubDate><pepper:merchant name="PortAventura" price="9,50€"/>
<description>Le billet passe de 69 € à seulement 9,50 €.</description></item>
<item><title>PC Alienware 1 704,30€</title><link>https://www.dealabs.com/bons-plans/c-3</link>
<pubDate>{rfc(3)}</pubDate><description>Très certainement erreur de prix</description></item>
<item><title>Vieille annonce</title><link>https://www.dealabs.com/bons-plans/e-5</link>
<pubDate>{rfc(48)}</pubDate><pepper:merchant name="Fnac" price="1€"/><description>au lieu de 500 €</description></item>
</channel></rss>""".encode()

HEAD = b"aw_product_id,product_name,search_price,rrp_price,aw_deep_link,merchant_deep_link,merchant_image_url,merchant_name\n"
def csv(tv, casque, robot):
    return HEAD + (f"1,TV OLED,{tv},1299,https://www.awin1.com/x1,https://shop.fr/tv,https://shop.fr/tv.jpg,Shop\n"
                   f"2,Casque,{casque},0,https://www.awin1.com/x2,https://shop.fr/casque,,Shop\n"
                   f"3,Robot,{robot},0,https://www.awin1.com/x3,https://shop.fr/robot,,Shop\n").encode()

COLS = {"id": "aw_product_id", "title": "product_name", "price": "search_price", "old_price": "rrp_price",
        "link": "aw_deep_link", "merchant_link": "merchant_deep_link", "image": "merchant_image_url", "merchant": "merchant_name"}
CFG = {"free_per_day": 1, "subscribe_url": "https://t.me/+abo", "affiliation": {"amazon_tag": "prixbug-21"},
       "sources": [{"type": "feed", "name": "Awin", "url": "x", "min_drop": 0.7, "min_history": 3, "columns": COLS}]}

# Prix affichés « en ce moment » sur les pages des marchands (simulées)
PAGES = {}
veille.page_offer = lambda url: PAGES.get(url)

class T(unittest.TestCase):
    def setUp(self):
        self.sent, self.expired = [], []
        veille.send = lambda chat, text, img=None, buttons=None: self.sent.append((chat, text, img)) or len(self.sent)
        veille.mark_expired = lambda chat, mid, text, photo, buttons=None: self.expired.append((chat, mid))
        os.environ["PREMIUM_CHAT_ID"], os.environ["FREE_CHAT_ID"] = "P", "F"
        PAGES.clear()

    def test_prix(self):
        self.assertEqual(veille.price("1 704,30€"), 1704.30)
        self.assertEqual(veille.ref_price("à 23,80 € au lieu d'environ 455 €."), 455)
        self.assertEqual(veille.ref_price("passe de 69 € à seulement 9,50 €"), 69)
        self.assertIsNone(veille.ref_price("Très certainement erreur de prix"))

    def test_criteres_rss(self):
        got = veille.read_rss({"name": "Dealabs", "url": "x", "max_age_h": 6, "min_drop": 0.7}, RSS)
        self.assertEqual(sorted(d["t"] for d in got), ["Billet PortAventura", "Flight case Gator G-Tour"])
        self.assertTrue(all(d["mu"] is None for d in got))  # pas de lien marchand : non vérifiable

    def test_rss_non_publie_sans_lien_marchand(self):
        cfg = dict(CFG, sources=[{"type": "rss", "name": "Dealabs", "url": "x", "max_age_h": 6}])
        self.assertEqual(veille.run(cfg, {}, raws={"Dealabs": RSS}, now=NOW), [])
        self.assertEqual(self.sent, [])

    def test_verification_lien_image_quota_expiration(self):
        state = {}
        for i in range(3):  # trois relevés normaux pour établir le prix habituel
            self.assertEqual(veille.run(CFG, state, raws={"Awin": csv(999, 79, 400)}, now=NOW + i), [])
        # Chute de prix sur les trois produits. Sur le site du marchand :
        PAGES["https://shop.fr/tv"] = {"price": 99.9, "available": True, "image": None}       # confirmée
        PAGES["https://shop.fr/casque"] = {"price": 79, "available": True, "image": None}    # déjà corrigée
        PAGES["https://shop.fr/robot"] = {"price": 39, "available": True, "image": "/r.jpg"}  # confirmée, image trouvée
        pub = veille.run(CFG, state, raws={"Awin": csv(99.9, 19, 39)}, now=NOW + 10)
        self.assertEqual([d["t"] for d in pub], ["TV OLED", "Robot"])  # le casque est écarté
        tv, robot = pub
        self.assertEqual(tv["u"], "https://www.awin1.com/x1")            # lien direct (affilié) vers la page produit
        self.assertEqual(tv["img"], "https://shop.fr/tv.jpg")           # image du flux
        self.assertEqual(robot["img"], "https://shop.fr/r.jpg")         # image lue sur la page
        prem = [x for x in self.sent if x[0] == "P"]
        free = [x for x in self.sent if x[0] == "F"]
        self.assertEqual(len(prem), 2)
        self.assertEqual([("🔒" in t) for _, t, _ in free], [False, True])  # 1 gratuite, puis teaser
        self.assertIn("Voir l'offre chez le marchand", prem[0][1])
        self.assertNotIn("dealabs", " ".join(t for _, t, _ in self.sent))
        # Site : la gratuite en clair, la premium masquée, sans lien marchand brut ni ids Telegram
        site = veille.public_deals(CFG, state, NOW + 20)
        self.assertEqual([bool(d.get("locked")) for d in site], [True, False])
        self.assertTrue(all("msgs" not in d and "mu" not in d for d in site))
        # Le marchand corrige la TV : au passage suivant elle est marquée expirée partout
        PAGES["https://shop.fr/tv"] = {"price": 999, "available": True, "image": None}
        veille.run(CFG, state, raws={"Awin": csv(99.9, 19, 39)}, now=NOW + 30)
        self.assertTrue(tv.get("exp"))
        self.assertFalse(robot.get("exp"))
        self.assertEqual(sorted(c for c, _ in self.expired), ["F", "P"])

    def test_rupture_de_stock(self):
        d = {"mu": "https://shop.fr/x", "p1": 10.0}
        PAGES["https://shop.fr/x"] = {"price": 10.0, "available": False, "image": None}
        self.assertEqual(veille.verify(d), "gone")
        PAGES["https://shop.fr/x"] = None
        self.assertEqual(veille.verify(d), "unknown")

    def test_nouveau_jour(self):
        state = {"quota": {"day": "2000-01-01", "used": 3}}
        veille.run(CFG, state, raws={"Awin": csv(999, 79, 400)}, now=NOW)
        self.assertEqual(state["quota"], {"day": veille.paris_day(NOW), "used": 0})

    def test_affiliation(self):
        u = veille.affiliate("https://www.amazon.fr/dp/B0X?th=1", CFG["affiliation"])
        self.assertIn("tag=prixbug-21", u)
        aff = {"awin": {"publisher_id": "123", "merchants": {"boulanger.com": "456"}}}
        self.assertTrue(veille.affiliate("https://www.boulanger.com/ref/1", aff).startswith("https://www.awin1.com/cread.php?awinmid=456&awinaffid=123"))
        self.assertEqual(veille.affiliate("https://autre.fr/x", aff), "https://autre.fr/x")


class Robustesse(unittest.TestCase):
    def test_formats_de_prix(self):
        cas = {"23,80€": 23.8, "1 704,30 €": 1704.3, "1.299,00 €": 1299.0, "1,299.00 EUR": 1299.0,
               "€ 9.50": 9.5, "1299.00": 1299.0, "1299": 1299.0, "0,01 €": 0.01, "1.299 €": 1299.0,
               "Prix : 6,49 euros": 6.49, 99.9: 99.9, "gratuit": None, "": None, None: None}
        for raw, want in cas.items():
            self.assertEqual(veille.price(raw), want, raw)

    def test_etat_corrompu(self):
        import tempfile
        d = tempfile.mkdtemp(); p = os.path.join(d, "state.json")
        with open(p, "w") as f:
            f.write("{abîmé")
        self.assertEqual(veille.load(p, {}), {})
        self.assertTrue(os.path.exists(p + ".corrompu"))

    def test_site_public_sans_lien_douteux(self):
        state = {"deals": [{"id": "x", "t": "T", "p1": 1, "at": NOW, "free": True, "u": "javascript:alert(1)",
                            "img": "http://insecure/x.jpg", "su": "https://ok.fr", "mu": "https://shop", "msgs": [["P", 1]]}]}
        d = veille.public_deals({}, state, NOW)[0]
        self.assertIsNone(d["u"]); self.assertIsNone(d["img"]); self.assertEqual(d["su"], "https://ok.fr")
        self.assertNotIn("msgs", d); self.assertNotIn("mu", d)

    def test_domaine(self):
        import tempfile, shutil
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, "docs"))
        with open(os.path.join(d, "docs", "index.html"), "w") as f:
            f.write('<link href="https://prixbug.fr/">')
        old = veille.ROOT; veille.ROOT = d
        try:
            veille.set_domain("https://www.monsite.fr/")
        finally:
            veille.ROOT = old
        with open(os.path.join(d, "docs", "index.html")) as f:
            self.assertIn("https://www.monsite.fr/", f.read())

    def test_page_sans_prix_ou_lien_invalide(self):
        self.assertEqual(veille.verify({"mu": "ftp://x", "p1": 1}), "unknown")
        self.assertEqual(veille.verify({"mu": None, "p1": 1}), "unknown")

    def test_message_echappe(self):
        m = veille.message({"t": "<b>TV</b> & co", "p1": 9.9, "p0": 99, "m": "A&B", "u": "https://x.fr/?a=1&b=2"}, "")
        self.assertIn("&lt;b&gt;TV&lt;/b&gt; &amp; co", m)
        self.assertIn('href="https://x.fr/?a=1&amp;b=2"', m)
        self.assertIn("−90 %", m)


class Abonnes(unittest.TestCase):
    """Fiabilité, alertes sur mesure, parrainage."""
    def setUp(self):
        self.sent, self.calls, self.members = [], [], set()
        veille.send = lambda chat, text, img=None, buttons=None: self.sent.append((str(chat), text, buttons)) or len(self.sent)
        veille.mark_expired = lambda *a, **k: None
        def fake_tg(method, params, tries=3):
            self.calls.append((method, params))
            if method == "getChatMember":
                return {"status": "member" if str(params["user_id"]) in self.members else "left"}
            return {}
        veille.tg = fake_tg
        os.environ["TELEGRAM_TOKEN"] = "x"
        os.environ["PREMIUM_CHAT_ID"], os.environ["FREE_CHAT_ID"] = "P", "F"
        PAGES.clear()

    def tearDown(self):
        os.environ.pop("TELEGRAM_TOKEN", None)

    def msg(self, uid, text, n):
        return {"update_id": n, "message": {"chat": {"type": "private", "id": uid}, "from": {"id": uid}, "text": text}}

    def test_fiabilite(self):
        d = {"m": "Shop", "p0": 100, "p1": 5}  # −95 % : point de départ 30 %
        self.assertEqual(veille.reliability({}, d), (30, 0))
        st = {"outcomes": {str(i): {"m": "shop", "v": {"a": 1}} for i in range(8)}}
        st["outcomes"]["x"] = {"m": "shop", "v": {"a": -1, "b": -1}}
        st["outcomes"]["y"] = {"m": "autre", "v": {"a": -1}}
        st["outcomes"]["z"] = {"m": "shop", "v": {}}  # sans vote : ignorée
        # 8 honorées sur 9 chez Shop : (8 + 4 × 0,30) / (9 + 4) = 71 %
        self.assertEqual(veille.reliability(st, d), (71, 9))
        self.assertEqual(veille.prior(0.72), 0.60)
        self.assertEqual(veille.reliability({}, {"m": "S", "p0": None, "p1": 3}), (None, 0))

    def test_preferences(self):
        self.assertEqual(veille.parse_prefs("p0380apple_sony"), {"cats": ["High-tech", "Maison"], "min": 80, "brands": ["apple", "sony"]})
        self.assertEqual(veille.parse_prefs("p0050")["min"], 70)  # jamais sous 70 %
        self.assertIsNone(veille.parse_prefs("p<script>"))
        u = {"cats": ["High-tech"], "min": 80, "brands": ["sony", "le creuset"]}
        tv = {"c": "High-tech", "p0": 1000, "p1": 100, "t": "TV Sony Bravia 55"}
        self.assertTrue(veille.matches(u, tv))
        self.assertFalse(veille.matches(u, dict(tv, t="TV Samsung")))
        self.assertFalse(veille.matches(u, dict(tv, p1=300)))           # −70 % < −80 %
        self.assertFalse(veille.matches(u, dict(tv, c="Maison")))
        self.assertTrue(veille.matches(dict(u, cats=[]), dict(tv, c="Maison", t="Cocotte Le Creuset")))
        self.assertFalse(veille.matches({"brands": ["lg"]}, dict(tv, t="TV Algo")))  # mot entier seulement

    def test_messages_du_bot_et_parrainage(self):
        st = {}
        ups = [self.msg(111, "/start", 1),
               self.msg(222, "/start r" + veille.b36(111), 2),   # parrainé par 111
               self.msg(333, "/start p0185sony", 3),             # préférences depuis le site
               self.msg(111, "/start r" + veille.b36(111), 4),   # s'auto-parrainer : ignoré
               self.msg(333, "/parrainage", 5), self.msg(333, "/stop", 6),
               {"update_id": 7, "callback_query": {"id": "q", "from": {"id": 222}, "data": "ok:d1"}},
               {"update_id": 8, "callback_query": {"id": "q2", "from": {"id": 222}, "data": "ko:d1"}}]
        veille.handle_updates({"bot_username": "PrixBugBot", "site_url": "https://s.fr"}, st, NOW, ups)
        u = st["users"]
        self.assertEqual(st["update_offset"], 9)
        self.assertEqual(u["222"]["ref_by"], "111")
        self.assertIsNone(u["111"]["ref_by"])
        self.assertEqual(u["333"]["min"], 85); self.assertEqual(u["333"]["brands"], ["sony"])
        self.assertFalse(u["333"]["on"])
        self.assertIn("https://t.me/PrixBugBot?start=r" + veille.b36(333), [t for c, t, _ in self.sent if c == "333"][1])
        self.assertEqual(st["outcomes"]["d1"]["v"], {"222": -1})  # le dernier vote compte
        # 222 s'abonne à Premium : 111 gagne 30 jours
        self.members.add("222")
        veille.reward_referrals({"referral_days": 30}, st, NOW, {})
        self.assertEqual(u["111"]["premium_until"], NOW + 30 * veille.DAY)
        self.assertTrue(u["222"]["ref_done"])
        veille.reward_referrals({"referral_days": 30}, st, NOW, {})  # pas de double récompense
        self.assertEqual(u["111"]["premium_until"], NOW + 30 * veille.DAY)

    def test_alertes_privees_quota_et_premium(self):
        st = {"users": {"1": {"cats": [], "brands": [], "min": 70, "on": True},
                        "2": {"cats": [], "brands": [], "min": 70, "on": True},
                        "3": {"cats": ["Mode"], "brands": [], "min": 70, "on": True},
                        "4": {"cats": [], "brands": [], "min": 70, "on": True, "premium_until": NOW + 1}}}
        self.members.add("2")
        for i in range(5):
            d = {"id": f"d{i}", "t": "TV", "c": "High-tech", "p0": 100, "p1": 10, "msgs": []}
            veille.dm_alerts({"free_dm_per_day": 3}, st, d, NOW, {})
        got = lambda uid: [t for c, t, _ in self.sent if c == uid]
        self.assertEqual(sum("🔒" not in t for t in got("1")), 3)   # gratuit : 3 par jour
        self.assertEqual(sum("🔒" in t for t in got("1")), 1)       # puis un seul teaser
        self.assertEqual(len(got("2")), 5)                          # membre Premium : tout
        self.assertEqual(len(got("4")), 5)                          # mois offert par parrainage : tout
        self.assertEqual(got("3"), [])                              # catégorie non choisie
        self.assertTrue(all(b for c, t, b in self.sent if "🔒" not in t))  # boutons ✅/❌ présents

    def test_passage_complet_avec_fiabilite(self):
        st = {}
        for i in range(3):
            veille.run(CFG, st, raws={"Awin": csv(999, 79, 400), "_updates": []}, now=NOW + i)
        PAGES["https://shop.fr/tv"] = {"price": 99.9, "available": True, "image": None}
        pub = veille.run(CFG, st, raws={"Awin": csv(99.9, 79, 400), "_updates": [self.msg(5, "/start", 1)]}, now=NOW + 10)
        self.assertEqual(len(pub), 1)
        self.assertEqual(pub[0]["rel"], 30)   # −90 % sans historique : 30 %
        self.assertIn("Fiabilité estimée : <b>30 %</b> (provisoire)", self.sent[-1][1])
        site = veille.public_deals(CFG, st, NOW + 10)
        self.assertTrue(all("rel" in x for x in site if not x.get("locked")))

class PageParsing(unittest.TestCase):
    def test_jsonld(self):
        html_page = '''<html><head><meta property="og:image" content="https://s.fr/og.jpg">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"TV",
"image":["https://s.fr/tv.jpg"],"offers":{"@type":"Offer","price":"99.90","priceCurrency":"EUR",
"availability":"https://schema.org/InStock"}}</script></head></html>'''.encode()
        import urllib.request, io
        orig = urllib.request.urlopen
        class R(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): pass
        urllib.request.urlopen = lambda req, timeout=0: R(html_page)
        try:
            import importlib
            fresh = importlib.reload(veille)
            o = fresh.page_offer("https://s.fr/tv")
        finally:
            urllib.request.urlopen = orig
            veille.page_offer = lambda url: PAGES.get(url)
        self.assertEqual(o, {"price": 99.9, "available": True, "image": "https://s.fr/tv.jpg"})

class Flux(unittest.TestCase):
    """Formats des différents réseaux, détection automatique des colonnes, gros volumes."""
    def passe(self, src, raws, hist):
        out = []
        for raw in raws:
            out = veille.read_feed(src, hist, raw)
        return out

    def test_csv_point_virgule_autres_noms(self):  # type Effiliation / Kwanko
        def f(p, stock="en stock"):
            return ("identifiant;nom;prix;url_produit;url_image;marque;disponibilite\n"
                    f"A1;Lave-linge 9 kg;{p};https://track.exemple/a1;https://img.fr/a1.jpg;Bosch;{stock}\n").encode()
        src = {"name": "Eff", "min_drop": 0.7, "min_history": 3}
        hist = {}
        got = self.passe(src, [f("499,00"), f("499,00"), f("499,00"), f("49,90")], hist)
        self.assertEqual(len(got), 1)
        d = got[0]
        self.assertEqual((d["t"], d["p1"], d["p0"], d["brand"], d["img"]), ("Lave-linge 9 kg", 49.9, 499.0, "Bosch", "https://img.fr/a1.jpg"))
        self.assertEqual(src["_count"], 1)
        # en rupture : pas d'alerte
        self.assertEqual(veille.read_feed(dict(src), {"Eff": {"A1": [499.0] * 3}}, f("9,90", "épuisé")), [])

    def test_google_shopping_xml_gzip(self):  # format accepté par CJ, Rakuten, TradeDoubler, Awin
        import gzip
        def x(p):
            return gzip.compress(f"""<?xml version="1.0"?><rss xmlns:g="http://base.google.com/ns/1.0"><channel>
<item><g:id>SKU9</g:id><title>Trottinette électrique</title><link>https://click.exemple/sku9</link>
<g:price>{p} EUR</g:price><g:image_link>https://img.fr/9.jpg</g:image_link><g:brand>Xiaomi</g:brand>
<g:availability>in stock</g:availability></item></channel></rss>""".encode())
        src = {"name": "CJ", "min_drop": 0.7, "min_history": 3}
        got = self.passe(src, [x("399.00"), x("399.00"), x("399.00"), x("39.90")], {})
        self.assertEqual([(d["t"], d["p1"], d["u"]) for d in got], [("Trottinette électrique", 39.9, "https://click.exemple/sku9")])

    def test_colonnes_manquantes(self):
        with self.assertRaises(ValueError):
            veille.read_feed({"name": "X"}, {}, b"a,b\n1,2\n")

    def test_historique_sqlite(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            h = veille.SqliteHistory(os.path.join(d, "h.db"))
            src = {"name": "Awin", "min_drop": 0.7, "min_history": 3, "columns": COLS}
            got = self.passe(src, [csv(999, 50, 300)] * 3 + [csv(99, 50, 300)], h)
            self.assertEqual([d["t"] for d in got], ["TV OLED"])
            self.assertEqual(h.get("Awin", "2"), [50.0, 50.0, 50.0])
            h.close()

    def test_flux_relu_selon_intervalle(self):
        calls = []
        orig = veille.read_feed
        veille.read_feed = lambda src, hist, raw=None: calls.append(src["name"]) or []
        try:
            cfg = {"sources": [{"type": "feed", "name": "Gros", "url": "x", "every_min": 60}]}
            st = {}
            veille.run(cfg, st, raws={"_updates": []}, now=NOW)
            veille.run(cfg, st, raws={"_updates": []}, now=NOW + 15 * 60000)
            veille.run(cfg, st, raws={"_updates": []}, now=NOW + 61 * 60000)
        finally:
            veille.read_feed = orig
        self.assertEqual(calls, ["Gros", "Gros"])

class DirectEtEconomies(unittest.TestCase):
    def test_compteur_economies_part_de_zero_et_suit_les_votes(self):
        st = {}
        veille.record_saving(st, 0, None, None)
        self.assertEqual(st["savings"], {"eur": 0, "orders": 0})
        veille.record_saving(st, 1169.1, None, 1)      # ✅
        veille.record_saving(st, 1169.1, 1, 1)         # même vote répété : rien ne change
        veille.record_saving(st, 584.1, None, -1)      # ❌ : ne compte pas
        self.assertEqual(st["savings"], {"eur": 1169.1, "orders": 1})
        veille.record_saving(st, 1169.1, 1, -1)        # changement d'avis
        self.assertEqual(st["savings"], {"eur": 0, "orders": 0})
        self.assertEqual(veille.saving({"p0": 1299, "p1": 129.9}), 1169.1)
        self.assertEqual(veille.saving(None), 0)

    def test_vote_via_le_bot_alimente_le_compteur(self):
        calls = []
        orig = veille.tg
        veille.tg = lambda m, p, tries=3: calls.append(m) or {}
        try:
            st = {"deals": [{"id": "fabc", "m": "Shop", "p0": 500, "p1": 50, "at": NOW}]}
            ups = [{"update_id": 1, "callback_query": {"id": "q", "from": {"id": 7}, "data": "ok:fabc"}},
                   {"update_id": 2, "callback_query": {"id": "q", "from": {"id": 8}, "data": "ok:fabc"}},
                   {"update_id": 3, "callback_query": {"id": "q", "from": {"id": 8}, "data": "ok:fabc"}}]
            veille.handle_updates({}, st, NOW, updates=ups)
        finally:
            veille.tg = orig
        self.assertEqual(st["savings"], {"eur": 900, "orders": 2})

    def test_duree_de_vie_mediane(self):
        self.assertIsNone(veille.lifetime({"lifetimes": [10, 20]}))
        self.assertEqual(veille.lifetime({"lifetimes": [50, 10, 30, 20, 40]}), {"med_min": 30, "n": 5})

    def _diag(self, env, admin=True, chats=None):
        calls = []
        chats = chats if chats is not None else {
            "@prixbug": {"id": -1001, "type": "channel", "title": "PrixBug", "username": "prixbug"},
            "-1002": {"id": -1002, "type": "channel", "title": "PrixBug Premium"}}
        def fake(method, params, tries=3):
            calls.append((method, params))
            if method == "getMe":
                return {"id": 42, "username": "PrixBugBot"} if env.get("TELEGRAM_TOKEN") != "faux" else None
            if method == "getUpdates":
                return [{"update_id": 1, "channel_post": {"chat": {"id": -1002, "type": "channel", "title": "PrixBug Premium"}}},
                        {"update_id": 2, "message": {"chat": {"type": "private"}, "text": "/start"}}]
            if method == "getChat":
                return chats.get(params["chat_id"])
            if method == "getChatMember":
                return {"status": "administrator", "can_post_messages": True} if admin else {"status": "left"}
            if method == "sendMessage":
                return {"message_id": 7}
        orig, saved = veille.tg, {k: os.environ.get(k) for k in env}
        veille.tg = fake
        os.environ.update({k: v for k, v in env.items() if v is not None})
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
        try:
            ok, lines = veille.diagnostic_telegram({"bot_username": "", "free_url": ""})
        finally:
            veille.tg = orig
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        return ok, "\n".join(lines), calls

    def test_diagnostic_telegram_tout_bon(self):
        ok, txt, calls = self._diag({"TELEGRAM_TOKEN": "x", "FREE_CHAT_ID": "@prixbug", "PREMIUM_CHAT_ID": "-1002"})
        self.assertTrue(ok, txt)
        self.assertIn("@PrixBugBot", txt)
        self.assertIn('"bot_username": "PrixBugBot"', txt)
        self.assertIn("https://t.me/prixbug", txt)
        self.assertIn("« PrixBug Premium » → -1002", txt)
        self.assertEqual([p["chat_id"] for m, p in calls if m == "sendMessage"], ["@prixbug", "-1002"])
        self.assertNotIn("offset", next(p for m, p in calls if m == "getUpdates"))  # ne consomme pas les messages du bot

    def test_diagnostic_telegram_erreurs(self):
        ok, txt, _ = self._diag({"TELEGRAM_TOKEN": None, "FREE_CHAT_ID": "@prixbug", "PREMIUM_CHAT_ID": "-1002"})
        self.assertFalse(ok); self.assertIn("TELEGRAM_TOKEN absent", txt)
        ok, txt, _ = self._diag({"TELEGRAM_TOKEN": "faux", "FREE_CHAT_ID": "@prixbug", "PREMIUM_CHAT_ID": "-1002"})
        self.assertFalse(ok); self.assertIn("Jeton refusé", txt)
        ok, txt, calls = self._diag({"TELEGRAM_TOKEN": "x", "FREE_CHAT_ID": "@prixbug", "PREMIUM_CHAT_ID": None})
        self.assertFalse(ok); self.assertIn("PREMIUM_CHAT_ID absent", txt)
        ok, txt, calls = self._diag({"TELEGRAM_TOKEN": "x", "FREE_CHAT_ID": "@prixbug", "PREMIUM_CHAT_ID": "-1002"}, admin=False)
        self.assertFalse(ok); self.assertIn("administrateur avec le droit de publier", txt)
        self.assertFalse(any(m == "sendMessage" for m, _ in calls))
        ok, txt, _ = self._diag({"TELEGRAM_TOKEN": "x", "FREE_CHAT_ID": "@autre", "PREMIUM_CHAT_ID": "-1002"})
        self.assertFalse(ok); self.assertIn("introuvable", txt)

    # ---------- Leviers d'audience ----------
    def _state_site(self):
        H = 3600000
        deals = [dict(id="fa1", t="Téléviseur OLED 55\" <LG>", m="Fnac", c="High-tech", p1=129.9, p0=1299, at=NOW - 2 * H, free=True,
                      u="https://shop.fr/tv", img="https://shop.fr/tv.jpg"),
                 dict(id="fb2", t="Robot Roborock", m="Darty", c="Maison", p1=64.9, p0=649, at=NOW - 30 * H, seen_at=NOW - 30 * H,
                      free=False, exp=1, exp_at=NOW - 30 * H + 47 * 60000),
                 dict(id="fc3", t="Console secrète", m="Cdiscount", c="Jeux vidéo", p1=30, p0=300, at=NOW - H, seen_at=NOW - H, free=False)]
        return {"deals": deals, "outcomes": {"fa1": {"v": {"1": 1, "2": 1, "3": -1}}}}

    def test_pages_seo_palmares_sitemap(self):
        import tempfile
        st = self._state_site()
        pub = veille.public_deals({}, st, NOW)
        self.assertEqual((pub[0]["ok"], pub[0]["ko"]), (2, 1))
        self.assertEqual(pub[0]["pg"], "erreur/televiseur-oled-55-lg-fa1.html")
        self.assertNotIn("pg", pub[2])  # premium encore masquée : ni page ni titre
        with tempfile.TemporaryDirectory() as docs:
            open(os.path.join(docs, "index.html"), "w").write(open(os.path.join(veille.ROOT, "docs", "index.html")).read())
            n = veille.build_site({"site_url": "https://monsite.fr/"}, st, pub, NOW, docs=docs)
            self.assertEqual(n, 2)
            files = sorted(os.listdir(os.path.join(docs, "erreur")))
            self.assertEqual(files, ["robot-roborock-fb2.html", "televiseur-oled-55-lg-fa1.html"])
            page = open(os.path.join(docs, "erreur", files[1])).read()
            self.assertIn("&lt;LG&gt;", page); self.assertNotIn("<LG>", page)  # titre échappé
            self.assertIn('href="https://monsite.fr/erreur/televiseur-oled-55-lg-fa1.html"', page)  # canonique
            self.assertIn("2 commandes expédiées", page)
            self.assertIn('id="gem"', page)  # effet d'eau repris de index.html
            self.assertIn("Voir l'offre chez Fnac", page)
            exp = open(os.path.join(docs, "erreur", files[0])).read()
            self.assertIn("47 min", exp); self.assertNotIn("Voir l'offre", exp)
            pal = open(os.path.join(docs, "palmares.html")).read()
            self.assertNotIn("Console secrète", pal)
            sm = open(os.path.join(docs, "sitemap.xml")).read()
            self.assertIn("https://monsite.fr/palmares.html", sm)
            self.assertIn("https://monsite.fr/erreur/robot-roborock-fb2.html", sm)
            self.assertNotIn("secrete", sm)
            # Réécrit seulement si ça change ; supprime les pages qui ne sont plus archivées
            self.assertFalse(veille.write_if_changed(os.path.join(docs, "sitemap.xml"), sm))
            st["archive"].pop("fb2")
            veille.build_site({"site_url": "https://monsite.fr"}, st, [], NOW, docs=docs)
            self.assertEqual(os.listdir(os.path.join(docs, "erreur")), ["televiseur-oled-55-lg-fa1.html"])

    def test_texte_reseaux(self):
        d = {"t": "x" * 400, "p1": 9.99, "p0": 129.99, "m": "Decathlon"}
        url = "https://prixbug.fr/erreur/" + "a" * 60 + ".html"
        self.assertLessEqual(len(veille.social_text(d, url, 300)), 300)
        txt = veille.social_text(d, url, 280, url_len=23)
        self.assertLessEqual(len(txt) - len(url) + 23, 280)
        self.assertIn("−92 %", txt); self.assertTrue(txt.endswith(url))

    def test_signature_x(self):
        # Exemple officiel de la documentation OAuth 1.0a de X/Twitter
        keys = {"key": "xvz1evFS4wEEPTGEFPHBog", "secret": "kAcSOqF21Fu85e7zjz7ZN2U4ZRhfV3WpwPAoE3Z7kBw",
                "token": "370773112-GmHxMAgYyLbNEtIKZeRNFsMKPR9EyMZeS9weJAEb", "token_secret": "LswwdoUaIvS8ltyTt5jkRh4J50vUPVVHtR2YPi5kE"}
        h = veille.oauth1_header("POST", "https://api.twitter.com/1.1/statuses/update.json", keys,
                                 nonce="kYjzVBB8Y0ZFabxSWbWovY3uYSQ2pTgmZeNu2VS4cg", ts=1318622958,
                                 params={"status": "Hello Ladies + Gentlemen, a signed OAuth request!", "include_entities": "true"})
        self.assertIn('oauth_signature="hCtSmYh%2BiHYCEqBWrE7C7hYmtUk%3D"', h)

    def test_publication_reseaux(self):
        calls = []
        def fake(url, payload=None, headers=None, method=None, data=None, timeout=20):
            calls.append((url, payload))
            if url.endswith("createSession"):
                return {"accessJwt": "jwt", "did": "did:plc:x"}
            if url.endswith("tweets"):
                return {"data": {"id": "1"}}
            return {"uri": "at://x"}
        old = veille.http_json
        veille.http_json = fake
        env = {"BSKY_HANDLE": "prixbug.bsky.social", "BSKY_APP_PASSWORD": "p", "X_API_KEY": "a", "X_API_SECRET": "b",
               "X_ACCESS_TOKEN": "c", "X_ACCESS_SECRET": "d"}
        os.environ.update(env)
        try:
            deals = [{"id": "fa1", "t": "Télé", "p1": 10, "p0": 100, "m": "Fnac", "free": True},
                     {"id": "fb2", "t": "Premium", "p1": 10, "p0": 100, "free": False}]
            self.assertEqual(veille.social_post({}, {}, deals, NOW), 1)
            self.assertEqual(veille.social_post({}, {}, deals, NOW), 0)  # jamais deux fois
        finally:
            veille.http_json = old
            for k in env:
                del os.environ[k]
        post = next(p for u, p in calls if u.endswith("createRecord"))["record"]
        link = "https://prixbug.fr/erreur/tele-fa1.html"
        f = post["facets"][0]["index"]
        self.assertEqual(post["text"].encode()[f["byteStart"]:f["byteEnd"]].decode(), link)  # positions en octets UTF-8
        self.assertEqual(post["embed"]["external"]["uri"], link)
        self.assertEqual([u for u, p in calls if u.endswith("tweets")], ["https://api.x.com/2/tweets"])
        self.assertFalse(any("Premium" in str(p) for u, p in calls))  # les erreurs Premium restent réservées

    def test_parrainage_trois_amis(self):
        st = {"users": {"100": {"premium_until": 0}}}
        cfg = {"bot_username": "PrixBugBot", "site_url": "https://prixbug.fr"}
        ups = [{"update_id": i, "message": {"chat": {"type": "private"}, "from": {"id": 200 + i}, "text": "/start r" + veille.b36(100)}}
               for i in range(3)]
        sent, old = [], veille.send
        veille.send = lambda chat, text, img=None, buttons=None: sent.append((chat, text, img)) or 1
        try:
            veille.handle_updates(cfg, st, NOW, updates=ups)
        finally:
            veille.send = old
        self.assertEqual(st["users"]["100"]["joins"], 3)
        self.assertEqual(st["users"]["100"]["premium_until"], NOW + 7 * veille.DAY)
        self.assertTrue(any("3 amis ont rejoint" in t for c, t, i in sent if c == "100"))

    def test_kit(self):
        k = veille.kit({"id": "fa1", "t": "Télé", "p1": 10, "p0": 100, "m": "Fnac", "at": NOW, "mu": "https://fnac.com/tele"}, "https://prixbug.fr")
        self.assertIn("−90 %", k["reddit_titre"]); self.assertEqual(k["dealabs_lien"], "https://fnac.com/tele")
        self.assertIn("https://prixbug.fr/erreur/tele-fa1.html", k["reddit_texte"])

    def test_jeton_avec_espaces(self):
        import io, json as js
        class R(io.BytesIO):
            def __enter__(s): return s
            def __exit__(s, *a): pass
        seen = {}
        def fake(req, timeout=0):
            seen["url"], seen["body"] = req.full_url, req.data
            return R(js.dumps({"ok": True, "result": {"id": 1}}).encode())
        orig, old = veille.urllib.request.urlopen, os.environ.get("TELEGRAM_TOKEN")
        veille.urllib.request.urlopen, os.environ["TELEGRAM_TOKEN"] = fake, " 123:ABC \n"
        try:
            self.assertEqual(REAL_TG("getChat", {"chat_id": " @prixbug "}), {"id": 1})
        finally:
            veille.urllib.request.urlopen = orig
            if old is None:
                os.environ.pop("TELEGRAM_TOKEN", None)
            else:
                os.environ["TELEGRAM_TOKEN"] = old
        self.assertEqual(seen["url"], "https://api.telegram.org/bot123:ABC/getChat")
        self.assertEqual(seen["body"], b"chat_id=%40prixbug")


class PremiumStripe(unittest.TestCase):
    """Abonnement Stripe : lien personnel, accès après paiement, retrait à l'arrêt."""
    CFG = {"bot_username": "PrixBugFrBot", "free_url": "https://t.me/prixbug",
           "premium": {"payment_link": "https://buy.stripe.com/test_abc", "portal_url": "https://billing.stripe.com/p/login/x"}}

    def setUp(self):
        self.sent, self.calls, self.status = [], [], {}
        veille.send = lambda chat, text, img=None, buttons=None: self.sent.append((str(chat), text)) or 1
        def fake_tg(method, params, tries=3):
            self.calls.append((method, params))
            if method == "getChatMember":
                return {"status": self.status.get(str(params["user_id"]), "left")}
            if method == "createChatInviteLink":
                return {"invite_link": "https://t.me/+perso"}
            return True
        veille.tg = fake_tg
        os.environ["TELEGRAM_TOKEN"], os.environ["PREMIUM_CHAT_ID"] = "x", "P"
        veille._stripe_cache.clear()

    def tearDown(self):
        os.environ.pop("TELEGRAM_TOKEN", None)
        veille._stripe_cache.clear()

    def methods(self):
        return [m for m, _ in self.calls]

    def test_lecture_stripe(self):
        sessions = [{"id": "cs1", "mode": "subscription", "client_reference_id": "tg42", "subscription": "sub1"},
                    {"id": "cs2", "mode": "subscription", "client_reference_id": "tg7", "subscription": "sub2"},
                    {"id": "cs3", "mode": "payment", "client_reference_id": "tg9"},
                    {"id": "cs4", "mode": "subscription", "client_reference_id": "tg<script>", "subscription": "sub1"}]
        subs = [{"id": "sub1", "status": "active"}, {"id": "sub2", "status": "canceled", "ended_at": 1000}]
        p = veille.premium_from_stripe(sessions, subs)
        self.assertEqual(set(p), {"42", "7"})
        self.assertTrue(p["42"]["active"])
        self.assertEqual((p["7"]["active"], p["7"]["ended"]), (False, 1000000))

    def test_lien_de_paiement_personnel(self):
        veille._stripe_cache["v"] = {}
        st = {}
        veille.handle_updates(self.CFG, st, NOW, updates=[
            {"update_id": 1, "message": {"chat": {"type": "private"}, "from": {"id": 42}, "text": "/start premium"}}])
        self.assertIn("https://buy.stripe.com/test_abc?client_reference_id=tg42", self.sent[-1][1])
        self.assertEqual(veille.subscribe_url(self.CFG), "https://t.me/PrixBugFrBot?start=premium")
        self.assertEqual(veille.subscribe_url({"bot_username": "b"}), "")
        veille.handle_updates({}, st, NOW, updates=[
            {"update_id": 2, "message": {"chat": {"type": "private"}, "from": {"id": 42}, "text": "/premium"}}])
        self.assertIn("bientôt", self.sent[-1][1])

    def test_acces_apres_paiement_une_seule_fois(self):
        people = {"42": {"active": True, "ended": 0, "sessions": ["cs1"]}}
        st = {}
        veille.stripe_sync(self.CFG, st, NOW, people)
        self.assertIn("createChatInviteLink", self.methods())
        link = next(p for m, p in self.calls if m == "createChatInviteLink")
        self.assertEqual((link["member_limit"], link["chat_id"]), (1, "P"))
        self.assertIn("https://t.me/+perso", self.sent[-1][1])
        self.assertEqual(st["stripe"]["done"], ["cs1"])
        self.calls.clear(); self.sent.clear()
        veille.stripe_sync(self.CFG, st, NOW, people)  # passage suivant : rien de nouveau
        self.assertNotIn("createChatInviteLink", self.methods())
        self.assertEqual(self.sent, [])
        self.assertEqual(list(st), ["stripe"])

    def test_retrait_quand_abonnement_fini(self):
        self.status = {"7": "member", "8": "administrator", "9": "left"}
        people = {u: {"active": False, "ended": NOW - veille.DAY, "sessions": ["cs" + u]} for u in ("7", "8", "9")}
        people["10"] = {"active": False, "ended": NOW - 60 * veille.DAY, "sessions": ["cs10"]}  # trop ancien : plus vérifié
        st = {"stripe": {"done": ["cs7", "cs8", "cs9", "cs10"]}}
        veille.stripe_sync(self.CFG, st, NOW, people)
        bans = [p["user_id"] for m, p in self.calls if m == "banChatMember"]
        self.assertEqual(bans, ["7"])  # jamais un administrateur, ni quelqu'un déjà parti
        self.assertNotIn("10", [str(p.get("user_id")) for m, p in self.calls if m == "getChatMember"])
        self.assertEqual([c for c, _ in self.sent], ["7"])
        self.assertNotIn("createChatInviteLink", self.methods())

    def test_pages_stripe(self):
        import io, json as js
        class R(io.BytesIO):
            def __enter__(s): return s
            def __exit__(s, *a): pass
        seen = []
        def fake(req, timeout=0):
            seen.append((req.full_url, req.get_header("Authorization")))
            more = "starting_after" not in req.full_url
            return R(js.dumps({"data": [{"id": "a" if more else "b"}], "has_more": more}).encode())
        orig = veille.urllib.request.urlopen
        veille.urllib.request.urlopen, os.environ["STRIPE_SECRET_KEY"] = fake, " rk_test_1 \n"
        try:
            self.assertEqual([x["id"] for x in veille.stripe_list("subscriptions", {"status": "all"})], ["a", "b"])
        finally:
            veille.urllib.request.urlopen = orig
            os.environ.pop("STRIPE_SECRET_KEY", None)
        self.assertEqual(seen[1], ("https://api.stripe.com/v1/subscriptions?status=all&limit=100&starting_after=a", "Bearer rk_test_1"))

    def test_paiement_sans_cle_stripe(self):
        os.environ.pop("STRIPE_SECRET_KEY", None)
        st = {}
        veille.stripe_sync(self.CFG, st, NOW)
        self.assertEqual((st, self.calls), ({}, []))


if __name__ == "__main__":
    unittest.main()

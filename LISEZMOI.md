# PrixBug : veille, alertes Telegram et site

Tout tourne gratuitement sur GitHub : une veille toutes les 15 minutes, la publication sur Telegram et le site.

## Comment ça marche

1. `veille.py` tourne toutes les 15 minutes via GitHub Actions. Il lit les flux produits des réseaux d'affiliation (Awin, Effiliation, Kwanko, CJ, Rakuten Advertising, TradeDoubler) : CSV, TSV ou XML au format Google Shopping, compressés ou non. Les colonnes sont reconnues automatiquement. Chaque gros flux n'est relu que toutes les `every_min` minutes (60 par défaut), et les prix de chaque produit sont gardés dans `history.db` (SQLite, conservé par le cache de GitHub Actions), ce qui tient plusieurs millions de produits.
2. **Critères stricts.** Une alerte part seulement si le prix tombe d'au moins 70 % sous le prix médian relevé par la veille lors d'au moins 3 passages précédents. Le prix barré du marchand est ignoré, car il est souvent gonflé.
3. **Vérification chez le marchand.** Juste avant de publier, la veille ouvre la page produit et lit le prix dans ses données structurées. Il faut le même prix (à 3 % près) et un produit en stock. Sinon, rien n'est publié.
4. **Lien direct et photo.** Le bouton mène à la page produit du marchand, via le lien affilié du flux. La photo vient du flux, ou de la page produit à défaut.
5. **Gratuit puis abonnement.** Chaque alerte part tout de suite dans la chaîne Premium. Les 3 premières alertes du jour partent aussi dans la chaîne gratuite. Pour les suivantes, la chaîne gratuite reçoit seulement « 🔒 Nouvelle erreur de prix réservée aux abonnés (−88 %, Maison) » avec le lien d'abonnement.
6. **Expiration.** Pendant 48 h, chaque alerte est revérifiée à chaque passage. Dès que le prix disparaît, le message Telegram est modifié en « ❌ Expirée » et le site affiche l'annonce comme expirée.
7. **Score de fiabilité.** Chaque alerte affiche « Fiabilité estimée NN % » : la probabilité que la commande soit honorée chez ce marchand. Au départ, elle vient de l'ampleur de la baisse ; ensuite, des votes ✅/❌ des abonnés sous chaque alerte. La méthode est expliquée sur le site.
8. **Alertes sur mesure.** Sur le site, l'abonné choisit catégories, marques et baisse minimum, puis ouvre le bot avec ses réglages. Le bot lui envoie en privé les alertes qui correspondent (3 par jour en gratuit, illimitées en Premium). Commandes : `/prefs`, `/stop`, `/reprendre`, `/parrainage`.
9. **Parrainage.** `/parrainage` donne un lien personnel. Quand un ami arrive par ce lien puis s'abonne à la chaîne Premium dans les 60 jours, le parrain reçoit 30 jours de Premium (alertes privées illimitées).
10. **Fil en direct.** Le site se recharge tout seul chaque minute, signale chaque nouvelle erreur et affiche le temps restant estimé avant correction. Cette estimation vient de la durée de vie médiane des erreurs déjà disparues, mesurée par la revérification, et n'apparaît qu'à partir de 5 erreurs observées.
11. **Compteur d'économies.** Il additionne, pour chaque membre qui a voté ✅ « Commande expédiée », l'écart entre le prix habituel relevé et le prix payé. Il part de zéro, et un membre qui change son vote en ❌ est retiré.
12. **Partage en image.** Le bouton « Partager » de chaque carte crée une image story (9:16, TikTok et Instagram) ou carrée (WhatsApp) avec le logo, le prix et la date de vérification, puis ouvre le partage du téléphone.
13. **Site.** `docs/` contient le site au thème cristal. Il affiche les alertes gratuites, puis les alertes Premium masquées pendant 24 h, puis en clair.
14. **Une page par erreur (référencement).** Dès qu'une erreur est publique (tout de suite si gratuite, 24 h après si Premium), la veille crée sa fiche `docs/erreur/<produit>-<id>.html` : « Erreur de prix : [produit] à [prix] (−XX %) », prix habituel, durée de vie, commandes déclarées par les membres, autres erreurs de la même catégorie. Pages statiques, sans script, ajoutées au `sitemap.xml` régénéré à chaque passage. Jusqu'à 3 000 fiches sont gardées.
15. **Palmarès.** `docs/palmares.html` (« hall of fame ») classe les 30 plus grosses baisses et liste les 200 dernières erreurs. L'accueil en montre le podium. Les fiches et le palmarès reprennent automatiquement l'effet d'eau des icônes depuis `index.html`.
16. **Preuve sociale, sans traceur.** Chaque carte et chaque fiche affichent « 3 membres ont reçu leur commande » d'après les votes ✅/❌ Telegram. Le nombre de membres des chaînes s'affiche sous le bouton d'accueil à partir de 50 (`show_members_from`). Aucun compteur de visites : il faudrait un traceur ou un serveur.
17. **Notifications sur l'appareil.** Dans « Alertes sur mesure », le bouton « Recevoir aussi sur cet appareil » reprend les mêmes réglages et prévient par une notification du navigateur. Elle marche quand le site est ouvert en arrière-plan, et, sur Android et ordinateur avec Chrome, quand PrixBug est installé sur l'écran d'accueil (relecture du fil environ toutes les 15 minutes, au rythme choisi par le navigateur). Sur iPhone, ça demande de vraies notifications « push », donc un serveur : Telegram reste la voie sûre.
18. **Vidéo de partage.** Le bouton « Partager » propose aussi « Vidéo » : 10 secondes au format vertical, le prix qui dégringole, prête pour TikTok, Reels et Shorts.
19. **Parrainage simple.** En plus de la récompense Premium, 3 amis qui ouvrent le bot avec le lien de parrainage donnent 7 jours d'alertes en avant-première (`referral_join_goal`, `referral_join_days`). `/parrainage` affiche la progression, et le site a un bouton « Inviter des amis ».
20. **X et Bluesky.** Chaque erreur gratuite est publiée sur Bluesky et X avec le lien de sa fiche (3 au plus par passage). Les erreurs Premium n'y vont jamais. Sans secrets, rien n'est envoyé : les textes s'affichent seulement dans le journal de la veille.
21. **Modèles.** `modeles/LISEZMOI.md` donne les modèles TikTok/Reels, Dealabs et Reddit. `python3 veille.py --kit` affiche les textes prêts à coller pour la dernière erreur.

Le flux RSS Dealabs est désactivé dans `config.json` : ses annonces n'ont pas de lien direct vers le marchand, donc la veille ne peut pas vérifier leur prix.

## Ce que tu dois créer (environ 2 h)

Tant que les étapes 1 à 6 ne sont pas faites, la veille tourne « à blanc » : elle n'envoie rien sur Telegram.

1. **Bot Telegram** (5 min) : dans Telegram, cherche `@BotFather` (coche bleue), écris `/newbot`, donne un nom affiché (« PrixBug alertes ») puis un identifiant qui finit par `bot` (« PrixBugAlertesBot »). BotFather répond avec un jeton du type `123456789:AAH…`. Garde-le secret : il donne le contrôle du bot.
2. **Chaîne gratuite** : dans Telegram, crayon (ou menu) puis « Nouvelle chaîne », nom « PrixBug – Erreurs de prix », type **publique**, lien `t.me/prixbug` (ou proche s'il est pris). Puis Gérer la chaîne, Administrateurs, Ajouter un administrateur, cherche ton bot et laisse coché « Publier des messages ».
3. **Chaîne Premium** : même chose, mais type **privée**, nom « PrixBug Premium ». Ajoute aussi le bot comme administrateur avec le droit de publier.
4. **Abonnement payant**, sans code : dans la chaîne Premium, va dans Gérer la chaîne, Invitations, Créer un lien, puis active « Exiger un abonnement » à 250 Stars par mois (environ 5 € pour l'abonné). Telegram encaisse, renouvelle chaque mois et retire ceux qui arrêtent de payer. Mets ce lien dans `subscribe_url` de `config.json`, et le lien de la chaîne gratuite dans `free_url`.
5. **Compte GitHub et dépôt public** « prixbug » : envoie tous les fichiers de ce dossier. Un dépôt public donne les minutes de calcul et l'hébergement du site gratuitement. Aucun secret n'est dans les fichiers.
6. **Secrets** : dans Settings, puis Secrets and variables, puis Actions, bouton « New repository secret », ajoute :
   - `TELEGRAM_TOKEN` : le jeton de BotFather ;
   - `FREE_CHAT_ID` : `@` suivi du lien public de la chaîne gratuite, par exemple `@prixbug` ;
   - `PREMIUM_CHAT_ID` : l'identifiant de la chaîne privée, qui commence par `-100`. Pour le trouver, publie un message dans la chaîne Premium, puis lance tout de suite le test de l'étape suivante : il affiche « « PrixBug Premium » → -100… ». Autre moyen : ouvre la chaîne sur `web.telegram.org/a`, l'adresse se termine par cet identifiant.
   - **Test** : onglet Actions, « Tester Telegram », Run workflow. Le test vérifie le jeton, trouve les chaînes, contrôle que le bot peut y publier et y poste un message de test. Chaque ligne ❌ dit quoi corriger ; les lignes ⚠️ donnent les valeurs à recopier dans `config.json` (`bot_username`, `free_url`).
7. **Site** : dans Settings, puis Pages, à « Source », choisis **GitHub Actions**. Le site est alors publié par l'action « Publier le site » à chaque changement et après chaque veille, avec un code compressé et brouillé (outil `outils/brouiller-site.sh`) pour qu'il soit difficile à copier. Le dossier `docs/` reste la version lisible, à modifier normalement. Le dépôt étant public, ses fichiers restent lisibles sur GitHub : le fichier `LICENSE` et les mentions légales interdisent toute copie.
8. **Nom de domaine** (environ 10 € par an, chez OVH, Gandi ou Cloudflare) : relie-le dans Settings, puis Pages, Custom domain, et coche « Enforce HTTPS ». Mets l'adresse dans `site_url` : au passage suivant, la veille remplace l'adresse provisoire `https://prixbug.fr` dans tout le site (balises de partage, sitemap, robots.txt).
9. **Bot** : renseigne `bot_username` (sans @) dans `config.json`. Dans @BotFather, `/setcommands` : `prefs - Mes réglages`, `stop - Couper les alertes`, `reprendre - Relancer les alertes`, `parrainage - Mon lien de parrainage`.
10. **Affiliation** : inscris-toi sur Amazon Partenaires, Awin et Effiliation. Un site en ligne est demandé à l'inscription, d'où l'étape 7 d'abord. Ensuite :
   - mets ton identifiant Amazon dans `amazon_tag` ;
   - `config.json` contient déjà une source prête par réseau (Awin pour Fnac, Darty, Cdiscount ; Rakuten pour Decathlon ; Effiliation, Kwanko, CJ, TradeDoubler). Pour chaque programme accepté, colle l'adresse de son flux produits dans `url` et passe `enabled` à `true`. Sur Awin, coche les colonnes `merchant_deep_link` (pour la vérification) et `merchant_image_url` (pour la photo). **Sans au moins un flux produits, la veille ne publie rien.**
11. **Mentions légales** : remplis les champs en jaune de `docs/mentions-legales.html` et l'adresse de contact de `docs/confidentialite.html`. C'est obligatoire avant la mise en ligne.
12. **Google Search Console** : ajoute le site et envoie `sitemap.xml` pour qu'il soit indexé rapidement. Les fiches d'erreurs et le palmarès y sont listés automatiquement.
13. **Bluesky** (facultatif, gratuit, 5 min) : crée le compte (par exemple `prixbug.bsky.social`), puis Réglages, Confidentialité et sécurité, Mots de passe d'application, Ajouter. Dans les secrets GitHub, ajoute `BSKY_HANDLE` (l'identifiant, sans @) et `BSKY_APP_PASSWORD` (le mot de passe d'application, pas celui du compte).
14. **X** (facultatif) : crée le compte, puis une application sur `developer.x.com`, avec les droits « Read and write ». Génère les clés et ajoute les secrets `X_API_KEY`, `X_API_SECRET`, `X_ACCESS_TOKEN` et `X_ACCESS_SECRET`. L'API de X est passée à un modèle payant à l'usage : vérifie le prix d'un post sur la page tarifs de la documentation X avant d'activer. Pour couper X seulement, mets `"x": false` dans `social` de `config.json`.

Pour tester sans attendre : onglet Actions, puis « Veille PrixBug », puis Run workflow.

## Coûts

| Poste | Coût |
| --- | --- |
| GitHub (veille + site, dépôt public) | 0 € |
| Telegram (bot + chaînes + abonnement Stars) | 0 €, mais Telegram et les stores prélèvent environ 35 % : sur 250 Stars, tu touches environ 3,25 $ |
| Nom de domaine | environ 10 € par an |

Les Stars se retirent via Fragment, en TON, avec un minimum de 1 000 Stars et un délai de 21 jours la première fois. Au-delà d'environ 100 abonnés, passer à Stripe (1,5 % + 0,25 € par paiement en Europe) rapportera plus, mais demande un petit serveur pour gérer les accès.

## Limites à connaître

- **La vérification lit une seule page par alerte.** Certains marchands n'exposent pas leur prix dans leurs données structurées, ou bloquent les robots. Leurs baisses ne sont alors pas publiées, faute de pouvoir les vérifier.
- **La veille ne voit que les marchands dont tu as les flux.** Elle ne couvrira jamais « tous les sites ».
- **Une alerte peut être déjà corrigée quand l'abonné clique.** Les erreurs de prix durent souvent moins d'une heure, et le marchand peut annuler la commande (article 1169 du Code civil).
- **Un nouveau flux demande 3 relevés** (environ 3 h avec `every_min` à 60) avant de pouvoir donner l'alerte, le temps d'établir le prix habituel.
- **Volume.** Environ 10 secondes par million de produits pour l'analyse, plus le téléchargement. Au-delà de quelques millions de produits, GitHub Actions (45 minutes maximum par passage ici) ne suffit plus : il faudra un petit serveur (environ 5 à 10 € par mois).
- **Hors de portée sans scraping** : les enseignes qui ne sont dans aucun réseau d'affiliation, Amazon tant que l'accès à son API n'est pas accordé, et les marchands qui masquent leur prix aux robots.

## Qualité du site

Mesures Lighthouse 13 (10 décembre 2026, sur ordinateur et mobile) : 100 en performance, accessibilité, bonnes pratiques et référencement sur l'accueil, le palmarès et une fiche d'erreur. Les polices sont hébergées sur le site (pas d'appel à Google), aucun cookie ni traceur n'est déposé, et la mise en page a été contrôlée sans débordement de 320 à 1 920 pixels de large.

## Tests

`python3 tests/test_veille.py` (35 tests, lancés aussi avant chaque passage de la veille) vérifie sans connexion réseau : les formats de prix français et anglais, un état abîmé, les liens douteux, les critères, la vérification sur la page du marchand (prix changé, rupture de stock), la photo, le quota gratuit, le marquage « expirée », le masquage sur le site, les liens affiliés, le score de fiabilité, les alertes sur mesure, le parrainage, les flux de chaque format (CSV à point-virgule, XML Google Shopping compressé), les colonnes manquantes, l'historique SQLite l'intervalle de relecture des gros flux, le compteur d'économies et la durée de vie des erreurs, le test de configuration Telegram (jeton refusé, chaîne introuvable, bot non administrateur), les fiches d'erreurs, le palmarès et le sitemap (titres échappés, Premium jamais dévoilée avant 24 h, pages supprimées quand elles sortent de l'archive), la signature OAuth de X (exemple officiel), la publication Bluesky (positions du lien en octets), le non-doublon sur les réseaux et le parrainage « 3 amis ».

# Modèles pour faire connaître PrixBug

Rien ici n'est publié automatiquement. Ce sont des modèles à copier quand une grosse erreur tombe.

## Obtenir les textes d'une erreur en une commande

```
python3 veille.py --kit            # la dernière erreur publiée
python3 veille.py --kit f1a2b3c4   # une erreur précise (id visible dans l'adresse de sa fiche)
```

La commande affiche, prêts à coller : la légende TikTok/Reels, une accroche de vidéo, le titre et le texte Reddit, le titre, le texte et le lien marchand pour Dealabs, et l'adresse de la fiche de l'erreur sur le site.

## TikTok, Reels, Shorts : une vidéo par grosse erreur

**Le visuel.** Sur le site, bouton « Partager » d'une carte, puis « Vidéo ». Le navigateur fabrique une vidéo verticale de 10 secondes : le prix dégringole du prix habituel au prix de l'erreur, avec le logo et la baisse. Bouton « Télécharger ». Chrome récent et Safari donnent un MP4 (accepté partout) ; Firefox donne un WebM (accepté par TikTok, pas par Instagram).

**Quand publier.** Seulement les erreurs à −85 % ou plus, ou les produits très connus (console, iPhone, Dyson, LEGO). Une par jour au maximum : la rareté fait l'intérêt.

**Structure qui marche (15 à 25 s, face caméra ou voix off sur la vidéo) :**

1. 0 à 2 s, l'accroche : « Ce téléviseur OLED est à 129 €. Oui, 129 €. »
2. 2 à 8 s, la preuve : la vidéo PrixBug, ou une capture de la page du marchand.
3. 8 à 15 s, l'explication : « C'est une erreur de prix. Le site s'est trompé de virgule. Ça dure souvent moins d'une heure. »
4. 15 à 20 s, l'honnêteté : « Le marchand peut annuler. Mais parfois, ça passe. »
5. Fin, l'appel : « Je reçois ces alertes gratuitement sur Telegram, lien en bio. »

**Variantes d'accroche :**

- « −92 % chez Decathlon. Ce n'est pas une promo, c'est une erreur. »
- « Ce que j'ai failli acheter à 9,99 € ce matin. »
- « Le palmarès des pires erreurs de prix de la semaine. » (à partir de la page Palmarès)
- « Elle est restée en ligne 47 minutes. » (durée affichée sur la fiche d'une erreur expirée)

**Légende type :**

```
[Produit] à [prix] au lieu de [prix habituel] 😱 −[XX] %
Erreur de prix repérée chez [marchand]. Elle peut disparaître à tout moment.
Alertes gratuites : lien en bio.
#erreurdeprix #bonplan #bonsplans #promo #astuce
```

**Lien en bio :** l'adresse du site, ou directement la chaîne Telegram gratuite.

Mention obligatoire si un lien est affilié : ajoute « lien affilié » dans la légende ou la vidéo.

## Dealabs

Dealabs vit de ses propres posteurs et sanctionne l'autopromotion. La bonne méthode :

- **Poster le bon plan lui-même**, avec le lien direct du marchand (`dealabs_lien` dans `--kit`), pas le lien PrixBug ni un lien affilié.
- Titre : `[Produit] à [prix]`. Le groupe « Erreur de prix » se choisit dans le formulaire.
- Texte : celui de `--kit`. Pas de lien vers PrixBug dans le post.
- Le bénéfice vient indirectement : profil actif et reconnu, que les curieux retrouvent. Le lien du site peut aller dans la description du profil, si les règles du moment le permettent.

Lis les règles de publication de Dealabs avant le premier post : elles changent.

## Reddit

Les communautés interdisent presque toutes l'autopromotion répétée. Règle simple : au moins 9 contributions utiles pour 1 lien vers ton site, et jamais le même lien posté partout le même jour.

**Post type (bon plan) :**

```
Titre : [Erreur de prix] [Produit] à [prix] au lieu de [prix habituel] (−XX %) chez [marchand]

Repérée le [date], prix vérifié sur la page du marchand au moment de l'alerte.
Comme toute erreur de prix, le marchand peut annuler (art. 1169 du Code civil) : payez par carte, gardez une capture.

Détails et historique : [adresse de la fiche]
```

**Post type (récit, mieux accueilli) :** « J'ai codé un robot qui repère les erreurs de prix en France : voici les 10 plus folles de l'année ». Raconter la méthode (prix médian, vérification sur la page), montrer le palmarès, répondre aux commentaires. Le lien vient à la fin, ou en commentaire si on le demande.

Avant de poster dans une communauté, lis sa barre latérale : certaines interdisent les liens affiliés ou les bons plans. Les adresses des fiches PrixBug ne contiennent pas de lien affilié, mais le bouton « Voir l'offre » peut en être un : dis-le.

## X et Bluesky

Pas besoin de modèle : la veille publie seule chaque erreur gratuite dès que les secrets sont en place (voir LISEZMOI.md à la racine). Les erreurs Premium n'y vont jamais, pour garder l'intérêt de l'abonnement.

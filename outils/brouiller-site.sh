#!/usr/bin/env bash
# Prépare la version publiée du site : copie docs/ dans un dossier de sortie,
# puis compresse et brouille le code (HTML, CSS et JavaScript) pour le rendre
# très difficile à lire et à réutiliser. Les fichiers de docs/ ne sont pas modifiés.
# Usage : outils/brouiller-site.sh [dossier de sortie, par défaut _site]
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-_site}"
TERSER="npx --yes terser@5.51.4"
HTMLMIN="npx --yes html-minifier-terser@7.2.0"

rm -rf "$OUT"
cp -R docs "$OUT"

# JavaScript : suppression des commentaires et des espaces, noms de variables remplacés.
find "$OUT" -name '*.js' -print0 | while IFS= read -r -d '' f; do
  $TERSER "$f" --compress passes=2 --mangle --format comments=false --output "$f.tmp"
  mv "$f.tmp" "$f"
done

# HTML (avec le CSS et le JavaScript intégrés aux pages).
find "$OUT" -name '*.html' -print0 | while IFS= read -r -d '' f; do
  $HTMLMIN "$f" --collapse-whitespace --conservative-collapse --remove-comments \
    --minify-css true --minify-js '{"mangle":true,"format":{"comments":false}}' \
    --output "$f.tmp"
  mv "$f.tmp" "$f"
done

echo "Site brouillé prêt dans $OUT"

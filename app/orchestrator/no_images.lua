-- Aucune image en v1 : chaque image est remplacée par son texte alternatif, aucun fichier ni URL lus.
-- Aucun contenu brut (HTML, LaTeX, Typst, attribut brut) : il est retiré avant l'écriture.
function Image(img)
  return img.caption
end

function RawBlock()
  return {}
end

function RawInline()
  return {}
end

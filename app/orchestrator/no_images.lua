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

-- Aucune métadonnée : le front matter (`template`, `margin`, `mainfont`…) finirait dans le gabarit
-- Typst en contexte de code, ce qui permettrait d'importer un fichier écrit par l'agent.
function Meta()
  return pandoc.Meta({})
end

-- Largeurs de colonnes proportionnelles au texte le plus long de chaque colonne : pandoc tire sinon
-- des largeurs égales des tirets de la ligne de séparation, ce qui donne autant de place à une
-- colonne de numéros qu'à une colonne de texte.
local function longest_cells(tbl, count)
  local longest = {}
  for i = 1, count do
    longest[i] = 1
  end
  local function scan(rows)
    for _, row in ipairs(rows) do
      for i, cell in ipairs(row.cells) do
        if longest[i] then
          longest[i] = math.max(longest[i], utf8.len(pandoc.utils.stringify(cell.contents)) or 1)
        end
      end
    end
  end
  scan(tbl.head.rows)
  for _, body in ipairs(tbl.bodies) do
    scan(body.body)
  end
  return longest
end

function Table(tbl)
  local count = #tbl.colspecs
  local longest = longest_cells(tbl, count)
  local total = 0
  for _, n in ipairs(longest) do
    total = total + n
  end
  for i, spec in ipairs(tbl.colspecs) do
    spec[2] = longest[i] / total
  end
  return tbl
end

-- Pour Typst seulement : un tableau pandoc devient une `figure`, non sécable par défaut, donc un
-- long tableau déborde de la page. Ce bloc est constant (aucun texte de l'agent) et ajouté par un
-- second filtre, après la suppression des blocs bruts de l'agent.
local function allow_table_breaks(doc)
  if FORMAT == "typst" then
    table.insert(doc.blocks, 1, pandoc.RawBlock("typst", "#show figure.where(kind: table): set block(breakable: true)"))
  end
  return doc
end

return {
  { Image = Image, RawBlock = RawBlock, RawInline = RawInline, Meta = Meta, Table = Table },
  { Pandoc = allow_table_breaks },
}

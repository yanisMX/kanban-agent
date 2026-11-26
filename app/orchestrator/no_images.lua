-- Aucune image de l'agent : chaque image est remplacée par son texte alternatif, aucun fichier ni URL
-- lus. Seules passent les images dessinées par le serveur pour cette conversion : la liste exacte de
-- leurs chemins vient de `KANBAN_IMAGES` (séparés par `:`), sans aucune normalisation du chemin.
-- Aucun contenu brut (HTML, LaTeX, Typst, attribut brut) : il est retiré avant l'écriture.
local admitted = {}
for path in (os.getenv("KANBAN_IMAGES") or ""):gmatch("[^:]+") do
  admitted[path] = true
end

function Image(img)
  if not admitted[img.src] then
    return img.caption
  end
  if FORMAT == "docx" then
    local file = io.open(img.src, "rb")
    if file == nil then
      return img.caption
    end
    local content = file:read("a")
    file:close()
    pandoc.mediabag.insert(img.src, "image/png", content)
  end
  -- Aucun attribut : un attribut `typst:*` serait du code évalué.
  return pandoc.Image(img.caption, img.src)
end

function RawBlock()
  return {}
end

function RawInline()
  return {}
end

-- Les attributs `typst:*` (et `tex:`, `latex:`, `html:`) sont recopiés tels quels par l'écrivain Typst
-- en code évalué (`fill: read(...)`) : ils sont du contenu brut déguisé, retirés de chaque élément.
local function clean_attr(element)
  local attr = element.attr
  if attr == nil then
    return nil
  end
  local kept, changed = {}, false
  for key, value in pairs(attr.attributes) do
    if key:match("^typst:") or key:match("^tex:") or key:match("^latex:") or key:match("^html:") then
      changed = true
    else
      kept[#kept + 1] = { key, value }
    end
  end
  if not changed then
    return nil
  end
  element.attr = pandoc.Attr(attr.identifier, attr.classes, kept)
  return element
end

-- Aucune métadonnée : le front matter (`template`, `margin`, `mainfont`…) finirait dans le gabarit
-- Typst en contexte de code, ce qui permettrait d'importer un fichier écrit par l'agent.
function Meta()
  return pandoc.Meta({})
end

-- Largeurs de colonnes proportionnelles au texte le plus long de chaque colonne : pandoc tire sinon
-- des largeurs égales des tirets de la ligne de séparation, ce qui donne autant de place à une
-- colonne de numéros qu'à une colonne de texte. Chaque colonne garde un plancher : son mot le plus
-- long (en-tête compris) doit tenir, sinon une colonne courte est écrasée par une colonne de texte.
local function measure(tbl, count)
  local longest, word = {}, {}
  for i = 1, count do
    longest[i] = 1
    word[i] = 1
  end
  local function scan(rows)
    for _, row in ipairs(rows) do
      local column = 1
      for _, cell in ipairs(row.cells) do
        local text = pandoc.utils.stringify(cell.contents)
        if column <= count then
          longest[column] = math.max(longest[column], utf8.len(text) or 1)
          for piece in text:gmatch("%S+") do
            word[column] = math.max(word[column], utf8.len(piece) or 1)
          end
        end
        column = column + (cell.col_span or 1)
      end
    end
  end
  scan(tbl.head.rows)
  for _, body in ipairs(tbl.bodies) do
    scan(body.body)
  end
  return longest, word
end

function Table(tbl)
  clean_attr(tbl)
  local count = #tbl.colspecs
  local longest, word = measure(tbl, count)
  local total, word_total = 0, 0
  for i = 1, count do
    total = total + longest[i]
    word_total = word_total + word[i] + 2
  end
  local widths, sum = {}, 0
  for i = 1, count do
    widths[i] = math.max(longest[i] / total, 0.9 * (word[i] + 2) / word_total)
    sum = sum + widths[i]
  end
  for i, spec in ipairs(tbl.colspecs) do
    spec[2] = widths[i] / sum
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
  {
    Image = Image,
    RawBlock = RawBlock,
    RawInline = RawInline,
    Meta = Meta,
    Table = Table,
    Div = clean_attr,
    Span = clean_attr,
    Figure = clean_attr,
    Header = clean_attr,
    Code = clean_attr,
    CodeBlock = clean_attr,
    Link = clean_attr,
    Cell = clean_attr,
    Row = clean_attr,
    TableHead = clean_attr,
    TableFoot = clean_attr,
  },
  { Pandoc = allow_table_breaks },
}

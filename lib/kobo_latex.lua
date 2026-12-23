-- Pandoc Lua filter for Kobo Libra B&W LaTeX -> Typst conversion.
-- Built into Pandoc 3.x (zero extra dependencies).

local function plain_text(inlines)
  return pandoc.utils.stringify(inlines)
end

local function is_typst_format()
  return FORMAT:match("typst") ~= nil
end

function Link(el)
  if not is_typst_format() then
    return nil
  end
  local target = el.target or ""
  if target:sub(1, 1) ~= "#" then
    return nil
  end
  local lbl = target:sub(2)
  if lbl == "" then
    return nil
  end
  -- Rewrite bracketed raw-label placeholders emitted by Pandoc when hyperref is loaded
  -- (e.g. \eqref{eq:foo} -> #link(<eq:foo>)[\[eq:foo\]]).
  local text = plain_text(el.content):gsub("^%s+", ""):gsub("%s+$", "")
  if text == "[" .. lbl .. "]" or text == lbl then
    -- Always emit bare @lbl (never (@lbl)): _normalize_latex_crossrefs already converts
    -- \eqref{x} -> (\ref{x}) and papers using (\ref{eq:x}) already supply parentheses.
    return pandoc.RawInline("typst", "@" .. lbl)
  end
  return nil
end

function Div(el)
  if el.classes:includes("keywords") or el.classes:includes("IEEEkeywords") then
    local first = el.content[1]
    if first and (first.t == "Para" or first.t == "Plain") then
      local txt = plain_text(first.content)
      if not txt:match("^%s*[Kk]eywords") and not txt:match("^%s*Index%s+Terms") then
        local prefix = { pandoc.Strong({ pandoc.Str("Keywords:") }), pandoc.Space() }
        for i = #prefix, 1, -1 do
          table.insert(first.content, 1, prefix[i])
        end
      end
    end
    return el
  end
  return nil
end

local DROPPED_LATEX_CMDS = {
  "^\\IEEEoverridecommandlockouts%s*$",
  "^\\allowdisplaybreaks%s*(%b[])?%s*$",
  "^\\raggedbottom%s*$",
  "^\\typeout%b{}%s*$",
  "^\\vspace%*?%b{}%s*$",
}

local function should_drop_raw_latex(raw_text)
  local trimmed = raw_text:gsub("^%s+", ""):gsub("%s+$", "")
  for _, pat in ipairs(DROPPED_LATEX_CMDS) do
    if trimmed:match(pat) then
      return true
    end
  end
  return false
end

function RawInline(el)
  if el.format == "tex" or el.format == "latex" then
    if should_drop_raw_latex(el.text) then
      return {}
    end
  end
  return nil
end

function RawBlock(el)
  if el.format == "tex" or el.format == "latex" then
    if should_drop_raw_latex(el.text) then
      return {}
    end
  end
  return nil
end

-- pandoc-Filter: Tabellenspalten ohne explizite Ausrichtung linksbündig setzen.
-- Ohne diesen Filter erben Zellen (align: auto) die Zentrierung des figure-Wrappers.
function Table(t)
  for _, colspec in ipairs(t.colspecs) do
    if colspec[1] == "AlignDefault" then
      colspec[1] = "AlignLeft"
    end
  end
  return t
end

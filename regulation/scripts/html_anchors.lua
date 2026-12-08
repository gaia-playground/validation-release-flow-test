-- Row anchors `<a id="X"></a>` of the rendered Markdown become labelled spans,
-- so same-document links `#X` resolve in typst.
function RawInline(el)
  if el.format ~= "html" then
    return nil
  end
  local id = el.text:match('^<a id="([^"]+)">$')
  if id then
    return pandoc.Span({}, { id = id })
  end
  if el.text == "</a>" then
    return {}
  end
end

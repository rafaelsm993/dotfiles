local function luminance(color)
  local r, g, b = color:match '^#(%x%x)(%x%x)(%x%x)$'
  local function linear(hex)
    local n = tonumber(hex, 16) / 255
    return n <= 0.04045 and n / 12.92 or ((n + 0.055) / 1.055) ^ 2.4
  end
  return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)
end

local function contrast(fg, bg)
  local a, b = luminance(fg), luminance(bg)
  return (math.max(a, b) + 0.05) / (math.min(a, b) + 0.05)
end

local function contrast_text(bg) return contrast('#000000', bg) >= contrast('#ffffff', bg) and '#000000' or '#ffffff' end

local function readable(fg, bg) return contrast(fg, bg) >= 4.5 and fg or contrast_text(bg) end

local function apply_reading_highlights(hl, c, palette)
  local blend = require('tokyonight.util').blend
  local surface = c.bg
  local target = contrast_text(surface)
  local cursor = hl.CursorLine.bg
  if palette then
    cursor = blend(palette.primary, 0.18, surface)
    if contrast(cursor, surface) < 1.1 then cursor = blend(target, 0.12, surface) end
  end
  -- Keep the cursor line on the same side of the contrast threshold so
  -- comments can use one readable foreground on and off the cursor line.
  if contrast(target, cursor) < 4.5 then cursor = blend(target == '#ffffff' and '#000000' or '#ffffff', 0.18, surface) end
  hl.CursorLine.bg = cursor

  local function legible(color)
    for step = 0, 19 do
      local fg = blend(target, step / 20, color)
      if contrast(fg, surface) >= 4.5 and contrast(fg, cursor) >= 4.5 then return fg end
    end
    return target
  end

  hl.Comment.fg = legible(palette and palette.secondary or hl.Comment.fg)
  local gutter = legible(palette and blend(c.fg, 0.45, surface) or hl.LineNr.fg)
  for _, name in ipairs { 'LineNr', 'LineNrAbove', 'LineNrBelow' } do
    hl[name].fg = gutter
  end
  hl.CursorLineNr.fg = legible(palette and palette.primary or hl.CursorLineNr.fg)
end
return { luminance = luminance, readable = readable, apply = apply_reading_highlights }

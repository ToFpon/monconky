require 'cairo'
pcall(require, 'cairo_xlib')

anneaux = {
  { valeur = '${cpu}',          x = 42,  y = 46, rayon = 32, epaisseur = 7, rail = 0x333333, couleur = 0x7BF149 },
  { valeur = '${memperc}',      x = 125, y = 46, rayon = 32, epaisseur = 7, rail = 0x333333, couleur = 0x7BF149 },
  { valeur = '${fs_used_perc /}', x = 208, y = 46, rayon = 32, epaisseur = 7, rail = 0x333333, couleur = 0x7BF149 },
}
alerte = 0xFF0000

local function couleur(cr, c, a)
  cairo_set_source_rgba(cr, math.floor(c / 65536) % 256 / 255, math.floor(c / 256) % 256 / 255, c % 256 / 255, a)
end

function conky_anneaux()
  if conky_window == nil then return end
  local cs = cairo_xlib_surface_create(conky_window.display, conky_window.drawable, conky_window.visual,
    conky_window.width, conky_window.height)
  local cr = cairo_create(cs)
  cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND)
  for _, a in ipairs(anneaux) do
    local v = tonumber(conky_parse(a.valeur)) or 0
    local debut, fin = math.rad(130), math.rad(410)
    cairo_set_line_width(cr, a.epaisseur)
    couleur(cr, a.rail, 0.5)
    cairo_new_path(cr)
    cairo_arc(cr, a.x, a.y, a.rayon, debut, fin)
    cairo_stroke(cr)
    couleur(cr, v >= 90 and alerte or a.couleur, 1)
    cairo_arc(cr, a.x, a.y, a.rayon, debut, debut + (fin - debut) * math.max(v, 1) / 100)
    cairo_stroke(cr)
    cairo_select_font_face(cr, 'Sans', CAIRO_FONT_SLANT_NORMAL, CAIRO_FONT_WEIGHT_BOLD)
    cairo_set_font_size(cr, 14)
    cairo_set_source_rgba(cr, 1, 1, 1, 1)
    local t = string.format('%d%%', v)
    local e = cairo_text_extents_t:create()
    cairo_text_extents(cr, t, e)
    cairo_move_to(cr, a.x - e.width / 2 - e.x_bearing, a.y + 5)
    cairo_show_text(cr, t)
  end
  cairo_destroy(cr)
  cairo_surface_destroy(cs)
end

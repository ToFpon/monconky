-- Moteur de dessin de Monconky. Une table par calque, du fond au premier plan.
require "cairo"
pcall(require, "cairo_xlib")
local pi, min, max = math.pi, math.min, math.max
local tau = 2*pi
local history, pictures = {}, {}

local function rgba(code, alpha)
    return math.floor(code/65536)%256/255, math.floor(code/256)%256/255, code%256/255, alpha
end

local function rect(cr,w,h,r)
    r = min(w/2,h/2,r)
    if r <= 0 then cairo_rectangle(cr,0,0,w,h) return end
    cairo_new_sub_path(cr)
    cairo_arc(cr,w-r,r,r,-pi/2,0)
    cairo_arc(cr,w-r,h-r,r,0,pi/2)
    cairo_arc(cr,r,h-r,r,pi/2,pi)
    cairo_arc(cr,r,r,r,pi,pi*1.5)
    cairo_close_path(cr)
end

local function draw(cr,o,i)
    local k,w,h,a,s = o.kind,o.w,o.h,o.opacity/100,o.stroke
    cairo_translate(cr,o.x+w/2,o.y+h/2)
    cairo_rotate(cr,math.rad(o.rotation))
    cairo_translate(cr,-w/2,-h/2)
    cairo_new_path(cr)
    cairo_set_line_cap(cr,CAIRO_LINE_CAP_ROUND)
    cairo_set_line_join(cr,CAIRO_LINE_JOIN_ROUND)
    cairo_set_line_width(cr,s)
    local v, color = 0, o.color
    local n=0
    if k=="ring" or k=="bar" or k=="plot" or k=="dial" then
        local val = conky_parse(o.value):match("%-?%d+[.,]?%d*") or "0"
        n = tonumber((val:gsub(",","."))) or 0
        v = min(1,max(0,n/o.maximum))
        if o.threshold and v*100>=o.alarm then color=o.alert end
    end
    local function brush()
        if o.gradient and color==o.color then
            local g=cairo_pattern_create_linear(0,0,w,h)
            cairo_pattern_add_color_stop_rgba(g,0,rgba(color,a))
            cairo_pattern_add_color_stop_rgba(g,1,rgba(o.second,a))
            cairo_set_source(cr,g)
            cairo_pattern_destroy(g)
        else
            cairo_set_source_rgba(cr,rgba(color,a))
        end
    end
    brush()
    if k=="text" then
        cairo_rectangle(cr,0,0,w,h)
        cairo_clip(cr)
        cairo_select_font_face(cr,o.font,CAIRO_FONT_SLANT_NORMAL,o.bold and CAIRO_FONT_WEIGHT_BOLD or CAIRO_FONT_WEIGHT_NORMAL)
        cairo_set_font_size(cr,o.size)
        local text = conky_parse(o.text)
        local e=cairo_text_extents_t:create()
        cairo_text_extents(cr,text,e)
        local offset=(w-e.width)*(o.align=="center" and 0.5 or o.align=="right" and 1 or 0)
        cairo_move_to(cr,offset-e.x_bearing,(h-e.height)/2-e.y_bearing)
        cairo_show_text(cr,text)
    elseif k=="image" then
        local im=pictures[i]
        if not im then im=cairo_image_surface_create_from_png(o.file) pictures[i]=im end
        local iw,ih=cairo_image_surface_get_width(im),cairo_image_surface_get_height(im)
        if iw>0 and ih>0 then
            cairo_scale(cr,w/iw,h/ih)
            cairo_set_source_surface(cr,im,0,0)
            cairo_paint_with_alpha(cr,a)
        end
    elseif k=="dial" then
        local r = min(w,h)/2
        local angle,span = math.rad(o.start-90),math.rad(o.sweep)
        local arc=span>=0 and cairo_arc or cairo_arc_negative
        cairo_set_line_cap(cr,o.rounded and CAIRO_LINE_CAP_ROUND or CAIRO_LINE_CAP_BUTT)
        cairo_set_source_rgba(cr,rgba(o.rail,o.back/100))
        arc(cr,w/2,h/2,r,angle,angle+span)
        cairo_stroke(cr)
        if o.value:find("battery_percent",1,true) then
            if n<=o.critical then color=o.alert
            elseif n<=o.reserve then color=o.mid_color
            elseif n<o.enough then color=o.low_color end
        else
            if n>=o.high then color=o.alert
            elseif n>=o.mid then color=o.mid_color
            elseif n>=o.low then color=o.low_color end
        end
        cairo_set_source_rgba(cr,rgba(color,a))
        if v>0 then
            arc(cr,w/2,h/2,r,angle,angle+span*v)
            cairo_stroke(cr)
        end
        cairo_select_font_face(cr,o.font,CAIRO_FONT_SLANT_NORMAL,CAIRO_FONT_WEIGHT_BOLD)
        cairo_set_source_rgba(cr,1,1,1,1)
        local function center(text,y,size)
            cairo_set_font_size(cr,size)
            local e=cairo_text_extents_t:create()
            cairo_text_extents(cr,text,e)
            cairo_move_to(cr,(w-e.width)/2-e.x_bearing,y-e.height/2-e.y_bearing)
            cairo_show_text(cr,text)
        end
        center(o.value=="" and "—" or string.format("%.0f",n)..o.unit,h/2,o.size)
        center(o.caption,h/2+r-4,max(9,o.size-1))
    elseif k=="ring" or k=="arc" then
        local start,span=math.rad(o.start),math.rad(o.sweep)
        local arc=span>=0 and cairo_arc or cairo_arc_negative
        local function segment(f)
            arc(cr,w/2,h/2,max(.5,(min(w,h)-s)/2),start,start+span*f)
            cairo_stroke(cr)
        end
        if k=="ring" then
            cairo_set_source_rgba(cr,rgba(o.rail,a))
            segment(1)
            brush()
            if v>0 then segment(v) end
        else segment(1) end
    elseif k=="bar" then
        cairo_set_source_rgba(cr,rgba(o.rail,a))
        rect(cr,w,h,o.radius)
        cairo_fill(cr)
        brush()
        if v>0 then rect(cr,w*v,h,o.radius) cairo_fill(cr) end
    elseif k=="plot" then
        local series=history[i] or {v}
        history[i]=series
        table.insert(series,v)
        if #series>120 then table.remove(series,1) end
        for j,f in ipairs(series) do
            cairo_line_to(cr,(j-1)*w/(#series-1),(h-min(h,s))*(1-f)+min(h,s)/2)
        end
        cairo_stroke_preserve(cr)
        cairo_line_to(cr,w,h)
        cairo_line_to(cr,0,h)
        cairo_set_source_rgba(cr,rgba(color,a*.18))
        cairo_fill(cr)
    elseif k=="clock" then
        cairo_translate(cr,w/2,h/2)
        local r=min(w,h)/2
        for j=1,60 do
            cairo_rotate(cr,tau/60)
            cairo_set_source_rgba(cr,rgba(color,a*(j%5==0 and 1 or .35)))
            cairo_set_line_width(cr,j%5==0 and 2 or 1)
            cairo_move_to(cr,0,r-2)
            cairo_line_to(cr,0,r*(j%5==0 and .88 or .95))
            cairo_stroke(cr)
        end
        local t=os.date("*t")
        for j,f in ipairs({(t.hour+t.min/60)/12,t.min/60,t.sec/60}) do
            cairo_set_source_rgba(cr,rgba(j==1 and color or o.second,a))
            cairo_set_line_width(cr,j<3 and s or 1.5)
            local angle=f*tau-pi/2
            local length=r*(.32+j*.16)
            cairo_move_to(cr,0,0)
            cairo_line_to(cr,length*math.cos(angle),length*math.sin(angle))
            cairo_stroke(cr)
        end
        cairo_arc(cr,0,0,s,0,tau)
        cairo_fill(cr)
    elseif k=="line" then
        cairo_move_to(cr,0,h/2)
        cairo_line_to(cr,w,h/2)
        cairo_stroke(cr)
    else
        if k=="rect" then rect(cr,w,h,o.radius)
        elseif k=="ellipse" then
            cairo_save(cr)
            cairo_scale(cr,w/2,h/2)
            cairo_arc(cr,1,1,1,0,tau)
            cairo_restore(cr)
        elseif k=="path" then
            local pts,n=o.points,#o.points
            local function point(j)
                if o.filled then return pts[(j-1)%n+1] end
                return pts[max(1,min(n,j))]
            end
            cairo_move_to(cr,pts[1][1]*w,pts[1][2]*h)
            for j=1,(o.filled and n or n-1) do
                local b,d=point(j),point(j+1)
                if o.smooth then
                    local prev,nxt=point(j-1),point(j+2)
                    cairo_curve_to(cr,(b[1]+(d[1]-prev[1])/6)*w,(b[2]+(d[2]-prev[2])/6)*h,
                        (d[1]-(nxt[1]-b[1])/6)*w,(d[2]-(nxt[2]-b[2])/6)*h,d[1]*w,d[2]*h)
                else cairo_line_to(cr,d[1]*w,d[2]*h) end
            end
        else
            local n=o.sides*(k=="star" and 2 or 1)
            for j=0,n-1 do
                local r=(k=="star" and j%2==1) and .22 or .5
                cairo_line_to(cr,(.5+r*math.sin(tau*j/n))*w,(.5-r*math.cos(tau*j/n))*h)
            end
        end
        if k~="path" or o.filled then cairo_close_path(cr) end
        if o.filled then cairo_fill(cr) else cairo_stroke(cr) end
    end
end

function conky_monconky_atelier()
    if not conky_window then return end
    local w=conky_window
    local surface=cairo_xlib_surface_create(w.display,w.drawable,w.visual,w.width,w.height)
    local cr=cairo_create(surface)
    for i,o in ipairs(calques) do
        cairo_save(cr)
        local ok,err=pcall(draw,cr,o,i)
        cairo_restore(cr)
        if not ok then print("Monconky",i,err) end
    end
    cairo_destroy(cr)
    cairo_surface_destroy(surface)
end

-- Complément au moteur de dessin. Les longueurs cumulées sont calculées une fois à l'export.
local function locate(pts,t)
    local lo,hi = 1,#pts
    while hi-lo>1 do
        local mid=math.floor((hi+lo)/2)
        if pts[mid][3]<t then lo=mid else hi=mid end
    end
    local p,q=pts[lo],pts[hi]
    local dx,dy=q[1]-p[1],q[2]-p[2]
    local size=math.sqrt(dx*dx+dy*dy)
    if size==0 then size=1 end
    local f=(t-p[3])/max(1e-12,q[3]-p[3])
    return p[1]+dx*f,p[2]+dy*f,dy/size,-dx/size
end

local function reactive(cr,o,index)
    local w,h,s,n,amp,light=o.w,o.h,o.stroke,o.steps,o.amplitude,o.glow
    local pts,effect,alpha=o.track,o.effect,o.opacity/100
    local raw=conky_parse(o.value):match("%-?%d+[.,]?%d*") or "0"
    local f=min(1,max(0,((tonumber((raw:gsub(",","."))) or 0)-o.minimum)/(o.maximum-o.minimum)))
    if o.reverse then f=1-f end
    local color=o.threshold and f*100>=o.alarm and o.alert or o.color
    local other=o.gradient and color==o.color and o.second or color
    local r,g,b=rgba(color,1)
    local R,G,B=rgba(other,1)

    cairo_translate(cr,o.x+w/2,o.y+h/2)
    cairo_rotate(cr,math.rad(o.rotation))
    cairo_translate(cr,-w/2,-h/2)
    cairo_new_path(cr)
    cairo_set_line_cap(cr,CAIRO_LINE_CAP_ROUND)
    cairo_set_line_join(cr,CAIRO_LINE_JOIN_ROUND)
    cairo_set_line_width(cr,s)
    local function mix(t,opacity)
        cairo_set_source_rgba(cr,r+t*(R-r),g+t*(G-g),b+t*(B-b),(opacity or 1)*alpha)
    end
    local function brush(opacity)
        local gradient=cairo_pattern_create_linear(0,0,w,h)
        local a=alpha*(opacity or 1)
        cairo_pattern_add_color_stop_rgba(gradient,0,r,g,b,a)
        cairo_pattern_add_color_stop_rgba(gradient,1,R,G,B,a)
        cairo_set_source(cr,gradient)
        cairo_pattern_destroy(gradient)
    end
    local function rail()
        cairo_set_source_rgba(cr,rgba(o.rail,alpha*o.back/100))
    end
    local function line(limit)
        cairo_move_to(cr,pts[1][1],pts[1][2])
        for i=2,#pts do
            local pt=pts[i]
            if limit and pt[3]>limit then
                local x,y=locate(pts,limit)
                cairo_line_to(cr,x,y)
                break
            end
            cairo_line_to(cr,pt[1],pt[2])
        end
    end
    if effect=="orbit" or effect=="trace" then
        line()
        rail()
        cairo_stroke(cr)
        if effect=="trace" and f>0 then
            line(f)
            if light>0 then
                for _,glow in ipairs({{2,.06},{1.2,.1},{.5,.2}}) do
                    brush(glow[2])
                    cairo_set_line_width(cr,s+glow[1]*light)
                    cairo_stroke_preserve(cr)
                end
            end
            brush()
            cairo_set_line_width(cr,s)
            cairo_stroke(cr)
        end
        local x,y=locate(pts,f)
        local radius=amp/2
        if light>0 then
            local aura=cairo_pattern_create_radial(x,y,0,x,y,2*light+radius)
            for i=0,1 do
                cairo_pattern_add_color_stop_rgba(aura,i,r+f*(R-r),g+f*(G-g),b+f*(B-b),alpha*(1-i)*.95)
            end
            cairo_set_source(cr,aura)
            cairo_pattern_destroy(aura)
            cairo_arc(cr,x,y,2*light+radius,0,tau)
            cairo_fill(cr)
        end
        if radius>0 then
            mix(f)
            cairo_arc(cr,x,y,radius,0,tau)
            cairo_fill(cr)
            cairo_set_source_rgba(cr,1,1,1,alpha)
            cairo_arc(cr,x,y,radius*.54,0,tau)
            cairo_fill(cr)
        end
    elseif effect=="ticks" or effect=="wave" then
        local wave=effect=="wave"
        local series=history[index] or {}
        if wave then
            history[index]=series
            table.insert(series,f)
            if #series>n then table.remove(series,1) end
        end
        for i=1,n do
            local t=(i-.5)/n
            local x,y,nx,ny=locate(pts,t)
            local length,active=amp,t<=f
            if wave then
                local j=i-n+#series
                active=j>0
                length=active and amp*max(.02,series[j]) or 1
            end
            if active then mix(t) else rail() end
            cairo_move_to(cr,x-nx*length/2,y-ny*length/2)
            cairo_line_to(cr,x+nx*length/2,y+ny*length/2)
            cairo_stroke(cr)
        end
    elseif effect=="water" then
        line()
        cairo_close_path(cr)
        rail()
        cairo_fill_preserve(cr)
        cairo_clip(cr)
        local phase=(tonumber(conky_parse("${updates}")) or 0)*.58+f*tau
        for j=0,1 do
            cairo_move_to(cr,0,h+1)
            for i=0,80 do
                local t=i/80
                local y=h*(1-f)+min(f*6,(1-f)*6,1)*amp*math.sin(t*tau*1.35+phase*(j==1 and 1 or -1)+j)
                cairo_line_to(cr,w*t,y)
            end
            cairo_line_to(cr,w,h+1)
            if j==1 then brush() else mix(1,.5) end
            cairo_fill(cr)
        end
    elseif effect=="bloom" then
        local radius=min(w,h)/2
        for i=0,n-1 do
            local t=i/n
            cairo_save(cr)
            cairo_translate(cr,w/2,h/2)
            cairo_rotate(cr,tau*t)
            cairo_translate(cr,0,-radius*.34)
            cairo_rotate(cr,math.rad(o.twist)*(1-f))
            cairo_scale(cr,radius*(.03+amp/100)*(.6+.4*f)/w,radius*(.20+.44*f)/h)
            cairo_translate(cr,-w/2,-h)
            line()
            cairo_restore(cr)
            mix(.5-.5*math.cos(tau*t))
            if o.filled then cairo_fill(cr) else cairo_stroke(cr) end
        end
    end
end

-- Le hook de dessin garde la référence locale à draw. Les autres calques restent inchangés.
local standard=draw
draw=function(cr,o,i)
    if o.track then reactive(cr,o,i) else standard(cr,o,i) end
end

' Reef Tank scene. Everything it shows is listed in pkg:/data/tank.json,
' which art/make_photo.py writes. tools/photo_still.py stacks the same layers on a computer.
'
' The reef is about twice the screen's width. Each layer sits in its own group, and one shared
' animation pans every group slowly to the far end of the reef and back, each by its own
' parallax factor (pf): the front corals slide past faster than the reef, far fish slower.

sub init()
    m.cfg = ParseJson(ReadAsciiFile("pkg:/data/tank.json"))
    m.top.backgroundColor = "0x062448FF"
    m.top.backgroundURI = ""
    m.tank = m.top.findNode("tank")
    m.night = m.top.findNode("night")
    m.rays = invalid
    m.fish = []
    m.byAnim = {}
    m.pans = []
    m.tick = 0
    m.uid = 0
    m.level = lightLevel()
    m.swayAnims = {}
    m.swarms = {}

    for each layer in m.cfg.layers
        addLayer(layer, container(layer))
    end for
    for each sk in m.swayAnims                   ' every piece is built before any sways, so pieces
        m.swayAnims[sk].control = "start"        ' that share a loop start it together
    end for
    startPan()
    startDrift()
    applyLevel()

    ' tail flicks: one shared clock, each fish flips its frame every few ticks
    m.flapTimer = m.top.createChild("Timer")
    m.flapTimer.duration = m.cfg.flap_tick
    m.flapTimer.repeat = true
    m.flapTimer.observeField("fire", "onFlap")
    m.flapTimer.control = "start"

    ' lights: check the clock every 20 seconds
    m.lightTimer = m.top.createChild("Timer")
    m.lightTimer.duration = 20
    m.lightTimer.repeat = true
    m.lightTimer.observeField("fire", "onLight")
    m.lightTimer.control = "start"

    for each f in m.fish
        startFish(f, true)
    end for
end sub

function newId(prefix as String) as String
    m.uid = m.uid + 1
    return prefix + m.uid.ToStr()
end function

function rr(r as Object) as Float
    return r[0] + Rnd(0) * (r[1] - r[0])
end function

' ------------------------------------------------------------ layers

' one group per layer, in order, so later layers draw in front; panned if the layer has a pf
function container(layer as Object) as Object
    g = m.tank.createChild("Group")
    g.id = newId("layer")
    if layer.pf <> invalid and layer.pf > 0 then m.pans.Push({node: g, pf: layer.pf})
    return g
end function

sub addLayer(layer as Object, c as Object)
    t = layer.type
    if t = "image"
        for each it in layer.items
            p = c.createChild("Poster")
            p.uri = it.uri
            p.translation = [it.x, it.y]
            p.width = it.w
            p.height = it.h
        end for
    else if t = "fish"
        for each spec in m.cfg.fish
            if spec.group = layer.group then addFish(spec, c)
        end for
    else if t = "sway"
        addSway(layer, c)
    else if t = "slide"
        addSlide(layer, c)
    else if t = "snow"
        addSnow(layer, c)
    else if t = "rays"
        m.rays = c
        for each r in layer.items
            addRay(r)
        end for
    end if
end sub

' the slow pan: out to the far end of the reef and back once per period, easing at both ends
' (keys follow a cosine, close enough together that linear steps between them look smooth)
sub startPan()
    if m.pans.Count() = 0 or m.cfg.pan = invalid then return
    pn = m.cfg.pan
    a = m.top.createChild("Animation")
    a.repeat = true
    a.easeFunction = "linear"
    a.duration = pn.period
    n = pn.keys
    for each pg in m.pans
        vi = a.createChild("Vector2DFieldInterpolator")
        vi.fieldToInterp = pg.node.id + ".translation"
        keys = []
        vals = []
        for k = 0 to n
            keys.Push(k / n)
            vals.Push([-pn.dist * pg.pf * 0.5 * (1 - Cos(6.2832 * k / n)), 0])
        end for
        vi.key = keys
        vi.keyValue = vals
    end for
    a.control = "start"
end sub

' a sheet of identical tiles sliding sideways by one tile per period, so it repeats seamlessly
' (the light ripples along the bottom)
sub addSlide(L as Object, c as Object)
    g = c.createChild("Group")
    g.id = newId("slide")
    g.opacity = L.opacity
    for i = 0 to L.count - 1
        p = g.createChild("Poster")
        p.uri = L.uri
        p.translation = [L.x0 + i * L.w, L.y]
        p.width = L.w
        p.height = L.h
    end for
    a = m.top.createChild("Animation")
    a.repeat = true
    a.easeFunction = "linear"
    a.duration = L.period
    vi = a.createChild("Vector2DFieldInterpolator")
    vi.fieldToInterp = g.id + ".translation"
    vi.key = [0.0, 1.0]
    vi.keyValue = [[0, 0], [L.dx, 0]]
    a.control = "start"
end sub

' specks drifting down through the water, each on its own slow fall, swaying a little
sub addSnow(L as Object, c as Object)
    for i = 0 to L.count - 1
        p = c.createChild("Poster")
        p.id = newId("speck")
        p.uri = L.uri
        sz = rr(L.size)
        p.width = sz
        p.height = sz
        x = rr(L.x)
        p.translation = [x, L.y0]
        p.opacity = 0
        fall = rr(L.fall)
        a = m.top.createChild("Animation")
        a.repeat = true
        a.easeFunction = "linear"
        a.duration = fall
        a.delay = Rnd(0) * fall          ' spread out: the water fills up over the first minute or so
        vi = a.createChild("Vector2DFieldInterpolator")
        vi.fieldToInterp = p.id + ".translation"
        ph = Rnd(0) * 6.2832
        keys = []
        vals = []
        n = 8
        for k = 0 to n
            keys.Push(k / n)
            vals.Push([x + L.wobble * Sin(ph + 6.2832 * 2 * k / n), L.y0 + (L.y1 - L.y0) * k / n])
        end for
        vi.key = keys
        vi.keyValue = vals
        oi = a.createChild("FloatFieldInterpolator")
        oi.fieldToInterp = p.id + ".opacity"
        oi.key = [0.0, 0.1, 0.85, 1.0]
        oi.keyValue = [0.0, L.opacity, L.opacity, 0.0]
        a.control = "start"
    end for
end sub

' Pieces of the reef swaying in the current (v3 step 3). Each piece is a group turning about its
' foot (cx, cy); the anemones also squash a little as they lean; a tall fan has a crown on top that
' turns about the bend, a little later, so its top trails. One looping Animation per piece; items
' with the same `sync` (the anemone's body and its front tentacles, which sit in two layers so the
' clownfish can swim between them) share one Animation, so they never drift apart.
' art/photokit.py sway_pose is the same math; art/make_photo.py holds the numbers.
sub addSway(L as Object, c as Object)
    n = m.cfg.sway_keys
    for each it in L.items
        g = c.createChild("Group")
        g.id = newId("sway")
        g.translation = [it.x, it.y]
        g.scaleRotateCenter = [it.cx, it.cy]
        p = g.createChild("Poster")
        p.uri = it.uri
        p.width = it.w
        p.height = it.h
        cg = invalid
        if it.crown <> invalid
            cr = it.crown
            cg = g.createChild("Group")
            cg.id = newId("crown")
            cg.translation = [cr.x, cr.y]
            cg.scaleRotateCenter = [cr.cx, cr.cy]
            q = cg.createChild("Poster")
            q.uri = cr.uri
            q.width = cr.w
            q.height = cr.h
        end if
        if it.sync <> invalid then sk = it.sync else sk = g.id
        a = m.swayAnims[sk]
        if a = invalid
            a = m.top.createChild("Animation")
            a.repeat = true
            a.easeFunction = "linear"
            a.duration = it.period
            m.swayAnims[sk] = a
        end if
        keys = []
        rots = []
        crowns = []
        scales = []
        for k = 0 to n
            u = k / n
            keys.Push(u)
            rots.Push(it.amp * swayWave(u, it.phase, it.harm))
            if cg <> invalid then crowns.Push(it.crown.amp * swayWave(u, it.phase - it.crown.lag, it.harm))
            if it.squash <> invalid
                sq = Sin(6.2832 * u + it.phase - 1.5708)
                scales.Push([1 + it.squash[0] * sq, 1 - it.squash[1] * sq])
            end if
        end for
        ri = a.createChild("FloatFieldInterpolator")
        ri.fieldToInterp = g.id + ".rotation"
        ri.key = keys
        ri.keyValue = rots
        g.rotation = rots[0]
        if cg <> invalid
            ci = a.createChild("FloatFieldInterpolator")
            ci.fieldToInterp = cg.id + ".rotation"
            ci.key = keys
            ci.keyValue = crowns
            cg.rotation = crowns[0]
        end if
        if it.squash <> invalid
            si = a.createChild("Vector2DFieldInterpolator")
            si.fieldToInterp = g.id + ".scale"
            si.key = keys
            si.keyValue = scales
            g.scale = scales[0]
        end if
    end for
end sub

' one loop of sway, u 0..1: a sine plus a smaller second harmonic; both close at u = 1
function swayWave(u as Float, phase as Float, harm as Float) as Float
    return Sin(6.2832 * u + phase) + harm * Sin(12.5664 * u + 2 * phase + 0.9)
end function

' a looping animation of one float field, following a sine wave
sub loopSine(target as String, period as Float, lo as Float, hi as Float, phase as Float)
    a = m.top.createChild("Animation")
    a.repeat = true
    a.easeFunction = "linear"
    a.duration = period
    fi = a.createChild("FloatFieldInterpolator")
    fi.fieldToInterp = target
    keys = []
    vals = []
    n = 16
    for k = 0 to n
        keys.Push(k / n)
        vals.Push(lo + (hi - lo) * (0.5 + 0.5 * Sin(phase + 6.2832 * k / n)))
    end for
    fi.key = keys
    fi.keyValue = vals
    a.control = "start"
end sub

' a sunbeam, its brightness rising and falling slowly; the beams sit in front of the reef fish,
' so a fish swimming through one is lit by it
sub addRay(R as Object)
    p = m.rays.createChild("Poster")
    p.id = newId("ray")
    p.uri = R.uri
    p.translation = [R.x, R.y]
    p.width = R.w
    p.height = R.h
    loopSine(p.id + ".opacity", R.period, R.min, R.max, R.phase)
end sub

' burn-in guard: the whole tank wanders a few dozen pixels over 15 minutes
sub startDrift()
    d = m.cfg.drift
    a = m.top.createChild("Animation")
    a.repeat = true
    a.easeFunction = "linear"
    a.duration = d.period
    vi = a.createChild("Vector2DFieldInterpolator")
    vi.fieldToInterp = "tank.translation"
    keys = []
    n = d.points.Count() - 1
    for k = 0 to n
        keys.Push(k / n)
    end for
    vi.key = keys
    vi.keyValue = d.points
    a.control = "start"
end sub

' ------------------------------------------------------------ fish

sub addFish(spec as Object, g as Object)
    if spec.mode = "puppet"
        addPuppet(spec, g)
        return
    end if
    if spec.mode = "swarm"
        for i = 1 to spec.count
            addJelly(spec, g)
        end for
        return
    end if
    sch = invalid
    if spec.mode = "school" then sch = {members: [], done: 0, spec: spec}
    for i = 1 to spec.count
        f = {spec: spec, idx: m.fish.Count(), dir: 1, frame: 0, step: 0, frames: spec.frames, shown: -1}
        f.node = g.createChild("Group")
        f.node.id = newId("fish")
        f.node.opacity = spec.opacity
        ' It scales and pitches about its middle. One picture per frame of the swim cycle, one
        ' visible at a time. Fish that tilt as they swim (crossing fish, the school) have a set of
        ' left-facing and a set of right-facing pictures, and their scale stays positive: Francis
        ' draws a fish both mirrored (scale x < 0) and tilted upside down (hm, 2026-11-27). The
        ' clownfish and the eel never tilt, so they have the left set only and mirror by scale.
        f.node.scaleRotateCenter = [spec.w / 2, spec.h / 2]
        sides = ["l"]
        if spec.mode = "cross" or spec.mode = "school" then sides = ["l", "r"]
        f.sides = []
        for each d in sides
            sg = f.node.createChild("Group")
            sg.id = newId("side")
            ps = []
            for k = 0 to f.frames - 1
                p = sg.createChild("Poster")
                p.uri = "pkg:/images/fish_" + spec.species + "_" + d + k.ToStr() + ".png"
                p.width = spec.w
                p.height = spec.h
                p.visible = false
                ps.Push(p)
            end for
            f.sides.Push({g: sg, posters: ps})
        end for
        f.posters = f.sides[0].posters
        f.anim = m.top.createChild("Animation")
        f.anim.id = newId("fishAnim")
        f.anim.repeat = false
        f.anim.easeFunction = "linear"
        f.interp = f.anim.createChild("Vector2DFieldInterpolator")
        f.interp.fieldToInterp = f.node.id + ".translation"
        if spec.mode = "cross" or spec.mode = "school"
            f.iScale = f.anim.createChild("Vector2DFieldInterpolator")
            f.iScale.fieldToInterp = f.node.id + ".scale"
            f.iRot = f.anim.createChild("FloatFieldInterpolator")
            f.iRot.fieldToInterp = f.node.id + ".rotation"
            ' which way it faces: the left or the right set shows (a swap at a turn-back's edge-on moment)
            f.iL = f.anim.createChild("FloatFieldInterpolator")
            f.iL.fieldToInterp = f.sides[0].g.id + ".opacity"
            f.iR = f.anim.createChild("FloatFieldInterpolator")
            f.iR.fieldToInterp = f.sides[1].g.id + ".opacity"
        end if
        if sch <> invalid
            ' its own place in the school's oval, its own size and wobble, and its own flip delay
            a = Rnd(0) * 6.2832
            r = Sqr(Rnd(0))
            f.member = sch.members.Count()
            f.school = sch
            f.off = [spec.formation[0] * r * Cos(a), spec.formation[1] * r * Sin(a)]
            f.size = 0.92 + 0.16 * Rnd(0)
            f.wob = [Rnd(0) * 6.2832, Rnd(0) * 6.2832, 2.6 + Rnd(0), 2.0 + Rnd(0)]
            f.lag = spec.stagger * Rnd(0)
            sch.members.Push(f)
        end if
        f.anim.observeField("state", "onFishState")
        f.flapTicks = Int(spec.flap / m.cfg.flap_tick + 0.5)
        if f.flapTicks < 1 then f.flapTicks = 1
        if spec.mode = "host"
            b = spec.box
            f.pos = [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]
            f.node.translation = f.pos
        end if
        m.byAnim[f.anim.id] = f
        m.fish.Push(f)
        showFrame(f)
    end for
end sub

' the turtle: a puppet of three pictures (far flipper, body, near flipper, back to front), one set
' per direction. Per set: a pitch group turning about the body's middle, holding the three posters;
' each flipper turns about its own shoulder (scaleRotateCenter). Everything moves by one Animation
' per crossing (planPuppet), so the parts and the path stay in step.
sub addPuppet(spec as Object, g as Object)
    f = {spec: spec, idx: m.fish.Count(), dir: 1, frame: 0, step: 0, frames: 1, shown: -1, flapTicks: 1}
    f.node = g.createChild("Group")
    f.node.id = newId("turtle")
    f.node.opacity = spec.opacity
    f.sets = {}
    for each d in ["l", "r"]
        pg = f.node.createChild("Group")
        pg.id = newId("tpitch")
        if d = "l" then pcx = spec.pitch_c[0] else pcx = spec.w - spec.pitch_c[0]
        pg.scaleRotateCenter = [pcx, spec.pitch_c[1]]
        pg.visible = false
        ps = {pitch: pg}
        for each part in spec.parts
            q = part[d]
            p = pg.createChild("Poster")
            p.id = newId("tpart")
            p.uri = q.uri
            p.width = part.w
            p.height = part.h
            p.translation = [q.x, q.y]
            p.scaleRotateCenter = [q.cx, q.cy]
            ps[part.part] = p
            ps[part.part + "XY"] = [q.x, q.y]
        end for
        f.sets[d] = ps
    end for
    f.anim = m.top.createChild("Animation")
    f.anim.id = newId("fishAnim")
    f.anim.repeat = false
    f.anim.easeFunction = "linear"
    f.interp = f.anim.createChild("Vector2DFieldInterpolator")
    f.interp.fieldToInterp = f.node.id + ".translation"
    f.iNear = f.anim.createChild("FloatFieldInterpolator")
    f.iFar = f.anim.createChild("FloatFieldInterpolator")
    f.iPitch = f.anim.createChild("FloatFieldInterpolator")
    f.iDrop = f.anim.createChild("Vector2DFieldInterpolator")
    f.anim.observeField("state", "onFishState")
    m.byAnim[f.anim.id] = f
    m.fish.Push(f)
    showFrame(f)
end sub

' how far down the flippers are at place u (0..1) of a stroke: down over the first `down` of it,
' back up over the rest, eased at both ends (art/photokit.py stroke_p)
function strokeP(u as Float, down as Float) as Float
    if u < down
        t = u / down
        return t * t * (3 - 2 * t)
    end if
    t = (u - down) / (1 - down)
    return 1 - t * t * (3 - 2 * t)
end function

' one pass of the turtle: a whole number of strokes. Each stroke the flippers sweep down and back
' up, the body rises a little and pitches, and the speed swings about its average, fastest mid
' power stroke (art/photokit.py stroke_pose and stroke_surge compute the same).
sub planPuppet(f as Object, first as Boolean)
    s = f.spec
    st = s.stroke
    sm = speedMult()
    speed = rr(s.speed) * sm
    period = st.period / sm                  ' slower strokes at night, the same distance per stroke
    if Rnd(0) < 0.5 then f.dir = 1 else f.dir = -1
    x0 = s.span[0]
    x1 = s.span[1]
    if f.dir < 0
        tmp = x0
        x0 = x1
        x1 = tmp
    end if
    n = Int(Abs(x1 - x0) / speed / period + 0.5)
    if n < 1 then n = 1
    y = rr(s.y)
    amp = rr(s.bob)
    cycles = rr(s.cycles)
    ph = Rnd(0) * 6.2832
    ' the left-facing pictures for a leftward pass; the mirrored set turns the other way
    if f.dir < 0
        ps = f.sets.l
        sg = 1
    else
        ps = f.sets.r
        sg = -1
    end if
    f.iNear.fieldToInterp = ps.near.id + ".rotation"
    f.iFar.fieldToInterp = ps.far.id + ".rotation"
    f.iPitch.fieldToInterp = ps.pitch.id + ".rotation"
    f.iDrop.fieldToInterp = ps.far.id + ".translation"
    fxy = ps.farXY
    c = st.down / 2
    s0 = Sin(-6.2832 * c)
    total = n * st.keys
    keys = []
    pathV = []
    nearV = []
    farV = []
    pitchV = []
    dropV = []
    for k = 0 to total
        u = k / st.keys                     ' strokes so far
        p = strokeP(u - Int(u), st.down)
        frac = (u + st.surge / 6.2832 * (Sin(6.2832 * (u - c)) - s0)) / n
        t = k / total
        keys.Push(t)
        pathV.Push([x0 + (x1 - x0) * frac, y + amp * Sin(ph + 6.2832 * cycles * t) - st.lift * p])
        nearV.Push(sg * (st.near[0] + (st.near[1] - st.near[0]) * p))
        farV.Push(sg * (st.far[0] + (st.far[1] - st.far[0]) * p))
        pitchV.Push(sg * st.pitch * (p - 0.5))
        dropV.Push([fxy[0], fxy[1] + st.drop * p])
    end for
    f.interp.key = keys
    f.interp.keyValue = pathV
    f.iNear.key = keys
    f.iNear.keyValue = nearV
    f.iFar.key = keys
    f.iFar.keyValue = farV
    f.iPitch.key = keys
    f.iPitch.keyValue = pitchV
    f.iDrop.key = keys
    f.iDrop.keyValue = dropV
    f.node.translation = pathV[0]
    ps.near.rotation = nearV[0]
    ps.far.rotation = farV[0]
    ps.pitch.rotation = pitchV[0]
    f.anim.duration = n * period
    if first
        f.anim.delay = firstDelay(s)
    else
        f.anim.delay = rr(s.pause) * pauseMult()
    end if
end sub

' only the picture that was showing and the one to show change, so a fish with 32 posters
' costs two field changes per frame, not 32
sub showFrame(f as Object)
    if f.sets <> invalid                       ' the turtle: show the set facing its way
        f.sets.l.pitch.visible = (f.dir < 0)
        f.sets.r.pitch.visible = (f.dir > 0)
        return
    end if
    want = f.frame
    if want = f.shown then return
    sides = f.sides
    if sides = invalid then sides = [{posters: f.posters}]
    for each sd in sides                         ' both sets keep the same frame, ready for a turn
        if f.shown >= 0 then sd.posters[f.shown].visible = false
        sd.posters[want].visible = true
    end for
    f.shown = want
end sub

function speedMult() as Float
    return 1 - m.cfg.dimming.slow * m.level
end function

function pauseMult() as Float
    return 1 + 2 * m.level
end function

sub startFish(f as Object, first as Boolean)
    if f.spec.mode = "host"
        planHost(f)
    else if f.spec.mode = "peek"
        planPeek(f, first)
    else if f.spec.mode = "puppet"
        planPuppet(f, first)
    else if f.spec.mode = "school"
        if f.member = 0 then planSchool(f.school, first)     ' the whole school moves together
        return
    else if f.spec.mode = "swarm"
        if f.member = 0 then planSwarm(f.swarm, first)       ' the whole swarm comes together
        return
    else
        planCross(f, first)
    end if
    showFrame(f)
    f.anim.control = "start"
end sub

' swim along the reef on a curved path (planPath), then wait offscreen a while. The span (from
' tank.json) runs just past both ends of what the view ever shows of this layer.
sub planCross(f as Object, first as Boolean)
    s = f.spec
    pth = planPath(s, first)
    applyPath(f, pth, [0, 0], 1.0, invalid, 0)
    f.anim.duration = pth.dur
    f.anim.delay = passDelay(s, first)
end sub

' how long to wait before a pass: cameos come in after their first_delay; other fish start their
' first pass at once (already partway along); later passes wait their pause, longer at night
function passDelay(s as Object, first as Boolean) as Float
    if first and s.first_delay <> invalid then return firstDelay(s)
    if first then return 0
    return rr(s.pause) * pauseMult()
end function

' One pass for a crossing fish or the school's leader, as keys: {t (0..1), xy, sc (scale), rot,
' dur}. A smooth curve through a few random waypoints in the height band, at a steady speed along
' the curve, scaled with a slow depth wave (bigger and faster when nearer), pitching with the
' slope. A turn-back (spec.turn) curls round partway and swims back out the way it came.
' tank.json "swim" and "turn" hold the numbers (art/make_photo.py, tuned by eye).
function planPath(s as Object, first as Boolean) as Object
    sw = m.cfg.swim
    speed = rr(s.speed) * speedMult()
    if Rnd(0) < 0.5 then dirn = 1 else dirn = -1
    x0 = s.span[0]
    x1 = s.span[1]
    if dirn < 0
        tmp = x0
        x0 = x1
        x1 = tmp
    end if
    if first and s.first_delay = invalid then x0 = x0 + (x1 - x0) * Rnd(0) * 0.8
    pth = {t: [], xy: [], sc: [], rot: [], arc: 0.0, time: 0.0, speed: speed, sw: sw,
           ph: [Rnd(0) * 6.2832, Rnd(0) * 6.2832], wl: [rr(sw.wave), rr(sw.wave)]}
    y0 = rr(s.y)
    tu = s.turn
    xt = invalid
    if tu <> invalid and Rnd(0) < tu.chance
        xt = s.span[0] + (s.span[1] - s.span[0]) * rr(tu.at)
        if (xt - x0) * dirn < 300 then xt = invalid       ' already past it (a first pass starts partway)
    end if
    if xt = invalid
        addLeg(pth, legPoints(x0, y0, x1, s), dirn)
    else
        addLeg(pth, legPoints(x0, y0, xt, s), dirn)
        addTurn(pth, dirn, tu)
        last = pth.xy[pth.xy.Count() - 1]
        addLeg(pth, legPoints(last[0], last[1], x0, s), -dirn)
    end if
    for k = 0 to pth.t.Count() - 1
        pth.t[k] = pth.t[k] / pth.time
    end for
    pth.dur = pth.time
    return pth
end function

' dense points of a smooth (Catmull-Rom) curve from (xa, ya) to x = xb, through waypoints about
' sw.gap px apart at random heights in the band
function legPoints(xa as Float, ya as Float, xb as Float, s as Object) as Object
    sw = m.cfg.swim
    nseg = Int(Abs(xb - xa) / rr(sw.gap) + 0.5)
    if nseg < 1 then nseg = 1
    wp = [[xa, ya]]
    for i = 1 to nseg
        u = i / nseg
        if i < nseg then u = u + (Rnd(0) - 0.5) * 0.5 / nseg
        wp.Push([xa + (xb - xa) * u, rr(s.y)])
    end for
    n = wp.Count()
    pre = [2 * wp[0][0] - wp[1][0], 2 * wp[0][1] - wp[1][1]]
    post = [2 * wp[n - 1][0] - wp[n - 2][0], 2 * wp[n - 1][1] - wp[n - 2][1]]
    pts = []
    for i = 0 to n - 2
        if i = 0 then a = pre else a = wp[i - 1]
        b = wp[i]
        c = wp[i + 1]
        if i = n - 2 then d = post else d = wp[i + 2]
        for k = 0 to sw.sub - 1
            t = k / sw.sub
            t2 = t * t
            t3 = t2 * t
            pts.Push([0.5 * (2 * b[0] + (c[0] - a[0]) * t + (2 * a[0] - 5 * b[0] + 4 * c[0] - d[0]) * t2 + (3 * b[0] - a[0] - 3 * c[0] + d[0]) * t3), 0.5 * (2 * b[1] + (c[1] - a[1]) * t + (2 * a[1] - 5 * b[1] + 4 * c[1] - d[1]) * t2 + (3 * b[1] - a[1] - 3 * c[1] + d[1]) * t3)])
        end for
    end for
    pts.Push(wp[n - 1])
    return pts
end function

' the slow depth wave at a distance along the path: -1 (far) to 1 (near)
function depthAt(pth as Object, arc as Float) as Float
    return 0.6 * Sin(pth.ph[0] + 6.2832 * arc / pth.wl[0]) + 0.4 * Sin(pth.ph[1] + 6.2832 * arc / pth.wl[1])
end function

' append a leg of swimming to a path; dirn is the direction of travel (1 = right). The path's
' scale x is negative while it faces right; applyPath turns that into the right-facing pictures.
sub addLeg(pth as Object, pts as Object, dirn as Integer)
    sw = pth.sw
    face = -dirn
    for k = 0 to pts.Count() - 1
        q = pts[k]
        keep = true
        if pth.xy.Count() > 0
            prev = pth.xy[pth.xy.Count() - 1]
            dx = q[0] - prev[0]
            dy = q[1] - prev[1]
            ds = Sqr(dx * dx + dy * dy)
            if ds < 0.5
                keep = false                           ' a leg's first point is where the last left off
            else
                pth.arc = pth.arc + ds
                dp = depthAt(pth, pth.arc)
                pth.time = pth.time + ds / (pth.speed * (1 + sw.depth * dp))
            end if
        else
            dp = depthAt(pth, 0)
            dx = pts[1][0] - q[0]
            dy = pts[1][1] - q[1]
        end if
        if keep
            sc = 1 + sw.depth * dp
            pth.t.Push(pth.time)
            pth.xy.Push(q)
            pth.sc.Push([face * sc, sc])
            pth.rot.Push(pitchOf(dx, dy, sw.pitch))
        end if
    end for
end sub

' nose up when climbing: rotation is counterclockwise on screen, so a fish travelling right
' turns counterclockwise to climb and one travelling left clockwise
function pitchOf(dx as Float, dy as Float, lim as Float) as Float
    ax = Abs(dx)
    if ax < 0.001 then ax = 0.001
    a = Atn(-dy / ax)
    if dx < 0 then a = -a
    if a > lim then a = lim
    if a < -lim then a = -lim
    return a
end function

' the turn-back: drift on a little, curling up or down, narrowing to edge-on; flip; widen and
' head back. The flip sits between two keys a fiftieth of the turn apart.
sub addTurn(pth as Object, dirn as Integer, tu as Object)
    last = pth.xy[pth.xy.Count() - 1]
    sc0 = pth.sc[pth.sc.Count() - 1]
    rot0 = pth.rot[pth.rot.Count() - 1]
    s = Abs(sc0[1])
    face = -dirn
    curl = rr(tu.curl)
    if Rnd(0) < 0.5 then curl = -curl
    t0 = pth.time
    us = [0.1, 0.2, 0.3, 0.4, 0.49, 0.51, 0.6, 0.7, 0.8, 0.9, 1.0]
    for each u in us
        w = Cos(3.14159 * u)
        mag = Abs(w)
        if mag < tu.edge then mag = tu.edge
        if u < 0.5 then sx = face * s * mag else sx = -face * s * mag
        ro = rot0 * (1 - 2 * u)
        if ro * rot0 < 0 then ro = 0
        pth.t.Push(t0 + tu.time * u)
        pth.xy.Push([last[0] + dirn * tu.drift * Sin(3.14159 * u), last[1] + curl * (1 - Cos(3.14159 * u)) / 2])
        pth.sc.Push([sx, s])
        pth.rot.Push(ro)
    end for
    pth.time = t0 + tu.time
end sub

' set a fish's keys from a path, moved by off (px), scaled by size; wob = [phase x, phase y,
' period x, period y] adds a wobble of spec.wobble px; lag (s) delays its scale keys, so the
' school's flips ripple
sub applyPath(f as Object, pth as Object, off as Object, size as Float, wob as Object, lag as Float)
    xy = []
    sc = []
    sk = []
    opR = []
    amp = 0
    if wob <> invalid then amp = f.spec.wobble
    for k = 0 to pth.t.Count() - 1
        q = pth.xy[k]
        x = q[0] + off[0]
        y = q[1] + off[1]
        if amp > 0
            ts = pth.t[k] * pth.dur
            x = x + amp * Sin(wob[0] + 6.2832 * ts / wob[2])
            y = y + amp * Sin(wob[1] + 6.2832 * ts / wob[3])
        end if
        xy.Push([x, y])
        ' the path's scale x is negative where it faces right: the right-facing set shows instead,
        ' at a positive scale
        sx = pth.sc[k][0]
        sc.Push([Abs(sx) * size, pth.sc[k][1] * size])
        if sx < 0 then opR.Push(1.0) else opR.Push(0.0)
    end for
    if lag > 0
        ' the same scale and facing, later by lag; keys past the end are dropped
        sk.Push(0.0)
        sc2 = [sc[0]]
        op2 = [opR[0]]
        sh = lag / pth.dur
        for k = 0 to pth.t.Count() - 1
            kt = pth.t[k] + sh
            if kt < 1
                sk.Push(kt)
                sc2.Push(sc[k])
                op2.Push(opR[k])
            end if
        end for
        sk.Push(1.0)
        sc2.Push(sc2[sc2.Count() - 1])
        op2.Push(op2[op2.Count() - 1])
        sc = sc2
        opR = op2
    else
        sk = pth.t
    end if
    opL = []
    for each o in opR
        opL.Push(1 - o)
    end for
    f.interp.key = pth.t
    f.interp.keyValue = xy
    f.iScale.key = sk
    f.iScale.keyValue = sc
    f.iRot.key = pth.t
    f.iRot.keyValue = pth.rot
    f.iL.key = sk
    f.iL.keyValue = opL
    f.iR.key = sk
    f.iR.keyValue = opR
    f.node.translation = xy[0]
    f.node.scale = sc[0]
    f.node.rotation = pth.rot[0]
    f.sides[0].g.opacity = opL[0]
    f.sides[1].g.opacity = opR[0]
end sub

' the chromis school: one leader path, every member on it at its own place in the oval, all
' started together and replanned when the last one finishes
sub planSchool(sch as Object, first as Boolean)
    s = sch.spec
    pth = planPath(s, first)
    dl = passDelay(s, first)
    for each f in sch.members
        applyPath(f, pth, f.off, f.size, f.wob, f.lag)
        f.anim.duration = pth.dur
        f.anim.delay = dl
    end for
    for each f in sch.members
        showFrame(f)
        f.anim.control = "start"
    end for
end sub

' ------------------------------------------------------------ moon jellies (v3 step 4)
' A jelly is a bell over its arms and fringe, two pictures every jelly shares. Groups:
'   node  where it is (its apex), its heading (rotation) and size, turning about the bell's middle
'   bell  the pulse: narrower and longer as it contracts, about the apex
'   arms  hang from the rim inside the bell's group, so they follow it, and stretch a little later
' Pulse and travel are keys of one Animation per few pulses (planJelly), so the two never drift
' apart; each such stretch starts and ends between pulses, when the jelly is still.
' art/photokit.py jelly_pose is the same pulse; art/make_photo.py holds the numbers (JELLY).
sub addJelly(spec as Object, g as Object)
    sid = spec.swarm
    sw = m.swarms[sid]
    if sw = invalid
        sw = {members: [], done: 0, spec: spec}
        m.swarms[sid] = sw
    end if
    f = {spec: spec, idx: m.fish.Count(), dir: 1, frame: 0, step: 0, frames: 1, shown: -1, flapTicks: 1}
    f.swarm = sw
    f.member = sw.members.Count()
    f.gone = false
    f.node = g.createChild("Group")
    f.node.id = newId("jelly")
    f.node.opacity = 0
    bp = spec.parts.bell
    ap = spec.parts.arms
    f.node.scaleRotateCenter = [0, bp.h * 0.5]
    f.bell = f.node.createChild("Group")
    f.bell.id = newId("jbell")
    f.arms = f.bell.createChild("Group")
    f.arms.id = newId("jarms")
    f.arms.translation = [0, spec.rim]
    q = f.arms.createChild("Poster")
    q.uri = ap.uri
    q.width = ap.w
    q.height = ap.h
    q.translation = [ap.x, ap.y]
    p = f.bell.createChild("Poster")
    p.uri = bp.uri
    p.width = bp.w
    p.height = bp.h
    p.translation = [bp.x, bp.y]
    f.posters = [p]
    f.anim = m.top.createChild("Animation")
    f.anim.id = newId("fishAnim")
    f.anim.repeat = false
    f.anim.easeFunction = "linear"
    f.interp = f.anim.createChild("Vector2DFieldInterpolator")
    f.interp.fieldToInterp = f.node.id + ".translation"
    f.iRot = f.anim.createChild("FloatFieldInterpolator")
    f.iRot.fieldToInterp = f.node.id + ".rotation"
    f.iBell = f.anim.createChild("Vector2DFieldInterpolator")
    f.iBell.fieldToInterp = f.bell.id + ".scale"
    f.iArms = f.anim.createChild("Vector2DFieldInterpolator")
    f.iArms.fieldToInterp = f.arms.id + ".scale"
    f.anim.observeField("state", "onFishState")
    sw.members.Push(f)
    m.byAnim[f.anim.id] = f
    m.fish.Push(f)
end sub

' how far contracted the bell is at place u of a pulse (photokit.jelly_p)
function jellyP(u as Float, c as Float) as Float
    u = u - Int(u)
    if u < c
        t = u / c
        return t * t * (3 - 2 * t)
    end if
    t = (u - c) / (1 - c)
    return 1 - t * t * (3 - 2 * t)
end function

' a new swarm: one current (direction and speed) for all of it; each jelly starts somewhere in a
' loose cloud just off the reef's upstream end, with its own size, pulse and heading
sub planSwarm(sw as Object, first as Boolean)
    s = sw.spec
    if Rnd(0) < 0.5 then dirn = 1 else dirn = -1
    cur = rr(s.speed) * dirn
    if first then dl = firstDelay(s) else dl = rr(s.pause) * pauseMult()
    for each f in sw.members
        fs = f.spec
        J = fs.pulse
        f.size = rr(fs.size)
        f.node.scale = [f.size, f.size]
        f.node.opacity = rr(fs.fade)
        f.cur = cur
        f.period = rr(J.period)
        f.th = rr([-0.25, 0.25])
        back = rr([0, fs.cloud])
        if dirn > 0 then x = fs.span[0] - back else x = fs.span[1] + back
        f.pos = [x, rr(fs.y)]
        f.gone = false
        planJelly(f)
        f.anim.delay = dl + rr([0, fs.stagger])
    end for
    for each f in sw.members
        f.anim.control = "start"
    end for
end sub

' the next few pulses of one jelly, as keys from where it is now. Each pulse it may turn a little;
' it pulses harder when it has sunk low in its band and softer when high, so it stays in the band.
sub planJelly(f as Object)
    s = f.spec
    J = s.pulse
    us = J.keys
    sm = speedMult()
    per = f.period / sm
    keys = []
    xy = []
    rot = []
    bell = []
    arms = []
    n = J.per_anim
    total = n * per
    for k = 0 to n - 1
        push = J.push * f.size
        if f.pos[1] < s.y[0] then push = push * 0.4
        if f.pos[1] > s.y[1] then push = push * 1.5
        th0 = f.th
        th1 = th0 + rr([-J.turn, J.turn])                ' the heading wanders a little each pulse
        if th1 > J.tilt then th1 = J.tilt
        if th1 < -J.tilt then th1 = -J.tilt
        x0 = f.pos[0]
        y0 = f.pos[1]
        for each u in us
            if not (k > 0 and u = 0)
                th = th0 + (th1 - th0) * u
                g = u / J.glide
                if g > 1 then g = 1
                g = g * g * (3 - 2 * g)
                keys.Push((k + u) / n)
                xy.Push([x0 - Sin(th) * push * g + f.cur * sm * per * u, y0 - Cos(th) * push * g + J.sink * f.size * sm * per * u])
                rot.Push(th)
                p = jellyP(u, J.contract)
                q = jellyP(u - J.lag, J.contract)
                bell.Push([1 - J.squeeze * p, 1 + J.stretch * p])
                arms.Push([1.0, 1 + J.trail * q])
            end if
        end for
        f.pos = [x0 - Sin(th1) * push + f.cur * sm * per, y0 - Cos(th1) * push + J.sink * f.size * sm * per]
        f.th = th1
        ' the end of this pulse is the start of the next (u = 1)
        keys.Push((k + 1) / n)
        xy.Push(f.pos)
        rot.Push(th1)
        bell.Push([1.0, 1.0])
        arms.Push([1.0, 1 + J.trail * jellyP(1 - J.lag, J.contract)])
    end for
    f.interp.key = keys
    f.interp.keyValue = xy
    f.iRot.key = keys
    f.iRot.keyValue = rot
    f.iBell.key = keys
    f.iBell.keyValue = bell
    f.iArms.key = keys
    f.iArms.keyValue = arms
    f.node.translation = xy[0]
    f.node.rotation = rot[0]
    f.anim.duration = total
    f.anim.delay = 0
    ' off the downstream end of its span: this stretch is its last
    if (f.cur > 0 and f.pos[0] > s.span[1]) or (f.cur < 0 and f.pos[0] < s.span[0]) then f.gone = true
end sub

' a cameo's first visit; cameo_soon in tank.json brings it in 1 to 3 seconds for testing
function firstDelay(s as Object) as Float
    if m.cfg.cameo_soon = true then return rr([1, 3])
    return rr(s.first_delay)
end function

' eel: slide out of the rock, hold there breathing, slide back, wait. Morays hunt at night,
' so at night it waits less and stays out longer.
sub planPeek(f as Object, first as Boolean)
    s = f.spec
    night = 0.0
    if s.night_active = true then night = m.level
    x0 = s.hidden[0]
    y0 = s.hidden[1]
    reach = rr(s.reach)
    so = rr(s.slide)
    si = rr(s.slide)
    hold = rr(s.hold) * (1 + night)
    total = so + hold + si
    keys = []
    vals = []
    for i = 0 to 6
        e = i / 6
        e = e * e * (3 - 2 * e)
        keys.Push(so * i / 6 / total)
        vals.Push([x0 + reach * e, y0])
    end for
    for i = 0 to 6
        e = i / 6
        e = e * e * (3 - 2 * e)
        keys.Push((so + hold + si * i / 6) / total)
        vals.Push([x0 + reach * (1 - e), y0])
    end for
    f.interp.key = keys
    f.interp.keyValue = vals
    f.node.translation = vals[0]
    f.anim.duration = total
    if first
        f.anim.delay = firstDelay(s)
    else
        f.anim.delay = rr(s.pause) * (1 - 0.6 * night)
    end if
    f.dir = 1
    f.node.scale = [-1, 1]                       ' it slides out to the right: mirrored
end sub

' clownfish: dart to a random spot near the anemone, pause, repeat; huddle closer at night
sub planHost(f as Object)
    s = f.spec
    b = s.box
    shrink = 0.5 * m.level
    cx = (b[0] + b[2]) / 2
    cy = (b[1] + b[3]) / 2
    hw = (b[2] - b[0]) / 2 * (1 - shrink)
    hh = (b[3] - b[1]) / 2 * (1 - shrink)
    tx = cx - hw + Rnd(0) * 2 * hw
    ty = cy - hh + Rnd(0) * 2 * hh
    dx = tx - f.pos[0]
    dy = ty - f.pos[1]
    if dx > 3
        f.dir = 1
    else if dx < -3
        f.dir = -1
    end if
    f.node.scale = [-f.dir, 1]                   ' pictures face left; mirrored to face right
    speed = rr(s.speed) * speedMult()
    dur = Sqr(dx * dx + dy * dy) / speed
    if dur < 0.6 then dur = 0.6
    amp = rr(s.bob)
    keys = []
    vals = []
    n = 8
    for k = 0 to n
        keys.Push(k / n)
        vals.Push([f.pos[0] + dx * k / n, f.pos[1] + dy * k / n + amp * Sin(6.2832 * k / n)])
    end for
    f.interp.key = keys
    f.interp.keyValue = vals
    f.anim.duration = dur
    f.anim.delay = rr(s.pause) * pauseMult()
    f.pos = [tx, ty]
end sub

sub onFishState(event as Object)
    if event.getData() <> "stopped" then return
    f = m.byAnim[event.getNode()]
    if f = invalid then return
    if f.swarm <> invalid
        ' a jelly: on to its next few pulses while it is still on the reef; when the whole swarm has
        ' gone, plan the next one
        if not f.gone
            planJelly(f)
            f.anim.control = "start"
            return
        end if
        sw = f.swarm
        sw.done = sw.done + 1
        if sw.done >= sw.members.Count()
            sw.done = 0
            planSwarm(sw, false)
        end if
        return
    end if
    if f.school <> invalid
        sch = f.school
        sch.done = sch.done + 1
        if sch.done < sch.members.Count() then return
        sch.done = 0
        f = sch.members[0]
    end if
    startFish(f, false)
end sub

sub onFlap()
    m.tick = m.tick + 1
    for each f in m.fish
        if (m.tick + f.idx) mod f.flapTicks = 0 and f.frames > 1
            f.step = f.step + 1
            if f.spec.loop = true
                ' a full swim cycle: 0,1,..,n-1, then 0 again
                f.frame = f.step mod f.frames
            else
                ' ping-pong through the frames: 0,1,..,n-1,..,1,0
                k = f.step mod (2 * f.frames - 2)
                if k < f.frames then f.frame = k else f.frame = 2 * f.frames - 2 - k
            end if
            showFrame(f)
        end if
    end for
end sub

' ------------------------------------------------------------ lights

function smoothStep(x as Float) as Float
    if x < 0 then x = 0
    if x > 1 then x = 1
    return x * x * (3 - 2 * x)
end function

' 0 = lights fully on, 1 = night; uses the Roku's own time zone setting
function lightLevel() as Float
    d = m.cfg.dimming
    if d.force >= 0 then return d.force
    dt = CreateObject("roDateTime")
    dt.ToLocalTime()
    h = dt.GetHours() + dt.GetMinutes() / 60.0
    if h >= d.dawn[0] and h < d.dawn[1] then return 1 - smoothStep((h - d.dawn[0]) / (d.dawn[1] - d.dawn[0]))
    if h >= d.dawn[1] and h < d.dusk[0] then return 0.0
    if h >= d.dusk[0] and h < d.dusk[1] then return smoothStep((h - d.dusk[0]) / (d.dusk[1] - d.dusk[0]))
    return 1.0
end function

sub applyLevel()
    d = m.cfg.dimming
    m.night.opacity = d.overlay * m.level
    if m.rays <> invalid then m.rays.opacity = 1 - d.rays_off * m.level
end sub

sub onLight()
    m.level = lightLevel()
    applyLevel()
end sub

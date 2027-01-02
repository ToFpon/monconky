"""Des compositions entièrement démontables. Aucun fond dessiné en dur par l'éditeur."""

from .document import DATA, PURPLE, WHITE, blank, layer, text

CPU, RAM, DISK, SEC = (DATA[key] for key in ("Processeur", "Mémoire vive", "Disque /", "Secondes"))
ICE, ROSE, GOLD = "70EDFE", "FF7DC6", "FFBE75"
PETAL = [[0.5, 1], [0.12, 0.68], [0.07, 0.35], [0.5, 0], [0.93, 0.35], [0.88, 0.68], [0.5, 1]]


def motif(key):
    common = dict(
        name={
            "wave": "Onde",
            "orbit": "Satellite",
            "trace": "Sillage",
            "water": "Marée",
            "bloom": "Rosace",
            "ticks": "Segments",
        }[key],
        effect=key,
        gradient=True,
        back=88,
    )
    if key == "trace":
        return layer(
            "path",
            w=260,
            h=120,
            points=[[0, 0.8], [0.25, 0.25], [0.52, 0.68], [0.76, 0.23], [1, 0.49]],
            smooth=True,
            filled=False,
            stroke=4,
            color=ROSE,
            second=ICE,
            amplitude=12,
            **common,
        )
    if key == "orbit":
        return layer(
            "ellipse",
            w=218,
            h=112,
            stroke=2,
            amplitude=16,
            rotation=-25,
            glow=10,
            value=SEC,
            maximum=60,
            color=PURPLE,
            second=GOLD,
            rail="66618B",
            **common,
        )
    if key == "ticks":
        return layer(
            "arc",
            w=164,
            h=164,
            start=130,
            sweep=280,
            steps=40,
            stroke=5,
            color=ICE,
            second=PURPLE,
            value=RAM,
            **common,
        )
    if key == "wave":
        return layer(
            "line", w=274, h=104, amplitude=98, steps=62, stroke=2, color=PURPLE, second=ROSE, value=CPU, **common
        )
    if key == "bloom":
        return layer(
            "path",
            w=232,
            h=232,
            steps=24,
            points=[p[:] for p in PETAL],
            smooth=True,
            color=ICE,
            second=ROSE,
            stroke=2,
            amplitude=30,
            twist=53,
            value=RAM,
            filled=False,
            **common,
        )
    return layer("ellipse", w=148, h=148, value=RAM, amplitude=10, second="7861F8", color=ICE, **common)


def centered(label, cx, cy, w, size, color=WHITE, bold=False, name=None):
    h = size + 10
    return text(label, cx - w // 2, cy - h // 2, w, h, size, color, bold, "center", name)


def disk(cx, cy, r, color, name, **kw):
    return layer("ellipse", cx - r, cy - r, r * 2, r * 2, color=color, name=name, **kw)


def petals(cx, cy, r, name, value, colors, count, width, twist, **kw):
    return layer(
        "path",
        cx - r,
        cy - r,
        r * 2,
        r * 2,
        points=[p[:] for p in PETAL],
        name=name,
        smooth=True,
        value=value,
        gradient=True,
        color=colors[0],
        second=colors[1],
        steps=count,
        amplitude=width,
        twist=twist,
        effect="bloom",
        **kw,
    )


def pulsar():
    p = blank("Pulsar", 456, 524)
    a = p["items"]
    x, y = 228, 221
    a.extend(
        [
            disk(x, y, 207, "2A2154", "Voûte", second="0A0B1C", gradient=True, locked=True),
            disk(x, y, 201, "766AAB", "Liseré", filled=False, stroke=1, opacity=42, locked=True),
            disk(
                x,
                y,
                192,
                "D4B4FF",
                "Secondes",
                effect="orbit",
                stroke=1,
                amplitude=10,
                glow=10,
                value=SEC,
                maximum=60,
                rail="656295",
                back=80,
            ),
            disk(
                x,
                y,
                179,
                ICE,
                "Disque · graduations",
                effect="ticks",
                value=DISK,
                amplitude=10,
                steps=120,
                gradient=True,
                second="6994FF",
                rail="655682",
                back=75,
                stroke=2,
            ),
            disk(
                x,
                y,
                164,
                "A499ED",
                "Mémoire · sillage",
                effect="trace",
                value=RAM,
                stroke=3,
                gradient=True,
                second="FD90DD",
                amplitude=12,
                glow=8,
                rail="463E76",
                back=82,
            ),
            disk(x, y, 154, "181832", "Noyau", second="090D25", gradient=True, locked=True),
            disk(
                x,
                y,
                130,
                "9965FF",
                "CPU · historique",
                effect="wave",
                value=CPU,
                steps=132,
                amplitude=50,
                stroke=2,
                gradient=True,
                second="FF89CC",
                rail="655682",
                back=85,
            ),
            disk(x, y, 95, "0F1026", "Cœur", gradient=True, second="211C43", locked=True),
            disk(
                x,
                y,
                99,
                ROSE,
                "CPU · couronne",
                value=CPU,
                stroke=4,
                effect="trace",
                gradient=True,
                second="BE78FE",
                amplitude=8,
                glow=6,
                rail="675887",
                back=54,
            ),
            centered("P U L S A R", x, y - 50, 144, 11, "C9B6FE", True),
            centered(DATA["Heure"], x, y - 7, 186, 49, WHITE, True, "Heure"),
            centered(DATA["Date"], x, y + 34, 172, 13, "C2BFD9", False, "Date"),
            disk(x, y + 60, 3, ICE, "Pôle"),
        ]
    )
    for i, (name, metric, color) in enumerate([("CPU", CPU, ROSE), ("RAM", RAM, "C496FF"), ("DISQUE", DISK, ICE)]):
        cx = 90 + 138 * i
        a.extend(
            [
                centered("  ".join(name), cx, 460, 120, 11, color, True),
                centered(metric + " %", cx, 489, 124, 25, WHITE, True, name + " · mesure"),
            ]
        )
    for cx in (159, 297):
        a.append(
            layer("line", cx - 16, 470, 32, 1, stroke=1, rotation=90, color="696286", opacity=65, name="Séparateur")
        )
    return p


def dahlia():
    p = blank("Dahlia", 448, 500)
    x, y = 224, 215
    p["items"] = [
        disk(x, y, 207, "142244", "Nuit", gradient=True, second="311534", locked=True),
        disk(x, y, 198, "78799C", "Cercle", stroke=1, opacity=46, filled=False, locked=True),
        petals(
            x,
            y,
            202,
            "Mémoire · corolle",
            RAM,
            ("49E8DD", "A481FF"),
            30,
            34,
            60,
            stroke=2,
            filled=False,
            opacity=88,
        ),
        petals(
            x,
            y,
            203,
            "Disque · pétales",
            DISK,
            ("7780FF", "F479BF"),
            24,
            26,
            -66,
            stroke=2,
            filled=False,
            opacity=88,
        ),
        petals(x, y, 167, "Processeur · étamines", CPU, ("FFC499", "FF78CF"), 45, 12, 52, stroke=1, filled=False),
        disk(x, y, 67, "1A1430", "Cœur", locked=True),
        disk(
            x,
            y,
            65,
            "FFD19C",
            "Secondes",
            effect="orbit",
            value=SEC,
            maximum=60,
            stroke=1,
            rail="C897AC",
            amplitude=7,
            glow=5,
        ),
        centered(DATA["Heure"], x, y - 9, 127, 33, WHITE, True, "Heure"),
        centered("D A H L I A", x, y + 23, 115, 10, "EFBAE4", True),
        centered(
            "CPU  ${cpu}%     ·     RAM  ${memperc}%     ·     DISQUE  ${fs_used_perc /}%",
            x,
            450,
            430,
            14,
            WHITE,
            True,
            "Mesures",
        ),
        centered(DATA["Date"], x, 477, 410, 14, "CAC5E7", False, "Date"),
    ]
    return p


def lagoon():
    p = blank("Lagune", 680, 326)
    a = p["items"]
    a.append(
        layer(
            "rect",
            0,
            0,
            680,
            326,
            name="Ciel",
            color="101735",
            second="744DAB",
            gradient=True,
            radius=36,
            locked=True,
        )
    )
    for j in range(19):
        x = 35 + (137 * j) % 607
        y = 17 + (23 * j) % 107
        if not (x < 270 and y < 120):
            a.append(disk(x, y, 1 if j % 5 else 2, "FFF2DE", "Étoile", opacity=40 + j % 5 * 11, locked=True))
    a.extend(
        [
            centered(DATA["Heure"], 128, 70, 230, 60, WHITE, True, "Heure"),
            centered(DATA["Date"], 128, 118, 235, 17, "DFD7FA", False, "Date"),
            disk(486, 140, 110, "F79BD7", "Aurore", opacity=9, locked=True),
            disk(486, 140, 92, "F89AE2", "Halo", opacity=18, locked=True),
            disk(
                486,
                140,
                76,
                "FFE38F",
                "Mémoire · soleil",
                value=RAM,
                effect="water",
                gradient=True,
                second="FF609A",
                amplitude=5,
                rail="E384BB",
                back=70,
            ),
            layer(
                "arc",
                388,
                42,
                196,
                196,
                name="Secondes",
                effect="orbit",
                value=SEC,
                maximum=60,
                start=-165,
                sweep=150,
                stroke=1,
                color="FFE9C9",
                rail="FEDDC9",
                amplitude=9,
                glow=6,
            ),
        ]
    )
    for i, (color, end, top) in enumerate(
        [
            ("724394", "965DA4", [205, 191, 156, 182, 154, 112, 151, 140, 169, 185, 158, 121, 138]),
            ("3C326E", "433571", [166, 182, 200, 189, 169, 187, 154, 193, 205, 202, 183, 192, 168]),
            ("14142E", "242249", [203, 201, 218, 191, 203, 219, 218, 241, 211, 219, 210, 171, 182]),
        ]
    ):
        pts = [[j / 12, v / 320] for j, v in enumerate(top)]
        a.append(
            layer(
                "path",
                0,
                0,
                680,
                320,
                points=pts + [[1, 0.88], [0.97, 0.95], [0.94, 1], [0.06, 1], [0.03, 0.96], [0, 0.90]],
                name=f"Crête {i + 1}",
                color=color,
                second=end,
                gradient=True,
                locked=True,
            )
        )
    a.append(
        layer(
            "rect",
            0,
            246,
            680,
            80,
            name="Rivage",
            radius=35,
            color="14142E",
            second="242249",
            gradient=True,
            locked=True,
        )
    )
    a.append(
        layer(
            "path",
            0,
            171,
            680,
            70,
            points=[[j / 12, (v - 171) / 70] for j, v in enumerate(top)],
            effect="trace",
            name="CPU · ligne de crête",
            value=CPU,
            stroke=2,
            glow=7,
            amplitude=10,
            color="6DF9F6",
            second="EB8CDD",
            gradient=True,
            filled=False,
            rail="D0A7FF",
            back=46,
        )
    )
    a.append(text("CPU   ${cpu}%", 36, 265, 154, 32, 18, ICE, True, name="CPU"))
    a.append(
        layer(
            "line",
            193,
            259,
            290,
            44,
            stroke=2,
            color=ICE,
            second=ROSE,
            gradient=True,
            effect="wave",
            steps=70,
            amplitude=46,
            value=CPU,
            name="CPU · historique",
        )
    )
    a.append(text("RAM   ${memperc}%", 487, 265, 158, 32, 18, "FFD6AE", True, "right", "RAM"))
    return p


def scene(key):
    return {"pulsar": pulsar, "lagoon": lagoon, "dahlia": dahlia}[key]()

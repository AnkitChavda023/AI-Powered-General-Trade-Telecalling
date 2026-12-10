W, H = 1168, 482

COL = {
    "blue": ("#0b5fff", "#eef4ff"), "teal": ("#0e9f8e", "#e6f7f4"), "violet": ("#6a4dff", "#f1eeff"),
    "amber": ("#d97706", "#fff6e6"), "green": ("#0f9d6b", "#e8f7f0"), "red": ("#dc2626", "#fdeeee"),
    "slate": ("#475569", "#f3f5f9"),
}


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def box(x, y, w, h, color, num, title, lines):
    stroke, fill = COL[color]
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{fill}" stroke="{stroke}" stroke-width="2"/>']
    tx = x + 16
    if num:
        out.append(f'<circle cx="{x + 27}" cy="{y + 27}" r="13" fill="{stroke}"/>'
                   f'<text x="{x + 27}" y="{y + 32}" text-anchor="middle" font-size="14" font-weight="800" fill="#fff">{num}</text>')
        tx = x + 48
    out.append(f'<text x="{tx}" y="{y + 33}" font-size="17" font-weight="800" fill="#0d1838">{esc(title)}</text>')
    for i, line in enumerate(lines):
        out.append(f'<text x="{x + 16}" y="{y + 60 + i * 21}" font-size="13.6" fill="#2a3656">• {esc(line)}</text>')
    return "".join(out)


def arrow(x1, y1, x2, y2, label="", lx=None, ly=None, both=False):
    m = ' marker-start="url(#ah)"' if both else ""
    out = f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#7d8fb3" stroke-width="2.4" marker-end="url(#ah)"{m}/>'
    if label:
        lx = (x1 + x2) / 2 if lx is None else lx
        ly = (y1 + y2) / 2 - 8 if ly is None else ly
        out += f'<text x="{lx}" y="{ly}" text-anchor="middle" font-size="12.5" font-weight="600" fill="#5b6a88">{esc(label)}</text>'
    return out


def svg():
    p = [f'<svg viewBox="0 -14 {W} {H}" width="{W}" height="{H}" xmlns="http://www.w3.org/2000/svg" '
         'font-family="Segoe UI, Arial, sans-serif">',
         '<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
         'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#7d8fb3"/></marker></defs>']

    p.append('<rect x="272" y="2" width="894" height="196" rx="18" fill="none" stroke="#0e9f8e" '
             'stroke-width="1.6" stroke-dasharray="7 6"/>')
    p.append('<rect x="288" y="-9" width="600" height="22" rx="6" fill="#fff"/>')
    p.append('<text x="300" y="7" font-size="13" font-weight="800" letter-spacing="1" fill="#0b7d70">'
             'LIVE CALL PATH · RUNS IN EACH REGION: MUMBAI · HYDERABAD · DELHI NCR</text>')

    p.append(box(0, 30, 232, 150, "blue", 1, "Call planner", ["Runs every night", "Who is due today", "What to suggest", "Spreads calls over the day"]))
    p.append(box(292, 30, 236, 150, "teal", 2, "Dialer + SIP lines", ["2+ Indian telecom vendors", "Paces calls per line", "Retries and callbacks", "Vendor failover"]))
    p.append(box(588, 22, 262, 166, "teal", 3, "Voice workers", ["Stateless, autoscaled", "~50 calls each, ~140 at peak", "Stream audio, allow interruption", "Run the 17 guarded tools", "Call state kept in Redis"]))
    p.append(box(910, 30, 244, 150, "violet", 4, "Voice model gateway", ["Gemini Live: hears and speaks", "Sessions pooled across regions", "Fallback model if one fails", "Language pack per language"]))

    p.append(arrow(232, 105, 292, 105, "call list", lx=252, ly=96))
    p.append(arrow(528, 105, 588, 105, "live call"))
    p.append(arrow(850, 105, 910, 105, "audio", both=True))

    p.append(box(0, 232, 232, 112, "red", "", "Consent and do-not-call", ["Checked at plan time", "and again at dial time"]))
    p.append(box(292, 232, 236, 112, "slate", "", "Sales team desk", ["Callbacks, complaints", "Escalations with a summary"]))
    p.append(box(588, 232, 262, 112, "amber", 5, "Business services", ["Retailer, catalog, recommendations", "Inventory: atomic reservation", "Orders: idempotent"]))
    p.append(box(910, 232, 244, 112, "green", 6, "Integration hub", ["One adapter per DMS type", "Sends orders to distributors"]))

    p.append(arrow(719, 188, 719, 232, "tool calls", lx=760, ly=215, both=True))
    p.append(arrow(850, 288, 910, 288, "orders"))
    p.append(arrow(588, 288, 528, 288, "hand-off"))
    p.append(arrow(116, 180, 116, 232, ""))

    p.append('<rect x="0" y="378" width="1154" height="88" rx="16" fill="#0d1838"/>')
    p.append('<text x="22" y="404" font-size="12.5" font-weight="800" letter-spacing="1.2" fill="#8fb4ff">SHARED DATA AND OPERATIONS · USED BY EVERY REGION</text>')
    chips = [("Redis", "live call state"), ("PostgreSQL", "orders, callbacks"), ("Kafka", "order and call events"),
             ("Warehouse", "KPIs and dashboards"), ("Quality", "AI judge on every call"), ("Security", "consent, PII masking")]
    cw, gap, x0 = 175, 12, 22
    for i, (t, s) in enumerate(chips):
        x = x0 + i * (cw + gap)
        p.append(f'<rect x="{x}" y="414" width="{cw}" height="42" rx="9" fill="#1b2a55"/>'
                 f'<text x="{x + 12}" y="432" font-size="14" font-weight="800" fill="#fff">{t}</text>'
                 f'<text x="{x + 12}" y="449" font-size="12" fill="#b9c6e6">{s}</text>')
    p.append(arrow(719, 344, 719, 378, ""))
    p.append("</svg>")
    return "".join(p)


if __name__ == "__main__":
    out = r"C:\Users\Ankit\Pictures\Marico\docs\presentations\img\scale-architecture-clear.svg"
    s = svg().replace('<svg viewBox', '<svg style="background:#fff;overflow:visible" viewBox', 1)
    open(out, "w", encoding="utf-8").write(s)
    print("saved")

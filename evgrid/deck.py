"""Build the editable presentation, with speaker notes, from the generated results."""
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from .config import OUT, ROOT
from .facts import facts

INK, INK2, BLUE, NAVY, TINT, WHITE, GREY = [RGBColor.from_string(h) for h in
    ("0B0B0B", "52514E", "2A78D6", "14477F", "EAF2FC", "FFFFFF", "F3F2EE")]
FONT = "Calibri"


class Deck:
    def __init__(self):
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = Inches(13.333), Inches(7.5)
        self.n = 0

    def text(self, s, x, y, w, h, lines, size=18, color=INK, bold=False, align=PP_ALIGN.LEFT,
             anchor=MSO_ANCHOR.TOP, bullet=False):
        tf = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
        tf.word_wrap, tf.vertical_anchor = True, anchor
        for i, line in enumerate([lines] if isinstance(lines, str) else lines):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            para.alignment = align
            para.space_after = Pt(10 if bullet else 2)
            if bullet:
                pr = para._p.get_or_add_pPr()
                pr.set("marL", "228600")
                pr.set("indent", "-228600")
                pr.append(pr.makeelement(
                    "{http://schemas.openxmlformats.org/drawingml/2006/main}buChar", {"char": "•"}))
            run = para.add_run()
            run.text = line
            run.font.name, run.font.size, run.font.bold = FONT, Pt(size), bold
            run.font.color.rgb = color

    def box(self, s, x, y, w, h, fill, rounded=True):
        shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
                                   Inches(x), Inches(y), Inches(w), Inches(h))
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
        shape.line.fill.background()
        shape.shadow.inherit = False
        if rounded:
            shape.adjustments[0] = 0.08

    def slide(self, title, notes, kicker=""):
        self.n += 1
        s = self.p.slides.add_slide(self.p.slide_layouts[5])  # title only, so titles stay navigable
        t = s.shapes.title
        t.left, t.top, t.width, t.height = Inches(.55), Inches(.5), Inches(12.2), Inches(.95)
        t.text = title
        para = t.text_frame.paragraphs[0]
        para.alignment = PP_ALIGN.LEFT
        para.font.name, para.font.size, para.font.bold = FONT, Pt(29), True
        para.font.color.rgb = INK
        t.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        self.text(s, .55, .22, 9, .35, kicker.upper(), 12, BLUE, True)
        self.text(s, 12.2, 7.0, .7, .35, str(self.n), 11, INK2, align=PP_ALIGN.RIGHT)
        s.notes_slide.notes_text_frame.text = notes
        return s

    def image(self, s, name, x, y, w, h):
        path = OUT / "figures" / f"{name}.png"
        iw, ih = Image.open(path).size
        k = min(w / iw, h / ih)
        s.shapes.add_picture(str(path), Inches(x + (w - iw * k) / 2), Inches(y + (h - ih * k) / 2),
                             Inches(iw * k), Inches(ih * k))

    def callout(self, s, line, y=6.3, h=.65):
        self.box(s, .55, y, 12.2, h, TINT)
        self.text(s, .8, y, 11.7, h, line, 16, NAVY, True, anchor=MSO_ANCHOR.MIDDLE)

    def table(self, s, rows, x, y, w, widths, rh=.48, size=15, hi=None):
        tb = s.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w),
                                Inches(rh * len(rows))).table
        for j, share in enumerate(widths):
            tb.columns[j].width = Inches(w * share / sum(widths))
        for i, row in enumerate(rows):
            for j, v in enumerate(row):
                cell = tb.cell(i, j)
                cell.text = str(v)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                cell.fill.solid()
                cell.fill.fore_color.rgb = NAVY if i == 0 else (TINT if j == hi else
                                                              GREY if i % 2 == 0 else WHITE)
                para = cell.text_frame.paragraphs[0]
                para.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER
                para.font.name, para.font.size = FONT, Pt(size)
                para.font.bold = i == 0 or j == hi
                para.font.color.rgb = WHITE if i == 0 else INK


def build():
    f, d = facts(), Deck()

    s = d.p.slides.add_slide(d.p.slide_layouts[5])
    d.n += 1
    d.box(s, 0, 0, 13.333, 7.5, NAVY, False)
    t = s.shapes.title
    s.shapes._spTree.append(t._element)  # bring the title above the background
    t.left, t.top, t.width, t.height = Inches(.8), Inches(1.0), Inches(11.7), Inches(1.9)
    t.text = "An AI decision framework for EV charging and battery-swap networks"
    q = t.text_frame.paragraphs[0]
    q.alignment = PP_ALIGN.LEFT
    q.font.name, q.font.size, q.font.bold = FONT, Pt(42), True
    q.font.color.rgb = WHITE
    d.text(s, .8, 3.0, 11.7, .9, "Forecast, plan, bid, operate: five Indian metros, 1,200 MW, 600 MWh",
           22, TINT)
    for i, (big, small) in enumerate(((f"{f['r0']} → {f['r5']}%", "service reliability"),
                                      (f"{f['l0']} → {f['l5']}%", "energy losses"),
                                      (f"{f['mm0']} → {f['mm5']}%", "EBITDA, weakest metro"))):
        x = .8 + 3.95 * i
        d.box(s, x, 4.4, 3.7, 1.65, WHITE)
        d.text(s, x, 4.6, 3.7, .7, big, 32, NAVY, True, PP_ALIGN.CENTER)
        d.text(s, x, 5.35, 3.7, .5, small, 17, INK2, align=PP_ALIGN.CENTER)
    d.text(s, .8, 6.5, 11.7, .5, "Hourly FY26 replay. Real weather, real and reconstructed IEX prices, "
           "simulated demand and economics.", 13, TINT)
    s.notes_slide.notes_text_frame.text = (
        "We built a working decision system and tested it hour by hour over a year. In that replay it "
        "meets all three goals. I'll show how it works, what each part contributes and where it breaks.")

    s = d.slide("The AI meets all three goals; a small grid upgrade adds headroom",
                "Reliability is measured on actual demand at the reference tariff, so it can't be gamed "
                "by under-forecasting or by pricing customers away. The case's definition, against "
                f"forecast demand, gives {f['rf5']}%. Margins are checked for every metro.", "The answer")
    d.table(s, [
        ["Goal", "Status quo", "Target", "AI system", f"AI + {f['up_mw']} MW upgrade"],
        ["Service reliability", f"{f['r0']}%", "89.7%", f"{f['r5']}%", f"{f['ru']}%"],
        ["Relative improvement", "–", "15%", f"{f['upl']}%", f"{f['uplu']}%"],
        ["Storage and conversion losses", f"{f['l0']}%", "8.0%", f"{f['l5']}%", f"{f['lu']}%"],
        ["Relative reduction", "–", "20%", f"{f['cut']}%", f"{f['cutu']}%"],
        ["EBITDA, weakest metro", f"{f['mm0']}%", "Above 12%", f"{f['mm5']}%", f"{f['mmu']}%"],
        ["EBITDA, portfolio", f"{f['m0']}%", "Above 12%", f"{f['m5']}%", f"{f['mu']}%"],
        ["Annual EBITDA", f"₹{f['e0']} cr", "–", f"₹{f['e5']} cr", f"₹{f['eu']} cr"],
        ["Renewables used", f"{f['re0']}%", "–", f"{f['re5']}%", f"{f['reu']}%"],
    ], .7, 1.6, 11.9, [3.4, 1.7, 1.5, 1.8, 2.5], .5, 16, 3)
    d.callout(s, "Recommendation: deploy the AI in all five metros and upgrade the Delhi and Mumbai connections.")

    s = d.slide("The problem is timing and location more than total capacity",
                "Load peaks at about 9 pm, after solar has gone and when IEX often hits its 10 rupee cap. "
                "Today's rules recharge packs at exactly that moment, so drivers and packs compete for "
                "the same grid connection.", "Diagnosis")
    d.image(s, "09_variance", .5, 1.45, 12.3, 3.7)
    d.text(s, .8, 5.2, 11.8, 1.1, [
        "Evening peak meets zero solar and capped IEX prices",
        "Delhi and Mumbai run out of grid, while southern metros waste contracted renewables"],
        18, bullet=True)
    d.callout(s, "So: buy earlier, store earlier, move renewables and packs, and shift flexible load.")

    s = d.slide("Six details in the brief change the design",
                "These are easy to miss. The two most important: batteries can't share energy between "
                "cities, and a price band anchored on yesterday can ratchet upward every day.",
                "Reading the brief")
    cards = [("Cities are electrically separate", "Balance through scheduled renewable transfers and quarterly pack trucking."),
             ("1,200 MW is nameplate", "The sanctioned grid connection is the real bottleneck."),
             ("600 MWh is half an hour", "Use storage to shift within the day. It cannot cover a shortage."),
             ("±20% of yesterday can compound", "Enforce the band and hold the daily average near a reference."),
             ("Reliability can be gamed", "Price-suppressed demand counts as not served."),
             ("IEX clears 15-minute blocks", "Optimise hourly, bid 96 blocks, re-optimise every hour.")]
    for i, (head, body) in enumerate(cards):
        x, y = .6 + 4.12 * (i % 3), 1.7 + 2.5 * (i // 3)
        d.box(s, x, y, 3.9, 2.25, TINT if i in (0, 3) else GREY)
        d.text(s, x + .25, y + .3, 3.4, .85, head, 19, NAVY, True)
        d.text(s, x + .25, y + 1.15, 3.4, 1.0, body, 16, INK2)

    s = d.slide("One closed loop: forecast, plan, bid, operate, learn",
                "Machine learning predicts and optimisation decides. We avoided reinforcement learning "
                "for control because constraints are hard, traders need auditability, and the linear "
                "program solves exactly in milliseconds.", "End-to-end strategy")
    d.image(s, "02_architecture", .5, 1.4, 12.3, 5.75)

    s = d.slide("Probabilistic forecasts beat today's method on all five targets",
                "Five years, five clusters, hourly. No feature uses information after 10 am the day "
                "before, and a test proves it. Price is hardest, only slightly better than persistence, "
                "so bidding must be safe when the price forecast is wrong.", "AI/ML forecasting")
    d.image(s, "08_forecasts", .4, 1.4, 8.6, 4.8)
    d.box(s, 9.2, 1.6, 3.6, 4.5, GREY)
    d.text(s, 9.4, 1.75, 3.3, .4, "Data: 43,824 hours × 5", 17, NAVY, True)
    d.text(s, 9.4, 2.35, 3.3, 3.7, ["Real: weather at 15 sites",
                                    "Real: IEX 15-minute prices, 2021–24 and Jan–Mar 2026",
                                    "Reconstructed: IEX Feb 2024–Dec 2025",
                                    "Derived: solar and wind",
                                    "Simulated: demand, swaps, battery health"], 15, bullet=True)
    d.callout(s, f"Without ML the full system drops to {f['r_noml']}% reliability and "
                 f"{f['mm_noml']}% weakest-metro margin.")

    s = d.slide("One stochastic program links weather, demand, storage and price",
                "Weather sets supply and load variance, which becomes three scenarios. Volume, price and "
                "transfers are decided once, before we know which scenario happens. Dispatch adapts. "
                "The same physics is re-solved every hour.", "Quantitative model")
    blocks = [("Uncertainty", ["RE = f(irradiance, wind³, temperature)",
                               "Demand = base × segment × heat × rain × calendar",
                               "Net load = demand − RE; low, central, high"]),
              ("Decide day-ahead", ["q: IEX volume by metro and hour",
                                    "δ: price change, within ±20%",
                                    "x: renewable transfers between metros"]),
              ("Adapt hourly", ["DC, pack and battery power",
                                "DISCOM draw",
                                "Energised or sleeping modules"])]
    for i, (head, body) in enumerate(blocks):
        x = .6 + 4.12 * i
        d.box(s, x, 1.45, 3.9, 2.7, GREY)
        d.text(s, x + .22, 1.55, 3.5, .5, head, 19, NAVY, True)
        d.text(s, x + .22, 2.05, 3.55, 2.0, body, 14, bullet=True)
    d.box(s, .6, 4.28, 12.14, 1.9, TINT)
    d.text(s, .85, 4.36, 11.7, .5, "min  IEX cost + wheeling + E[ DISCOM + wear + lost-service penalty − tariff margin ]",
           19, NAVY, True)
    d.text(s, .85, 4.88, 11.7, 1.25, [
        "subject to:  energy balance with efficiencies and losses   |   grid ≤ 95% of connection",
        "state of charge with C-rate limits and wear   |   5% of packs and batteries in reserve",
        "demand after price = D + Mδ, linear, so prices and dispatch are solved together"], 16)
    d.callout(s, f"{f['vars']} variables, solved in {f['t_da']} seconds for five metros.")

    s = d.slide("The system pre-charges at noon and protects the evening peak",
                "This is 16 March 2026, with real prices. The status quo's bids fail in the evening. "
                "The AI arrives with packs charged, keeps must-have bids at the cap and shifts flexible "
                "load with prices. The remaining gap is the grid limit.", "One day in operation")
    d.image(s, "07_day_replay", .5, 1.4, 12.3, 5.75)

    s = d.slide("No single lever reaches all three goals",
                f"Bid redesign is the biggest reliability step, {f['g2']} points. Storage control "
                "delivers the loss target. Balancing delivers the margin in every metro. Perfect "
                f"foresight gives only {f['r6']}%, so we are close to the physical limit.", "What creates value")
    d.image(s, "03_ladder", .4, 1.45, 12.5, 4.75)
    d.callout(s, "Bids fix reliability, storage fixes losses, balancing fixes the weakest margins.")

    s = d.slide("Every metro improves and every metro clears 12% EBITDA",
                f"Be upfront: Delhi reaches {f['r5_del']}% because its connection is full at peak, and "
                f"Mumbai's losses are {f['l5_mum']}%. The network goals are met. With the upgrade Delhi "
                f"reaches {f['ru_del']}%.", "Cluster results")
    d.image(s, "04_clusters", .4, 1.45, 12.5, 4.75)
    d.callout(s, f"Delhi is grid-limited at {f['r5_del']}%. The connection upgrade takes it to {f['ru_del']}%.")

    s = d.slide("Losses fall mainly by putting idle chargers to sleep",
                f"Idle standby is the big loss lever. Without module sleep losses would be "
                f"{f['l_nosleep']}%, so we test that with charger vendors first. EBITDA already "
                "pays for battery wear and the platform.", "Storage and conversion losses")
    d.image(s, "05_losses", .5, 1.45, 12.3, 4.75)
    d.callout(s, f"Losses fall from {f['l0']}% to {f['l5']}%. Without module sleep they stay at {f['l_nosleep']}%.")

    s = d.slide("Recovered sales drive the profit gain",
                "Most of the gain is revenue from sessions that are lost today. The extra energy cost, "
                "site share, battery wear and platform cost are all deducted here.", "Profitability")
    d.image(s, "06_ebitda_bridge", .5, 1.45, 12.3, 4.75)
    d.callout(s, f"EBITDA rises by ₹{f['egain']} crore a year in the replay, after wear and platform cost.")

    s = d.slide("We stress-tested it, and we know where it breaks",
                f"Ten percent more demand gives {f['r_d10']}%. The FY23 price crisis, using real prices, "
                f"gives {f['r_crisis']}%. A demand slump hurts the southern margins. Charger outages "
                "barely matter, because the grid binds first.", "17 full-year scenarios")
    d.image(s, "11_stress", .4, 1.35, 8.9, 5.85)
    d.box(s, 9.45, 1.6, 3.4, 5.1, GREY)
    d.text(s, 9.65, 1.8, 3.1, .4, "Triggers and responses", 17, NAVY, True)
    d.text(s, 9.65, 2.4, 3.1, 4.3, ["Demand growth: upgrade connections",
                                    "Price shock: hedge evening volume",
                                    "Demand slump: renegotiate take-or-pay",
                                    "Forecast drift: retrain and widen scenarios",
                                    "Outages: grid, not chargers, binds first"], 15, bullet=True)

    s = d.slide("Under uncertainty, the grid upgrade protects reliability",
                f"All three goals hold together in {f['p_all']}% of runs with software alone and "
                f"{f['p_all_u']}% with the upgrade. Margin and reliability pull against each other as "
                "demand moves. Presenting only the base case would hide this.", f"{f['mc_n']} Monte Carlo runs")
    d.table(s, [["Probability of meeting", "AI system", "AI + upgrade"],
                ["Reliability ≥ 89.7%", f"{f['p_rel']}%", f"{f['p_rel_u']}%"],
                ["Losses ≤ 8%", f"{f['p_loss']}%", f"{f['p_loss_u']}%"],
                ["Every metro > 12% EBITDA", f"{f['p_mar']}%", f"{f['p_mar_u']}%"],
                ["All three together", f"{f['p_all']}%", f"{f['p_all_u']}%"]],
            2.2, 1.4, 8.9, [4, 2, 2], .36, 14, 2)
    d.image(s, "12_montecarlo", 1.0, 3.35, 11.3, 3.0)
    d.callout(s, f"The AI beat the status quo on both reliability and EBITDA in {f['p_better']}% of the {f['mc_n']} runs.", 6.45, .6)

    s = d.slide("It scales from 5 to 160 clusters on one CPU core",
                "The day-ahead program covers the whole network and the hourly controller is independent "
                "per metro, so it scales out and fails in isolation. This proves computational scale. It "
                "doesn't prove demand in new cities.", "Scalability")
    d.image(s, "13_scalability", .4, 1.5, 12.5, 4.5)
    d.callout(s, f"160 clusters (38 GW): day-ahead plan in {f['t_160']} s; hourly decisions in milliseconds per metro.")

    s = d.slide("The investment survives a large haircut",
                f"Even at a quarter of the simulated gain, NPV is {f['npv_q']} crore and payback "
                f"{f['payback_q']} months. It only turns marginal if that haircut is combined with "
                "crediting the whole bid fix to today's operation. Upgrade cost is an assumption to "
                "confirm with DISCOMs.", "Economic feasibility")
    d.image(s, "14_economics", .4, 1.45, 12.5, 4.7)
    d.callout(s, f"Recommended case: ₹{f['capex']} cr capital, ₹{f['npv']} cr five-year NPV, "
                 f"{f['payback']}-month payback.")

    s = d.slide("Deploy in gates, with a human on every bid",
                "Nothing controls real assets until it has beaten the current process in shadow mode. "
                "Edge controllers keep the last safe schedule if the cloud link fails.", "Implementation")
    d.table(s, [["Phase", "Months", "What goes live", "Gate"],
                ["0. Prove the baseline", "0–1", "Bid, fill, loss and standby audit", "Reproduced within 2 points"],
                ["1. Shadow mode", "2–3", "Forecasts and advisory bids", "Beats today for 30 days"],
                ["2. Bidding", "3–5", "Two-step bids with sign-off", "Fewer unfilled hours"],
                ["3. Storage", "4–7", "Bengaluru MPC and module sleep", "Losses down 1.5 points"],
                ["4. Balancing and pricing", "6–9", "Transfers, A/B-tested tariffs", "Margin up, complaints stable"],
                ["5. Scale", "6–12", "All metros and grid upgrade", "Goals met for 60 days"]],
            .6, 1.6, 12.1, [3.1, 1.2, 4.3, 3.5], .62, 16)
    d.callout(s, "Guardrails: 5% reserve, ±20% band, no bid inflation, safe fallback, full audit log.")

    s = d.slide("Approve a 90-day baseline audit and shadow pilot",
                "Close on the decision. We're not asking anyone to trust a simulation. We're asking for "
                "the data to prove or disprove it, with a clear gate before control or capital is committed.",
                "The decision")
    for i, (head, body) in enumerate((
            ("What we built", ["Walk-forward ML forecasts", "Stochastic bidding and pricing",
                               "Hourly storage controller", "Simulator, tests, live dashboard"]),
            ("What is not yet proven", ["Real charging-log accuracy", "Today's actual bid rule",
                                        "Price elasticity", "Module sleep on deployed hardware"]),
            ("What we ask for", ["12 months of bids and meter data", "Two traders for shadow mode",
                                 "One pilot metro", "Connection applications in Delhi and Mumbai"]))):
        x = .6 + 4.12 * i
        d.box(s, x, 1.7, 3.9, 4.3, TINT if i == 2 else GREY)
        d.text(s, x + .25, 1.95, 3.5, .5, head, 20, NAVY, True)
        d.text(s, x + .25, 2.65, 3.45, 3.2, body, 17, bullet=True)
    d.callout(s, "Decide on capital at day 90, using the company's own data.")

    s = d.slide("Backup: what the result depends on",
                "If asked whether this is tuned: calibration used the status quo only, and settings were "
                "chosen on FY25. The bid rule is the most influential unknown.", "Appendix")
    d.table(s, [["Question", "Answer"],
                ["How was the baseline set?", "Three parameters fitted on the status quo only: 78% reliability, 10% losses, 12% EBITDA"],
                ["What if bids are already at the cap?", f"Status quo would be {f['r_cap']}%, and the AI gain about {f['gain_cap']} points"],
                ["What if forecasts are twice as bad?", f"Reliability {f['r_err']}%, weakest margin {f['mm_err']}%"],
                ["What if prices repeat FY23?", f"Reliability {f['r_crisis']}%, weakest margin {f['mm_crisis']}%"],
                ["What if modules cannot sleep?", f"Losses {f['l_nosleep']}%, so the loss goal is missed"],
                ["How close to the ceiling?", f"Perfect foresight gives {f['r6']}% reliability, the AI {f['r5']}%"],
                ["How is it verified?", "43 automated tests: energy balance, limits, band, no look-ahead"]],
            .6, 1.6, 12.1, [4.2, 7.9], .65, 16)

    dest = ROOT / "submission" / "Presentation.pptx"
    d.p.save(dest)
    return dest


if __name__ == "__main__":
    print(build())

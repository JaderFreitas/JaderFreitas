"""Refresh an aggregate contribution banner using the public GitHub profile calendar.

No personal access token, repository names, or private repository contents are requested.
If the calendar cannot be parsed or validated, the previous image is kept unchanged.
"""
from datetime import date, timedelta, datetime, timezone
from html.parser import HTMLParser
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen
import re
import math
import xml.etree.ElementTree as ET

USER = "JaderFreitas"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "activity.svg"

class CalendarParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cells, self.tips = {}, {}
        self.tip = None
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and attrs.get("id", "").startswith("contribution-day-component-") and attrs.get("data-date"):
            self.cells[attrs["id"]] = attrs["data-date"]
        if tag == "tool-tip" and attrs.get("for", "").startswith("contribution-day-component-"):
            self.tip = attrs["for"]
            self.tips[self.tip] = ""
    def handle_data(self, data):
        if self.tip is not None:
            self.tips[self.tip] += data
    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.tip = None

def parse_calendar(body, today):
    parser = CalendarParser()
    parser.feed(body)
    series = {}
    for identifier, iso in parser.cells.items():
        day = date.fromisoformat(iso)
        label = parser.tips.get(identifier, "").strip()
        if label.startswith("No contributions"):
            count = 0
        else:
            match = re.match(r"(\d[\d,]*) contributions? on ", label)
            if not match:
                raise ValueError(f"Missing or invalid count for {iso}")
            count = int(match.group(1).replace(",", ""))
        if day in series:
            raise ValueError(f"Duplicate date {iso}")
        series[day] = count
    days = sorted(series)
    if not 365 <= len(days) <= 367:
        raise ValueError("Expected a complete rolling-year calendar")
    if days[-1] not in (today, today - timedelta(days=1)):
        raise ValueError("Calendar is stale or unexpectedly dated")
    if any(b-a != timedelta(days=1) for a,b in zip(days, days[1:])):
        raise ValueError("Calendar is not contiguous")
    return [(day,series[day]) for day in days]

def get_public_calendar():
    req = Request(f"https://github.com/users/{USER}/contributions", headers={"User-Agent":"JaderFreitas-profile-refresh/1.0","Accept-Language":"en-US"})
    with urlopen(req,timeout=20) as resp:
        body = resp.read(2_000_001)
    if len(body) > 2_000_000:
        raise ValueError("Unexpectedly large response")
    return parse_calendar(body.decode("utf-8"),datetime.now(timezone.utc).date())

def validate_overlap(previous_svg, series):
    """Avoid replacing an approved authenticated snapshot with a public-only
    calendar that silently omits most historical activity.
    Compare overlapping historical dates, excluding three recent days, for
    ordinary late-arriving contributions and the rolling window boundary.
    """
    before = {}
    for el in ET.fromstring(previous_svg).iter():
        if el.tag == "{http://www.w3.org/2000/svg}title" and el.text:
            match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}): (\d+) contributions", el.text)
            if match:
                before[date.fromisoformat(match.group(1))] = int(match.group(2))
    if not before:
        raise ValueError("Existing graphic lacks a verifiable daily calendar")
    cutoff = series[-1][0] - timedelta(days=3)
    common = [(before[d],n) for d,n in series if d<=cutoff and d in before]
    prior = sum(a for a,b in common)
    revised = sum(min(a,b) for a,b in common)
    if prior>=50 and revised<prior*0.8:
        raise ValueError("Public calendar differs materially from the approved overlapping history; keeping the previous graphic. Review contribution visibility before refreshing.")

def text(x,y,value,size=20,color="#b6cbd3",weight=400,anchor="start"):
    return f'<text x="{x}" y="{y}" fill="{color}" font-family="Arial,Helvetica,sans-serif" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>'

def line(x1,y1,x2,y2):
    return f'<path d="M{x1} {y1}L{x2} {y2}" stroke="#6e9299" stroke-opacity=".27" fill="none"/>'

def render(series):
    start,end = series[0][0],series[-1][0]
    # Align weeks to Sunday, including partial first and final weeks.
    offset = (start.weekday()+1)%7
    counts = [0]*offset+[c for _,c in series]
    weeks = [sum(counts[i:i+7]) for i in range(0,len(counts),7)]
    total = sum(c for _,c in series)
    active = sum(c>0 for _,c in series)
    streak = max(map(len,"".join("1" if c else "0" for _,c in series).split("0")))
    groups=len(weeks)
    axis_max=max(4,math.ceil(max(weeks)/4))
    magnitude=10**math.floor(math.log10(axis_max))
    step=next(k*magnitude for k in (1,2,2.5,5,10) if k*magnitude>=axis_max)
    max_y=step*4
    hscale=160/max_y
    label=f"{total:,} contributions; {active} active days; longest streak {streak} days. {start.isoformat()} to {end.isoformat()}."
    s=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 595" role="img" aria-label="{escape(label,quote=True)}"><title>Development activity — Jader Freitas</title>']
    s.append('''<defs>
<clipPath id="act-clip"><rect width="1280" height="595" rx="28"/></clipPath>
<radialGradient id="act-bg" cx="85%" cy="24%" r="90%"><stop stop-color="#1b3c43"/><stop offset=".45" stop-color="#112933"/><stop offset="1" stop-color="#09141d"/></radialGradient>
<linearGradient id="act-bar" x1="0" y1="1" x2="0" y2="0"><stop stop-color="#246b64"/><stop offset="1" stop-color="#79e2c7"/></linearGradient>
<linearGradient id="act-strong" x1="0" y1="1" x2="0" y2="0"><stop stop-color="#31897b"/><stop offset="1" stop-color="#b1fae1"/></linearGradient>
<radialGradient id="act-atmosphere"><stop stop-color="#55eacf" stop-opacity=".12"/><stop offset="1" stop-color="#55eacf" stop-opacity="0"/></radialGradient>
</defs><style>
.act-week{transform-box:fill-box;transform-origin:center bottom;animation:act-reveal 1.35s cubic-bezier(.2,.7,.25,1) both}
.act-peak-light{opacity:0;animation:act-peak 2.8s ease-in-out 1.7s 1 both}
.act-live-cell{animation:act-wave .95s ease-in-out 1 both}
.act-ambient{animation:act-atmos 5.5s ease-in-out 1 both;opacity:.38}
@keyframes act-reveal{0%{transform:scaleY(.09);opacity:.5}100%{transform:scaleY(1);opacity:1}}
@keyframes act-peak{0%,100%{opacity:0}50%{opacity:.58}}
@keyframes act-wave{0%,100%{filter:none}50%{filter:brightness(1.55)}}
@keyframes act-atmos{0%,100%{opacity:.38}45%{opacity:.85}}
@media(prefers-reduced-motion:reduce){.act-week,.act-peak-light,.act-live-cell,.act-ambient{animation:none!important;transform:none}.act-peak-light{opacity:0}}
</style><g clip-path="url(#act-clip)"><rect width="1280" height="595" fill="url(#act-bg)"/><ellipse class="act-ambient" cx="993" cy="124" rx="493" ry="280" fill="url(#act-atmosphere)"/><path d="M64 45H92" stroke="#79e8d0" stroke-width="3" stroke-linecap="round"/>''')
    s += [text(105,51,"GITHUB ACTIVITY",19,"#9de5d9",700),
          text(1216,51,f"{start:%b %d, %Y} — {end:%b %d, %Y}".upper(),17,"#a5c1c5",anchor="end")]
    for x,val,lab in [(62,f"{total:,}","Contributions"),(490,active,"Active days"),(874,f"{streak} days","Longest streak")]:
        s += [text(x,126,val,65,"#edf9f5",700),text(x+2,157,lab,22,"#a8cfca")]
    s += [line(451,81,451,161),line(835,81,835,161),line(63,182,1216,182),
          text(63,216,"Weekly contribution volume",24,"#d8eae8",700),
          text(1216,216,f"Peak week · {max(weeks):,}",19,"#9de5d9",700,"end")]
    x0, dx, ybase = 113,1098/groups,390
    for i in range(5):
        v=step*i;y=ybase-v*hscale
        s += [line(x0,y,1213,y),text(97,y+6,f"{v:g}",16,"#8ca6b3",anchor="end")]
    for i,c in enumerate(weeks):
        if not c: continue
        x=x0+i*dx+2; y=ybase-c*hscale; w=13
        color="act-strong" if c==max(weeks) else "act-bar"
        s.append(f'<g class="act-week" style="animation-delay:{i*.018:.3f}s"><title>{c} contributions in this week</title><rect x="{x:.2f}" y="{y:.2f}" width="{w}" height="{c*hscale:.2f}" rx="1.5" fill="url(#{color})"/><path d="M{x:.2f} {y:.2f}l4 -3h{w}l-4 3Z" fill="#a5f0d7"/><path d="M{x+w:.2f} {y:.2f}l4 -3V{ybase-3:.2f}l-4 3Z" fill="#2d655d"/>')
        if c==max(weeks):
            s.append(f'<rect class="act-peak-light" x="{x+2:.2f}" y="{y:.2f}" width="2.2" height="{c*hscale:.2f}" fill="#ddfff4"/>')
        s.append("</g>")
    # Mark every second month with spacing derived from the actual date window.
    first_month=start.replace(day=1)
    months=[]
    d=first_month
    while d<=end:
        if d>=start: months.append(d)
        d=(d.replace(day=28)+timedelta(days=4)).replace(day=1)
    for d in months[::2]:
        idx=((d-start).days+offset)//7
        s.append(text(x0+idx*dx,414,d.strftime("%b").upper(),17,"#9ab6be"))
    s += [line(63,435,1216,435),text(63,463,"Daily contribution calendar",22,"#d8eae8",700)]
    palette=["#1b333b","#286059","#338478","#55bca8","#a2f3d5"]
    gx,gy,cdx,dy=74,482,1127/groups,12.5
    for i,(d,n) in enumerate(series):
        j=i+offset
        x=gx+(j//7)*cdx;y=gy+(j%7)*dy
        level=0 if n==0 else 1 if n<10 else 2 if n<35 else 3 if n<100 else 4
        effect=f' class="act-live-cell" style="animation-delay:{1.8+i*.004:.3f}s"' if n else ""
        s.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{cdx-3:.2f}" height="10.3" rx="2" fill="{palette[level]}"{effect}><title>{d.isoformat()}: {n} contributions</title></rect>')
    for i,(lab,col) in enumerate(zip(["0","1–9","10–34","35–99","100+"],palette)):
        x=735+i*96
        s += [f'<rect x="{x}" y="450" width="15" height="15" rx="2" fill="{col}"/>',text(x+21,463,lab,15,"#b3c9cf")]
    s += [text(1216,585,f"{end:%d %b %Y} · SNAPSHOT".upper(),14,"#91b1b9",anchor="end"),"</g></svg>"]
    result="\n".join(s)
    ET.fromstring(result)
    return result

if __name__=="__main__":
    series=get_public_calendar()
    if OUT.exists():
        validate_overlap(OUT.read_text(encoding="utf-8"),series)
    svg=render(series)
    temp=OUT.with_suffix(".tmp")
    temp.write_text(svg,encoding="utf-8")
    temp.replace(OUT)
    print("Validated aggregate calendar and refreshed activity.svg")

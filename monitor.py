"""今晚能熬吗 · Python 3.9+, curl"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, time, timedelta
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
CN = json.loads((ROOT/"teams.json").read_text())
BJ = ZoneInfo("Asia/Shanghai")
LEAGUES = dict(PL="英超", PD="西甲", BL1="德甲", SA="意甲", FL1="法甲", CL="欧冠")
CREDIT = "Football data provided by the Football-Data.org API"


def request(url, token=None, form=None):
    # Keep credentials out of process arguments and exception messages.
    lines = ['url = "' + url + '"']
    if token:
        lines.append('header = "X-Auth-Token: ' + token + '"')
    if form:
        lines.append('data = "' + urlencode(form) + '"')
    cmd = ["curl", "-q", "-s", "--max-time", "25", "-w", "\\n%{http_code}", "-K", "-"]
    if not form:
        cmd += ["--retry", "2"]
    result = subprocess.run(cmd, input="\n".join(lines)+"\n", text=True, capture_output=True)
    body, _, status = result.stdout.rpartition("\n")
    if result.returncode or status != "200":
        raise RuntimeError(f"请求失败 HTTP {status}, curl {result.returncode}")
    return json.loads(body)


def calendar(day):
    data = request(f"https://raw.githubusercontent.com/NateScarlet/holiday-cn/master/{day.year}.json")
    if str(data["year"]) != str(day.year) or not data["days"]:
        raise ValueError
    return {x["date"]: x["isOffDay"] for x in data["days"]}


def work_label(day, days, overrides):
    key = day.isoformat()
    if key in overrides:
        return {"work": "自定工作日", "off": "自定休息日"}[overrides[key]]
    if days is None:
        return "调休未知，按设定起床时间估算"
    if key in days:
        if days[key] is True:
            return "节假日休息"
        if days[key] is False:
            return "调休上班"
        raise ValueError
    return "周末休息" if day.weekday() >= 5 else "工作日"


def sleep_line(start, wake, cfg):
    end = start + timedelta(minutes=cfg["match_minutes"])
    mins = max(0, int((wake-end).total_seconds()//60))
    tag = "能熬" if mins >= 60*cfg["min_sleep_hours"] else "低于目标"
    return f"预计 {end:%H:%M} 结束 · 最多能睡 {mins//60}小时{mins%60:02}分 · {tag}"


def team_match(match, teams):
    names = {str(t.get(k)).casefold() for t in (match["homeTeam"], match["awayTeam"])
             for k in ("id", "name", "shortName", "tla") if t.get(k)}
    names.update(CN.get(str(t.get("id")), "").casefold() for t in (match["homeTeam"],match["awayTeam"]))
    return not teams or any(str(t).strip().casefold() in names for t in teams)


def select(rows, begin, stop, now, cfg, old):
    wake = datetime.combine(stop.date(), time.fromisoformat(cfg["wake_up"]), BJ)
    events = {}
    for m in rows:
        code = m["competition"]["code"]
        if code not in LEAGUES or not team_match(m, cfg["teams"]):
            continue
        mid = digest(str(m["id"]))
        if m["status"] in ("CANCELLED", "POSTPONED", "SCHEDULED"):
            if mid in old:
                label = {"CANCELLED":"取消","POSTPONED":"延期","SCHEDULED":"时间待定"}[m["status"]]
                name = LEAGUES[code]+" · "+" vs ".join(t.get("shortName") or t["name"]
                                                      for t in (m["homeTeam"],m["awayTeam"]))
                events[mid] = dict(name=name, at=begin.isoformat(), text=label, inactive=True,
                                   view=dict(name=display(m,code),group=0,detail=label))
            continue
        if m["status"] != "TIMED":
            continue
        start = datetime.fromisoformat(m["utcDate"].replace("Z","+00:00"))
        if start.tzinfo is None:
            raise ValueError
        start = start.astimezone(BJ)
        if start <= now or (mid not in old and not begin <= start < stop):
            continue
        name = LEAGUES[code]+" · "+" vs ".join(t.get("shortName") or t["name"]
                                              for t in (m["homeTeam"],m["awayTeam"]))
        line = sleep_line(start,wake,cfg) if begin <= start < stop else "已移出今晚时段"
        end = start + timedelta(minutes=cfg["match_minutes"])
        mins = max(0,int((wake-end).total_seconds()//60))
        view = dict(name=display(m,code), group=1 if mins >= cfg["min_sleep_hours"]*60 else 2,
                    mins=mins, end=end.strftime("%H:%M"))
        if not begin <= start < stop:
            view.update(group=0,detail=f"改至 {start:%m月%d日 %H:%M}，今晚不踢")
        events[mid] = dict(name=name, at=start.isoformat(), text=line, view=view)
    return events


def display(m, code):
    return LEAGUES[code] + " · " + " vs ".join(
        CN.get(str(t.get("id"))) or t.get("shortName") or t["name"]
        for t in (m["homeTeam"], m["awayTeam"]))


def duration(mins):
    if not mins:
        return "0分钟"
    return (f"{mins//60}小时" if mins >= 60 else "") + (f"{mins%60}分" if mins%60 else "")


def digest(value):
    # Preserve delivery fingerprints when changing only presentation.
    if isinstance(value, dict):
        value = {k:v for k,v in value.items() if k != "view"}
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def changed(events, old):
    return {k:v for k,v in events.items() if digest(v) != old.get(k)}


def title(events, old):
    rows = changed(events, old)
    if old:
        return f"今晚能熬吗？本次更新 {len(rows)} 场"
    good = sum(e["view"]["group"] == 1 for e in rows.values())
    return f"今晚能熬吗？{len(rows)} 场中有 {good} 场能睡够"


def render(events, old, header, preview):
    rows = events if preview else changed(events,old)
    if not rows:
        return ""
    blocks = [header]
    groups = [[], [], []]
    for mid,e in sorted(rows.items(),key=lambda pair:(pair[1]["at"],pair[1]["name"])):
        v = e["view"]
        prefix = "更新 · " if not preview and mid in old else ""
        if not v["group"]:
            groups[0].append(f"**{v['name']}**  \n{v['detail']}")
            continue
        start = datetime.fromisoformat(e["at"])
        when = ("次日 " if start.hour < 12 else "") + start.strftime("%H:%M")
        mins = v["mins"]
        rest = f"最多睡 **{duration(mins)}**" if mins else "**到起床时已无睡眠时间**"
        groups[v["group"]].append(
            f"**{prefix}{when}**　{v['name']}  \n预计 {v['end']} 结束 · {rest}")
    for label,items in zip(("📢 赛程变动","🟢 看完能睡够","🌙 看完睡不够"),groups):
        if items:
            blocks.extend([f"### {label} · {len(items)} 场",*items])
    return "\n\n".join(blocks+["---","均为北京时间。按每场看完就睡估算，未计入加时和点球。",CREDIT])


def deliver(events, old, header, key, path, day):
    body = render(events,old,header,False)
    if not body:
        return False
    result = request(f"https://sctapi.ftqq.com/{key}.send",
                     form=dict(title=title(events,old),desp=body))
    if result.get("code") != 0:
        raise RuntimeError("Server酱未确认接收")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(day=day,events={**old,**{k:digest(v) for k,v in events.items()}}),ensure_ascii=False,indent=2))
    tmp.replace(path)
    return True


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--env",type=Path,default=ROOT/".env")
    p.add_argument("--send",action="store_true")
    args = p.parse_args()
    if args.env.exists():
        for line in args.env.read_text(encoding="utf-8-sig").splitlines():
            k,_,v = line.partition("=")
            if k.strip() in ("FOOTBALL_DATA_TOKEN","SERVERCHAN_SENDKEY"):
                os.environ.setdefault(k.strip(),v.strip().strip("'\\\""))
    token = os.getenv("FOOTBALL_DATA_TOKEN","")
    key = os.getenv("SERVERCHAN_SENDKEY","")
    if not re.fullmatch(r"[a-zA-Z0-9._-]+",token):
        raise RuntimeError("请配置 FOOTBALL_DATA_TOKEN")
    if args.send and not re.fullmatch(r"SCT[a-zA-Z0-9_-]+",key):
        raise RuntimeError("发送需配置 Server酱 Turbo 的 SERVERCHAN_SENDKEY")
    cfg = json.loads((ROOT/"config.json").read_text())
    now = datetime.now(BJ)
    begin = datetime.combine(now.date(),time(12),BJ)
    stop = begin + timedelta(days=1)
    day = str(begin.date())
    state = ROOT/"state.json"
    saved = json.loads(state.read_text()) if args.send and state.exists() else {}
    old = saved["events"] if saved.get("day")==day else {}
    params = urlencode(dict(competitions=",".join(LEAGUES), dateFrom=day,
                            dateTo=str(stop.date()+timedelta(days=1))),safe=",")
    data = request("https://api.football-data.org/v4/matches?"+params,token)
    events = select(data["matches"],begin,stop,now,cfg,old)
    print(f"北京时间 {now:%F %R} · 查询返回 {len(data['matches'])} 场 · 今晚匹配 {len(events)} 场")
    if not events:
        return
    try:
        days = calendar(stop.date())
    except (KeyError,TypeError,ValueError,RuntimeError):
        days = None
    label = work_label(stop.date(),days,cfg["overrides"])
    header = (f"**{begin:%m月%d日} 晚间至次日上午**  \n"
              f"明天（周{'一二三四五六日'[stop.weekday()]}）{label}  \n"
              f"计划 {cfg['wake_up']} 起床 · 想睡够 {cfg['min_sleep_hours']} 小时")
    if args.send:
        print("已提交至 Server酱" if deliver(events,old,header,key,state,day) else "无新增或变更，跳过")
    else:
        print(title(events,{}))
        print(render(events,old,header,True))


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        sys.exit(str(e))
    except (OSError,KeyError,TypeError,ValueError,AttributeError):
        sys.exit("配置、状态或接口数据异常，未确认推送完成")

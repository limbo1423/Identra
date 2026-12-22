"""Local attendance log. The device's users.csv remains the source of card names."""
import csv
import sqlite3
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from random import Random

UNKNOWN = "Неизвестная карта"
RESULTS = {"ALLOWED": "Разрешено", "DENIED": "Отказано"}
EVENT_HEADER = ("Дата", "Время", "Пользователь", "UID карты", "Результат")


@dataclass(frozen=True)
class Summary:
    key: str
    total: int = 0
    allowed: int = 0
    unique: int = 0
    days: int = 0
    first: str = ""
    last: str = ""
    first_access: str = ""
    last_access: str = ""
    name: str = UNKNOWN

    @property
    def denied(self):
        return self.total-self.allowed

    @property
    def ratio(self):
        return f"{100*self.allowed/self.total:.1f}%".replace(".",",") if self.total else "—"

    @property
    def values(self):
        return self.total, self.allowed, self.denied, self.unique

    def export(self, cards):
        heading = (self.name,self.key) if cards else (datetime.fromisoformat(self.key).strftime("%d.%m.%Y"),)
        times = tuple(stamp[:19].replace("T"," ") for stamp in
                      (self.first,self.last,self.first_access,self.last_access))
        return (*heading,self.total,self.allowed,self.denied,self.ratio,
                self.days if cards else self.unique,*times)


def report_header(cards):
    head = ("Пользователь","UID карты") if cards else ("Дата",)
    return (*head,"События","Разрешено","Отказано","Доля разрешений",
            "Дней посещения" if cards else "Уникальных карт с доступом",
            "Первое событие","Последнее событие","Первый доступ","Последний доступ")


def display_name(name, state):
    return UNKNOWN if state == "DENIED" else name


def short_time(stamp, today):
    if not stamp:
        return "Нет событий"
    value = datetime.fromisoformat(stamp)
    return value.strftime("%H:%M:%S" if value.date() == today else "%d.%m.%Y  %H:%M")


def interval(days, today):
    return (today - timedelta(days=days - 1), today)


def export_rows(events):
    for stamp, uid, name, state in events:
        dt = datetime.fromisoformat(stamp)
        yield dt.strftime("%d.%m.%Y"), dt.strftime("%H:%M:%S"), display_name(name, state), uid, RESULTS[state]


def save_csv(path, header, rows):
    def safe(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(header)
        for row in rows:
            writer.writerow(map(safe, row))


class Journal:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=1)
        self.db.create_function("fold", 1, str.casefold, deterministic=True)
        self.db.execute("CREATE TABLE IF NOT EXISTS events(stamp TEXT, uid TEXT, name TEXT, result TEXT)")
        self.db.execute("CREATE INDEX IF NOT EXISTS event_time ON events(stamp)")
        self.db.execute("CREATE INDEX IF NOT EXISTS card_time ON events(uid,stamp)")

    def record(self, uid, name, state, when):
        with self.db:
            self.db.execute("INSERT INTO events VALUES(?,?,?,?)", (when.isoformat(), uid, name, state))

    @staticmethod
    def where(period=None, query="", result="", uid="", hour=None):
        parts, args = [], []
        if period:
            first, last = period
            parts.extend(["stamp>=?", "stamp<?"])
            args.extend([first.isoformat(), (last + timedelta(days=1)).isoformat()])
        if query.strip():
            parts.append("""(instr(fold(CASE result WHEN 'DENIED' THEN ? ELSE name END),?)
                            OR instr(uid,?))""")
            args.extend([UNKNOWN, query.strip().casefold(), query.strip()])
        if result:
            parts.append("result=?")
            args.append(result)
        if uid:
            parts.append("uid=?")
            args.append(uid)
        if hour is not None:
            parts.append("substr(stamp,12,2)=?")
            args.append(f"{hour:02d}")
        return (" WHERE " + " AND ".join(parts) if parts else ""), args

    def count(self, **filters):
        where, args = self.where(**filters)
        return self.db.execute("SELECT COUNT(*) FROM events" + where, args).fetchone()[0]

    def rows(self, limit=-1, offset=0, **filters):
        where, args = self.where(**filters)
        return self.db.execute("SELECT stamp,uid,name,result FROM events" + where +
                               " ORDER BY stamp DESC,rowid DESC LIMIT ? OFFSET ?", [*args, limit, offset])

    def summary(self, period):
        where, args = self.where(period)
        return self.db.execute("""SELECT count(*), count(CASE WHEN result='ALLOWED' THEN 1 END),
                                  count(DISTINCT CASE WHEN result='ALLOWED' THEN uid END)
                                  FROM events""" + where, args).fetchone()

    def breakdown(self, period, group, uid="", step=1):
        """Aggregate locally received scans. Only successful UID values count as visits."""
        first = period[0]
        where, args = self.where(period,uid=uid)
        expressions = {"card":"uid", "day":"substr(stamp,1,10)", "hour":"substr(stamp,12,2)"}
        if group == "day" and step > 1:
            expressions["day"] = """date(?, '+' || (CAST((julianday(substr(stamp,1,10))
                                  -julianday(?)) / ? AS INTEGER)*?) || ' days')"""
            args = [first.isoformat(),first.isoformat(),step,step,*args]
        # Taking the maximum timestamp + delimiter + name keeps the latest permitted
        # name even if the last scan was denied after a card had been removed.
        query = f"""SELECT {expressions[group]} AS bucket, count(*),sum(result='ALLOWED'),
                   count(DISTINCT CASE WHEN result='ALLOWED' THEN uid END),
                   count(DISTINCT CASE WHEN result='ALLOWED' THEN substr(stamp,1,10) END),
                   min(stamp), max(stamp),
                   min(CASE WHEN result='ALLOWED' THEN stamp END),
                   max(CASE WHEN result='ALLOWED' THEN stamp || char(31) || name END)
                   FROM events {where} GROUP BY bucket ORDER BY bucket"""
        for key,total,yes,unique,days,start,end,access,latest in self.db.execute(query,args):
            last, _, name = (latest or "").partition(chr(31))
            yield Summary(key,total,yes,unique,days,start,end,access or "",last,name or UNKNOWN)

    def days(self, period):
        where, args = self.where(period)
        counts = {day: (allowed, total - allowed) for day, allowed, total in self.db.execute(
            "SELECT substr(stamp,1,10),sum(result='ALLOWED'),count(*) FROM events" + where +
            " GROUP BY substr(stamp,1,10)", args)}
        first, last = period
        for n in range((last - first).days + 1):
            day = first + timedelta(days=n)
            yield day, *counts.get(day.isoformat(), (0, 0))

    def by_card(self, period=None):
        where, args = self.where(period, result="ALLOWED")
        # SQLite takes the name from the row with the most recent timestamp.
        return self.db.execute("""SELECT uid,name,count(*),count(DISTINCT substr(stamp,1,10)),
                                  MAX(stamp) FROM events""" + where + " GROUP BY uid ORDER BY 5 DESC", args)

    def seed(self, now):
        """Generate reproducible examples in a separate in-memory database only."""
        if self.db.execute("PRAGMA database_list").fetchone()[2]:
            raise ValueError("Для демо нужна база в памяти")
        users = dict(zip(
            ["1623625340", "777485667", "123", "408152063", "1890045521", "328564019",
             "1561703945", "1987360501", "2018594258", "649338571", "2661129238", "425016119"],
            ["Анна Смирнова", "Никита Петров", "Мария Орлова", "Артём Волков", "София Белова",
             "Илья Соколов", "Дарья Власова", "Кирилл Зайцев", "Полина Назарова", "Максим Попов",
             "Вера Иванова", "Денис Козлов"]))
        rng = Random(21)
        cards = list(users)
        for delta in reversed(range(30)):
            day = now.date() - timedelta(days=delta)
            if delta:
                ids = rng.choices(cards, k=rng.randint(9, 29) if day.weekday() < 5 else rng.randint(1, 6))
                ids.extend(["991287435"] * rng.randint(0, 4))
                rng.shuffle(ids)
                start = datetime.combine(day, time(8, 15))
                seconds = sorted(rng.sample(range(9 * 3600), len(ids)))
            else:
                ids = cards[1:10] + ["1357421", cards[3], cards[5], cards[4], cards[2],
                                      "991287435", cards[1], cards[0]]
                start = datetime.combine(day, time())
                end = max(0, int((now - start).total_seconds()) - 8)
                seconds = [max(0, end - int(n * min(186, end / (len(ids)-1)))) for n in reversed(range(len(ids)))]
            for uid, sec in zip(ids, seconds):
                self.record(uid, users.get(uid, "UNKNOWN"), "ALLOWED" if uid in users else "DENIED",
                            start + timedelta(seconds=sec))
        return users


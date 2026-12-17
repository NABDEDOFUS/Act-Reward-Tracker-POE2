"""Act Reward Tracker POE2: overlay tracking Path of Exile 2 (1.0) campaign permanent rewards.

Reads the game's logs/Client.txt (read-only, no game memory access) to know your zone,
and alerts when the zone holds a reward you haven't ticked yet.
Run:  python poe2_overlay.py [path\\to\\Client.txt]     Self-test:  python poe2_overlay.py --selftest
Play in Windowed Fullscreen so the overlay can sit on top of the game.
"""
import json, os, re, sys, tkinter as tk, winsound
from tkinter import filedialog

# (act, zones that trigger the alert, what to do, reward)
REWARDS = [
    (1, ["Clearfell"], "Kill Beira, use her head", "+10% cold res"),
    (1, ["Hunting Grounds"], "Kill The Crowbell, use book", "+2 passives"),
    (1, ["Freythorn"], "3 ritual altars + big altar, kill King in the Mists", "+30 Spirit"),
    (1, ["Ogham Farmlands"], "Find Una's Lute in a hut, give it to Una in town", "+2 passives"),
    (1, ["Ogham Manor"], "Psalm of Madness, kill Candlemass", "+20 life"),
    (2, ["Traitor's Passage", "Trial of the Sekhemas"], "Kill Balbala for her Barya, then clear the Trial of the Sekhemas", "+2 Ascendancy"),
    (2, ["Keth"], "Kill Kabala, Constrictor Queen", "+2 passives"),
    (2, ["Valley of the Titans"], "Place Kabala + Sun Clan relics on altar", "+1 charm slot"),
    (2, ["Deshar"], "Give the Final Letter to Shambrin (after all 3 quest lines)", "+2 passives"),
    (2, ["The Spires of Deshar", "Spires of Deshar"], "Sisters of Garukhan shrine", "+10% lightning res"),
    (3, ["Jungle Ruins"], "Kill Mighty Silverfist", "+2 passives"),
    (3, ["The Venom Crypts", "Venom Crypts"], "Bring the Corpse-snake Venom to Servi", "Pick: stun/ailment/mana regen"),
    (3, ["Chimeral Wetlands", "The Temple of Chaos", "Temple of Chaos"], "Kill Xyclucian (boss here) for the Ultimatum, then clear the Trial of Chaos", "+2 Ascendancy"),
    (3, ["Jiquani's Machinarium"], "Kill Blackjaw, use Flame Core", "+10% fire res"),
    (3, ["The Azak Bog", "Azak Bog"], "Kill Ignagduk, the Bog Witch", "+30 Spirit"),
    (3, ["Utzaal", "Aggorat"], "Take the Sacrificial Heart (Utzaal) to the Sacrificial Dais (Aggorat)", "+2 passives"),
    (4, ["Kedge Bay", "Journey's End"], "Kill Hartlin + Omniphobia, tome from Tujen", "+2 passives"),
    (4, ["Abandoned Prison"], "Open the chapel with the Chapel Key", "Flask life/mana recovery"),
    (4, ["Whakapanu Island"], "Kill the Great White One, bring its fin to Kaimana", "Kaom's/Rakiata's Lesson"),
    (4, ["Eye of Hinekora"], "Hidden room after the tests (or Navali)", "+5% mana"),
    (4, ["Halls of the Dead"], "3 tattoo tests", "+5 attr or +5% res x3"),
    (4, ["Halls of the Dead"], "Give Yama's Silver Coin to Navali", "+2 passives"),
    (5, ["The Cisterns", "Cisterns"], "Destroy Roach Nests, vial from Elwynian", "+5% life"),
    (5, ["The Grand Arena", "Grand Arena"], "Kill Thrax, return Veronica", "+2 passives"),
    (5, ["Blighted Crypt"], "Destroy Heart of the Blight, kill Revulsion", "+40 Spirit"),
    (5, ["Den of Pleasure"], "Kill Armando, the Showman", "+2 passives"),
    (6, ["Oriana's Dream"], "Kill Oriana, the Fractured", "+2 passives"),
    (6, ["Ziggurat Refuge"], "After The Beast: talk to Doryani, use book", "+2 passives"),
]

# anchored to "[INFO Client N] " so chat (which has a sender after "] ") can't fake a zone change or a reset
ZONE_RE = re.compile(r"\[INFO Client \d+\] (?:\[SCENE\] Set Source \[(.+?)\]|: You have entered (.+?)\.\s*$)")
# %APPDATA% so progress survives: a one-file exe runs from a temp folder that is wiped on exit
STATE_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "ActRewardTrackerPOE2")
STATE = os.path.join(STATE_DIR, "state.json")
LOG_GUESSES = [
    r"C:\Program Files (x86)\Steam\steamapps\common\Path of Exile 2\logs\Client.txt",
    r"C:\Program Files (x86)\Grinding Gear Games\Path of Exile 2\logs\Client.txt",
    r"C:\Program Files\Grinding Gear Games\Path of Exile 2\logs\Client.txt",
] + [rf"{d}:\{lib}\steamapps\common\Path of Exile 2\logs\Client.txt"
      for d in "CDEFG" for lib in ("SteamLibrary", r"Games\SteamLibrary", "Steam")]


def parse_zone(line):
    m = ZONE_RE.search(line)
    z = m and (m.group(1) or m.group(2))
    # the game logs "(null)" and "Act N" scenes between zones; skip them
    return z if z and z != "(null)" and not re.fullmatch(r"Act \d+", z) else None


def pending_here(zone, done):
    return [i for i, r in enumerate(REWARDS) if zone in r[1] and not done.get(str(i))]


# 1.0 logs only passive-point rewards (": You have received 2 Passive Skill Points."), not res/Spirit/life.
# reward index -> zones you can be in when the points are granted (books are often used in town)
PASSIVE_ZONES = {
    1: ["Hunting Grounds"], 3: ["Clearfell Encampment", "Ogham Farmlands"], 6: ["Keth"],
    8: ["The Ardura Caravan", "Deshar"], 10: ["Jungle Ruins"], 15: ["Aggorat", "Utzaal"],
    16: ["Kingsmarch", "Journey's End", "Kedge Bay"], 21: ["Trial of the Ancestors", "Halls of the Dead"],
    23: ["The Hideaway", "The Grand Arena"], 25: ["The Hideaway", "Den of Pleasure"],
    26: ["Oriana's Dream"], 27: ["The Ziggurat Refuge", "Ziggurat Refuge"],
}
# anchored to the line prefix so a chat message quoting this text can't fake it
PASSIVE_RE = re.compile(r"^\S+ \S+ \d+ \w+ \[INFO Client \d+\] : You have received \d+ Passive Skill Points?\.\s*$")


NEW_CHAR_ZONE = "The Riverbank"  # first zone of every new character
NEXT_TO_NEW_CHAR_ZONE = {"Clearfell Encampment", NEW_CHAR_ZONE}  # walking back / respawning there is not a new char

# 1.0 doesn't log stat rewards, so these infer them: (reward index, zone you must be in or None, regex).
# NPC lines are anchored to "[INFO Client N] Name:" so party/global/trade chat (prefixed #/$/@/%/&) can't match.
# Known limit: local chat has no prefix, so a player named exactly "Hinekora"/"Elwynian"/"BlackJaw" saying the
# NPC's line could tick that one reward. Low impact (a checkbox), accepted.
# shortcut: "entered zone X" rules assume you did the step that zone needs/serves; untick if you skipped it.
NPC = r"\[INFO Client \d+\] "
EVIDENCE = [
    (0, "Clearfell", NPC + r"Beira of the Rotten Pack: "),
    (2, "Freythorn", NPC + r"The King in the Mists: We will meet again"),
    (7, None, NPC + r"\[SCENE\] Set Source \[The Titan Grotto\]"),  # relic altar opens the Grotto
    (7, None, NPC + r"Successfully allocated passive skill id: QuestFlagRewardPassiveMedallion"),  # charm choice
    (13, "Jiquani's Machinarium", NPC + r"(?i:blackjaw)[^:]*: "),
    (14, "The Azak Bog", NPC + r"Ignagduk, the Bog Witch: "),
    (19, "Eye of Hinekora", NPC + r"Hinekora: The Ancestors see you"),
    (20, "Halls of the Dead", NPC + r"Hinekora: "),
    (24, "Blighted Crypt", NPC + r"Elwynian: Nice work!"),  # said when the Heart of the Blight dies
]
EVIDENCE = [(i, z, re.compile(rx)) for i, z, rx in EVIDENCE]
# no log line for these: tick when you leave the reward's zone (Candlemass, Spires shrine, venom, prison chapel,
# Great White One, Cisterns vial). shortcut: leaving early (portal to town) also ticks; real signal unavailable in 1.0.
LEAVE_TICK = [4, 9, 11, 17, 18, 22]


def left_zone_rewards(prev, new):
    return [i for i in LEAVE_TICK if prev in REWARDS[i][1] and new not in REWARDS[i][1]]
# ": Name (Class) is now level N" (anchored, so chat can't fake it). Party members' level-ups are logged too.
LEVEL_RE = re.compile(NPC + r": (\S+) \(([^)]+)\) is now level (\d+)")


def character(chars):
    """Your character = the name with the most level-ups this run (solo: only you). shortcut: a full-campaign
    party can make this pick a party member; the log has no line that names the local player."""
    if not chars:
        return None
    return max(chars.items(), key=lambda kv: (kv[1][0], kv[1][2]))[0]


ASC_RE = re.compile(NPC + r"Successfully allocated passive skill id: (Ascendancy\w+)")


def rewards_in_line(line, zone, done, asc):
    """Reward indices this log line proves done. asc: set of Ascendancy node ids allocated this run (updated)."""
    if PASSIVE_RE.search(line):
        todo = [i for i, zs in PASSIVE_ZONES.items() if zone in zs and not done.get(str(i))]
        return todo[:1]
    m = ASC_RE.search(line)
    if m:
        asc.add(m.group(1))  # 2 points per trial: 1+ nodes = first trial, 3+ = second
        return [i for i, n in ((5, 1), (12, 3)) if len(asc) >= n]
    return [i for i, z, rx in EVIDENCE if (z is None or z == zone) and rx.search(line)]


def section(i, done, zone, visited):
    """Where reward i goes in the list: done / here (current zone) / missed (zone already passed) / up (not reached)."""
    act, zones = REWARDS[i][0], REWARDS[i][1]
    if done.get(str(i)):
        return "done"
    if zone in zones:
        return "here"
    cur_act = max((a for a, zs, *_ in REWARDS if any(z in visited for z in zs)), default=1)
    return "missed" if act < cur_act or any(z in visited for z in zones) else "up"


def next_reward(done, zone, visited):
    """First reward to go get, not counting the zone you're in: missed ones first, then upcoming in campaign order."""
    secs = [section(i, done, zone, visited) for i in range(len(REWARDS))]
    return next((i for want in ("missed", "up") for i, sec in enumerate(secs) if sec == want), None)


def on_screen(pos):
    """Saved "+x+y", or the default if it's off every monitor (e.g. a monitor was unplugged)."""
    try:
        import ctypes
        m = ctypes.windll.user32.GetSystemMetrics  # virtual screen = all monitors together
        x, y = (int(v) for v in re.fullmatch(r"\+(-?\d+)\+(-?\d+)", pos).groups())
        if m(76) <= x < m(76) + m(78) - 50 and m(77) <= y < m(77) + m(79) - 20:
            return pos
    except (AttributeError, ValueError, OSError):
        pass
    return "+20+120"


def no_keyboard_focus(root):
    """Clicks never make the overlay the active window, so your keys keep going to the game.
    WS_EX_NOACTIVATE: mouse works, focus never moves here. WS_EX_TOOLWINDOW: no taskbar / Alt+Tab entry."""
    try:
        import ctypes
        root.update_idletasks()
        u = ctypes.windll.user32
        hwnd = u.GetParent(root.winfo_id()) or root.winfo_id()
        u.SetWindowLongW(hwnd, -20, u.GetWindowLongW(hwnd, -20) | 0x08000000 | 0x00000080)
    except (AttributeError, OSError):
        pass  # not Windows: nothing to do


def load_state():
    try:
        with open(STATE, encoding="utf-8-sig") as f:
            state = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(state, dict) or not isinstance(state.get("done", {}), dict):
        return {}  # unreadable save: start fresh, the log replay rebuilds progress
    return state


def save_state(state):
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(STATE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(STATE + ".tmp", STATE)  # atomic: a crash mid-save can't corrupt the file


class Overlay:
    def __init__(self, root, log_path, state):
        self.root, self.state = root, state
        self.done = state.setdefault("done", {})
        root.title("Act Reward Tracker POE2")
        root.overrideredirect(True)
        root.attributes("-topmost", True, "-alpha", 0.85)
        root.configure(bg="#111")
        root.geometry(on_screen(state.get("pos", "+20+120")))
        no_keyboard_focus(root)

        self.char_row = tk.Frame(root, bg="#2a2a2a")  # character name + close button
        self.char_row.pack(fill="x")
        self.char_lbl = tk.Label(self.char_row, text="", fg="#e8c766", bg="#2a2a2a", font=("Segoe UI", 9, "bold"),
                                 padx=4, anchor="w")
        self.char_lbl.pack(side="left")
        tk.Button(self.char_row, text="x", command=self.quit, bg="#2a2a2a", fg="#f99", activebackground="#2a2a2a",
                  bd=0, font=("Segoe UI", 9), pady=0, takefocus=0).pack(side="right")
        # yellow "do this here" line, shown above the zone bar only in a zone with a reward left
        self.alert = tk.Label(root, text="", fg="#111", bg="#fc3", font=("Segoe UI", 9), padx=4,
                              anchor="w", justify="left", wraplength=340)
        bar = tk.Frame(root, bg="#4b2a6b")
        self.bar = bar
        bar.pack(fill="x", after=self.char_row)
        self.zone_lbl = tk.Label(bar, text="Zone: ?", fg="#eee", bg="#4b2a6b", font=("Segoe UI", 9))
        self.zone_lbl.pack(side="left", padx=4)
        for w in (self.char_row, self.char_lbl, bar, self.zone_lbl):  # drag the window by its title bar
            w.bind("<Button-1>", lambda e: setattr(self, "_drag", (e.x_root - root.winfo_x(), e.y_root - root.winfo_y())))
            w.bind("<B1-Motion>", lambda e: root.geometry(f"+{e.x_root - self._drag[0]}+{e.y_root - self._drag[1]}"))

        self.next_lbl = tk.Label(root, text="", fg="#eee", bg="#1f3f6b", font=("Segoe UI", 9), padx=4,
                                 anchor="w", justify="left", wraplength=340)
        self.next_lbl.pack(fill="x", after=bar)
        self.listf = tk.Frame(root, bg="#111")
        self.done_btn = tk.Button(self.listf, command=self.toggle_done, takefocus=0, anchor="w", bd=0, bg="#1d3320",
                                  fg="#6d6", activebackground="#1d3320", font=("Segoe UI", 9, "bold"), padx=4)
        self.done_btn.pack(fill="x")
        self.done_f = tk.Frame(self.listf, bg="#111")  # ticked items, hidden behind the Done bar
        self.todo_f = tk.Frame(self.listf, bg="#111")
        self.up_btn = tk.Button(self.listf, command=self.toggle_up, takefocus=0, anchor="w", bd=0, bg="#3a1a1a",
                                fg="#f66", activebackground="#3a1a1a", font=("Segoe UI", 9, "bold"), padx=4)
        self.up_f = tk.Frame(self.listf, bg="#111")  # zones not reached yet, hidden behind the Upcoming bar
        self.zone = None
        self.visited = set(state.get("visited", []))
        self.vars, self.cbs, self.labels = [], [], []
        for i, (act, zones, task, reward) in enumerate(REWARDS):
            v = tk.BooleanVar(value=bool(self.done.get(str(i))))
            v.trace_add("write", lambda *_, i=i, v=v: self.tick(i, v))
            # plain labels: the log ticks items, not clicks
            self.cbs.append(tk.Label(self.listf, text=f"A{act} {zones[-1]}: {reward}", anchor="w",
                                     bg="#111", font=("Segoe UI", 9), padx=4))
            self.vars.append(v)
            self.labels.append(f"A{act} {zones[-1]}: {reward}")
        self.relayout()
        self.listf.pack(fill="x")

        self.f = open(log_path, "rb")  # binary so tell()/seek() offsets are exact
        size = os.path.getsize(log_path)
        self.f.seek(max(0, size - 300_000))  # find the zone you're in right now
        for line in self.f.readlines():
            self.zone = parse_zone(line.decode("utf-8", "replace")) or self.zone
        # catch up on rewards logged since last run (whole log the first time; restart if the log was cleared)
        off = state.get("offset", 0)
        self.f.seek(off if off <= size else 0)
        self.read_new(live=False)
        self.show(beep=False)
        self.poll()

    def read_new(self, live):
        if os.path.getsize(self.f.name) < self.f.tell():  # log was cleared: start over from its beginning
            self.f.seek(0)
        lines = self.f.readlines()
        if lines and not lines[-1].endswith(b"\n"):  # game is mid-write: leave the partial line for next time
            self.f.seek(-len(lines.pop()), os.SEEK_CUR)
        # replay starts from the zone you were in when the offset was saved, so a reward right after isn't lost
        zone = self.zone if live else self.state.get("zone")
        asc = set(self.state.get("asc", []))
        chars = self.state.setdefault("chars", {})
        for raw in lines:
            line = raw.decode("utf-8", "replace")
            z = parse_zone(line)
            if z:
                if z == NEW_CHAR_ZONE and zone not in NEXT_TO_NEW_CHAR_ZONE:  # new character: fresh list
                    asc.clear()
                    chars.clear()
                    self.visited.clear()
                    for v in self.vars:
                        v.set(False)
                for i in left_zone_rewards(zone, z):
                    if not self.vars[i].get():
                        self.vars[i].set(True)
                if live and z != zone:
                    self.zone = z
                    self.show(beep=True)
                zone = z
                self.visited.add(z)
            m = LEVEL_RE.search(line)
            if m:
                n = chars.get(m.group(1), [0, "", 0])
                chars[m.group(1)] = [n[0] + 1, m.group(2), int(m.group(3))]
            for i in rewards_in_line(line, zone, self.done, asc):
                if not self.vars[i].get():
                    self.vars[i].set(True)
        self.state["asc"] = sorted(asc)
        self.state["visited"] = sorted(self.visited)
        self.state["zone"] = zone
        self.char_lbl.config(text=character(chars) or "?")
        if lines:
            self.state["offset"] = self.f.tell()
            save_state(self.state)

    def poll(self):
        try:
            self.read_new(live=True)
        except OSError:
            pass  # log briefly unavailable (game restarting): try again next tick
        finally:
            self.root.after(500, self.poll)

    def show(self, beep):
        self.zone_lbl.config(text=f"Zone: {self.zone or '?'}")
        self.relayout()
        todo = pending_here(self.zone, self.done)
        if todo:
            self.alert.config(text="\n".join(f"! {REWARDS[i][2]}   [{REWARDS[i][3]}]" for i in todo))
            self.alert.pack(fill="x", before=self.bar)
            if beep:
                winsound.MessageBeep()
        else:
            self.alert.pack_forget()

    def tick(self, i, v):
        self.done[str(i)] = v.get()
        save_state(self.state)
        self.relayout()
        self.show(beep=False)

    def relayout(self):
        colors = {"done": "#6d6", "here": "#8cf", "missed": "#f86", "up": "#999"}
        frames = {"done": self.done_f, "here": self.todo_f, "missed": self.todo_f, "up": self.up_f}
        count = {k: 0 for k in colors}
        for order in ("here", "missed", "done", "up"):  # current zone first, then missed
            for i, (cb, v) in enumerate(zip(self.cbs, self.vars)):
                sec = section(i, self.done, self.zone, self.visited)
                if sec != order:
                    continue
                count[sec] += 1
                cb.pack_forget()
                cb.pack(in_=frames[sec], fill="x")
                cb.config(fg=colors[sec], text=("missed: " if sec == "missed" else "") + self.labels[i])
        nxt = next_reward(self.done, self.zone, self.visited)
        self.next_lbl.config(text=f"Next: {REWARDS[nxt][1][0]}  [{REWARDS[nxt][3]}]" if nxt is not None
                             else "Next: nothing left, all rewards done")
        done_open, up_open = self.state.get("done_open", False), self.state.get("up_open", False)
        self.done_btn.config(text=f"{'v' if done_open else '>'} Done ({count['done']})")
        self.up_btn.config(text=f"{'v' if up_open else '>'} Upcoming ({count['up']})")
        for w in (self.done_btn, self.done_f, self.todo_f, self.up_btn, self.up_f):
            w.pack_forget()
        if count["here"] + count["missed"]:
            self.todo_f.pack(fill="x")
        self.up_btn.pack(fill="x")
        if up_open:
            self.up_f.pack(fill="x")
        self.done_btn.pack(fill="x")  # Done sits at the bottom
        if done_open:
            self.done_f.pack(fill="x")

    def toggle_up(self):
        self.state["up_open"] = not self.state.get("up_open", False)
        save_state(self.state)
        self.relayout()

    def toggle_done(self):
        self.state["done_open"] = not self.state.get("done_open", False)
        save_state(self.state)
        self.relayout()

    def quit(self):
        self.state["pos"] = f"+{self.root.winfo_x()}+{self.root.winfo_y()}"
        save_state(self.state)
        self.root.destroy()


def selftest():
    assert parse_zone("2026/12/17 10:00:00 123 abc [INFO Client 42] [SCENE] Set Source [Clearfell]") == "Clearfell"
    assert parse_zone("2026/12/17 10:00:00 123 abc [INFO Client 42] [SCENE] Set Source [(null)]") is None
    assert parse_zone("2026/12/17 10:00:00 123 abc [INFO Client 42] : You have entered The Azak Bog.") == "The Azak Bog"
    assert parse_zone("2026/12/17 10:00:00 [INFO Client 42] @From Bob: hi") is None
    assert parse_zone("2026/12/17 14:07:46 5997515 775ae813 [INFO Client 5996] [SCENE] Set Source [Act 3]") is None
    assert [REWARDS[i][3] for i in pending_here("Halls of the Dead", {})] == ["+5 attr or +5% res x3", "+2 passives"]
    assert len(pending_here("Halls of the Dead", {"20": True})) == 1
    assert pending_here("Clearfell Encampment", {}) == []
    real = "2026/12/12 17:51:23 5933015 775ae813 [INFO Client 5996] : You have received 2 Passive Skill Points.\r\n"
    assert PASSIVE_RE.search(real)
    assert not PASSIVE_RE.search(real.replace("2 Passive", "2 Weapon Set Passive"))
    assert not PASSIVE_RE.search("2026/12/12 17:51:23 5933015 775ae813 [INFO Client 5996] #Troll: "
                                 "[INFO Client 1] : You have received 2 Passive Skill Points.")
    a = set()
    assert rewards_in_line(real, "Hunting Grounds", {}, a) == [1]
    assert rewards_in_line(real, "Hunting Grounds", {"1": True}, a) == []  # repeat: no reset, nothing
    assert rewards_in_line(real, "The Hideaway", {"23": True}, a) == [25]
    assert rewards_in_line(real, "Clearfell", {}, a) == []
    p = "2026/12/16 14:48:02 1 abc [INFO Client 9] "
    assert rewards_in_line(p + "Beira of the Rotten Pack: Invader!", "Clearfell", {}, a) == [0]
    assert rewards_in_line(p + "#Troll: Beira of the Rotten Pack: Invader!", "Clearfell", {}, a) == []
    assert rewards_in_line(p + "The King in the Mists: We will meet again...", "Crux of Nothingness", {}, a) == []
    assert rewards_in_line(p + "BlackJaw: Blackjaw... awakens.", "Jiquani's Machinarium", {}, a) == [13]
    assert rewards_in_line(p + "[SCENE] Set Source [The Titan Grotto]", "The Titan Grotto", {}, a) == [7]
    asc_line = p + "Successfully allocated passive skill id: AscendancyDuelist2Small3, name: Companion Damage"
    assert rewards_in_line(asc_line, "x", {}, a) == [5]
    assert rewards_in_line(asc_line, "x", {}, a) == [5]  # same node again (respec) doesn't count twice
    assert rewards_in_line(p + "Successfully allocated passive skill id: life_leech5_, name: Life Leech", "x", {}, a) == []
    assert section(1, {"1": True}, "x", set()) == "done"
    assert section(0, {}, "Clearfell", set()) == "here"
    assert section(14, {}, "Chimeral Wetlands", {"The Azak Bog"}) == "missed"
    assert section(0, {}, "Keth", {"Keth"}) == "missed"  # earlier act than where you are
    assert section(27, {}, "Keth", {"Keth"}) == "up"
    assert left_zone_rewards("The Venom Crypts", "Jungle Ruins") == [11]
    assert left_zone_rewards("The Venom Crypts", "The Venom Crypts") == []
    assert left_zone_rewards("Clearfell", "The Grelwood") == []
    assert next_reward({}, "Clearfell", {"Clearfell"}) == 1  # Beira is "here", so next is the Crowbell
    assert next_reward({str(i): True for i in range(28)}, "x", set()) is None
    assert parse_zone("2026/12/17 10:00:00 1 a [INFO Client 4] #Troll: [SCENE] Set Source [The Riverbank]") is None
    assert parse_zone("2026/12/17 10:00:00 1 a [INFO Client 4] #Troll: You have entered The Riverbank.") is None
    assert rewards_in_line(p + "#x: [SCENE] Set Source [The Titan Grotto]", "The Titan Grotto", {}, a) == []
    assert on_screen("+20+120") == "+20+120" and on_screen("+99999+99999") == "+20+120" and on_screen("junk") == "+20+120"
    lv = p + ": IZI (Knight) is now level 5"
    assert LEVEL_RE.search(lv).groups() == ("IZI", "Knight", "5")
    assert not LEVEL_RE.search(p + "#Troll: IZI (Knight) is now level 99")
    assert character({"IZI": [9, "Knight", 38], "Pal": [2, "Witch", 12]}) == "IZI"
    assert character({}) is None
    print("selftest ok")


LOG_TAIL = os.path.join("Path of Exile 2", "logs", "Client.txt")


def steam_library_logs():
    """Client.txt in every Steam library listed in Steam's libraryfolders.vdf."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            steam = winreg.QueryValueEx(k, "SteamPath")[0]
        with open(os.path.join(steam, "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="replace") as f:
            libs = re.findall(r'"path"\s+"([^"]+)"', f.read())
    except OSError:
        return
    for lib in libs:
        p = os.path.join(lib.replace("\\\\", "\\"), "steamapps", "common", LOG_TAIL)
        if os.path.isfile(p):
            yield p


def search_drives(max_depth=5):
    """Last resort before asking: look for ...\\Path of Exile 2\\logs\\Client.txt on every drive, a few folders deep."""
    skip = {"windows", "$recycle.bin", "system volume information", "programdata", "appdata", "node_modules"}
    for d in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        root = f"{d}:\\"
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, _ in os.walk(root):
            if os.path.basename(dirpath) == "Path of Exile 2" and os.path.isfile(os.path.join(dirpath, "logs", "Client.txt")):
                return os.path.join(dirpath, "logs", "Client.txt")
            if dirpath.count(os.sep) >= max_depth:
                dirnames[:] = []
            else:
                dirnames[:] = [n for n in dirnames if n.lower() not in skip]
    return None


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit()
    state = load_state()
    root = tk.Tk()
    path = next((p for p in sys.argv[1:] + [state.get("log", "")] + LOG_GUESSES if p and os.path.isfile(p)), None)
    path = path or next(steam_library_logs(), None) or search_drives()
    if not path:
        path = filedialog.askopenfilename(title="Pick Path of Exile 2\\logs\\Client.txt",
                                          filetypes=[("Client.txt", "Client.txt"), ("All", "*.*")])
        if not path:
            sys.exit("No Client.txt picked.")
    state["log"] = path
    try:
        Overlay(root, path, state)
    except OSError as e:
        from tkinter import messagebox
        messagebox.showerror("Act Reward Tracker POE2", f"Can't read the game log:\n{path}\n\n{e}")
        sys.exit(1)
    root.mainloop()

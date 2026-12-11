"""Cashier Game: build exact change for 199 customers in 10 minutes.

All money values are integer cents internally to avoid floating-point errors.
"""

import json
import os
import random
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

# ---------------------------------------------------------------- config
WIDTH, HEIGHT = 1280, 800
FPS = 120
TIME_LIMIT = 600.0
GOAL = 199
MAX_PER_DENOM = 10
GROUP_SIZE = 5

BASE_DIR = Path(__file__).resolve().parent
MONEY_DIR = BASE_DIR / "assets" / "money"
KEYBINDS_FILE = BASE_DIR / "keybinds.json"

BG = (14, 16, 20)
PANEL = (24, 27, 33)
PANEL_EDGE = (52, 58, 68)
SLOT_BG = (32, 36, 44)
SLOT_HOVER = (120, 200, 160)
TEXT = (238, 240, 244)
DIM = (128, 136, 148)
ACCENT = (96, 210, 150)
WARN = (244, 96, 96)
GOLD = (244, 204, 96)


@dataclass(frozen=True)
class Denom:
    id: str
    cents: int
    label: str
    kind: str  # "bill" or "coin"


DENOMS = [
    Denom("bill_20", 2000, "$20", "bill"),
    Denom("bill_10", 1000, "$10", "bill"),
    Denom("bill_5", 500, "$5", "bill"),
    Denom("bill_1", 100, "$1", "bill"),
    Denom("coin_25", 25, "25¢", "coin"),
    Denom("coin_10", 10, "10¢", "coin"),
    Denom("coin_5", 5, "5¢", "coin"),
    Denom("coin_1", 1, "1¢", "coin"),
]
DENOM_BY_ID = {d.id: d for d in DENOMS}
MAX_TARGET = MAX_PER_DENOM * sum(d.cents for d in DENOMS)

ACTIONS = [d.id for d in DENOMS] + ["undo", "clear", "submit"]
ACTION_LABELS = {
    "bill_20": "$20 bill",
    "bill_10": "$10 bill",
    "bill_5": "$5 bill",
    "bill_1": "$1 bill",
    "coin_25": "Quarter ($0.25)",
    "coin_10": "Dime ($0.10)",
    "coin_5": "Nickel ($0.05)",
    "coin_1": "Penny ($0.01)",
    "undo": "Undo last item",
    "clear": "Clear tray",
    "submit": "Submit answer",
}
DEFAULT_KEYS = {
    "bill_20": pygame.K_q,
    "bill_10": pygame.K_w,
    "bill_5": pygame.K_e,
    "bill_1": pygame.K_r,
    "coin_25": pygame.K_u,
    "coin_10": pygame.K_i,
    "coin_5": pygame.K_o,
    "coin_1": pygame.K_p,
    "undo": pygame.K_n,
    "clear": pygame.K_b,
    "submit": pygame.K_SPACE,
}

BILL_COLORS = {
    "bill_20": ((176, 210, 176), (30, 72, 44)),
    "bill_10": ((222, 204, 156), (92, 62, 22)),
    "bill_5": ((196, 186, 222), (56, 40, 96)),
    "bill_1": ((206, 214, 200), (44, 60, 44)),
}
COIN_COLORS = {
    "coin_25": ((200, 204, 212), (40, 44, 52)),
    "coin_10": ((214, 218, 226), (40, 44, 52)),
    "coin_5": ((176, 180, 188), (36, 40, 48)),
    "coin_1": ((190, 118, 60), (52, 26, 8)),
}
COIN_RADIUS = {"coin_25": 34, "coin_10": 25, "coin_5": 30, "coin_1": 27}
TRAY_COIN_SCALE = 0.65
DRAWER_BILL_SIZE = (200, 92)  # drawn horizontally, rotated into the drawer
TRAY_BILL_SIZE = (130, 58)


# ---------------------------------------------------------------- pure logic
def format_cents(cents):
    return f"${cents // 100:,}.{cents % 100:02d}"


def format_clock(seconds):
    tenths = int(max(0.0, seconds) * 10)
    minutes, rem = divmod(tenths, 600)
    return f"{minutes}:{rem // 10:02d}.{rem % 10}"


def generate_target(rng, previous=None):
    """Random amount in [1, MAX_TARGET] cents. Every value in that range is
    reachable with at most MAX_PER_DENOM of each denomination."""
    while True:
        target = rng.randint(1, MAX_TARGET)
        if target != previous:
            return target


class Register:
    """Tracks what has been pulled from the drawer into the change tray."""

    def __init__(self):
        self.counts = {d.id: 0 for d in DENOMS}
        self.history = []

    def remaining(self, denom_id):
        return MAX_PER_DENOM - self.counts[denom_id]

    def add(self, denom_id):
        if self.remaining(denom_id) <= 0:
            return False
        self.counts[denom_id] += 1
        self.history.append(denom_id)
        return True

    def undo(self):
        if not self.history:
            return False
        self.counts[self.history.pop()] -= 1
        return True

    def clear(self):
        for denom_id in self.counts:
            self.counts[denom_id] = 0
        self.history.clear()

    def total(self):
        return sum(DENOM_BY_ID[i].cents * n for i, n in self.counts.items())


def rebind(binds, action, key):
    """Return new binds with action set to key, swapping with any action that
    already used that key."""
    new = dict(binds)
    for other, other_key in binds.items():
        if other != action and other_key == key:
            new[other] = binds[action]
    new[action] = key
    return new


def load_keybinds(path=KEYBINDS_FILE):
    binds = dict(DEFAULT_KEYS)
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return binds
    if not isinstance(data, dict):
        return binds
    for action in ACTIONS:
        value = data.get(action)
        if isinstance(value, int) and not isinstance(value, bool):
            binds[action] = value
    if len(set(binds.values())) != len(binds):
        return dict(DEFAULT_KEYS)
    return binds


def save_keybinds(binds, path=KEYBINDS_FILE):
    try:
        Path(path).write_text(json.dumps(binds, indent=2), encoding="utf-8")
    except OSError:
        pass


def key_label(key):
    name = pygame.key.name(key)
    if name == "space":
        return "SPC"
    return name.upper() if len(name) <= 3 else name[:3].upper()


# ---------------------------------------------------------------- rendering helpers
class FontBook:
    FACES = "segoeui,arial,helvetica"
    MONO = "consolas,menlo,couriernew,monospace"

    def __init__(self):
        self.cache = {}

    def get(self, size, bold=False, mono=False):
        key = (size, bold, mono)
        if key not in self.cache:
            face = self.MONO if mono else self.FACES
            self.cache[key] = pygame.font.SysFont(face, size, bold=bold)
        return self.cache[key]


def blit_text(surface, font, text, color, pos, anchor="topleft"):
    img = font.render(text, True, color)
    rect = img.get_rect(**{anchor: pos})
    surface.blit(img, rect)
    return rect


MONEY_FILES = {
    "bill_20": "20_dollar_bill.png",
    "bill_10": "10_dollar_bill.png",
    "bill_5": "5_dollar_bill.png",
    "bill_1": "1_dollar_bill.png",
    "coin_25": "quarter_front.png",
    "coin_10": "dime_front.png",
    "coin_5": "nickel_front.png",
    "coin_1": "penny_front.png",
}


class MoneyArt:
    """Builds and caches bill and coin surfaces. Uses the PNGs in assets/money
    named in MONEY_FILES when present, otherwise draws them."""

    def __init__(self, fonts):
        self.fonts = fonts
        self.cache = {}
        self.images = {}
        for d in DENOMS:
            path = MONEY_DIR / MONEY_FILES[d.id]
            if path.is_file():
                try:
                    self.images[d.id] = pygame.image.load(str(path)).convert_alpha()
                except pygame.error:
                    pass

    def bill(self, denom, size, vertical=False):
        key = ("bill", denom.id, size, vertical)
        if key not in self.cache:
            w, h = size
            img = self.images.get(denom.id)
            if img is not None:
                surf = pygame.transform.smoothscale(img, (w, h))
            else:
                surf = self._draw_bill(denom, w, h)
            self.cache[key] = pygame.transform.rotate(surf, 90) if vertical else surf
        return self.cache[key]

    def coin(self, denom, radius):
        key = ("coin", denom.id, radius)
        if key not in self.cache:
            img = self.images.get(denom.id)
            if img is not None:
                surf = pygame.transform.smoothscale(img, (radius * 2, radius * 2))
            else:
                surf = self._draw_coin(denom, radius)
            self.cache[key] = surf
        return self.cache[key]

    def _draw_bill(self, denom, w, h):
        paper, ink = BILL_COLORS[denom.id]
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        rect = surf.get_rect()
        pygame.draw.rect(surf, paper, rect, border_radius=4)
        pygame.draw.rect(surf, ink, rect, width=1, border_radius=4)
        inset = max(3, h // 12)
        pygame.draw.rect(surf, ink, rect.inflate(-inset * 2, -inset * 2), width=1, border_radius=3)
        oval = pygame.Rect(0, 0, int(w * 0.34), int(h * 0.7))
        oval.center = rect.center
        pygame.draw.ellipse(surf, tuple(min(255, c + 24) for c in paper), oval)
        pygame.draw.ellipse(surf, ink, oval, width=1)
        big = self.fonts.get(max(10, int(h * 0.42)), bold=True)
        blit_text(surf, big, denom.label, ink, rect.center, "center")
        small = self.fonts.get(max(8, int(h * 0.22)), bold=True)
        num = denom.label[1:]
        pad = inset + 3
        blit_text(surf, small, num, ink, (pad, pad))
        blit_text(surf, small, num, ink, (w - pad, h - pad), "bottomright")
        return surf

    def _draw_coin(self, denom, radius):
        face, ink = COIN_COLORS[denom.id]
        size = radius * 2
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        c = (radius, radius)
        pygame.draw.circle(surf, tuple(max(0, v - 50) for v in face), c, radius)
        pygame.draw.circle(surf, face, c, radius - 2)
        pygame.draw.circle(surf, tuple(max(0, v - 30) for v in face), c, int(radius * 0.8), width=1)
        font = self.fonts.get(max(9, int(radius * 0.62)), bold=True)
        blit_text(surf, font, denom.label, ink, c, "center")
        return surf


# ---------------------------------------------------------------- game
class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("Cashier Game")
        self.clock = pygame.time.Clock()
        self.fonts = FontBook()
        self.art = MoneyArt(self.fonts)
        self.rng = random.Random()
        self.keybinds = load_keybinds()
        self.badge_cache = {}
        self.running = True
        self.options_open = False
        self.rebinding = None
        self._build_layout()
        self.reset()

    # ------------------------------------------------ layout
    def _build_layout(self):
        self.options_btn = pygame.Rect(WIDTH - 150, 28, 126, 42)
        self.drawer = pygame.Rect(24, 140, 560, 636)
        inner = self.drawer.inflate(-24, -24)
        self.drawer_inner = inner
        slot_w, gap = 124, 12
        self.slots = {}
        for i, d in enumerate(DENOMS):
            col = i % 4
            x = inner.left + 2 + col * (slot_w + gap)
            if d.kind == "bill":
                self.slots[d.id] = pygame.Rect(x, inner.top + 10, slot_w, 300)
            else:
                self.slots[d.id] = pygame.Rect(x, inner.top + 328, slot_w, 274)
        self.tray = pygame.Rect(608, 140, 648, 560)
        btn_w, btn_y = 200, 716
        self.buttons = {
            "undo": pygame.Rect(608, btn_y, btn_w, 56),
            "clear": pygame.Rect(832, btn_y, btn_w, 56),
            "submit": pygame.Rect(1056, btn_y, btn_w, 56),
        }
        self.play_again_btn = pygame.Rect(0, 0, 240, 56)
        self.play_again_btn.center = (WIDTH // 2, 600)
        self.options_panel = pygame.Rect(330, 90, 620, 630)
        self.option_rows = {
            action: pygame.Rect(self.options_panel.left + 30, self.options_panel.top + 80 + i * 42, 560, 36)
            for i, action in enumerate(ACTIONS)
        }
        self.reset_keys_btn = pygame.Rect(self.options_panel.left + 30, self.options_panel.bottom - 70, 260, 46)
        self.close_options_btn = pygame.Rect(self.options_panel.right - 290, self.options_panel.bottom - 70, 260, 46)

    # ------------------------------------------------ state
    def reset(self):
        self.register = Register()
        self.state = "start"
        self.target = 0
        self.solved = 0
        self.inputs = 0
        self.start_time = 0.0
        self.final_elapsed = 0.0
        self.outcome = ""
        self.outcome_detail = ""

    def start(self):
        self.state = "playing"
        self.target = generate_target(self.rng)
        self.start_time = pygame.time.get_ticks() / 1000.0

    def elapsed(self):
        if self.state == "playing":
            return min(TIME_LIMIT, pygame.time.get_ticks() / 1000.0 - self.start_time)
        return self.final_elapsed

    def finish(self, outcome, detail=""):
        self.final_elapsed = self.elapsed()
        self.state = "results"
        self.outcome = outcome
        self.outcome_detail = detail

    def pace(self):
        minutes = self.elapsed() / 60.0
        return self.solved / minutes if minutes > 0 else 0.0

    def perform(self, action):
        if action in DENOM_BY_ID:
            self.register.add(action)
        elif action == "undo":
            self.register.undo()
        elif action == "clear":
            self.register.clear()
        elif action == "submit":
            self.submit()

    def submit(self):
        given = self.register.total()
        if given != self.target:
            self.finish(
                "Wrong change",
                f"Needed {format_cents(self.target)}, tray had {format_cents(given)}",
            )
            return
        self.solved += 1
        if self.solved >= GOAL:
            self.finish("All customers served!", f"{GOAL} / {GOAL} exact-change problems solved")
            return
        self.register.clear()
        self.target = generate_target(self.rng, self.target)

    def update(self):
        if self.state == "playing" and self.elapsed() >= TIME_LIMIT:
            self.finish("Time's up", f"Solved {self.solved} of {GOAL} before the clock ran out")

    # ------------------------------------------------ input
    def action_for_key(self, key):
        for action, bound in self.keybinds.items():
            if bound == key:
                return action
        return None

    def action_at(self, pos):
        for denom_id, rect in self.slots.items():
            if rect.collidepoint(pos):
                return denom_id
        for action, rect in self.buttons.items():
            if rect.collidepoint(pos):
                return action
        return None

    def handle_event(self, e):
        if e.type == pygame.QUIT:
            self.running = False
            return
        if self.options_open:
            self.handle_options_event(e)
            return
        is_click = e.type == pygame.MOUSEBUTTONDOWN and e.button == 1
        if is_click and self.options_btn.collidepoint(e.pos):
            self.options_open = True
            return
        if self.state == "start":
            if e.type == pygame.KEYDOWN or is_click:
                self.start()
        elif self.state == "playing":
            if e.type == pygame.KEYDOWN:
                self.inputs += 1
                action = self.action_for_key(e.key)
            elif is_click:
                self.inputs += 1
                action = self.action_at(e.pos)
            else:
                return
            if action:
                self.perform(action)
        elif self.state == "results":
            if (e.type == pygame.KEYDOWN and e.key in (pygame.K_RETURN, pygame.K_KP_ENTER)) or (
                is_click and self.play_again_btn.collidepoint(e.pos)
            ):
                self.reset()

    def handle_options_event(self, e):
        if self.rebinding:
            if e.type == pygame.KEYDOWN:
                if e.key != pygame.K_ESCAPE:
                    self.keybinds = rebind(self.keybinds, self.rebinding, e.key)
                    save_keybinds(self.keybinds)
                self.rebinding = None
            return
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.options_open = False
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            for action, rect in self.option_rows.items():
                if rect.collidepoint(e.pos):
                    self.rebinding = action
                    return
            if self.reset_keys_btn.collidepoint(e.pos):
                self.keybinds = dict(DEFAULT_KEYS)
                save_keybinds(self.keybinds)
            elif self.close_options_btn.collidepoint(e.pos) or self.options_btn.collidepoint(e.pos):
                self.options_open = False

    # ------------------------------------------------ drawing
    def draw_badge(self, center, key, radius=17):
        text = key_label(key)
        if text not in self.badge_cache:
            size = radius * 2
            surf = pygame.Surface((size, size), pygame.SRCALPHA)
            pygame.draw.circle(surf, (0, 0, 0, 150), (radius, radius), radius)
            pygame.draw.circle(surf, (255, 255, 255, 170), (radius, radius), radius, width=2)
            font_size = 16 if len(text) == 1 else 12 if len(text) == 2 else 10
            blit_text(surf, self.fonts.get(font_size, bold=True), text, TEXT, (radius, radius), "center")
            self.badge_cache[text] = surf
        img = self.badge_cache[text]
        self.screen.blit(img, img.get_rect(center=center))

    def draw_button(self, rect, label, key=None, primary=False):
        hover = rect.collidepoint(pygame.mouse.get_pos())
        fill = (40, 90, 66) if primary else (40, 44, 54)
        if hover:
            fill = tuple(min(255, c + 18) for c in fill)
        pygame.draw.rect(self.screen, fill, rect, border_radius=10)
        pygame.draw.rect(self.screen, ACCENT if primary else PANEL_EDGE, rect, width=2, border_radius=10)
        font = self.fonts.get(20, bold=True)
        if key is None:
            blit_text(self.screen, font, label, TEXT, rect.center, "center")
        else:
            blit_text(self.screen, font, label, TEXT, (rect.centerx - 14, rect.centery), "center")
            self.draw_badge((rect.right - 28, rect.centery), key, radius=16)

    def draw_hud(self):
        s = self.screen
        label = self.fonts.get(14, bold=True)
        value = self.fonts.get(30, bold=True, mono=True)
        blit_text(s, label, "SOLVED", DIM, (32, 30))
        blit_text(s, value, f"{self.solved} / {GOAL}", TEXT, (32, 50))
        blit_text(s, label, "PACE", DIM, (230, 30))
        blit_text(s, value, f"{self.pace():.1f}/min", TEXT, (230, 50))

        remaining = TIME_LIMIT - self.elapsed()
        timer_color = WARN if self.state == "playing" and remaining < 60 else TEXT
        blit_text(s, label, "TIME LEFT", DIM, (WIDTH - 180, 30), "topright")
        blit_text(s, value, format_clock(remaining), timer_color, (WIDTH - 180, 50), "topright")

        blit_text(s, label, "CHANGE DUE", DIM, (WIDTH // 2, 14), "midtop")
        target_text = format_cents(self.target) if self.state != "start" else "$--.--"
        blit_text(s, self.fonts.get(76, bold=True, mono=True), target_text, GOLD, (WIDTH // 2, 32), "midtop")

        self.draw_button(self.options_btn, "Options")
        pygame.draw.line(s, PANEL_EDGE, (24, 124), (WIDTH - 24, 124), 1)

    def draw_drawer(self):
        s = self.screen
        mouse = pygame.mouse.get_pos()
        pygame.draw.rect(s, (36, 38, 44), self.drawer, border_radius=18)
        pygame.draw.rect(s, PANEL_EDGE, self.drawer, width=2, border_radius=18)
        pygame.draw.rect(s, (20, 22, 27), self.drawer_inner, border_radius=12)
        label_font = self.fonts.get(16, bold=True)
        count_font = self.fonts.get(14, bold=True, mono=True)
        for d in DENOMS:
            slot = self.slots[d.id]
            remaining = self.register.remaining(d.id)
            pygame.draw.rect(s, SLOT_BG, slot, border_radius=10)
            if self.state == "playing" and remaining and slot.collidepoint(mouse):
                pygame.draw.rect(s, SLOT_HOVER, slot, width=2, border_radius=10)
            blit_text(s, label_font, d.label, DIM, (slot.centerx, slot.top + 8), "midtop")
            item_center = slot.center
            if d.kind == "bill":
                img = self.art.bill(d, DRAWER_BILL_SIZE, vertical=True)
                base = img.get_rect(center=(slot.centerx, slot.centery + 26))
                for k in range(remaining):
                    rect = base.move(0, -3 * k)
                    s.blit(img, rect)
                    item_center = rect.center
            else:
                img = self.art.coin(d, COIN_RADIUS[d.id])
                base = img.get_rect(center=(slot.centerx, slot.centery + 46))
                for k in range(remaining):
                    rect = base.move(0, -5 * k)
                    s.blit(img, rect)
                    item_center = rect.center
            color = TEXT if remaining else WARN
            blit_text(s, count_font, f"x{remaining}", color, (slot.centerx, slot.bottom - 6), "midbottom")
            self.draw_badge(item_center, self.keybinds[d.id])

    def draw_tray(self):
        s = self.screen
        pygame.draw.rect(s, PANEL, self.tray, border_radius=16)
        pygame.draw.rect(s, PANEL_EDGE, self.tray, width=2, border_radius=16)
        blit_text(s, self.fonts.get(16, bold=True), "CHANGE TRAY", DIM, (self.tray.left + 20, self.tray.top + 16))
        total = self.register.total()
        blit_text(
            s, self.fonts.get(26, bold=True, mono=True), format_cents(total), TEXT,
            (self.tray.right - 20, self.tray.top + 10), "topright",
        )
        row_font = self.fonts.get(14, bold=True)
        row_h = 120
        top = self.tray.top + 52
        bill_x = self.tray.left + 20
        coin_x = self.tray.left + 430
        bills = [d for d in DENOMS if d.kind == "bill"]
        coins = [d for d in DENOMS if d.kind == "coin"]
        for row, d in enumerate(bills):
            self._draw_tray_row(d, bill_x, top + row * row_h, row_font)
        for row, d in enumerate(coins):
            self._draw_tray_row(d, coin_x, top + row * row_h, row_font)

    def _draw_tray_row(self, d, x, y, font):
        count = self.register.counts[d.id]
        color = TEXT if count else (70, 76, 86)
        blit_text(self.screen, font, f"{d.label}  x{count}", color, (x, y))
        if d.kind == "bill":
            img = self.art.bill(d, TRAY_BILL_SIZE)
            dx, dy, gap = 9, 5, 18
        else:
            img = self.art.coin(d, int(COIN_RADIUS[d.id] * TRAY_COIN_SCALE))
            dx, dy, gap = 7, 3, 14
        item_w = img.get_width()
        group_w = item_w + (GROUP_SIZE - 1) * dx + gap
        for n in range(count):
            group, k = divmod(n, GROUP_SIZE)
            self.screen.blit(img, (x + group * group_w + k * dx, y + 22 + k * dy))

    def draw_controls(self):
        self.draw_button(self.buttons["undo"], "Undo", self.keybinds["undo"])
        self.draw_button(self.buttons["clear"], "Clear", self.keybinds["clear"])
        self.draw_button(self.buttons["submit"], "Submit", self.keybinds["submit"], primary=True)

    def draw_dim(self, alpha):
        veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        veil.fill((0, 0, 0, alpha))
        self.screen.blit(veil, (0, 0))

    def draw_start_overlay(self):
        self.draw_dim(150)
        cx = WIDTH // 2
        card = pygame.Rect(0, 0, 760, 200)
        card.center = (cx, 375)
        veil = pygame.Surface(card.size, pygame.SRCALPHA)
        pygame.draw.rect(veil, (*PANEL, 225), veil.get_rect(), border_radius=18)
        self.screen.blit(veil, card)
        blit_text(self.screen, self.fonts.get(54, bold=True), "Click any button to start", TEXT, (cx, 330), "center")
        lines = [
            f"Make exact change for {GOAL} customers in {format_clock(TIME_LIMIT)}.",
            "One wrong submit ends the run.",
        ]
        for i, line in enumerate(lines):
            blit_text(self.screen, self.fonts.get(22), line, DIM, (cx, 400 + i * 32), "center")
        self.draw_button(self.options_btn, "Options")

    def draw_results(self):
        self.draw_dim(190)
        panel = pygame.Rect(0, 0, 600, 500)
        panel.center = (WIDTH // 2, HEIGHT // 2 + 10)
        pygame.draw.rect(self.screen, PANEL, panel, border_radius=18)
        pygame.draw.rect(self.screen, PANEL_EDGE, panel, width=2, border_radius=18)
        won = self.solved >= GOAL
        cx = panel.centerx
        blit_text(self.screen, self.fonts.get(40, bold=True), self.outcome, ACCENT if won else WARN,
                  (cx, panel.top + 50), "center")
        blit_text(self.screen, self.fonts.get(18), self.outcome_detail, DIM, (cx, panel.top + 92), "center")
        avg = f"{self.final_elapsed / self.solved:.2f}s" if self.solved else "--"
        stats = [
            ("Problems solved", f"{self.solved} / {GOAL}"),
            ("Total time", format_clock(self.final_elapsed)),
            ("Average time per problem", avg),
            ("Pace", f"{self.pace():.1f} problems/min"),
            ("Total keystrokes/clicks", str(self.inputs)),
        ]
        label_font = self.fonts.get(20)
        value_font = self.fonts.get(22, bold=True, mono=True)
        for i, (name, value) in enumerate(stats):
            y = panel.top + 150 + i * 46
            blit_text(self.screen, label_font, name, DIM, (panel.left + 50, y), "midleft")
            blit_text(self.screen, value_font, value, TEXT, (panel.right - 50, y), "midright")
        self.draw_button(self.play_again_btn, "Play Again", primary=True)
        blit_text(self.screen, self.fonts.get(14), "or press Enter", DIM,
                  (cx, self.play_again_btn.bottom + 8), "midtop")
        self.draw_button(self.options_btn, "Options")

    def draw_options(self):
        self.draw_dim(170)
        p = self.options_panel
        pygame.draw.rect(self.screen, PANEL, p, border_radius=18)
        pygame.draw.rect(self.screen, PANEL_EDGE, p, width=2, border_radius=18)
        blit_text(self.screen, self.fonts.get(30, bold=True), "Keybinds", TEXT, (p.left + 30, p.top + 24))
        blit_text(self.screen, self.fonts.get(15), "Click a row, then press a key. Esc cancels.", DIM,
                  (p.right - 30, p.top + 38), "topright")
        mouse = pygame.mouse.get_pos()
        row_font = self.fonts.get(18)
        key_font = self.fonts.get(18, bold=True, mono=True)
        for action, rect in self.option_rows.items():
            active = action == self.rebinding
            hover = rect.collidepoint(mouse)
            fill = (46, 70, 60) if active else (38, 42, 52) if hover else SLOT_BG
            pygame.draw.rect(self.screen, fill, rect, border_radius=8)
            blit_text(self.screen, row_font, ACTION_LABELS[action], TEXT, (rect.left + 14, rect.centery), "midleft")
            key_text = "press a key..." if active else pygame.key.name(self.keybinds[action]).upper()
            blit_text(self.screen, key_font, key_text, GOLD if active else ACCENT,
                      (rect.right - 14, rect.centery), "midright")
        self.draw_button(self.reset_keys_btn, "Reset defaults")
        self.draw_button(self.close_options_btn, "Close", primary=True)

    def draw(self):
        self.screen.fill(BG)
        self.draw_hud()
        self.draw_drawer()
        self.draw_tray()
        self.draw_controls()
        if self.state == "start":
            self.draw_start_overlay()
        elif self.state == "results":
            self.draw_results()
        if self.options_open:
            self.draw_options()

    def run(self):
        while self.running:
            for event in pygame.event.get():
                self.handle_event(event)
            self.update()
            self.draw()
            pygame.display.flip()
            self.clock.tick(FPS)
        pygame.quit()


if __name__ == "__main__":
    Game().run()

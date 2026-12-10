import random

import pygame

import cashier_game as cg


def test_format_cents():
    assert cg.format_cents(1468) == "$14.68"
    assert cg.format_cents(1) == "$0.01"
    assert cg.format_cents(36410) == "$364.10"


def test_format_clock():
    assert cg.format_clock(600.0) == "10:00.0"
    assert cg.format_clock(59.95) == "0:59.9"
    assert cg.format_clock(-3) == "0:00.0"


def test_max_target_is_ten_of_each():
    assert cg.MAX_TARGET == 36410


def test_every_target_is_reachable():
    reachable = bytearray(cg.MAX_TARGET + 1)
    reachable[0] = 1
    for d in cg.DENOMS:
        current = bytes(reachable)
        for k in range(1, cg.MAX_PER_DENOM + 1):
            shift = k * d.cents
            for v in range(cg.MAX_TARGET - shift + 1):
                if current[v]:
                    reachable[v + shift] = 1
    assert all(reachable[1:])


def test_generate_target_range_and_no_repeat():
    rng = random.Random(7)
    prev = None
    for _ in range(2000):
        t = cg.generate_target(rng, prev)
        assert 1 <= t <= cg.MAX_TARGET
        assert t != prev
        prev = t


def test_register_add_limit_undo_clear():
    reg = cg.Register()
    for _ in range(12):
        reg.add("bill_20")
    assert reg.counts["bill_20"] == 10
    assert reg.remaining("bill_20") == 0
    reg.add("coin_1")
    assert reg.total() == 20001
    assert reg.undo()
    assert reg.total() == 20000
    reg.clear()
    assert reg.total() == 0
    assert not reg.undo()


def test_rebind_swaps_conflicting_key():
    binds = dict(cg.DEFAULT_KEYS)
    new = cg.rebind(binds, "bill_20", pygame.K_w)
    assert new["bill_20"] == pygame.K_w
    assert new["bill_10"] == pygame.K_q
    assert len(set(new.values())) == len(new)


def test_load_keybinds_roundtrip_and_fallback(tmp_path):
    path = tmp_path / "keys.json"
    assert cg.load_keybinds(path) == cg.DEFAULT_KEYS
    custom = cg.rebind(cg.DEFAULT_KEYS, "submit", pygame.K_RETURN)
    cg.save_keybinds(custom, path)
    assert cg.load_keybinds(path) == custom
    path.write_text("not json", encoding="utf-8")
    assert cg.load_keybinds(path) == cg.DEFAULT_KEYS


def test_game_flow_headless(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    game = cg.Game()
    try:
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a))
        assert game.state == "playing"
        game.target = 2531  # $25.31
        for key in (pygame.K_q, pygame.K_e, pygame.K_u, pygame.K_o, pygame.K_p, pygame.K_p, pygame.K_n):
            game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))
        assert game.register.total() == 2531
        game.draw()
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
        assert game.solved == 1
        assert game.register.total() == 0
        assert game.state == "playing"
        slot = game.slots["bill_1"]
        game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=slot.center))
        assert game.register.total() == 100
        game.target = 1
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
        assert game.state == "results"
        assert game.inputs == 10
        game.draw()
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
        assert game.state == "start"
    finally:
        pygame.quit()

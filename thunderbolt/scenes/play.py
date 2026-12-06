"""The sortie itself: release, flight, detonation. Owns immutable simulation state and renders it."""
from __future__ import annotations

import math
import random
from dataclasses import replace

import pygame

from thunderbolt import config
from thunderbolt.data.abilities import ability as ability_named
from thunderbolt.data.campaigns import campaign_for_level
from thunderbolt.data.levels import get_level
from thunderbolt.data.missiles import loadout_stats, missile_type
from thunderbolt.render import particles as fx
from thunderbolt.render.blast import Blast
from thunderbolt.render.billboards import Billboard, draw_billboards, draw_world_line, draw_world_polygon
from thunderbolt.render.camera import follow, initial_camera, watch_blast
from thunderbolt.render.camera3d import project_point, view_projection
from thunderbolt.render.effects import Precipitation, Shake, draw_flash, draw_vignette
from thunderbolt.render.ground import draw_ground
from thunderbolt.render.projector import CameraPose, Projected, project
from thunderbolt.render.sizes import width_m
from thunderbolt.render.sky import draw_sky
from thunderbolt.scenes import play_hud, play_view, release
from thunderbolt.scenes.base import Scene
from thunderbolt.ui.hud import HudData, draw_hud
from thunderbolt.world import abilities as ab
from thunderbolt.world import hazards as hz
from thunderbolt.world.controls import ramp_axis
from thunderbolt.world import missile as ms
from thunderbolt.world.collision import apply_cluster
from thunderbolt.world.scoring import ScoreBreakdown, SortieFacts, compute_score
from thunderbolt.world.targets import build_targets, primary_target, step_targets

PHASE_RELEASE = "release"
PHASE_FLIGHT = "flight"
PHASE_BOOM = "boom"
COUNTDOWN_S = 3.0
SPRITE_BOMBER_ABOVE_M = 6.0       # the 2D view draws the bomber this far over the missile, clear of it
SPRITE_BURST_S, SPRITE_BURST_GROW_S = 0.7, 0.35     # 2D view: how long a burst shows, and how long it swells
BLAST_FLASH, SHOT_DOWN_FLASH = 200, 90     # how hard the whole screen whites out, 0..255
GPU_FLASH_SHARE = 0.3             # the GPU renderer draws its own flash and glare, so the overlay only hints
BOOM_DURATION_S = 3.2            # long enough to back off and watch the fireball turn to smoke
TRAIL_EVERY_N_STEPS = 3
OVERSHOOT_M = 140.0
FLAME_CARRY = 0.82                # share of the missile's velocity the exhaust flame keeps
EXHAUST_BEHIND_M = 1.2            # trail particles appear this far behind the missile's centre
FLAK_GRACE_S = 0.8                # a burst hangs in the air: one burst is one hit, however long the missile is in it
GOD_HEALTH = 1.0e9
ROCKET_TRAIL_BEHIND_M = 1.5
HIT_SHAKE = {"tracer": 4, "flak": 10, "rocket": 14}
BRACED_SHAKE = 2                  # a hit a braced missile shrugs off is only felt
ACTION_KEYS = (pygame.K_e, pygame.K_RETURN, pygame.K_KP_ENTER)     # the missile's ability
FLARE_EVERY_N_STEPS = 18          # while flares burn, a fresh pair is thrown this often
FLARE_CARRY = 0.9                 # share of the missile's velocity a flare leaves it with


class PlayScene(Scene):
    def __init__(self, app, level_number: int) -> None:
        super().__init__(app)
        self.level_number = level_number
        self.level = get_level(level_number)
        self.campaign = campaign_for_level(level_number)
        self.theme = self.campaign.theme
        self.missile_type = missile_type(app.save.missile)
        self.ability = ab.ready(ability_named(self.missile_type.ability))
        stats = loadout_stats(app.save.upgrades, app.save.missile)
        if app.options.god_mode:
            stats = replace(stats, fuel=9999.0, health=GOD_HEALTH)
        self.stats = stats
        self.rng = random.Random(level_number * 7919)
        self.targets = build_targets(self.level)
        self.hazards = hz.build_world(self.level)
        self.bomber_z = 0.0
        self.missile = ms.release(0.0, 0.0, stats, self.level.spawn_alt)
        self.prev_missile = self.missile
        self.bomber_speed = self.missile.speed     # it flies at the speed the missile leaves it with
        self.release_age: float | None = None      # seconds since the missile was let go; None on the rack
        self.chase = initial_camera(self.missile.x, self.missile.y, self.missile.z)   # the camera behind the missile
        self.cam = self._view()
        self.phase = PHASE_RELEASE
        self.countdown = COUNTDOWN_S
        self.time = 0.0
        self.steps = 0
        self.particles: tuple[fx.Particle, ...] = ()
        self.shake = Shake()
        self.precip = Precipitation.create(self.level.weather.precipitation, self.rng)
        self.flash = 0
        self.close_calls = 0
        self.in_close_call = False
        self.boom_timer = 0.0
        self.blast: tuple[float, float, float, float] | None = None   # x, y, z, radius
        self.burst: Blast | None = None            # the same explosion as the GPU renderer draws it
        self.bomblets: tuple[Blast, ...] = ()      # the smaller bursts of a cluster, round the main one
        self.blast_age = 0.0
        self.result: ScoreBreakdown | None = None
        self.facts: SortieFacts | None = None
        self.missile_destroyed = False
        self.hit_kinds: tuple[str, ...] = ()      # what has struck the missile, in order
        self.flak_grace = 0.0
        self.hurt = 0.0                            # seconds of red at the screen edge still to show
        self.frame = pygame.Surface((config.SCREEN_W, config.SCREEN_H))
        self.keys: set[int] = set()
        self.stick_x = 0.0                         # smoothed keyboard deflection, -1..1
        self.stick_y = 0.0
        self.banner = ""
        self.render_cam: CameraPose = self.cam     # camera actually used for the last frame (with shake)
        self.vp = None                             # GPU view-projection of the last frame, for the HUD

    # --- input -----------------------------------------------------------------------------
    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            self.keys.add(event.key)
            if event.key == pygame.K_ESCAPE:
                from thunderbolt.scenes.pause import PauseScene
                self.app.push(PauseScene(self.app, self.level_number))
            elif event.key == pygame.K_SPACE:
                if self.phase == PHASE_RELEASE:
                    self._launch()
                elif self.phase == PHASE_FLIGHT and self.missile.phase != ms.PHASE_FALLING:
                    self._detonate(self.missile.x, self.missile.y, self.missile.z, air_burst=True)
            elif event.key in ACTION_KEYS and self.phase == PHASE_FLIGHT and self.missile.phase != ms.PHASE_FALLING:
                self._use_ability()
        elif event.type == pygame.KEYUP:
            self.keys.discard(event.key)

    def _key_axis(self, positive: tuple[int, ...], negative: tuple[int, ...]) -> float:
        k = self.keys
        return (1.0 if any(key in k for key in positive) else 0.0) - (1.0 if any(key in k for key in negative) else 0.0)

    def _stick(self, dt: float) -> ms.StickInput:
        """Ramp the on/off keys into a smooth deflection so a tap is a nudge and a hold is full stick."""
        self.stick_x = ramp_axis(self.stick_x, self._key_axis((pygame.K_RIGHT, pygame.K_d), (pygame.K_LEFT, pygame.K_a)), dt)
        self.stick_y = ramp_axis(self.stick_y, self._key_axis((pygame.K_UP, pygame.K_w), (pygame.K_DOWN, pygame.K_s)), dt)
        k = self.keys
        return ms.StickInput(x=self.stick_x, y=self.stick_y, afterburner=pygame.K_LSHIFT in k or pygame.K_RSHIFT in k)

    def on_enter(self) -> None:
        self.keys.clear()
        self.stick_x = self.stick_y = 0.0
        if self.app.gpu is not None:
            self.app.gpu.load_level(self.theme, self.level)

    # --- simulation ------------------------------------------------------------------------
    def _wind(self) -> float:
        w = self.level.weather
        return w.wind_x + w.gust * math.sin(self.time * 0.7)

    def _view(self) -> CameraPose:
        """The camera for this moment: beside the bomber for the drop, then round behind the missile."""
        return release.view(self.chase, self.missile, self.release_age, turns=self.app.gpu is not None)

    def _launch(self) -> None:
        self.phase = PHASE_FLIGHT
        self.release_age = 0.0
        self.missile = ms.release(0.0, self.bomber_z, self.stats, self.level.spawn_alt)
        self.prev_missile = self.missile
        self.banner = ""

    def _use_ability(self) -> None:
        """The action key: whatever the missile carried can do, if it has a use of it left."""
        used = ab.trigger(self.ability)
        if used is self.ability:
            return
        self.ability = used
        if ab.decoying(used):
            self._throw_flares()

    def _throw_flares(self) -> None:
        m = self.missile
        carry = (m.vx * FLARE_CARRY, m.vy * FLARE_CARRY, m.vz * FLARE_CARRY)
        self.particles = self.particles + fx.spawn_flares(m.x, m.y, m.z, carry, self.rng)

    def _terminal(self) -> bool:
        if self.phase != PHASE_FLIGHT:
            return False
        rng_m = config.TERMINAL_RANGE_M * (1.0 + self.stats.terminal_bonus)
        return 0 < self._distance_to_primary() < rng_m

    def _distance_to_primary(self) -> float:
        p = primary_target(self.targets)
        return p.z - self.missile.z

    def update(self, dt: float) -> None:
        if self._terminal():
            dt *= config.TERMINAL_TIME_SCALE
        self.time += dt
        self.steps += 1
        self.shake = self.shake.step(dt)
        self.flash = max(0, self.flash - int(600 * dt))
        self.hurt = max(0.0, self.hurt - dt)
        self.precip = self.precip.step(dt, self._wind())
        self.particles = fx.step_particles(self.particles, dt)
        if self.phase == PHASE_RELEASE:
            self._update_release(dt)
        elif self.phase == PHASE_FLIGHT:
            self._update_flight(dt)
        else:
            self._update_boom(dt)

    def _update_release(self, dt: float) -> None:
        self.bomber_z += self.bomber_speed * dt
        self.missile = replace(self.missile, z=self.bomber_z, y=self.level.spawn_alt, x=0.0)
        self.countdown -= dt
        self.banner = f"RELEASE IN {max(1, math.ceil(self.countdown))}" if self.countdown > 0 else "SPACE TO RELEASE"
        if self.countdown < -2.5:
            self._launch()
        self.chase = follow(self.chase, self.missile, turns=self.app.gpu is not None)
        self.cam = self._view()

    def _update_flight(self, dt: float) -> None:
        self.bomber_z += self.bomber_speed * dt
        self.release_age = (self.release_age or 0.0) + dt
        self.prev_missile = self.missile
        self.ability = ab.step(self.ability, dt)
        flown = ms.step(self.missile, self._stick(dt), ab.flight_stats(self.ability, self.stats), self._wind(), dt,
                        self.level.half_width)
        self.missile = ab.after_step(self.ability, self.prev_missile, flown)
        self.ability = ab.with_fuel_spared(self.ability, self.missile.fuel - flown.fuel)
        self.targets = step_targets(self.targets, dt)
        self.hazards = hz.step_world(self.hazards, self.missile, dt, self.rng, decoy=ab.decoying(self.ability))
        if ab.decoying(self.ability) and self.steps % FLARE_EVERY_N_STEPS == 0:
            self._throw_flares()
        if self.steps % TRAIL_EVERY_N_STEPS == 0 and self.missile.phase != ms.PHASE_GLIDE:
            m = self.missile
            carry = (m.vx * FLAME_CARRY, m.vy * FLAME_CARRY, m.vz * FLAME_CARRY)
            self.particles = self.particles + fx.spawn_trail(*self._behind_missile(EXHAUST_BEHIND_M), self.rng,
                                                             m.afterburner_on, carry, with_flame=self.app.gpu is None)
        if self.steps % TRAIL_EVERY_N_STEPS == 0:
            self._rocket_trails()
        self.chase = follow(self.chase, self.missile, turns=self.app.gpu is not None)
        self.cam = self._view()
        if self.missile.phase == ms.PHASE_GROUND:
            self._detonate(self.missile.x, 0.0, self.missile.z, air_burst=False)
            return
        if self.missile.z > self.level.length + OVERSHOOT_M:
            self._detonate(self.missile.x, self.missile.y, self.missile.z, air_burst=True, overshoot=True)
            return
        report = hz.check_collisions(self.hazards, self.prev_missile, self.missile, dt,
                                     flak_immune=self.flak_grace > 0.0)
        if report.close_calls > 0 and not self.in_close_call:
            self.close_calls += 1
            self.shake = self.shake.bump(4)
        self.in_close_call = report.close_calls > 0
        self.flak_grace = max(0.0, self.flak_grace - dt)
        self.hazards = hz.without(self.hazards, report.spent)
        if report.hit_kind is not None:
            self._on_hit(report.hit_kind, report.damage)

    def _behind_missile(self, metres: float) -> tuple[float, float, float]:
        """Point on the missile's flight path, `metres` behind its centre."""
        m = self.missile
        scale = metres / max(1.0, m.speed)
        return m.x - m.vx * scale, m.y - m.vy * scale, m.z - m.vz * scale

    def _rocket_trails(self) -> None:
        """Every rocket in the air leaves smoke behind it, so it can be seen coming."""
        for r in self.hazards.rockets:
            back = ROCKET_TRAIL_BEHIND_M / max(1.0, math.sqrt(r.vx * r.vx + r.vy * r.vy + r.vz * r.vz))
            carry = (r.vx * FLAME_CARRY, r.vy * FLAME_CARRY, r.vz * FLAME_CARRY)
            self.particles = self.particles + fx.spawn_trail(r.x - r.vx * back, r.y - r.vy * back, r.z - r.vz * back,
                                                             self.rng, False, carry, with_flame=self.app.gpu is None)

    def _on_hit(self, kind: str, damage: float) -> None:
        """Something has hit the missile: it costs health, and the hit that takes the last of it is the end."""
        m = self.missile
        self.particles = self.particles + fx.spawn_hit_sparks(m.x, m.y, m.z, self.rng)
        if kind == "flak":
            self.flak_grace = FLAK_GRACE_S        # also when braced: the burst has had its one hit
        if ab.absorbs(self.ability, damage):
            self.shake = self.shake.bump(BRACED_SHAKE)
            return
        self.hit_kinds = self.hit_kinds + (kind,)
        self.missile, destroyed = ms.take_hit(m, 0.0 if self.app.options.god_mode else damage)
        self.shake = self.shake.bump(HIT_SHAKE.get(kind, 10))
        self.hurt = play_hud.HURT_SHOWN_S
        if destroyed:
            self.missile_destroyed = True
            self._detonate(m.x, m.y, m.z, air_burst=True, shot_down=True)

    def _detonate(self, x: float, y: float, z: float, air_burst: bool, overshoot: bool = False,
                  shot_down: bool = False) -> None:
        stats = ab.blast_stats(self.ability, self.stats, air_burst)      # a delay fuse changes what goes off
        row = ab.stick_heading(self.ability, self.missile)               # a stick lays the bomblets in a row
        radius = stats.blast_radius
        ground_radius = math.sqrt(max(0.0, radius * radius - y * y)) if air_burst else radius
        if shot_down or overshoot:
            ground_radius = 0.0
        result = apply_cluster(self.targets, x, z, ground_radius, stats, row)
        self.targets = result.targets
        on_gpu = self.app.gpu is not None
        self.burst = play_view.burst_at(self.theme.key, self.theme.water, (x, y, z), radius, air_burst, shot_down)
        if ground_radius > 0.0:
            self.bomblets = play_view.bomblet_bursts(self.theme.key, self.theme.water, (x, y, z), radius, stats, row)
        reach = max((math.hypot(b.x - x, b.z - z) + b.radius for b in self.bomblets), default=0.0)
        # what the camera frames: the burst as drawn (a missile shot down makes a small one), or a whole cluster
        self.blast = (x, y, z, max(self.burst.radius, reach))
        self.particles = self.particles + fx.spawn_explosion(x, y, z, self.burst.radius, self.rng,
                                                             water=self.theme.water and not air_burst,
                                                             fireball=not on_gpu)
        self.shake = self.shake.bump(24 if not shot_down else 14)
        self.flash = int((BLAST_FLASH if not shot_down else SHOT_DOWN_FLASH) * (GPU_FLASH_SHARE if on_gpu else 1.0))
        primary = primary_target(self.targets)
        destroyed_primary = primary.destroyed
        secondaries = sum(1 for t in result.destroyed if not t.spec.primary and not t.spec.nostrike and not t.spec.decoy)
        self.facts = SortieFacts(
            primary_destroyed=destroyed_primary,
            primary_distance=result.primary_distance,
            blast_radius=radius,
            secondaries_destroyed=secondaries,
            fuel_left=ab.scored_fuel(self.ability, self.missile.fuel),
            close_calls=self.close_calls,
            nostrike_hits=len(result.nostrike_hit),
            decoy_hit=any(t.spec.decoy for t in result.destroyed) and not destroyed_primary,
            missile_destroyed=shot_down,
            armour_blocked=any(t.spec.primary for t in result.armour_blocked),
            par=self.level.par,
        )
        self.result = compute_score(self.facts)
        self.phase = PHASE_BOOM
        self.boom_timer = BOOM_DURATION_S
        self.banner = self.result.outcome

    def _update_boom(self, dt: float) -> None:
        self.boom_timer -= dt
        self.blast_age += dt
        self.bomber_z += self.bomber_speed * dt          # the bomber does not stop in the air to watch
        if self.release_age is not None:
            self.release_age += dt
        if self.blast is not None:
            x, y, z, radius = self.blast
            self.cam = watch_blast(self.cam, (x, y, z), radius, dt, turns=self.app.gpu is not None)
        self.hazards = hz.step_world(self.hazards, self.missile, dt, self.rng)
        if self.boom_timer <= 0 and self.result is not None and self.facts is not None:
            from thunderbolt.scenes.debrief import DebriefScene
            self.app.replace(DebriefScene(self.app, self.level_number, self.result, self.facts))

    # --- rendering -------------------------------------------------------------------------
    def draw(self, surface: pygame.Surface) -> None:
        if self.app.gpu is not None:
            self._draw_overlay(surface)
        else:
            self._draw_2d(surface)

    def _draw_overlay(self, surface: pygame.Surface) -> None:
        """GPU mode: the world is rendered by the presenter; only the HUD and screen effects go here."""
        self.render_cam = play_view.shaken_camera(self.cam, self.shake.offset(self.rng))
        self.vp = view_projection(self.render_cam)
        surface.fill((0, 0, 0, 0))
        self.precip.draw(surface)
        draw_flash(surface, self.flash)
        draw_hud(surface, self._hud_data())

    def gpu_frame(self):
        return play_view.build_frame(self, self.render_cam)

    def _project(self, x: float, y: float, z: float) -> Projected | None:
        if self.vp is None:
            return project(x, y, z, self.cam)
        hit = project_point(self.vp, x, y, z)
        if hit is None:
            return None
        sx, sy, depth = hit
        return Projected(sx=sx, sy=sy, scale=config.FOCAL_LENGTH_PX / depth, depth=depth)

    def _draw_2d(self, surface: pygame.Surface) -> None:
        self.vp = None
        frame = self.frame
        fog_colour = self.theme.fog
        fog_distance = self.level.weather.fog
        draw_sky(frame, self.theme)
        draw_ground(frame, self.theme, self.cam, fog_distance, self.level.half_width)
        self._draw_searchlights(frame)
        draw_billboards(frame, self.app.assets, self.cam, self._billboards(), fog_colour, fog_distance)
        self._draw_lines(frame)
        fx.draw_particles(frame, self.cam, self.particles, fog_colour, fog_distance)
        if self.phase != PHASE_BOOM:
            self._draw_missile(frame)
        self.precip.draw(frame)
        if self.level.weather.time_of_day == "night":
            draw_vignette(frame, 170)
        elif self.level.weather.time_of_day in ("dusk", "dawn"):
            draw_vignette(frame, 90)
        draw_flash(frame, self.flash)
        draw_hud(frame, self._hud_data())
        offset = self.shake.offset(self.rng)
        surface.fill(config.BLACK)
        surface.blit(frame, offset)

    def _billboards(self) -> list[Billboard]:
        items: list[Billboard] = []
        for p in self.level.props:
            items.append(Billboard(p.kind, p.x, 0.0, p.z, width_m(p.kind, p.scale)))
        for t in self.targets:
            key = "crater" if t.destroyed else t.kind
            items.append(Billboard(key, t.x, 0.0, t.z, width_m(key) if not t.destroyed else t.footprint * 2.2,
                                   flip=t.dir_x < 0))
        w = self.hazards
        for spec in [b.spec for b in w.batteries] + [n.spec for n in w.nests] + [s.spec for s in w.sites]:
            items.append(Billboard("flak_gun", spec.x, 0.0, spec.z, width_m("flak_gun")))
        for s in self.hazards.statics:
            if s.kind == "balloon":
                items.append(Billboard("balloon", s.x, s.height - 2.0, s.z, width_m("balloon")))
            elif s.kind == "wall":
                items.append(Billboard("wall", s.x, 0.0, s.z, s.width, s.height))
            elif s.kind == "ring":
                items.append(Billboard("ring", s.x, s.y, s.z, s.radius * 2, s.radius * 2, anchor="center"))
        for s in self.hazards.searchlights:
            items.append(Billboard("searchlight", s.spec.x, 0.0, s.spec.z, width_m("searchlight")))
        for b in self.hazards.bursts:
            grow = 0.7 + min(1.0, b.age) * 0.5
            items.append(Billboard("flak_puff", b.x, b.y, b.z, b.radius * 2.0 * grow, anchor="center",
                                   alpha=int(255 * max(0.0, 1 - b.age / hz.BURST_TTL_S))))
        for f in self.hazards.fighters:
            if f.active and not f.done:
                items.append(Billboard("fighter", f.x, f.y, f.z, width_m("fighter"), anchor="center"))
        if self.bomber_z > self.cam.z + 5:
            items.append(Billboard("bomber", 0.0, self.level.spawn_alt + SPRITE_BOMBER_ABOVE_M, self.bomber_z, width_m("bomber"), anchor="center"))
        return items + self._explosion_billboards()

    def _explosion_billboards(self) -> list[Billboard]:
        """2D view: the burst, then one for each bomblet of a cluster as it goes off round it."""
        if self.burst is None or self.phase != PHASE_BOOM:
            return []
        items: list[Billboard] = []
        for i, burst in enumerate((self.burst, *self.bomblets)):
            age = self.blast_age - play_view.BOMBLET_RIPPLE_S * i
            if 0.0 < age < SPRITE_BURST_S:
                size = burst.radius * 2.4 * min(1.0, age / SPRITE_BURST_GROW_S)
                items.append(Billboard("explosion", burst.x, burst.y, burst.z, size, anchor="center",
                                       alpha=int(255 * (1 - age / SPRITE_BURST_S))))
        return items

    def _draw_lines(self, frame: pygame.Surface) -> None:
        for s in self.hazards.statics:
            if s.kind == "balloon":
                draw_world_line(frame, self.cam, (s.x, 0.0, s.z), (s.x, s.height - 2.0, s.z), (40, 40, 40), 1)
        for t in self.hazards.tracers:
            draw_world_line(frame, self.cam, (t.x, t.y, t.z), (t.x - t.vx * 0.03, t.y - t.vy * 0.03, t.z - t.vz * 0.03),
                            (255, 230, 120), 2)
        for r in self.hazards.rockets:
            draw_world_line(frame, self.cam, (r.x, r.y, r.z), (r.x - r.vx * 0.04, r.y - r.vy * 0.04, r.z - r.vz * 0.04),
                            (255, 90, 60), 3)

    def _draw_searchlights(self, frame: pygame.Surface) -> None:
        for s in self.hazards.searchlights:
            bx = s.beam_x()
            top = 140.0
            colour = (120, 120, 100) if not self.hazards.lit else (200, 200, 150)
            draw_world_polygon(frame, self.cam, ((s.spec.x - 1.5, 0.0, s.spec.z), (s.spec.x + 1.5, 0.0, s.spec.z),
                                                 (bx + 9.0, top, s.spec.z), (bx - 9.0, top, s.spec.z)), colour)

    def _draw_missile(self, frame: pygame.Surface) -> None:
        m = self.missile
        p = project(m.x, m.y, m.z, self.cam)
        if p is None:
            return
        w = max(8, int(width_m("missile") * p.scale))
        sprite = self.app.assets.get_scaled_to_width("missile", w)
        bank = -self.cam.bank
        if abs(bank) > 0.5:
            sprite = pygame.transform.rotate(sprite, bank)
        rect = sprite.get_rect(center=(int(p.sx), int(p.sy)))
        frame.blit(sprite, rect)

    # --- hud -------------------------------------------------------------------------------
    def _hud_data(self) -> HudData:
        return play_hud.hud_data(self)

"""Ausgangsleistung: Schreiben, Warten auf die Ist-Leistung, Nullbestätigung, Stillstandserkennung."""
from __future__ import annotations

import asyncio
import enum
import logging
import time
from collections import deque
from typing import Any, Awaitable, Callable, NamedTuple

from .const import (
    DEVICE_MAX_POWER, OUTPUT_STALL_SECONDS, OUTPUT_STALL_DEVIATION, OUTPUT_STALL_MIN_LIMIT,
    OUTPUT_ZERO_REACTION, OUTPUT_REPORT_INTERVAL_MAX,
    S_WAIT_TIME, S_SELF_ADJUST, S_SELF_ADJUST_TOL, SETTINGS_DEFAULTS,
)
from .messages import WriteFailed
from .pi import clamp as _clamp

_LOGGER = logging.getLogger(__name__)

# Gemerkte Schreibbefehle für `Output.setpoint_at`.
HISTORY_LEN = 8
# Gemerkte Meldezeitpunkte des Ist-Sensors für `Output.report_interval`.
REPORTS_LEN = 8
# Nachschreibversuche beim Nullen: nach einem Schreibfehler und in der Nullbestätigung.
ZERO_RETRIES = 2


class Actual(NamedTuple):
    """Schnappschuss des Ist-Sensors.

    `power`: Ist-Leistung in W, 0 ohne Zahl. `ok`: State vorhanden und nicht
    unknown/unavailable. `updated`: `last_updated` (letzte Wertänderung), `reported`:
    `last_reported` (letzte Meldung, auch mit gleichem Wert), je als Unix-Zeit, None ohne State.
    """

    power: float
    ok: bool
    updated: float | None
    reported: float | None


class Stall(enum.Enum):
    """Urteil der Stillstandserkennung."""

    REWRITTEN = "rewritten"
    RECOVERY = "recovery"


class Output:
    """Ausgangsleistung eines Geräts mit Schreibzeitpunkt und Stillstandszählern.

    `write` schreibt den Sollwert (Guard beim Aufrufer, `False` = unterdrückt, `WriteFailed` = Schreibfehler), `read_actual` liefert einen
    frischen `Actual`, `read_setpoint` den gesetzten Sollwert, `warn(key, params)` meldet
    eine Schreibwarnung in die Fehlerkette.
    Wartezeit, Selbstanpassung und ihre Toleranz setzt `begin_cycle` je Regelzyklus.
    """

    def __init__(
        self,
        write: Callable[[float], Awaitable[Any]],
        read_actual: Callable[[], Actual],
        read_setpoint: Callable[[], float],
        warn: Callable[[str, dict], None],
    ) -> None:
        self._write = write
        self._read = read_actual
        self._read_setpoint = read_setpoint
        self._warn = warn
        self.last_ts: float = time.time()
        self.last_written: bool = True
        # Meldezeitpunkte (`last_reported`) des Ist-Sensors, die jüngsten zuletzt.
        self._reports: deque[float] = deque(maxlen=REPORTS_LEN)
        # Je Schreibbefehl (Zeitpunkt, gesetzter Sollwert unmittelbar davor), die jüngsten zuletzt.
        self._history: deque[tuple[float, float]] = deque(maxlen=HISTORY_LEN)
        self.stall_actions: int = 0
        self.stall_last_ts: float = 0.0
        self._wait_time = float(SETTINGS_DEFAULTS[S_WAIT_TIME])
        self._self_adjust = bool(SETTINGS_DEFAULTS[S_SELF_ADJUST])
        self._tolerance = float(SETTINGS_DEFAULTS[S_SELF_ADJUST_TOL])

    def begin_cycle(self, wait_time: float, self_adjust: bool, tolerance: float) -> None:
        """Wartezeit, Selbstanpassung und Toleranz aus dem Schnappschuss des Regelzyklus übernehmen und den Ist-Sensor einmal lesen."""
        self._wait_time = float(wait_time)
        self._self_adjust = self_adjust
        self._tolerance = float(tolerance)
        self._actual()

    # ── Lesen: Ist-Leistung ──────────────────────────────────────────────────

    def _vs(self, target: float, ac_charge_mode: bool = False) -> tuple[float, float]:
        """(Ist-Leistung in W, Betrag ihrer Abweichung vom Sollwert).

        Im AC-Lademodus meldet der Ist-Sensor negativ; verglichen wird dann gegen `-target`.
        """
        actual = self._actual().power
        return actual, abs(actual - (-target if ac_charge_mode else target))

    def _actual(self) -> Actual:
        """Ist-Sensor lesen und einen neuen Meldezeitpunkt merken."""
        actual = self._read()
        if actual.reported is not None and (not self._reports or actual.reported > self._reports[-1]):
            self._reports.append(actual.reported)
        return actual

    def report_interval(self) -> float:
        """Meldeintervall des Ist-Sensors: längster Abstand der `REPORTS_LEN` gemerkten Meldungen, höchstens `OUTPUT_REPORT_INTERVAL_MAX`; mit weniger Meldungen `OUTPUT_REPORT_INTERVAL_MAX`."""
        if len(self._reports) < REPORTS_LEN:
            return OUTPUT_REPORT_INTERVAL_MAX
        ts = list(self._reports)
        return min(max(b - a for a, b in zip(ts, ts[1:])), OUTPUT_REPORT_INTERVAL_MAX)

    # ── Schreiben: Ausgangsleistung ──────────────────────────────────────────

    async def set(self, value: float) -> None:
        """Ausgangsleistung setzen, geklemmt auf 0 bis DEVICE_MAX_POWER.

        `last_ts` ist der Zeitpunkt des Schreibbefehls vor dem Aufruf, gesetzt auch, wenn der Guard
        ihn unterdrückt oder er scheitert. Ein Schreibfehler geht als `WriteFailed` an den Aufrufer.
        """
        before = self._read_setpoint()
        self.last_ts = time.time()
        self._history.append((self.last_ts, before))
        self.last_written = False
        self.last_written = await self._write(_clamp(round(value), 0, DEVICE_MAX_POWER)) is not False

    def setpoint_at(self, ts: float) -> float:
        """Sollwert zum Zeitpunkt `ts`: der vor dem ersten Schreibbefehl nach `ts`, sonst der gesetzte."""
        for written, before in self._history:
            if written > ts:
                return before
        return self._read_setpoint()

    async def set_and_wait(self, value: float, ac_charge_mode: bool = False) -> None:
        """Ausgangsleistung setzen und auf reale Konvergenz warten (_wait_for_target).

        Der Schreibbefehl kehrt zurück, wenn die Geräteintegration geschrieben und neu abgefragt hat;
        die Ist-Leistung folgt erst mit der Reaktion des Geräts.

        Nullung (`value == 0`) gilt als sicherheitskritisch: Jedes Schreiben von 0 W, auch das
        Nachschreiben von `_confirm_zero()`, läuft über `write_zero` und wird nach einem Schreibfehler
        bis zu `ZERO_RETRIES`-mal wiederholt, danach geht `WriteFailed` an den Aufrufer;
        `_confirm_zero()` verifiziert danach die Ist-Leistung.
        """
        value = _clamp(value, 0, DEVICE_MAX_POWER)
        if value == 0:
            await self.write_zero()
        else:
            await self.set(value)
        await self._wait_for_target(value, ac_charge_mode=ac_charge_mode)
        if value == 0:
            await self._confirm_zero(ac_charge_mode)

    async def write_zero(self) -> None:
        """0 W schreiben, nach einem Schreibfehler bis zu `ZERO_RETRIES`-mal erneut; danach `WriteFailed`."""
        for attempt in range(ZERO_RETRIES + 1):
            try:
                await self.set(0)
                return
            except WriteFailed:
                if attempt == ZERO_RETRIES:
                    raise
                _LOGGER.warning(
                    "Solakon: Schreibbefehl 0 W gescheitert — erneuter Schreibversuch %d/%d",
                    attempt + 1, ZERO_RETRIES,
                )

    async def _wait_for_target(self, target: float, ac_charge_mode: bool = False) -> None:
        """Wartet, bis die Ist-Leistung den Zielwert erreicht, höchstens `S_WAIT_TIME` Sekunden ab dem Aufruf.

        Ohne `S_SELF_ADJUST` wird die volle Wartezeit abgewartet, bei Wartezeit 0 gar nicht.
        """
        wait_max = self._wait_time

        if not self._self_adjust or wait_max <= 0:
            await asyncio.sleep(wait_max)
            return

        tolerance = self._tolerance
        compare_target = -target if ac_charge_mode else target

        start = time.monotonic()
        await asyncio.sleep(min(1.0, wait_max))
        remaining = wait_max - (time.monotonic() - start)

        while remaining > 0:
            actual, deviation = self._vs(target, ac_charge_mode)
            if deviation <= tolerance:
                _LOGGER.debug(
                    "Solakon: Zielwert erreicht (actual=%.0f, target=%.0f) nach %.1fs",
                    actual, compare_target, time.monotonic() - start,
                )
                return
            await asyncio.sleep(min(1.0, remaining))
            remaining = wait_max - (time.monotonic() - start)

        _LOGGER.debug(
            "Solakon: Max-Wartezeit (%.0fs), actual=%.0f, target=%.0f",
            wait_max, self._actual().power, compare_target,
        )

    async def _confirm_zero(self, ac_charge_mode: bool, max_retries: int = ZERO_RETRIES) -> None:
        """Bestätigt, dass die Ausgangsleistung real auf 0 gefallen ist, auch ohne S_SELF_ADJUST.

        Schreibt bei einem Beleg gegen die Nullung (`_zero_evidence`) bis zu `max_retries`-mal
        erneut und meldet danach eine Schreibwarnung in der Fehlerkette. Ohne Beleg bis zur
        Frist bleibt es beim geschriebenen Sollwert, ohne Warnung.
        """
        if not self._actual().ok:
            return  # kein Sensor zur Verifikation verfügbar — nichts zu prüfen

        for attempt in range(max_retries + 1):
            evidence = await self._zero_evidence()
            if evidence is None:
                return
            kind, value = evidence
            if attempt == max_retries:
                self._warn("warn_output_zero_unconfirmed", {"attempts": max_retries, "actual": self._actual().power})
                return
            if kind == "setpoint":
                _LOGGER.warning(
                    "Solakon: Sollwert 0 W nicht übernommen (Sollwert: %.0f W) — erneuter Schreibversuch %d/%d",
                    value, attempt + 1, max_retries,
                )
            else:
                _LOGGER.warning(
                    "Solakon: Output-Nullung nicht bestätigt (Ist: %.0f W) — erneuter Schreibversuch %d/%d",
                    value, attempt + 1, max_retries,
                )
            await self.write_zero()
            await self._wait_for_target(0, ac_charge_mode=ac_charge_mode)

    async def _zero_evidence(self) -> tuple[str, float] | None:
        """Wartet auf einen Beleg gegen die Nullung seit dem letzten Schreibbefehl.

        Ab `OUTPUT_ZERO_REACTION` nach dem Schreibbefehl: `("setpoint", Sollwert)`, wenn der
        geschriebene Sollwert nicht 0 zeigt; `("actual", Ist-Leistung)`, wenn eine Meldung aus
        dieser Zeit außerhalb der Toleranz um 0 liegt. None, sobald die Ist-Leistung in der
        Toleranz liegt, oder ohne Beleg bis `OUTPUT_ZERO_REACTION` plus `report_interval`.
        """
        settled = self.last_ts + OUTPUT_ZERO_REACTION
        deadline = settled + self.report_interval()
        while True:
            actual = self._actual()
            if abs(actual.power) <= self._tolerance:
                return None
            now = time.time()
            if now >= settled:
                setpoint = self._read_setpoint()
                if self.last_written and setpoint != 0:
                    return "setpoint", setpoint
                if actual.reported is not None and actual.reported >= settled:
                    return "actual", actual.power
            if now >= deadline:
                return None
            await asyncio.sleep(min(1.0, deadline - now))

    # ── Schreiben: Stillstand ────────────────────────────────────────────────

    def reset_stall(self) -> None:
        """Stillstandszähler zurücksetzen: der Ausgang folgt dem Limit, bewegt sich oder ist nicht prüfbar."""
        self.stall_actions = 0
        self.stall_last_ts = 0.0

    async def check_stall(self, limit: float) -> tuple[Stall, float] | None:
        """Erkennt einen Wechselrichter, der dem Limit nicht folgt; (Urteil, Ist-Leistung) oder None.

        Kriterium: Limit ab `OUTPUT_STALL_MIN_LIMIT`, Abweichung über `OUTPUT_STALL_DEVIATION`
        bei einem Ist-Wert, dessen `last_updated` seit `OUTPUT_STALL_SECONDS` nicht vorrückt.
        Erster Treffer schreibt den Sollwert neu (`REWRITTEN`), jeder weitere liefert
        `RECOVERY`. Mindestabstand zweier Urteile: `OUTPUT_STALL_SECONDS`. Rückt der Ist-Wert
        binnen der Frist vor, ist die Episode beendet; das nächste Einfrieren beginnt wieder
        mit dem Neuschreiben.
        """
        actual = self._actual()
        if (limit < OUTPUT_STALL_MIN_LIMIT or not actual.ok or actual.updated is None
                or abs(actual.power - limit) <= limit * OUTPUT_STALL_DEVIATION):
            self.reset_stall()
            return None

        now = time.time()
        if now - actual.updated < OUTPUT_STALL_SECONDS:
            self.reset_stall()
            return None
        if self.stall_last_ts and now - self.stall_last_ts < OUTPUT_STALL_SECONDS:
            return None

        self.stall_last_ts = now
        self.stall_actions += 1

        if self.stall_actions == 1:
            _LOGGER.warning(
                "Solakon: Ausgang %.0f W folgt Limit %.0f W nicht (unverändert seit %.0f s) "
                "— Sollwert wird neu geschrieben",
                actual.power, limit, now - actual.updated,
            )
            await self.set(limit)
            return Stall.REWRITTEN, actual.power
        return Stall.RECOVERY, actual.power

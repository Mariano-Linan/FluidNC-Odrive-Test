#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import time
import traceback

import odrive
from odrive.enums import *  # noqa
from odrive.utils import dump_errors


def gpio_mode_name(val: int) -> str:
    # Nombres amigables (pueden variar por FW). Ajusta si hace falta.
    names = {
        0: "GPIO_MODE_DIGITAL",
        1: "GPIO_MODE_DIGITAL",
        2: "GPIO_MODE_DIGITAL_PULL_DOWN",
        3: "GPIO_MODE_ANALOG",
        4: "GPIO_MODE_UART_A",
        5: "GPIO_MODE_UART_B",
        6: "GPIO_MODE_CAN_A",
        7: "GPIO_MODE_I2C_A",
        8: "GPIO_MODE_PWM",
    }
    return names.get(int(val), f"MODE_{val}")


def valid_gpio_set(hw_major: int, hw_minor: int):
    if hw_major != 3:
        # Para v4.x y otros, no aseguramos el mapeo aquí
        return set(range(1, 9))
    if hw_minor <= 2:
        return {1, 2, 3, 4}
    if hw_minor in (3, 4):
        return {1, 2, 3, 4, 5}
    # 3.5 y 3.6
    return {1, 2, 3, 4, 5, 6, 7, 8}


def pretty_axis_name(i):
    return f"axis{i}"


def read_gpio_modes(odrv):
    modes = {}
    for i in range(1, 9):
        attr = f"gpio{i}_mode"
        if hasattr(odrv.config, attr):
            try:
                val = getattr(odrv.config, attr)
                modes[i] = int(val)
            except Exception:
                modes[i] = None
        else:
            modes[i] = None
    return modes


def check_conflicts(step_pins, dir_pins):
    issues = []
    # Step pins no deben repetirse entre ejes
    if len(set(step_pins)) != len(step_pins):
        issues.append("Dos ejes comparten el mismo step_gpio_pin.")
    # Dir pins no deben repetirse entre ejes
    if len(set(dir_pins)) != len(dir_pins):
        issues.append("Dos ejes comparten el mismo dir_gpio_pin.")
    # Step y Dir no deben ser el mismo GPIO en el mismo eje
    for idx, (s, d) in enumerate(zip(step_pins, dir_pins)):
        if s == d:
            issues.append(f"{pretty_axis_name(idx)} tiene step y dir en el mismo GPIO ({s}).")
    return issues


def check_filter_combo(axis_index, step_pin, dir_pin, use_filter):
    if not use_filter:
        return None
    # Combinaciones típicas para filtro (según comentarios del proyecto):
    ok = (axis_index == 0 and step_pin == 1 and dir_pin == 2) or \
         (axis_index == 1 and step_pin == 3 and dir_pin == 4)
    if not ok:
        return (
            f"Filtro step/dir activo en {pretty_axis_name(axis_index)} pero con pines no soportados "
            f"(step={step_pin}, dir={dir_pin}). Combinaciones soportadas: "
            "axis0: (1,2), axis1: (3,4)."
        )
    return None


def main():
    print("🔌 Buscando ODrive…")
    odrv = odrive.find_any()
    print(
        f"✅ Conectado | FW {odrv.fw_version_major}.{odrv.fw_version_minor}.{odrv.fw_version_revision} | "
        f"HW {odrv.hw_version_major}.{odrv.hw_version_minor}.{odrv.hw_version_variant}"
    )

    hw_major = int(getattr(odrv, 'hw_version_major', 0))
    hw_minor = int(getattr(odrv, 'hw_version_minor', 0))
    valid = valid_gpio_set(hw_major, hw_minor)

    print("\n🧷 GPIO modes (1..8):")
    gpio_modes = read_gpio_modes(odrv)
    for i in range(1, 9):
        v = gpio_modes[i]
        if v is None:
            print(f"  gpio{i}_mode: (no disponible en este HW/FW)")
        else:
            print(f"  gpio{i}_mode: {v} ({gpio_mode_name(v)})")

    axes = [odrv.axis0, odrv.axis1]

    step_pins = []
    dir_pins = []
    any_issue = False

    print("\n🔍 Configuración Step/Dir por eje:")
    for i, ax in enumerate(axes):
        cfg = ax.config
        step_pin = int(cfg.step_gpio_pin)
        dir_pin = int(cfg.dir_gpio_pin)
        en = bool(cfg.enable_step_dir)
        always_on = bool(getattr(cfg, 'step_dir_always_on', False))
        use_filter = bool(getattr(cfg, 'step_dir_use_filter', False))
        active = bool(getattr(ax, 'step_dir_active', False))
        state = int(getattr(ax, 'current_state', -1))

        step_pins.append(step_pin)
        dir_pins.append(dir_pin)

        print(f"- {pretty_axis_name(i)}:")
        print(f"    step_gpio_pin = {step_pin}  {'(válido)' if step_pin in valid else '(NO válido para este HW)'}")
        print(f"    dir_gpio_pin  = {dir_pin}  {'(válido)' if dir_pin in valid else '(NO válido para este HW)'}")
        print(f"    enable_step_dir = {en}")
        print(f"    step_dir_always_on = {always_on}")
        print(f"    step_dir_use_filter = {use_filter}")
        print(f"    step_dir_active (runtime) = {active}")
        print(f"    current_state = {state}  (1=IDLE, 8=CLOSED_LOOP_CONTROL en FW 0.5)")

        # Chequeos por eje
        if step_pin not in valid or dir_pin not in valid:
            any_issue = True
            print("    ⚠️  Pines inválidos para este hardware. Revise el HW (v3.x) y el mapeo de GPIO.")

        warn = check_filter_combo(i, step_pin, dir_pin, use_filter)
        if warn:
            any_issue = True
            print("    ⚠️  " + warn)

        if en and not active and state != 8:
            print("    ℹ️  enable_step_dir=True pero step_dir_active=False: el eje no está en CLOSED_LOOP_CONTROL.")
        elif en and not active and state == 8:
            print("    ⚠️  En CLOSED_LOOP_CONTROL pero step_dir_active=False: revisar suscripción del pin de Step.")

    # Conflictos globales
    conflicts = check_conflicts(step_pins, dir_pins)
    if conflicts:
        any_issue = True
        print("\n⚠️  Conflictos detectados:")
        for c in conflicts:
            print("  - " + c)

    # Errores de runtime
    print("\n🧪 dump_errors:")
    try:
        dump_errors(odrv, clear=False)
    except Exception:
        traceback.print_exc()

    print("\n📌 Sugerencias rápidas:")
    print("- HW v3.5/v3.6: GPIO1..8 existen. HW v3.3/v3.4: GPIO6..8 NO existen. HW v3.1/v3.2: solo GPIO1..4.")
    print("- Por defecto en v3.5+, axis1 usa step=7 y dir=8. Si usas step=5, dir=6, verifica que tu placa sea v3.5/3.6.")
    print("- Si step_dir_use_filter=True, usa solo (axis0: 1/2) y (axis1: 3/4). En otro caso, ponlo en False.")
    print("- Para que step_dir_active=True, el eje debe estar en CLOSED_LOOP_CONTROL y enable_step_dir=True.")
    print("\n✅ Diagnóstico finalizado.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Abortado por el usuario")
        sys.exit(1)
    except Exception:
        traceback.print_exc()
        sys.exit(2)

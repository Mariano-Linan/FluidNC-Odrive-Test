#!/usr/bin/env python3
import time
import odrive
from odrive.utils import dump_errors

# ===== Constantes (FW 0.5.x) =====
# Axis states
AXIS_STATE_IDLE = 1
AXIS_STATE_FULL_CALIBRATION_SEQUENCE = 3
AXIS_STATE_ENCODER_INDEX_SEARCH = 7

# Control / Input modes
CONTROL_MODE_POSITION_CONTROL = 3
INPUT_MODE_PASSTHROUGH = 1
INPUT_MODE_TRAP_TRAJ = 5  # opcional

# Motor / Encoder
MOTOR_TYPE_HIGH_CURRENT = 0
ENCODER_MODE_INCREMENTAL = 0

# GPIO modes (v3.5: GPIO1..GPIO4)
GPIO_MODE_DIGITAL = 1
GPIO_MODE_PWM = 2

# ===== Parámetros de tu sistema (ajustá si hace falta) =====
POLE_PAIRS = 7
CALIB_I = 6.0
CURRENT_LIM = 30.0
REQ_CURR_RANGE = 60.0
CPR = 8192  # tu encoder ABZ

# Ganancias
POS_GAIN = 45.0
VEL_GAIN = 0.21
VEL_INT_GAIN = 1.05
VEL_LIMIT = 200.0

# Trap (si querés perfilar)
USE_TRAP_TRAJ = False
TRAP_VEL = 200.0
TRAP_ACC = 1000.0
TRAP_DEC = 1000.0

# ===== Utilidades =====
def find_any():
    print("🔌 Buscando ODrive…")
    return odrive.find_any(timeout=20)

def wait_idle(ax, timeout=120):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if ax.current_state == AXIS_STATE_IDLE:
            return True
        time.sleep(0.1)
    return False

def save_and_reconnect(odrv, warmup=1.6, attempts=40, delay=0.35):
    """Guarda la config, tolera la desconexión USB y vuelve a conectar."""
    try:
        odrv.save_configuration()
    except Exception as e:
        print(f"ℹ️  USB se desconectó tras guardar (esperado): {type(e).__name__}")
    time.sleep(warmup)  # tiempo para que el MCU re-enumere USB
    for i in range(attempts):
        try:
            new = odrive.find_any(timeout=3)
            print(f"✅ Reconectado después de ~{round(warmup + (i+1)*delay, 1)} s")
            return new
        except Exception:
            time.sleep(delay)
    raise RuntimeError("❌ No pude reconectar al ODrive tras guardar.")

def cfg_axis(ax, step_pin, dir_pin):
    # --- Motor ---
    ax.motor.config.motor_type = MOTOR_TYPE_HIGH_CURRENT
    ax.motor.config.pole_pairs = POLE_PAIRS
    ax.motor.config.calibration_current = CALIB_I
    ax.motor.config.current_lim = CURRENT_LIM
    ax.motor.config.requested_current_range = REQ_CURR_RANGE

    # --- Encoder ABZ (con índice) ---
    ax.encoder.config.mode = ENCODER_MODE_INCREMENTAL
    ax.encoder.config.cpr = CPR
    ax.encoder.config.use_index = True
    ax.encoder.config.find_idx_on_lockin_only = True  # toma Z solo en búsqueda activa

    # --- Step/Dir ---
    ax.config.enable_step_dir = True
    ax.config.step_gpio_pin = step_pin
    ax.config.dir_gpio_pin = dir_pin
    ax.config.step_dir_always_on = False
    ax.config.step_dir_use_timer_filter = False  # válido con (1,2) y (3,4) en v3.5

    # --- Control ---
    if USE_TRAP_TRAJ:
        ax.controller.config.input_mode = INPUT_MODE_TRAP_TRAJ
        ax.trap_traj.config.vel_limit = TRAP_VEL
        ax.trap_traj.config.acc_limit = TRAP_ACC
        ax.trap_traj.config.decel_limit = TRAP_DEC
    else:
        ax.controller.config.input_mode = INPUT_MODE_PASSTHROUGH

    ax.controller.config.control_mode = CONTROL_MODE_POSITION_CONTROL
    ax.controller.config.pos_gain = POS_GAIN
    ax.controller.config.vel_gain = VEL_GAIN
    ax.controller.config.vel_integrator_gain = VEL_INT_GAIN
    ax.controller.config.vel_limit = VEL_LIMIT

    # --- Startup (diagnóstico primero) ---
    ax.config.startup_motor_calibration = False
    ax.config.startup_encoder_offset_calibration = False
    ax.config.startup_encoder_index_search = True   # queremos ver la búsqueda
    ax.config.startup_closed_loop_control = True   # primero validar index

def main():
    odrv = find_any()
    print(f"HW {odrv.hw_version_major}.{odrv.hw_version_minor}  "
          f"FW {odrv.fw_version_major}.{odrv.fw_version_minor}.{odrv.fw_version_revision}")

    # === Global ===
    print("⚙️ Configuración global…")
    odrv.config.brake_resistance = 2.0
    odrv.config.enable_brake_resistor = True
    odrv.config.dc_max_negative_current = -20.0
    odrv.config.enable_cross_axis_error_propagation = False

    # GPIO para Step/Dir
    odrv.config.gpio1_mode = GPIO_MODE_PWM  # STEP axis0
    odrv.config.gpio2_mode = GPIO_MODE_DIGITAL            # DIR  axis0
    odrv.config.gpio3_mode = GPIO_MODE_PWM  # STEP axis1
    odrv.config.gpio4_mode = GPIO_MODE_DIGITAL            # DIR  axis1

    # === Ejes ===
    print("🧭 Configurando ejes…")
    cfg_axis(odrv.axis0, step_pin=1, dir_pin=2)
    cfg_axis(odrv.axis1, step_pin=3, dir_pin=4)

    # Guardar y reconectar
    print("💾 Guardando configuración inicial…")
    odrv = save_and_reconnect(odrv)

    # === Calibración completa (una sola vez) ===
    for i, ax in enumerate([odrv.axis0, odrv.axis1]):
        print(f"🏁 Calibrando axis{i}…")
        ax.requested_state = AXIS_STATE_FULL_CALIBRATION_SEQUENCE
        if not wait_idle(ax, timeout=120):
            dump_errors(odrv)
            raise RuntimeError(f"❌ Timeout calibrando axis{i}")
        if ax.error or ax.motor.error or ax.encoder.error:
            dump_errors(odrv)
            raise RuntimeError(f"❌ Error en calibración axis{i}")

    print("✅ Calibración OK")

    # Marcar pre-calibrado para boots futuros
    for ax in (odrv.axis0, odrv.axis1):
        ax.motor.config.pre_calibrated = True
        ax.encoder.config.pre_calibrated = True

    print("💾 Guardando antes de prueba de arranque…")
    odrv = save_and_reconnect(odrv)

    print("\n🔌 Hacé POWER-CYCLE (cortar alimentación). Cuando vuelva a encender,")
    print("   cada eje debe hacer el giro de búsqueda de índice y quedar en IDLE.\n")
    input("▶️ Presioná ENTER cuando ya re-energizaste el ODrive… ")

    # Re-conectar post power-cycle
    odrv = find_any()
    a0, a1 = odrv.axis0, odrv.axis1

    print("🔎 Verificando index search tras el arranque…")
    print("axis0 index_found:", a0.encoder.index_found, " state:", a0.current_state)
    print("axis1 index_found:", a1.encoder.index_found, " state:", a1.current_state)

    # Si tu FW no tiene zero_count_on_find_idx, zero manual del contador
    if a0.encoder.index_found:
        try:
            a0.encoder.set_linear_count(0)
            print("axis0: linear_count = 0")
        except Exception:
            pass
    if a1.encoder.index_found:
        try:
            a1.encoder.set_linear_count(0)
            print("axis1: linear_count = 0")
        except Exception:
            pass

    # Si todo bien, activamos closed-loop automático al boot
    ok = a0.encoder.index_found and a1.encoder.index_found
    if ok:
        print("\n✅ Index search OK. Activando closed-loop en startup…")
        for ax in (a0, a1):
            ax.config.startup_closed_loop_control = True
        odrv = save_and_reconnect(odrv)
        print("💾 Guardado. Hacé otro power-cycle y listo.")
    else:
        print("\n⚠️ Algún eje no marcó index_found=True. Revisá cableado Z/ruido (22–47 nF Z→GND),")
        print("   y asegurate de no enviar Step/Dir hasta que termine la búsqueda.")
        dump_errors(odrv)

if __name__ == "__main__":
    main()

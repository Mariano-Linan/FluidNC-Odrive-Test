#!/usr/bin/env python3
import time
import odrive
from odrive.enums import *
from odrive.utils import dump_errors

def wait_idle(ax):
    """Bloquea hasta que el eje vuelve a IDLE."""
    while ax.current_state != 1:  # AXIS_STATE_IDLE = 1 para FW 0.5
        time.sleep(0.25)

def save_and_reconnect():
    """Guarda configuración y maneja la reconexión automáticamente."""
    print("💾 Guardando configuración...")
    try:
        odrv.save_configuration()
        print("✅ Configuración guardada (sin desconexión)")
        return odrv
    except Exception as e:
        print(f"⚠️  ODrive se desconectó tras guardar (normal): {e}")
        
    # Esperar y reconectar
    print("⏳ Esperando reconexión...")
    for attempt in range(10):
        time.sleep(2)
        try:
            new_odrv = odrive.find_any()
            print(f"✅ Reconectado después de {(attempt + 1) * 2} segundos")
            return new_odrv
        except:
            print(f"   Intento {attempt + 1}/10...")
    
    raise RuntimeError("❌ No se pudo reconectar al ODrive")

def cfg_axis(ax, step_pin, dir_pin, use_timer_filter=True):
    # ---------- Motor ----------
    ax.motor.config.motor_type = 0  # MOTOR_TYPE_HIGH_CURRENT para FW 0.5
    ax.motor.config.pole_pairs = 7
    ax.motor.config.calibration_current = 6
    ax.motor.config.current_lim = 30
    ax.motor.config.requested_current_range = 60

    # ---------- Encoder ----------
    ax.encoder.config.cpr = 8192
    ax.encoder.config.use_index = True

    # ---------- Step / Dir ----------
    ax.config.step_gpio_pin = step_pin
    ax.config.dir_gpio_pin = dir_pin
    ax.config.enable_step_dir = True
    ax.config.step_dir_always_on = True
    # Habilitar filtro por temporizador (TIM5) si se solicita
    # Nota: Solo funciona cuando el pin de STEP está en un GPIO soportado por TIM5 (v3.5: GPIO1..4).
    ax.config.step_dir_use_timer_filter = bool(use_timer_filter)
    
    # ---------- Filtro Step/Dir (opcional) ----------
    # Para activar el filtrado por hardware (TIM5) establece use_timer_filter=True y usa:
    #  - ODrive v3.5: STEP en GPIO1 o GPIO3 (TIM5), DIR en el pin par adyacente (GPIO2 o GPIO4).
    # El pin STEP debe estar en modo GPIO_MODE_PWM cuando el filtro esté activo.

    # ---------- Control ----------
    ctrl = ax.controller.config
    ctrl.circular_setpoint_range = 1.0
    ctrl.steps_per_circular_range = 1024
    ctrl.pos_gain = 60
    ctrl.vel_gain = 0.21
    ctrl.vel_integrator_gain = 1.05
    ctrl.vel_limit = 200

    # ---------- Startup desactivado hasta calibrar ----------
    ax.config.startup_motor_calibration = False
    ax.config.startup_encoder_offset_calibration = False
    ax.config.startup_encoder_index_search = False
    ax.config.startup_closed_loop_control = False

print("🔌 Buscando ODrive…")
odrv = odrive.find_any()
print(f"✅ Conectado FW {odrv.fw_version_major}.{odrv.fw_version_minor}")

# ---------- Configuración global ----------
odrv.config.brake_resistance = 2.0
odrv.config.enable_brake_resistor = True
odrv.config.dc_max_negative_current = -20

# ---------- Cross-Axis Safety ----------
odrv.config.enable_cross_axis_error_propagation = True
print("✅ Cross-axis safety habilitado")

# Asignación de modos GPIO para ODrive v3.5 (GPIO1..8 existen):
# Recomendado: STEP en DIGITAL_PULL_DOWN (2), DIR en DIGITAL (1)
odrv.config.gpio1_mode = 10   # GPIO_MODE_DIGITAL_PULL_DOWN para step (axis0)
odrv.config.gpio2_mode = 1   # GPIO_MODE_DIGITAL para dir (axis0)
odrv.config.gpio3_mode = 10   # GPIO_MODE_DIGITAL_PULL_DOWN para step (axis1) si usas GPIO3/4
odrv.config.gpio4_mode = 1   # GPIO_MODE_DIGITAL para dir (axis1) si usas GPIO3/4
# Configuración para axis1 cuando se usan GPIO5/6 (tu caso actual)
odrv.config.gpio5_mode = 2   # GPIO_MODE_DIGITAL_PULL_DOWN para step (axis1)
odrv.config.gpio6_mode = 1   # GPIO_MODE_DIGITAL para dir (axis1)

# ---------- Configura cada eje ----------
# Para usar filtro step_dir_use_filter=True, las combinaciones soportadas son:
# Axis 0: GPIO1 (step) + GPIO2 (dir)
# Axis 1: GPIO3 (step) + GPIO4 (dir)
cfg_axis(odrv.axis0, step_pin=1, dir_pin=2)  # ODrive v3.5
cfg_axis(odrv.axis1, step_pin=3, dir_pin=4)  # ODrive v3.5

# ---------- Guardar configuración inicial y reconectar ----------
odrv = save_and_reconnect()

# ---------- Calibración ----------
for i, ax in enumerate([odrv.axis0, odrv.axis1]):
    axis_num = i
    print(f"🏁 Calibrando axis{axis_num}…")
    
    ax.requested_state = 3  # AXIS_STATE_FULL_CALIBRATION_SEQUENCE para FW 0.5
    wait_idle(ax)
    
    if ax.error or ax.motor.error or ax.encoder.error:
        dump_errors(odrv)
        raise RuntimeError(f"❌ Error de calibración en axis{axis_num}")
    
    print(f"✅ Calibración axis{axis_num} completada")

# ---------- Configurar como pre-calibrado Y startup ----------
print("🔧 Configurando pre-calibración y startup...")
for i, ax in enumerate([odrv.axis0, odrv.axis1]):
    # Marcar como pre-calibrado
    ax.motor.config.pre_calibrated = True
    ax.encoder.config.pre_calibrated = True
    
    # Habilitar búsqueda de índice y control en lazo cerrado al startup
    ax.config.startup_encoder_index_search = True
    ax.config.startup_closed_loop_control = True
    
    print(f"✅ Axis{i} configurado para startup automático")

# ---------- Verificar configuración antes de guardar ----------
print("\n🔍 Verificando configuración antes de guardar...")
for i, ax in enumerate([odrv.axis0, odrv.axis1]):
    print(f"Axis {i}:")
    print(f"  - motor.pre_calibrated: {ax.motor.config.pre_calibrated}")
    print(f"  - encoder.pre_calibrated: {ax.encoder.config.pre_calibrated}")
    print(f"  - startup_encoder_index_search: {ax.config.startup_encoder_index_search}")
    print(f"  - startup_closed_loop_control: {ax.config.startup_closed_loop_control}")

# ---------- Guardar configuración final ----------
print("\n💾 Guardando configuración final...")
odrv = save_and_reconnect()

print("✅ ¡Configuración completada exitosamente!")
print("🔄 Ahora reinicia físicamente el ODrive (desconecta y conecta USB)")
print("📝 Luego ejecuta: python3 test_startup.py")

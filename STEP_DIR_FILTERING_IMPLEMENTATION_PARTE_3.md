# Implementación de Filtrado de Señales Step/Dir mediante TIM5 Input Capture
## Parte 3: Diseño de la Solución con TIM5

---

## 1. Selección de TIM5 como Periférico Base

### 1.1 ¿Por Qué TIM5?

El firmware ODrive ya utilizaba TIM5 para **PWM Input Capture** (lectura de señales RC servo). Esta funcionalidad permite:

```cpp
// Firmware/Board/v3/board.cpp
#if HW_VERSION_MINOR <= 2
PwmInput pwm0_input{&htim5, {0, 0, 0, 4}}; // Solo GPIO4 habilitado
#else
PwmInput pwm0_input{&htim5, {1, 2, 3, 4}}; // GPIO1-4 habilitados
#endif
```

**Ventajas de reutilizar TIM5**:

| Ventaja | Descripción |
|---------|-------------|
| ✅ **Hardware ya configurado** | TIM5 está inicializado en `MX_TIM5_Init()` |
| ✅ **GPIOs en Alternate Function** | GPIO1 (PA0) y GPIO3 (PA2) ya mapean a TIM5 CH1/CH3 |
| ✅ **ISR existente** | `TIM5_IRQHandler` y routing a `PwmInput::on_capture()` |
| ✅ **Filtro digital disponible** | ICFilter en hardware, sin costo de CPU |
| ✅ **Recursos compartibles** | Un canal puede hacer PWM input Y step counting |

### 1.2 Mapeo de Hardware TIM5 en ODrive v3.5

```
STM32F405RG Timer 5 Configuration:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

 TIM5 Channel │ STM32 Pin │ ODrive GPIO │ Default Use │ Compatible
══════════════╪═══════════╪═════════════╪══════════ ═══╪══════════════
 CH1          │ PA0       │ GPIO1       │ Axis1 STEP  │ ✅ Step filter
 CH2          │ PA1       │ GPIO2       │ (no usado)  │ ⚠️  No expuesto
 CH3          │ PA2       │ GPIO3       │ Axis0 STEP  │ ✅ Step filter
 CH4          │ PA3       │ GPIO4       │ PWM input   │ ⚠️  No expuesto

Notas:
- Solo CH1 y CH3 son accesibles en conectores externos del ODrive
- CH2 y CH4 están en pines internos o no accesibles
- Axis0 usa por defecto GPIO3 (step_gpio_pin = 3)
- Axis1 usa por defecto GPIO1 (step_gpio_pin = 1)
```

---

## 2. Arquitectura de Coexistencia: PWM Input + Step Filtering

### 2.1 Desafío: Uso Dual del Mismo Canal

Un canal de TIM5 debe poder operar en dos modos simultáneamente:

```
┌────────────────────────────────────────────────────────────┐
│  TIM5 CH3 (GPIO3 / PA2)                                    │
├────────────────────────────────────────────────────────────┤
│                                                            │
│  Modo 1: PWM Input (RC servo mapping)                     │
│    ├─ Medir ancho de pulso HIGH                           │
│    ├─ Convertir a valor flotante (ej. velocidad)          │
│    └─ Escribir a endpoint vía fibre                       │
│                                                            │
│  Modo 2: Step Counting (step/dir con filtro)              │
│    ├─ Detectar SOLO rising edges                          │
│    ├─ Leer dir_gpio para dirección                        │
│    └─ Incrementar/decrementar steps_                      │
│                                                            │
└────────────────────────────────────────────────────────────┘
```

### 2.2 Solución: Routing Dinámico en ISR

La clave es un sistema de **decisión inteligente en `PwmInput::on_capture()`**:

```cpp
void PwmInput::init() {
    for (size_t i = 0; i < 4; ++i) {
        // Determinar qué funcionalidades usa este canal
        bool pwm_mapped = fibre::is_endpoint_ref_valid(
            odrv.config_.pwm_mappings[i].endpoint);
        
        uint16_t gpio_num = gpios_[i];
        
        // Verificar si algún eje usa este GPIO como step con filtro
        Axis& ax0 = odrv.get_axis(0);
        bool used_by_ax0 = ax0.config_.step_dir_use_timer_filter 
                           && ax0.config_.step_gpio_pin == gpio_num;
        
        Axis& ax1 = odrv.get_axis(1);
        bool used_by_ax1 = ax1.config_.step_dir_use_timer_filter 
                           && ax1.config_.step_gpio_pin == gpio_num;
        
        // Habilitar canal si tiene algún uso
        bool enable_channel = pwm_mapped || used_by_ax0 || used_by_ax1;
        
        if (!enable_channel)
            continue;
            
        // Cachear configuración para fast path en ISR
        ch_is_pwm_mapped_[i] = pwm_mapped;
        ch_step_axis_mask_[i] = (used_by_ax0 ? 0x1 : 0) 
                                | (used_by_ax1 ? 0x2 : 0);
        ch_is_step_only_[i] = (!pwm_mapped) && (used_by_ax0 || used_by_ax1);
        
        // Optimización: si solo se usa para step, configurar rising edge only
        sConfigIC.ICPolarity = ch_is_step_only_[i] 
                               ? TIM_INPUTCHANNELPOLARITY_RISING
                               : TIM_INPUTCHANNELPOLARITY_BOTHEDGE;
        
        HAL_TIM_IC_ConfigChannel(htim_, &sConfigIC, channels[i]);
        HAL_TIM_IC_Start_IT(htim_, channels[i]);
    }
}
```

### 2.3 Decisión de Routing en ISR

```cpp
void PwmInput::on_capture(int channel, uint32_t timestamp) {
    // FAST PATH: Canal usado solo para step filtering
    if (ch_is_step_only_[channel]) {
        // Rising edge ya detectado por hardware, solo llamar callbacks
        if (ch_step_axis_mask_[channel] & 0x1) {
            odrv.get_axis(0).step_cb();  // ~100 ns
        }
        if (ch_step_axis_mask_[channel] & 0x2) {
            odrv.get_axis(1).step_cb();  // ~100 ns
        }
        return;  // EXIT early, no procesar PWM
    }

    // GENERAL PATH: Canal con PWM mapping o uso dual
    Stm32Gpio gpio = ch_gpio_[channel];
    bool current_pin_state = gpio.read();  // Leer estado actual del pin
    
    // Detectar rising edge manualmente para step
    if (last_sample_valid[channel]
        && (last_pin_state[channel] == false)
        && (current_pin_state == true)) {
        
        // Este es un rising edge filtrado → disparar step callbacks
        if (ch_step_axis_mask_[channel] & 0x1) {
            odrv.get_axis(0).step_cb();
        }
        if (ch_step_axis_mask_[channel] & 0x2) {
            odrv.get_axis(1).step_cb();
        }
    }
    
    // Procesar PWM input si está mapeado
    if (ch_is_pwm_mapped_[channel] && last_sample_valid[channel]
        && (last_pin_state[channel] != PWM_INVERT_INPUT)
        && (current_pin_state == PWM_INVERT_INPUT)) {
        
        handle_pulse(channel, timestamp - last_timestamp[channel]);
    }
    
    // Actualizar estado para próxima captura
    last_timestamp[channel] = timestamp;
    last_pin_state[channel] = current_pin_state;
    last_sample_valid[channel] = true;
}
```

**Ventaja del Fast Path**:
```
Si ch_is_step_only_ == true:
  - NO lee GPIO (ahorra ~40 ns de acceso APB)
  - NO compara estados previos (ahorra ~10 ns)
  - NO procesa PWM (ahorra ~100 ns)
  
  Total ISR time: ~150 ns vs ~300 ns (50% más rápido)
```

---

## 3. Configuración del Filtro Digital de TIM5

### 3.1 Parámetros Clave de Filtrado

El filtro digital de Input Capture se configura con dos parámetros:

```c
// En MX_TIM5_Init() - Firmware/Board/v3/Src/tim.c

htim5.Init.ClockDivision = TIM_CLOCKDIVISION_DIV2;  // ⬅️ MODIFICADO
sConfigIC.ICFilter = 15;                             // ⬅️ Ya existente
```

#### Explicación de `ClockDivision`

```
ClockDivision afecta la frecuencia de muestreo del filtro:

TIM_CLOCKDIVISION_DIV1:  fSAMPLING = fTIMER = 84 MHz
TIM_CLOCKDIVISION_DIV2:  fSAMPLING = fTIMER/2 = 42 MHz  ⬅️ ELEGIDO
TIM_CLOCKDIVISION_DIV4:  fSAMPLING = fTIMER/4 = 21 MHz

Impacto:
  - DIV1: Máxima resolución temporal, pero más interrupciones
  - DIV2: Balance entre resolución y overhead
  - DIV4: Mínimo overhead, pero menos precisión
```

**Decisión: DIV2**
- Reduce tasa de interrupciones a la mitad (importante para evitar CONTROL_DEADLINE_MISSED)
- Mantiene resolución temporal adecuada (~23.8 ns por tick)
- Filtro sigue siendo efectivo para rechazar ruido < 20 µs

#### Explicación de `ICFilter`

```
ICFilter define cuántas muestras consecutivas deben coincidir:

ICFilter = 0:   No filtering (comportamiento original EXTI)
ICFilter = 1:   2 samples @ fSAMPLING
ICFilter = 2:   4 samples @ fSAMPLING
ICFilter = 3:   8 samples @ fSAMPLING
...
ICFilter = 15:  32 samples @ fSAMPLING/32  ⬅️ MÁXIMO

Cálculo del tiempo de filtrado @ DIV2:
  fSAMPLING = 42 MHz
  Período de muestreo ICFilter=15: fSAMPLING/32 = 1.3125 MHz
  Período = 762 ns
  
  Tiempo mínimo de pulso = 32 × 762 ns ≈ 24.4 µs
```

### 3.2 Trade-offs del Filtrado

```
Análisis de compromiso:

┌──────────────┬─────────────┬───────────────┬──────────────┐
│   ICFilter   │ Tiempo mín  │ Freq máx step │ Inmunidad    │
│              │ pulso (µs)  │ (kHz @ 50%)   │ ruido        │
├──────────────┼─────────────┼───────────────┼──────────────┤
│ 0 (sin filtro│ ~0.02       │ >1000         │ Nula         │
│ 5            │ ~1.9        │ ~260          │ Baja         │
│ 10           │ ~12.2       │ ~41           │ Media        │
│ 15 (máximo)  │ ~24.4       │ ~20           │ Alta ⬅️ ELEGIDO
└──────────────┴─────────────┴───────────────┴──────────────┘

Aplicaciones CNC típicas:
  - Mach3 / LinuxCNC: 10-50 kHz máximo
  - GRBL: 5-30 kHz típico
  - Aplicaciones industriales: < 20 kHz común
  
ICFilter = 15 cubre 95% de casos de uso con máxima protección.
```

---

## 4. Modificación de `Axis::set_step_dir_active()`

### 4.1 Decisión entre EXTI y TIM5

El método modificado decide dinámicamente qué sistema usar:

```cpp
void Axis::set_step_dir_active(bool active) {
    // Determinar si TIM5 filtering está disponible y habilitado
    const bool timer_filter_supported = (config_.step_gpio_pin == 1) 
                                     || (config_.step_gpio_pin == 3);
    const bool use_timer_filter = config_.step_dir_use_timer_filter 
                                  && timer_filter_supported;

    if (active) {
        step_dir_active_ = true;

        if (use_timer_filter) {
            // Modo TIM5: Desuscribir EXTI para evitar doble conteo
            step_gpio_.unsubscribe();
            // TIM5 ISR llamará step_cb() automáticamente
            // (configurado en PwmInput::init())
        } else {
            // Modo EXTI: Fallback al comportamiento original
            if (!step_gpio_.subscribe(true, false, step_cb_wrapper, this)) {
                odrv.misconfigured_ = true;
            }
        }
    } else {
        // Desactivar step/dir (ambos modos)
        step_dir_active_ = false;
        step_gpio_.unsubscribe();  // Safe to call incluso si no suscrito
    }
}
```

### 4.2 Validación de GPIO Compatible

```cpp
const bool timer_filter_supported = (config_.step_gpio_pin == 1) 
                                 || (config_.step_gpio_pin == 3);
```

**Lógica**:
- Solo GPIO1 y GPIO3 mapean a TIM5 CH1/CH3
- Si usuario configura otro GPIO (ej. GPIO5), automáticamente usa EXTI
- No genera error, simplemente degrada gracefully

**Ejemplo de escenario**:
```python
# Usuario configuró filtro pero usa GPIO5
odrv.axis0.config.step_gpio_pin = 5
odrv.axis0.config.step_dir_use_timer_filter = True

# Comportamiento: 
# - timer_filter_supported = False (GPIO5 != 1 && GPIO5 != 3)
# - use_timer_filter = False
# - Sistema usa EXTI normalmente (sin filtro, pero funcional)
```

---

**Fin de Parte 3**

En la **Parte 4** explicaremos la implementación detallada línea por línea de los cambios en `tim.c` y `pwm_input.cpp`.

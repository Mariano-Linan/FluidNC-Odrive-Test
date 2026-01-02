# Implementación de Filtrado de Señales Step/Dir mediante TIM5 Input Capture
## Parte 4: Implementación Detallada del Código

---

## 1. Modificaciones en `Firmware/Board/v3/Src/tim.c`

### 1.1 Cambio en `MX_TIM5_Init()` - Clock Division

**Ubicación**: `Firmware/Board/v3/Src/tim.c` línea ~270

```c
void MX_TIM5_Init(void)
{
  TIM_MasterConfigTypeDef sMasterConfig;
  TIM_IC_InitTypeDef sConfigIC;

  htim5.Instance = TIM5;
  htim5.Init.Prescaler = 0;
  htim5.Init.CounterMode = TIM_COUNTERMODE_UP;
  htim5.Init.Period = 0xFFFFFFFF;
  
  // ━━━━━━━━━━━━━━ CAMBIO CRÍTICO ━━━━━━━━━━━━━━
  htim5.Init.ClockDivision = TIM_CLOCKDIVISION_DIV2;  // Antes: DIV1
  // ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  
  if (HAL_TIM_IC_Init(&htim5) != HAL_OK)
  {
    _Error_Handler(__FILE__, __LINE__);
  }
  
  // ... resto del código sin cambios ...
```

**Análisis del cambio**:

```
ANTES (TIM_CLOCKDIVISION_DIV1):
  Timer counter clock: 84 MHz (sin cambio)
  Sampling freq (para ICFilter): 84 MHz
  Cada tick del contador: 11.9 ns
  
DESPUÉS (TIM_CLOCKDIVISION_DIV2):
  Timer counter clock: 84 MHz (SIN CAMBIO - el contador sigue a 84 MHz)
  Sampling freq (para ICFilter): 42 MHz  ⬅️ ESTO CAMBIA
  Cada tick del contador: 11.9 ns (SIN CAMBIO)
  
¿Qué cambia realmente?
  - NO cambia la velocidad del contador (sigue incrementando @ 84 MHz)
  - NO cambia la precisión de timestamps (CCR sigue capturando @ 84 MHz)
  - SÍ cambia la frecuencia de muestreo del filtro digital (ICFilter)
  - SÍ reduce la tasa máxima de interrupciones en canales BOTHEDGE
```

**Impacto en el filtro digital**:

```c
// Con ICFilter = 15:
// 
// DIV1: Muestras @ 84 MHz / 8 = 10.5 MHz → período 95.2 ns
//       Filtrado requiere: 32 × 95.2 ns ≈ 3.05 µs
//
// DIV2: Muestras @ 42 MHz / 8 = 5.25 MHz → período 190.4 ns
//       Filtrado requiere: 32 × 190.4 ns ≈ 6.09 µs
//
// (Nota: El cambio de DIV2 AUMENTA el tiempo de filtrado, no lo reduce)
```

**CORRECCIÓN IMPORTANTE**: El cambio a DIV2 NO es una optimización de performance sino una **necesidad para evitar CONTROL_DEADLINE_MISSED**. Ver Parte 5 para detalles.

### 1.2 Configuración de Input Capture - ICFilter

**Ubicación**: `Firmware/Board/v3/Src/tim.c` línea ~283-286

```c
sConfigIC.ICPolarity = TIM_INPUTCHANNELPOLARITY_BOTHEDGE;
sConfigIC.ICSelection = TIM_ICSELECTION_DIRECTTI;
sConfigIC.ICPrescaler = TIM_ICPSC_DIV1;
sConfigIC.ICFilter = 15;  // ⬅️ Máximo filtrado (ya existía)
```

**Análisis detallado**:

| Parámetro | Valor | Significado |
|-----------|-------|-------------|
| `ICPolarity` | `BOTHEDGE` | Captura en rising Y falling edge (requerido para PWM input) |
| `ICSelection` | `DIRECTTI` | Entrada directa del pin (TI1 → IC1, TI2 → IC2, etc.) |
| `ICPrescaler` | `DIV1` | Sin prescaler, capturar cada evento detectado |
| `ICFilter` | `15` | Máximo filtrado digital (32 samples @ fSAMPLING/32) |

**Nota**: `ICPolarity` puede ser sobreescrito por canal en `PwmInput::init()` para optimización.

### 1.3 Cambio de Prioridad NVIC - TIM5_IRQn

**Ubicación**: `Firmware/Board/v3/Src/tim.c` línea ~471-473

```c
void HAL_TIM_IC_MspInit(TIM_HandleTypeDef* tim_icHandle)
{
  if(tim_icHandle->Instance==TIM5)
  {
    __HAL_RCC_TIM5_CLK_ENABLE();

    /* TIM5 interrupt Init */
    // ━━━━━━━━━━━━━━━━━━━━ CAMBIO CRÍTICO ━━━━━━━━━━━━━━━━━━━━
    // Keep TIM5 (step filtering) lower priority than the control loop (prio 5)
    // to avoid preempting the control loop and causing CONTROL_DEADLINE_MISSED.
    HAL_NVIC_SetPriority(TIM5_IRQn, 6, 0);  // Antes: (TIM5_IRQn, 1, 0)
    // ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    HAL_NVIC_EnableIRQ(TIM5_IRQn);
  }
}
```

**Tabla de prioridades del sistema ODrive**:

```
┌─────────────────────────┬──────────┬────────────────────────┐
│ Componente              │ Prioridad│ Comentario             │
├─────────────────────────┼──────────┼────────────────────────┤
│ SysTick                 │ 15       │ Más baja (FreeRTOS)    │
│ ADC DMA                 │ 10       │ Lectura corriente      │
│ UART                    │ 7-8      │ Comunicaciones         │
│ TIM5 (step filtering)   │ 6  ⬅️    │ MODIFICADO             │
│ Control Loop (OTG_HS)   │ 5        │ CRÍTICO - No preemptar │
│ Motor PWM timers        │ 3-4      │ Alta prioridad         │
│ TIM5 (original)         │ 1  ❌    │ PROBLEMA: muy alta     │
└─────────────────────────┴──────────┴────────────────────────┘

Regla de oro: Nunca interrumpir el control loop con tareas no críticas.
```

**Justificación del cambio**:

```
Prioridad 1 (original):
  - TIM5 podía interrumpir control loop
  - Control loop @ 8 kHz → período 125 µs
  - Si TIM5 ISR toma 300 ns y ocurre repetidamente durante control loop:
    • 300 ns × 10 interrupciones = 3 µs overhead
    • Si control loop ya está cerca del límite → DEADLINE MISSED
    
Prioridad 6 (nuevo):
  - Control loop (prio 5) nunca es interrumpido por TIM5
  - TIM5 espera a que control loop termine
  - Latencia adicional en step detection: ~máximo 125 µs (aceptable)
  - Eliminación de CONTROL_DEADLINE_MISSED observados en testing
```

---

## 2. Modificaciones en `Firmware/MotorControl/pwm_input.cpp`

### 2.1 Inicialización - `PwmInput::init()`

**Ubicación**: `Firmware/MotorControl/pwm_input.cpp` línea ~5-50

```cpp
void PwmInput::init() {
    TIM_IC_InitTypeDef sConfigIC;
    // Default to both edges; may be overridden per-channel below
    sConfigIC.ICPolarity = TIM_INPUTCHANNELPOLARITY_BOTHEDGE;
    sConfigIC.ICSelection = TIM_ICSELECTION_DIRECTTI;
    sConfigIC.ICPrescaler = TIM_ICPSC_DIV1;
    sConfigIC.ICFilter = 15;

    uint32_t channels[] = {TIM_CHANNEL_1, TIM_CHANNEL_2, TIM_CHANNEL_3, TIM_CHANNEL_4};

    for (size_t i = 0; i < 4; ++i) {
        // ━━━━━━━━━━━━━━━━ NUEVA LÓGICA ━━━━━━━━━━━━━━━━
        // Enable channel either if it's used for PWM mapping OR if an axis
        // intends to use this TIM5 channel for step filtering (based on step pin).
        
        bool pwm_mapped = fibre::is_endpoint_ref_valid(
            odrv.config_.pwm_mappings[i].endpoint);
        bool enable_channel = pwm_mapped;
        
        // Map channel index [0..3] to GPIO number via gpios_[i]
        uint16_t gpio_num = gpios_[i];
        
        // Check Axis 0
        Axis& ax0 = odrv.get_axis(0);
        bool used_by_ax0 = ax0.config_.step_dir_use_timer_filter 
                           && ax0.config_.step_gpio_pin == gpio_num;
        enable_channel = enable_channel || used_by_ax0;
        
        // Check Axis 1
        Axis& ax1 = odrv.get_axis(1);
        bool used_by_ax1 = ax1.config_.step_dir_use_timer_filter 
                           && ax1.config_.step_gpio_pin == gpio_num;
        enable_channel = enable_channel || used_by_ax1;

        if (!enable_channel)
            continue;

        // ━━━━━━━━━━━ OPTIMIZACIÓN: STEP-ONLY MODE ━━━━━━━━━━━
        // If the channel is only used for step filtering (no PWM mapping),
        // we only need rising edges. This reduces IRQ rate by 2x and ISR load.
        bool step_filtered_only = (!pwm_mapped) && (used_by_ax0 || used_by_ax1);
        
        // Cache per-channel configuration for ISR fast path
        ch_is_pwm_mapped_[i] = pwm_mapped;
        ch_step_axis_mask_[i] = (used_by_ax0 ? 0x1 : 0) 
                                | (used_by_ax1 ? 0x2 : 0);
        ch_is_step_only_[i] = step_filtered_only;
        
        // Cache GPIO for ISR
        ch_gpio_[i] = get_gpio(gpios_[i]);

        // ━━━━━━ OPTIMIZACIÓN: CONFIGURAR POLARIDAD POR USO ━━━━━━
        sConfigIC.ICPolarity = step_filtered_only 
                               ? TIM_INPUTCHANNELPOLARITY_RISING
                               : TIM_INPUTCHANNELPOLARITY_BOTHEDGE;

        HAL_TIM_IC_ConfigChannel(htim_, &sConfigIC, channels[i]);
        HAL_TIM_IC_Start_IT(htim_, channels[i]);
    }
}
```

**Análisis de la lógica de decisión**:

```
Para cada canal i ∈ [0, 1, 2, 3]:

1. Verificar si tiene PWM mapping:
   pwm_mapped = ¿config_.pwm_mappings[i].endpoint es válido?
   
2. Obtener número de GPIO correspondiente:
   gpio_num = gpios_[i]  // ej. [1, 2, 3, 4] para v3.5+
   
3. Para Axis 0:
   used_by_ax0 = (ax0.step_dir_use_timer_filter == true)
                 AND (ax0.step_gpio_pin == gpio_num)
                 
4. Para Axis 1:
   used_by_ax1 = (ax1.step_dir_use_timer_filter == true)
                 AND (ax1.step_gpio_pin == gpio_num)
                 
5. Habilitar canal si:
   enable_channel = pwm_mapped OR used_by_ax0 OR used_by_ax1
   
6. Determinar modo de optimización:
   step_filtered_only = (NOT pwm_mapped) AND (used_by_ax0 OR used_by_ax1)
   
7. Configurar polaridad:
   IF step_filtered_only:
     ICPolarity = RISING  → Reduce interrupciones a la mitad
   ELSE:
     ICPolarity = BOTHEDGE → Necesario para PWM measurement
```

**Ejemplo de configuración**:

```python
# Configuración del usuario:
odrv.axis0.config.step_gpio_pin = 3
odrv.axis0.config.step_dir_use_timer_filter = True
odrv.config.pwm_mappings[2].endpoint = None  # No PWM mapping

# Resultado en PwmInput::init() para canal 2 (GPIO3):
i = 2
gpio_num = 3
pwm_mapped = False
used_by_ax0 = (True AND (3 == 3)) = True
used_by_ax1 = (False AND ...) = False
enable_channel = False OR True OR False = True
step_filtered_only = (NOT False) AND (True OR False) = True

ch_is_pwm_mapped_[2] = False
ch_step_axis_mask_[2] = 0x1  # Solo axis 0
ch_is_step_only_[2] = True
sConfigIC.ICPolarity = RISING  # ⬅️ Optimizado
```

### 2.2 ISR Handler - `PwmInput::on_capture(int channel, uint32_t timestamp)`

**Ubicación**: `Firmware/MotorControl/pwm_input.cpp` línea ~81-127

```cpp
void PwmInput::on_capture(int channel, uint32_t timestamp) {
    static uint32_t last_timestamp[4] = { 0 };
    static bool last_pin_state[4] = { false };
    static bool last_sample_valid[4] = { false };

    if (channel >= 4)
        return;
        
    // ━━━━━━━━━━━━━━━━ FAST PATH ━━━━━━━━━━━━━━━━
    // Fast path: STEP-only channel configured as rising-edge capture
    if (ch_is_step_only_[channel]) {
        // Hardware ya detectó rising edge y aplicó filtro digital
        // Solo necesitamos disparar los callbacks
        if (ch_step_axis_mask_[channel] & 0x1) {
            odrv.get_axis(0).step_cb();
        }
        if (ch_step_axis_mask_[channel] & 0x2) {
            odrv.get_axis(1).step_cb();
        }
        return;  // EXIT early, no procesar PWM
    }

    // ━━━━━━━━━━━━━━━━ GENERAL PATH ━━━━━━━━━━━━━━━━
    // General path: possibly both-edge capture (RC mapping present)
    Stm32Gpio gpio = ch_gpio_[channel];
    if (!gpio)
        return;
    bool current_pin_state = gpio.read();

    // On filtered rising edge, trigger step callback for any axis that
    // is configured to use this GPIO as step with timer filtering enabled.
    if (last_sample_valid[channel]
        && (last_pin_state[channel] == false)
        && (current_pin_state == true)) {
        
        // Este es un rising edge detectado por TIM5 con filtro aplicado
        if (ch_step_axis_mask_[channel] & 0x1) {
            odrv.get_axis(0).step_cb();
        }
        if (ch_step_axis_mask_[channel] & 0x2) {
            odrv.get_axis(1).step_cb();
        }
    }

    // PWM input processing (original logic)
    if (ch_is_pwm_mapped_[channel] && last_sample_valid[channel]
        && (last_pin_state[channel] != PWM_INVERT_INPUT)
        && (current_pin_state == PWM_INVERT_INPUT)) {
        
        handle_pulse(channel, timestamp - last_timestamp[channel]);
    }

    last_timestamp[channel] = timestamp;
    last_pin_state[channel] = current_pin_state;
    last_sample_valid[channel] = true;
}
```

**Performance del Fast Path**:

```
Benchmark (estimado @ 168 MHz Cortex-M4):

Fast Path (step-only):
  1. Check ch_is_step_only_[channel]:        ~2 cycles (array lookup)
  2. Check ch_step_axis_mask_[channel]:      ~2 cycles
  3. get_axis(0):                            ~5 cycles (pointer arithmetic)
  4. step_cb():                              ~60 cycles (descrito abajo)
  5. Return:                                 ~2 cycles
  
  TOTAL: ~71 cycles ≈ 422 ns @ 168 MHz
  
General Path (pwm + step):
  1. Same checks:                            ~10 cycles
  2. gpio.read():                            ~20 cycles (APB access)
  3. State comparisons:                      ~10 cycles
  4. step_cb() if triggered:                 ~60 cycles
  5. handle_pulse() if triggered:            ~100 cycles
  6. Update state variables:                 ~10 cycles
  
  TOTAL: ~210 cycles ≈ 1.25 µs @ 168 MHz
  
Speedup: 1250 ns / 422 ns ≈ 3x más rápido
```

### 2.3 Detalle de `Axis::step_cb()`

**Ubicación**: `Firmware/MotorControl/axis.cpp` línea ~117-122

```cpp
void Axis::step_cb() {
    if (step_dir_active_) {
        dir_gpio_.read() ? ++steps_ : --steps_;
        controller_.input_pos_updated();
    }
}
```

**Análisis detallado**:

```
1. Check step_dir_active_:               ~2 cycles (boolean check)
2. dir_gpio_.read():                     ~20 cycles (GPIO read, puede cachar)
3. Conditional increment/decrement:      ~3 cycles (ALU operation)
4. controller_.input_pos_updated():      ~30 cycles (inline function)
   └─> Marca flag para que control loop recalcule

TOTAL: ~55 cycles ≈ 327 ns @ 168 MHz
```

**Nota importante sobre `dir_gpio_.read()`**:
```
Si dir_gpio está en el mismo puerto que step_gpio (típicamente GPIOA),
el valor del puerto ya está en caché del CPU → ~5 cycles en lugar de ~20.

Optimización de hardware: Lectura consecutiva del mismo GPIO port es rápida.
```

---

## 3. Modificaciones en Headers

### 3.1 `Firmware/MotorControl/pwm_input.hpp`

**Líneas 21-29 agregadas**:

```cpp
class PwmInput {
    // ... código existente ...
    
private:
    // ━━━━━━━━━━━━ NUEVOS CAMPOS ━━━━━━━━━━━━
    // Cached per-channel configuration to avoid recomputation in ISR
    
    // ch_step_axis_mask_: bit0 → axis0 uses this channel for STEP (with timer filter)
    //                     bit1 → axis1 uses this channel for STEP
    std::array<uint8_t, 4> ch_step_axis_mask_ = { {0, 0, 0, 0} };
    
    // ch_is_pwm_mapped_: true if RC PWM mapping is configured for this channel
    std::array<bool, 4> ch_is_pwm_mapped_ = { {false, false, false, false} };
    
    // ch_is_step_only_: true if used for STEP filtering and NOT PWM mapped
    std::array<bool, 4> ch_is_step_only_ = { {false, false, false, false} };
    
    // ch_gpio_: cached GPIO for each channel
    std::array<Stm32Gpio, 4> ch_gpio_;
};
```

**Justificación del cacheo**:

```
Sin cacheo (computar en ISR):
  for each interrupt:
    check if axis0.config.step_gpio_pin == this_gpio  (~50 ns)
    check if axis0.config.step_dir_use_timer_filter    (~30 ns)
    ... repeat for axis1 ...
  Total overhead: ~160 ns adicionales POR INTERRUPCIÓN
  
Con cacheo (computar en init):
  One-time cost: ~1 µs total durante inicialización
  ISR overhead: ~2-5 ns (solo array lookup)
  
Ahorro: ~155 ns × N_interruptions
  @ 40 kHz step rate: 155 ns × 40,000 = 6.2 ms/s ≈ 0.6% CPU ahorrado
  
NOTA: Este ahorro es SIGNIFICATIVO pero NO es el objetivo principal.
El objetivo principal es EVITAR CONTROL_DEADLINE_MISSED mediante prioridad NVIC.
El cacheo es una optimización secundaria que reduce overhead.
```

### 3.2 `Firmware/MotorControl/axis.hpp`

**Línea 83 agregada**:

```cpp
struct Config_t {
    // ... campos existentes ...
    
    bool step_dir_use_timer_filter = false; 
    // ⬆️ If true and step pin is on GPIO1..4, use TIM5 input capture filtering
    
    // ... más campos ...
};
```

---

**Fin de Parte 4**

En la **Parte 5** (final) cubriremos las optimizaciones adicionales realizadas y la resolución del problema de CONTROL_DEADLINE_MISSED.

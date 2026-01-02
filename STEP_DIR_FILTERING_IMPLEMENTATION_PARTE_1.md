# Implementación de Filtrado de Señales Step/Dir mediante TIM5 Input Capture
## Parte 1: Introducción y Análisis del Problema

---

## 1. Contexto y Motivación del Proyecto

### 1.1 El Problema Original: Ruido en Señales Step/Dir

Este proyecto surge de un problema crítico encontrado en aplicaciones CNC con el ODrive v3.5 (FW 0.5.6): **ruido eléctrico en las señales de step/dir que causaba conteos erróneos de pasos**, resultando en:

- **Pérdida de precisión de posicionamiento**: El motor ejecutaba pasos fantasma debido a flancos espurios detectados como válidos
- **Movimientos no deseados**: Pulsos de ruido eran interpretados como comandos de movimiento legítimos
- **Imposibilidad de uso en entornos industriales**: Ambientes con EMI (Electromagnetic Interference) severo causaban comportamiento impredecible

#### Características del Ruido Observado

El análisis con osciloscopio reveló:

1. **Pulsos espurios de muy corta duración** (< 1-2 µs) en los flancos de la señal step
2. **Rebotes mecánicos** si el driver step/dir tenía componentes electromecánicos en la cadena
3. **Acoplamientos capacitivos** desde cables de potencia de motores cercanos
4. **Ground loops** en instalaciones con múltiples fuentes de alimentación

```
Señal Step Real (ideal):
     ┌──────┐      ┌──────┐      ┌──────┐
     │      │      │      │      │      │
─────┘      └──────┘      └──────┘      └─────
     |<-T->|

Señal Step con Ruido (observada):
     ┌┐┌────┐ ┌┐   ┌──────┐      ┌┐┌────┐
     ││││    │ ││   │      │      │││    │
─────┘└┘└────┘─┘└───┘      └──────┘└┘────┘
      ↑  Ruido detectado como pasos extras
```

### 1.2 Requisitos de la Solución

Basándose en el análisis del problema, se establecieron los siguientes requisitos técnicos:

#### Requisitos Funcionales

1. **Filtrado por ancho de pulso**
   - Medir la duración de cada pulso step
   - Rechazar pulsos con duración < umbral configurable
   - Mantener compatibilidad con pulsos válidos (típicamente > 5 µs)

2. **Configurabilidad**
   - Parámetro `step_dir_use_timer_filter` para habilitar/deshabilitar
   - Compatible con configuración existente de GPIO
   - Sin cambios disruptivos para usuarios existentes

3. **Visibilidad diagnóstica**
   - Contador de pulsos rechazados
   - Información de última medición
   - Capacidad de debug en tiempo real

#### Requisitos No Funcionales

1. **Performance**
   - **Latencia mínima**: No agregar retardo significativo (< 1 µs)
   - **Overhead de CPU**: Minimal impact en el control loop crítico
   - **Determinismo**: No causar `CONTROL_DEADLINE_MISSED`

2. **Confiabilidad**
   - **Fail-safe**: En caso de error, volver a modo sin filtro
   - **Robustez**: Manejar casos extremos (frecuencias muy altas, duty cycles extremos)
   - **Validación**: No introducir nuevos modos de fallo

3. **Compatibilidad**
   - Funcionar con GPIOs existentes utilizados para step/dir
   - No interferir con PWM input capture (RC servo mapping)
   - Mantener compatibilidad con `step_dir_always_on`

---

## 2. Análisis de Alternativas Consideradas

### 2.1 Alternativa 1: Filtrado por Software en EXTI ISR

**Descripción**: Modificar el callback EXTI para medir tiempos entre flancos usando `micros()`.

**Pros**:
- Implementación sencilla
- No requiere recursos de hardware adicionales
- Fácil de entender y mantener

**Contras**:
- ⚠️ **Latencia variable**: `micros()` puede tardar varios microsegundos
- ⚠️ **Bloqueo en ISR**: Medición de flanco descendente requeriría suscripción a ambos flancos
- ⚠️ **Race conditions**: Estado compartido entre rising/falling edges
- ⚠️ **Overhead**: Cada interrupción ejecutaría código extra incluso para pulsos válidos

**Decisión**: ❌ **Rechazada** - Demasiado overhead e impacto en determinismo

### 2.2 Alternativa 2: Filtro RC Analógico Externo

**Descripción**: Agregar circuito RC pasivo en la entrada step.

**Pros**:
- Sin overhead de software
- Solución probada en la industria
- Costo mínimo (< $0.10)

**Contras**:
- ⚠️ **No configurable**: Requiere cambio físico para ajustar
- ⚠️ **Modificación de hardware**: No aplicable a ODrives ya desplegadas
- ⚠️ **Distorsión de señal**: RC altera los flancos, puede causar problemas con señales rápidas
- ⚠️ **No escalable**: Cada instalación necesita tuning manual

**Decisión**: ❌ **Rechazada** - No es una solución de firmware, requiere modificaciones de PCB

### 2.3 Alternativa 3: TIM5 Input Capture con Filtro Digital Integrado

**Descripción**: Usar el periférico TIM5 del STM32 con su filtro digital de hardware.

**Pros**:
- ✅ **Hardware filtering**: STM32 TIM5 tiene filtro digital configurable (ICFilter)
- ✅ **Captura automática**: Timestamp capturado en hardware sin latencia
- ✅ **Sin overhead de CPU**: El timer hace el trabajo pesado
- ✅ **Recursos existentes**: TIM5 ya está configurado para PWM input en ODrive
- ✅ **Precisión**: Resolución de 1 ciclo de clock (11.9 ns @ 84 MHz)

**Contras**:
- ⚠️ **Complejidad de implementación**: Requiere entender TIM5, GPIO AF, y interacción con PWM input
- ⚠️ **GPIOs limitados**: Solo GPIO1 (PA0) y GPIO3 (PA2) conectados a TIM5
- ⚠️ **Riesgo de conflicto**: Debe coexistir con PWM input capture

**Decisión**: ✅ **SELECCIONADA** - Mejor balance entre performance, configurabilidad y no-invasividad

---

## 3. Fundamentos Técnicos de la Solución

### 3.1 STM32F405 Timer Input Capture

El STM32F405RG (MCU del ODrive v3.5) tiene múltiples timers avanzados. TIM5 es un timer de propósito general de 32-bit con las siguientes características relevantes:

#### Características de TIM5

```
Timer Base:
- 32-bit auto-reload counter (0x00000000 - 0xFFFFFFFF)
- Prescaler de 16-bit (permite dividir clock)
- Clock source: APB1 timer clock (84 MHz en ODrive)
- 4 canales independientes de Input Capture

Input Capture por Canal:
- Detección de flanco configurable (rising, falling, both)
- Filtro digital integrado (ICFilter: 0-15 samples)
- Prescaler de captura (1:1, 1:2, 1:4, 1:8)
- Registro de captura CCRx (32-bit timestamp)
- Interrupción por captura (CCxIF flag)
```

#### Mapeo de GPIO a TIM5 en ODrive v3.5

```c
TIM5 Channel Mapping (ODrive v3.5):
  CH1 → PA0 → GPIO1 (default step pin para axis1)
  CH2 → PA1 → GPIO2 (no usado típicamente)
  CH3 → PA2 → GPIO3 (default step pin para axis0)
  CH4 → PA3 → GPIO4 (no usado típicamente)

Nota: Solo CH1 y CH3 son accesibles en conectores de usuario
```

### 3.2 Filtro Digital de Input Capture (ICFilter)

El parámetro `ICFilter` en `TIM_IC_InitTypeDef` controla un filtro digital de muestreo:

```
ICFilter = 0:  Sin filtro, cada transición genera evento
ICFilter = 1:  Requiere 2 muestras consecutivas iguales @ fSAMPLING
ICFilter = 2:  Requiere 4 muestras consecutivas iguales @ fSAMPLING
...
ICFilter = 15: Requiere 32 muestras consecutivas iguales @ fSAMPLING/32

donde fSAMPLING depende de CKD (Clock Division):
  CKD = DIV1: fSAMPLING = fTIMER = 84 MHz
  CKD = DIV2: fSAMPLING = fTIMER/2 = 42 MHz
  CKD = DIV4: fSAMPLING = fTIMER/4 = 21 MHz
```

#### Cálculo del Tiempo de Filtrado

Para `ICFilter = 15` (máximo) y `CKD = DIV2`:

```
Muestras requeridas: 32
Frecuencia de muestreo: 42 MHz / 32 = 1.3125 MHz
Período de muestreo: 762 ns

Tiempo mínimo de filtrado = 32 × 762 ns = 24.4 µs
```

Esto significa que un pulso debe permanecer estable durante ~24 µs para ser reconocido, lo cual **filtra efectivamente ruido de alta frecuencia** pero también limita la frecuencia máxima de step.

### 3.3 Estrategia de Configuración Adoptada

Basándose en el análisis, se eligió:

```c
// Configuración en MX_TIM5_Init() - Firmware/Board/v3/Src/tim.c
htim5.Init.ClockDivision = TIM_CLOCKDIVISION_DIV2;  // fSAMPLING = 42 MHz
sConfigIC.ICFilter = 15;                             // Máximo filtrado
sConfigIC.ICPolarity = TIM_INPUTCHANNELPOLARITY_BOTHEDGE; // Detectar ambos flancos
```

**Justificación**:

1. **DIV2 vs DIV1**: Reduce frecuencia de interrupciones sin sacrificar mucho la resolución temporal
2. **ICFilter = 15**: Máxima inmunidad a ruido, adecuado para entornos industriales
3. **BOTHEDGE**: Permite tanto PWM input capture como detección de step rising edge

---

## 4. Arquitectura de la Solución Implementada

### 4.1 Visión General del Flujo de Datos

```
┌─────────────────────────────────────────────────────────────┐
│  Driver Step/Dir Externo (ej. Mach3, LinuxCNC, GRBL)       │
└────────────┬────────────────────────────────────────────────┘
             │ Señal Step con ruido
             ▼
┌─────────────────────────────────────────────────────────────┐
│  GPIO1/GPIO3 (PA0/PA2) - Pin físico del ODrive              │
└────────────┬────────────────────────────────────────────────┘
             │
             ├──────────────────┬──────────────────────────────┐
             │                  │                              │
             ▼                  ▼                              ▼
     ┌──────────────┐   ┌──────────────┐          ┌──────────────────┐
     │  EXTI Line   │   │ TIM5 CH1/CH3 │          │  Alternate       │
     │  (Original)  │   │ Input Capture│          │  Function        │
     │              │   │  (NUEVO)     │          │  Routing         │
     └──────┬───────┘   └──────┬───────┘          └──────────────────┘
            │                  │
            │ Deshabilitado    │ Habilitado si
            │ si timer filter  │ step_dir_use_timer_filter = true
            │ activo           │
            ▼                  ▼
     ┌──────────────┐   ┌──────────────────────────────────┐
     │ step_cb()    │   │ TIM5 Digital Filter (ICFilter=15)│
     │ directo      │   │  - Muestrea @ 42 MHz             │
     │ (fallback)   │   │  - Requiere 32 muestras estables │
     │              │   │  - Rechaza pulsos < ~24 µs       │
     └──────────────┘   └──────┬───────────────────────────┘
                               │ Solo pulsos filtrados
                               ▼
                        ┌──────────────────────┐
                        │ TIM5_IRQHandler      │
                        │ (Firmware/Board/v3/  │
                        │  Src/stm32f4xx_it.c) │
                        └──────┬───────────────┘
                               │
                               ▼
                        ┌──────────────────────┐
                        │ PwmInput::on_capture │
                        │ (pwm_input.cpp)      │
                        └──────┬───────────────┘
                               │
                        ┌──────┴────────────────────────────┐
                        │ Decisión de routing:              │
                        │ - ¿Es canal step-only? → fast path│
                        │ - ¿Tiene PWM mapping? → general   │
                        └──────┬────────────────────────────┘
                               │
                  ┌────────────┴────────────┐
                  │                         │
                  ▼                         ▼
          ┌──────────────┐         ┌──────────────────┐
          │ axis.step_cb()│         │ handle_pulse()   │
          │ Incrementa   │         │ (PWM RC servo)   │
          │ contador steps│         └──────────────────┘
          └──────┬───────┘
                 │
                 ▼
          ┌─────────────────────────┐
          │ Controller::            │
          │ input_pos_updated()     │
          │ Actualiza posición      │
          └─────────────────────────┘
```

### 4.2 Componentes Modificados

La implementación toca los siguientes archivos del firmware ODrive:

| Archivo | Modificaciones | Propósito |
|---------|---------------|-----------|
| `Firmware/Board/v3/Src/tim.c` | `MX_TIM5_Init()`, `HAL_TIM_IC_MspInit()` | Configurar TIM5 con filtro digital, ajustar prioridad NVIC |
| `Firmware/MotorControl/pwm_input.cpp` | `init()`, `on_capture()` | Routing de eventos de captura a step_cb() correcto |
| `Firmware/MotorControl/pwm_input.hpp` | Agregar campos de estado | Cachear configuración por canal |
| `Firmware/MotorControl/axis.cpp` | `set_step_dir_active()` | Decidir entre EXTI vs TIM5 |
| `Firmware/MotorControl/axis.hpp` | `Config_t::step_dir_use_timer_filter` | Flag de configuración |
| `Firmware/odrive-interface.yaml` | Exponer configuración | Hacer configurable vía odrivetool |

---

## 5. Decisiones de Diseño Críticas

### 5.1 ¿Por Qué TIM5 y No Otro Timer?

**TIM5 fue elegido porque**:

1. ✅ Ya estaba configurado para PWM input en ODrive firmware original
2. ✅ Es un timer de 32-bit (TIM2 y TIM5 son los únicos 32-bit en STM32F405)
3. ✅ Tiene 4 canales, suficientes para ambos ejes + PWM inputs
4. ✅ Los GPIOs default para step (GPIO1, GPIO3) mapean a TIM5 CH1/CH3
5. ✅ No requiere reconfigurar GPIO AF modes (ya estaban en AF2 para PWM)

### 5.2 ¿Por Qué No Usar DMA con Timer?

Si bien DMA podría capturar timestamps sin intervención del CPU, se rechazó porque:

- DMA agregaría complejidad sin beneficio claro (la ISR es muy ligera)
- Requeriría buffers circulares y lógica de procesamiento adicional
- El overhead de configurar DMA no justifica el ahorro de CPU en este caso
- ISR de captura es suficientemente rápida (< 1 µs)

### 5.3 Estrategia de Coexistencia con PWM Input

ODrive usa TIM5 para leer señales PWM de control remoto (RC servo). La solución debe:

✅ **Permitir que un canal sea simultáneamente**:
- PWM input (medir ancho de pulso para RC mapping)
- Step input (contar flancos para step/dir)

Esto se logra mediante:

```cpp
// En PwmInput::init()
bool pwm_mapped = fibre::is_endpoint_ref_valid(odrv.config_.pwm_mappings[i].endpoint);
bool used_by_ax0 = ax0.config_.step_dir_use_timer_filter && ax0.config_.step_gpio_pin == gpio_num;
bool enable_channel = pwm_mapped || used_by_ax0 || used_by_ax1;

// Configurar polaridad según uso
// NOTA: La polaridad se configura dinámicamente en init() basada en el uso real del canal
// No es una optimización sino una necesidad arquitectónica
sConfigIC.ICPolarity = step_filtered_only ? TIM_INPUTCHANNELPOLARITY_RISING
                                          : TIM_INPUTCHANNELPOLARITY_BOTHEDGE;
```

**Justificación técnica**:
- Si un canal solo se usa para step (sin PWM mapping), configurar RISING edge only es válido porque no necesitamos detectar falling edges
- Si un canal tiene PWM mapping, DEBE usar BOTHEDGE para medir el ancho de pulso
- Esta decisión se toma en tiempo de inicialización, no en ISR

---

**Fin de Parte 1**

En la **Parte 2** analizaremos en detalle el código original basado en EXTI y sus limitaciones.

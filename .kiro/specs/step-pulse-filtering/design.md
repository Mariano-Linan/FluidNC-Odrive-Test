# Step Pulse Width Filtering Design

## Overview

This design implements configurable pulse width filtering for the ODrive step/dir interface to improve noise immunity. The system will measure the duration of step pulses and only register those that meet or exceed a configurable minimum width threshold.

The implementation leverages the existing GPIO interrupt infrastructure and adds timing measurement capabilities using the STM32's microsecond timer functionality.

## Architecture

### High-Level Flow

1. **Rising Edge Detection**: When a step pulse rising edge is detected, record the timestamp
2. **Falling Edge Detection**: When the falling edge is detected, calculate pulse width
3. **Filtering Decision**: Compare pulse width against configured threshold
4. **Step Registration**: If pulse width is valid, increment/decrement step counter

### State Machine

The pulse filtering operates as a simple state machine per axis:

```
IDLE → PULSE_HIGH → IDLE
  ↑        ↓         ↑
  └────────┴─────────┘
```

- **IDLE**: Waiting for rising edge
- **PULSE_HIGH**: Measuring pulse width, waiting for falling edge

## Components and Interfaces

### Modified Axis Class

The `Axis` class will be extended with the following members:

```cpp
class Axis {
    // ... existing members ...
    
    // Pulse filtering state
    enum class PulseState {
        IDLE,
        PULSE_HIGH
    };
    
    PulseState pulse_state_ = PulseState::IDLE;
    uint32_t pulse_start_time_us_ = 0;
    uint32_t rejected_pulses_count_ = 0;
    uint32_t last_pulse_width_us_ = 0;
    
    // Configuration
    struct Config_t {
        // ... existing config ...
        uint32_t step_pulse_min_width_us = 0; // 0 = disabled
    };
    
    // Methods
    void step_rising_edge_cb();
    void step_falling_edge_cb();
    bool is_pulse_width_valid(uint32_t width_us);
    void register_valid_step();
};
```

### GPIO Subscription Changes

The current implementation subscribes only to rising edges. The new implementation will:

1. Subscribe to both rising and falling edges when filtering is enabled
2. Use separate callbacks for rising and falling edges
3. Fall back to rising-edge-only mode when filtering is disabled

### Timing Infrastructure

The design will use the existing `micros()` function from `utils.hpp` for timestamp measurement:

```cpp
uint32_t micros(void); // Returns microseconds since boot
```

This provides sufficient resolution for pulse width measurement in the microsecond range.

## Data Models

### Configuration Structure

```cpp
struct StepPulseFilterConfig {
    uint32_t min_width_us;      // Minimum pulse width in microseconds (0 = disabled)
    bool enabled;               // Derived from min_width_us > 0
};
```

### Runtime State

```cpp
struct StepPulseFilterState {
    PulseState state;           // Current state machine state
    uint32_t start_time_us;     // Timestamp when pulse went high
    uint32_t rejected_count;    // Number of rejected pulses
    uint32_t last_width_us;     // Last measured pulse width (for diagnostics)
};
```

### Interface Additions

The following will be added to the YAML interface definition:

```yaml
ODrive.Axis.Config:
  attributes:
    step_pulse_min_width_us:
      type: uint32
      unit: µs
      doc: |
        Minimum step pulse width in microseconds. Pulses shorter than this 
        will be rejected. Set to 0 to disable filtering.

ODrive.Axis:
  attributes:
    step_pulse_rejected_count:
      type: readonly uint32
      doc: Number of step pulses rejected due to insufficient width
    step_pulse_last_width_us:
      type: readonly uint32
      unit: µs
      doc: Width of the last measured step pulse in microseconds
```

## Error Handling

### Failure Modes and Responses

1. **Timer Overflow**: If `micros()` overflows during measurement, the pulse will be accepted (fail-safe)
2. **Invalid Configuration**: Values > 1000000µs (1 second) will be rejected
3. **Resource Exhaustion**: If GPIO subscription fails, filtering will be disabled
4. **Timing Errors**: If pulse width calculation fails, the pulse will be accepted

### Error Reporting

- Configuration errors will be reported through the existing error system
- Runtime failures will increment a diagnostic counter
- Critical failures will disable filtering and fall back to the original behavior

## Testing Strategy

### Unit Tests

1. **Configuration Validation**
   - Test valid and invalid configuration values
   - Test enable/disable transitions
   - Test persistence across reboots

2. **Pulse Width Measurement**
   - Test various pulse widths (1µs, 10µs, 100µs, 1000µs)
   - Test edge cases (very short, very long pulses)
   - Test timer overflow scenarios

3. **Filtering Logic**
   - Test acceptance of valid pulses
   - Test rejection of invalid pulses
   - Test counter increments

### Integration Tests

1. **GPIO Integration**
   - Test with real GPIO signals
   - Test interrupt timing and accuracy
   - Test with high-frequency step signals

2. **Motor Control Integration**
   - Test that filtered steps result in correct motor movement
   - Test that rejected pulses don't affect position
   - Test performance impact on control loops

### Hardware-in-the-Loop Tests

1. **Noise Immunity**
   - Generate noisy step signals with short glitches
   - Verify that glitches are filtered out
   - Verify that valid pulses are still processed

2. **Performance Testing**
   - Test maximum step rates with filtering enabled
   - Measure interrupt latency impact
   - Test with multiple axes simultaneously

## Implementation Details

### Callback Structure

```cpp
// Wrapper functions for GPIO callbacks
static void step_rising_edge_wrapper(void* ctx) {
    reinterpret_cast<Axis*>(ctx)->step_rising_edge_cb();
}

static void step_falling_edge_wrapper(void* ctx) {
    reinterpret_cast<Axis*>(ctx)->step_falling_edge_cb();
}

// Implementation in Axis class
void Axis::step_rising_edge_cb() {
    if (!step_dir_active_) return;
    
    if (config_.step_pulse_min_width_us == 0) {
        // Filtering disabled - use original behavior
        dir_gpio_.read() ? ++steps_ : --steps_;
        controller_.input_pos_updated();
        return;
    }
    
    // Filtering enabled - start measurement
    pulse_state_ = PulseState::PULSE_HIGH;
    pulse_start_time_us_ = micros();
}

void Axis::step_falling_edge_cb() {
    if (!step_dir_active_ || pulse_state_ != PulseState::PULSE_HIGH) return;
    
    uint32_t current_time = micros();
    uint32_t pulse_width = current_time - pulse_start_time_us_;
    
    // Handle timer overflow (fail-safe: accept pulse)
    if (current_time < pulse_start_time_us_) {
        pulse_width = UINT32_MAX; // Treat as very long pulse
    }
    
    last_pulse_width_us_ = pulse_width;
    pulse_state_ = PulseState::IDLE;
    
    if (pulse_width >= config_.step_pulse_min_width_us) {
        // Valid pulse - register step
        dir_gpio_.read() ? ++steps_ : --steps_;
        controller_.input_pos_updated();
    } else {
        // Invalid pulse - reject
        rejected_pulses_count_++;
    }
}
```

### GPIO Subscription Logic

```cpp
void Axis::set_step_dir_active(bool active) {
    if (active) {
        if (config_.step_pulse_min_width_us > 0) {
            // Filtering enabled - subscribe to both edges
            if (!step_gpio_.subscribe(true, true, step_rising_edge_wrapper, this)) {
                odrv.misconfigured_ = true;
                return;
            }
        } else {
            // Filtering disabled - use original rising-edge-only behavior
            if (!step_gpio_.subscribe(true, false, step_cb_wrapper, this)) {
                odrv.misconfigured_ = true;
                return;
            }
        }
        step_dir_active_ = true;
    } else {
        step_dir_active_ = false;
        step_gpio_.unsubscribe();
        pulse_state_ = PulseState::IDLE; // Reset state
    }
}
```

### Configuration Validation

```cpp
bool Axis::Config_t::validate_step_pulse_config() {
    // Reject unreasonably large values (> 1 second)
    if (step_pulse_min_width_us > 1000000) {
        return false;
    }
    return true;
}
```

## Performance Considerations

### Interrupt Latency

- The additional falling edge interrupt adds minimal overhead
- Timestamp capture using `micros()` is very fast (few CPU cycles)
- State machine logic is simple and deterministic

### Memory Usage

- Adds ~16 bytes per axis for filtering state
- No dynamic memory allocation
- Minimal impact on existing data structures

### Real-time Constraints

- All filtering logic executes in interrupt context
- No blocking operations or complex calculations
- Fail-safe behavior ensures system remains responsive

## Backward Compatibility

### Configuration Migration

- New installations default to `step_pulse_min_width_us = 0` (disabled)
- Existing configurations continue to work unchanged
- No breaking changes to existing APIs

### Behavioral Compatibility

- When filtering is disabled (default), behavior is identical to current implementation
- GPIO pin assignments and other step/dir settings remain unchanged
- Performance characteristics are preserved when filtering is disabled
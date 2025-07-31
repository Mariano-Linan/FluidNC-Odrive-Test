# Implementation Plan

- [ ] 1. Add pulse filtering configuration to Axis class
  - Add `step_pulse_min_width_us` parameter to `Axis::Config_t` structure
  - Add validation logic for the configuration parameter
  - Add configuration persistence support
  - _Requirements: 2.1, 2.2, 2.4, 2.5_

- [ ] 2. Implement pulse filtering state management
  - Add pulse filtering state variables to Axis class (`PulseState`, timestamps, counters)
  - Implement state machine logic for tracking pulse high/low states
  - Add diagnostic counters for rejected pulses and last pulse width
  - _Requirements: 4.1, 4.2, 4.3_

- [ ] 3. Create pulse width measurement infrastructure
  - Implement rising edge callback function for pulse start detection
  - Implement falling edge callback function for pulse width calculation
  - Add timer overflow handling for fail-safe operation
  - _Requirements: 1.1, 1.2, 1.3, 3.1, 3.2, 5.1_

- [ ] 4. Modify GPIO subscription logic for dual-edge detection
  - Update `set_step_dir_active()` to subscribe to both rising and falling edges when filtering is enabled
  - Maintain backward compatibility by using rising-edge-only mode when filtering is disabled
  - Add proper callback routing for different edge types
  - _Requirements: 1.4, 6.1, 6.2, 6.3_

- [ ] 5. Implement step validation and registration logic
  - Add pulse width validation against configured threshold
  - Implement step counter increment/decrement for valid pulses
  - Add rejected pulse counter increment for invalid pulses
  - Ensure controller position update only occurs for valid steps
  - _Requirements: 1.1, 1.2, 1.3, 4.1_

- [ ] 6. Add configuration validation and error handling
  - Implement configuration parameter validation (reject values > 1 second)
  - Add fail-safe behavior for timer overflow and measurement errors
  - Implement graceful fallback to original behavior on resource exhaustion
  - Add appropriate error flags for configuration and runtime failures
  - _Requirements: 2.3, 5.1, 5.2, 5.3, 5.4_

- [ ] 7. Update interface definitions for new parameters
  - Add `step_pulse_min_width_us` configuration parameter to YAML interface
  - Add `step_pulse_rejected_count` diagnostic counter to YAML interface
  - Add `step_pulse_last_width_us` diagnostic parameter to YAML interface
  - Regenerate interface code from YAML definitions
  - _Requirements: 2.1, 4.1, 4.2, 4.3_

- [ ] 8. Implement configuration reset and initialization
  - Add proper initialization of pulse filtering state in Axis constructor
  - Implement state reset in `clear_config()` method
  - Add counter reset functionality for diagnostic counters
  - Ensure proper default values for new configuration parameters
  - _Requirements: 4.3, 6.1, 6.2_

- [ ] 9. Add comprehensive unit tests for pulse filtering
  - Create tests for configuration validation and edge cases
  - Implement tests for pulse width measurement accuracy
  - Add tests for state machine transitions and edge detection
  - Create tests for fail-safe behavior and error conditions
  - _Requirements: 3.3, 5.1, 5.2, 5.3, 5.4_

- [ ] 10. Integrate and test with existing step/dir functionality
  - Verify that existing step/dir behavior is preserved when filtering is disabled
  - Test integration with `step_dir_always_on` configuration
  - Validate that motor control and position tracking work correctly with filtering
  - Test performance impact on real-time control loops
  - _Requirements: 3.3, 6.1, 6.3, 6.4_
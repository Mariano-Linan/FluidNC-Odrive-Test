# Step Pulse Width Filtering Requirements

## Introduction

This feature adds configurable pulse width filtering to the ODrive step/dir interface to improve noise immunity and reject spurious short pulses that could cause unwanted motor movements. The system will only register step pulses that remain high for a minimum configurable duration.

## Requirements

### Requirement 1

**User Story:** As a CNC operator, I want to filter out electrical noise on step signals, so that my motor doesn't respond to spurious short pulses that could cause positioning errors.

#### Acceptance Criteria

1. WHEN a step pulse is received THEN the system SHALL measure the pulse width duration
2. WHEN the pulse width is less than the configured minimum duration THEN the system SHALL ignore the pulse
3. WHEN the pulse width meets or exceeds the configured minimum duration THEN the system SHALL register it as a valid step
4. WHEN pulse filtering is disabled (minimum duration = 0) THEN the system SHALL behave exactly as the current implementation

### Requirement 2

**User Story:** As a system integrator, I want to configure the minimum pulse width threshold, so that I can tune the filtering for my specific application and noise environment.

#### Acceptance Criteria

1. WHEN configuring the axis THEN the system SHALL provide a `step_pulse_min_width_us` parameter
2. WHEN the parameter is set to 0 THEN pulse width filtering SHALL be disabled
3. WHEN the parameter is set to a positive value THEN filtering SHALL be enabled with that minimum width in microseconds
4. WHEN the parameter is changed THEN the new setting SHALL take effect immediately without requiring a reboot
5. WHEN saving configuration THEN the pulse width setting SHALL be persisted to non-volatile memory

### Requirement 3

**User Story:** As a developer, I want the pulse filtering to be implemented efficiently, so that it doesn't impact the real-time performance of the motor control system.

#### Acceptance Criteria

1. WHEN pulse filtering is enabled THEN the implementation SHALL use hardware timers or efficient timestamp mechanisms
2. WHEN measuring pulse width THEN the system SHALL not block other critical operations
3. WHEN pulse filtering is disabled THEN there SHALL be no performance overhead compared to the current implementation
4. WHEN a pulse is being measured THEN the system SHALL handle subsequent pulses correctly (edge case handling)

### Requirement 4

**User Story:** As a troubleshooting technician, I want visibility into pulse filtering behavior, so that I can diagnose step signal quality issues.

#### Acceptance Criteria

1. WHEN pulse filtering is active THEN the system SHALL maintain a counter of rejected pulses
2. WHEN queried via the interface THEN the system SHALL report the number of rejected pulses since last reset
3. WHEN a configuration reset occurs THEN the rejected pulse counter SHALL be reset to zero
4. WHEN debugging THEN the system SHALL provide the last measured pulse width for diagnostic purposes

### Requirement 5

**User Story:** As a safety-conscious operator, I want the pulse filtering to fail safely, so that a malfunction in the filtering doesn't cause dangerous motor behavior.

#### Acceptance Criteria

1. WHEN the pulse width measurement system fails THEN the system SHALL default to accepting all pulses (fail-safe mode)
2. WHEN timer resources are unavailable THEN the system SHALL disable filtering and log an error
3. WHEN invalid configuration values are provided THEN the system SHALL reject them and maintain the previous valid setting
4. WHEN the system detects timing measurement errors THEN it SHALL set an appropriate error flag

### Requirement 6

**User Story:** As a system maintainer, I want the pulse filtering to be compatible with existing step/dir configurations, so that I can upgrade firmware without breaking existing setups.

#### Acceptance Criteria

1. WHEN upgrading from firmware without pulse filtering THEN existing configurations SHALL continue to work unchanged
2. WHEN the pulse filtering parameter is not explicitly set THEN it SHALL default to disabled (0 microseconds)
3. WHEN using existing step/dir GPIO configurations THEN pulse filtering SHALL work with the same pins
4. WHEN step_dir_always_on is configured THEN pulse filtering SHALL respect this setting
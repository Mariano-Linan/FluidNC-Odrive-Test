# Cross-Axis Safety Feature

## Overview

This safety feature ensures that when one axis encounters an error, all axes on the same ODrive will be put into an error state. This is particularly important for CNC applications where having only one axis operational can be dangerous.

## Configuration

To enable this feature, set the following configuration parameter:

```python
odrv0.config.enable_cross_axis_error_propagation = True
odrv0.save_configuration()
```

## How It Works

1. **Error Detection**: During each control loop iteration, the system checks if any axis has an error
2. **Error Propagation**: If any axis has an error, all axes receive the `ERROR_CROSS_AXIS_SAFETY` error flag
3. **Motor Disarming**: Axes with errors are automatically disarmed, stopping all motion

## Error Types That Trigger Cross-Axis Safety

The following error conditions will trigger cross-axis safety:
- Axis-level errors (`axis.error`)
- Motor errors (`axis.motor.error`)
- Controller errors (`axis.controller.error`)
- Encoder errors (`axis.encoder.error`)
- Sensorless estimator errors (`axis.sensorless_estimator.error`)

## Clearing Errors

To clear all errors including cross-axis safety errors:

```python
odrv0.clear_errors()
```

## Use Cases

This feature is recommended for:
- **CNC Machines**: Prevents dangerous partial operation
- **Robotics**: Ensures coordinated motion safety
- **Multi-axis systems**: Where axes must work together

## Disabling the Feature

To disable cross-axis error propagation:

```python
odrv0.config.enable_cross_axis_error_propagation = False
odrv0.save_configuration()
```

## Implementation Details

- The cross-axis error check runs after individual axis error checks in the main control loop
- The `ERROR_CROSS_AXIS_SAFETY` error flag is added to preserve information about the safety trigger
- Original error information is preserved on the axis that initially failed
- The feature has minimal performance impact as it only runs when errors are detected

## Building with the New Feature

After modifying the interface definitions, rebuild the firmware:

```bash
cd Firmware
make all
```

This will regenerate the interface files and build the firmware with the new safety feature.
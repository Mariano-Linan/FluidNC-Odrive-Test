#!/usr/bin/env python3
"""
CNC Safety Configuration Script

This script configures an ODrive for safe CNC operation by enabling
cross-axis error propagation and other safety features.
"""

import odrive
import time

def configure_cnc_safety(odrv):
    """Configure ODrive for safe CNC operation"""
    print("Configuring ODrive for CNC safety...")
    
    # Enable cross-axis error propagation
    odrv.config.enable_cross_axis_error_propagation = True
    print("✓ Cross-axis error propagation enabled")
    
    # Configure watchdog timers for both axes
    # This will stop the motors if communication is lost
    for i, axis in enumerate([odrv.axis0, odrv.axis1]):
        axis.config.enable_watchdog = True
        axis.config.watchdog_timeout = 1.0  # 1 second timeout
        print(f"✓ Watchdog enabled for axis {i} (1s timeout)")
    
    # Configure endstops if available
    # Note: This assumes you have endstops connected
    for i, axis in enumerate([odrv.axis0, odrv.axis1]):
        # Uncomment and configure these if you have endstops
        # axis.min_endstop.config.enabled = True
        # axis.max_endstop.config.enabled = True
        # axis.min_endstop.config.gpio_num = your_min_endstop_gpio
        # axis.max_endstop.config.gpio_num = your_max_endstop_gpio
        pass
    
    # Set reasonable current limits to prevent damage
    for i, axis in enumerate([odrv.axis0, odrv.axis1]):
        # Adjust these values based on your motors and application
        axis.motor.config.current_lim = 10.0  # 10A limit
        axis.motor.config.current_lim_margin = 8.0  # 8A margin
        print(f"✓ Current limits set for axis {i}")
    
    # Configure velocity limits
    for i, axis in enumerate([odrv.axis0, odrv.axis1]):
        # Adjust based on your application requirements
        axis.controller.config.vel_limit = 50.0  # 50 counts/s limit
        print(f"✓ Velocity limits set for axis {i}")
    
    print("\nCNC safety configuration complete!")
    return True

def main():
    print("ODrive CNC Safety Configuration")
    print("=" * 35)
    
    # Find ODrive
    print("Looking for ODrive...")
    odrv0 = odrive.find_any()
    if odrv0 is None:
        print("❌ No ODrive found!")
        return
    
    print(f"✓ Found ODrive with serial number: {hex(odrv0.serial_number)}")
    
    # Clear any existing errors
    print("\nClearing any existing errors...")
    odrv0.clear_errors()
    
    # Configure safety features
    if configure_cnc_safety(odrv0):
        # Save configuration
        save_config = input("\nSave configuration permanently? (y/n): ")
        if save_config.lower() == 'y':
            print("Saving configuration...")
            try:
                odrv0.save_configuration()
                print("✓ Configuration saved successfully!")
                print("\nYour ODrive is now configured for safe CNC operation.")
                print("Remember to:")
                print("- Test all safety features before actual use")
                print("- Configure endstops if available")
                print("- Adjust current and velocity limits for your specific application")
                print("- Always have an emergency stop accessible")
            except Exception as e:
                print(f"❌ Error saving configuration: {e}")
        else:
            print("Configuration not saved (will reset on reboot)")
    
    print("\nConfiguration summary:")
    print(f"Cross-axis safety: {odrv0.config.enable_cross_axis_error_propagation}")
    print(f"Axis 0 watchdog: {odrv0.axis0.config.enable_watchdog}")
    print(f"Axis 1 watchdog: {odrv0.axis1.config.enable_watchdog}")
    print(f"Axis 0 current limit: {odrv0.axis0.motor.config.current_lim}A")
    print(f"Axis 1 current limit: {odrv0.axis1.motor.config.current_lim}A")

if __name__ == "__main__":
    main()
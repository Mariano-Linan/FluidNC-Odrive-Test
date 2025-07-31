#!/usr/bin/env python3
"""
Cross-Axis Safety Feature Demo

This script demonstrates how to configure and test the cross-axis safety feature.
"""

import odrive
import time

def main():
    print("Cross-Axis Safety Feature Demo")
    print("=" * 40)
    
    # Find ODrive
    print("Looking for ODrive...")
    odrv0 = odrive.find_any()
    if odrv0 is None:
        print("No ODrive found!")
        return
    
    print(f"Found ODrive with serial number: {hex(odrv0.serial_number)}")
    
    # Check current configuration
    current_setting = odrv0.config.enable_cross_axis_error_propagation
    print(f"Current cross-axis safety setting: {current_setting}")
    
    # Enable cross-axis safety
    print("\nEnabling cross-axis error propagation...")
    odrv0.config.enable_cross_axis_error_propagation = True
    
    # Clear any existing errors
    print("Clearing any existing errors...")
    odrv0.clear_errors()
    
    # Check axis states
    print(f"\nAxis 0 error: {odrv0.axis0.error}")
    print(f"Axis 1 error: {odrv0.axis1.error}")
    
    print("\nCross-axis safety is now enabled!")
    print("If either axis encounters an error, both axes will be put into error state.")
    
    # Demonstrate error checking
    print("\nMonitoring for errors (press Ctrl+C to stop)...")
    try:
        while True:
            axis0_error = odrv0.axis0.error
            axis1_error = odrv0.axis1.error
            
            if axis0_error != 0 or axis1_error != 0:
                print(f"Error detected! Axis0: {axis0_error}, Axis1: {axis1_error}")
                
                # Check for cross-axis safety error specifically
                if axis0_error & 0x100000:  # ERROR_CROSS_AXIS_SAFETY bit
                    print("Axis 0 has cross-axis safety error")
                if axis1_error & 0x100000:  # ERROR_CROSS_AXIS_SAFETY bit
                    print("Axis 1 has cross-axis safety error")
                
                break
            
            time.sleep(0.1)
            
    except KeyboardInterrupt:
        print("\nMonitoring stopped.")
    
    # Option to save configuration
    save_config = input("\nSave configuration permanently? (y/n): ")
    if save_config.lower() == 'y':
        print("Saving configuration...")
        odrv0.save_configuration()
        print("Configuration saved!")
    else:
        print("Configuration not saved (will reset on reboot)")

if __name__ == "__main__":
    main()
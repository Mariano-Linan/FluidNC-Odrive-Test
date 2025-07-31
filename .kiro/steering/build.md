# Build and Testing Guidelines

## Build Process

### Docker Build (Recommended)
Use Docker for consistent, reproducible builds across different environments:

```bash
./dockerbuild.sh build
```

This method:
- Uses a standardized Ubuntu 18.04 environment
- Includes all required tools (ARM GCC, Tup, Python packages)
- Generates firmware files in `Firmware/build/`
- Works regardless of host OS

### Native Build
For faster iteration during development:

```bash
cd Firmware
make all
```

Prerequisites must be installed locally (see tech.md for details).

## Board Configuration

### Setting Board Version
Before building, configure the target board in `Firmware/tup.config`:

```bash
# Common board versions:
CONFIG_BOARD_VERSION=v3.6-56V    # ODrive v3.6 56V
CONFIG_BOARD_VERSION=v3.6-24V    # ODrive v3.6 24V  
CONFIG_BOARD_VERSION=v3.5-48V    # ODrive v3.5 48V
CONFIG_BOARD_VERSION=v3.5-24V    # ODrive v3.5 24V
CONFIG_BOARD_VERSION=v3.4-48V    # ODrive v3.4 48V
CONFIG_BOARD_VERSION=v3.4-24V    # ODrive v3.4 24V
CONFIG_BOARD_VERSION=v4.1        # ODrive v4.1
```

### Debug Configuration
```bash
CONFIG_DEBUG=true     # Enable debugging symbols
CONFIG_DEBUG=false    # Release build (smaller, faster)
```

## Code Verification Process

### 1. Compilation Check
Always verify code compiles before committing changes:

```bash
# Quick compilation check
cd Firmware && make all

# Or with Docker for consistency
./dockerbuild.sh build
```

### 2. Build Output Analysis
Check build output for:
- **Compilation errors**: Fix immediately
- **Warnings**: Address all warnings (use CONFIG_STRICT=true)
- **Size analysis**: Monitor firmware size growth
  ```
  text    data     bss     dec     hex filename
  342672    4072  142896  489640   778a8 build/ODriveFirmware.elf
  ```

### 3. Multi-Board Testing
When making hardware-specific changes, test multiple board versions:

```bash
# Test different board configurations
echo "CONFIG_BOARD_VERSION=v3.6-56V" > Firmware/tup.config && make all
echo "CONFIG_BOARD_VERSION=v4.1" > Firmware/tup.config && make all
```

## Generated Files

### Firmware Outputs
- `ODriveFirmware.hex` - Main firmware file for flashing
- `ODriveFirmware.elf` - Debug symbols for GDB
- `ODriveFirmware.bin` - Raw binary format
- `ODriveFirmware.map` - Memory layout analysis

### Interface Files
Build process auto-generates:
- `tools/odrive/enums.py` - Python enums from YAML
- `Arduino/ODriveArduino/ODriveEnums.h` - Arduino enums
- CAN DBC files for CAN communication

## Flashing Methods

### DFU (USB) - Recommended
```bash
cd Firmware && make dfu
# Or: python ../tools/odrivetool dfu build/ODriveFirmware.hex
```

### STLink Programmer
```bash
cd Firmware && make flash
```

### Black Magic Probe
```bash
cd Firmware && make flash-bmp
```

## Troubleshooting Builds

### Common Issues
1. **Missing tup.config**: Copy from `tup.config.default`
2. **Board version mismatch**: Check CONFIG_BOARD_VERSION
3. **Docker path issues**: Ensure no spaces in directory names
4. **Permission errors**: Check Docker user permissions

### Clean Build
```bash
cd Firmware && make clean
# Or for Docker: ./dockerbuild.sh cleanup
```

## Best Practices for Agents

### Before Code Changes
1. Verify current code compiles: `make all`
2. Note current firmware size
3. Check board configuration matches target

### After Code Changes
1. **Always compile**: Verify no compilation errors
2. **Check warnings**: Address any new warnings
3. **Size check**: Ensure firmware fits in flash memory
4. **Multi-board test**: Test on relevant board versions
5. **Interface updates**: Regenerate if YAML changed

### Error Handling
- Compilation errors must be fixed before proceeding
- Document any breaking changes in interface
- Test hardware-specific code on multiple board versions
- Verify generated interface files are correct

## Automation Commands

### Quick Verification
```bash
# Verify code compiles and check size
cd Firmware && make all && ls -la build/ODriveFirmware.*
```

### Board-Specific Build
```bash
# Build for specific board version
echo "CONFIG_BOARD_VERSION=v3.6-56V" > Firmware/tup.config && cd Firmware && make all
```

### Docker Clean Build
```bash
# Full clean build with Docker
./dockerbuild.sh cleanup && ./dockerbuild.sh build
```
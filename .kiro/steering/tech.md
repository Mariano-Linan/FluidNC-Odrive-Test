# Technology Stack

## Build System
- **Tup**: Primary build system for firmware compilation
- **Make**: Used as wrapper to invoke tup and other build tasks
- **Docker**: Available for containerized builds

## Firmware Stack
- **Platform**: STM32F4 microcontrollers (STM32F405)
- **Language**: C++17 with some C components
- **RTOS**: FreeRTOS for task management
- **HAL**: STM32 HAL (Hardware Abstraction Layer)
- **Communication**: Fibre protocol for device communication

## Python Tools
- **Language**: Python 3.5+ required, 3.7+ recommended
- **Key Libraries**: PyUSB, PyYAML, Jinja2, jsonschema, matplotlib
- **Package Management**: pip, setuptools
- **Communication**: libfibre (C++ library with Python bindings)

## GUI
- **Framework**: Vue.js 2.x with Electron
- **Language**: JavaScript/Node.js
- **Build Tool**: Vue CLI
- **Communication**: Socket.IO for real-time data

## Development Tools
- **Compiler**: ARM GNU Compiler (gcc-arm-none-eabi)
- **Debugger**: ARM GDB with OpenOCD
- **Programmer**: STLink/v2 or Black Magic Probe
- **Code Style**: clang-format with Google style (4-space indent, no column limit)

## Common Commands

### Firmware Build
```bash
# Configure build (copy and edit tup.config.default to tup.config)
make all                    # Build firmware and generate interfaces
make flash                  # Flash firmware via STLink
make dfu                    # Flash via DFU (USB bootloader)
make clean                  # Clean build artifacts
```

### Python Tools
```bash
pip install -r requirements.txt    # Install dependencies
python setup.py sdist             # Build package
odrivetool                         # Launch interactive tool
odrivetool dfu firmware.hex        # Flash firmware via DFU
```

### GUI Development
```bash
npm install                 # Install dependencies
npm run serve              # Development server
npm run build              # Production build
npm run electron:serve     # Electron development
npm run electron:build     # Build Electron app
```

## Interface Generation
The project uses YAML-based interface definitions (`odrive-interface.yaml`) with Jinja2 templates to auto-generate:
- Python enums and interfaces
- Arduino header files
- C++ interface stubs
- CAN DBC files
# Project Structure

## Top-Level Organization

```
ODrive/
├── Firmware/           # STM32 firmware (C++17)
├── tools/             # Python tools and odrivetool
├── GUI/               # Vue.js/Electron GUI application
├── Arduino/           # Arduino library and examples
├── docs/              # Sphinx documentation
├── analysis/          # MATLAB/Python analysis scripts
└── README.md
```

## Firmware Structure (`Firmware/`)

### Core Components
- `MotorControl/` - Main control algorithms and axis management
  - `main.cpp` - Entry point and system initialization
  - `axis.cpp/.hpp` - Axis state machine and coordination
  - `controller.cpp/.hpp` - Position/velocity/current controllers
  - `motor.cpp/.hpp` - Motor control and FOC implementation
  - `encoder.cpp/.hpp` - Encoder feedback processing
  - `sensorless_estimator.cpp/.hpp` - Sensorless control algorithms

### Hardware Abstraction
- `Board/v3/` - Hardware-specific code for ODrive v3.x
  - `Inc/` - STM32 HAL headers
  - `Src/` - STM32 HAL implementation
- `Drivers/` - Custom hardware drivers
  - `STM32/` - STM32-specific utilities
  - `DRV8301/` - Gate driver interface

### Communication
- `communication/` - Protocol implementations
  - `ascii_protocol.cpp/.hpp` - Human-readable ASCII protocol
  - `can/` - CAN bus communication
  - `interface_*.cpp/.h` - USB, UART, I2C interfaces
- `fibre-cpp/` - Fibre protocol implementation

### Build System
- `Makefile` - Build wrapper and flash commands
- `Tupfile.lua` - Tup build configuration
- `tup.config.default` - Default build settings template
- `odrive-interface.yaml` - API interface definitions

## Python Tools (`tools/`)

### Core Package (`odrive/`)
- `__init__.py` - Package initialization and device discovery
- `shell.py` - Interactive shell implementation
- `configuration.py` - Configuration management
- `enums.py` - Auto-generated enums from firmware
- `utils.py` - Utility functions
- `pyfibre/` - Communication library

### Scripts and Utilities
- `odrivetool` - Main command-line interface
- `odrive_demo.py` - Basic usage examples
- `fibre-tools/` - Interface generation tools

### Testing
- `tests/` - Hardware-in-the-loop test suite
- `run_tests.py` - Test runner

## GUI Structure (`GUI/`)

### Vue.js Application
- `src/`
  - `components/` - Reusable Vue components
  - `views/` - Main application views
  - `store.js` - Vuex state management
  - `main.js` - Application entry point
- `public/` - Static assets
- `server/` - Python backend server

## Arduino Library (`Arduino/`)
- `ODriveArduino/` - Arduino library implementation
  - `ODriveArduino.cpp/.h` - Main library
  - `ODriveEnums.h` - Auto-generated enums
  - `examples/` - Usage examples

## Documentation (`docs/`)
- Sphinx-based documentation
- `.rst` files for different topics
- `figures/` - Diagrams and images
- Auto-generated API documentation

## Naming Conventions

### C++ Code
- **Classes**: PascalCase (`MotorController`, `Axis`)
- **Functions**: snake_case (`update_current_controller()`)
- **Variables**: snake_case with trailing underscore for members (`pos_setpoint_`)
- **Constants**: UPPER_SNAKE_CASE (`AXIS_STATE_IDLE`)
- **Files**: snake_case (`.cpp/.hpp`)

### Python Code
- **Classes**: PascalCase (`ODriveDevice`)
- **Functions/Variables**: snake_case (`get_encoder_count()`)
- **Constants**: UPPER_SNAKE_CASE
- **Files**: snake_case (`.py`)

### Configuration
- Hardware versions: `v3.6`, `v4.1`
- Board configurations in `tup.config`
- Interface definitions in YAML format

## Key Architectural Patterns

### Firmware
- **Component-based**: Modular components (Axis, Motor, Encoder, Controller)
- **State machines**: Explicit state management for axes and components
- **Real-time control**: Fixed-frequency control loops with FreeRTOS
- **Interface generation**: YAML-driven API generation

### Communication
- **Fibre protocol**: Binary protocol for efficient communication
- **ASCII protocol**: Human-readable commands for debugging
- **Multi-interface**: USB, UART, CAN, I2C support

### Python Tools
- **Object-oriented**: Device and component objects mirror firmware structure
- **Async communication**: Non-blocking device communication
- **Plugin architecture**: Extensible command system
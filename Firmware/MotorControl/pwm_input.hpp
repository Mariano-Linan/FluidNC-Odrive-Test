#ifndef __PWM_INPUT_HPP
#define __PWM_INPUT_HPP

#include <tim.h>
#include <array>
#include <Drivers/STM32/stm32_gpio.hpp>

class PwmInput {
public:
    PwmInput(TIM_HandleTypeDef* htim, std::array<uint16_t, 4> gpios)
            : htim_(htim), gpios_(gpios) {}

    void init();
    void on_capture();

private:
    void on_capture(int channel, uint32_t timestamp);

    TIM_HandleTypeDef* htim_;
    std::array<uint16_t, 4> gpios_;
    // Cached per-channel configuration to avoid recomputation in ISR
    // ch_step_axis_mask_: bit0 -> axis0 uses this channel for STEP (with timer filter), bit1 -> axis1
    std::array<uint8_t, 4> ch_step_axis_mask_ = { {0, 0, 0, 0} };
    // ch_is_pwm_mapped_: true if RC PWM mapping is configured for this channel
    std::array<bool, 4> ch_is_pwm_mapped_ = { {false, false, false, false} };
    // ch_is_step_only_: true if used for STEP filtering and not PWM mapped
    std::array<bool, 4> ch_is_step_only_ = { {false, false, false, false} };
    // ch_gpio_: cached GPIO for each channel
    std::array<Stm32Gpio, 4> ch_gpio_;
};

#endif // __PWM_INPUT_HPP
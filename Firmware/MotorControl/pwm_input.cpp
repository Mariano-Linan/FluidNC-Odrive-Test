
#include "pwm_input.hpp"
#include "odrive_main.h"

void PwmInput::init() {
    TIM_IC_InitTypeDef sConfigIC;
    // Default to both edges; may be overridden per-channel below
    sConfigIC.ICPolarity = TIM_INPUTCHANNELPOLARITY_BOTHEDGE;
    sConfigIC.ICSelection = TIM_ICSELECTION_DIRECTTI;
    sConfigIC.ICPrescaler = TIM_ICPSC_DIV1;
    sConfigIC.ICFilter = 15;

    uint32_t channels[] = {TIM_CHANNEL_1, TIM_CHANNEL_2, TIM_CHANNEL_3, TIM_CHANNEL_4};

    for (size_t i = 0; i < 4; ++i) {
        // Enable channel either if it's used for PWM mapping OR if an axis
        // intends to use this TIM5 channel for step filtering (based on step pin).
        bool pwm_mapped = fibre::is_endpoint_ref_valid(odrv.config_.pwm_mappings[i].endpoint);
        bool enable_channel = pwm_mapped;
        // Map channel index [0..3] to GPIO number via gpios_[i]
        uint16_t gpio_num = gpios_[i];
        // Axis 0
        Axis& ax0 = odrv.get_axis(0);
        bool used_by_ax0 = ax0.config_.step_dir_use_timer_filter && ax0.config_.step_gpio_pin == gpio_num;
        enable_channel = enable_channel || used_by_ax0;
        // Axis 1
        Axis& ax1 = odrv.get_axis(1);
        bool used_by_ax1 = ax1.config_.step_dir_use_timer_filter && ax1.config_.step_gpio_pin == gpio_num;
        enable_channel = enable_channel || used_by_ax1;

        if (!enable_channel)
            continue;

        // If the channel is only used for step filtering (no PWM mapping),
        // we only need rising edges. This reduces IRQ rate by 2x and ISR load.
        bool step_filtered_only = (!pwm_mapped) && (used_by_ax0 || used_by_ax1);
        // Cache per-channel configuration for ISR fast path
        ch_is_pwm_mapped_[i] = pwm_mapped;
        ch_step_axis_mask_[i] = (used_by_ax0 ? 0x1 : 0) | (used_by_ax1 ? 0x2 : 0);
        ch_is_step_only_[i] = step_filtered_only;
        // Cache GPIO for ISR
        ch_gpio_[i] = get_gpio(gpios_[i]);

        sConfigIC.ICPolarity = step_filtered_only ? TIM_INPUTCHANNELPOLARITY_RISING
                                                  : TIM_INPUTCHANNELPOLARITY_BOTHEDGE;

        HAL_TIM_IC_ConfigChannel(htim_, &sConfigIC, channels[i]);
        HAL_TIM_IC_Start_IT(htim_, channels[i]);
    }
}

//TODO: These expressions have integer division by 1MHz, so it will be incorrect for clock speeds of not-integer MHz
#define TIM_2_5_CLOCK_HZ        TIM_APB1_CLOCK_HZ
#define PWM_MIN_HIGH_TIME          ((TIM_2_5_CLOCK_HZ / 1000000UL) * 1000UL) // 1ms high is considered full reverse
#define PWM_MAX_HIGH_TIME          ((TIM_2_5_CLOCK_HZ / 1000000UL) * 2000UL) // 2ms high is considered full forward
#define PWM_MIN_LEGAL_HIGH_TIME    ((TIM_2_5_CLOCK_HZ / 1000000UL) * 500UL) // ignore high periods shorter than 0.5ms
#define PWM_MAX_LEGAL_HIGH_TIME    ((TIM_2_5_CLOCK_HZ / 1000000UL) * 2500UL) // ignore high periods longer than 2.5ms
#define PWM_INVERT_INPUT        false

/**
 * @param channel: A channel number in [0, 3]
 */
void handle_pulse(int channel, uint32_t high_time) {
    if (high_time < PWM_MIN_LEGAL_HIGH_TIME || high_time > PWM_MAX_LEGAL_HIGH_TIME)
        return;

    if (high_time < PWM_MIN_HIGH_TIME)
        high_time = PWM_MIN_HIGH_TIME;
    if (high_time > PWM_MAX_HIGH_TIME)
        high_time = PWM_MAX_HIGH_TIME;
    float fraction = (float)(high_time - PWM_MIN_HIGH_TIME) / (float)(PWM_MAX_HIGH_TIME - PWM_MIN_HIGH_TIME);
    float value = odrv.config_.pwm_mappings[channel].min +
                  (fraction * (odrv.config_.pwm_mappings[channel].max - odrv.config_.pwm_mappings[channel].min));

    fibre::set_endpoint_from_float(odrv.config_.pwm_mappings[channel].endpoint, value);
}

/**
 * @param channel: A channel number in [0, 3]
 */
void PwmInput::on_capture(int channel, uint32_t timestamp) {
    static uint32_t last_timestamp[4] = { 0 };
    static bool last_pin_state[4] = { false };
    static bool last_sample_valid[4] = { false };

    if (channel >= 4)
        return;
    // Fast path: STEP-only channel configured as rising-edge capture
    if (ch_is_step_only_[channel]) {
        if (ch_step_axis_mask_[channel] & 0x1) {
            odrv.get_axis(0).step_cb();
        }
        if (ch_step_axis_mask_[channel] & 0x2) {
            odrv.get_axis(1).step_cb();
        }
        return;
    }

    // General path: possibly both-edge capture (RC mapping present)
    Stm32Gpio gpio = ch_gpio_[channel];
    if (!gpio)
        return;
    bool current_pin_state = gpio.read();

    // On filtered rising edge, trigger step callback for any axis that
    // is configured to use this GPIO as step with timer filtering enabled.
    if (last_sample_valid[channel]
        && (last_pin_state[channel] == false)
        && (current_pin_state == true)) {
        if (ch_step_axis_mask_[channel] & 0x1) {
            odrv.get_axis(0).step_cb();
        }
        if (ch_step_axis_mask_[channel] & 0x2) {
            odrv.get_axis(1).step_cb();
        }
    }

    if (ch_is_pwm_mapped_[channel] && last_sample_valid[channel]
        && (last_pin_state[channel] != PWM_INVERT_INPUT)
        && (current_pin_state == PWM_INVERT_INPUT)) {
        handle_pulse(channel, timestamp - last_timestamp[channel]);
    }

    last_timestamp[channel] = timestamp;
    last_pin_state[channel] = current_pin_state;
    last_sample_valid[channel] = true;
}

void PwmInput::on_capture() {
    uint32_t sr = htim_->Instance->SR;
    if (sr & TIM_SR_CC1IF) {
        __HAL_TIM_CLEAR_IT(htim_, TIM_IT_CC1);
        on_capture(0, htim_->Instance->CCR1);
    }
    if (sr & TIM_SR_CC2IF) {
        __HAL_TIM_CLEAR_IT(htim_, TIM_IT_CC2);
        on_capture(1, htim_->Instance->CCR2);
    }
    if (sr & TIM_SR_CC3IF) {
        __HAL_TIM_CLEAR_IT(htim_, TIM_IT_CC3);
        on_capture(2, htim_->Instance->CCR3);
    }
    if (sr & TIM_SR_CC4IF) {
        __HAL_TIM_CLEAR_IT(htim_, TIM_IT_CC4);
        on_capture(3, htim_->Instance->CCR4);
    }
}

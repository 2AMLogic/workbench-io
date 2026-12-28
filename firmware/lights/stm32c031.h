// The registers this firmware uses, from ST's RM0490 Rev 6. Checked against ST's stm32c031xx.h.
#ifndef WB_STM32C031_H
#define WB_STM32C031_H

#include <stdint.h>

#define REG(address) (*(volatile uint32_t *)(address))

#define RCC_CR REG(0x40021000)
#define RCC_IOPENR REG(0x40021034)
#define RCC_APBENR1 REG(0x4002103C)
#define FLASH_ACR REG(0x40022000)
#define FLASH_OPTR REG(0x40022020)

enum { PORT_A = 0, PORT_B = 1, PORT_C = 2, PORT_D = 3, PORT_F = 5 };
#define GPIO(port, offset) REG(0x50000000 + 0x400 * (port) + (offset))
#define GPIO_MODER(port) GPIO(port, 0x00)
#define GPIO_PUPDR(port) GPIO(port, 0x0C)
#define GPIO_IDR(port) GPIO(port, 0x10)
#define GPIO_BSRR(port) GPIO(port, 0x18)
#define GPIO_AFR(port, pin) GPIO(port, 0x20 + 4 * ((pin) / 8))
#define GPIO_OTYPER(port) GPIO(port, 0x04)

#define EXTI_RTSR1 REG(0x40021800)
#define EXTI_FTSR1 REG(0x40021804)
#define EXTI_RPR1 REG(0x4002180C)
#define EXTI_FPR1 REG(0x40021810)
#define EXTI_EXTICR(line) REG(0x40021860 + 4 * ((line) / 4))
#define EXTI_IMR1 REG(0x40021880)

#define USART2_CR1 REG(0x40004400)
#define USART2_BRR REG(0x4000440C)
#define USART2_ISR REG(0x4000441C)
#define USART2_ICR REG(0x40004420)
#define USART2_RDR REG(0x40004424)

#define I2C1_CR1 REG(0x40005400)
#define I2C1_OAR1 REG(0x40005408)
#define I2C1_TIMINGR REG(0x40005410)
#define I2C1_ISR REG(0x40005418)
#define I2C1_ICR REG(0x4000541C)
#define I2C1_RXDR REG(0x40005424)
#define I2C1_TXDR REG(0x40005428)
#define I2C1_IRQ 23

#define SYST_CSR REG(0xE000E010)
#define SYST_RVR REG(0xE000E014)
#define SYST_CVR REG(0xE000E018)
#define SCB_SHPR3 REG(0xE000ED20)
#define NVIC_ISER REG(0xE000E100)

#endif

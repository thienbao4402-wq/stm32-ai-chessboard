#ifndef CHESS_IO_H
#define CHESS_IO_H
#include "main.h"

#define HALL_STABLE_MS       200U
#define COLUMN_OFF_MS        1U
#define COLUMN_SETTLE_MS     3U
#define SAMPLE_GAP_MS        1U
#define REPORT_INTERVAL_MS   50U
#define LED_BRIGHTNESS       40U
#define LED_LINK_TIMEOUT_MS  2000U

extern volatile uint8_t hall_raw[64];
extern volatile uint8_t hall_detected[64];
extern volatile uint8_t hall_unstable[64];
extern volatile uint8_t cot_dang_quet;
extern volatile uint32_t so_lan_quet;
extern volatile uint32_t uart_loi;
extern volatile uint8_t test_ready;

void ChessIO_Init(void);
void ChessIO_Task(void);
void ChessIO_LED_DMA_IRQHandler(void);
#endif

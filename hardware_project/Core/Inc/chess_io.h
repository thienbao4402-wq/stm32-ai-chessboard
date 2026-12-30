#ifndef CHESS_IO_H
#define CHESS_IO_H
#include "main.h"

#define HALL_STABLE_MS       200U  // Thời gian tín hiệu từng ô Hall phải ổn định trước khi xác nhận (ms).
#define COLUMN_OFF_MS        1U  // Thời gian tắt các cột trước khi chọn cột mới (ms).
#define COLUMN_SETTLE_MS     3U  // Thời gian đợi cột vừa bật ổn định trước khi đọc (ms).
#define SAMPLE_GAP_MS        1U  // Khoảng cách giữa các lần lấy mẫu trong cùng một cột (ms).
#define REPORT_INTERVAL_MS   50U  // Chu kỳ gửi báo cáo Hall về Pi (ms).
#define LED_BRIGHTNESS       40U  // ĐỘ SÁNG LED · Mức mỗi kênh màu đang bật, từ 0 đến 255.
#define LED_LINK_TIMEOUT_MS  2000U  // Tự tắt LED nếu quá thời gian này mà không có lệnh mới từ Pi (ms).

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

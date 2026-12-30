/* STM32F411 + HAL F4. HSI 16MHz. Không dùng code ESP32 trực tiếp.
 * PA7=SER, PA5=CLK, PA4=LATCH; PA8=TIM1_CH1/WS2812B.
 * LED: PA8 -> LV4; HV4 -> DIN. Module LV=3.3V, HV=5V, GND chung.
 * UART1 PA9 TX, PA10 RX. Cần 2 IRQ wrapper trong stm32f4xx_it.c.
 */
#include "chess_io.h"
#include "hall_filter.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern UART_HandleTypeDef huart1;
static const uint16_t row_pins[8] = {GPIO_PIN_0,GPIO_PIN_1,GPIO_PIN_10,GPIO_PIN_12,GPIO_PIN_13,GPIO_PIN_14,GPIO_PIN_15,GPIO_PIN_6};
volatile uint8_t hall_raw[64], hall_detected[64], hall_unstable[64];
volatile uint8_t cot_dang_quet, test_ready;
volatile uint32_t so_lan_quet, uart_loi;
volatile uint32_t led_completed, led_errors, led_dma_error;
volatile uint32_t rx_uart_error, rx_commands, tx_acks;
static HallFilter filter;
static TIM_HandleTypeDef led_timer;
static DMA_HandleTypeDef led_dma;
#define RESET_SLOTS 320U
#define PWM_LENGTH (64U*24U+RESET_SLOTS)
/* Chu kỳ 20 tick tại 16MHz = 1.25us; T0H=.3125us, T1H=.8125us. */
static uint16_t pwm[PWM_LENGTH];
static volatile uint8_t led_busy, led_finished;
static uint64_t wanted_green, wanted_red;
static uint8_t colors_pending;
static uint32_t wanted_seq, active_seq, led_last_command;
static uint8_t active_ack, timed_out;
static uint8_t rx_byte;
#define RX_SIZE 512U
static uint8_t rx_ring[RX_SIZE];
static volatile uint16_t rx_head, rx_tail;
static volatile uint8_t rx_overflow, rx_restart;
static char line[151];
static uint16_t line_used;
static uint32_t report_seq, last_report;
static uint8_t scan_state, sample_a, sample_b;
static uint32_t scan_deadline;

static void shift595(uint8_t value) {
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, GPIO_PIN_RESET);
    for (int bit=7; bit>=0; --bit) {
        HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_RESET);
        HAL_GPIO_WritePin(GPIOA, GPIO_PIN_7, (value&(1U<<bit))?GPIO_PIN_SET:GPIO_PIN_RESET);
        HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_SET);
    }
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, GPIO_PIN_SET);
}

static uint8_t read_rows(void) {
    uint8_t value=0;
    uint32_t idr=GPIOB->IDR;
    for (unsigned row=0;row<8;++row)
        if (!(idr&row_pins[row])) value|=(uint8_t)(1U<<row);
    return value;
}

static uint16_t crc16(const char *body) {
    uint16_t crc=0xffffU;
    while (*body) {
        crc^=(uint16_t)((uint8_t)*body++)<<8;
        for (unsigned bit=0;bit<8;++bit)
            crc=(uint16_t)((crc<<1)^((crc&0x8000U)?0x1021U:0U));
    }
    return crc;
}

static void send_body(const char *body) {
    char message[160];
    int length=snprintf(message,sizeof(message),"@%s*%04X\n",body,(unsigned)crc16(body));
    if (length<=0 || (unsigned)length>=sizeof(message) || HAL_UART_Transmit(&huart1,(uint8_t*)message,(uint16_t)length,20U)!=HAL_OK)
        ++uart_loi;
}

static void ack(uint32_t sequence) {
    char body[32];
    snprintf(body,sizeof(body),"A,%lu",(unsigned long)sequence);
    send_body(body);
}

static int parse_u32(const char *s, uint32_t *out) {
    if (!s || !*s || strlen(s)>10U) return 0;
    uint64_t value=0;
    while (*s) {
        if (*s<'0'||*s>'9') return 0;
        value=value*10U+(uint8_t)(*s++-'0');
        if (value>0xffffffffULL) return 0;
    }
    *out=(uint32_t)value;
    return 1;
}

static int parse_hex(const char *s, unsigned digits, uint64_t *out) {
    if (!s || strlen(s)!=digits) return 0;
    uint64_t value=0;
    for (unsigned i=0;i<digits;++i) {
        unsigned char c=(unsigned char)s[i];
        unsigned n;
        if(c>='0'&&c<='9') n=c-'0';
        else if(c>='a'&&c<='f') n=c-'a'+10U;
        else if(c>='A'&&c<='F') n=c-'A'+10U;
        else return 0;
        value=(value<<4)|n;
    }
    *out=value;
    return 1;
}

static void parse_line(void) {
    if(line_used<8U || line[0]!='@') {++uart_loi;return;}
    char *star=strchr(line,'*');
    uint64_t checksum;
    if(!star || strchr(star+1,'*') || !parse_hex(star+1,4U,&checksum)) {++uart_loi;return;}
    *star=0;
    if(crc16(line+1)!=(uint16_t)checksum) {++uart_loi;return;}
    char *fields[5]; unsigned count=0;
    fields[count++]=line+1;
    for(char *p=line+1;*p;++p) if(*p==',') {
        *p=0;
        if(count==5U) {++uart_loi;return;}
        fields[count++]=p+1;
    }
    uint32_t sequence;
    if(count<2U||!parse_u32(fields[1],&sequence)) {++uart_loi;return;}
    if(count==4U && strcmp(fields[0],"L")==0) {
        uint64_t green,red;
        if(!parse_hex(fields[2],16U,&green)||!parse_hex(fields[3],16U,&red)) {++uart_loi;return;}
        ++rx_commands; wanted_green=green; wanted_red=red; wanted_seq=sequence;
        led_last_command=HAL_GetTick(); timed_out=0; colors_pending=1;
    } else if(count==2U && strcmp(fields[0],"P")==0) {
        ack(sequence);
    } else ++uart_loi;
}

static void drain_rx(void) {
    if(rx_overflow) {
        uint32_t irq=__get_PRIMASK(); __disable_irq();
        rx_tail=rx_head; rx_overflow=0;
        if(!irq) __enable_irq();
        line_used=0; ++uart_loi;
    }
    if(rx_restart) {
        rx_restart=0;
        HAL_UART_AbortReceive(&huart1);
        if(HAL_UART_Receive_IT(&huart1,&rx_byte,1U)!=HAL_OK) rx_restart=1;
    }
    while(rx_tail!=rx_head) {
        uint8_t byte=rx_ring[rx_tail];
        rx_tail=(uint16_t)((rx_tail+1U)&(RX_SIZE-1U));
        if(byte=='@') line_used=0;
        if(line_used==0U && byte!='@') continue;
        if(byte=='\r') continue;
        if(byte=='\n') {
            line[line_used]=0; parse_line(); line_used=0;
        } else if(line_used<sizeof(line)-1U) line[line_used++]=(char)byte;
        else {line_used=0;++uart_loi;}
    }
}

void HAL_UART_RxCpltCallback(UART_HandleTypeDef *uart) {
    if(uart->Instance!=USART1) return;
    uint16_t next=(uint16_t)((rx_head+1U)&(RX_SIZE-1U));
    if(next==rx_tail) rx_overflow=1;
    else {rx_ring[rx_head]=rx_byte;rx_head=next;}
    if(HAL_UART_Receive_IT(uart,&rx_byte,1U)!=HAL_OK) rx_restart=1;
}

void HAL_UART_ErrorCallback(UART_HandleTypeDef *uart) {
    if(uart->Instance==USART1) {rx_uart_error=uart->ErrorCode; ++uart_loi;rx_restart=1;}
}

static void led_idle_low(void) {
    /* HAL Stop_DMA tat CC1E: giu GPIO LOW, khong de LV4 bi keo len khi nghi. */
    HAL_GPIO_WritePin(GPIOA,GPIO_PIN_8,GPIO_PIN_RESET);
    GPIO_InitTypeDef pin={0};
    pin.Pin=GPIO_PIN_8;pin.Mode=GPIO_MODE_OUTPUT_PP;
    pin.Pull=GPIO_NOPULL;pin.Speed=GPIO_SPEED_FREQ_VERY_HIGH;
    HAL_GPIO_Init(GPIOA,&pin);
}

void HAL_TIM_PWM_PulseFinishedCallback(TIM_HandleTypeDef *timer) {
    ++led_completed;
    if(timer->Instance==TIM1) {
        __HAL_TIM_SET_COMPARE(&led_timer,TIM_CHANNEL_1,0U);
        __HAL_TIM_DISABLE_DMA(&led_timer,TIM_DMA_CC1);
        HAL_TIM_PWM_Stop(&led_timer,TIM_CHANNEL_1);
        led_idle_low();
        led_busy=0; led_finished=1;
    }
}

void HAL_TIM_ErrorCallback(TIM_HandleTypeDef *timer) {
    ++led_errors; led_dma_error=led_dma.ErrorCode;
    if(timer->Instance==TIM1) {
        __HAL_TIM_SET_COMPARE(&led_timer,TIM_CHANNEL_1,0U);
        HAL_TIM_PWM_Stop_DMA(&led_timer,TIM_CHANNEL_1);
        led_idle_low();
        led_busy=0; active_ack=0; ++uart_loi;
    }
}

void ChessIO_LED_DMA_IRQHandler(void) {HAL_DMA_IRQHandler(&led_dma);}

static void led_init(void) {
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_TIM1_CLK_ENABLE();
    __HAL_RCC_DMA2_CLK_ENABLE();
    GPIO_InitTypeDef pin={0};
    pin.Pin=GPIO_PIN_8;pin.Mode=GPIO_MODE_AF_PP;pin.Pull=GPIO_NOPULL;
    pin.Speed=GPIO_SPEED_FREQ_VERY_HIGH;pin.Alternate=GPIO_AF1_TIM1;
    HAL_GPIO_Init(GPIOA,&pin);
    led_dma.Instance=DMA2_Stream6;
    led_dma.Init.Channel=DMA_CHANNEL_0;
    led_dma.Init.Direction=DMA_MEMORY_TO_PERIPH;
    led_dma.Init.PeriphInc=DMA_PINC_DISABLE;
    led_dma.Init.MemInc=DMA_MINC_ENABLE;
    led_dma.Init.PeriphDataAlignment=DMA_PDATAALIGN_HALFWORD;
    led_dma.Init.MemDataAlignment=DMA_MDATAALIGN_HALFWORD;
    led_dma.Init.Mode=DMA_NORMAL;
    led_dma.Init.Priority=DMA_PRIORITY_HIGH;
    led_dma.Init.FIFOMode=DMA_FIFOMODE_DISABLE;
    if(HAL_DMA_Init(&led_dma)!=HAL_OK) Error_Handler();
    led_timer.Instance=TIM1;
    led_timer.Init.Prescaler=0U;
    led_timer.Init.CounterMode=TIM_COUNTERMODE_UP;
    led_timer.Init.Period=19U;
    led_timer.Init.ClockDivision=TIM_CLOCKDIVISION_DIV1;
    led_timer.Init.RepetitionCounter=0U;
    led_timer.Init.AutoReloadPreload=TIM_AUTORELOAD_PRELOAD_DISABLE;
    if(HAL_TIM_PWM_Init(&led_timer)!=HAL_OK) Error_Handler();
    TIM_OC_InitTypeDef oc={0};
    oc.OCMode=TIM_OCMODE_PWM1;oc.Pulse=0U;
    oc.OCPolarity=TIM_OCPOLARITY_HIGH;oc.OCFastMode=TIM_OCFAST_DISABLE;
    oc.OCNPolarity=TIM_OCNPOLARITY_HIGH;
    oc.OCIdleState=TIM_OCIDLESTATE_RESET;oc.OCNIdleState=TIM_OCNIDLESTATE_RESET;
    if(HAL_TIM_PWM_ConfigChannel(&led_timer,&oc,TIM_CHANNEL_1)!=HAL_OK) Error_Handler();
    /* TIM1 la advanced timer: giu PA8 LOW khi DMA dung/MOE tat. */
    TIM_BreakDeadTimeConfigTypeDef off={0};
    off.OffStateRunMode=TIM_OSSR_ENABLE;off.OffStateIDLEMode=TIM_OSSI_ENABLE;
    off.LockLevel=TIM_LOCKLEVEL_OFF;off.DeadTime=0U;
    off.BreakState=TIM_BREAK_DISABLE;off.BreakPolarity=TIM_BREAKPOLARITY_HIGH;
    off.AutomaticOutput=TIM_AUTOMATICOUTPUT_DISABLE;
    if(HAL_TIMEx_ConfigBreakDeadTime(&led_timer,&off)!=HAL_OK) Error_Handler();
    __HAL_LINKDMA(&led_timer,hdma[TIM_DMA_ID_CC1],led_dma);
    HAL_NVIC_SetPriority(DMA2_Stream6_IRQn,1U,0U);
    HAL_NVIC_EnableIRQ(DMA2_Stream6_IRQn);
    led_idle_low();
}
// ==============================
// ĐIỀU KHIỂN MÀU LED WS2812B
// ==============================
static void start_led_frame(uint64_t green,uint64_t red) {
    unsigned pos=0;
    for(unsigned i=0;i<64U;++i) {
        // Mỗi LED dùng một bit trong từng mặt nạ xanh lá và đỏ do Pi gửi.
        uint8_t is_red=(red&(1ULL<<i))?1U:0U;
        uint8_t is_green=(green&(1ULL<<i))?1U:0U;
        // MÀU LED THẬT · WS2812B nhận ba byte theo thứ tự G (xanh lá), R (đỏ), B (xanh dương).
        // G và R cùng bật tạo màu vàng. Kênh B hiện bằng 0. Độ sáng đặt trong chess_io.h.
        // Muốn đổi riêng gợi ý vàng thành xanh dương, khi cả hai bit bật hãy đặt G = R = 0 và B = LED_BRIGHTNESS.
        uint8_t grb[3]={is_green?LED_BRIGHTNESS:0U,is_red?LED_BRIGHTNESS:0U,0U};
        // 13 và 5 là số nhịp xung mức cao để truyền bit 1 và 0, không phải độ sáng.
        for(unsigned color=0;color<3U;++color)  
            for(int bit=7;bit>=0;--bit) pwm[pos++]=(grb[color]&(1U<<bit))?13U:5U;
    }
    while(pos<PWM_LENGTH) pwm[pos++]=0U;
    __HAL_TIM_SET_COUNTER(&led_timer,0U);
    __HAL_TIM_SET_COMPARE(&led_timer,TIM_CHANNEL_1,0U);
    /* CC1E + OSSI giu idle LOW trong luc chuyen PA8 ve AF, truoc khi MOE bat. */
    led_timer.Instance->CCER|=TIM_CCER_CC1E;
    GPIO_InitTypeDef pin={0};
    pin.Pin=GPIO_PIN_8;pin.Mode=GPIO_MODE_AF_PP;pin.Pull=GPIO_NOPULL;
    pin.Speed=GPIO_SPEED_FREQ_VERY_HIGH;pin.Alternate=GPIO_AF1_TIM1;
    HAL_GPIO_Init(GPIOA,&pin);
    led_busy=1;led_finished=0;
    if(HAL_TIM_PWM_Start_DMA(&led_timer,TIM_CHANNEL_1,(uint32_t*)pwm,PWM_LENGTH)!=HAL_OK) {
        HAL_TIM_PWM_Stop_DMA(&led_timer,TIM_CHANNEL_1);
        led_idle_low();
        led_busy=0;active_ack=0;++uart_loi;
    }
}

void ChessIO_Init(void) {
    /* TIM1 tren APB2: giu HSI16MHz, APB2 chia 1 de PWM dung 800kHz. */
    if(HAL_RCC_GetHCLKFreq()!=16000000U || HAL_RCC_GetPCLK2Freq()!=16000000U) Error_Handler();
    HallFilter_Init(&filter,HALL_STABLE_MS);
    memset((void*)hall_unstable,1,sizeof(hall_unstable));
    __HAL_RCC_GPIOA_CLK_ENABLE();__HAL_RCC_GPIOB_CLK_ENABLE();
    GPIO_InitTypeDef pin={0};
    pin.Pin=GPIO_PIN_9|GPIO_PIN_10;pin.Mode=GPIO_MODE_AF_PP;
    pin.Pull=GPIO_PULLUP;pin.Speed=GPIO_SPEED_FREQ_VERY_HIGH;pin.Alternate=GPIO_AF7_USART1;
    HAL_GPIO_Init(GPIOA,&pin);
    HAL_NVIC_SetPriority(USART1_IRQn,0U,0U);HAL_NVIC_EnableIRQ(USART1_IRQn);
    shift595(0xffU);
    led_init();
    if(HAL_UART_Receive_IT(&huart1,&rx_byte,1U)!=HAL_OK) Error_Handler();
    send_body("B,1");
    colors_pending=1; wanted_seq=0U; led_last_command=HAL_GetTick();
    scan_state=0;scan_deadline=HAL_GetTick();
    test_ready=1;
}

void ChessIO_Task(void) {
    drain_rx();
    uint32_t now=HAL_GetTick();
    if(led_finished) {
        led_finished=0;
        if(active_ack) {active_ack=0;ack(active_seq);}
    }
    if(!timed_out && (uint32_t)(now-led_last_command)>LED_LINK_TIMEOUT_MS) {
        wanted_green=wanted_red=0;colors_pending=1;timed_out=1;
    }
    if(colors_pending&&!led_busy) {
        colors_pending=0;active_seq=wanted_seq;active_ack=timed_out?0U:1U;
        start_led_frame(wanted_green,wanted_red);
    }
    if((int32_t)(now-scan_deadline)>=0) {
        switch(scan_state) {
        case 0:
            shift595(0xffU);scan_deadline=now+COLUMN_OFF_MS;scan_state=1;break;
        case 1:
            shift595((uint8_t)~(1U<<cot_dang_quet));
            scan_deadline=now+COLUMN_SETTLE_MS;scan_state=2;break;
        case 2:
            sample_a=read_rows();scan_deadline=now+SAMPLE_GAP_MS;scan_state=3;break;
        case 3:
            sample_b=read_rows();scan_deadline=now+SAMPLE_GAP_MS;scan_state=4;break;
        default: {
            uint8_t sample_c=read_rows();
            uint8_t agreed=(uint8_t)~((sample_a^sample_b)|(sample_b^sample_c));
            for(unsigned row=0;row<8U;++row) {
                unsigned i=cot_dang_quet*8U+row;
                uint8_t value=(sample_c>>row)&1U;
                hall_raw[i]=value;
                HallFilter_Sample(&filter,i,value,now,(agreed>>row)&1U);
                hall_detected[i]=filter.stable[i];hall_unstable[i]=filter.uncertain[i];
            }
            shift595(0xffU);
            cot_dang_quet=(cot_dang_quet+1U)&7U;
            if(cot_dang_quet==0U) ++so_lan_quet;
            scan_deadline=now;scan_state=0;
            break;
        }}
    }
    if((uint32_t)(now-last_report)>=REPORT_INTERVAL_MS) {
        uint64_t state=0,uncertain=0,raw=0;
        for(unsigned i=0;i<64U;++i) {
            if(hall_detected[i]) state|=1ULL<<i;
            if(hall_unstable[i]) uncertain|=1ULL<<i;
            if(hall_raw[i]) raw|=1ULL<<i;
        }
        char body[110];
        /* Tránh %llX nếu newlib-nano của project không bật long long. */
        snprintf(body,sizeof(body),"S,%lu,%08lX%08lX,%08lX%08lX,%08lX%08lX",
            (unsigned long)report_seq++, (unsigned long)(state>>32),(unsigned long)(state&0xffffffffULL),
            (unsigned long)(uncertain>>32),(unsigned long)(uncertain&0xffffffffULL),
            (unsigned long)(raw>>32),(unsigned long)(raw&0xffffffffULL));
        send_body(body);last_report=HAL_GetTick();
    }
}





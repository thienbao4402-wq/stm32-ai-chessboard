/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Main program body
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */
/* Includes ------------------------------------------------------------------*/
#include "main.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */
#include <stdio.h>
#include "chess_io.h"
/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN PTD */

/* USER CODE END PTD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */
#define NUM_ROWS 8
// Cấu hình các chân điều khiển 74HC595
#define HC595_DATA_PIN   GPIO_PIN_7 // PA7 nối vào DS/SER
#define HC595_DATA_PORT  GPIOA
#define HC595_CLK_PIN    GPIO_PIN_5 // PA5 nối vào SH_CP/SRCLK
#define HC595_CLK_PORT   GPIOA
#define HC595_LATCH_PIN  GPIO_PIN_4 // PA4 nối vào ST_CP/RCLK
#define HC595_LATCH_PORT GPIOA
/* USER CODE END PD */

/* Private macro -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/
UART_HandleTypeDef huart1;

/* USER CODE BEGIN PV */
GPIO_TypeDef* ROW_PORTS[NUM_ROWS] = {
    GPIOB, GPIOB, GPIOB, GPIOB,
    GPIOB, GPIOB, GPIOB, GPIOB
};
const uint16_t ROW_PINS[NUM_ROWS] = {
    GPIO_PIN_0,   // PB0
    GPIO_PIN_1,   // PB1
    GPIO_PIN_10,  // PB10
    GPIO_PIN_12,  // PB12
    GPIO_PIN_13,  // PB13
    GPIO_PIN_14,  // PB14
    GPIO_PIN_15,  // PB15
    GPIO_PIN_6    // PB6
};
// 8 biến Cột 1
uint8_t hall_11 = 0, hall_12 = 0, hall_13 = 0, hall_14 = 0;
uint8_t hall_15 = 0, hall_16 = 0, hall_17 = 0, hall_18 = 0;

// 8 biến Cột 2
uint8_t hall_21 = 0, hall_22 = 0, hall_23 = 0, hall_24 = 0;
uint8_t hall_25 = 0, hall_26 = 0, hall_27 = 0, hall_28 = 0;

// 8 biến Cột 3
uint8_t hall_31 = 0, hall_32 = 0, hall_33 = 0, hall_34 = 0;
uint8_t hall_35 = 0, hall_36 = 0, hall_37 = 0, hall_38 = 0;

// 8 biến Cột 4
uint8_t hall_41 = 0, hall_42 = 0, hall_43 = 0, hall_44 = 0;
uint8_t hall_45 = 0, hall_46 = 0, hall_47 = 0, hall_48 = 0;
// 8 biến Cột 5
uint8_t hall_51 = 0;
uint8_t hall_52 = 0;
uint8_t hall_53 = 0;
uint8_t hall_54 = 0;
uint8_t hall_55 = 0;
uint8_t hall_56 = 0;
uint8_t hall_57 = 0;
uint8_t hall_58 = 0;
/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_USART1_UART_Init(void);
/* USER CODE BEGIN PFP */
void HC595_SendByte(uint8_t data);
uint8_t Read_Column_Hall(void);
/* USER CODE END PFP */

/* Private user code ---------------------------------------------------------*/
/* USER CODE BEGIN 0 */

/* USER CODE END 0 */

/**
  * @brief  The application entry point.
  * @retval int
  */
int main(void)
{

  /* USER CODE BEGIN 1 */

  /* USER CODE END 1 */

  /* MCU Configuration--------------------------------------------------------*/

  /* Reset of all peripherals, Initializes the Flash interface and the Systick. */
  HAL_Init();

  /* USER CODE BEGIN Init */

  /* USER CODE END Init */

  /* Configure the system clock */
  SystemClock_Config();

  /* USER CODE BEGIN SysInit */

  /* USER CODE END SysInit */

  /* Initialize all configured peripherals */
  MX_GPIO_Init();
  MX_USART1_UART_Init();
  /* USER CODE BEGIN 2 */
  ChessIO_Init();

  /* USER CODE END 2 */

  /* Infinite loop */
  /* USER CODE BEGIN WHILE */
  while (1)
  {
    ChessIO_Task();
    /* USER CODE END WHILE */
    /* USER CODE BEGIN 3 */
  }
  /* USER CODE END 3 */
}

/**
  * @brief System Clock Configuration
  * @retval None
  */
void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

  /** Configure the main internal regulator output voltage
  */
  __HAL_RCC_PWR_CLK_ENABLE();
  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE1);

  /** Initializes the RCC Oscillators according to the specified parameters
  * in the RCC_OscInitTypeDef structure.
  */
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI;
  RCC_OscInitStruct.HSIState = RCC_HSI_ON;
  RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_NONE;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
  {
    Error_Handler();
  }

  /** Initializes the CPU, AHB and APB buses clocks
  */
  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK
                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_HSI;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV1;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;

  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_0) != HAL_OK)
  {
    Error_Handler();
  }
}

/**
  * @brief USART1 Initialization Function
  * @param None
  * @retval None
  */
static void MX_USART1_UART_Init(void)
{

  /* USER CODE BEGIN USART1_Init 0 */

  /* USER CODE END USART1_Init 0 */

  /* USER CODE BEGIN USART1_Init 1 */

  /* USER CODE END USART1_Init 1 */
  huart1.Instance = USART1;
  huart1.Init.BaudRate = 115200;
  huart1.Init.WordLength = UART_WORDLENGTH_8B;
  huart1.Init.StopBits = UART_STOPBITS_1;
  huart1.Init.Parity = UART_PARITY_NONE;
  huart1.Init.Mode = UART_MODE_TX_RX;
  huart1.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart1.Init.OverSampling = UART_OVERSAMPLING_16;
  if (HAL_UART_Init(&huart1) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN USART1_Init 2 */

  /* USER CODE END USART1_Init 2 */

}

/**
  * @brief GPIO Initialization Function
  * @param None
  * @retval None
  */
static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef GPIO_InitStruct = {0};
  /* USER CODE BEGIN MX_GPIO_Init_1 */

  /* USER CODE END MX_GPIO_Init_1 */

  /* GPIO Ports Clock Enable */
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();

  /*Configure GPIO pin Output Level */
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4|GPIO_PIN_5|GPIO_PIN_7, GPIO_PIN_RESET);

  /*Configure GPIO pins : PA4 PA5 PA7 */
  GPIO_InitStruct.Pin = GPIO_PIN_4|GPIO_PIN_5|GPIO_PIN_7;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);

  /*Configure GPIO pins : PB0 PB1 PB10 PB12
                           PB13 PB14 PB15 PB6 */
  GPIO_InitStruct.Pin = GPIO_PIN_0|GPIO_PIN_1|GPIO_PIN_10|GPIO_PIN_12
                          |GPIO_PIN_13|GPIO_PIN_14|GPIO_PIN_15|GPIO_PIN_6;
  GPIO_InitStruct.Mode = GPIO_MODE_INPUT;
  GPIO_InitStruct.Pull = GPIO_PULLUP;
  HAL_GPIO_Init(GPIOB, &GPIO_InitStruct);

  /* USER CODE BEGIN MX_GPIO_Init_2 */

  /* USER CODE END MX_GPIO_Init_2 */
}

/* USER CODE BEGIN 4 */
/**
  * @brief  Gửi 1 byte dữ liệu nối tiếp ra IC 74HC595
  * @param  data: Byte giá trị cần xuất ra (Q7 -> Q0)
  */
void HC595_SendByte(uint8_t data) {
    // Kéo chân chốt LATCH xuống LOW để chuẩn bị dịch dữ liệu vào
    HAL_GPIO_WritePin(HC595_LATCH_PORT, HC595_LATCH_PIN, GPIO_PIN_RESET);

    // Dịch tuần tự 8 bit, bit có trọng số cao (MSB) đi trước
    for (int i = 7; i >= 0; i--) {
        // Đặt chân Clock xuống LOW
        HAL_GPIO_WritePin(HC595_CLK_PORT, HC595_CLK_PIN, GPIO_PIN_RESET);

        // Xuất giá trị bit thứ i ra chân DATA
        if ((data >> i) & 0x01) {
            HAL_GPIO_WritePin(HC595_DATA_PORT, HC595_DATA_PIN, GPIO_PIN_SET);
        } else {
            HAL_GPIO_WritePin(HC595_DATA_PORT, HC595_DATA_PIN, GPIO_PIN_RESET);
        }

        // Kích cạnh lên (LOW -> HIGH) ở Clock để IC dịch bit vào thanh ghi
        HAL_GPIO_WritePin(HC595_CLK_PORT, HC595_CLK_PIN, GPIO_PIN_SET);
    }

    // Kích chân LATCH lên HIGH để xuất đồng loạt dữ liệu ra các chân Q0 -> Q7
    HAL_GPIO_WritePin(HC595_LATCH_PORT, HC595_LATCH_PIN, GPIO_PIN_SET);
}

/**
  * @brief  Đọc trạng thái 8 cảm biến Hall trên 1 cột
  * @retval Trả về 1 byte chứa trạng thái của 8 ô (Bit = 1 là có cờ, 0 là trống)
  */
uint8_t Read_Column_Hall(void) {
    uint8_t state = 0;

    for (int i = 0; i < NUM_ROWS; i++) {
        GPIO_PinState pin_val = HAL_GPIO_ReadPin(ROW_PORTS[i], ROW_PINS[i]);

        // Hầu hết cảm biến Hall dạng Digital (như A3144) kéo chân về LOW (RESET) khi thấy nam châm
        if (pin_val == GPIO_PIN_RESET) {
            state |= (1 << i);
        }
    }

    return state;
}

/* USER CODE END 4 */

/**
  * @brief  This function is executed in case of error occurrence.
  * @retval None
  */
void Error_Handler(void)
{
  /* USER CODE BEGIN Error_Handler_Debug */
  /* User can add his own implementation to report the HAL error return state */
  __disable_irq();
  while (1)
  {
  }
  /* USER CODE END Error_Handler_Debug */
}
#ifdef USE_FULL_ASSERT
/**
  * @brief  Reports the name of the source file and the source line number
  *         where the assert_param error has occurred.
  * @param  file: pointer to the source file name
  * @param  line: assert_param error line source number
  * @retval None
  */
void assert_failed(uint8_t *file, uint32_t line)
{
  /* USER CODE BEGIN 6 */
  /* User can add his own implementation to report the file name and line number,
     ex: printf("Wrong parameters value: file %s on line %d\r\n", file, line) */
  /* USER CODE END 6 */
}
#endif /* USE_FULL_ASSERT */

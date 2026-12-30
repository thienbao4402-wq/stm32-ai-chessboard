# From a Hall transition to a chess move

[Project overview](../README.md) · [STM32 scan loop](../hardware_project/Core/Src/chess_io.c) · [Pi state machine](../ban_co_ai/pi/game.py)

## Why captures need a history

After `e2e4`, a stable mask has lost the bit for e2 and gained the bit for e4. For a capture such as `e4d5`, the bit for d5 may be set both before and after the move. The Pi records which squares became empty during the action. If the captured piece was removed too briefly to be observed, the interface can ask the player to select a legal candidate and confirm it. A matching final mask by itself cannot identify a piece.

The default settling time on the Pi is 0.65 seconds. It complements the per-square filter on the microcontroller. Unsynchronized, disconnected or unstable boards suppress legal-destination hints.

## Firmware and connections

The [CubeIDE project](../hardware_project/) targets the STM32F411CEU6. Its [entry point](../hardware_project/Core/Src/main.c) configures USART1 and calls the chess I/O code. Use this tree for the firmware build. The smaller [standalone folder](../ban_co_ai/stm32/) is retained for reference and for the relative include in the [Hall-filter test](../ban_co_ai/tests/test_filter.c).

| Interface | STM32 pins | What the firmware does |
| --- | --- | --- |
| Column selection | PA7 data, PA5 clock, PA4 latch | Shifts the active-low pattern for the 74HC595 and BC557 column switches |
| Hall rows, in index order | PB0, PB1, PB10, PB12, PB13, PB14, PB15, PB6 | Reads eight rows directly for each selected column |
| LED data | PA8, TIM1_CH1 | Sends the WS2812B waveform with DMA2 Stream 6, channel 0 |
| Serial | PA9 TX, PA10 RX | Exchanges frames with the Pi at 115200 baud, 8 data bits, no parity and one stop bit |

The [timing constants](../hardware_project/Core/Inc/chess_io.h) specify 1 ms with columns off, 3 ms to settle and 1 ms between samples. Three agreeing samples qualify the current reading for the [200 ms stability filter](../hardware_project/Core/Inc/hall_filter.h). The firmware checks for 16 MHz HCLK and PCLK2 during initialization. It clears the LEDs after 2 seconds without a fresh command.

### Build and calibration

1. Import `hardware_project` as an existing project in STM32CubeIDE. The supplied Windows [build script](../build_uart.ps1) also builds a flash-linked ELF. It expects ripgrep on PATH and finds `arm-none-eabi-gcc.exe` under `C:\ST`. Running `.\build_uart.ps1` from PowerShell writes `hardware_project/build_uart/chess_uart.elf`.
2. Compare the actual board, column driver, direct row inputs, LED interface and serial port with the table. The [CubeMX file](../hardware_project/hall_f411.ioc) is only one part of the configuration. Inspect the manual GPIO, timer, UART and interrupt code before regenerating it.
3. On the Pi, activate the Python environment and confirm that the configured port is available. Back up [config.json](../ban_co_ai/pi/config.json). Run the calibration modes separately with the game closed. Follow the prompts for all 64 positions.

```bash
python ban_co_ai/pi/calibrate.py sensors --port /dev/ttyAMA0
python ban_co_ai/pi/calibrate.py leds --port /dev/ttyAMA0
python ban_co_ai/pi/app.py --hardware --port /dev/ttyAMA0 --fullscreen
```

The sensor map converts electrical indices to squares. The LED map converts squares to the physical LED order. Each must contain every integer from 0 through 63 exactly once. The optional [desktop launcher](../chay_ban_co.sh) assumes a particular Pi desktop session and checks a legacy environment path before using a local virtual environment.

## UART frame contract

[Python codec](../ban_co_ai/pi/protocol.py) · [Serial worker](../ban_co_ai/pi/serial_link.py) · [Interrupt handlers](../hardware_project/Core/Src/stm32f4xx_it.c)

Each line uses `@body*CCCC\n`. The four hexadecimal digits cover the ASCII body only. The CRC starts at `0xFFFF` and uses polynomial `0x1021`. The sequence field is decimal and each mask occupies 16 hexadecimal digits.

| Body | Direction | Meaning |
| --- | --- | --- |
| `B,1` | STM32 → Pi | Boot notification triggers resynchronization |
| `S,seq,occupied,unstable,raw` | STM32 → Pi | Stable, uncertain and instantaneous sensor masks |
| `L,seq,green,red` | Pi → STM32 | LED channels. A bit set in both channels produces yellow |
| `A,seq` | STM32 → Pi | Acknowledgement of the command sequence |
| `P,seq` | Pi → STM32 | Ping recognized by the firmware |

The sender refreshes an unchanged LED command after 0.8 seconds and retries a pending command after 0.2 seconds. A sequence gap, corrupt frame or missing heartbeat can trigger resynchronization. The Pi's configured report timeout is 1.5 seconds.

## A reproducible search comparison

The [engine](../ban_co_ai/pi/ai.py) scores material and position from White's perspective. One pawn is worth 100 units before positional adjustments. The search deepens one ply at a time. At its frontier, quiescence can examine up to three additional plies of captures, promotions or legal check evasions. A time limit or cancellation interrupts the current iteration. The host checks that the result still belongs to the same game revision.

Run this snippet from the repository root in the environment used for the application.

```python
import sys
sys.path.insert(0, "ban_co_ai/pi")
import chess
from ai import Engine

position = chess.Board()
position.push_uci("e2e4")
for pruning in (True, False):
    result = Engine(seconds=10, alpha_beta=pruning).search(position.copy(), 3)
    print(pruning, result.move, result.score, result.depth, result.nodes)
```

| Alpha–beta | Reply | Score | Completed depth | Nodes counted |
| --- | --- | ---: | ---: | ---: |
| Enabled | `g8f6` | −8 | 3 | 2,331 |
| Disabled | `g8f6` | −8 | 3 | 69,421 |

Both runs reached depth 3 on the review computer. The counter adds calls to minimax and quiescence across iterations. This comparison covers one opening position. A slower machine may hit the ten-second budget before finishing the last iteration.

## Source notes

The review copy adds a single `#` before a decorative line of equals signs after the `quiescence` definition. This makes the original separator a Python comment and leaves the search instructions intact.

The [OpenChess reference notice](../ban_co_ai/THIRD_PARTY_NOTICES.md), [MIT text](../ban_co_ai/licenses/OpenChess-MIT.txt) and [PolyForm Noncommercial text](../ban_co_ai/licenses/PolyForm-Noncommercial.txt) are preserved. Driver notices are included for [CMSIS](../hardware_project/Drivers/CMSIS/LICENSE.txt), the [STM32 device package](../hardware_project/Drivers/CMSIS/Device/ST/STM32F4xx/LICENSE.txt) and the [HAL](../hardware_project/Drivers/STM32F4xx_HAL_Driver/LICENSE.txt).


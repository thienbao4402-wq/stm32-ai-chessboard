# STM32 AI Chessboard

A physical chessboard that detects magnetic pieces, highlights legal moves and plays an offline opponent. An **STM32F411CEU6** handles the 64 Hall sensors and addressable LEDs. A **Raspberry Pi 5** tracks the game, searches for a reply and drives the HDMI display.

[Watch the hardware demo · MP4, 71 s, 4.83 MB](docs/media/demo.mp4) · [Firmware](hardware_project/Core/Src/chess_io.c) · [Move recognition](ban_co_ai/pi/game.py) · [Search engine](ban_co_ai/pi/ai.py)

[![Three frames from the working chessboard showing the display, legal destinations and LED feedback](docs/media/board.jpg)](docs/media/demo.mp4)

*The video combines four excerpts from the original recording. It is silent and rotated for the display to read upright. The player moves the pieces for both sides.*

## How the board recognizes a move

A Hall sensor reports whether its square is occupied. The software knows which piece should be there from the game history. The distinction matters most during a capture, when the destination can be occupied both before and after the move.

1. The STM32 selects one column at a time, samples the eight rows three times and filters each square independently. Every 50 ms it reports three 64-bit masks for stable occupancy, uncertainty and raw readings.
2. The Pi remaps the sensor indices to chess squares. Lifting a single friendly piece highlights legal destinations in yellow. The game waits for a stable arrangement before comparing it with the result of each legal move.
3. For an ordinary capture, the game looks for evidence that the destination was briefly empty. If the final position leaves doubt, the screen offers candidates for confirmation. Red marks discrepancies that need correction.
4. The engine computes its reply on a copy of the position. Green LEDs guide the player through the physical reply. The clock pauses while the player carries it out.

## Try it without the electronics

Use Python 3.10 or newer with a graphical desktop. The interface is in Vietnamese. From the repository root on Linux or Raspberry Pi OS, run the following commands.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r ban_co_ai/pi/requirements.txt
python ban_co_ai/pi/app.py --virtual --new
```

Choose White or Black and select 3, 5, 10, 15 or 30 minutes per side. Select a piece, then its destination. **F2** pauses and opens the setup menu, **F** flips the view, **S** exports PGN and **Esc** exits from the game. Use **Q**, **R**, **B** or **N** to choose a promotion.

![Pygame virtual board with a ten-minute clock for each side](docs/media/virtual-game.png)

*Virtual mode captured from this source tree. Virtual play saves to `van_co_virtual.json`. Hardware and simulated sensor modes share `van_co.json` by default. Back up a game you want to keep before starting a new one.*

| Mode | Command after activating the environment | What it exercises |
| --- | --- | --- |
| Virtual | `python ban_co_ai/pi/app.py --virtual` | Mouse or touch play against the engine |
| Sensor simulation | `python ban_co_ai/pi/app.py --demo` | Click squares to toggle occupancy and exercise the recognition logic |
| Physical | `python ban_co_ai/pi/app.py --hardware --port /dev/ttyAMA0` | UART communication with a configured STM32 board |

## Hardware and software

| Layer | Implementation |
| --- | --- |
| Sensing | 8 × 8 A3144 Hall matrix with a 74HC595 shift register, BC557 column switches and eight direct row inputs |
| Feedback | 64 WS2812B LEDs driven by TIM1 PWM and DMA on PA8 |
| Link | USART1 at 115200 baud, 8N1, with CRC-16/CCITT-FALSE, sequence numbers and LED acknowledgements |
| Host | Python, Pygame, pySerial and python-chess on the Pi |
| Opponent | Local iterative-deepening minimax with optional alpha–beta pruning, move ordering and quiescence search |

The [integration notes](docs/integration.md) include the pin map, protocol, calibration steps, firmware build and search experiment. The [default configuration](ban_co_ai/pi/config.json) targets depth 4 with a two-second search budget and a ten-minute clock per side.

## Code map

| Start here | Purpose |
| --- | --- |
| [CubeIDE project](hardware_project/) | `hall_f411` firmware, startup code, linker scripts, HAL and CMSIS |
| [Entry point](ban_co_ai/pi/app.py) and [clock](ban_co_ai/pi/chess_clock.py) | UI, time control, background search and cancellation |
| [Physical game](ban_co_ai/pi/game.py) and [virtual game](ban_co_ai/pi/virtual_game.py) | Move validation, synchronization, state recovery and PGN |
| [Protocol](ban_co_ai/pi/protocol.py) and [serial link](ban_co_ai/pi/serial_link.py) | Frame parsing, index mapping, retries and reconnection |
| [Tests](ban_co_ai/tests/) and [standalone MCU files](ban_co_ai/stm32/) | Python test suite and the Hall filter used by the C test |

## Verification

The Windows review build produced `chess_uart.elf` with Arm GNU Tools for STM32 14.3.1. On Python 3.12, **76 tests passed** and the Unix pseudo-terminal test was skipped. The physical board appears in the supplied recording. This build has not been flashed or tested on that board.

```bash
python -m pip install pytest
python -m pytest -q ban_co_ai/tests
```

## Credits and scope

The chess rules and PGN support come from python-chess. The search runs in this repository. The supplied [third-party notices](ban_co_ai/THIRD_PARTY_NOTICES.md) describe the OpenChess reference and its noncommercial context. Those notices cover the original application package. The separate [firmware tree](hardware_project/Drivers/) also includes the vendor drivers and their license files. See [integration notes](docs/integration.md) for the individual notices. This repository contains firmware and application sources. A chessboard schematic and PCB project were not supplied.


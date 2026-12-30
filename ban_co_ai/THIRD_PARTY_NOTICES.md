# Nguồn và giấy phép

Phần main.c được sửa từ file main(1).c của người dùng; giữ thông báo bản quyền STMicroelectronics có sẵn ở đầu file. HAL/CMSIS không được phân phối trong bộ mã này: dùng gói STM32CubeF4 của project gốc.

OpenChess: https://github.com/joojoooo/OpenChess, commit 832fef7bbe2729c729eb041d76e113c0e3352c14. Dùng làm tài liệu tham khảo cách quét Hall theo cột, bộ lọc và mapping. Nền gốc Open-Chess của Concept-Bytes sử dụng MIT; thay đổi của joojoooo theo PolyForm Noncommercial 1.0.0. Bản đầy đủ hai giấy phép được kèm trong thư mục licenses. Phần triển khai mới dành cho đồ án học tập và thử nghiệm phi thương mại; không sử dụng phần Bluetooth mã hóa/premium.

python-chess (niklasf): GPL-3.0-or-later, https://github.com/niklasf/python-chess. Luật và PGN được cung cấp bởi dependency này. Không đóng gói dependency vào archive; cài qua requirements. Nếu phân phối thành sản phẩm, phải giữ điều kiện giấy phép của dependency và các thành phần liên quan.

Pygame: LGPL-2.1, https://www.pygame.org/. PySerial: BSD-3-Clause, https://github.com/pyserial/pyserial. Bộ mã có requirements đã pin phiên bản.

Minimax/Alpha–Beta và giao thức UART trong bộ mã được triển khai cho cấu hình STM32F411 + Raspberry Pi theo yêu cầu người dùng; không gọi Stockfish. Các ký tự quân cờ là Unicode được render bằng font cài trên hệ điều hành, không lấy ảnh quân cờ của OpenChess.

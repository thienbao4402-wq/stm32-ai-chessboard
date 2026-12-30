"""Touch-friendly new-game choices; opening this menu pauses the current game."""
import pygame

TIME_CHOICES = (3, 5, 10, 15, 30)


class GameSetup:
    def __init__(self, human_color=True, minutes=10, can_resume=False):
        self.human_color = human_color
        self.minutes = minutes
        self.can_resume = can_resume

    def layout(self, size):
        width, height = size
        panel = pygame.Rect(0, 0, min(650, width - 24), min(430, height - 24))
        panel.center = (width // 2, height // 2)
        x, y, w = panel.x + 24, panel.y, panel.width - 48
        half = (w - 12) // 2
        controls = {
            "white": pygame.Rect(x, y + 99, half, 54),
            "black": pygame.Rect(x + half + 12, y + 99, half, 54),
            "start": pygame.Rect(x, panel.bottom - 123, w, 52),
            "back": pygame.Rect(x, panel.bottom - 60, w, 42),
        }
        step = w // len(TIME_CHOICES)
        for i, minutes in enumerate(TIME_CHOICES):
            controls[minutes] = pygame.Rect(x + i * step, y + 207, step - 8, 48)
        return panel, controls

    def click(self, pos, size):
        _, controls = self.layout(size)
        for key, rect in controls.items():
            if rect.collidepoint(pos):
                if key == "white": self.human_color = True
                elif key == "black": self.human_color = False
                elif isinstance(key, int): self.minutes = key
                else: return key
        return None

    def draw(self, screen, text):
        veil = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
        veil.fill((5, 10, 18, 205))
        screen.blit(veil, (0, 0))
        panel, controls = self.layout(screen.get_size())
        pygame.draw.rect(screen, (30, 42, 57), panel, border_radius=14)
        x, y = panel.x + 24, panel.y
        text("THIẾT LẬP VÁN CỜ", x, y + 18, 25)
        text("Bạn muốn cầm quân nào?", x, y + 65, 19)
        text("Thời gian mỗi bên — đếm ngược", x, y + 171, 19)
        text(f"{self.minutes:g} phút/bên · Không cộng giờ sau nước đi", x, y + 264, 16, (170, 187, 205))
        labels = {"white": "TRẮNG · Bạn đi trước", "black": "ĐEN · AI đi trước",
                  "start": "BẮT ĐẦU VÁN MỚI", "back": "TIẾP TỤC VÁN ĐANG LƯU" if self.can_resume else "THOÁT"}
        for key, rect in controls.items():
            chosen = ((key == "white" and self.human_color) or
                      (key == "black" and not self.human_color) or key == self.minutes)
            color = (35, 127, 92) if chosen or key == "start" else (51, 65, 83)
            pygame.draw.rect(screen, color, rect, border_radius=7)
            if chosen: pygame.draw.rect(screen, (99, 226, 170), rect, 2, border_radius=7)
            label = labels.get(key, f"{key} phút")
            text(label, rect.x + 12, rect.centery - 12, 18)

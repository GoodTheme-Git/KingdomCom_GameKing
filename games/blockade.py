#!/usr/bin/env python3
"""BLOCKADE — a very serious KingdomCom sports simulation. First to 5."""
import os, random
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

START_BUTTONS = {6, 7, 9, 11}

def main():
    pygame.init()
    if os.environ.get("GK_WINDOWED"):
        screen = pygame.display.set_mode((800, 480))
    else:
        try:
            screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        except pygame.error:
            screen = pygame.display.set_mode((800, 480))
    pygame.display.set_caption("BLOCKADE")
    W, H = screen.get_size()
    clock = pygame.time.Clock()
    joys = [pygame.joystick.Joystick(i) for i in range(pygame.joystick.get_count())]
    font = pygame.font.Font(None, 90)
    small = pygame.font.Font(None, 30)

    py = ay = H / 2
    PW, PH, SPD = 14, 90, 420
    bx, by, bvx, bvy = W / 2, H / 2, 300.0, random.choice((-1, 1)) * 200.0
    ps = cs = 0
    winner = None

    while True:
        dt = min(clock.tick(60) / 1000.0, 0.05)
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                return
            if ev.type == pygame.JOYBUTTONDOWN and ev.button in START_BUTTONS:
                return
            if winner and ev.type in (pygame.KEYDOWN, pygame.JOYBUTTONDOWN,
                                      pygame.MOUSEBUTTONDOWN):
                return

        if not winner:
            keys = pygame.key.get_pressed()
            move = (keys[pygame.K_DOWN] or keys[pygame.K_s]) - (keys[pygame.K_UP] or keys[pygame.K_w])
            for j in joys:
                try:
                    if j.get_numhats():
                        move = move or -j.get_hat(0)[1]
                    if j.get_numaxes() >= 2 and abs(j.get_axis(1)) > 0.35:
                        move = move or (1 if j.get_axis(1) > 0 else -1)
                except pygame.error:
                    pass
            py = max(PH / 2, min(H - PH / 2, py + move * SPD * dt))
            ay += max(-SPD * 0.72, min(SPD * 0.72, (by - ay) * 4)) * dt
            ay = max(PH / 2, min(H - PH / 2, ay))

            bx += bvx * dt
            by += bvy * dt
            if by < 8 or by > H - 8:
                bvy = -bvy
            if bx < 40 and abs(by - py) < PH / 2 + 8 and bvx < 0:
                bvx = -bvx * 1.06
                bvy += (by - py) * 4
            if bx > W - 40 and abs(by - ay) < PH / 2 + 8 and bvx > 0:
                bvx = -bvx * 1.06
                bvy += (by - ay) * 4
            if bx < -20 or bx > W + 20:
                if bx < 0:
                    cs += 1
                else:
                    ps += 1
                bx, by = W / 2, H / 2
                bvx, bvy = (300 if bx < 0 else -300), random.choice((-1, 1)) * 200.0
                bvx = 300 if cs + ps else bvx
                bvx = -300 if (cs + ps) % 2 else 300
                if ps >= 5:
                    winner = "YOU WIN"
                if cs >= 5:
                    winner = "CONSOLE WINS"

        screen.fill((8, 12, 24))
        for y in range(0, H, 28):
            pygame.draw.rect(screen, (40, 55, 90), (W // 2 - 2, y, 4, 16))
        pygame.draw.rect(screen, (230, 240, 255), (26, py - PH / 2, PW, PH), border_radius=6)
        pygame.draw.rect(screen, (230, 240, 255), (W - 26 - PW, ay - PH / 2, PW, PH), border_radius=6)
        pygame.draw.circle(screen, (255, 210, 90), (int(bx), int(by)), 9)
        s = font.render("%d   %d" % (ps, cs), True, (90, 110, 160))
        screen.blit(s, s.get_rect(midtop=(W // 2, 20)))
        if winner:
            s = font.render(winner, True, (255, 220, 120))
            screen.blit(s, s.get_rect(center=(W // 2, H // 2)))
            s2 = small.render("press anything to return to the console", True, (170, 180, 210))
            screen.blit(s2, s2.get_rect(center=(W // 2, H // 2 + 60)))
        else:
            s2 = small.render("W/S or stick \u00b7 Start/Esc quits", True, (90, 105, 145))
            screen.blit(s2, s2.get_rect(midbottom=(W // 2, H - 10)))
        pygame.display.flip()

if __name__ == "__main__":
    main()
    pygame.quit()

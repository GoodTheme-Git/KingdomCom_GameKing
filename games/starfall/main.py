#!/usr/bin/env python3
"""STARFALL — catch what the sky drops. A KingdomCom demonstration Pak."""
import os, random, math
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
    pygame.display.set_caption("STARFALL")
    W, H = screen.get_size()
    clock = pygame.time.Clock()
    joys = [pygame.joystick.Joystick(i) for i in range(pygame.joystick.get_count())]
    font = pygame.font.Font(None, 40)
    big = pygame.font.Font(None, 80)

    px, PW, SPD = W / 2, 110, 480
    stars, t_spawn, fall = [], 0.0, 150.0
    score, lives, over = 0, 3, False

    while True:
        dt = min(clock.tick(60) / 1000.0, 0.05)
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                return
            if ev.type == pygame.JOYBUTTONDOWN and ev.button in START_BUTTONS:
                return
            if over and ev.type in (pygame.KEYDOWN, pygame.JOYBUTTONDOWN,
                                    pygame.MOUSEBUTTONDOWN):
                return

        if not over:
            keys = pygame.key.get_pressed()
            move = (keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a])
            for j in joys:
                try:
                    if j.get_numhats():
                        move = move or j.get_hat(0)[0]
                    if j.get_numaxes() >= 1 and abs(j.get_axis(0)) > 0.35:
                        move = move or (1 if j.get_axis(0) > 0 else -1)
                except pygame.error:
                    pass
            px = max(PW / 2, min(W - PW / 2, px + move * SPD * dt))

            t_spawn -= dt
            if t_spawn <= 0:
                t_spawn = max(0.35, 1.0 - score * 0.02)
                stars.append([random.uniform(30, W - 30), -20, random.uniform(0, 6.28)])
            fall = 150 + score * 6
            for s in stars[:]:
                s[1] += fall * dt
                s[2] += dt * 5
                if s[1] > H - 34 and abs(s[0] - px) < PW / 2 + 12:
                    stars.remove(s)
                    score += 1
                elif s[1] > H + 20:
                    stars.remove(s)
                    lives -= 1
                    if lives <= 0:
                        over = True

        screen.fill((6, 8, 22))
        for i in range(40):
            x = (i * 173 + 37) % W
            y = (i * 97 + 11) % (H - 80)
            screen.set_at((x, y), (70, 80, 120))
        for x, y, a in stars:
            pts = []
            for k in range(10):
                r = 12 if k % 2 == 0 else 5
                pts.append((x + math.cos(a + k * 0.628) * r, y + math.sin(a + k * 0.628) * r))
            pygame.draw.polygon(screen, (255, 220, 110), pts)
        pygame.draw.rect(screen, (120, 200, 255), (px - PW / 2, H - 30, PW, 18), border_radius=9)
        hud = font.render("Score %d    Lives %s" % (score, "\u2605" * lives), True, (210, 220, 245))
        screen.blit(hud, (16, 12))
        if over:
            s = big.render("SKY: CLOSED", True, (255, 200, 110))
            screen.blit(s, s.get_rect(center=(W // 2, H // 2 - 20)))
            s2 = font.render("final score %d \u00b7 press anything" % score, True, (180, 190, 220))
            screen.blit(s2, s2.get_rect(center=(W // 2, H // 2 + 40)))
        pygame.display.flip()

if __name__ == "__main__":
    main()
    pygame.quit()
